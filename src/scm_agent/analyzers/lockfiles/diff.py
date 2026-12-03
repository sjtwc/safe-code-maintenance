"""Classify before/after lockfile differences as target, required, or churn."""

from __future__ import annotations

from dataclasses import dataclass, field

from scm_agent.domain.dependencies import DependencyGraph, DependencyPackage, normalize_package_name
from scm_agent.domain.enums import ChurnClass


@dataclass(frozen=True)
class ClassifiedChange:
    package: str
    old_version: str | None
    new_version: str | None
    churn_class: ChurnClass
    source_changed: bool = False
    hash_only: bool = False
    metadata_changed: bool = False


@dataclass(frozen=True)
class DiffResult:
    changes: list[ClassifiedChange] = field(default_factory=list)
    format_changed: bool = False
    source_changes: list[str] = field(default_factory=list)

    @property
    def unrelated(self) -> list[ClassifiedChange]:
        return [change for change in self.changes if change.churn_class is ChurnClass.UNRELATED]


def _group(graph: DependencyGraph) -> dict[str, list[DependencyPackage]]:
    return graph.packages_by_name()


def _versions(packages: list[DependencyPackage]) -> tuple[str, ...]:
    return tuple(sorted({package.version for package in packages}))


def _sources(packages: list[DependencyPackage]) -> tuple[str, ...]:
    return tuple(sorted({package.source for package in packages}))


def _hashes(packages: list[DependencyPackage]) -> frozenset[str]:
    return frozenset(item for package in packages for item in package.hashes)


def _metadata(
    packages: list[DependencyPackage],
) -> frozenset[tuple[tuple[str, ...], tuple[str, ...]]]:
    return frozenset(
        (tuple(sorted(package.markers)), tuple(sorted(package.extras))) for package in packages
    )


def diff_graphs(
    before: DependencyGraph,
    after: DependencyGraph,
    *,
    target: str,
    target_version: str,
) -> DiffResult:
    """Compare resolved graphs and classify every package-level difference."""

    target_key = normalize_package_name(target)
    required = after.reachable_from(target_key)
    required.add(target_key)
    before_map = _group(before)
    after_map = _group(after)

    changes: list[ClassifiedChange] = []
    source_changes: list[str] = []
    for name in sorted(set(before_map) | set(after_map)):
        old_packages = before_map.get(name, [])
        new_packages = after_map.get(name, [])
        old_versions = _versions(old_packages)
        new_versions = _versions(new_packages)
        old_sources = _sources(old_packages)
        new_sources = _sources(new_packages)
        source_changed = bool(old_packages and new_packages and old_sources != new_sources)
        hash_only = (
            bool(old_packages)
            and bool(new_packages)
            and old_versions == new_versions
            and _hashes(old_packages) != _hashes(new_packages)
        )
        metadata_changed = (
            bool(old_packages)
            and bool(new_packages)
            and _metadata(old_packages) != _metadata(new_packages)
        )
        if (
            old_versions == new_versions
            and not source_changed
            and not hash_only
            and not metadata_changed
        ):
            continue

        if source_changed or hash_only or metadata_changed:
            churn = ChurnClass.UNRELATED
        elif name == target_key and new_versions == (target_version,):
            churn = ChurnClass.TARGET
        elif name in required:
            churn = ChurnClass.REQUIRED_TRANSITIVE
        else:
            churn = ChurnClass.UNRELATED
        if source_changed:
            source_changes.append(name)
        changes.append(
            ClassifiedChange(
                package=name,
                old_version=",".join(old_versions) or None,
                new_version=",".join(new_versions) or None,
                churn_class=churn,
                source_changed=source_changed,
                hash_only=hash_only,
                metadata_changed=metadata_changed,
            )
        )

    return DiffResult(
        changes=changes,
        format_changed=before.format_version != after.format_version,
        source_changes=source_changes,
    )
