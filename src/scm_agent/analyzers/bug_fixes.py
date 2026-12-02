from __future__ import annotations

import uuid
from pathlib import Path

from scm_agent.domain.enums import CandidateKind, RiskLevel
from scm_agent.domain.models import CandidateChange, CheckResult, utc_now


class BugFixAnalyzer:
    """Turns a deterministic failing check into a targeted bug-fix candidate."""

    def find_candidates(
        self, run_id: str, check_results: list[CheckResult], workspace: Path | None = None
    ) -> list[CandidateChange]:
        candidates: list[CandidateChange] = []
        for check in check_results:
            if check.result.ok:
                continue
            output = (check.result.stderr or check.result.stdout)[-2000:]
            candidates.append(
                CandidateChange(
                    id=str(uuid.uuid4()),
                    run_id=run_id,
                    kind=CandidateKind.BUG_FIX,
                    target=check.spec.name,
                    summary=f"Fix failing check: {check.spec.name}",
                    rationale=(
                        "A deterministic check fails; the change targets the failure "
                        "without masking unrelated failures."
                    ),
                    confidence=0.5,
                    risk=RiskLevel.MEDIUM,
                    evidence={
                        "check": check.spec.name,
                        "command": check.result.command,
                        "exit_code": check.result.exit_code,
                        "output_tail": output,
                    },
                    created_at=utc_now(),
                )
            )
        return candidates
