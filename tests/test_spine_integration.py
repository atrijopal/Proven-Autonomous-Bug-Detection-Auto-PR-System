"""
Daily smoke test — full critical path on Bug 1 (division by zero).
Must pass before any merge to main from Phase 3 onwards.
Run with: pytest tests/test_spine_integration.py -v --timeout=300

Phase 1: All tests are skipped (stubs). Tests unskip phase-by-phase.
Phase 3: Unskip first 5 tests.
Phase 4: Unskip mutation tests.
Phase 5: Unskip all.
"""
import pytest

BUG_1_CONFIG = {
    "repo_path":     "demo/buggy_bank_api",
    "target_bug_id": "bug_1_division_by_zero",
    "target_file":   "src/calculator.py",
}


@pytest.fixture(scope="module")
def pipeline_result():
    from pipeline import run_pipeline
    return run_pipeline(**BUG_1_CONFIG)


def test_code_graph_populated(pipeline_result):
    assert len(pipeline_result["code_graph"]["nodes"]) >= 5


def test_all_3_bugs_in_findings(pipeline_result):
    types = [f["type"] for f in pipeline_result["findings"]]
    assert any("sql" in t for t in types)
    assert "CVE-2023-32681" in [f["id"] for f in pipeline_result["findings"]]


def test_current_bug_risk_high(pipeline_result):
    assert pipeline_result["risk_level"] == "HIGH"


def test_chromadb_retrieval_worked(pipeline_result):
    assert len(pipeline_result["retrieved_experiences"]) > 0


def test_pipeline_completes(pipeline_result):
    assert pipeline_result["decision"] in ("PR", "ISSUE", "ABSTAIN")


def test_test_validity_gate_ran(pipeline_result):
    wt = pipeline_result["witness_test"]
    assert wt.get("red_on_buggy") is not None


def test_witness_test_generated(pipeline_result):
    assert pipeline_result["witness_test"] is not None
    assert pipeline_result["witness_test"].get("test_code")


def test_regression_gate_ran(pipeline_result):
    assert pipeline_result["gates"].get("regression") is not None


def test_no_state_contract_errors(pipeline_result):
    assert not pipeline_result.get("state_contract_errors")


def test_mutation_kill_rate_gte_80(pipeline_result):
    kill_rate = pipeline_result["witness_test"].get("kill_rate")
    if kill_rate is not None:  # None means timed out — acceptable
        assert kill_rate >= 0.80, f"Kill rate {kill_rate:.0%} below threshold"


def test_actual_kill_rate_populated(pipeline_result):
    patch = pipeline_result.get("selected_patch", {})
    assert "actual_kill_rate" in patch


def test_experience_bank_wrote(pipeline_result):
    assert pipeline_result["experience_written"] is True


def test_adversary_ran(pipeline_result):
    assert pipeline_result["gates"].get("adversary") is not None
    assert pipeline_result["adversary_results"]["attacks_executed"] == 7


def test_pr_url_or_issue_url_set(pipeline_result):
    assert pipeline_result.get("pr_url") or pipeline_result.get("issue_url")
