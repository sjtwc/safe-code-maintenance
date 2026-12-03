"""Detect and validate a supported manifest/lockfile pair."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scm_agent.analyzers.lockfiles.graph import LOCKFILE_NAMES, manifest_path, read_manifest
from scm_agent.analyzers.lockfiles.tooling import CommandRunner, run_command
from scm_agent.domain.enums import DependencyManager
from scm_agent.domain.errors import (
    DependencyToolError,
    InconsistentLockfileError,
    LockfileTooLargeError,
    UnsupportedLockfileError,
)

ONE_MB = 1024 * 1024


@dataclass(frozen=True)
class DetectedLockfile:
    manager: DependencyManager
    manifest_path: Path
    lockfile_path: Path
    format_version: str
    tool_version: str


def _lockfile_format_version(manager: DependencyManager, data: dict[str, Any]) -> str:
    if manager is DependencyManager.UV:
        return str(data.get("version", "")) or "unknown"
    metadata = data.get("metadata", {})
    if isinstance(metadata, dict):
        return str(metadata.get("lock-version", "")) or "unknown"
    return "unknown"


def _consistency_command(manager: DependencyManager) -> list[str]:
    if manager is DependencyManager.UV:
        return ["uv", "lock", "--check"]
    return ["poetry", "check", "--lock"]


def check_consistency(
    workspace: Path,
    manager: DependencyManager,
    *,
    runner: CommandRunner = run_command,
    timeout: int = 300,
) -> None:
    """Fail closed when the manifest and lockfile disagree."""

    result = runner(workspace, _consistency_command(manager), timeout)
    if result.ok:
        return
    if manager is DependencyManager.POETRY and result.exit_code == 2:
        fallback = runner(workspace, ["poetry", "lock", "--check"], timeout)
        if fallback.ok:
            return
        result = fallback
    raise InconsistentLockfileError(
        "The manifest and lockfile are not consistent",
        details={"output": (result.stderr or result.stdout)[-2000:]},
    )


def _tool_version(
    workspace: Path,
    manager: DependencyManager,
    *,
    runner: CommandRunner,
    timeout: int,
) -> str:
    result = runner(workspace, [manager.value, "--version"], timeout)
    if not result.ok:
        raise DependencyToolError(
            f"{manager.value} is unavailable in the analysis environment",
            details={"output": (result.stderr or result.stdout)[-1000:]},
        )
    first_line = (result.stdout or result.stderr).strip().splitlines()
    return first_line[0][:64] if first_line else "unknown"


def detect_lockfile(
    workspace: Path,
    *,
    max_size_mb: int = 5,
    runner: CommandRunner = run_command,
    timeout: int = 300,
) -> DetectedLockfile | None:
    """Return the single supported lockfile pair, or ``None`` when absent.

    Mixed or malformed setups raise so the caller fails closed instead of
    guessing which dependency graph to modify.
    """

    present = [
        (manager, workspace / name)
        for manager, name in LOCKFILE_NAMES.items()
        if (workspace / name).exists()
    ]
    if not present:
        return None
    if len(present) > 1:
        raise UnsupportedLockfileError(
            "Multiple lockfiles are present; one supported dependency manager is required",
            details={"lockfiles": [str(path.name) for _, path in present]},
        )

    manager, lock_path = present[0]
    manifest = manifest_path(workspace)
    if not manifest.exists():
        raise UnsupportedLockfileError(
            f"{lock_path.name} is present without {manifest.name}",
        )
    if lock_path.stat().st_size > max_size_mb * ONE_MB:
        raise LockfileTooLargeError(f"{lock_path.name} exceeds the {max_size_mb} MB lockfile limit")

    try:
        data = tomllib.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise UnsupportedLockfileError(
            f"{lock_path.name} could not be parsed", details={"error": str(exc)}
        ) from exc

    read_manifest(workspace)
    check_consistency(workspace, manager, runner=runner, timeout=timeout)
    return DetectedLockfile(
        manager=manager,
        manifest_path=manifest,
        lockfile_path=lock_path,
        format_version=_lockfile_format_version(manager, data),
        tool_version=_tool_version(workspace, manager, runner=runner, timeout=timeout),
    )
