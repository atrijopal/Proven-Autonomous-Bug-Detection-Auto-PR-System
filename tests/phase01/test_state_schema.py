import pytest
from state_schema import (
    PipelineState, validate_state_preconditions, StateContractError, NODE_PRECONDITIONS
)


def make_empty_state() -> dict:
    return {k: None for k in PipelineState.__annotations__}


def test_validate_passes_when_all_fields_present():
    state = make_empty_state()
    state["repo_map"] = {"language": "python"}
    state["code_graph"] = {"nodes": [], "edges": []}
    state["findings"] = [{"id": "F1"}]
    validate_state_preconditions(state, "bug_investigator")


def test_validate_raises_when_field_missing():
    state = make_empty_state()
    state["findings"] = [{"id": "F1"}]
    with pytest.raises(StateContractError) as exc:
        validate_state_preconditions(state, "bug_investigator")
    assert "repo_map" in str(exc.value)
    assert "bug_investigator" in str(exc.value)


def test_validate_raises_when_field_is_none():
    state = make_empty_state()
    state["repo_map"] = None
    state["code_graph"] = {"nodes": []}
    state["findings"] = []
    with pytest.raises(StateContractError) as exc:
        validate_state_preconditions(state, "bug_investigator")
    assert "repo_map" in str(exc.value)


def test_validate_raises_when_field_is_empty_dict():
    state = make_empty_state()
    state["repo_map"] = {}
    state["code_graph"] = {"nodes": []}
    state["findings"] = []
    with pytest.raises(StateContractError) as exc:
        validate_state_preconditions(state, "bug_investigator")
    assert "repo_map" in str(exc.value)


def test_validate_unknown_node_passes():
    state = make_empty_state()
    validate_state_preconditions(state, "nonexistent_node")


def test_all_nodes_in_preconditions_are_valid_node_names():
    valid_nodes = {
        "bug_investigator", "witness_test_agent", "fix_agent",
        "selector", "adversary_agent", "pr_author", "decision_gate"
    }
    assert set(NODE_PRECONDITIONS.keys()) == valid_nodes
