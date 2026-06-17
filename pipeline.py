import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from state_schema import PipelineState, validate_state_preconditions
from config import assert_env

assert_env()


# ── Phase 2 nodes ──────────────────────────────────────────────────────────────

def collect_repo_nl(repo_path: str) -> dict:
    """Best-effort collection of natural-language repo content for T0 sanitisation.
    No GitHub API calls in Phase 2 — issues/PRs are out of scope until later phases.
    """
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


def parallel_init_node(state: PipelineState) -> PipelineState:
    """T0 sanitiser (sync, first) then A1 Repo Mapper + A2 Static Analyzer +
    Dependency Analyzer in parallel. Replaces the repo_mapper/static_analyzer stubs.
    """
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
    """A3 Bug Investigator — ChromaDB retrieval + causal chain reasoning."""
    from agents.bug_investigator import run_bug_investigator
    return run_bug_investigator(state)


def witness_test_node(state: PipelineState) -> PipelineState:
    """A3 Witness-Test Agent stub. Implemented in Phase 3."""
    return state


def fix_agent_node(state: PipelineState) -> PipelineState:
    """A4 Fix Agent stub. Implemented in Phase 3."""
    return state


def selector_node(state: PipelineState) -> PipelineState:
    """A5 Selector — selector.py is implemented. Node wires it in Phase 3."""
    return state


def adversary_node(state: PipelineState) -> PipelineState:
    """A6 Adversary Agent stub. Implemented in Phase 5."""
    return state


def pr_author_node(state: PipelineState) -> PipelineState:
    """A8 PR Author stub. Implemented in Phase 5."""
    return state


def human_approval_node(state: PipelineState) -> PipelineState:
    """HITL Point 1 stub — fires for HIGH risk decisions."""
    return state


def human_abstention_node(state: PipelineState) -> PipelineState:
    """HITL Point 2 stub — fires for controlled abstention."""
    return state


def mutap_review_node(state: PipelineState) -> PipelineState:
    """HITL Point 3 stub — fires when MuTAP survivors remain."""
    return state


# ── Conditional edge stubs ────────────────────────────────────────────────────

def route_after_witness(state: PipelineState) -> str:
    """Phase 3 will implement real routing. Stub routes to fix_agent."""
    return "fix_agent"


def route_after_decision_gate(state: PipelineState) -> str:
    """Phase 5 will implement real routing. Stub routes to pr_author."""
    return "pr_author"


# ── Graph assembly ─────────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    graph = StateGraph(PipelineState)

    graph.add_node("parallel_init",    parallel_init_node)
    graph.add_node("bug_investigator", bug_investigator_node)
    graph.add_node("witness_test",     witness_test_node)
    graph.add_node("fix_agent",        fix_agent_node)
    graph.add_node("selector",         selector_node)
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
        "mutap_review":     "mutap_review",
        "human_abstention": "human_abstention",
    })
    graph.add_edge("fix_agent",  "selector")
    graph.add_edge("selector",   "adversary")
    graph.add_conditional_edges("adversary", route_after_decision_gate, {
        "pr_author":        "pr_author",
        "human_approval":   "human_approval",
        "fix_agent":        "fix_agent",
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
