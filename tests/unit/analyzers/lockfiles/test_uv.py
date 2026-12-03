from __future__ import annotations

from pathlib import Path

from scm_agent.analyzers.lockfiles.graph import build_graph
from scm_agent.domain.enums import DependencyManager
from tests.fixtures.lockfile_builders import write_uv_workspace


def test_uv_parser_preserves_source_hashes_markers_and_extras(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path)
    lock = workspace / "uv.lock"
    lock.write_text(
        "\n".join(
            [
                "version = 1",
                "",
                "[[package]]",
                'name = "demo"',
                'version = "1.2.3"',
                'source = { registry = "https://user:secret@pypi.example/simple" }',
                "resolution-markers = [\"python_version >= '3.12'\"]",
                'extras = ["cli"]',
                "dependencies = [",
                '    { name = "urllib3" },',
                "]",
                'sdist = { url = "https://pypi.example/demo", hash = "sha256:abc", size = 1 }',
                'wheels = [{ url = "https://pypi.example/demo.whl", hash = "sha256:def", size = 1 }]',
                "",
            ]
        ),
        encoding="utf-8",
    )
    (workspace / "pyproject.toml").write_text(
        '[project]\nname = "app"\nversion = "0.1.0"\ndependencies = ["demo==1.2.3"]\n',
        encoding="utf-8",
    )
    graph = build_graph(workspace, DependencyManager.UV)
    package = next(item for item in graph.packages if item.key == "demo")
    assert package.source == "https://***@pypi.example/simple"
    assert "sha256:abc" in package.hashes
    assert "sha256:def" in package.hashes
    assert package.markers == ["python_version >= '3.12'"]
    assert package.extras == ["cli"]
    assert package.direct is True
