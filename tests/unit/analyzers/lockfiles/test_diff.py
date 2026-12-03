from __future__ import annotations

from scm_agent.analyzers.lockfiles.diff import diff_graphs
from scm_agent.domain.dependencies import DependencyGraph, DependencyPackage
from scm_agent.domain.enums import ChurnClass, DependencyManager


def make_graph(
    packages: list[tuple[str, str, bool, str, list[str]]],
    *,
    edges: list[tuple[str, str]] | None = None,
    fmt: str = "1",
) -> DependencyGraph:
    return DependencyGraph(
        manager=DependencyManager.UV,
        tool_version="uv 0.9.0",
        format_version=fmt,
        manifest_path="pyproject.toml",
        lockfile_path="uv.lock",
        packages=[
            DependencyPackage(
                name=name,
                version=version,
                direct=direct,
                source=source,
                dependencies=dependencies,
            )
            for name, version, direct, source, dependencies in packages
        ],
        edges=edges or [],
    )


def test_target_and_required_transitive_are_allowed() -> None:
    before = make_graph(
        [
            ("requests", "2.31.0", True, "registry", ["urllib3"]),
            ("urllib3", "2.0.7", False, "registry", []),
        ],
        edges=[("requests", "urllib3")],
    )
    after = make_graph(
        [
            ("requests", "2.32.0", True, "registry", ["urllib3"]),
            ("urllib3", "2.2.0", False, "registry", []),
        ],
        edges=[("requests", "urllib3")],
    )
    result = diff_graphs(before, after, target="requests", target_version="2.32.0")
    classes = {change.package: change.churn_class for change in result.changes}
    assert classes == {
        "requests": ChurnClass.TARGET,
        "urllib3": ChurnClass.REQUIRED_TRANSITIVE,
    }
    assert result.unrelated == []


def test_unrelated_addition_is_rejected() -> None:
    before = make_graph([("requests", "2.31.0", True, "registry", [])])
    after = make_graph(
        [("requests", "2.32.0", True, "registry", []), ("left-pad", "1.0.0", False, "registry", [])]
    )
    result = diff_graphs(before, after, target="requests", target_version="2.32.0")
    classes = {change.package: change.churn_class for change in result.changes}
    assert classes["left-pad"] is ChurnClass.UNRELATED
    assert [change.package for change in result.unrelated] == ["left-pad"]


def test_source_change_is_flagged() -> None:
    before = make_graph([("requests", "2.31.0", True, "https://pypi.org/simple", [])])
    after = make_graph([("requests", "2.31.0", True, "https://evil.example/simple", [])])
    result = diff_graphs(before, after, target="requests", target_version="2.31.0")
    assert result.source_changes == ["requests"]
    assert result.changes[0].churn_class is ChurnClass.UNRELATED


def test_hash_only_change_is_unrelated() -> None:
    before = make_graph([("requests", "2.31.0", True, "registry", [])])
    after = make_graph([("requests", "2.31.0", True, "registry", [])])
    after.packages[0].hashes = ["sha256:new"]
    result = diff_graphs(before, after, target="requests", target_version="2.31.0")
    assert result.changes[0].hash_only is True
    assert result.changes[0].churn_class is ChurnClass.UNRELATED


def test_format_change_is_flagged() -> None:
    before = make_graph([("requests", "2.31.0", True, "registry", [])], fmt="1")
    after = make_graph([("requests", "2.31.0", True, "registry", [])], fmt="2")
    result = diff_graphs(before, after, target="requests", target_version="2.31.0")
    assert result.format_changed is True
