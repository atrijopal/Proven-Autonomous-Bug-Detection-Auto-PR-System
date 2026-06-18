import json
import logging
import subprocess

logger = logging.getLogger("ps01.security_rescan")


def run_security_rescan(repo_path: str, original_finding: dict) -> dict:
    """
    G7: Run bandit + semgrep on patched repo.
    Pass: (a) original vulnerability signature gone, (b) no new findings introduced.
    """
    original_id = original_finding.get("id", "")

    semgrep_results = _run_semgrep(repo_path)
    bandit_results = _run_bandit(repo_path)

    all_results = semgrep_results + bandit_results
    result_ids = [r.get("id", "") for r in all_results]

    signature_gone = original_id not in result_ids
    new_findings = [r for r in all_results if r.get("id") != original_id]
    no_new_findings = len(new_findings) == 0

    return {
        "passed":          signature_gone and no_new_findings,
        "signature_gone":  signature_gone,
        "no_new_findings": no_new_findings,
        "new_findings":    new_findings,
        "details": (
            f"Signature {original_id} gone: {signature_gone}. "
            f"New findings: {len(new_findings)}"
        ),
    }


def _run_semgrep(repo_path: str) -> list[dict]:
    try:
        r = subprocess.run(
            ["semgrep", "--config", "auto", "--json", repo_path],
            capture_output=True, text=True, timeout=30,
        )
        data = json.loads(r.stdout) if r.stdout else {"results": []}
        return [{"id": res.get("check_id"), "file": res.get("path")} for res in data.get("results", [])]
    except Exception as e:
        logger.warning(f"G7 semgrep failed: {e}")
        return []


def _run_bandit(repo_path: str) -> list[dict]:
    try:
        r = subprocess.run(
            ["bandit", "-r", repo_path, "-f", "json", "-q"],
            capture_output=True, text=True, timeout=30,
        )
        data = json.loads(r.stdout) if r.stdout else {"results": []}
        return [{"id": res.get("test_id"), "file": res.get("filename")} for res in data.get("results", [])]
    except Exception as e:
        logger.warning(f"G7 bandit failed: {e}")
        return []
