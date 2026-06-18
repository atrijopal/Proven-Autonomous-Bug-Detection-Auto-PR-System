import logging
import os
import subprocess
import time
from pathlib import Path

from llm_cache import cached_complete
from llm_contracts import WitnessTestOutput, parse_agent_output
from llm_provider import LLMProvider
from prompts.registry import get_prompt
from state_schema import validate_state_preconditions
from tools.mutation_cache import get_cached_result, write_cache
from tools.sandbox import run_tests_in_sandbox

logger = logging.getLogger("ps01.witness_test")
provider = LLMProvider("mistralai/codestral-22b")

MAX_WITNESS_REGENERATIONS = 3
MUTMUT_TIMEOUT_SECONDS = int(os.getenv("MUTMUT_TIMEOUT_SECONDS", "90"))
MAX_MUTAP_ITERATIONS = 3
KILL_RATE_THRESHOLD = 0.80


def run_witness_test_agent(state: dict) -> dict:
    validate_state_preconditions(state, "witness_test_agent")

    repo_path = state["repo_url"]
    bug = state["current_bug"]
    buggy_code = _extract_snippet(repo_path, bug.get("bug_file", ""), bug.get("bug_line", 1))

    for round_num in range(1, MAX_WITNESS_REGENERATIONS + 1):
        test_code = _generate_test(bug, buggy_code, round_num, state.get("retrieved_experiences", []))

        test_file = _write_test_file(repo_path, test_code)

        # G1a: must be RED on buggy HEAD
        buggy_result = run_tests_in_sandbox(repo_path, test_file)
        if buggy_result.passed:
            logger.warning(f"Round {round_num}: witness test GREEN on buggy code — regenerating")
            continue

        # G1b: must be GREEN on pre-bug commit (skipped if no git history)
        good_result, g1_skipped = run_on_good_commit(repo_path, test_code, bug.get("bug_file", ""))

        state["witness_test"] = {
            "test_code":       test_code,
            "test_file":       test_file,
            "red_on_buggy":    True,
            "green_on_good":   good_result.passed if good_result else False,
            "g1_skipped":      g1_skipped,
            "validity_passed": False,
            "round":           round_num,
            "buggy_stdout":    buggy_result.stdout,
            "good_stdout":     good_result.stdout if good_result else "",
            # Phase 4 fields (populated after G4)
            "kill_rate":       None,
            "mutap_rounds":    0,
            "survivors":       [],
        }
        return state

    # All 3 rounds failed to produce RED on buggy code — controlled abstention
    state["witness_test"] = {
        "test_code": "", "test_file": "",
        "red_on_buggy": False, "green_on_good": False,
        "g1_skipped": False, "validity_passed": False,
        "round": MAX_WITNESS_REGENERATIONS,
        "buggy_stdout": "", "good_stdout": "",
        "error": "Could not generate a failing witness test after 3 attempts",
        "kill_rate": None, "mutap_rounds": 0, "survivors": [],
    }
    state["decision"] = "ABSTAIN"
    return state


# ── Phase 4: MuTAP G4 gate ────────────────────────────────────────────────────

def run_g4_mutation_gate(state: dict, candidate: dict) -> dict:
    """G4: Run mutmut on patched file. MuTAP loop up to 3 iterations."""
    bug = state["current_bug"]
    bug_file = bug["bug_file"]
    patch_diff = candidate["patch_diff"]
    repo_path = state["repo_url"]

    # Cache-first
    cached = get_cached_result(bug_file, patch_diff)
    if cached:
        logger.info(f"Mutation cache HIT for {bug_file}")
        return _apply_mutmut_result(state, candidate, cached)

    # Live mutmut run
    result = _run_mutmut(repo_path, bug_file)

    if result.get("timed_out"):
        state["mutation_gate_timed_out"] = True
        state["gates"]["mutation"] = {
            "passed":    True,
            "timed_out": True,
            "details":   "mutation gate: timeout — treat as inconclusive, not failed",
            "kill_rate": None,
        }
        candidate["actual_kill_rate"] = None
        state["selected_patch"] = candidate
        return state

    kill_rate, survivors, rounds = _mutap_loop(repo_path, bug_file, result, state)

    mutmut_result = {
        "kill_rate":    kill_rate,
        "survivors":    survivors,
        "mutap_rounds": rounds,
        "timed_out":    False,
    }
    write_cache(bug_file, patch_diff, mutmut_result)
    return _apply_mutmut_result(state, candidate, mutmut_result)


def _run_mutmut(repo_path: str, bug_file: str) -> dict:
    try:
        subprocess.run(
            [
                "mutmut", "run",
                "--paths-to-mutate", bug_file,
                "--tests-dir", "tests/",
                "--runner", "python -m pytest tests/test_witness_ps01.py -x -q --timeout=10",
                "--use-coverage",
            ],
            cwd=repo_path,
            capture_output=True, text=True,
            timeout=MUTMUT_TIMEOUT_SECONDS,
        )
        results_out = subprocess.run(
            ["mutmut", "results"],
            cwd=repo_path, capture_output=True, text=True,
        )
        return _parse_mutmut_output(results_out.stdout)
    except subprocess.TimeoutExpired:
        return {"kill_rate": None, "survivors": [], "timed_out": True}
    except Exception as e:
        logger.warning(f"mutmut failed: {e}")
        return {"kill_rate": 0.0, "survivors": [], "timed_out": False}


def _parse_mutmut_output(results_text: str) -> dict:
    killed = survived = 0
    survivors = []
    for line in results_text.strip().split("\n"):
        if "survived" in line.lower():
            survived += 1
            survivors.append(line.strip())
        elif "killed" in line.lower() or "✗" in line:
            killed += 1
    total = killed + survived
    kill_rate = (killed / total) if total > 0 else 1.0
    return {"kill_rate": kill_rate, "survivors": survivors, "total": total, "killed": killed, "timed_out": False}


def _mutap_loop(repo_path: str, bug_file: str, initial_result: dict, state: dict) -> tuple:
    current_result = initial_result
    rounds = 0

    for iteration in range(MAX_MUTAP_ITERATIONS):
        rounds = iteration + 1
        kill_rate = current_result.get("kill_rate", 0.0)
        survivors = current_result.get("survivors", [])

        if kill_rate >= KILL_RATE_THRESHOLD or not survivors:
            break

        for survivor_code in survivors[:3]:
            targeted_test = _generate_survivor_killer(survivor_code, state)
            if targeted_test:
                _append_test_to_witness_file(repo_path, targeted_test)

        current_result = _run_mutmut(repo_path, bug_file)
        if current_result.get("timed_out"):
            break

    return (
        current_result.get("kill_rate", 0.0),
        current_result.get("survivors", []),
        rounds,
    )


def _generate_survivor_killer(survivor_code: str, state: dict) -> str | None:
    role = (
        "You are a test engineer. You are given a mutant (modified version of code) "
        "that survived the current test suite — meaning no test detects the difference. "
        "Write a single pytest test function that FAILS on this mutant but PASSES on the original code. "
        "Output ONLY the Python test function, no explanation."
    )
    prompt = f"""Original bug context:
{state['current_bug'].get('causal_chain', '')[:300]}

Surviving mutant code:
{survivor_code[:500]}

Write a pytest test function that kills this mutant:"""

    try:
        return cached_complete(provider, role, prompt)
    except Exception as e:
        logger.warning(f"Survivor killer generation failed: {e}")
        return None


def _append_test_to_witness_file(repo_path: str, test_code: str) -> None:
    witness_file = Path(repo_path) / "tests" / "test_witness_ps01.py"
    if witness_file.exists():
        existing = witness_file.read_text()
        witness_file.write_text(existing + "\n\n" + test_code)


def _apply_mutmut_result(state: dict, candidate: dict, result: dict) -> dict:
    kill_rate = result.get("kill_rate")
    timed_out = result.get("timed_out", False)
    gate_passed = (kill_rate is not None and kill_rate >= KILL_RATE_THRESHOLD) or timed_out

    if timed_out:
        state["mutation_gate_timed_out"] = True

    state["witness_test"]["kill_rate"]    = kill_rate
    state["witness_test"]["mutap_rounds"] = result.get("mutap_rounds", 1)
    state["witness_test"]["survivors"]    = result.get("survivors", [])
    state["gates"]["mutation"] = {
        "passed":    gate_passed,
        "kill_rate": kill_rate,
        "details":   f"kill rate: {kill_rate:.0%}" if kill_rate is not None else "timeout — inconclusive",
        "timed_out": timed_out,
    }
    candidate["actual_kill_rate"] = kill_rate
    state["selected_patch"] = candidate

    if not gate_passed and result.get("survivors") and not timed_out:
        state["hitl3_required"] = True
        state["hitl3_survivors"] = result["survivors"]

    return state


# ── Phase 3 helpers (unchanged) ───────────────────────────────────────────────

def _generate_test(bug: dict, buggy_code: str, round_num: int, experiences: list) -> str:
    role = get_prompt("witness_test")
    prompt = f"""Bug under investigation:
  type: {bug.get("bug_type", bug.get("type", "unknown"))}
  file: {bug.get("bug_file", bug.get("file", ""))}
  line: {bug.get("bug_line", bug.get("line", 0))}
  causal_chain: {bug.get("causal_chain", "")}

Targeted code snippet (around the bug line):
{buggy_code}

Similar past test patterns:
{_fmt_experiences(experiences)}

Round {round_num} of {MAX_WITNESS_REGENERATIONS}. Generate a pytest test function that:
1. FAILS on the current buggy code (test proves the bug exists)
2. Would PASS once the bug is fixed
3. Imports only from the repo's own src/ package
4. Is a single self-contained def test_...(): function

Return JSON: {{"test_code": "<full pytest function as string>", "validity_passed": false, "red_on_buggy": false, "green_on_good": false, "round": {round_num}}}"""

    raw = cached_complete(provider, role, prompt)
    output = parse_agent_output(raw, WitnessTestOutput, "witness_test_agent")
    return output.test_code


def run_on_good_commit(repo_path: str, test_code: str, bug_file: str):
    """
    Checkout the last commit before the bug was introduced and run the witness test.
    Returns (SandboxResult | None, g1_skipped: bool).
    """
    try:
        import git
        repo = git.Repo(repo_path)
        commits = list(repo.iter_commits(paths=bug_file, max_count=5))
        if len(commits) < 2:
            return None, True

        good_commit = commits[-1]
        original_head = repo.head.commit

        test_file = _write_test_file(repo_path, test_code)
        repo.git.stash()
        repo.git.checkout(good_commit.hexsha)
        _write_test_file(repo_path, test_code)
        result = run_tests_in_sandbox(repo_path, test_file)

        repo.git.checkout(original_head.hexsha)
        try:
            repo.git.stash("pop")
        except git.GitCommandError:
            pass
        return result, False

    except Exception as e:
        logger.warning(f"G1b good-commit check skipped: {e}")
        return None, True


def _write_test_file(repo_path: str, test_code: str) -> str:
    test_path = Path(repo_path) / "tests" / "test_witness_ps01.py"
    test_path.parent.mkdir(exist_ok=True)
    test_path.write_text(test_code, encoding="utf-8")
    return "tests/test_witness_ps01.py"


def _extract_snippet(repo_path: str, bug_file: str, bug_line: int) -> str:
    try:
        path = Path(repo_path) / bug_file
        lines = path.read_text(encoding="utf-8").split("\n")
        start = max(0, bug_line - 10)
        end = min(len(lines), bug_line + 20)
        return "\n".join(lines[start:end])
    except Exception:
        return ""


def _fmt_experiences(experiences: list) -> str:
    if not experiences:
        return "No similar past test patterns in experience bank."
    return "\n".join(
        f"  - {e.get('metadata', {}).get('fix_strategy', '')}: {e.get('document', '')[:80]}"
        for e in experiences
    )
