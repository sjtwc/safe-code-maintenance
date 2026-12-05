from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.adapters.sandbox.workspace import GitWorkspace
from tests.fixtures.fakes import make_git_fixture


def test_workspace_diff_and_push(tmp_path: Path) -> None:
    upstream, fork, _base_sha = make_git_fixture(tmp_path)
    workspace = GitWorkspace(tmp_path / "workspace", run_id="run-1", branch_name="agent/run-1-test")
    workspace.clone(str(upstream))
    workspace.create_branch()
    workspace.write_files({"requirements.txt": "demo==2.0.0\n"})
    assert workspace.changed_files() == ["requirements.txt"]
    files, added, _removed = workspace.diff_stats()
    assert files == 1
    assert added >= 1
    workspace.commit("fix(deps): bump demo to 2.0.0")
    workspace.push(str(fork))
    workspace.cleanup()


def test_workspace_relative_root(tmp_path: Path, monkeypatch) -> None:
    upstream, _fork, _base_sha = make_git_fixture(tmp_path)
    monkeypatch.chdir(tmp_path)
    workspace = GitWorkspace(Path("relative/run-1"), run_id="run-1", branch_name="agent/run-1-test")
    workspace.clone(str(upstream))
    assert workspace.repo.is_dir()
    assert (workspace.repo / "requirements.txt").is_file()
    workspace.cleanup()


def test_read_only_workspace_blocks_delivery_operations(tmp_path: Path) -> None:
    from scm_agent.domain.errors import DryRunViolationError

    workspace = GitWorkspace(
        tmp_path / "dry", run_id="run-dry", branch_name="agent/run-dry", read_only=True
    )
    for operation in (
        lambda: workspace.create_branch(),
        lambda: workspace.commit("test"),
        lambda: workspace.push("https://example.test/fork.git"),
        lambda: workspace.add_remote("fork", "https://example.test/fork.git"),
        lambda: workspace.set_remote("fork", "https://example.test/fork.git"),
    ):
        with pytest.raises(DryRunViolationError):
            operation()
