import subprocess
from unittest.mock import patch
from tools.security_rescan import run_security_rescan


def test_g7_passes_when_signature_gone_and_no_new():
    with patch("tools.security_rescan._run_semgrep", return_value=[]), \
         patch("tools.security_rescan._run_bandit", return_value=[]):
        result = run_security_rescan("demo/buggy_bank_api", {"id": "B107"})
    assert result["passed"] is True
    assert result["signature_gone"] is True
    assert result["no_new_findings"] is True


def test_g7_fails_when_signature_remains():
    with patch("tools.security_rescan._run_semgrep", return_value=[{"id": "B107"}]), \
         patch("tools.security_rescan._run_bandit", return_value=[]):
        result = run_security_rescan("demo/buggy_bank_api", {"id": "B107"})
    assert result["passed"] is False
    assert result["signature_gone"] is False


def test_g7_fails_when_new_finding_introduced():
    with patch("tools.security_rescan._run_semgrep", return_value=[{"id": "NEW_ISSUE"}]), \
         patch("tools.security_rescan._run_bandit", return_value=[]):
        result = run_security_rescan("demo/buggy_bank_api", {"id": "B107"})
    assert result["passed"] is False
    assert result["no_new_findings"] is False


def test_g7_never_raises_on_subprocess_failure(monkeypatch):
    monkeypatch.setattr(
        subprocess, "run",
        lambda *a, **k: (_ for _ in ()).throw(Exception("oops")),
    )
    result = run_security_rescan("demo/buggy_bank_api", {"id": "B107"})
    assert "passed" in result
