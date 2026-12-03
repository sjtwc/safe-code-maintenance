from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.analyzers.lockfiles.detection import detect_lockfile
from scm_agent.domain.enums import DependencyManager
from scm_agent.domain.errors import (
    DependencyToolError,
    InconsistentLockfileError,
    LockfileTooLargeError,
    UnsupportedLockfileError,
)
from tests.fixtures.lockfile_builders import (
    FakeCommandRunner,
    write_poetry_workspace,
    write_uv_workspace,
)


def test_no_lockfile_returns_none(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\n', encoding="utf-8")
    assert detect_lockfile(tmp_path, runner=FakeCommandRunner()) is None


def test_detects_uv(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)
    detected = detect_lockfile(tmp_path, runner=FakeCommandRunner(version_output="uv 0.9.0"))
    assert detected is not None
    assert detected.manager is DependencyManager.UV
    assert detected.format_version == "1"
    assert detected.tool_version == "uv 0.9.0"


def test_detects_poetry(tmp_path: Path) -> None:
    write_poetry_workspace(tmp_path)
    detected = detect_lockfile(
        tmp_path, runner=FakeCommandRunner(version_output="Poetry (version 2.2.1)")
    )
    assert detected is not None
    assert detected.manager is DependencyManager.POETRY
    assert detected.format_version == "2.0"


def test_mixed_lockfiles_fail_closed(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)
    (tmp_path / "poetry.lock").write_text('[[package]]\nname = "x"\nversion = "1"\n')
    with pytest.raises(UnsupportedLockfileError):
        detect_lockfile(tmp_path, runner=FakeCommandRunner())


def test_lockfile_without_manifest_fails(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)
    (tmp_path / "pyproject.toml").unlink()
    with pytest.raises(UnsupportedLockfileError):
        detect_lockfile(tmp_path, runner=FakeCommandRunner())


def test_inconsistent_lockfile_fails(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)
    with pytest.raises(InconsistentLockfileError):
        detect_lockfile(tmp_path, runner=FakeCommandRunner(consistency_ok=False))


def test_oversized_lockfile_fails(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)
    (tmp_path / "uv.lock").write_bytes(b"x" * (1024 * 1024 + 1))
    with pytest.raises(LockfileTooLargeError):
        detect_lockfile(tmp_path, max_size_mb=1, runner=FakeCommandRunner())


def test_malformed_lockfile_fails(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)
    (tmp_path / "uv.lock").write_text("not = [valid", encoding="utf-8")
    with pytest.raises(UnsupportedLockfileError):
        detect_lockfile(tmp_path, runner=FakeCommandRunner())


def test_missing_tool_version_fails(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)

    class NoTool(FakeCommandRunner):
        def __call__(self, workspace: Path, command: list[str], timeout: int):  # type: ignore[override]
            from scm_agent.domain.models import CommandResult

            if "--version" in command:
                return CommandResult(command=" ".join(command), exit_code=127, stderr="missing")
            return super().__call__(workspace, command, timeout)

    with pytest.raises(DependencyToolError):
        detect_lockfile(tmp_path, runner=NoTool())
