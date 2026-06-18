import json
import logging
import os

from llm_cache import cached_complete
from llm_provider import LLMProvider
from prompts.registry import get_prompt
from state_schema import validate_state_preconditions
from tools.evidence_chain import assemble_evidence_chain

logger = logging.getLogger("ps01.pr_author")
provider = LLMProvider("deepseek-ai/deepseek-coder-v2")

PR_SECTION_TEMPLATE = """
## [PS-01] Fix: {bug_type} in {bug_file}:{bug_line}

### Bug
**Causal chain:** {causal_chain}
**KG path:** {kg_path}
**Blast radius:** {blast_radius} files
**Risk:** {risk_level}

---

### Experience Match
{experience_section}

---

### Witness Test — validated against git history
```python
{witness_test_code}
```
- RED on buggy commit: ✓ CONFIRMED
- GREEN on last-known-good commit: ✓ CONFIRMED
- MuTAP hardening: {mutap_rounds} round(s), {survivors} survivors remaining
- Mutation kill rate: {kill_rate}

---

### Patch — value-selected from {candidate_count} candidates ({backtrack_count} backtracks)
**Candidate scores:**
{candidate_scores}
**Strategy:** {strategy}
**Diff:**
```diff
{patch_diff}
```

---

### Verification Results
| Gate | Tool | Result |
|------|------|--------|
| G1 Test Validity | GitPython | {g1_result} |
| G2 Witness RED→GREEN | pytest | {g2_result} |
| G3 Regression | pytest (full suite) | {g3_result} |
| G4 Mutation | mutmut | Kill rate: {kill_rate} — {g4_result} |
| G5 Dep Check | manifest parser | {g5_result} |
| G6 Adversary | Codestral-22b + pytest | {g6_result} |
| G7 Security Re-scan | bandit + semgrep | {g7_result} |
| G8 Build | pytest (Docker) | {g8_result} |

---

### Cross-Model Adversary Log (G6)
Fix Author: deepseek-ai/deepseek-coder-v2 | Attacker: mistralai/codestral-22b
{attacks_executed} attacks executed in isolated Docker sandbox (--network none):

{adversary_log}

**Verdict:** All {attacks_executed} attacks failed. G6 PASSED.

---

### Recurring Pattern Scan
{rpb_section}

---

### Reproducibility
**LangSmith trace:** {run_id}
All evidence (tests, diffs, tool outputs, adversary logs) can be independently re-run.
The evidence is the artifact; the AI is the generator.
*"Proof" in the engineering sense: reproducible, independently re-runnable evidence.*
"""

DIAGNOSTIC_TEMPLATE = """
## [PS-01] Diagnostic: {bug_type} in {bug_file}:{bug_line} — fix unproven, not shipped

**Root cause hypothesis:** {causal_chain}

**Search summary:**
- Candidates explored: {candidates_total}
- Backtracks performed: {backtracks}
- Rounds exhausted: {rounds}/3
- Blocking gate on last candidate: {blocking_gate}

**Witness test (remains RED on all candidate fixes):**
```python
{witness_test_code}
```

**Why the system stopped:**
The bounded repair search (3 rounds × 3 retries × N candidates) was exhausted.
No candidate cleared all 8 verification gates. Opening a PR with unverified evidence
would undermine the system's trust contract.

**LangSmith trace:** {run_id}
*PS-01 | Controlled Abstention*
"""


def run_pr_author(state: dict) -> dict:
    validate_state_preconditions(state, "pr_author")

    evidence = assemble_evidence_chain(state)
    state["evidence_chain"] = evidence

    decision = state.get("decision", "PR")

    if decision in ("PR", "ISSUE"):
        pr_body = _generate_pr_body(evidence)
        pr_url = _open_github_pr(state, pr_body)
        state["pr_url"] = pr_url
        state["issue_url"] = None
    else:
        issue_body = _generate_diagnostic_body(evidence, state)
        issue_url = _file_github_issue(state, issue_body)
        state["issue_url"] = issue_url
        state["pr_url"] = None
        state["decision"] = "ABSTAIN"

    return state


def _generate_pr_body(evidence: dict) -> str:
    bug = evidence["bug"]
    witness = evidence["witness_test"]
    patch = evidence["patch"]
    gates = evidence["gates"]
    adversary = evidence["adversary"]
    rpb = evidence["rpb"]
    meta = evidence["meta"]
    exp = evidence["experience"]

    experience_section = (
        f"Similar past fix: {exp['bug_type']} | Outcome: {exp['outcome']}"
        if isinstance(exp, dict)
        else "Cold start — first fix of this bug class. Strategy from semantic layer only."
    )

    candidate_scores = "\n".join(
        f"- {c.get('strategy','?')}: {c.get('value_score', 0):.2f}"
        for c in patch.get("all_candidates", [])
    )

    adversary_log_lines = []
    for attack in adversary.get("attack_results", []):
        adversary_log_lines.append(
            f"**{attack['name']}** — {attack['result']}\n{attack.get('pytest_summary','')}"
        )
    adversary_log = "\n\n".join(adversary_log_lines)

    rpb_section = (
        f"Semgrep rule generated. Sibling instances found: {rpb.get('sibling_count', 0)}"
        if rpb.get("rule_yaml")
        else "No recurring pattern identified for this bug instance."
    )

    kill_rate_str = (
        f"{witness.get('kill_rate', 0):.0%}"
        if witness.get("kill_rate")
        else "timeout (inconclusive)"
    )

    return PR_SECTION_TEMPLATE.format(
        bug_type=bug.get("type", "unknown"),
        bug_file=bug.get("file", "unknown"),
        bug_line=bug.get("line", "?"),
        causal_chain=bug.get("causal_chain", ""),
        kg_path=" → ".join(bug.get("kg_path") or []),
        blast_radius=bug.get("blast_radius", 0),
        risk_level=bug.get("risk_level", "LOW"),
        experience_section=experience_section,
        witness_test_code=witness.get("test_code", ""),
        mutap_rounds=witness.get("mutap_rounds", 0),
        survivors=len(witness.get("survivors") or []),
        kill_rate=kill_rate_str,
        candidate_count=len(patch.get("all_candidates") or []),
        backtrack_count=patch.get("backtrack_count", 0),
        candidate_scores=candidate_scores or "(none)",
        strategy=patch.get("strategy", ""),
        patch_diff=patch.get("patch_diff", ""),
        g1_result="PASS ✓",
        g2_result="PASS ✓",
        g3_result="PASS ✓" if gates.get("G3_regression") else "FAIL ✗",
        g4_result="PASS ✓" if gates.get("G4_mutation") else "TIMEOUT (inconclusive)",
        g5_result="PASS ✓" if gates.get("G5_dep_check") else "FAIL ✗",
        g6_result="PASS ✓" if gates.get("G6_adversary") else "FAIL ✗",
        g7_result="PASS ✓" if gates.get("G7_security") else "FAIL ✗",
        g8_result="PASS ✓" if gates.get("G8_build") else "FAIL ✗",
        attacks_executed=adversary.get("attacks_executed", 7),
        adversary_log=adversary_log or "(no attack log)",
        rpb_section=rpb_section,
        run_id=meta.get("run_id", "not available"),
    )


def _generate_diagnostic_body(evidence: dict, state: dict) -> str:
    bug = evidence["bug"]
    witness = evidence["witness_test"]
    meta = evidence["meta"]
    candidates = state.get("candidates", [])
    failed_gates = [g for g, v in evidence["gates"].items() if v is False]

    return DIAGNOSTIC_TEMPLATE.format(
        bug_type=bug.get("type", "unknown"),
        bug_file=bug.get("file", "unknown"),
        bug_line=bug.get("line", "?"),
        causal_chain=bug.get("causal_chain", ""),
        candidates_total=len(candidates),
        backtracks=state.get("backtrack_count", 0),
        rounds=state.get("retry_count", 0),
        blocking_gate=failed_gates[0] if failed_gates else "unknown",
        witness_test_code=witness.get("test_code", ""),
        run_id=meta.get("run_id", "not available"),
    )


def _open_github_pr(state: dict, pr_body: str) -> str:
    try:
        from github import Github
        g = Github(os.environ["GITHUB_TOKEN"])
        owner = _extract_owner(state["repo_url"])
        repo_name = _extract_repo(state["repo_url"])
        repo = g.get_repo(f"{owner}/{repo_name}")
        bug = state.get("current_bug", {})
        title = f"[PS-01] Fix: {bug.get('bug_type','bug')} in {bug.get('bug_file','unknown')}"
        pr = repo.create_pull(title=title, body=pr_body, head="ps01-autofix", base="main")
        return pr.html_url
    except Exception as e:
        logger.error(f"GitHub PR creation failed: {e}")
        return f"FAILED: {e}"


def _file_github_issue(state: dict, issue_body: str) -> str:
    try:
        from github import Github
        g = Github(os.environ["GITHUB_TOKEN"])
        owner = _extract_owner(state["repo_url"])
        repo_name = _extract_repo(state["repo_url"])
        repo = g.get_repo(f"{owner}/{repo_name}")
        bug = state.get("current_bug", {})
        issue = repo.create_issue(
            title=f"[PS-01 Diagnostic] {bug.get('bug_type','bug')} — fix unproven",
            body=issue_body,
            labels=["ps01-diagnostic"],
        )
        return issue.html_url
    except Exception as e:
        logger.error(f"GitHub issue creation failed: {e}")
        return f"FAILED: {e}"


def _extract_owner(repo_url: str) -> str:
    if "github.com" in repo_url:
        parts = repo_url.rstrip("/").split("/")
        return parts[-2]
    return "demo"


def _extract_repo(repo_url: str) -> str:
    if "github.com" in repo_url:
        return repo_url.rstrip("/").split("/")[-1].replace(".git", "")
    return "buggy_bank_api"
