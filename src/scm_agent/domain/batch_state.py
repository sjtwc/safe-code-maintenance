from __future__ import annotations

from typing import Any, cast

from scm_agent.domain.errors import InvalidTransitionError
from scm_agent.domain.scheduling import (
    TERMINAL_BATCH_STATUSES,
    TERMINAL_ITEM_STATUSES,
    BatchItemStatus,
    BatchStatus,
    ScheduleState,
)

SCHEDULE_TRANSITIONS: dict[ScheduleState, dict[str, ScheduleState]] = {
    ScheduleState.PAUSED: {
        "schedule.enabled": ScheduleState.ENABLED,
        "schedule.deleted": ScheduleState.DELETED,
    },
    ScheduleState.ENABLED: {
        "schedule.paused": ScheduleState.PAUSED,
        "schedule.deleted": ScheduleState.DELETED,
    },
    ScheduleState.DELETED: {},
}

BATCH_TRANSITIONS: dict[BatchStatus, dict[str, BatchStatus]] = {
    BatchStatus.QUEUED: {
        "batch.started": BatchStatus.RUNNING,
        "batch.cancelled": BatchStatus.CANCELLED,
        "batch.skipped": BatchStatus.SKIPPED,
        "batch.completed": BatchStatus.COMPLETED,
    },
    BatchStatus.RUNNING: {
        "batch.completed": BatchStatus.COMPLETED,
        "batch.partial": BatchStatus.PARTIAL,
        "batch.failed": BatchStatus.FAILED,
        "batch.cancelled": BatchStatus.CANCELLED,
    },
    BatchStatus.COMPLETED: {},
    BatchStatus.PARTIAL: {},
    BatchStatus.FAILED: {},
    BatchStatus.CANCELLED: {},
    BatchStatus.SKIPPED: {},
}

ITEM_TRANSITIONS: dict[BatchItemStatus, dict[str, BatchItemStatus]] = {
    BatchItemStatus.QUEUED: {
        "item.started": BatchItemStatus.RUNNING,
        "item.skipped": BatchItemStatus.SKIPPED,
        "item.deferred": BatchItemStatus.DEFERRED,
        "item.cancelled": BatchItemStatus.CANCELLED,
    },
    BatchItemStatus.RUNNING: {
        "item.awaiting_human": BatchItemStatus.AWAITING_HUMAN,
        "item.succeeded": BatchItemStatus.SUCCEEDED,
        "item.failed": BatchItemStatus.FAILED,
        "item.cancelled": BatchItemStatus.CANCELLED,
    },
    BatchItemStatus.DEFERRED: {
        "item.queued": BatchItemStatus.QUEUED,
        "item.cancelled": BatchItemStatus.CANCELLED,
    },
    BatchItemStatus.AWAITING_HUMAN: {},
    BatchItemStatus.SUCCEEDED: {},
    BatchItemStatus.FAILED: {},
    BatchItemStatus.SKIPPED: {},
    BatchItemStatus.CANCELLED: {},
}


def _transition(
    current: Any,
    event: str,
    transitions: dict[Any, dict[str, Any]],
    terminal: frozenset[Any],
) -> Any:
    if current in terminal:
        raise InvalidTransitionError(
            f"Cannot transition from terminal status {current}",
            details={"status": str(current), "event": event},
        )
    allowed = transitions.get(current, {})
    target = allowed.get(event)
    if target is None:
        raise InvalidTransitionError(
            f"Event {event} is not valid from status {current}",
            details={"status": str(current), "event": event},
        )
    return target


def transition_schedule(current: ScheduleState, event: str) -> ScheduleState:
    return cast(
        ScheduleState,
        _transition(current, event, SCHEDULE_TRANSITIONS, frozenset({ScheduleState.DELETED})),
    )


def transition_batch(current: BatchStatus, event: str) -> BatchStatus:
    return cast(
        BatchStatus,
        _transition(current, event, BATCH_TRANSITIONS, TERMINAL_BATCH_STATUSES),
    )


def transition_item(current: BatchItemStatus, event: str) -> BatchItemStatus:
    return cast(
        BatchItemStatus,
        _transition(current, event, ITEM_TRANSITIONS, TERMINAL_ITEM_STATUSES),
    )
