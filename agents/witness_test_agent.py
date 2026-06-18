import logging
from pathlib import Path

from llm_cache import cached_complete
from llm_contracts import WitnessTestOutput, parse_agent_output
from llm_provider import LLMProvider
from prompts.registry import get_prompt
from state_schema import validate_state_preconditions
from tools.sandbox import run_tests_in_sandbox

logger = logging.getLogger("ps01.witness_test")
provider = LLMProvider("mistralai/codestral-22b")

MAX_WITNESS_REGENERATIONS = 3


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
    }
    state["decision"] = "ABSTAIN"
    return state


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
    Skips gracefully if the repo has no git history (latent defect or no .git).
    """
    try:
        import git
        repo = git.Repo(repo_path)
        commits = list(repo.iter_commits(paths=bug_file, max_count=5))
        if len(commits) < 2:
            return None, True  # no pre-bug commit → latent defect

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
    """Return ~30 lines around bug_line — never the full file."""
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
