from __future__ import annotations

from scm_agent.adapters.persistence.diagnostic_store import DiagnosticStore
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.domain.diagnostics import DiagnosticRun
from scm_agent.domain.enums import DiagnosticScope, DiagnosticStatus
from scm_agent.domain.models import utc_now


def test_diagnostic_store_round_trip(store: SqliteStore) -> None:
    diagnostics = DiagnosticStore(store.factory)
    now = utc_now()
    run = DiagnosticRun(
        id="diag-1",
        scope_type=DiagnosticScope.REPOSITORY,
        repository_id=None,
        group_id=None,
        target_label="acme/demo",
        goal="auto",
        status=DiagnosticStatus.READY,
        started_at=now,
        finished_at=now,
        duration_seconds=3,
        report={"overall_status": "ready"},
        created_at=now,
    )
    diagnostics.add_run(run)

    fetched = diagnostics.get_run("diag-1")
    assert fetched is not None
    assert fetched.target_label == "acme/demo"
    assert fetched.report == {"overall_status": "ready"}

    diagnostics.add_audit_event("diag-1", "diagnostic.started", details={"mode": "read-only"})
    diagnostics.add_audit_event("diag-1", "diagnostic.completed", details={"status": "ready"})
    events = diagnostics.list_audit_events("diag-1")
    assert [event["action"] for event in events] == [
        "diagnostic.started",
        "diagnostic.completed",
    ]
    assert events[0]["details"] == {"mode": "read-only"}
