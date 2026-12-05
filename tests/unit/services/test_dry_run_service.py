from __future__ import annotations

import uuid

from scm_agent.domain.enums import (
    CandidateKind,
    DryRunOutcome,
    GuardrailStatus,
    RiskLevel,
    RunMode,
    ValidationPhase,
    ValidationStatus,
)
from scm_agent.domain.models import (
    CandidateChange,
    GuardrailPolicy,
    MaintenanceRun,
    ProposedChangeSet,
    RepositoryConnection,
    ValidationResult,
    utc_now,
)
from scm_agent.services.dry_run_service import DryRunService


def _objects() -> tuple[
    MaintenanceRun,
    RepositoryConnection,
    CandidateChange,
    ProposedChangeSet,
    list[ValidationResult],
    GuardrailPolicy,
]:
    now = utc_now()
    repo = RepositoryConnection(
        id=str(uuid.uuid4()),
        owner="acme",
        name="demo",
        default_branch="main",
        bot_fork_owner="bot",
        created_at=now,
        updated_at=now,
    )
    run = MaintenanceRun(
        id=str(uuid.uuid4()),
        repository_id=repo.id,
        mode=RunMode.DRY_RUN,
        requested_by="tester",
        base_branch="main",
        created_at=now,
        updated_at=now,
        started_at=now,
        branch_name="agent/run-test",
    )
    candidate = CandidateChange(
        id=str(uuid.uuid4()),
        run_id=run.id,
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        target="demo==2.0.0",
        summary="Upgrade demo from 1.0.0 to 2.0.0",
        rationale="A newer low-risk release is available.",
        confidence=0.8,
        risk=RiskLevel.LOW,
        evidence={
            "package": "demo",
            "current": "1.0.0",
            "latest": "2.0.0",
            "source": "requirements.txt",
            "location": "line 1",
            "security": False,
        },
        created_at=now,
    )
    change_set = ProposedChangeSet(
        id=str(uuid.uuid4()),
        run_id=run.id,
        branch_name="agent/run-test",
        base_sha="a" * 40,
        head_sha="a" * 40,
        files_changed=1,
        lines_added=1,
        lines_removed=1,
        diff_summary="--- a/requirements.txt\n+++ b/requirements.txt\n-demo==1.0.0\n+demo==2.0.0\n",
        created_at=now,
    )
    validations = [
        ValidationResult(
            id=str(uuid.uuid4()),
            run_id=run.id,
            phase=ValidationPhase.POST_CHANGE,
            attempt=0,
            status=ValidationStatus.PASSED,
            checks=[{"name": "pytest", "ok": True}],
            started_at=now,
            finished_at=now,
        )
    ]
    guardrails = GuardrailPolicy(
        id=str(uuid.uuid4()),
        run_id=run.id,
        max_files=10,
        max_lines=300,
        allowed_kinds=["dependency_upgrade"],
        protected_paths=[".github/"],
        secret_scan_status=GuardrailStatus.PASSED,
        created_at=now,
    )
    return run, repo, candidate, change_set, validations, guardrails


def test_preview_is_labelled_and_has_no_pr_url() -> None:
    run, repo, candidate, change_set, validations, guardrails = _objects()
    service = DryRunService()
    preview = service.build_preview(
        run=run,
        repo=repo,
        candidate=candidate,
        change_set=change_set,
        validations=validations,
        guardrails=guardrails,
        mode=RunMode.DRY_RUN,
    )
    assert preview.is_preview is True
    assert preview.title == "fix(deps): bump demo to 2.0.0"
    assert "DRY RUN" in preview.body
    assert "No Draft PR was created" in preview.body
    assert "http" not in preview.body
    assert "## Validation" in preview.body
    assert "## Guardrails" in preview.body


def test_report_contains_required_evidence_and_outcome() -> None:
    run, repo, candidate, change_set, validations, guardrails = _objects()
    service = DryRunService()
    report = service.build_report(
        run=run,
        repo=repo,
        candidate=candidate,
        change_set=change_set,
        validations=validations,
        guardrails=guardrails,
        outcome=DryRunOutcome.ANALYSIS_COMPLETED,
        reason="Analysis completed and validation passed",
        diff_text=change_set.diff_summary,
    )
    assert report.outcome is DryRunOutcome.ANALYSIS_COMPLETED
    assert report.delivery_preview.is_preview is True
    assert report.report["mode"] == "dry_run"
    assert report.report["delivery"] is None
    assert report.report["remote_side_effects"] is False
    assert report.report["proposed_diff"]
    assert report.report["validations"][0]["status"] == "passed"


def test_report_redacts_sensitive_values() -> None:
    run, repo, candidate, change_set, validations, guardrails = _objects()
    service = DryRunService()
    report = service.build_report(
        run=run,
        repo=repo,
        candidate=candidate,
        change_set=change_set,
        validations=validations,
        guardrails=guardrails,
        outcome=DryRunOutcome.VALIDATION_FAILED,
        reason="checks failed",
        diff_text=(
            "https://user:pass@private.example/simple\n"
            "TOKEN=ghp_abcdefghijklmnopqrstuvwxyz0123456789\n"
        ),
    )
    rendered = str(report.report)
    assert "private.example" in rendered
    assert "user:pass" not in rendered
    assert "ghp_" not in rendered


def test_report_without_candidate_is_still_valid() -> None:
    run, repo, _candidate, _change_set, _validations, _guardrails = _objects()
    service = DryRunService()
    report = service.build_report(
        run=run,
        repo=repo,
        candidate=None,
        change_set=None,
        validations=[],
        guardrails=None,
        outcome=DryRunOutcome.NO_CANDIDATE,
        reason="No eligible candidate was found",
        diff_text="",
    )
    assert report.outcome is DryRunOutcome.NO_CANDIDATE
    assert report.report["candidate"] is None
    assert "No deliverable change" in report.delivery_preview.body
