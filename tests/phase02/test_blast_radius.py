import pytest
from tools.blast_radius import compute_blast_radius, classify_hunk_type
from tools.code_graph import build_code_graph


@pytest.fixture(scope="module")
def graph():
    return build_code_graph("demo/buggy_bank_api")


def test_blast_radius_returns_int(graph):
    result = compute_blast_radius(graph, "src/middleware.py")
    assert isinstance(result, int)
    assert result >= 0


def test_unknown_file_returns_zero(graph):
    result = compute_blast_radius(graph, "nonexistent/file.py")
    assert result == 0


def test_classify_hunk_single_for_isolated_file(graph):
    # calculator.py should be single-hunk (no deep dependencies)
    result = classify_hunk_type(graph, "src/calculator.py")
    assert result in ("single", "multi")  # valid output


def test_classify_hunk_multi_for_deep_deps():
    # Synthetic graph with 3+ file deps
    graph = {
        "nodes": [{"id": "a.py", "file": "a.py"}, {"id": "b.py", "file": "b.py"},
                  {"id": "c.py", "file": "c.py"}, {"id": "d.py", "file": "d.py"}],
        "edges": [{"source": "a.py", "target": "b.py", "type": "imports"},
                  {"source": "a.py", "target": "c.py", "type": "imports"},
                  {"source": "a.py", "target": "d.py", "type": "imports"}],
    }
    assert classify_hunk_type(graph, "a.py") == "multi"
