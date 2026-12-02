from __future__ import annotations

from typing import Any

from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.domain.enums import ActorType
from scm_agent.domain.models import AuditEvent
from scm_agent.logging import redact_value


class AuditService:
    def __init__(self, store: SqliteStore) -> None:
        self._store = store

    def record(
        self,
        run_id: str,
        action: str,
        *,
        actor_type: ActorType = ActorType.AGENT,
        actor_id: str = "scm-agent",
        details: dict[str, Any] | None = None,
    ) -> AuditEvent:
        return self._store.add_audit_event(
            run_id,
            actor_type,
            actor_id,
            action,
            redact_value(details or {}),
        )

    def list(self, run_id: str) -> list[AuditEvent]:
        return self._store.list_audit_events(run_id)
