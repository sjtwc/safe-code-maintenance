from __future__ import annotations

from typing import TypedDict


class RunGraphState(TypedDict, total=False):
    run_id: str
    repo_id: str
    goal: str
    mode: str
    branch: str
    candidate_id: str
    guardrail_passed: bool
    validation_passed: bool
