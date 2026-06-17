import pytest
from agents.dep_analyzer import run_dep_analyzer, FALLBACK_FINDINGS

DEMO_REPO = "demo/buggy_bank_api"


def test_cve_detected_from_demo_repo():
    result = run_dep_analyzer(DEMO_REPO)
    ids = [f["id"] for f in result["findings"]]
    assert "CVE-2023-32681" in ids, \
        "CVE-2023-32681 must appear — requests==2.28.0 is pinned in demo repo"


def test_returns_dict_with_findings_key():
    result = run_dep_analyzer(DEMO_REPO)
    assert "findings" in result
    assert isinstance(result["findings"], list)


def test_cve_finding_has_required_fields():
    result = run_dep_analyzer(DEMO_REPO)
    cve = next((f for f in result["findings"] if f["id"] == "CVE-2023-32681"), None)
    assert cve is not None
    assert cve["severity"] in ("LOW", "MEDIUM", "HIGH", "CRITICAL")
    assert cve["file"] == "requirements.txt"


def test_fallback_fires_when_pip_audit_fails(monkeypatch, tmp_path):
    # Write requirements.txt with vulnerable dep
    req = tmp_path / "requirements.txt"
    req.write_text("requests==2.28.0\n")

    import subprocess
    def raise_error(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "pip-audit")
    monkeypatch.setattr(subprocess, "run", raise_error)

    result = run_dep_analyzer(str(tmp_path))
    ids = [f["id"] for f in result["findings"]]
    assert "CVE-2023-32681" in ids, "Fallback must provide CVE-2023-32681"


def test_no_requirements_returns_empty(tmp_path):
    result = run_dep_analyzer(str(tmp_path))
    assert result["findings"] == []
