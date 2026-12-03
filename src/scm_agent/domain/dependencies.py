"""Domain models for lockfile-aware dependency upgrades.

The models are deliberately storage-friendly: resolved graphs are serialised to
JSON so a run can retain the before/after evidence without keeping parsed
objects or lockfile contents in memory.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field, model_validator

from scm_agent.domain.enums import (
    ChangeReason,
    ChurnClass,
    DependencyKind,
    DependencyManager,
    RiskLevel,
    UpgradeOutcome,
)


def normalize_package_name(name: str) -> str:
    """Return the PEP 503 canonical form of a project name."""

    return re.sub(r"[-_.]+", "-", name).lower()


class DependencyPackage(BaseModel):
    """A single resolved package in a lockfile graph."""

    name: str
    version: str
    source: str = "registry"
    direct: bool = False
    hashes: list[str] = Field(default_factory=list)
    markers: list[str] = Field(default_factory=list)
    extras: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)

    @property
    def key(self) -> str:
        return normalize_package_name(self.name)


class DependencyGraph(BaseModel):
    """The resolved dependency graph parsed from one lockfile."""

    manager: DependencyManager
    tool_version: str
    format_version: str
    manifest_path: str
    lockfile_path: str
    packages: list[DependencyPackage] = Field(default_factory=list)
    edges: list[tuple[str, str]] = Field(default_factory=list)

    @property
    def package_count(self) -> int:
        return len(self.packages)

    def packages_by_name(self) -> dict[str, list[DependencyPackage]]:
        result: dict[str, list[DependencyPackage]] = {}
        for package in self.packages:
            result.setdefault(package.key, []).append(package)
        return result

    def direct_names(self) -> set[str]:
        return {package.key for package in self.packages if package.direct}

    def chain_to(self, name: str) -> list[str]:
        """Return the shortest direct-to-target chain, including both ends."""

        target = normalize_package_name(name)
        direct = self.direct_names()
        if target in direct:
            return [target]
        adjacency: dict[str, list[str]] = {}
        for parent, child in self.edges:
            adjacency.setdefault(normalize_package_name(parent), []).append(
                normalize_package_name(child)
            )
        queue: list[list[str]] = [[node] for node in sorted(direct)]
        seen: set[str] = set(direct)
        while queue:
            path = queue.pop(0)
            node = path[-1]
            for child in sorted(adjacency.get(node, [])):
                if child == target:
                    return [*path, child]
                if child not in seen:
                    seen.add(child)
                    queue.append([*path, child])
        return []

    def reachable_from(self, name: str) -> set[str]:
        target = normalize_package_name(name)
        adjacency: dict[str, list[str]] = {}
        for parent, child in self.edges:
            adjacency.setdefault(normalize_package_name(parent), []).append(
                normalize_package_name(child)
            )
        reachable: set[str] = set()
        stack = [target]
        while stack:
            node = stack.pop()
            for child in adjacency.get(node, []):
                if child not in reachable:
                    reachable.add(child)
                    stack.append(child)
        return reachable


class DependencySnapshot(BaseModel):
    """A before/after resolved graph captured for one selected candidate."""

    id: str
    run_id: str
    candidate_id: str
    manager: DependencyManager
    tool_version: str
    lockfile_format_version: str
    manifest_path: str
    lockfile_path: str
    package_count: int = Field(ge=0, le=2000)
    before_graph: dict[str, Any]
    after_graph: dict[str, Any] | None = None
    created_at: str


class DependencyChange(BaseModel):
    """One package-level difference in a dependency snapshot."""

    id: str
    snapshot_id: str
    package: str
    kind: DependencyKind
    old_version: str | None = None
    new_version: str | None = None
    source: str | None = None
    reason: ChangeReason
    risk: RiskLevel
    chain: list[str] = Field(default_factory=list)
    churn_class: ChurnClass
    outcome: UpgradeOutcome
    created_at: str

    @model_validator(mode="after")
    def _validate_change(self) -> DependencyChange:
        if self.old_version is None and self.new_version is None:
            raise ValueError("a dependency change needs an old or new version")
        if self.churn_class is ChurnClass.UNRELATED and self.outcome is UpgradeOutcome.SELECTED:
            raise ValueError("unrelated churn cannot be selected")
        return self


class LockfileUpgradePlan(BaseModel):
    """A deterministic upgrade decision produced before touching the workspace."""

    manager: DependencyManager
    package: str
    current_version: str
    target_version: str
    direct: bool
    chain: list[str] = Field(default_factory=list)
    reason: ChangeReason
    risk: RiskLevel
    constraint_change: str | None = None
    source: str = "registry"
    manifest_path: str
    lockfile_path: str
    evidence: dict[str, Any] = Field(default_factory=dict)
