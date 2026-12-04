from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from scm_agent.domain.enums import CandidateKind
from scm_agent.domain.models import GuardrailPolicy
from scm_agent.policies.protected_paths import protected_matches

LOCKFILE_NAMES = {"uv.lock", "poetry.lock"}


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
        lockfile_packages: int = 0,
        lockfile_lines: int = 0,
        lockfile_size_mb: int = 0,
    ) -> GuardrailResult:
        violations: list[str] = []
        if kind.value not in policy.allowed_kinds:
            violations.append(f"change kind {kind.value!r} is not allowed")

        source_files = [path for path in changed_files if Path(path).name not in LOCKFILE_NAMES]
        source_lines = max(0, lines_added + lines_removed - lockfile_lines)
        if len(source_files) > policy.max_files:
            violations.append(
                f"changed source files {len(source_files)} exceed limit {policy.max_files}"
            )
        if source_lines > policy.max_lines:
            violations.append(
                f"changed source lines {source_lines} exceed limit {policy.max_lines}"
            )

        lockfile_changed = len(changed_files) > len(source_files)
        if lockfile_changed:
            if (
                policy.max_lockfile_packages is not None
                and lockfile_packages > policy.max_lockfile_packages
            ):
                violations.append(
                    f"lockfile packages {lockfile_packages} exceed limit "
                    f"{policy.max_lockfile_packages}"
                )
            if policy.max_lockfile_lines is not None and lockfile_lines > policy.max_lockfile_lines:
                violations.append(
                    f"lockfile lines {lockfile_lines} exceed limit {policy.max_lockfile_lines}"
                )
            if (
                policy.max_lockfile_size_mb is not None
                and lockfile_size_mb > policy.max_lockfile_size_mb
            ):
                violations.append(
                    f"lockfile size {lockfile_size_mb} MB exceeds limit "
                    f"{policy.max_lockfile_size_mb} MB"
                )

        protected = protected_matches(changed_files, policy.protected_paths)
        if protected:
            violations.append("protected paths modified: " + ", ".join(sorted(protected)))
        return GuardrailResult(
            passed=not violations,
            violations=violations,
            protected_paths=protected,
        )
