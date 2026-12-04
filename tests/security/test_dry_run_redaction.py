from __future__ import annotations

import uuid

from scm_agent.domain.enums import (
    CandidateKind,
    DryRunOutcome,
    GuardrailStatus,
    RiskLevel,
    RunMode,
)
from scm_agent.domain.models import (
    CandidateChange,
    GuardrailPolicy,
    MaintenanceRun,
    RepositoryConnection,
    utc_now,
)
from scm_agent.services.dry_run_service import DryRunService


def test_dry_run_report_never_retains_credentials_or_private_urls() -> None:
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
    report = DryRunService().build_report(
        run=run,
        repo=repo,
        candidate=candidate,
        change_set=None,
        validations=[],
        guardrails=guardrails,
        outcome=DryRunOutcome.VALIDATION_FAILED,
        reason="checks failed",
        diff_text=(
            "https://user:pass@private.example/simple\n"
            "Authorization: Bearer abc.def.ghi\n"
            "TOKEN=ghp_abcdefghijklmnopqrstuvwxyz0123456789\n"
        ),
    )
    rendered = str(report.report) + report.delivery_preview.body
    assert "user:pass" not in rendered
    assert "ghp_" not in rendered
    assert "Bearer abc" not in rendered
    assert "private.example" in rendered
