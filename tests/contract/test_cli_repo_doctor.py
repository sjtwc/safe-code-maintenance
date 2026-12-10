from __future__ import annotations

import uuid
from pathlib import Path

from typer.testing import CliRunner

from scm_agent.adapters.persistence.db import create_db_engine, create_session_factory, init_db
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.cli.app import app
from scm_agent.cli.context import AppContext
from scm_agent.config import Settings
from scm_agent.domain.diagnostics import (
    DiagnosticCheck,
    FleetDiagnosticSummary,
    RepositoryDiagnostic,
)
from scm_agent.domain.enums import (
    DiagnosticCheckStatus,
    DiagnosticSeverity,
    DiagnosticStatus,
)
from scm_agent.domain.models import utc_now


def _report(status: DiagnosticStatus) -> RepositoryDiagnostic:
    now = utc_now()
    checks = [
        DiagnosticCheck(
            id="access",
            title="Repository access",
            severity=DiagnosticSeverity.BLOCKING,
            status=(
                DiagnosticCheckStatus.FAIL
                if status is DiagnosticStatus.UNAVAILABLE
                else DiagnosticCheckStatus.PASS
            ),
            reason="Repository access ok" if status is DiagnosticStatus.UNAVAILABLE else "",
            remediation=("Verify access" if status is DiagnosticStatus.UNAVAILABLE else None),
        ),
        DiagnosticCheck(
            id="readiness_caveat",
            title="Preflight caveat",
            severity=DiagnosticSeverity.INFO,
            status=DiagnosticCheckStatus.PASS,
            reason="Preflight only",
        ),
    ]
    if status is DiagnosticStatus.BLOCKED:
        checks.insert(
            1,
            DiagnosticCheck(
                id="checks",
                title="Discoverable checks",
                severity=DiagnosticSeverity.BLOCKING,
                status=DiagnosticCheckStatus.FAIL,
                reason="No checks discovered",
                remediation="Add a tests directory",
            ),
        )
    if status is DiagnosticStatus.READY_WITH_WARNINGS:
        checks.insert(
            1,
            DiagnosticCheck(
                id="active_work",
                title="Active work",
                severity=DiagnosticSeverity.WARNING,
                status=DiagnosticCheckStatus.WARN,
                reason="An active run exists",
                remediation="Wait for the active run",
            ),
        )
    return RepositoryDiagnostic(
        id=str(uuid.uuid4()),
        diagnostic_id=str(uuid.uuid4()),
        owner="acme",
        name="demo",
        default_branch="main",
        status=status,
        checks=checks,
        duration_seconds=1,
        started_at=now,
        finished_at=now,
        caveat="Preflight only",
    )


class FakeDiagnosticService:
    def __init__(self, report: RepositoryDiagnostic) -> None:
        self.report = report

    def diagnose_repository(self, owner: str, name: str, **_kwargs: object):
        return self.report

    def diagnose_group(self, group_id: str, **_kwargs: object):
        return FleetDiagnosticSummary(
            diagnostic_id=self.report.diagnostic_id,
            group_id=group_id,
            group_name="fleet",
            status=self.report.status,
            reports=[self.report],
            duration_seconds=1,
            started_at=self.report.started_at,
            finished_at=self.report.finished_at,
            caveat="Preflight only",
        )


def _context(tmp_path: Path, status: DiagnosticStatus) -> AppContext:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        artifact_dir=tmp_path / "artifacts",
        github_token="test-token",
        github_bot_login="bot",
    )
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    factory = create_session_factory(engine)
    ctx = AppContext(
        settings=settings,
        engine=engine,
        session_factory=factory,
        store=SqliteStore(factory),
        json_output=True,
    )
    ctx._diagnostic_service = FakeDiagnosticService(_report(status))  # type: ignore[attr-defined]
    return ctx


def _invoke(monkeypatch, ctx: AppContext, args: list[str]):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(AppContext, "build", staticmethod(lambda **kwargs: ctx))
    return CliRunner().invoke(app, args)


def test_repo_doctor_json_contract(monkeypatch, tmp_path: Path) -> None:
    ctx = _context(tmp_path, DiagnosticStatus.READY)
    result = _invoke(monkeypatch, ctx, ["--json", "repo", "doctor", "acme/demo"])
    assert result.exit_code == 0
    assert "diagnostic_id" in result.output
    assert '"overall_status": "ready"' in result.output
    assert "remote_side_effects" in result.output


def test_repo_doctor_exit_codes(monkeypatch, tmp_path: Path) -> None:
    blocked = _invoke(
        monkeypatch,
        _context(tmp_path, DiagnosticStatus.BLOCKED),
        ["--json", "repo", "doctor", "acme/demo"],
    )
    assert blocked.exit_code == 4
    unavailable = _invoke(
        monkeypatch,
        _context(tmp_path / "b", DiagnosticStatus.UNAVAILABLE),
        ["--json", "repo", "doctor", "acme/demo"],
    )
    assert unavailable.exit_code == 3
    warnings = _invoke(
        monkeypatch,
        _context(tmp_path / "c", DiagnosticStatus.READY_WITH_WARNINGS),
        ["--json", "repo", "doctor", "acme/demo"],
    )
    assert warnings.exit_code == 2


def test_repo_doctor_group_contract(monkeypatch, tmp_path: Path) -> None:
    ctx = _context(tmp_path, DiagnosticStatus.READY)
    result = _invoke(monkeypatch, ctx, ["--json", "repo", "doctor", "--group", "fleet"])
    assert result.exit_code == 0
    assert '"scope": "group"' in result.output
    assert '"counts"' in result.output
