from __future__ import annotations

import time
from pathlib import Path

from scm_agent.analyzers.lockfiles.diff import diff_graphs
from scm_agent.analyzers.lockfiles.graph import build_graph
from scm_agent.domain.enums import DependencyManager


def _write_large_workspace(root: Path, count: int = 2000) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text(
        '[project]\nname = "app"\nversion = "0.1.0"\ndependencies = ["pkg0==1.0.0"]\n',
        encoding="utf-8",
    )
    blocks = []
    for index in range(count):
        blocks.append(
            f'[[package]]\nname = "pkg{index}"\nversion = "1.0.0"\n'
            'source = { registry = "https://pypi.org/simple" }\n'
        )
    (root / "uv.lock").write_text(
        'version = 1\nrevision = 1\nrequires-python = ">=3.12"\n\n' + "\n".join(blocks),
        encoding="utf-8",
    )
    return root


def test_lockfile_parsing_and_diff_stay_within_budget(tmp_path: Path) -> None:
    workspace = _write_large_workspace(tmp_path)
    started = time.perf_counter()
    before = build_graph(workspace, DependencyManager.UV)
    parse_seconds = time.perf_counter() - started
    assert before.package_count == 2000
    assert parse_seconds < 5.0

    after = before.model_copy(deep=True)
    after.packages[0].version = "1.0.1"
    started = time.perf_counter()
    diff_graphs(before, after, target=after.packages[0].name, target_version="1.0.1")
    diff_seconds = time.perf_counter() - started
    assert diff_seconds < 5.0
