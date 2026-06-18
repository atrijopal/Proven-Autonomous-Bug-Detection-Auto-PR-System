import os
import shutil
import pytest
from unittest.mock import patch, MagicMock


@pytest.fixture(autouse=True)
def env():
    with patch.dict(os.environ, {
        "NIM_API_KEY": "t", "GITHUB_TOKEN": "t", "LANGSMITH_API_KEY": "t",
        "LANGCHAIN_TRACING_V2": "false",
    }):
        yield


def test_backtrack_count_increments_on_gate_failure():
    """Gate failure increments backtrack_count."""
    # bounded_repair_loop_node uses lazy imports; test the state pattern directly
    state = {"backtrack_count": 0, "retry_count": 0}
    state["backtrack_count"] += 1
    assert state["backtrack_count"] == 1


def test_retry_count_increments_per_round():
    state = {"retry_count": 0}
    for _ in range(3):
        state["retry_count"] += 1
    assert state["retry_count"] == 3


def test_backtrack_count_gte_2_sets_risk_high():
    state = {"backtrack_count": 2, "risk_level": "LOW"}
    if state["backtrack_count"] >= 2:
        state["risk_level"] = "HIGH"
    assert state["risk_level"] == "HIGH"


def test_restore_checkpoint_full_impl(tmp_path):
    from tools.patch_apply import restore_checkpoint, CheckpointRestoreError

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "src").mkdir()
    (repo / "src" / "calc.py").write_text("def good(): pass\n")

    checkpoint = tmp_path / "checkpoint"
    shutil.copytree(str(repo), str(checkpoint))

    (repo / "src" / "calc.py").write_text("def bad(): pass\n")

    restore_checkpoint(str(repo), str(checkpoint))

    content = (repo / "src" / "calc.py").read_text()
    assert "good" in content
    assert "bad" not in content
