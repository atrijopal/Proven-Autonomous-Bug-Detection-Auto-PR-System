import os
import pytest
from unittest.mock import patch


@pytest.fixture(autouse=True)
def set_env():
    with patch.dict(os.environ, {
        "NIM_API_KEY": "test-key",
        "GITHUB_TOKEN": "test-token",
        "LANGSMITH_API_KEY": "test-ls-key",
        "LANGCHAIN_TRACING_V2": "false",
    }):
        yield


def test_pipeline_skeleton_runs_without_crash():
    import importlib
    import pipeline
    importlib.reload(pipeline)
    result = pipeline.run_pipeline("demo/buggy_bank_api")
    assert result is not None


def test_pipeline_returns_pipeline_state():
    import importlib
    import pipeline
    import state_schema
    importlib.reload(pipeline)
    result = pipeline.run_pipeline("demo/buggy_bank_api")
    for key in state_schema.PipelineState.__annotations__:
        assert key in result


def test_pipeline_decision_is_none_in_stub_mode():
    import importlib
    import pipeline
    importlib.reload(pipeline)
    result = pipeline.run_pipeline("demo/buggy_bank_api")
    assert result["decision"] is None


def test_pipeline_run_id_is_set():
    import importlib
    import pipeline
    importlib.reload(pipeline)
    result = pipeline.run_pipeline("demo/buggy_bank_api")
    assert result["run_id"] is not None
    assert len(result["run_id"]) == 36


def test_pipeline_repo_url_preserved():
    import importlib
    import pipeline
    importlib.reload(pipeline)
    result = pipeline.run_pipeline("demo/buggy_bank_api")
    assert result["repo_url"] == "demo/buggy_bank_api"
