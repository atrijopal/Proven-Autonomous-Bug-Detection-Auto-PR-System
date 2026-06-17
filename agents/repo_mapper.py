import json
import logging
from pathlib import Path

from pydantic import ValidationError

from input_sanitiser import SanitisedContent
from llm_cache import cached_complete
from llm_contracts import AgentOutputError, RepoMapperOutput, extract_json_object
from llm_provider import LLMProvider
from prompts.registry import get_prompt
from tools.code_graph import build_code_graph

logger = logging.getLogger("ps01.repo_mapper")

provider = LLMProvider("meta/llama-3.1-8b-instruct")


def run_repo_mapper(repo_path: str, sanitised: SanitisedContent) -> dict:
    code_graph = build_code_graph(repo_path)
    summary = build_repo_summary(repo_path, code_graph, sanitised)
    role = get_prompt("repo_mapper")

    try:
        raw = cached_complete(provider, role, summary, max_tokens=512)
        repo_map = parse_repo_mapper_output(raw)
    except AgentOutputError:
        try:
            raw = cached_complete(provider, role, summary[:800], max_tokens=512)
            repo_map = parse_repo_mapper_output(raw)
        except AgentOutputError as e:
            logger.warning(f"repo_mapper LLM failed twice ({e}), using pathlib fallback")
            repo_map = fallback_repo_map(repo_path)

    return {
        "repo_map": repo_map,
        "code_graph": code_graph,
    }


def parse_repo_mapper_output(raw: str) -> dict:
    """RepoMapperOutput-specific parsing. The 8B model reliably produces valid
    JSON but not always schema-valid JSON (e.g. "Python" instead of "python",
    null framework instead of a string) — normalise before validating rather
    than treating those as parse failures that burn the retry budget.
    """
    try:
        data = json.loads(extract_json_object(raw.strip()))
    except json.JSONDecodeError as e:
        raise AgentOutputError(f"repo_mapper returned invalid JSON. Error: {e}") from e

    if isinstance(data.get("language"), str):
        data["language"] = data["language"].lower()
    if not data.get("framework"):
        data["framework"] = "none"

    try:
        return RepoMapperOutput.model_validate(data).model_dump()
    except ValidationError as e:
        raise AgentOutputError(f"repo_mapper returned unparseable output. Error: {e}") from e


def build_repo_summary(repo_path: str, graph: dict, sanitised: SanitisedContent) -> str:
    p = Path(repo_path)
    py_files = list(p.rglob("*.py"))
    top_nodes = sorted(graph["nodes"], key=lambda x: x.get("centrality", 0), reverse=True)[:10]

    return f"""Repository: {repo_path}
Python files: {len(py_files)}
Top functions by centrality:
{chr(10).join(f"  - {n['id']} (centrality={n.get('centrality', 0):.3f})" for n in top_nodes)}
README excerpt: {sanitised.readme[:500]}
"""


def fallback_repo_map(repo_path: str) -> dict:
    p = Path(repo_path)
    py_files = list(p.rglob("*.py"))
    modules = sorted(
        str(f.relative_to(p)).replace("\\", "/").replace("/", ".").removesuffix(".py")
        for f in py_files if "__pycache__" not in f.parts
    )
    db_interactions = []
    for f in py_files:
        text = f.read_text(errors="replace")
        if "cursor.execute" in text:
            db_interactions.append("cursor.execute")
        if "sqlite3.connect" in text:
            db_interactions.append("sqlite3.connect")

    return {
        "language": "python",
        "framework": "plain",
        "modules": modules,
        "entry_points": [str(f.name) for f in py_files if f.name in ("main.py", "app.py")],
        "api_endpoints": [],
        "db_interactions": sorted(set(db_interactions)),
    }
