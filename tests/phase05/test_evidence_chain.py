from tools.evidence_chain import assemble_evidence_chain

FULL_STATE = {
    "run_id": "test-123", "repo_url": "demo/buggy_bank_api",
    "current_bug": {
        "bug_type": "jwt_expiry_not_checked", "bug_file": "src/middleware.py",
        "bug_line": 9, "causal_chain": "JWT not checked", "kg_path": ["a", "b"],
        "blast_radius": 3,
    },
    "risk_level": "HIGH",
    "witness_test": {
        "test_code": "def test(): pass", "red_on_buggy": True,
        "green_on_good": True, "kill_rate": 0.91, "mutap_rounds": 2, "survivors": [],
    },
    "selected_patch": {
        "strategy": "contract_enforcement", "patch_diff": "diff",
        "estimated_kill_rate": 0.7, "actual_kill_rate": 0.91,
        "value_score": 0.88, "backtrack_count": 1,
    },
    "candidates": [], "retrieved_experiences": [],
    "gates": {
        "regression": {"passed": True}, "dep_check": {"passed": True},
        "mutation": {"passed": True, "kill_rate": 0.91},
        "adversary": {"passed": True}, "security": {"passed": True}, "build": {"passed": True},
    },
    "adversary_results": {
        "attacks_executed": 7, "attacks_succeeded": 0,
        "attack_results": [], "pytest_output": "7 failed", "model": "codestral",
    },
    "rpb_results": {"sibling_count": 0, "instances": [], "rule_yaml": None},
}


def test_all_required_keys_present():
    chain = assemble_evidence_chain(FULL_STATE)
    required = ["bug", "experience", "witness_test", "patch", "gates", "adversary", "rpb", "meta"]
    for key in required:
        assert key in chain, f"Missing key: {key}"


def test_meta_has_run_id():
    chain = assemble_evidence_chain(FULL_STATE)
    assert chain["meta"]["run_id"] == "test-123"


def test_gate_results_present():
    chain = assemble_evidence_chain(FULL_STATE)
    gates = chain["gates"]
    for gate in ["G3_regression", "G4_mutation", "G6_adversary", "G7_security", "G8_build"]:
        assert gate in gates


def test_cold_start_when_no_experiences():
    state = {**FULL_STATE, "retrieved_experiences": []}
    chain = assemble_evidence_chain(state)
    assert chain["experience"] == "cold_start"
