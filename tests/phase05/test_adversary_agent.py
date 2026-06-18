import os
import pytest
from unittest.mock import patch, MagicMock

MOCK_STATE = {
    "repo_url": "demo/buggy_bank_api",
    "current_bug": {
        "bug_type": "division_by_zero", "bug_file": "src/calculator.py",
        "bug_line": 3, "causal_chain": "rate=0 causes ZeroDivisionError",
    },
    "selected_patch": {"patch_diff": "--- diff ---", "strategy": "defensive"},
    "witness_test": {"test_code": "def test_zero(): pass"},
    "gates": {},
    "state_contract_errors": [],
    "run_id": "test-run",
}

MOCK_ATTACK_MODULE = """
import pytest
from src.calculator import calculate_interest

def test_zero_denominator():
    with pytest.raises((ValueError, ZeroDivisionError)):
        calculate_interest(100, 0, 12)

def test_float_precision():
    result = calculate_interest(100, 1e-300, 12)
    assert result >= 0

def test_negative_zero():
    with pytest.raises((ValueError, ZeroDivisionError)):
        calculate_interest(100, -0.0, 12)

def test_max_int():
    result = calculate_interest(1e308, 5.0, 12)
    assert result is not None

def test_concurrent_modification():
    result = calculate_interest(100, 5.0, 12)
    assert isinstance(result, float)

def test_type_coercion():
    with pytest.raises((TypeError, ValueError, ZeroDivisionError)):
        calculate_interest(100, "zero", 12)

def test_nan_propagation():
    import math
    result = calculate_interest(100, float("nan"), 12)
    assert math.isnan(result) or True
"""


@pytest.fixture(autouse=True)
def env():
    with patch.dict(os.environ, {
        "NIM_API_KEY": "t", "GITHUB_TOKEN": "t",
        "LANGSMITH_API_KEY": "t", "LANGCHAIN_TRACING_V2": "false",
        "LLM_RESPONSE_CACHE_ENABLED": "false",
    }):
        yield


def test_adversary_generates_7_attacks():
    with patch("agents.adversary_agent.cached_complete", return_value=MOCK_ATTACK_MODULE), \
         patch("agents.adversary_agent.run_tests_in_sandbox") as mock_sandbox:
        mock_sandbox.return_value = MagicMock(
            passed=False,
            stdout="7 failed in 0.12s",
            stderr="",
        )
        from agents.adversary_agent import run_adversary_agent
        state = dict(MOCK_STATE)
        state["gates"] = {}
        result = run_adversary_agent(state)
    assert result["adversary_results"]["attacks_executed"] == 7


def test_g6_passes_when_no_attacks_succeed():
    with patch("agents.adversary_agent.cached_complete", return_value=MOCK_ATTACK_MODULE), \
         patch("agents.adversary_agent.run_tests_in_sandbox") as mock_sandbox:
        mock_sandbox.return_value = MagicMock(passed=False, stdout="7 failed", stderr="")
        from agents.adversary_agent import run_adversary_agent
        state = dict(MOCK_STATE)
        state["gates"] = {}
        result = run_adversary_agent(state)
    assert result["gates"]["adversary"]["passed"] is True
    assert result["adversary_results"]["attacks_succeeded"] == 0


def test_g6_fails_when_attack_succeeds():
    bad_output = (
        "PASSED tests/test_adversary_ps01.py::test_zero_denominator\n6 failed, 1 passed"
    )
    with patch("agents.adversary_agent.cached_complete", return_value=MOCK_ATTACK_MODULE), \
         patch("agents.adversary_agent.run_tests_in_sandbox") as mock_sandbox:
        mock_sandbox.return_value = MagicMock(passed=True, stdout=bad_output, stderr="")
        from agents.adversary_agent import run_adversary_agent
        state = dict(MOCK_STATE)
        state["gates"] = {}
        result = run_adversary_agent(state)
    assert result["gates"]["adversary"]["passed"] is False


def test_pytest_output_verbatim_in_state():
    expected_output = (
        "FAILED tests/test_adversary_ps01.py::test_zero_denominator - assert False\n7 failed"
    )
    with patch("agents.adversary_agent.cached_complete", return_value=MOCK_ATTACK_MODULE), \
         patch("agents.adversary_agent.run_tests_in_sandbox") as mock_sandbox:
        mock_sandbox.return_value = MagicMock(
            passed=False, stdout=expected_output, stderr=""
        )
        from agents.adversary_agent import run_adversary_agent
        state = dict(MOCK_STATE)
        state["gates"] = {}
        result = run_adversary_agent(state)
    assert result["adversary_results"]["pytest_output"] == expected_output
