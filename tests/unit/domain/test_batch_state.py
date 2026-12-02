from __future__ import annotations

import pytest

from scm_agent.domain.batch_state import (
    transition_batch,
    transition_item,
    transition_schedule,
)
from scm_agent.domain.errors import InvalidTransitionError
from scm_agent.domain.scheduling import (
    BatchItemStatus,
    BatchStatus,
    ScheduleState,
)


def test_schedule_transitions() -> None:
    assert transition_schedule(ScheduleState.PAUSED, "schedule.enabled") is ScheduleState.ENABLED
    assert transition_schedule(ScheduleState.ENABLED, "schedule.paused") is ScheduleState.PAUSED
    assert transition_schedule(ScheduleState.ENABLED, "schedule.deleted") is ScheduleState.DELETED
    with pytest.raises(InvalidTransitionError):
        transition_schedule(ScheduleState.DELETED, "schedule.enabled")


def test_batch_transitions() -> None:
    assert transition_batch(BatchStatus.QUEUED, "batch.started") is BatchStatus.RUNNING
    assert transition_batch(BatchStatus.RUNNING, "batch.completed") is BatchStatus.COMPLETED
    assert transition_batch(BatchStatus.RUNNING, "batch.partial") is BatchStatus.PARTIAL
    with pytest.raises(InvalidTransitionError):
        transition_batch(BatchStatus.COMPLETED, "batch.started")


def test_item_transitions() -> None:
    assert transition_item(BatchItemStatus.QUEUED, "item.started") is BatchItemStatus.RUNNING
    assert (
        transition_item(BatchItemStatus.RUNNING, "item.awaiting_human")
        is BatchItemStatus.AWAITING_HUMAN
    )
    assert transition_item(BatchItemStatus.QUEUED, "item.skipped") is BatchItemStatus.SKIPPED
    with pytest.raises(InvalidTransitionError):
        transition_item(BatchItemStatus.SKIPPED, "item.started")
