"""Lockfile-aware candidate selection, upgrade application, and evidence."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
from packaging.version import InvalidVersion, Version

from scm_agent.analyzers.lockfiles.detection import DetectedLockfile, detect_lockfile
from scm_agent.analyzers.lockfiles.diff import ClassifiedChange, DiffResult, diff_graphs
from scm_agent.analyzers.lockfiles.graph import build_graph, read_manifest
from scm_agent.analyzers.lockfiles.redaction import sanitize_source
from scm_agent.analyzers.lockfiles.tooling import CommandRunner, run_command
from scm_agent.analyzers.lockfiles.updater import (
    constraint_allows,
    regenerate_and_verify,
    widen_manifest,
)
from scm_agent.analyzers.lockfiles.vulnerabilities import (
    Vulnerabilities,
    find_vulnerabilities,
)
from scm_agent.domain.dependencies import (
    DependencyChange,
    DependencyGraph,
    DependencyPackage,
    DependencySnapshot,
    LockfileUpgradePlan,
)
from scm_agent.domain.enums import (
    CandidateKind,
    ChangeReason,
    ChurnClass,
    DependencyKind,
    DependencyManager,
    RiskLevel,
    UpgradeOutcome,
)
from scm_agent.domain.errors import (
    LockfileFormatChangedError,
    NoCompatibleVersionError,
    SourceChangeError,
    UnrelatedChurnError,
)
from scm_agent.domain.models import CandidateChange, utc_now

PypiFetcher = Callable[[str], dict[str, Any] | None]

_PACKAGE_SOURCE_EXCLUDED = {"editable", "path", "git", "directory", "virtual"}


def _default_pypi_fetcher(name: str) -> dict[str, Any] | None:
    try:
        response = requests.get(f"https://pypi.org/pypi/{name}/json", timeout=10)
        if response.status_code != 200:
            return None
        data = response.json()
        return data if isinstance(data, dict) else None
    except requests.RequestException:
        return None


@dataclass(frozen=True)
class ApplyResult:
    detection: DetectedLockfile
    before_graph: DependencyGraph
    after_graph: DependencyGraph
    diff: DiffResult
    constraint_change: str | None


class DependencyService:
    """Coordinates detection, selection, regeneration, and evidence."""

    def __init__(
        self,
        *,
        max_lockfile_size_mb: int = 5,
        tool_timeout: int = 300,
        max_lockfile_packages: int = 50,
        runner: CommandRunner = run_command,
        audit_runner: CommandRunner = run_command,
        pypi_fetcher: PypiFetcher | None = None,
    ) -> None:
        self.max_lockfile_size_mb = max_lockfile_size_mb
        self.tool_timeout = tool_timeout
        self.max_lockfile_packages = max_lockfile_packages
        self.runner = runner
        self.audit_runner = audit_runner
        self.pypi = pypi_fetcher or _default_pypi_fetcher

    # ------------------------------------------------------------------
    # Detection and selection
    # ------------------------------------------------------------------
    def detect(self, workspace: Path) -> DetectedLockfile | None:
        return detect_lockfile(
            workspace,
            max_size_mb=self.max_lockfile_size_mb,
            runner=self.runner,
            timeout=self.tool_timeout,
        )

    def find_candidates(self, run_id: str, workspace: Path) -> list[CandidateChange] | None:
        """Return lockfile candidates, or ``None`` when no lockfile is present."""

        detection = self.detect(workspace)
        if detection is None:
            return None
        graph = build_graph(workspace, detection.manager, tool_version=detection.tool_version)
        vulnerabilities = find_vulnerabilities(graph, runner=self.audit_runner)
        manifest = read_manifest(workspace)
        candidates: list[CandidateChange] = []
        for package in sorted(graph.packages, key=lambda item: item.key):
            if package.source in _PACKAGE_SOURCE_EXCLUDED:
                continue
            is_security = package.key in vulnerabilities.names
            if not package.direct and not is_security:
                continue
            candidate = self._candidate_for(
                run_id=run_id,
                workspace=workspace,
                detection=detection,
                graph=graph,
                package=package,
                constraint=manifest.constraints.get(package.key, "*"),
                vulnerabilities=vulnerabilities,
                is_security=is_security,
            )
            if candidate is not None:
                candidates.append(candidate)
        return candidates

    def _candidate_for(
        self,
        *,
        run_id: str,
        workspace: Path,
        detection: DetectedLockfile,
        graph: DependencyGraph,
        package: DependencyPackage,
        constraint: str,
        vulnerabilities: Vulnerabilities,
        is_security: bool,
    ) -> CandidateChange | None:
        try:
            current = Version(package.version)
        except InvalidVersion:
            return None
        payload = self.pypi(package.name)
        if not payload:
            return None
        latest = self._target_version(payload, current, is_security=is_security)
        if latest is None or latest <= current:
            return None
        same_major = latest.major == current.major
        if not same_major and not is_security:
            return None
        if not same_major and is_security:
            risk = RiskLevel.HIGH
        elif latest.minor > current.minor:
            risk = RiskLevel.MEDIUM
        else:
            risk = RiskLevel.LOW
        constraint_change = None if constraint_allows(constraint, str(latest)) else str(constraint)
        chain = graph.chain_to(package.key)
        reason = ChangeReason.SECURITY if is_security else ChangeReason.OUTDATED
        confidence = 0.9 if is_security else (0.75 if risk is RiskLevel.LOW else 0.65)
        advisories = vulnerabilities.for_package(package.name)
        evidence: dict[str, Any] = {
            "strategy": "lockfile",
            "manager": detection.manager.value,
            "package": package.name,
            "current": str(current),
            "latest": str(latest),
            "source": sanitize_source(package.source),
            "location": str(package.source) if package.source != "registry" else "lockfile",
            "security": is_security,
            "advisories": advisories,
            "direct": package.direct,
            "dependency_kind": (
                DependencyKind.DIRECT.value if package.direct else DependencyKind.TRANSITIVE.value
            ),
            "chain": chain,
            "constraint": constraint,
            "constraint_change_required": constraint_change is not None,
            "reason": reason.value,
            "lockfile": detection.lockfile_path.name,
            "manifest": detection.manifest_path.name,
            "format_version": detection.format_version,
            "tool_version": detection.tool_version,
            "risk": risk.value,
        }
        kind_label = "direct" if package.direct else "transitive"
        rationale = (
            f"Security-relevant {kind_label} dependency upgrade"
            if is_security
            else f"Newer {risk.value}-risk release is available for a {kind_label} dependency"
        )
        return CandidateChange(
            id=str(uuid.uuid4()),
            run_id=run_id,
            kind=CandidateKind.DEPENDENCY_UPGRADE,
            target=f"{package.name}=={latest}",
            summary=f"Upgrade {package.name} from {current} to {latest}",
            rationale=rationale,
            confidence=confidence,
            risk=risk,
            evidence=evidence,
            created_at=utc_now(),
        )

    @staticmethod
    def _target_version(
        payload: dict[str, Any],
        current: Version,
        *,
        is_security: bool,
    ) -> Version | None:
        versions: list[Version] = []
        releases = payload.get("releases")
        if isinstance(releases, dict):
            for raw, files in releases.items():
                try:
                    version = Version(str(raw))
                except InvalidVersion:
                    continue
                if version.is_prerelease:
                    continue
                if (
                    isinstance(files, list)
                    and files
                    and all(isinstance(item, dict) and item.get("yanked") for item in files)
                ):
                    continue
                versions.append(version)
        if not versions:
            info = payload.get("info", {})
            raw_latest = info.get("version") if isinstance(info, dict) else None
            if raw_latest:
                try:
                    versions = [Version(str(raw_latest))]
                except InvalidVersion:
                    return None
        if not versions:
            return None
        if is_security:
            # A security fix may require a major bump; the manifest is widened
            # during application and the change is labelled high risk.
            return max(versions)
        same_major = [version for version in versions if version.major == current.major]
        return max(same_major) if same_major else None

    # ------------------------------------------------------------------
    # Application
    # ------------------------------------------------------------------
    def apply(self, candidate: CandidateChange, workspace: Path) -> ApplyResult:
        evidence = candidate.evidence
        if evidence.get("strategy") != "lockfile":
            raise NoCompatibleVersionError("Candidate is not a lockfile-aware upgrade")
        detection = self.detect(workspace)
        if detection is None:
            raise NoCompatibleVersionError("The repository no longer has a supported lockfile")
        package = str(evidence.get("package", ""))
        target_version = str(evidence.get("latest", ""))
        if not package or not target_version:
            raise NoCompatibleVersionError("Candidate is missing the package or target version")

        before_graph = build_graph(
            workspace, detection.manager, tool_version=detection.tool_version
        )
        constraint_change = widen_manifest(workspace, detection.manager, package, target_version)
        after_graph = regenerate_and_verify(
            workspace,
            detection,
            package,
            target_version,
            runner=self.runner,
            timeout=self.tool_timeout,
        )
        diff = diff_graphs(
            before_graph,
            after_graph,
            target=package,
            target_version=target_version,
        )
        if diff.format_changed:
            raise LockfileFormatChangedError("The lockfile format version changed")
        if diff.source_changes:
            raise SourceChangeError(
                "The lockfile changed a package source",
                details={"packages": diff.source_changes},
            )
        if diff.unrelated:
            raise UnrelatedChurnError(
                "The lockfile contains unrelated package changes",
                details={"packages": [change.package for change in diff.unrelated]},
            )
        if len(diff.changes) > self.max_lockfile_packages:
            raise UnrelatedChurnError(
                f"Lockfile changed {len(diff.changes)} packages, above the "
                f"{self.max_lockfile_packages} package allowance"
            )
        return ApplyResult(
            detection=detection,
            before_graph=before_graph,
            after_graph=after_graph,
            diff=diff,
            constraint_change=constraint_change,
        )

    # ------------------------------------------------------------------
    # Evidence
    # ------------------------------------------------------------------
    def plan(self, candidate: CandidateChange) -> LockfileUpgradePlan:
        evidence = candidate.evidence
        return LockfileUpgradePlan(
            manager=_manager(evidence),
            package=str(evidence.get("package", "")),
            current_version=str(evidence.get("current", "")),
            target_version=str(evidence.get("latest", "")),
            direct=bool(evidence.get("direct", False)),
            chain=[str(item) for item in evidence.get("chain", [])],
            reason=ChangeReason(str(evidence.get("reason", ChangeReason.OUTDATED.value))),
            risk=RiskLevel(str(evidence.get("risk", RiskLevel.LOW.value))),
            constraint_change=(
                str(evidence.get("constraint"))
                if evidence.get("constraint_change_required")
                else None
            ),
            source=sanitize_source(str(evidence.get("source", "registry"))),
            manifest_path=str(evidence.get("manifest", "pyproject.toml")),
            lockfile_path=str(evidence.get("lockfile", "")),
            evidence=evidence,
        )

    def build_snapshot(
        self, run_id: str, candidate_id: str, result: ApplyResult
    ) -> DependencySnapshot:
        return DependencySnapshot(
            id=str(uuid.uuid4()),
            run_id=run_id,
            candidate_id=candidate_id,
            manager=result.detection.manager,
            tool_version=result.detection.tool_version,
            lockfile_format_version=result.after_graph.format_version,
            manifest_path=result.after_graph.manifest_path,
            lockfile_path=result.after_graph.lockfile_path,
            package_count=result.after_graph.package_count,
            before_graph=result.before_graph.model_dump(mode="json"),
            after_graph=result.after_graph.model_dump(mode="json"),
            created_at=utc_now(),
        )

    def build_changes(
        self,
        snapshot_id: str,
        candidate: CandidateChange,
        result: ApplyResult,
    ) -> list[DependencyChange]:
        plan = self.plan(candidate)
        changes: list[DependencyChange] = []
        for change in result.diff.changes:
            changes.append(self._change(snapshot_id, plan, change, result.after_graph))
        return changes

    def _change(
        self,
        snapshot_id: str,
        plan: LockfileUpgradePlan,
        change: ClassifiedChange,
        after_graph: DependencyGraph,
    ) -> DependencyChange:
        direct = change.package in after_graph.direct_names()
        outcome = (
            UpgradeOutcome.SELECTED
            if change.churn_class is not ChurnClass.UNRELATED
            else UpgradeOutcome.REJECTED_CHURN
        )
        return DependencyChange(
            id=str(uuid.uuid4()),
            snapshot_id=snapshot_id,
            package=change.package,
            kind=DependencyKind.DIRECT if direct else DependencyKind.TRANSITIVE,
            old_version=change.old_version,
            new_version=change.new_version,
            source=plan.source,
            reason=plan.reason,
            risk=plan.risk,
            chain=after_graph.chain_to(change.package),
            churn_class=change.churn_class,
            outcome=outcome,
            created_at=utc_now(),
        )


def _manager(evidence: dict[str, Any]) -> DependencyManager:
    return DependencyManager(str(evidence.get("manager", DependencyManager.UV.value)))
