from __future__ import annotations

from typing import Any

from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.domain.models import utc_now
from scm_agent.domain.scheduling import AutomationAuditEvent
from scm_agent.logging import redact_value


class AutomationAuditService:
    def __init__(self, store: SchedulingStore) -> None:
        self._store = store

    def record(
        self,
        action: str,
        *,
        actor_type: str = "system",
        actor_id: str = "scheduler",
        schedule_id: str | None = None,
        batch_id: str | None = None,
        item_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AutomationAuditEvent:
        event = AutomationAuditEvent(
            schedule_id=schedule_id,
            batch_id=batch_id,
            item_id=item_id,
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            occurred_at=utc_now(),
            details=redact_value(details or {}),
        )
        return self._store.add_automation_event(event)

    def list_events(
        self,
        *,
        schedule_id: str | None = None,
        batch_id: str | None = None,
        limit: int = 100,
    ) -> list[AutomationAuditEvent]:
        return self._store.list_automation_events(
            schedule_id=schedule_id, batch_id=batch_id, limit=limit
        )
