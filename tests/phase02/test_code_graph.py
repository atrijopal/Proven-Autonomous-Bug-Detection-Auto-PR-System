import pytest
from tools.code_graph import build_code_graph, extract_top_centrality_subgraph

DEMO_REPO = "demo/buggy_bank_api"


@pytest.fixture(scope="module")
def graph():
    return build_code_graph(DEMO_REPO)


def test_graph_has_nodes(graph):
    assert len(graph["nodes"]) >= 5


def test_graph_has_edges(graph):
    assert len(graph["edges"]) >= 1


def test_nodes_have_required_fields(graph):
    for node in graph["nodes"]:
        assert "id" in node
        assert "file" in node
        assert "centrality" in node


def test_edges_have_required_fields(graph):
    for edge in graph["edges"]:
        assert "source" in edge
        assert "target" in edge


def test_subgraph_respects_n_limit(graph):
    sub = extract_top_centrality_subgraph(graph, n=5)
    assert len(sub["nodes"]) <= 5


def test_subgraph_sorted_by_centrality(graph):
    sub = extract_top_centrality_subgraph(graph, n=10)
    scores = [n.get("centrality", 0) for n in sub["nodes"]]
    assert scores == sorted(scores, reverse=True)


def test_middleware_py_in_graph(graph):
    ids = [n["id"] for n in graph["nodes"]]
    assert any("middleware" in i for i in ids), \
        "middleware.py functions should appear in code graph"
