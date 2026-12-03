from __future__ import annotations

from pathlib import Path

from scm_agent.analyzers.lockfiles.graph import build_graph
from scm_agent.domain.enums import DependencyManager
from tests.fixtures.lockfile_builders import write_poetry_workspace, write_uv_workspace


def test_uv_graph_marks_direct_and_builds_chains(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path)
    graph = build_graph(workspace, DependencyManager.UV, tool_version="uv 0.9.0")

    assert graph.format_version == "1"
    assert graph.package_count == 2
    assert graph.direct_names() == {"requests"}
    assert graph.chain_to("urllib3") == ["requests", "urllib3"]
    assert graph.chain_to("requests") == ["requests"]
    assert ("requests", "urllib3") in graph.edges
    assert graph.tool_version == "uv 0.9.0"


def test_poetry_graph_marks_direct_and_builds_chains(tmp_path: Path) -> None:
    workspace = write_poetry_workspace(tmp_path)
    graph = build_graph(workspace, DependencyManager.POETRY)

    assert graph.format_version == "2.0"
    assert graph.direct_names() == {"requests"}
    assert graph.chain_to("urllib3") == ["requests", "urllib3"]


def test_graph_reachable_from_target(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path)
    graph = build_graph(workspace, DependencyManager.UV)
    assert graph.reachable_from("requests") == {"urllib3"}
    assert graph.chain_to("missing") == []
