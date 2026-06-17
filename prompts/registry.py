import os
import logging
from typing import Any

logger = logging.getLogger("ps01.prompts")

PROMPT_REGISTRY: dict[str, str] = {
    "repo_mapper":               "repo-mapper",
    "bug_investigator":          "bug-investigator",
    "bug_investigator_security": "bug-investigator-security",
    "witness_test":              "witness-test",
    "fix_agent":                 "fix-agent",
    "adversary":                 "adversary",
    "pr_author":                 "pr-author",
}

# Fallback hardcoded prompts (RISK-04 mitigation — used if LangSmith Hub is down)
HARDCODED_PROMPTS: dict[str, str] = {
    "repo_mapper": (
        "You are a repository mapper agent. Analyse the provided repository structure "
        "and return a JSON object with: language, framework, modules (list), "
        "entry_points (list), api_endpoints (list), db_interactions (list)."
    ),
    "bug_investigator": (
        "You are a bug investigation agent. Given a list of static analysis findings "
        "and a code graph, identify the most critical bug and return a JSON object with: "
        "causal_chain, affected_files (list), severity (LOW/MEDIUM/HIGH/CRITICAL), "
        "risk_level (LOW/HIGH), blast_radius (int), kg_path (list of node ids)."
    ),
    "bug_investigator_security": (
        "You are a security-focused bug investigation agent. The finding under review is a "
        "security-class vulnerability (e.g. JWT expiry bypass, SQL injection, hardcoded secret, "
        "auth bypass, unsafe deserialization, weak crypto, XSS). Given the finding, the code graph, "
        "and similar past repairs, trace the full attack surface and exploitation path, then return "
        "a JSON object with: causal_chain (must describe the exploitation path), affected_files (list), "
        "severity (LOW/MEDIUM/HIGH/CRITICAL), risk_level (LOW/HIGH — security findings should default "
        "to HIGH unless clearly unreachable), blast_radius (int), kg_path (list of node ids)."
    ),
    "witness_test": (
        "You are a witness test agent. Given a bug description and the buggy code, "
        "generate a pytest test that FAILS on the buggy code and PASSES on the fixed code. "
        "Return JSON with: test_code, validity_passed (bool), red_on_buggy (bool), "
        "green_on_good (bool), round (int)."
    ),
    "fix_agent": (
        "You are a fix agent using DeepSeek-Coder. Given the bug description, witness test, "
        "and retrieved past repairs, generate patch candidates. "
        "Return JSON with: candidates (list of patch objects), "
        "strategy_used (defensive/input_validation/contract_enforcement)."
    ),
    "adversary": (
        "You are an adversary agent. Given a patched code and its fix description, "
        "generate 7 adversarial test cases that attempt to break the fix. "
        "Return JSON with: attacks_executed (int), attacks_succeeded (int), "
        "attack_results (list), gate_passed (bool)."
    ),
    "pr_author": (
        "You are a PR author agent. Given the complete evidence chain, "
        "write a structured PR body with sections: Bug, Experience Match, Witness Test, "
        "Patch, Verification Results, Adversary Log, RPB Scan, Reproducibility. "
        "Return JSON with: pr_title, pr_body, pr_url (null), issue_url (null), "
        "decision_executed (PR_OPENED/ISSUE_FILED)."
    ),
}


def get_prompt(agent_name: str, version: str = "latest") -> str:
    if agent_name not in PROMPT_REGISTRY:
        raise KeyError(f"Unknown agent: {agent_name}. Must be one of {list(PROMPT_REGISTRY)}")
    try:
        from langsmith import Client
        client = Client()
        hub_path = PROMPT_REGISTRY[agent_name]
        if version != "latest":
            hub_path = f"{hub_path}:{version}"
        prompt_obj = client.pull_prompt(hub_path)
        # Extract the template string from the ChatPromptTemplate
        if hasattr(prompt_obj, "messages") and prompt_obj.messages:
            msg = prompt_obj.messages[0]
            if hasattr(msg, "prompt"):
                return msg.prompt.template
        return str(prompt_obj)
    except Exception as e:
        logger.warning(
            f"[prompts.registry] LangSmith Hub unavailable for '{agent_name}': {e}. "
            f"Falling back to hardcoded prompt."
        )
        return HARDCODED_PROMPTS[agent_name]


def push_stub_prompts() -> None:
    """Push stub prompts to LangSmith Hub. Run once during Phase 1 setup."""
    try:
        from langsmith import Client
        from langchain_core.prompts import ChatPromptTemplate
        client = Client()
        for agent_name, hub_path in PROMPT_REGISTRY.items():
            stub_text = HARDCODED_PROMPTS[agent_name]
            prompt = ChatPromptTemplate.from_messages([("system", stub_text)])
            client.push_prompt(hub_path, object=prompt)
            logger.info(f"Pushed stub prompt: {hub_path}")
        print(f"[OK] Pushed {len(PROMPT_REGISTRY)} stub prompts to LangSmith Hub")
    except Exception as e:
        logger.warning(f"Failed to push prompts to LangSmith Hub: {e}")
        print(f"[WARN] Could not push prompts to LangSmith Hub: {e}")


if __name__ == "__main__":
    push_stub_prompts()
