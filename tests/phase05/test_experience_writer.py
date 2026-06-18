import pytest
from unittest.mock import patch, MagicMock

MOCK_STATE = {
    "run_id": "test-run-exp", "repo_url": "demo",
    "current_bug": {"bug_type": "division_by_zero", "bug_file": "src/calc.py"},
    "witness_test": {"kill_rate": 0.91, "mutap_rounds": 1, "survivors": []},
    "selected_patch": {"strategy": "defensive"},
    "gates": {"mutation": {"passed": True}},
    "decision": "PR",
    "rpb_results": {"sibling_count": 0, "instances": [], "rule_yaml": None},
}


def test_experience_written_true_on_success():
    mock_collection = MagicMock()
    mock_collection.query.return_value = {"ids": [[]], "documents": [[]], "metadatas": [[]]}
    with patch("agents.experience_writer.chromadb.PersistentClient") as mock_client:
        mock_client.return_value.get_collection.return_value = mock_collection
        from agents.experience_writer import write_experience
        state = dict(MOCK_STATE)
        result = write_experience(state)
    assert result["experience_written"] is True


def test_experience_writer_never_raises():
    with patch("agents.experience_writer.chromadb.PersistentClient",
               side_effect=Exception("ChromaDB down")):
        from agents.experience_writer import write_experience
        state = dict(MOCK_STATE)
        result = write_experience(state)
    assert result["experience_written"] is False


def test_episodic_add_called():
    mock_episodic = MagicMock()
    mock_semantic = MagicMock()
    mock_semantic.query.return_value = {"ids": [[]], "documents": [[]], "metadatas": [[]]}
    mock_pattern = MagicMock()
    mock_client = MagicMock()
    mock_client.get_collection.side_effect = lambda name: {
        "episodic_layer": mock_episodic,
        "semantic_layer":  mock_semantic,
        "pattern_layer":   mock_pattern,
    }[name]
    with patch("agents.experience_writer.chromadb.PersistentClient", return_value=mock_client):
        from agents.experience_writer import write_experience
        write_experience(dict(MOCK_STATE))
    mock_episodic.add.assert_called_once()
