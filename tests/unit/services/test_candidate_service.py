from __future__ import annotations

import uuid

from scm_agent.domain.enums import CandidateKind, RiskLevel
from scm_agent.domain.models import CandidateChange, utc_now
from scm_agent.services.candidate_service import CandidateService


def candidate(
    kind: CandidateKind,
    risk: RiskLevel,
    *,
    security: bool = False,
    confidence: float = 0.5,
) -> CandidateChange:
    return CandidateChange(
        id=str(uuid.uuid4()),
        run_id="run-1",
        kind=kind,
        target="target",
        summary=f"{kind.value}-{risk.value}",
        rationale="test",
        confidence=confidence,
        risk=risk,
        evidence={"security": security},
        created_at=utc_now(),
    )


def test_security_fix_ranks_first() -> None:
    service = CandidateService()
    normal = candidate(CandidateKind.DEPENDENCY_UPGRADE, RiskLevel.LOW)
    security = candidate(CandidateKind.DEPENDENCY_UPGRADE, RiskLevel.HIGH, security=True)
    selected = service.select([normal, security])
    assert selected.selected is not None
    assert selected.selected.id == security.id
    assert normal.id in selected.rejections


def test_empty_selection() -> None:
    selected = CandidateService().select([])
    assert selected.selected is None
    assert selected.rejections == {}
