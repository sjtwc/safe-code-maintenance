from __future__ import annotations

import time
import uuid

from scm_agent.domain.enums import CandidateKind, DryRunOutcome, RiskLevel, RunMode
from scm_agent.domain.models import (
    CandidateChange,
    MaintenanceRun,
    RepositoryConnection,
    utc_now,
)
from scm_agent.services.dry_run_service import DryRunService


def test_dry_run_report_generation_is_bounded(tmp_path) -> None:  # type: ignore[no-untyped-def]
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
    )
    candidate = CandidateChange(
        id=str(uuid.uuid4()),
        run_id=run.id,
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        target="demo==2.0.0",
        summary="Upgrade demo",
        rationale="Newer release",
        confidence=0.8,
        risk=RiskLevel.LOW,
        evidence={"package": "demo", "current": "1.0.0", "latest": "2.0.0"},
        created_at=now,
    )
    diff = "\n".join(f"+line {index}" for index in range(20_000))
    started = time.perf_counter()
    report = DryRunService().build_report(
        run=run,
        repo=repo,
        candidate=candidate,
        change_set=None,
        validations=[],
        guardrails=None,
        outcome=DryRunOutcome.ANALYSIS_COMPLETED,
        reason="done",
        diff_text=diff,
    )
    elapsed = time.perf_counter() - started
    assert report.delivery_preview.is_preview is True
    assert elapsed < 2.0
