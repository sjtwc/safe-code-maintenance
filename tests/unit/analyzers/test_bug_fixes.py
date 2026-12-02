from __future__ import annotations

from pathlib import Path

from scm_agent.analyzers.bug_fixes import BugFixAnalyzer
from scm_agent.domain.models import CheckResult, CheckSpec, CommandResult


def test_bug_fix_candidate_from_failing_check(tmp_path: Path) -> None:
    result = CheckResult(
        spec=CheckSpec(name="pytest", command=["pytest", "-q"]),
        result=CommandResult(
            command="pytest -q",
            exit_code=1,
            stderr="FAILED tests/test_math.py::test_add",
        ),
    )
    candidates = BugFixAnalyzer().find_candidates("run-1", [result], tmp_path)
    assert len(candidates) == 1
    assert candidates[0].target == "pytest"
    assert "FAILED" in candidates[0].evidence["output_tail"]


def test_passing_check_produces_no_candidate(tmp_path: Path) -> None:
    result = CheckResult(
        spec=CheckSpec(name="pytest", command=["pytest", "-q"]),
        result=CommandResult(command="pytest -q", exit_code=0),
    )
    assert BugFixAnalyzer().find_candidates("run-1", [result], tmp_path) == []
