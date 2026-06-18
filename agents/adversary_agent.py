import logging
from pathlib import Path

from llm_cache import cached_complete
from llm_provider import LLMProvider
from prompts.registry import get_prompt
from tools.sandbox import run_tests_in_sandbox
from state_schema import validate_state_preconditions

logger = logging.getLogger("ps01.adversary")
provider = LLMProvider("mistralai/codestral-22b")

ATTACK_NAMES = {
    "jwt_expiry_not_checked": [
        "boundary_check", "null_token", "type_coercion", "algorithm_none",
        "payload_manipulation", "concurrent_access", "downstream_null",
    ],
    "sql_injection": [
        "union_attack", "blind_injection", "type_coercion", "nested_query",
        "comment_injection", "null_byte", "second_order",
    ],
    "division_by_zero": [
        "zero_denominator", "float_precision", "negative_zero", "max_int",
        "concurrent_modification", "type_coercion", "nan_propagation",
    ],
}


def run_adversary_agent(state: dict) -> dict:
    validate_state_preconditions(state, "adversary_agent")

    bug = state["current_bug"]
    patch = state["selected_patch"]
    witness = state["witness_test"]
    repo_path = state["repo_url"]
    bug_type = bug.get("bug_type", "division_by_zero")

    attack_names = ATTACK_NAMES.get(bug_type, ATTACK_NAMES["division_by_zero"])

    role = get_prompt("adversary")
    prompt = (
        f"Bug type: {bug_type}\n"
        f"Bug file: {bug.get('bug_file', '')}\n"
        f"Bug line: {bug.get('bug_line', '')}\n"
        f"Causal chain: {bug.get('causal_chain', '')}\n"
        f"Patch diff:\n{patch.get('patch_diff', '')}\n"
        f"Witness test:\n{witness.get('test_code', '')}\n"
        f"Generate 7 adversarial pytest test functions with these names:\n"
        + "\n".join(f"- test_{n}" for n in attack_names)
        + "\nEach test should attempt to break the fix. Return a complete Python test module."
    )

    raw = cached_complete(provider, role, prompt)
    attack_module = _extract_code_block(raw)

    attack_file = _write_attack_file(repo_path, attack_module)

    sandbox_result = run_tests_in_sandbox(repo_path, attack_file, timeout=90)

    attack_results = _parse_attack_results(sandbox_result.stdout, attack_names)
    attacks_succeeded = sum(1 for r in attack_results if r["broke_fix"])

    state["adversary_results"] = {
        "attacks_executed":  len(attack_names),
        "attacks_succeeded": attacks_succeeded,
        "attack_results":    attack_results,
        "pytest_output":     sandbox_result.stdout,
        "model":             "mistralai/codestral-22b",
        "gate_passed":       (attacks_succeeded == 0),
    }
    state["gates"]["adversary"] = {
        "passed":  (attacks_succeeded == 0),
        "details": (
            f"{attacks_succeeded}/7 attacks broke the fix"
            if attacks_succeeded
            else "All 7 attacks failed — fix is robust"
        ),
    }
    return state


def _extract_code_block(raw: str) -> str:
    clean = raw.strip()
    if clean.startswith("```python"):
        clean = clean[9:]
    elif clean.startswith("```"):
        clean = clean[3:]
    if clean.endswith("```"):
        clean = clean[:-3]
    return clean.strip()


def _write_attack_file(repo_path: str, attack_module: str) -> str:
    attack_path = Path(repo_path) / "tests" / "test_adversary_ps01.py"
    attack_path.parent.mkdir(exist_ok=True)
    attack_path.write_text(attack_module)
    return "tests/test_adversary_ps01.py"


def _parse_attack_results(pytest_output: str, attack_names: list[str]) -> list[dict]:
    results = []
    for name in attack_names:
        passed_marker = (
            f"test_{name} PASSED" in pytest_output
            or f"PASSED tests/test_adversary_ps01.py::test_{name}" in pytest_output
        )
        failed_marker = (
            f"test_{name} FAILED" in pytest_output
            or f"FAILED tests/test_adversary_ps01.py::test_{name}" in pytest_output
        )
        broke_fix = passed_marker and not failed_marker
        results.append({
            "name":           name,
            "broke_fix":      broke_fix,
            "result":         "ATTACK_SUCCEEDED" if broke_fix else "ATTACK_FAILED",
            "pytest_summary": _extract_test_output(pytest_output, name),
        })
    return results


def _extract_test_output(pytest_output: str, test_name: str) -> str:
    lines = pytest_output.split("\n")
    relevant = []
    capturing = False
    for line in lines:
        if test_name in line:
            capturing = True
        if capturing:
            relevant.append(line)
        if capturing and (
            line.startswith("PASSED")
            or line.startswith("FAILED")
            or line.startswith("ERROR")
        ):
            break
    return "\n".join(relevant[:10])
