import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from llm_cache import cached_complete
from llm_contracts import FixAgentOutput, parse_agent_output
from llm_provider import LLMProvider
from prompts.registry import get_prompt
from state_schema import validate_state_preconditions
from tools.dep_check import check_dep_validity

logger = logging.getLogger("ps01.fix_agent")
provider = LLMProvider("deepseek-ai/deepseek-coder-v2")

STRATEGIES = ["defensive", "input_validation", "contract_enforcement"]


def run_fix_agent(state: dict) -> dict:
    validate_state_preconditions(state, "fix_agent")

    bug = state["current_bug"]
    witness = state["witness_test"]
    experiences = state.get("retrieved_experiences", [])
    repo_path = state["repo_url"]
    buggy_code = _extract_snippet(
        repo_path,
        bug.get("bug_file", bug.get("file", "")),
        bug.get("bug_line", bug.get("line", 1)),
    )

    candidates = []
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {
            executor.submit(
                _generate_candidate, strategy, bug, buggy_code, witness, experiences, repo_path
            ): strategy
            for strategy in STRATEGIES
        }
        results = {}
        for future in as_completed(futures):
            strategy = futures[future]
            try:
                results[strategy] = future.result()
            except Exception as e:
                logger.warning(f"Strategy {strategy} generation failed: {e}")
                results[strategy] = {
                    "strategy": strategy, "patch_diff": "",
                    "estimated_kill_rate": 0.0, "test_alignment": 0.0,
                    "blast_radius_norm": 1.0, "dep_validity": 0.0,
                    "failed": True, "value_score": None, "actual_kill_rate": None,
                }

    for strategy in STRATEGIES:
        candidates.append(results[strategy])

    state["candidates"] = candidates
    return state


def _generate_candidate(
    strategy: str, bug: dict, buggy_code: str,
    witness: dict, experiences: list, repo_path: str,
) -> dict:
    role = get_prompt("fix_agent")
    bug_file = bug.get("bug_file", bug.get("file", ""))
    prompt = f"""Strategy: {strategy}

Bug:
  type: {bug.get("bug_type", bug.get("type", "unknown"))}
  file: {bug_file}
  line: {bug.get("bug_line", bug.get("line", 0))}
  causal_chain: {bug.get("causal_chain", "")}

Buggy code snippet:
{buggy_code}

Witness test (must pass after your fix):
{witness.get("test_code", "")}

Similar past repairs:
{_fmt_experiences(experiences)}

Generate a UNIFIED DIFF patch using the {strategy} strategy.
The diff must:
- Have correct --- a/<file> and +++ b/<file> headers
- Be applicable with `patch -p1` from the repo root
- Fix ONLY the specific bug, not unrelated code
- Not introduce new dependencies unless in requirements.txt

Return JSON:
{{
  "candidates": [{{
    "strategy": "{strategy}",
    "patch_diff": "<unified diff string>",
    "estimated_kill_rate": <0.0-1.0 float>,
    "test_alignment": <0.0-1.0 float>,
    "blast_radius_norm": <0.0-1.0 float>,
    "dep_validity": 1.0,
    "failed": false,
    "value_score": null
  }}],
  "strategy_used": "{strategy}"
}}"""

    raw = cached_complete(provider, role, prompt)
    output = parse_agent_output(raw, FixAgentOutput, "fix_agent")

    c = output.candidates[0] if output.candidates else {
        "strategy": strategy, "patch_diff": "", "failed": True,
    }

    c["strategy"] = strategy
    if "kill_rate" in c and "estimated_kill_rate" not in c:
        c["estimated_kill_rate"] = c.pop("kill_rate")
    elif "estimated_kill_rate" not in c:
        c["estimated_kill_rate"] = 0.5
    c.pop("kill_rate", None)

    c.setdefault("test_alignment", 0.5)
    c.setdefault("blast_radius_norm", 0.2)
    c.setdefault("dep_validity", 1.0)
    c.setdefault("failed", False)
    c["value_score"] = None
    c["actual_kill_rate"] = None

    if c.get("patch_diff"):
        dep_result = check_dep_validity(c["patch_diff"], repo_path)
        c["dep_validity"] = 1.0 if dep_result["passed"] else 0.0

    return c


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
        return "No similar past fixes in experience bank."
    return "\n".join(
        f"  - {e.get('metadata', {}).get('bug_type', '')}: {e.get('metadata', {}).get('fix_strategy', '')}"
        for e in experiences
    )
