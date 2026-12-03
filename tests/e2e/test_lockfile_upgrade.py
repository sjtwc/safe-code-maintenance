from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scm_agent.analyzers.lockfiles.detection import DetectedLockfile
from scm_agent.analyzers.lockfiles.diff import ClassifiedChange, DiffResult
from scm_agent.domain.dependencies import (
    DependencyChange,
    DependencyGraph,
    DependencyPackage,
    DependencySnapshot,
)
from scm_agent.domain.enums import (
    CandidateKind,
    ChangeReason,
    ChurnClass,
    DependencyKind,
    DependencyManager,
    RiskLevel,
    RunStatus,
    UpgradeOutcome,
)
from scm_agent.domain.models import CandidateChange, utc_now
from scm_agent.services.dependency_service import ApplyResult
from tests.fixtures.fakes import FakeDependencyAnalyzer
from tests.integration.test_run_happy_path import _build_service

pytestmark = pytest.mark.e2e


def _graph(version: str) -> DependencyGraph:
    return DependencyGraph(
        manager=DependencyManager.UV,
        tool_version="uv 0.9.0",
        format_version="1",
        manifest_path="pyproject.toml",
        lockfile_path="uv.lock",
        packages=[
            DependencyPackage(name="requests", version=version, direct=True),
            DependencyPackage(name="urllib3", version="2.0.7"),
        ],
        edges=[("requests", "urllib3")],
    )


class FakeLockfileService:
    def apply(self, candidate: CandidateChange, workspace: Path) -> ApplyResult:
        pyproject = workspace / "pyproject.toml"
        pyproject.write_text(
            pyproject.read_text(encoding="utf-8").replace(
                "requests==2.31.0", "requests>=2.31.0,<3.0.0"
            ),
            encoding="utf-8",
        )
        lock = workspace / "uv.lock"
        lock.write_text(
            lock.read_text(encoding="utf-8").replace('version = "2.31.0"', 'version = "2.32.0"'),
            encoding="utf-8",
        )
        before = _graph("2.31.0")
        after = _graph("2.32.0")
        diff = DiffResult(
            changes=[
                ClassifiedChange(
                    package="requests",
                    old_version="2.31.0",
                    new_version="2.32.0",
                    churn_class=ChurnClass.TARGET,
                )
            ]
        )
        detection = DetectedLockfile(
            manager=DependencyManager.UV,
            manifest_path=workspace / "pyproject.toml",
            lockfile_path=workspace / "uv.lock",
            format_version="1",
            tool_version="uv 0.9.0",
        )
        return ApplyResult(
            detection=detection,
            before_graph=before,
            after_graph=after,
            diff=diff,
            constraint_change=">=2.31.0,<3.0.0",
        )

    def build_snapshot(
        self, run_id: str, candidate_id: str, result: ApplyResult
    ) -> DependencySnapshot:
        return DependencySnapshot(
            id="snapshot-1",
            run_id=run_id,
            candidate_id=candidate_id,
            manager=DependencyManager.UV,
            tool_version="uv 0.9.0",
            lockfile_format_version="1",
            manifest_path="pyproject.toml",
            lockfile_path="uv.lock",
            package_count=2,
            before_graph=result.before_graph.model_dump(mode="json"),
            after_graph=result.after_graph.model_dump(mode="json"),
            created_at=utc_now(),
        )

    def build_changes(
        self, snapshot_id: str, candidate: CandidateChange, result: ApplyResult
    ) -> list[DependencyChange]:
        return [
            DependencyChange(
                id="change-1",
                snapshot_id=snapshot_id,
                package="requests",
                kind=DependencyKind.DIRECT,
                old_version="2.31.0",
                new_version="2.32.0",
                source="registry",
                reason=ChangeReason.OUTDATED,
                risk=RiskLevel.LOW,
                chain=["requests"],
                churn_class=ChurnClass.TARGET,
                outcome=UpgradeOutcome.SELECTED,
                created_at=utc_now(),
            )
        ]


def test_lockfile_upgrade_opens_draft_pr_with_evidence(tmp_path: Path) -> None:
    candidate = CandidateChange(
        id="candidate-lockfile",
        run_id="placeholder",
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        target="requests==2.32.0",
        summary="Upgrade requests from 2.31.0 to 2.32.0",
        rationale="Newer low-risk release is available for a direct dependency",
        confidence=0.75,
        risk=RiskLevel.LOW,
        evidence={
            "strategy": "lockfile",
            "manager": "uv",
            "package": "requests",
            "current": "2.31.0",
            "latest": "2.32.0",
            "source": "registry",
            "location": "lockfile",
            "security": False,
            "advisories": [],
            "direct": True,
            "dependency_kind": "direct",
            "chain": ["requests"],
            "constraint": "==2.31.0",
            "constraint_change_required": True,
            "reason": "outdated",
            "lockfile": "uv.lock",
            "manifest": "pyproject.toml",
            "format_version": "1",
            "tool_version": "uv 0.9.0",
            "risk": "low",
        },
        created_at=utc_now(),
    )
    service, store, host, upstream, _fork, base_sha = _build_service(
        tmp_path,
        verify_sequences=[[True], [True]],
        dependency_analyzer=FakeDependencyAnalyzer(candidate),
        dependency_service=FakeLockfileService(),
    )
    (upstream / "uv.lock").write_text(
        'version = 1\n\n[[package]]\nname = "requests"\nversion = "2.31.0"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
        'dependencies = [{ name = "urllib3" }]\n\n'
        '[[package]]\nname = "urllib3"\nversion = "2.0.7"\n'
        'source = { registry = "https://pypi.org/simple" }\n',
        encoding="utf-8",
    )
    (upstream / "pyproject.toml").write_text(
        '[project]\nname = "app"\nversion = "0.1.0"\ndependencies = ["requests==2.31.0"]\n',
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "."], cwd=upstream, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "build: add lockfile fixture"],
        cwd=upstream,
        check=True,
        capture_output=True,
    )

    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="deps")

    assert run.status is RunStatus.AWAITING_HUMAN
    pr = store.get_pull_request_for_run(run.id)
    assert pr is not None and pr.is_draft is True
    assert host.merge_calls == 0
    report = service.report(run.id)
    assert report["dependency_snapshot"]["manager"] == "uv"
    assert report["dependency_changes"][0]["package"] == "requests"
    actions = [event.action for event in store.list_audit_events(run.id)]
    assert "dependency.applied" in actions
    assert "dependency.diffed" in actions
    assert "dependency.verified" in actions
    assert base_sha
