from __future__ import annotations

from dataclasses import dataclass, field

from scm_agent.domain.enums import CandidateKind
from scm_agent.domain.models import GuardrailPolicy
from scm_agent.policies.protected_paths import protected_matches


@dataclass(frozen=True)
class GuardrailResult:
    passed: bool
    violations: list[str] = field(default_factory=list)
    protected_paths: list[str] = field(default_factory=list)


class GuardrailEvaluator:
    """Evaluates a proposed change against the immutable run policy."""

    def evaluate(
        self,
        *,
        policy: GuardrailPolicy,
        kind: CandidateKind,
        changed_files: list[str],
        lines_added: int,
        lines_removed: int,
    ) -> GuardrailResult:
        violations: list[str] = []
        if kind.value not in policy.allowed_kinds:
            violations.append(f"change kind {kind.value!r} is not allowed")
        if len(changed_files) > policy.max_files:
            violations.append(f"changed files {len(changed_files)} exceed limit {policy.max_files}")
        total_lines = lines_added + lines_removed
        if total_lines > policy.max_lines:
            violations.append(f"changed lines {total_lines} exceed limit {policy.max_lines}")
        protected = protected_matches(changed_files, policy.protected_paths)
        if protected:
            violations.append("protected paths modified: " + ", ".join(sorted(protected)))
        return GuardrailResult(
            passed=not violations,
            violations=violations,
            protected_paths=protected,
        )
