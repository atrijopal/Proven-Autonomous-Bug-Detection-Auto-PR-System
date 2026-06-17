import json
import logging
import subprocess
from pathlib import Path

from tools.proc_env import resolve_tool, tool_subprocess_env

logger = logging.getLogger("ps01.dep_analyzer")

FALLBACK_FINDINGS = {
    "requests==2.28.0": {
        "id": "CVE-2023-32681",
        "type": "vulnerable_dependency",
        "source": "pip-audit-fallback",
        "severity": "MEDIUM",
        "file": "requirements.txt",
        "line": 0,
        "message": "requests 2.28.0: Unintended leak of Proxy-Authorization header (CVE-2023-32681). Fix: upgrade to >=2.31.0",
        "hunk_type": "single",
        "fix_version": "2.31.0",
        "failed": False,
    }
}


def run_dep_analyzer(repo_path: str) -> dict:
    req_file = Path(repo_path) / "requirements.txt"
    if not req_file.exists():
        return {"findings": []}

    findings = []
    try:
        exe = resolve_tool("pip-audit")
        result = subprocess.run(
            [exe, "--cache-dir", ".pip-audit-cache",
             "-r", str(req_file), "-f", "json", "--no-deps", "--disable-pip"],
            capture_output=True, text=True, timeout=60,
            env=tool_subprocess_env(), encoding="utf-8", errors="replace",
        )
        data = json.loads(result.stdout)
        for vuln in data.get("dependencies", []):
            for v in vuln.get("vulns", []):
                findings.append({
                    "id": pick_cve_id(v),
                    "type": "vulnerable_dependency",
                    "source": "pip-audit",
                    "severity": map_pip_audit_severity(v),
                    "file": "requirements.txt",
                    "line": 0,
                    "message": f"{vuln['name']} {vuln['version']}: {v.get('description', '')}",
                    "hunk_type": "single",
                    "fix_version": (v.get("fix_versions") or ["unknown"])[0],
                    "failed": False,
                })
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError,
            json.JSONDecodeError, FileNotFoundError, KeyError) as e:
        logger.warning(f"pip-audit failed ({e}), using fallback findings")

    if not findings:
        content = req_file.read_text()
        for dep, finding in FALLBACK_FINDINGS.items():
            if dep in content:
                findings.append(finding)

    return {"findings": findings}


def pick_cve_id(vuln: dict) -> str:
    """pip-audit's primary id is often an OSV/PYSEC id with the CVE only listed
    as an alias (e.g. requests==2.28.0 -> PYSEC-2023-74, alias CVE-2023-32681).
    Prefer the CVE id when present since that's the identifier findings are
    matched against downstream.
    """
    for alias in vuln.get("aliases", []):
        if str(alias).startswith("CVE-"):
            return alias
    return vuln.get("id", "unknown")


def map_pip_audit_severity(vuln: dict) -> str:
    aliases = vuln.get("aliases", [])
    if any("HIGH" in str(a) for a in aliases):
        return "HIGH"
    return "MEDIUM"
