from typing import TypedDict, Literal


class StateContractError(Exception):
    pass


class PipelineState(TypedDict):
    run_id:                  str
    repo_url:                str
    repo_map:                dict
    code_graph:              dict
    findings:                list
    current_bug:             dict
    witness_test:            dict
    candidates:              list
    selected_patch:          dict
    gates:                   dict
    adversary_results:       dict
    decision:                Literal["PR", "ISSUE", "ABSTAIN"] | None
    risk_level:              Literal["HIGH", "LOW"] | None
    evidence_chain:          dict
    experience_written:      bool
    mutation_gate_timed_out: bool
    retrieved_experiences:   list
    state_contract_errors:   list
    backtrack_count:         int
    retry_count:             int
    hitl3_required:          bool
    hitl3_survivors:         list
    rpb_results:             dict
    pr_url:                  str | None
    issue_url:               str | None


NODE_PRECONDITIONS: dict[str, list[str]] = {
    "bug_investigator":   ["repo_map", "code_graph", "findings"],
    "witness_test_agent": ["current_bug", "retrieved_experiences"],
    "fix_agent":          ["witness_test", "current_bug"],
    "selector":           ["candidates", "current_bug"],
    "adversary_agent":    ["selected_patch", "witness_test"],
    "pr_author":          ["evidence_chain", "gates"],
    "decision_gate":      ["gates", "risk_level", "selected_patch"],
}


def validate_state_preconditions(state: dict, at_node: str) -> None:
    required = NODE_PRECONDITIONS.get(at_node, [])
    # Use `is None` not truthiness: empty list/dict means upstream ran and found nothing,
    # which is valid. None means the upstream node never ran.
    missing = [k for k in required if state.get(k) is None]
    if missing:
        raise StateContractError(
            f"[{at_node}] received incomplete state. Missing: {missing}"
        )
