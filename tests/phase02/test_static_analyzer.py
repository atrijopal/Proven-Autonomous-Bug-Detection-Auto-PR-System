import pytest
from agents.static_analyzer import (
    run_static_analyzer, deduplicate, rank_findings,
    parse_bandit_finding, parse_semgrep_finding
)
from tools.code_graph import build_code_graph

DEMO_REPO = "demo/buggy_bank_api"


def test_run_static_analyzer_returns_dict():
    result = run_static_analyzer(DEMO_REPO)
    assert "findings" in result
    assert isinstance(result["findings"], list)


def test_findings_have_required_fields():
    result = run_static_analyzer(DEMO_REPO)
    for f in result["findings"]:
        assert "id" in f
        assert "severity" in f
        assert "file" in f
        assert "hunk_type" in f


def test_sql_injection_detected():
    result = run_static_analyzer(DEMO_REPO)
    types = [f["type"] for f in result["findings"]]
    assert "sql_injection" in types or any("sql" in t.lower() for t in types), \
        "SQL injection in queries.py should be detected"


def test_deduplicate_removes_same_file_line():
    findings = [
        {"file": "a.py", "line": 5, "severity": "HIGH", "id": "S1"},
        {"file": "a.py", "line": 5, "severity": "MEDIUM", "id": "S2"},  # duplicate
    ]
    result = deduplicate(findings)
    assert len(result) == 1
    assert result[0]["severity"] == "HIGH"  # keeps higher severity


def test_rank_findings_descending():
    graph = {"nodes": [], "edges": []}
    findings = [
        {"file": "a.py", "line": 1, "severity": "LOW",    "id": "1", "hunk_type": "single", "centrality": 0},
        {"file": "b.py", "line": 2, "severity": "HIGH",   "id": "2", "hunk_type": "single", "centrality": 0},
        {"file": "c.py", "line": 3, "severity": "MEDIUM", "id": "3", "hunk_type": "single", "centrality": 0},
    ]
    ranked = rank_findings(findings, graph)
    severities = [r["severity"] for r in ranked]
    assert severities[0] == "HIGH"
    assert severities[-1] == "LOW"


def test_empty_repo_doesnt_crash(tmp_path):
    result = run_static_analyzer(str(tmp_path))
    assert result["findings"] == []


def test_semgrep_timeout_returns_empty(monkeypatch):
    import subprocess
    def raise_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("semgrep", 30)
    monkeypatch.setattr(subprocess, "run", raise_timeout)
    from agents.static_analyzer import run_semgrep
    result = run_semgrep("some/path")
    assert result == []
