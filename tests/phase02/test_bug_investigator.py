import pytest, os
from unittest.mock import patch, MagicMock

MOCK_STATE = {
    "repo_url": "demo/buggy_bank_api",
    "repo_map": {"language": "python", "framework": "plain"},
    "code_graph": {
        "nodes": [
            {"id": "src/middleware.py::verify_token", "file": "src/middleware.py",
             "centrality": 0.8, "type": "function"},
        ],
        "edges": []
    },
    "findings": [
        {"id": "B107", "type": "jwt_expiry_not_checked", "source": "bandit",
         "severity": "HIGH", "file": "src/middleware.py", "line": 9,
         "message": "JWT decoded without verify_exp", "hunk_type": "single",
         "centrality": 0.8, "failed": False}
    ],
    "retrieved_experiences": [],
    "current_bug": {},
    "risk_level": None,
    "state_contract_errors": [],
    "run_id": "test-run-001",
}


@pytest.fixture(autouse=True)
def set_env():
    with patch.dict(os.environ, {
        "NIM_API_KEY": "test", "GITHUB_TOKEN": "test", "LANGSMITH_API_KEY": "test",
        "LLM_RESPONSE_CACHE_ENABLED": "false", "LANGCHAIN_TRACING_V2": "false",
    }):
        yield


def test_bug_investigator_populates_current_bug():
    mock_response = '{"causal_chain":"JWT expiry not checked","affected_files":["src/middleware.py"],"severity":"HIGH","risk_level":"HIGH","blast_radius":2,"kg_path":["src/api.py::get_profile","src/middleware.py::verify_token"]}'
    with patch("agents.bug_investigator.cached_complete", return_value=mock_response):
        from agents.bug_investigator import run_bug_investigator
        state = dict(MOCK_STATE)
        result = run_bug_investigator(state)
    assert result["current_bug"]["risk_level"] == "HIGH"
    assert result["current_bug"]["causal_chain"] != ""


def test_bug_investigator_sets_risk_level():
    mock_response = '{"causal_chain":"SQL injection via f-string","affected_files":["src/db/queries.py"],"severity":"HIGH","risk_level":"HIGH","blast_radius":1,"kg_path":["src/db/queries.py::get_user"]}'
    with patch("agents.bug_investigator.cached_complete", return_value=mock_response):
        from agents.bug_investigator import run_bug_investigator
        state = dict(MOCK_STATE)
        result = run_bug_investigator(state)
    assert result["risk_level"] in ("HIGH", "LOW")


def test_chromadb_failure_doesnt_crash():
    mock_response = '{"causal_chain":"test","affected_files":[],"severity":"HIGH","risk_level":"LOW","blast_radius":0,"kg_path":[]}'
    with patch("agents.bug_investigator.cached_complete", return_value=mock_response), \
         patch("agents.bug_investigator.chroma_client") as mock_chroma:
        mock_chroma.get_collection.side_effect = Exception("ChromaDB down")
        from agents.bug_investigator import run_bug_investigator
        state = dict(MOCK_STATE)
        result = run_bug_investigator(state)
    assert result["retrieved_experiences"] == []
    assert result["current_bug"] != {}   # still populated


def test_state_contract_enforced():
    from agents.bug_investigator import run_bug_investigator
    from state_schema import StateContractError
    bad_state = {**MOCK_STATE, "repo_map": None}  # missing required field
    with pytest.raises(StateContractError):
        run_bug_investigator(bad_state)
