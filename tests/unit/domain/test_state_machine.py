from __future__ import annotations

import pytest

from scm_agent.domain.enums import RunStatus
from scm_agent.domain.errors import InvalidTransitionError
from scm_agent.domain.state_machine import RunStateMachine


def test_happy_path_transitions() -> None:
    machine = RunStateMachine(max_repair_attempts=1)
    status = RunStatus.QUEUED
    for event in (
        "run.started",
        "candidate.selected",
        "validation.started",
        "validation.passed",
        "pr.created",
    ):
        status = machine.transition(status, event)
    assert status is RunStatus.AWAITING_HUMAN
    assert machine.transition(status, "human.merged") is RunStatus.COMPLETED


def test_retry_is_bounded() -> None:
    machine = RunStateMachine(max_repair_attempts=1)
    assert (
        machine.transition(RunStatus.VALIDATING, "validation.retry", attempt=0)
        is RunStatus.CHANGE_PREPARED
    )
    with pytest.raises(InvalidTransitionError):
        machine.transition(RunStatus.VALIDATING, "validation.retry", attempt=1)


def test_terminal_states_cannot_transition() -> None:
    machine = RunStateMachine()
    with pytest.raises(InvalidTransitionError):
        machine.transition(RunStatus.COMPLETED, "run.started")


def test_unknown_event_is_rejected() -> None:
    machine = RunStateMachine()
    with pytest.raises(InvalidTransitionError):
        machine.transition(RunStatus.QUEUED, "does.not.exist")
