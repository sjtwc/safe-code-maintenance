"""Manifest and lockfile graph construction for uv and Poetry."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from packaging.requirements import InvalidRequirement, Requirement

from scm_agent.analyzers.lockfiles.redaction import sanitize_source
from scm_agent.domain.dependencies import (
    DependencyGraph,
    DependencyPackage,
    normalize_package_name,
)
from scm_agent.domain.enums import DependencyManager

MANIFEST_NAME = "pyproject.toml"
LOCKFILE_NAMES = {DependencyManager.UV: "uv.lock", DependencyManager.POETRY: "poetry.lock"}


@dataclass(frozen=True)
class ManifestInfo:
    name: str
    direct: tuple[str, ...]
    constraints: dict[str, str]


def manifest_path(workspace: Path) -> Path:
    return workspace / MANIFEST_NAME


def lockfile_path(workspace: Path, manager: DependencyManager) -> Path:
    return workspace / LOCKFILE_NAMES[manager]


def _read_toml(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def read_manifest(workspace: Path) -> ManifestInfo:
    """Read direct dependencies and constraints from a PEP 621 or Poetry manifest."""

    data = _read_toml(manifest_path(workspace))
    project = data.get("project", {})
    name = str(project.get("name", "")) if isinstance(project, dict) else ""
    direct: set[str] = set()
    constraints: dict[str, str] = {}

    dependencies = project.get("dependencies", []) if isinstance(project, dict) else []
    if isinstance(dependencies, list):
        for raw in dependencies:
            if not isinstance(raw, str):
                continue
            try:
                requirement = Requirement(raw)
            except InvalidRequirement:
                continue
            key = normalize_package_name(requirement.name)
            direct.add(key)
            constraints[key] = str(requirement.specifier) or "*"

    poetry = data.get("tool", {}).get("poetry", {}) if isinstance(data.get("tool"), dict) else {}
    poetry_deps = poetry.get("dependencies", {}) if isinstance(poetry, dict) else {}
    if isinstance(poetry_deps, dict):
        for raw_name, spec in poetry_deps.items():
            key = normalize_package_name(str(raw_name))
            if key == "python":
                continue
            direct.add(key)
            if isinstance(spec, str):
                constraints[key] = spec
            elif isinstance(spec, dict):
                constraints[key] = str(spec.get("version", "*"))
            else:
                constraints[key] = "*"

    return ManifestInfo(name=name, direct=tuple(sorted(direct)), constraints=constraints)


def _source_label(source: object) -> str:
    if not isinstance(source, dict):
        return "registry"
    for key in ("editable", "virtual"):
        if source.get(key):
            return key
    for key in ("registry", "url"):
        value = source.get(key)
        if isinstance(value, str):
            return sanitize_source(value)
    if source.get("git"):
        return "git"
    if source.get("path"):
        return "path"
    source_type = source.get("type")
    if isinstance(source_type, str):
        return sanitize_source(source_type)
    return "registry"


def _uv_packages(data: dict[str, Any], project_name: str) -> list[DependencyPackage]:
    packages: list[DependencyPackage] = []
    for item in data.get("package", []) or []:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        version = item.get("version")
        if not isinstance(name, str) or not isinstance(version, str):
            continue
        source = item.get("source")
        if (
            project_name
            and normalize_package_name(name) == normalize_package_name(project_name)
            and isinstance(source, dict)
            and (source.get("editable") or source.get("virtual"))
        ):
            continue
        hashes: list[str] = []
        sdist = item.get("sdist")
        if isinstance(sdist, dict) and isinstance(sdist.get("hash"), str):
            hashes.append(sdist["hash"])
        wheels = item.get("wheels", []) or []
        if isinstance(wheels, list):
            for wheel in wheels:
                if isinstance(wheel, dict) and isinstance(wheel.get("hash"), str):
                    hashes.append(str(wheel["hash"]))
        dependencies: list[str] = []
        for dependency in item.get("dependencies", []) or []:
            if isinstance(dependency, dict) and isinstance(dependency.get("name"), str):
                dependencies.append(normalize_package_name(dependency["name"]))
        markers = item.get("resolution-markers", []) or []
        extras = item.get("extras", []) or []
        packages.append(
            DependencyPackage(
                name=name,
                version=version,
                source=_source_label(source),
                hashes=hashes,
                markers=[str(marker) for marker in markers] if isinstance(markers, list) else [],
                extras=[str(extra) for extra in extras] if isinstance(extras, list) else [],
                dependencies=dependencies,
            )
        )
    return packages


def _poetry_packages(data: dict[str, Any]) -> list[DependencyPackage]:
    packages: list[DependencyPackage] = []
    for item in data.get("package", []) or []:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        version = item.get("version")
        if not isinstance(name, str) or not isinstance(version, str):
            continue
        hashes: list[str] = []
        files = item.get("files", []) or []
        if isinstance(files, list):
            for file in files:
                if isinstance(file, dict) and isinstance(file.get("hash"), str):
                    hashes.append(str(file["hash"]))
        raw_dependencies = item.get("dependencies", {}) or {}
        dependencies = (
            [normalize_package_name(str(dep)) for dep in raw_dependencies]
            if isinstance(raw_dependencies, dict)
            else []
        )
        markers = item.get("markers")
        packages.append(
            DependencyPackage(
                name=name,
                version=version,
                source=_source_label(item.get("source")),
                hashes=hashes,
                markers=[str(markers)] if markers else [],
                extras=[],
                dependencies=dependencies,
            )
        )
    return packages


def build_graph(
    workspace: Path,
    manager: DependencyManager,
    *,
    tool_version: str = "unknown",
) -> DependencyGraph:
    """Parse a supported lockfile into a resolved dependency graph."""

    manifest = read_manifest(workspace)
    lock_path = lockfile_path(workspace, manager)
    data = _read_toml(lock_path)

    if manager is DependencyManager.UV:
        packages = _uv_packages(data, manifest.name)
        format_version = str(data.get("version", ""))
    else:
        packages = _poetry_packages(data)
        metadata = data.get("metadata", {})
        format_version = str(metadata.get("lock-version", "")) if isinstance(metadata, dict) else ""

    direct = set(manifest.direct)
    for package in packages:
        package.direct = package.key in direct
        package.dependencies = [
            normalize_package_name(dependency) for dependency in package.dependencies
        ]

    edges: list[tuple[str, str]] = []
    for package in packages:
        for dependency in package.dependencies:
            edges.append((package.key, dependency))

    return DependencyGraph(
        manager=manager,
        tool_version=tool_version,
        format_version=format_version or "unknown",
        manifest_path=MANIFEST_NAME,
        lockfile_path=LOCKFILE_NAMES[manager],
        packages=packages,
        edges=edges,
    )
