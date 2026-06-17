import logging

import chromadb
from sentence_transformers import SentenceTransformer

from llm_cache import cached_complete
from llm_contracts import AgentOutputError, BugInvestigatorOutput, parse_agent_output
from llm_provider import LLMProvider
from prompts.registry import get_prompt
from state_schema import validate_state_preconditions
from tools.blast_radius import compute_blast_radius
from tools.code_graph import extract_top_centrality_subgraph

logger = logging.getLogger("ps01.bug_investigator")

# NOTE: "meta/llama-3.1-70b-instruct" is listed in the NIM catalog but its
# deployment is non-responsive (verified: 120s+ ReadTimeout on every call).
# "meta/llama-3.3-70b-instruct" is the same family or larger, and responds in
# ~1s on this account/key.
provider = LLMProvider("meta/llama-3.3-70b-instruct")
embed_model = SentenceTransformer("all-MiniLM-L6-v2")
chroma_client = chromadb.PersistentClient(path=".chromadb")

SECURITY_BUG_TYPES = {
    "jwt_expiry_not_checked", "sql_injection", "hardcoded_secret",
    "auth_bypass", "unsafe_deserialization", "weak_crypto", "xss",
}


def run_bug_investigator(state: dict) -> dict:
    validate_state_preconditions(state, "bug_investigator")

    top_bug = state["findings"][0]
    is_security = top_bug.get("type") in SECURITY_BUG_TYPES

    # 1. ChromaDB retrieval BEFORE any LLM call
    experiences = retrieve_similar(top_bug)
    state["retrieved_experiences"] = experiences

    # 2. Extract subgraph (<=20 highest-centrality nodes — never send full graph to 70B model)
    subgraph = extract_top_centrality_subgraph(state["code_graph"], n=20)

    # 3. Select prompt mode
    prompt_key = "bug_investigator_security" if is_security else "bug_investigator"
    role = get_prompt(prompt_key)
    prompt = build_prompt(top_bug, subgraph, experiences)

    # 4. LLM call + parse, with one retry then static fallback
    max_tokens = 1500 if is_security else 1024
    try:
        raw = cached_complete(provider, role, prompt, max_tokens=max_tokens)
        output = parse_agent_output(raw, BugInvestigatorOutput, "bug_investigator")
        result = output.model_dump()
    except AgentOutputError:
        try:
            raw = cached_complete(provider, role, prompt, max_tokens=max_tokens)
            output = parse_agent_output(raw, BugInvestigatorOutput, "bug_investigator")
            result = output.model_dump()
        except AgentOutputError as e:
            logger.warning(f"bug_investigator LLM failed twice ({e}), using static fallback")
            result = fallback_bug_investigation(top_bug)

    # 5. Compute blast radius (deterministic, post-LLM)
    blast = compute_blast_radius(state["code_graph"], top_bug["file"])
    result["blast_radius"] = blast
    result["bug_id"] = top_bug["id"]
    result["bug_file"] = top_bug["file"]
    result["bug_line"] = top_bug["line"]
    result["bug_type"] = top_bug["type"]

    # 6. RISK-P2-03 mitigation: security findings are always HIGH risk regardless
    # of LLM judgment variance — guarantees the demo beat fires deterministically.
    if top_bug.get("type") in SECURITY_BUG_TYPES:
        result["risk_level"] = "HIGH"

    state["current_bug"] = result
    state["risk_level"] = result["risk_level"]
    return state


def retrieve_similar(bug: dict) -> list[dict]:
    try:
        semantic = chroma_client.get_collection("semantic_layer")
        query_text = f"{bug.get('type', '')}: {bug.get('message', '')}"
        embedding = embed_model.encode(query_text).tolist()
        results = semantic.query(
            query_embeddings=[embedding],
            n_results=3,
            where={"outcome": "success"},
        )
        return [
            {"id": rid, "document": doc, "metadata": meta}
            for rid, doc, meta in zip(
                results["ids"][0],
                results["documents"][0],
                results["metadatas"][0],
            )
        ]
    except Exception as e:
        logger.warning(f"ChromaDB retrieval failed ({e}), continuing with no experiences")
        return []


def build_prompt(bug: dict, subgraph: dict, experiences: list[dict]) -> str:
    return f"""Finding under investigation:
{bug}

Code subgraph (top centrality nodes):
{format_subgraph(subgraph)}

Similar past repairs:
{format_experiences(experiences)}

Return the JSON object as specified."""


def format_subgraph(subgraph: dict) -> str:
    lines = [
        f"  {node['id']} (centrality={node.get('centrality', 0):.3f}, file={node.get('file', '')})"
        for node in subgraph["nodes"][:20]
    ]
    return "\n".join(lines) if lines else "  (empty)"


def format_experiences(experiences: list[dict]) -> str:
    if not experiences:
        return "No similar past repairs in experience bank."
    lines = []
    for exp in experiences:
        meta = exp.get("metadata", {})
        lines.append(f"  - {meta.get('bug_type', 'unknown')}: {meta.get('fix_strategy', '')}")
    return "\n".join(lines)


def fallback_bug_investigation(bug: dict) -> dict:
    return {
        "causal_chain": f"Static analysis flagged {bug.get('type')} at {bug.get('file')}:{bug.get('line')}: {bug.get('message')}",
        "affected_files": [bug.get("file", "")],
        "severity": bug.get("severity", "MEDIUM"),
        "risk_level": "HIGH" if bug.get("type") in SECURITY_BUG_TYPES else "LOW",
        "blast_radius": 0,
        "kg_path": [],
    }
