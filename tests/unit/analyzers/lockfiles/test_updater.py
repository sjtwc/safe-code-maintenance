from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.analyzers.lockfiles.detection import DetectedLockfile
from scm_agent.analyzers.lockfiles.graph import build_graph
from scm_agent.analyzers.lockfiles.updater import (
    constraint_allows,
    next_constraint,
    regenerate,
    regenerate_and_verify,
    verify_target,
    widen_manifest,
)
from scm_agent.domain.enums import DependencyManager
from scm_agent.domain.errors import (
    DependencyToolError,
    LockfileFormatChangedError,
    TargetNotResolvedError,
)
from tests.fixtures.lockfile_builders import (
    FakeCommandRunner,
    write_poetry_workspace,
    write_uv_workspace,
)


def test_constraint_allows_supports_pep440_and_poetry() -> None:
    assert constraint_allows(">=1.0,<2.0", "1.5.0")
    assert constraint_allows("^1.0", "1.5.0")
    assert constraint_allows("~1.2", "1.2.9")
    assert constraint_allows("*", "9.9.9")
    assert not constraint_allows("==1.0.0", "1.0.1")
    assert not constraint_allows("^1.0", "2.0.0")


def test_next_constraint_keeps_lower_bound() -> None:
    assert next_constraint(">=1.2.0,<2.0", "1.9.0") == ">=1.2.0,<2.0.0"
    assert next_constraint("*", "2.1.0") == ">=2.1.0,<3.0.0"


def test_widen_manifest_uv_only_when_needed(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path, constraint="==2.31.0")
    assert widen_manifest(workspace, DependencyManager.UV, "requests", "2.31.0") is None
    constraint = widen_manifest(workspace, DependencyManager.UV, "requests", "2.32.0")
    assert constraint == ">=2.31.0,<3.0.0"
    assert "requests>=2.31.0,<3.0.0" in (workspace / "pyproject.toml").read_text()


def test_widen_manifest_poetry_only_when_needed(tmp_path: Path) -> None:
    workspace = write_poetry_workspace(tmp_path, constraint="2.31.0")
    assert widen_manifest(workspace, DependencyManager.POETRY, "requests", "2.31.0") is None
    constraint = widen_manifest(workspace, DependencyManager.POETRY, "requests", "2.32.0")
    assert constraint == ">=2.31.0,<3.0.0"
    assert 'requests = ">=2.31.0,<3.0.0"' in (workspace / "pyproject.toml").read_text()


def test_verify_target_rejects_mismatch(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path)
    graph = build_graph(workspace, DependencyManager.UV)
    verify_target(graph, "requests", "2.31.0")
    with pytest.raises(TargetNotResolvedError):
        verify_target(graph, "requests", "9.9.9")
    with pytest.raises(TargetNotResolvedError):
        verify_target(graph, "missing", "1.0.0")


def test_regenerate_uses_declared_tool(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)
    runner = FakeCommandRunner()
    regenerate(tmp_path, DependencyManager.UV, "requests", "2.32.0", runner=runner)
    assert runner.calls[0] == ["uv", "lock", "--upgrade-package", "requests==2.32.0"]

    runner = FakeCommandRunner()
    regenerate(tmp_path, DependencyManager.POETRY, "requests", "2.32.0", runner=runner)
    assert runner.calls[0] == ["poetry", "update", "requests"]


def test_regenerate_failure_raises(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)

    def failing(workspace: Path, command: list[str], timeout: int):  # type: ignore[no-untyped-def]
        from scm_agent.domain.models import CommandResult

        return CommandResult(command=" ".join(command), exit_code=1, stderr="resolver failed")

    with pytest.raises(DependencyToolError):
        regenerate(tmp_path, DependencyManager.UV, "requests", "2.32.0", runner=failing)


def test_regenerate_and_verify_rejects_format_change(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path)
    detection = DetectedLockfile(
        manager=DependencyManager.UV,
        manifest_path=workspace / "pyproject.toml",
        lockfile_path=workspace / "uv.lock",
        format_version="999",
        tool_version="uv 0.9.0",
    )
    with pytest.raises(LockfileFormatChangedError):
        regenerate_and_verify(
            workspace,
            detection,
            "requests",
            "2.31.0",
            runner=FakeCommandRunner(),
        )
