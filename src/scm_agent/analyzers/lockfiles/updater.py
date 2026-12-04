"""Regenerate lockfiles with the declared tool and verify the result."""

from __future__ import annotations

import re
from pathlib import Path

import tomlkit
from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

from scm_agent.analyzers.lockfiles.detection import DetectedLockfile, check_consistency
from scm_agent.analyzers.lockfiles.graph import build_graph
from scm_agent.analyzers.lockfiles.tooling import CommandRunner, run_command
from scm_agent.domain.dependencies import DependencyGraph, normalize_package_name
from scm_agent.domain.enums import DependencyManager
from scm_agent.domain.errors import (
    DependencyToolError,
    LockfileFormatChangedError,
    TargetNotResolvedError,
)


def _poetry_specifier(constraint: str) -> str:
    value = constraint.strip()
    if not value or value == "*":
        return ""
    if value.startswith("^"):
        version = Version(value[1:])
        upper = f"{version.major + 1}.0.0"
        return f">={version},<{upper}"
    if value.startswith("~") and not value.startswith("~="):
        version = Version(value[1:])
        upper = f"{version.major}.{version.minor + 1}.0"
        return f">={version},<{upper}"
    if re.fullmatch(r"v?\d[\w.*+!-]*", value):
        return f"=={value}"
    return value


def constraint_allows(constraint: str, target: str) -> bool:
    """Return whether ``target`` satisfies a PEP 440 or Poetry constraint."""

    if not constraint or constraint.strip() in {"*", ""}:
        return True
    raw = _poetry_specifier(constraint)
    if not raw:
        return True
    try:
        return SpecifierSet(raw).contains(Version(target), prereleases=True)
    except (InvalidSpecifier, InvalidVersion):
        return False


def next_constraint(constraint: str, target: str) -> str:
    """Build a same-major range that admits ``target`` while keeping a lower bound."""

    version = Version(target)
    lower: str | None = None
    if constraint and constraint.strip() not in {"*", ""}:
        raw = _poetry_specifier(constraint)
        try:
            for specifier in SpecifierSet(raw):
                if specifier.operator in {">=", ">", "~=", "==", "==="}:
                    lower = specifier.version
                    break
        except InvalidSpecifier:
            lower = None
    upper = f"{version.major + 1}.0.0"
    if lower:
        return f">={lower},<{upper}"
    return f">={target},<{upper}"


def _requirement_with_constraint(requirement: Requirement, constraint: str) -> str:
    extras = f"[{','.join(sorted(requirement.extras))}]" if requirement.extras else ""
    marker = f"; {requirement.marker}" if requirement.marker else ""
    return f"{requirement.name}{extras}{constraint}{marker}"


def widen_manifest(
    workspace: Path, manager: DependencyManager, package: str, target_version: str
) -> str | None:
    """Widen a direct constraint only when the target is outside it.

    Returns the new constraint, or ``None`` when no manifest edit is needed.
    """

    manifest = workspace / "pyproject.toml"
    document = tomlkit.parse(manifest.read_text(encoding="utf-8"))
    key = normalize_package_name(package)

    if manager is DependencyManager.UV:
        project = document.get("project")
        if not isinstance(project, dict):
            return None
        dependencies = project.get("dependencies")
        if not isinstance(dependencies, list):
            return None
        for index, raw in enumerate(dependencies):
            if not isinstance(raw, str):
                continue
            try:
                requirement = Requirement(raw)
            except InvalidRequirement:
                continue
            if normalize_package_name(requirement.name) != key:
                continue
            if constraint_allows(str(requirement.specifier), target_version):
                return None
            constraint = next_constraint(str(requirement.specifier), target_version)
            dependencies[index] = _requirement_with_constraint(requirement, constraint)
            manifest.write_text(tomlkit.dumps(document), encoding="utf-8")
            return constraint
        return None

    tool = document.get("tool")
    poetry = tool.get("poetry") if isinstance(tool, dict) else None
    dependencies = poetry.get("dependencies") if isinstance(poetry, dict) else None
    if not isinstance(dependencies, dict):
        return None
    for raw_name in list(dependencies):
        if normalize_package_name(str(raw_name)) != key:
            continue
        spec = dependencies[raw_name]
        current = spec if isinstance(spec, str) else str(spec.get("version", "*"))
        if constraint_allows(current, target_version):
            return None
        constraint = next_constraint(current, target_version)
        if isinstance(spec, str):
            dependencies[raw_name] = constraint
        elif isinstance(spec, dict):
            spec["version"] = constraint
        manifest.write_text(tomlkit.dumps(document), encoding="utf-8")
        return constraint
    return None


def regenerate(
    workspace: Path,
    manager: DependencyManager,
    package: str,
    target_version: str,
    *,
    runner: CommandRunner = run_command,
    timeout: int = 300,
) -> None:
    """Ask the declared tool to resolve the target version."""

    if manager is DependencyManager.UV:
        command = ["uv", "lock", "--upgrade-package", f"{package}=={target_version}"]
        result = runner(workspace, command, timeout)
        if not result.ok:
            result = runner(workspace, ["uv", "lock", "--upgrade-package", package], timeout)
    else:
        result = runner(workspace, ["poetry", "update", package], timeout)
    if not result.ok:
        raise DependencyToolError(
            f"{manager.value} could not regenerate the lockfile",
            details={"command": result.command, "output": (result.stderr or result.stdout)[-2000:]},
        )


def verify_target(graph: DependencyGraph, package: str, target_version: str) -> None:
    key = normalize_package_name(package)
    resolved = [item for item in graph.packages if item.key == key]
    if not resolved:
        raise TargetNotResolvedError(f"{package} is not present in the regenerated lockfile")
    versions = {item.version for item in resolved}
    if versions != {target_version}:
        raise TargetNotResolvedError(
            f"{package} resolved to {', '.join(sorted(versions))} instead of {target_version}"
        )


def regenerate_and_verify(
    workspace: Path,
    detection: DetectedLockfile,
    package: str,
    target_version: str,
    *,
    runner: CommandRunner = run_command,
    timeout: int = 300,
) -> DependencyGraph:
    """Regenerate the lockfile, re-check consistency, and verify the target."""

    regenerate(
        workspace,
        detection.manager,
        package,
        target_version,
        runner=runner,
        timeout=timeout,
    )
    check_consistency(workspace, detection.manager, runner=runner, timeout=timeout)
    graph = build_graph(workspace, detection.manager, tool_version=detection.tool_version)
    if graph.format_version != detection.format_version:
        raise LockfileFormatChangedError(
            f"lockfile format changed from {detection.format_version} to {graph.format_version}"
        )
    verify_target(graph, package, target_version)
    return graph
