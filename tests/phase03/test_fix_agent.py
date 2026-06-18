import os
import pytest
from unittest.mock import patch

MOCK_FIX_STATE = {
    "repo_url": "demo/buggy_bank_api",
    "current_bug": {
        "bug_type": "division_by_zero",
        "bug_file": "src/calculator.py",
        "bug_line": 3,
        "causal_chain": "rate=0 causes ZeroDivisionError",
        "risk_level": "LOW",
    },
    "witness_test": {"test_code": "def test_zero_rate(): pass"},
    "retrieved_experiences": [],
    "candidates": [],
    "state_contract_errors": [],
    "run_id": "test-run",
}

VALID_FIX_OUTPUT = (
    '{"candidates":[{"strategy":"defensive",'
    '"patch_diff":"--- a/src/calculator.py\\n+++ b/src/calculator.py\\n'
    '@@ -1,2 +1,4 @@\\n def calculate_interest(principal, rate, months):\\n'
    '+    if rate <= 0:\\n+        raise ValueError(\\"Rate must be positive\\")\\n'
    '+    return principal * rate / 12 / 100 * months\\n-    return principal * rate / 12 / 100 * months",'
    '"estimated_kill_rate":0.7,"test_alignment":0.8,"blast_radius_norm":0.1,'
    '"dep_validity":1.0,"failed":false,"value_score":null}],"strategy_used":"defensive"}'
)


@pytest.fixture(autouse=True)
def set_env():
    with patch.dict(os.environ, {
        "NIM_API_KEY": "test", "GITHUB_TOKEN": "test",
        "LANGSMITH_API_KEY": "test", "LANGCHAIN_TRACING_V2": "false",
        "LLM_RESPONSE_CACHE_ENABLED": "false",
    }):
        yield


def test_fix_agent_generates_3_candidates():
    with patch("agents.fix_agent.cached_complete", return_value=VALID_FIX_OUTPUT):
        from agents.fix_agent import run_fix_agent
        result = run_fix_agent(dict(MOCK_FIX_STATE))
    assert len(result["candidates"]) == 3


def test_candidates_have_estimated_kill_rate_not_kill_rate():
    with patch("agents.fix_agent.cached_complete", return_value=VALID_FIX_OUTPUT):
        from agents.fix_agent import run_fix_agent
        result = run_fix_agent(dict(MOCK_FIX_STATE))
    for c in result["candidates"]:
        assert "estimated_kill_rate" in c, "Must use estimated_kill_rate"
        assert "kill_rate" not in c


def test_all_3_strategies_present():
    with patch("agents.fix_agent.cached_complete", return_value=VALID_FIX_OUTPUT):
        from agents.fix_agent import run_fix_agent
        result = run_fix_agent(dict(MOCK_FIX_STATE))
    strategies = {c["strategy"] for c in result["candidates"]}
    assert strategies == {"defensive", "input_validation", "contract_enforcement"}


def test_candidates_have_value_score_none():
    with patch("agents.fix_agent.cached_complete", return_value=VALID_FIX_OUTPUT):
        from agents.fix_agent import run_fix_agent
        result = run_fix_agent(dict(MOCK_FIX_STATE))
    for c in result["candidates"]:
        assert c["value_score"] is None


def test_candidates_have_actual_kill_rate_none():
    with patch("agents.fix_agent.cached_complete", return_value=VALID_FIX_OUTPUT):
        from agents.fix_agent import run_fix_agent
        result = run_fix_agent(dict(MOCK_FIX_STATE))
    for c in result["candidates"]:
        assert c["actual_kill_rate"] is None  # Phase 4 sets this
