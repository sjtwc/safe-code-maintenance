from __future__ import annotations

from dataclasses import dataclass

from scm_agent.domain.enums import CandidateKind, RiskLevel
from scm_agent.domain.models import CandidateChange

_KIND_ORDER = {CandidateKind.DEPENDENCY_UPGRADE: 0, CandidateKind.BUG_FIX: 1}
_RISK_ORDER = {RiskLevel.LOW: 0, RiskLevel.MEDIUM: 1, RiskLevel.HIGH: 2}


@dataclass(frozen=True)
class Selection:
    selected: CandidateChange | None
    rejections: dict[str, str]


class CandidateService:
    def rank(self, candidates: list[CandidateChange]) -> list[CandidateChange]:
        return sorted(
            candidates,
            key=lambda c: (
                0 if c.evidence.get("security") else 1,
                _KIND_ORDER.get(c.kind, 9),
                _RISK_ORDER.get(c.risk, 9),
                -c.confidence,
                c.summary,
            ),
        )

    def select(self, candidates: list[CandidateChange]) -> Selection:
        ranked = self.rank(candidates)
        if not ranked:
            return Selection(selected=None, rejections={})
        selected = ranked[0]
        rejections = {candidate.id: f"Lower-ranked than {selected.id}" for candidate in ranked[1:]}
        return Selection(selected=selected, rejections=rejections)
