import logging
import subprocess
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from state_schema import PipelineState, validate_state_preconditions
from config import assert_env

assert_env()

logger = logging.getLogger("ps01.pipeline")
CHECKPOINT_DIR = tempfile.mkdtemp(prefix="ps01_checkpoints_")


# ── Phase 2 helpers ────────────────────────────────────────────────────────────

def collect_repo_nl(repo_path: str) -> dict:
    p = Path(repo_path)
    readme = ""
    for name in ("README.md", "README.rst", "README.txt", "README"):
        readme_file = p / name
        if readme_file.exists():
            readme = readme_file.read_text(errors="replace")
            break

    commit_messages: list[str] = []
    try:
        result = subprocess.run(
            ["git", "-C", str(p), "log", "--format=%B"],
            capture_output=True, text=True, timeout=10,
            encoding="utf-8", errors="replace",
        )
        if result.returncode == 0:
            commit_messages = [m for m in result.stdout.split("\x00") if m.strip()]
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    return {
        "readme": readme,
        "commit_messages": commit_messages,
        "issue_bodies": [],
        "pr_bodies": [],
    }


# ── Phase 2 nodes ──────────────────────────────────────────────────────────────

def parallel_init_node(state: PipelineState) -> PipelineState:
    from input_sanitiser import sanitise_repo_nl_content
    from agents.repo_mapper import run_repo_mapper
    from agents.static_analyzer import run_static_analyzer, rank_findings
    from agents.dep_analyzer import run_dep_analyzer

    raw_nl = collect_repo_nl(state["repo_url"])
    sanitised = sanitise_repo_nl_content(raw_nl)

    results = {}
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {
            executor.submit(run_repo_mapper, state["repo_url"], sanitised): "repo_mapper",
            executor.submit(run_static_analyzer, state["repo_url"]): "static_analyzer",
            executor.submit(run_dep_analyzer, state["repo_url"]): "dep_analyzer",
        }
        for future in as_completed(futures):
            key = futures[future]
            results[key] = future.result()

    state["repo_map"] = results["repo_mapper"]["repo_map"]
    state["code_graph"] = results["repo_mapper"]["code_graph"]
    state["findings"] = (
        results["static_analyzer"]["findings"] + results["dep_analyzer"]["findings"]
    )
    state["findings"] = rank_findings(state["findings"], state["code_graph"])
    return state


def bug_investigator_node(state: PipelineState) -> PipelineState:
    from agents.bug_investigator import run_bug_investigator
    return run_bug_investigator(state)


# ── Phase 3 nodes ──────────────────────────────────────────────────────────────

def witness_test_node(state: PipelineState) -> PipelineState:
    from agents.witness_test_agent import run_witness_test_agent
    return run_witness_test_agent(state)


def fix_agent_node(state: PipelineState) -> PipelineState:
    if state.get("decision") == "ABSTAIN":
        return state

    from agents.fix_agent import run_fix_agent
    from selector import rank_candidates

    state = run_fix_agent(state)
    bug_class = state["current_bug"].get("bug_type", state["current_bug"].get("type", "functional"))
    state["candidates"] = rank_candidates(state["candidates"], bug_class)
    return state


# ── Phase 4 nodes ──────────────────────────────────────────────────────────────

def mutation_gate_node(state: PipelineState) -> PipelineState:
    """G4: Run mutmut on selected_patch. MuTAP hardening loop if kill_rate < 80%."""
    if state.get("decision") == "ABSTAIN":
        return state
    candidate = state.get("selected_patch", {})
    if not candidate:
        return state
    from agents.witness_test_agent import run_g4_mutation_gate
    return run_g4_mutation_gate(state, candidate)


def rpb_scanner_node(state: PipelineState) -> PipelineState:
    """Run RPB Scanner after G4 passes. Generate semgrep rule and scan for siblings."""
    if state.get("decision") == "ABSTAIN":
        return state
    if not state.get("gates", {}).get("mutation", {}).get("passed", False):
        return state

    from tools.rpb_scanner import generate_semgrep_rule, run_rpb_scan, write_rule_to_chromadb

    bug = state["current_bug"]
    bug_type = bug.get("bug_type", "")
    patch = state.get("selected_patch", {})

    rule_yaml = generate_semgrep_rule(bug_type, bug, patch.get("patch_diff", ""))
    if rule_yaml:
        scan_result = run_rpb_scan(rule_yaml, state["repo_url"])
        write_rule_to_chromadb(bug_type, rule_yaml)
        state["rpb_results"] = scan_result
    else:
        state["rpb_results"] = {"sibling_count": 0, "instances": [], "rule_yaml": None}

    return state


def bounded_repair_loop_node(state: PipelineState) -> PipelineState:
    """
    Phase 4 repair loop: 3 rounds × 3 candidates.
    Gates checked per candidate: G2 (witness) → G3 (regression) → G4 (mutation) → G5 (dep check)
    On pass: RPB scan, set decision, return.
    On exhaustion: ABSTAIN.
    backtrack_count >= 2 overrides risk to HIGH.
    """
    from selector import next_best_unevaluated, rank_candidates
    from tools.patch_apply import (
        snapshot_repo, apply_patch, restore_checkpoint,
        cleanup_checkpoint, PatchApplicationError,
    )
    from tools.sandbox import run_tests_in_sandbox, run_full_suite_in_sandbox
    from tools.dep_check import check_dep_validity
    from agents.witness_test_agent import run_g4_mutation_gate
    from agents.fix_agent import run_fix_agent

    if state.get("decision") == "ABSTAIN":
        return state

    repo_path = state["repo_url"]
    MAX_ROUNDS = 3

    while state["retry_count"] < MAX_ROUNDS:
        # Retry rounds regenerate candidates; round 0 uses candidates from fix_agent_node
        if state["retry_count"] > 0:
            state = run_fix_agent(state)
            bug_class = state["current_bug"].get("bug_type", "functional")
            state["candidates"] = rank_candidates(state["candidates"], bug_class)

        while True:
            candidate = next_best_unevaluated(state["candidates"])
            if candidate is None:
                break

            checkpoint = snapshot_repo(repo_path, CHECKPOINT_DIR)

            try:
                apply_patch(repo_path, candidate["patch_diff"])
            except PatchApplicationError as e:
                logger.warning(f"Patch application failed: {e}")
                candidate["failed"] = True
                restore_checkpoint(repo_path, checkpoint)
                cleanup_checkpoint(checkpoint)
                state["backtrack_count"] += 1
                continue

            # G2: witness must be GREEN after fix
            witness = state["witness_test"]
            g2 = run_tests_in_sandbox(repo_path, witness.get("test_file", "tests/test_witness_ps01.py"))
            if not g2.passed:
                logger.info(f"G2 failed for strategy={candidate['strategy']}")
                candidate["failed"] = True
                restore_checkpoint(repo_path, checkpoint)
                cleanup_checkpoint(checkpoint)
                state["backtrack_count"] += 1
                continue

            # G3: full regression must pass
            g3 = run_full_suite_in_sandbox(repo_path)
            state["gates"]["regression"] = {"passed": g3.passed, "details": g3.stdout[:500]}
            if not g3.passed:
                logger.info(f"G3 regression failed for strategy={candidate['strategy']}")
                candidate["failed"] = True
                restore_checkpoint(repo_path, checkpoint)
                cleanup_checkpoint(checkpoint)
                state["backtrack_count"] += 1
                continue

            # G4: mutation gate (Phase 4)
            state = run_g4_mutation_gate(state, candidate)
            if state.get("hitl3_required"):
                cleanup_checkpoint(checkpoint)
                return state  # HITL 3 interrupt — routing handles it

            if not state["gates"]["mutation"]["passed"] and not state.get("mutation_gate_timed_out"):
                candidate["failed"] = True
                restore_checkpoint(repo_path, checkpoint)
                cleanup_checkpoint(checkpoint)
                state["backtrack_count"] += 1
                continue

            # G5: no hallucinated imports
            g5 = check_dep_validity(candidate["patch_diff"], repo_path)
            state["gates"]["dep_check"] = g5
            if not g5["passed"]:
                logger.info(f"G5 dep check failed: {g5['hallucinated']}")
                candidate["failed"] = True
                restore_checkpoint(repo_path, checkpoint)
                cleanup_checkpoint(checkpoint)
                state["backtrack_count"] += 1
                continue

            # All gates passed — RPB scan
            state = rpb_scanner_node(state)
            state["witness_test"]["validity_passed"] = True
            state["selected_patch"] = candidate
            cleanup_checkpoint(checkpoint)

            # backtrack_count >= 2 → HIGH risk override
            if state["backtrack_count"] >= 2:
                state["risk_level"] = "HIGH"

            state["decision"] = "PR" if state.get("risk_level") == "LOW" else "ISSUE"
            return state

        # All candidates exhausted — try next round
        state["retry_count"] += 1
        state["candidates"] = []

    state["decision"] = "ABSTAIN"
    return state


# ── Phase 5 stubs ─────────────────────────────────────────────────────────────

def adversary_node(state: PipelineState) -> PipelineState:
    """A6 Adversary Agent stub. Implemented in Phase 5."""
    return state


def pr_author_node(state: PipelineState) -> PipelineState:
    """A8 PR Author stub. Implemented in Phase 5."""
    return state


def human_approval_node(state: PipelineState) -> PipelineState:
    """HITL Point 1 — fires for HIGH risk."""
    return state


def human_abstention_node(state: PipelineState) -> PipelineState:
    """HITL Point 2 — fires on controlled abstention."""
    return state


def mutap_review_node(state: PipelineState) -> PipelineState:
    """HITL Point 3 — fires when MuTAP survivors remain after max iterations."""
    return state


# ── Conditional edges ─────────────────────────────────────────────────────────

def route_after_witness(state: PipelineState) -> str:
    if state.get("decision") == "ABSTAIN":
        return "human_abstention"
    return "fix_agent"


def route_after_repair(state: PipelineState) -> str:
    if state.get("hitl3_required"):
        return "mutap_review"
    decision = state.get("decision")
    if decision == "ABSTAIN":
        return "human_abstention"
    if state.get("risk_level") == "HIGH":
        return "human_approval"
    return "adversary"


def route_after_decision_gate(state: PipelineState) -> str:
    return "pr_author"


# ── Graph assembly ─────────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    graph = StateGraph(PipelineState)

    graph.add_node("parallel_init",    parallel_init_node)
    graph.add_node("bug_investigator", bug_investigator_node)
    graph.add_node("witness_test",     witness_test_node)
    graph.add_node("fix_agent",        fix_agent_node)
    graph.add_node("selector",         bounded_repair_loop_node)
    graph.add_node("adversary",        adversary_node)
    graph.add_node("pr_author",        pr_author_node)
    graph.add_node("human_approval",   human_approval_node)
    graph.add_node("human_abstention", human_abstention_node)
    graph.add_node("mutap_review",     mutap_review_node)

    graph.set_entry_point("parallel_init")

    graph.add_edge("parallel_init",    "bug_investigator")
    graph.add_edge("bug_investigator", "witness_test")

    graph.add_conditional_edges("witness_test", route_after_witness, {
        "fix_agent":        "fix_agent",
        "human_abstention": "human_abstention",
    })

    graph.add_edge("fix_agent", "selector")

    graph.add_conditional_edges("selector", route_after_repair, {
        "adversary":        "adversary",
        "human_approval":   "human_approval",
        "human_abstention": "human_abstention",
        "mutap_review":     "mutap_review",
    })

    graph.add_conditional_edges("adversary", route_after_decision_gate, {
        "pr_author":        "pr_author",
        "human_approval":   "human_approval",
        "human_abstention": "human_abstention",
    })

    graph.add_edge("human_approval",   "pr_author")
    graph.add_edge("pr_author",        END)
    graph.add_edge("human_abstention", END)
    graph.add_edge("mutap_review",     "fix_agent")

    return graph


# ── Public entry point ────────────────────────────────────────────────────────

def run_pipeline(
    repo_path: str,
    target_bug_id: str = None,
    target_file: str = None,
) -> PipelineState:
    initial_state: PipelineState = {
        "run_id":                  str(uuid.uuid4()),
        "repo_url":                repo_path,
        "repo_map":                {},
        "code_graph":              {},
        "findings":                [],
        "current_bug":             {},
        "witness_test":            {},
        "candidates":              [],
        "selected_patch":          {},
        "gates":                   {},
        "adversary_results":       {},
        "decision":                None,
        "risk_level":              None,
        "evidence_chain":          {},
        "experience_written":      False,
        "mutation_gate_timed_out": False,
        "retrieved_experiences":   [],
        "state_contract_errors":   [],
        "backtrack_count":         0,
        "retry_count":             0,
        "hitl3_required":          False,
        "hitl3_survivors":         [],
        "rpb_results":             {},
    }
    graph = build_graph()
    checkpointer = MemorySaver()
    compiled = graph.compile(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": initial_state["run_id"]}}
    result = compiled.invoke(initial_state, config)
    return result


if __name__ == "__main__":
    import sys
    repo = sys.argv[1] if len(sys.argv) > 1 else "demo/buggy_bank_api"
    state = run_pipeline(repo)
    print(f"Pipeline completed. Decision: {state['decision']}")
