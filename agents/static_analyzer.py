import json
import logging
import subprocess

from tools.blast_radius import classify_hunk_type
from tools.proc_env import resolve_tool, tool_subprocess_env

logger = logging.getLogger("ps01.static_analyzer")

SEVERITY_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}

SEMGREP_CONFIG = ".semgrep/rules.yaml"


def run_static_analyzer(repo_path: str) -> dict:
    semgrep_findings = run_semgrep(repo_path)
    bandit_findings = run_bandit(repo_path)
    all_findings = deduplicate(semgrep_findings + bandit_findings)
    return {"findings": all_findings}


def run_semgrep(repo_path: str) -> list[dict]:
    try:
        exe = resolve_tool("semgrep")
        result = subprocess.run(
            [exe, "--config", SEMGREP_CONFIG, "--json", repo_path],
            capture_output=True, text=True, timeout=30,
            env=tool_subprocess_env(), encoding="utf-8", errors="replace",
        )
        data = json.loads(result.stdout)
        return [parse_semgrep_finding(r, repo_path) for r in data.get("results", [])]
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError) as e:
        logger.warning(f"semgrep failed: {e}")
        return []


def run_bandit(repo_path: str) -> list[dict]:
    try:
        exe = resolve_tool("bandit")
        result = subprocess.run(
            [exe, "-r", repo_path, "-f", "json", "-q"],
            capture_output=True, text=True, timeout=30,
            env=tool_subprocess_env(), encoding="utf-8", errors="replace",
        )
        data = json.loads(result.stdout)
        return [parse_bandit_finding(r, repo_path) for r in data.get("results", [])]
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError) as e:
        logger.warning(f"bandit failed: {e}")
        return []


def _norm_path(path: str) -> str:
    return path.replace("\\", "/")


def _relativize(path: str, repo_path: str) -> str:
    """semgrep/bandit report paths relative to the process CWD (which includes
    the repo_path prefix since it's passed as a relative target arg), but
    code_graph node IDs are relative to repo_path itself. Strip the prefix so
    finding["file"] lines up with code_graph node IDs for blast-radius lookups.
    """
    path = _norm_path(path)
    prefix = _norm_path(repo_path).rstrip("/") + "/"
    return path[len(prefix):] if path.startswith(prefix) else path


SEMGREP_SEVERITY_MAP = {"ERROR": "HIGH", "WARNING": "MEDIUM", "INFO": "LOW"}

# JWT expiry bypass defeats authentication on every request (full auth bypass),
# which is categorically more severe than sql_injection (HIGH, scoped to specific
# injectable params) — bump it to CRITICAL so it deterministically ranks as the
# top finding instead of tying with sql_injection on scan order.
SEVERITY_OVERRIDE_BY_TYPE = {"jwt_expiry_not_checked": "CRITICAL"}


def parse_semgrep_finding(r: dict, repo_path: str) -> dict:
    check_id = r.get("check_id", "unknown")
    raw_severity = r.get("extra", {}).get("severity", "WARNING").upper()
    bug_type = r.get("extra", {}).get("metadata", {}).get("bug_type") or infer_bug_type_semgrep(check_id)
    severity = SEMGREP_SEVERITY_MAP.get(raw_severity, raw_severity)
    return {
        "id": check_id,
        "type": bug_type,
        "source": "semgrep",
        "severity": SEVERITY_OVERRIDE_BY_TYPE.get(bug_type, severity),
        "file": _relativize(r.get("path", ""), repo_path),
        "line": r.get("start", {}).get("line", 0),
        "message": r.get("extra", {}).get("message", ""),
        "hunk_type": "single",
        "failed": False,
    }


def parse_bandit_finding(r: dict, repo_path: str) -> dict:
    bug_type = infer_bug_type_bandit(r.get("test_id", ""))
    severity = r.get("issue_severity", "MEDIUM").upper()
    return {
        "id": r.get("test_id", "unknown"),
        "type": bug_type,
        "source": "bandit",
        "severity": SEVERITY_OVERRIDE_BY_TYPE.get(bug_type, severity),
        "file": _relativize(r.get("filename", ""), repo_path),
        "line": r.get("line_number", 0),
        "message": r.get("issue_text", ""),
        "hunk_type": "single",
        "failed": False,
    }


def infer_bug_type_semgrep(check_id: str) -> str:
    mapping = {
        "sql": "sql_injection", "jwt": "jwt_expiry_not_checked",
        "div": "division_by_zero", "secret": "hardcoded_secret",
        "xss": "xss", "injection": "injection",
    }
    for key, val in mapping.items():
        if key in check_id.lower():
            return val
    return "code_quality"


def infer_bug_type_bandit(test_id: str) -> str:
    mapping = {
        "B608": "sql_injection", "B105": "hardcoded_secret",
        "B106": "hardcoded_secret", "B307": "code_quality",
        "B501": "weak_crypto", "B102": "exec_used",
    }
    return mapping.get(test_id, "code_quality")


def deduplicate(findings: list[dict]) -> list[dict]:
    seen: dict[tuple, dict] = {}
    for f in findings:
        key = (f["file"], f["line"])
        if key not in seen or SEVERITY_RANK.get(f["severity"], 0) > SEVERITY_RANK.get(seen[key]["severity"], 0):
            seen[key] = f
    return list(seen.values())


def rank_findings(findings: list[dict], code_graph: dict) -> list[dict]:
    """Update hunk_type using code graph, then sort by severity + centrality."""
    centrality_map = {n["id"]: n.get("centrality", 0) for n in code_graph.get("nodes", [])}

    for f in findings:
        f["hunk_type"] = classify_hunk_type(code_graph, f["file"])
        f["centrality"] = max(
            (v for k, v in centrality_map.items() if f["file"] in k),
            default=0.0,
        )

    return sorted(
        findings,
        key=lambda x: (SEVERITY_RANK.get(x["severity"], 0), x["centrality"]),
        reverse=True,
    )
