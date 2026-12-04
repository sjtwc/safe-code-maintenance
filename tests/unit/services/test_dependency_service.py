from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from scm_agent.domain.enums import ChurnClass, DependencyKind, RiskLevel
from scm_agent.domain.errors import (
    TargetNotResolvedError,
    UnrelatedChurnError,
)
from scm_agent.services.dependency_service import DependencyService
from tests.fixtures.lockfile_builders import (
    FakeAuditRunner,
    FakeCommandRunner,
    pypi_payload,
    write_uv_workspace,
)


def service(
    payloads: dict[str, dict[str, Any]],
    *,
    vulnerabilities: dict[str, list[str]] | None = None,
    runner: FakeCommandRunner | None = None,
) -> DependencyService:
    return DependencyService(
        runner=runner or FakeCommandRunner(),
        audit_runner=FakeAuditRunner(vulnerabilities),
        pypi_fetcher=lambda name: payloads.get(name),
    )


def test_no_lockfile_returns_none(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("demo==1.0.0\n", encoding="utf-8")
    assert service({}).find_candidates("run-1", tmp_path) is None


def test_direct_candidate_selection(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path, constraint="==2.31.0")
    candidates = service(
        {
            "requests": pypi_payload(["2.31.0", "2.32.0", "3.0.0"]),
            "urllib3": pypi_payload(["2.0.7", "2.2.0"]),
        }
    ).find_candidates("run-1", workspace)
    assert candidates is not None
    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.target == "requests==2.32.0"
    assert candidate.evidence["direct"] is True
    assert candidate.evidence["reason"] == "outdated"
    assert candidate.risk is RiskLevel.MEDIUM


def test_security_transitive_candidate(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path)
    candidates = service(
        {
            "requests": pypi_payload(["2.31.0"]),
            "urllib3": pypi_payload(["2.0.7", "2.2.0"]),
        },
        vulnerabilities={"urllib3": ["CVE-2024-0001"]},
    ).find_candidates("run-1", workspace)
    assert candidates is not None
    assert [candidate.target for candidate in candidates] == ["urllib3==2.2.0"]
    assert candidates[0].evidence["direct"] is False
    assert candidates[0].evidence["reason"] == "security"
    assert candidates[0].evidence["chain"] == ["requests", "urllib3"]


def test_major_upgrade_only_for_security(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path, constraint="==2.31.0")
    payloads = {"requests": pypi_payload(["2.31.0", "3.0.0"])}
    assert service(payloads).find_candidates("run-1", workspace) == []

    candidates = service(payloads, vulnerabilities={"requests": ["CVE"]}).find_candidates(
        "run-1", workspace
    )
    assert candidates is not None
    assert candidates[0].target == "requests==3.0.0"
    assert candidates[0].risk is RiskLevel.HIGH


def test_prerelease_and_yanked_versions_are_excluded(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path, constraint="==2.31.0")
    payload = pypi_payload(["2.31.0", "2.32.0rc1", "2.33.0"], yanked={"2.33.0"})
    candidates = service({"requests": payload}).find_candidates("run-1", workspace)
    # Only the current version remains eligible, so no candidate is produced.
    assert candidates == []


def test_apply_produces_snapshot_and_classified_changes(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path, constraint="==2.31.0")
    runner = FakeCommandRunner(rewrite=True, regenerate={"requests": "2.32.0"})
    dependency_service = service(
        {"requests": pypi_payload(["2.31.0", "2.32.0"])},
        runner=runner,
    )
    candidates = dependency_service.find_candidates("run-1", workspace)
    assert candidates
    result = dependency_service.apply(candidates[0], workspace)
    assert result.constraint_change == ">=2.31.0,<3.0.0"
    assert [change.package for change in result.diff.changes] == ["requests"]
    assert result.diff.changes[0].churn_class is ChurnClass.TARGET

    snapshot = dependency_service.build_snapshot("run-1", candidates[0].id, result)
    changes = dependency_service.build_changes(snapshot.id, candidates[0], result)
    assert snapshot.package_count == 2
    assert snapshot.after_graph is not None
    assert changes[0].package == "requests"
    assert changes[0].kind is DependencyKind.DIRECT
    assert changes[0].outcome.value == "selected"


def test_apply_rejects_unrelated_churn(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path, constraint="==2.31.0")
    runner = FakeCommandRunner(
        rewrite=True,
        regenerate={"requests": "2.32.0"},
        extra_package=("left-pad", "1.0.0"),
    )
    dependency_service = service(
        {"requests": pypi_payload(["2.31.0", "2.32.0"])},
        runner=runner,
    )
    candidates = dependency_service.find_candidates("run-1", workspace)
    assert candidates
    with pytest.raises(UnrelatedChurnError):
        dependency_service.apply(candidates[0], workspace)


def test_apply_rejects_unresolved_target(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path, constraint="==2.31.0")
    dependency_service = service(
        {"requests": pypi_payload(["2.31.0", "2.32.0"])},
        runner=FakeCommandRunner(rewrite=False),
    )
    candidates = dependency_service.find_candidates("run-1", workspace)
    assert candidates
    with pytest.raises(TargetNotResolvedError):
        dependency_service.apply(candidates[0], workspace)


def test_plan_preserves_candidate_evidence(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path, constraint="==2.31.0")
    dependency_service = service(
        {"requests": pypi_payload(["2.31.0", "2.32.0"])},
    )
    candidates = dependency_service.find_candidates("run-1", workspace)
    assert candidates
    plan = dependency_service.plan(candidates[0])
    assert plan.package == "requests"
    assert plan.current_version == "2.31.0"
    assert plan.target_version == "2.32.0"
    assert plan.direct is True
    assert plan.constraint_change == str(candidates[0].evidence["constraint"])


def test_apply_transitive_security_upgrade(tmp_path: Path) -> None:
    workspace = write_uv_workspace(tmp_path)
    runner = FakeCommandRunner(rewrite=True, regenerate={"urllib3": "2.0.8"})
    dependency_service = service(
        {
            "requests": pypi_payload(["2.31.0"]),
            "urllib3": pypi_payload(["2.0.7", "2.0.8"]),
        },
        vulnerabilities={"urllib3": ["CVE-2024-0002"]},
        runner=runner,
    )
    candidates = dependency_service.find_candidates("run-1", workspace)
    assert candidates
    result = dependency_service.apply(candidates[0], workspace)
    assert result.constraint_change is None
    target_change = next(change for change in result.diff.changes if change.package == "urllib3")
    assert target_change.churn_class is ChurnClass.TARGET
    assert result.diff.unrelated == []


def test_run_service_wires_lockfile_detection() -> None:
    # The default analyzer is constructed with the lockfile service so manual,
    # scheduled, and multi-repository runs share one detection path.
    import inspect

    from scm_agent.services.run_service import RunService

    source = inspect.getsource(RunService.__init__)
    assert "lockfile_service=self.dependency_service" in source
