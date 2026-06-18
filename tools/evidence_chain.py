def assemble_evidence_chain(state: dict) -> dict:
    """Assemble the complete evidence chain dict that A8 PR Author reads."""
    bug = state.get("current_bug", {})
    witness = state.get("witness_test", {})
    patch = state.get("selected_patch", {})
    gates = state.get("gates", {})
    adversary = state.get("adversary_results", {})
    experiences = state.get("retrieved_experiences", [])
    rpb = state.get("rpb_results", {})

    experience_match = None
    if experiences:
        top = experiences[0]
        meta = top.get("metadata", {})
        experience_match = {
            "bug_type":     meta.get("bug_type", "unknown"),
            "fix_strategy": meta.get("fix_strategy", ""),
            "outcome":      meta.get("outcome", "unknown"),
        }

    return {
        "bug": {
            "type":         bug.get("bug_type"),
            "file":         bug.get("bug_file"),
            "line":         bug.get("bug_line"),
            "causal_chain": bug.get("causal_chain"),
            "kg_path":      bug.get("kg_path", []),
            "blast_radius": bug.get("blast_radius"),
            "risk_level":   state.get("risk_level"),
        },
        "experience": experience_match or "cold_start",
        "witness_test": {
            "test_code":     witness.get("test_code"),
            "red_on_buggy":  witness.get("red_on_buggy"),
            "green_on_good": witness.get("green_on_good"),
            "kill_rate":     witness.get("kill_rate"),
            "mutap_rounds":  witness.get("mutap_rounds"),
            "survivors":     witness.get("survivors", []),
        },
        "patch": {
            "strategy":            patch.get("strategy"),
            "patch_diff":          patch.get("patch_diff"),
            "estimated_kill_rate": patch.get("estimated_kill_rate"),
            "actual_kill_rate":    patch.get("actual_kill_rate"),
            "value_score":         patch.get("value_score"),
            "backtrack_count":     state.get("backtrack_count", 0),
            "all_candidates":      state.get("candidates", []),
        },
        "gates": {
            "G1_test_validity": gates.get("regression", {}).get("passed"),
            "G2_witness":       witness.get("validity_passed"),
            "G3_regression":    gates.get("regression", {}).get("passed"),
            "G4_mutation":      gates.get("mutation", {}).get("passed"),
            "G4_kill_rate":     gates.get("mutation", {}).get("kill_rate"),
            "G5_dep_check":     gates.get("dep_check", {}).get("passed"),
            "G6_adversary":     gates.get("adversary", {}).get("passed"),
            "G7_security":      gates.get("security", {}).get("passed"),
            "G8_build":         gates.get("build", {}).get("passed"),
        },
        "adversary": {
            "model":             adversary.get("model", "mistralai/codestral-22b"),
            "attacks_executed":  adversary.get("attacks_executed", 0),
            "attacks_succeeded": adversary.get("attacks_succeeded", 0),
            "attack_results":    adversary.get("attack_results", []),
            "pytest_output":     adversary.get("pytest_output", ""),
        },
        "rpb": {
            "sibling_count": rpb.get("sibling_count", 0),
            "instances":     rpb.get("instances", []),
            "rule_yaml":     rpb.get("rule_yaml"),
        },
        "meta": {
            "run_id":  state.get("run_id"),
            "repo_url": state.get("repo_url"),
        },
    }
