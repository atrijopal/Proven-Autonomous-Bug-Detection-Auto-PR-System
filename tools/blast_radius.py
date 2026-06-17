import networkx as nx


def compute_blast_radius(graph: dict, bug_file: str) -> int:
    """Compute number of distinct files affected if bug_file is changed.
    Uses networkx descendants from bug_file node to all reachable nodes.
    """
    G = nx.DiGraph()
    for edge in graph.get("edges", []):
        G.add_edge(edge["source"], edge["target"])

    if bug_file not in G:
        return 0

    try:
        reachable = nx.descendants(G, bug_file)
        # Reduce every reachable node (file or function/class) to its owning file.
        files_affected = {node.split("::")[0] for node in reachable}
        files_affected.discard(bug_file)
        return len(files_affected)
    except nx.NetworkXError:
        return 0


def classify_hunk_type(graph: dict, bug_file: str) -> str:
    """Single: change contained in 1 file.
    Multi: coordinated changes required across >= 3 files.
    """
    blast = compute_blast_radius(graph, bug_file)
    return "multi" if blast >= 3 else "single"
