import os
import pytest
from unittest.mock import patch, MagicMock

MOCK_STATE = {
    "repo_url": "demo/buggy_bank_api",
    "current_bug": {
        "bug_type": "division_by_zero", "bug_file": "src/calculator.py",
        "bug_line": 3, "causal_chain": "rate=0 causes ZeroDivisionError",
    },
    "witness_test": {
        "test_code": "def test_zero(): pass",
        "test_file": "tests/test_witness_ps01.py",
        "red_on_buggy": True, "green_on_good": True,
        "validity_passed": True, "g1_skipped": False, "round": 1,
        "kill_rate": None, "mutap_rounds": 0, "survivors": [],
    },
    "selected_patch": {"patch_diff": "--- a/x\n+++ b/x\n@@ -1 +1 @@\n+guard", "strategy": "defensive"},
    "gates": {},
    "mutation_gate_timed_out": False,
    "state_contract_errors": [],
    "run_id": "test",
}


@pytest.fixture(autouse=True)
def env():
    with patch.dict(os.environ, {
        "NIM_API_KEY": "t", "GITHUB_TOKEN": "t", "LANGSMITH_API_KEY": "t",
        "LANGCHAIN_TRACING_V2": "false", "LLM_RESPONSE_CACHE_ENABLED": "false",
        "MUTMUT_TIMEOUT_SECONDS": "90",
    }):
        yield


def _make_state():
    return {
        **MOCK_STATE,
        "witness_test": dict(MOCK_STATE["witness_test"]),
        "gates": {},
        "mutation_gate_timed_out": False,
    }


def test_g4_returns_actual_kill_rate():
    mock_result = {"kill_rate": 0.91, "survivors": [], "mutap_rounds": 1, "timed_out": False}
    with patch("agents.witness_test_agent.get_cached_result", return_value=mock_result):
        from agents.witness_test_agent import run_g4_mutation_gate
        result = run_g4_mutation_gate(_make_state(), dict(MOCK_STATE["selected_patch"]))
    assert result["selected_patch"]["actual_kill_rate"] == 0.91
    assert result["witness_test"]["kill_rate"] == 0.91


def test_g4_passes_when_kill_rate_gte_80():
    mock_result = {"kill_rate": 0.80, "survivors": [], "mutap_rounds": 1, "timed_out": False}
    with patch("agents.witness_test_agent.get_cached_result", return_value=mock_result):
        from agents.witness_test_agent import run_g4_mutation_gate
        result = run_g4_mutation_gate(_make_state(), dict(MOCK_STATE["selected_patch"]))
    assert result["gates"]["mutation"]["passed"] == True


def test_g4_fails_when_kill_rate_lt_80_and_survivors():
    mock_result = {"kill_rate": 0.50, "survivors": ["mutant_code_here"], "mutap_rounds": 3, "timed_out": False}
    with patch("agents.witness_test_agent.get_cached_result", return_value=mock_result):
        from agents.witness_test_agent import run_g4_mutation_gate
        result = run_g4_mutation_gate(_make_state(), dict(MOCK_STATE["selected_patch"]))
    assert result["gates"]["mutation"]["passed"] == False
    assert result.get("hitl3_required") == True


def test_timeout_sets_flag_and_gate_passes():
    mock_result = {"kill_rate": None, "survivors": [], "timed_out": True}
    with patch("agents.witness_test_agent.get_cached_result", return_value=mock_result):
        from agents.witness_test_agent import run_g4_mutation_gate
        result = run_g4_mutation_gate(_make_state(), dict(MOCK_STATE["selected_patch"]))
    assert result["mutation_gate_timed_out"] == True
    assert result["gates"]["mutation"]["passed"] == True


def test_actual_kill_rate_is_none_on_timeout():
    mock_result = {"kill_rate": None, "survivors": [], "timed_out": True}
    with patch("agents.witness_test_agent.get_cached_result", return_value=mock_result):
        from agents.witness_test_agent import run_g4_mutation_gate
        result = run_g4_mutation_gate(_make_state(), dict(MOCK_STATE["selected_patch"]))
    assert result["selected_patch"]["actual_kill_rate"] is None
