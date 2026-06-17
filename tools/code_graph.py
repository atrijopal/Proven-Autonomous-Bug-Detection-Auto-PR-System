import logging
from pathlib import Path

import networkx as nx
import tree_sitter_python as tspython
from tree_sitter import Language, Parser

logger = logging.getLogger("ps01.code_graph")

PY_LANGUAGE = Language(tspython.language())


def build_code_graph(repo_path: str) -> dict:
    """Build a networkx DiGraph from a Python repository.
    Returns serializable dict {nodes: [...], edges: [...]}.
    """
    parser = Parser(PY_LANGUAGE)
    G = nx.DiGraph()
    repo = Path(repo_path)

    for py_file in repo.rglob("*.py"):
        if "__pycache__" in py_file.parts:
            continue
        module_name = str(py_file.relative_to(repo)).replace("\\", "/")

        try:
            source = py_file.read_bytes()
            tree = parser.parse(source)
        except Exception as e:
            logger.warning(f"tree-sitter failed to parse {module_name}: {e}")
            continue

        G.add_node(module_name, type="file", file=module_name,
                   line_start=0, line_end=len(source.splitlines()))

        for node in traverse_tree(tree.root_node):
            if node.type in ("function_definition", "class_definition"):
                name = extract_name(node, source)
                node_id = f"{module_name}::{name}"
                G.add_node(
                    node_id,
                    type="function" if node.type == "function_definition" else "class",
                    file=module_name,
                    line_start=node.start_point[0],
                    line_end=node.end_point[0],
                )
                G.add_edge(module_name, node_id, type="contains")

        for node in traverse_tree(tree.root_node):
            if node.type in ("import_statement", "import_from_statement"):
                target = extract_import_target(node, source)
                if target:
                    if not G.has_node(target):
                        G.add_node(target, type="file", file=target,
                                   line_start=0, line_end=0)
                    G.add_edge(module_name, target, type="imports")

    centrality = nx.betweenness_centrality(G) if G.number_of_nodes() > 0 else {}
    for node_id, score in centrality.items():
        G.nodes[node_id]["centrality"] = round(score, 4)
    for node_id in G.nodes:
        G.nodes[node_id].setdefault("centrality", 0.0)

    return {
        "nodes": [{"id": n, **G.nodes[n]} for n in G.nodes],
        "edges": [{"source": u, "target": v, **G.edges[u, v]} for u, v in G.edges],
    }


def extract_top_centrality_subgraph(graph: dict, n: int = 20) -> dict:
    """Return subgraph of top-N nodes by centrality score."""
    nodes = sorted(graph["nodes"], key=lambda x: x.get("centrality", 0), reverse=True)
    top_nodes = nodes[:n]
    top_ids = {node["id"] for node in top_nodes}
    top_edges = [
        e for e in graph["edges"]
        if e["source"] in top_ids or e["target"] in top_ids
    ]
    return {"nodes": top_nodes, "edges": top_edges}


def traverse_tree(node):
    yield node
    for child in node.children:
        yield from traverse_tree(child)


def extract_name(node, source: bytes) -> str:
    for child in node.children:
        if child.type == "identifier":
            return source[child.start_byte:child.end_byte].decode("utf-8")
    return "unknown"


def extract_import_target(node, source: bytes) -> str | None:
    text = source[node.start_byte:node.end_byte].decode("utf-8")
    parts = text.split()
    if text.startswith("from") and len(parts) > 1:
        return parts[1]
    if text.startswith("import") and len(parts) > 1:
        return parts[1].split(",")[0].strip()
    return None
