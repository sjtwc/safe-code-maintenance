from __future__ import annotations

from scm_agent.domain.enums import TERMINAL_RUN_STATUSES, RunStatus
from scm_agent.domain.errors import InvalidTransitionError

TRANSITIONS: dict[RunStatus, dict[str, RunStatus]] = {
    RunStatus.QUEUED: {
        "run.started": RunStatus.ANALYZING,
        "run.cancelled": RunStatus.ABANDONED,
        "system.error": RunStatus.FAILED,
    },
    RunStatus.ANALYZING: {
        "candidate.selected": RunStatus.CHANGE_PREPARED,
        "dry_run.completed": RunStatus.COMPLETED,
        "no_candidate": RunStatus.ABANDONED,
        "analysis.failed": RunStatus.FAILED,
        "run.cancelled": RunStatus.ABANDONED,
        "system.error": RunStatus.FAILED,
    },
    RunStatus.CHANGE_PREPARED: {
        "dry_run.completed": RunStatus.COMPLETED,
        "validation.started": RunStatus.VALIDATING,
        "run.cancelled": RunStatus.ABANDONED,
        "system.error": RunStatus.FAILED,
    },
    RunStatus.VALIDATING: {
        "dry_run.completed": RunStatus.COMPLETED,
        "validation.passed": RunStatus.DRAFT_PR_CREATED,
        "validation.retry": RunStatus.CHANGE_PREPARED,
        "validation.failed": RunStatus.FAILED,
        "run.cancelled": RunStatus.ABANDONED,
        "system.error": RunStatus.FAILED,
    },
    RunStatus.DRAFT_PR_CREATED: {
        "pr.created": RunStatus.AWAITING_HUMAN,
        "pr.failed": RunStatus.FAILED,
        "run.cancelled": RunStatus.ABANDONED,
        "system.error": RunStatus.FAILED,
    },
    RunStatus.AWAITING_HUMAN: {
        "human.merged": RunStatus.COMPLETED,
        "human.closed": RunStatus.COMPLETED,
        "run.cancelled": RunStatus.ABANDONED,
        "system.error": RunStatus.FAILED,
    },
    RunStatus.COMPLETED: {},
    RunStatus.FAILED: {},
    RunStatus.ABANDONED: {},
}


class RunStateMachine:
    """Validated state transitions for a maintenance run."""

    def __init__(self, max_repair_attempts: int = 1) -> None:
        self.max_repair_attempts = max_repair_attempts

    def transition(
        self,
        status: RunStatus,
        event: str,
        *,
        attempt: int = 0,
    ) -> RunStatus:
        if status in TERMINAL_RUN_STATUSES:
            raise InvalidTransitionError(
                f"Cannot transition from terminal status {status.value}",
                details={"status": status.value, "event": event},
            )
        allowed = TRANSITIONS.get(status, {})
        target = allowed.get(event)
        if target is None:
            raise InvalidTransitionError(
                f"Event {event} is not valid from status {status.value}",
                details={"status": status.value, "event": event},
            )
        if event == "validation.retry" and attempt >= self.max_repair_attempts:
            raise InvalidTransitionError(
                "Repair attempt limit reached",
                details={"attempt": attempt, "limit": self.max_repair_attempts},
            )
        return target
