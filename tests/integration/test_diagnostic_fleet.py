from __future__ import annotations

import uuid
from pathlib import Path

from scm_agent.domain.enums import DiagnosticStatus
from scm_agent.domain.models import utc_now
from scm_agent.domain.scheduling import GroupMember, RepositoryGroup
from tests.fixtures.diagnostics import (
    add_registered_repository,
    build_diagnostic_service,
    make_diagnostic_repo,
    ready_files,
)


def test_fleet_isolates_inactive_repository(tmp_path: Path) -> None:
    upstream = make_diagnostic_repo(tmp_path, ready_files(), name="upstream")
    service, store, diagnostic_store, scheduling, _host = build_diagnostic_service(
        tmp_path, upstream
    )
    ready = add_registered_repository(store)
    inactive = add_registered_repository(store, name="inactive", is_active=False)
    now = utc_now()
    group = RepositoryGroup(
        id=str(uuid.uuid4()),
        name="fleet",
        description="",
        is_active=True,
        created_by="tester",
        created_at=now,
        updated_at=now,
    )
    scheduling.add_group(group)
    for repo in (ready, inactive):
        scheduling.add_member(
            GroupMember(
                id=str(uuid.uuid4()),
                group_id=group.id,
                repository_id=repo.id,
                created_at=now,
            )
        )

    summary = service.diagnose_group(group.id, save=True)

    assert summary.counts == {
        "total": 2,
        "ready": 1,
        "ready_with_warnings": 0,
        "blocked": 0,
        "unavailable": 1,
    }
    assert summary.status is DiagnosticStatus.READY_WITH_WARNINGS
    assert store.get_pull_request_for_run("missing") is None
    assert diagnostic_store.get_run(summary.diagnostic_id) is not None
    assert (
        tmp_path / "artifacts" / "diagnostics" / summary.diagnostic_id / "diagnostic-report.json"
    ).is_file()
