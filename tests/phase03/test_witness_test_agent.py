import os
import pytest
from unittest.mock import patch, MagicMock

MOCK_WITNESS_STATE = {
    "repo_url": "demo/buggy_bank_api",
    "current_bug": {
        "bug_type": "division_by_zero",
        "bug_file": "src/calculator.py",
        "bug_line": 3,
        "causal_chain": "rate=0 causes division by zero",
        "risk_level": "LOW",
        "blast_radius": 1,
    },
    "retrieved_experiences": [],
    "witness_test": {},
    "state_contract_errors": [],
    "run_id": "test-run",
}

VALID_WITNESS_OUTPUT = (
    '{"test_code":"import pytest\\nfrom src.calculator import calculate_interest\\n'
    'def test_zero_rate():\\n    with pytest.raises(ZeroDivisionError):\\n        '
    'calculate_interest(100.0, 0.0, 12)","validity_passed":false,'
    '"red_on_buggy":false,"green_on_good":false,"round":1}'
)


@pytest.fixture(autouse=True)
def set_env():
    with patch.dict(os.environ, {
        "NIM_API_KEY": "test", "GITHUB_TOKEN": "test",
        "LANGSMITH_API_KEY": "test", "LANGCHAIN_TRACING_V2": "false",
        "LLM_RESPONSE_CACHE_ENABLED": "false",
    }):
        yield


def test_witness_test_agent_populates_witness_test():
    with patch("agents.witness_test_agent.cached_complete", return_value=VALID_WITNESS_OUTPUT), \
         patch("agents.witness_test_agent.run_tests_in_sandbox") as mock_sandbox, \
         patch("agents.witness_test_agent.run_on_good_commit") as mock_good:
        mock_sandbox.return_value = MagicMock(passed=False, stdout="FAILED", stderr="")
        mock_good.return_value = (MagicMock(passed=True, stdout="PASSED"), False)
        from agents.witness_test_agent import run_witness_test_agent
        result = run_witness_test_agent(dict(MOCK_WITNESS_STATE))
    assert result["witness_test"]["red_on_buggy"] == True
    assert result["witness_test"]["green_on_good"] == True
    assert result["witness_test"]["g1_skipped"] == False


def test_witness_regenerates_when_green_on_buggy():
    with patch("agents.witness_test_agent.cached_complete", return_value=VALID_WITNESS_OUTPUT), \
         patch("agents.witness_test_agent.run_tests_in_sandbox") as mock_sandbox, \
         patch("agents.witness_test_agent.run_on_good_commit") as mock_good:
        mock_sandbox.side_effect = [
            MagicMock(passed=True),   # round 1: GREEN on buggy — bad
            MagicMock(passed=True),   # round 2: GREEN on buggy — bad
            MagicMock(passed=False),  # round 3: RED on buggy — good
        ]
        mock_good.return_value = (MagicMock(passed=True, stdout="PASSED"), False)
        from agents.witness_test_agent import run_witness_test_agent
        result = run_witness_test_agent(dict(MOCK_WITNESS_STATE))
    assert result["witness_test"]["round"] == 3


def test_witness_abstains_after_3_failed_rounds():
    with patch("agents.witness_test_agent.cached_complete", return_value=VALID_WITNESS_OUTPUT), \
         patch("agents.witness_test_agent.run_tests_in_sandbox") as mock_sandbox:
        mock_sandbox.return_value = MagicMock(passed=True)  # always GREEN
        from agents.witness_test_agent import run_witness_test_agent
        result = run_witness_test_agent(dict(MOCK_WITNESS_STATE))
    assert result.get("decision") == "ABSTAIN"


def test_g1_skip_when_no_good_commit():
    with patch("agents.witness_test_agent.cached_complete", return_value=VALID_WITNESS_OUTPUT), \
         patch("agents.witness_test_agent.run_tests_in_sandbox") as mock_sandbox, \
         patch("agents.witness_test_agent.run_on_good_commit") as mock_good:
        mock_sandbox.return_value = MagicMock(passed=False)
        mock_good.return_value = (None, True)   # g1_skipped=True
        from agents.witness_test_agent import run_witness_test_agent
        result = run_witness_test_agent(dict(MOCK_WITNESS_STATE))
    assert result["witness_test"]["g1_skipped"] == True
