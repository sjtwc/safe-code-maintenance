from __future__ import annotations

import uuid

from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.domain.enums import (
    ActorType,
    CandidateKind,
    GuardrailStatus,
    PullRequestState,
    RiskLevel,
    ValidationPhase,
    ValidationStatus,
)
from scm_agent.domain.models import (
    CandidateChange,
    DecisionAction,
    DraftPullRequest,
    GuardrailPolicy,
    HumanDecision,
    MaintenanceRun,
    ProposedChangeSet,
    RepositoryConnection,
    ValidationResult,
    utc_now,
)
from scm_agent.services.report_service import ReportService


def _seed(store: SqliteStore) -> tuple[RepositoryConnection, MaintenanceRun]:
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
    store.add_repository(repo)
    run = MaintenanceRun(
        id=str(uuid.uuid4()),
        repository_id=repo.id,
        requested_by="tester",
        base_branch="main",
        created_at=now,
        updated_at=now,
        branch_name="agent/run-test",
    )
    store.create_run(run)
    return repo, run


def test_report_build_and_render(store: SqliteStore) -> None:
    repo, run = _seed(store)
    candidate = CandidateChange(
        id=str(uuid.uuid4()),
        run_id=run.id,
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        target="demo==2.0.0",
        summary="Upgrade demo",
        rationale="Newer release",
        confidence=0.8,
        risk=RiskLevel.LOW,
        selected=True,
        created_at=utc_now(),
    )
    store.add_candidate(candidate)
    store.select_candidate(run.id, candidate.id)
    store.add_change_set(
        ProposedChangeSet(
            id=str(uuid.uuid4()),
            run_id=run.id,
            branch_name="agent/run-test",
            base_sha="a" * 40,
            head_sha="b" * 40,
            files_changed=1,
            lines_added=1,
            lines_removed=1,
            diff_summary="diff",
            created_at=utc_now(),
        )
    )
    store.add_validation(
        ValidationResult(
            id=str(uuid.uuid4()),
            run_id=run.id,
            phase=ValidationPhase.BASELINE,
            attempt=0,
            status=ValidationStatus.PASSED,
            checks=[{"name": "pytest", "ok": True}],
            started_at=utc_now(),
            finished_at=utc_now(),
        )
    )
    store.add_guardrail_snapshot(
        GuardrailPolicy(
            id=str(uuid.uuid4()),
            run_id=run.id,
            max_files=10,
            max_lines=300,
            allowed_kinds=["dependency_upgrade"],
            protected_paths=[".github/"],
            secret_scan_status=GuardrailStatus.PASSED,
            created_at=utc_now(),
        )
    )
    store.upsert_pull_request(
        DraftPullRequest(
            id=str(uuid.uuid4()),
            run_id=run.id,
            repository_id=repo.id,
            number=7,
            url="https://example.test/pull/7",
            head_ref="bot:agent/run-test",
            base_ref="main",
            state=PullRequestState.DRAFT,
            is_draft=True,
            created_at=utc_now(),
            updated_at=utc_now(),
        )
    )
    store.add_human_decision(
        HumanDecision(
            id=str(uuid.uuid4()),
            run_id=run.id,
            pr_number=7,
            reviewer="alice",
            action=DecisionAction.APPROVED,
            decided_at=utc_now(),
            recorded_at=utc_now(),
        )
    )
    store.add_audit_event(run.id, ActorType.AGENT, "agent", "run.created", {})

    report = ReportService(store).build(run.id)
    assert report["run"]["id"] == run.id
    assert report["candidates"][0]["selected"] is True
    assert report["pull_request"]["number"] == 7
    markdown = ReportService(store).render_markdown(report)
    assert "## Candidates" in markdown
    assert "Upgrade demo" in markdown
    assert "https://example.test/pull/7" in markdown
    assert ReportService.to_json(report).startswith("{")


def test_report_includes_dependency_evidence(store: SqliteStore) -> None:
    from scm_agent.adapters.persistence.dependency_store import DependencyStore
    from scm_agent.domain.dependencies import DependencyChange, DependencySnapshot
    from scm_agent.domain.enums import (
        ChangeReason,
        ChurnClass,
        DependencyKind,
        DependencyManager,
        UpgradeOutcome,
    )

    _repo, run = _seed(store)
    candidate = CandidateChange(
        id=str(uuid.uuid4()),
        run_id=run.id,
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        target="requests==2.32.0",
        summary="Upgrade requests",
        rationale="Newer release",
        confidence=0.8,
        risk=RiskLevel.LOW,
        selected=True,
        created_at=utc_now(),
    )
    store.add_candidate(candidate)
    dependencies = DependencyStore(store.factory)
    snapshot = DependencySnapshot(
        id=str(uuid.uuid4()),
        run_id=run.id,
        candidate_id=candidate.id,
        manager=DependencyManager.UV,
        tool_version="uv 0.9.0",
        lockfile_format_version="1",
        manifest_path="pyproject.toml",
        lockfile_path="uv.lock",
        package_count=2,
        before_graph={"packages": []},
        after_graph={"packages": []},
        created_at=utc_now(),
    )
    dependencies.add_snapshot(snapshot)
    dependencies.add_changes(
        [
            DependencyChange(
                id=str(uuid.uuid4()),
                snapshot_id=snapshot.id,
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
    )

    service = ReportService(store, dependency_store=dependencies)
    report = service.build(run.id)
    assert report["dependency_snapshot"]["manager"] == "uv"
    assert report["dependency_changes"][0]["package"] == "requests"
    markdown = service.render_markdown(report)
    assert "## Dependency evidence" in markdown
    assert "requests 2.31.0 -> 2.32.0" in markdown
    assert "chain=requests" in markdown


def test_report_labels_dry_run_and_hides_pr(store: SqliteStore) -> None:
    from scm_agent.adapters.persistence.dry_run_store import DryRunStore
    from scm_agent.domain.dry_run import DeliveryPreview, DryRunReport
    from scm_agent.domain.enums import DryRunOutcome, RunMode

    _repo, run = _seed(store)
    store.update_run(run.id, mode=RunMode.DRY_RUN.value, analysis_outcome="analysis_completed")
    dry_runs = DryRunStore(store.factory)
    dry_runs.add_report(
        DryRunReport(
            id=str(uuid.uuid4()),
            run_id=run.id,
            mode=RunMode.DRY_RUN,
            outcome=DryRunOutcome.ANALYSIS_COMPLETED,
            duration_seconds=42,
            delivery_preview=DeliveryPreview(
                title="fix(deps): bump demo to 2.0.0",
                body="> **DRY RUN**\n",
                branch_name="agent/run-test",
                base_branch="main",
            ),
            report={"mode": "dry_run", "delivery": None},
            created_at=utc_now(),
        )
    )
    service = ReportService(store, dry_run_store=dry_runs)
    report = service.build(run.id)
    assert report["dry_run_report"]["outcome"] == "analysis_completed"
    assert report["dry_run_report"]["delivery_preview"]["is_preview"] is True
    markdown = service.render_markdown(report)
    assert "# Dry-Run Analysis:" in markdown
    assert "## Delivery preview" in markdown
    assert "No Draft PR was created" in markdown
    assert "https://example.test" not in markdown
