from __future__ import annotations

from pathlib import Path

from scm_agent.analyzers.lockfiles.graph import build_graph
from scm_agent.domain.enums import DependencyManager
from tests.fixtures.lockfile_builders import write_poetry_workspace


def test_poetry_parser_preserves_source_hashes_and_markers(tmp_path: Path) -> None:
    workspace = write_poetry_workspace(tmp_path)
    (workspace / "poetry.lock").write_text(
        "\n".join(
            [
                "[[package]]",
                'name = "demo"',
                'version = "1.2.3"',
                'description = ""',
                "optional = false",
                'python-versions = ">=3.8"',
                "markers = \"python_version >= '3.12'\"",
                'files = [{ file = "demo.whl", hash = "sha256:abc" }]',
                "",
                "[package.dependencies]",
                'urllib3 = ">=1.21.1,<3"',
                "",
                "[package.source]",
                'type = "legacy"',
                'url = "https://token@private.example/simple"',
                "",
                "[metadata]",
                'lock-version = "2.0"',
                'python-versions = "^3.12"',
                'content-hash = "abc"',
                "",
            ]
        ),
        encoding="utf-8",
    )
    (workspace / "pyproject.toml").write_text(
        "\n".join(
            [
                "[tool.poetry]",
                'name = "app"',
                'version = "0.1.0"',
                'description = ""',
                'authors = ["Test <test@example.com>"]',
                "",
                "[tool.poetry.dependencies]",
                'python = "^3.12"',
                'demo = "1.2.3"',
                "",
            ]
        ),
        encoding="utf-8",
    )
    graph = build_graph(workspace, DependencyManager.POETRY)
    package = next(item for item in graph.packages if item.key == "demo")
    assert package.source == "https://***@private.example/simple"
    assert package.hashes == ["sha256:abc"]
    assert package.markers == ["python_version >= '3.12'"]
    assert package.dependencies == ["urllib3"]
    assert package.direct is True
    assert graph.format_version == "2.0"
