"""Call-graph resolution tests: prefer same-file/imported edges over name matches."""

from __future__ import annotations

from app.indexer.graph import CallGraph, ImportGraph
from app.indexer.parser import parse_file


def _build(files: dict[str, str]):
    parsed = {path: parse_file(path, content) for path, content in files.items()}
    chunks = [chunk for item in parsed.values() for chunk in item.chunks]
    imports = {path: item.imports for path, item in parsed.items()}
    graph = ImportGraph()
    graph.rebuild(imports, set(files))
    call_graph = CallGraph()
    call_graph.rebuild(chunks, graph.resolved)
    return parsed, chunks, graph, call_graph


def test_call_graph_prefers_imported_definition() -> None:
    _parsed, chunks, graph, call_graph = _build(
        {
            "pkg/helpers.py": "def helper(value):\n    return value\n",
            "pkg/other.py": "def helper(value):\n    return value + 1\n",
            "pkg/main.py": (
                "from pkg.helpers import helper\n"
                "\n"
                "def run(value):\n"
                "    return helper(value)\n"
            ),
        }
    )
    assert "pkg/helpers.py" in graph.resolved["pkg/main.py"]
    run = next(chunk for chunk in chunks if chunk.symbol == "run")
    callees = call_graph.by_caller[run.id]
    assert [(chunk.symbol, chunk.path) for chunk in callees] == [
        ("helper", "pkg/helpers.py")
    ]
    assert call_graph.edge_confidence[(run.id, callees[0].id)] == "imported"


def test_call_graph_prefers_same_file_definition() -> None:
    _parsed, chunks, _graph, call_graph = _build(
        {
            "pkg/helpers.py": "def helper(value):\n    return value\n",
            "pkg/main.py": (
                "from pkg.helpers import helper\n"
                "\n"
                "def helper(value):\n"
                "    return value + 1\n"
                "\n"
                "def run(value):\n"
                "    return helper(value)\n"
            ),
        }
    )
    run = next(chunk for chunk in chunks if chunk.symbol == "run")
    callees = call_graph.by_caller[run.id]
    assert [(chunk.symbol, chunk.path) for chunk in callees] == [
        ("helper", "pkg/main.py")
    ]
    assert call_graph.edge_confidence[(run.id, callees[0].id)] == "same_file"


def test_call_graph_marks_ambiguous_name_only_edges() -> None:
    _parsed, chunks, _graph, call_graph = _build(
        {
            "a.py": "def helper():\n    return 1\n",
            "b.py": "def helper():\n    return 2\n",
            "caller.py": "def run():\n    return helper()\n",
        }
    )
    run = next(chunk for chunk in chunks if chunk.symbol == "run")
    callees = call_graph.by_caller[run.id]
    assert {chunk.path for chunk in callees} == {"a.py", "b.py"}
    assert call_graph.ambiguous_edges >= 2
    assert {
        call_graph.edge_confidence[(run.id, chunk.id)] for chunk in callees
    } == {"same_language"}
