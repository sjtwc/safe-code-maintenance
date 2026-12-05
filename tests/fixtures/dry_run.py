from __future__ import annotations

import uuid

from scm_agent.domain.enums import CandidateKind, RiskLevel
from scm_agent.domain.models import CandidateChange, utc_now


def dry_run_candidate(run_id: str = "placeholder") -> CandidateChange:
    return CandidateChange(
        id="candidate-dry-run",
        run_id=run_id,
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        target="demo==2.0.0",
        summary="Upgrade demo from 1.0.0 to 2.0.0",
        rationale="A newer low-risk release is available.",
        confidence=0.8,
        risk=RiskLevel.LOW,
        evidence={
            "package": "demo",
            "current": "1.0.0",
            "latest": "2.0.0",
            "source": "requirements.txt",
            "location": "line 1",
            "security": False,
        },
        created_at=utc_now(),
    )


def candidate_id() -> str:
    return str(uuid.uuid4())
