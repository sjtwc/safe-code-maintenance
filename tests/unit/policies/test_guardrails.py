from __future__ import annotations

import uuid

from scm_agent.domain.enums import CandidateKind
from scm_agent.domain.models import GuardrailPolicy, utc_now
from scm_agent.policies.guardrails import GuardrailEvaluator
from scm_agent.policies.protected_paths import is_protected


def policy(**overrides: object) -> GuardrailPolicy:
    values: dict[str, object] = {
        "id": str(uuid.uuid4()),
        "run_id": str(uuid.uuid4()),
        "max_files": 2,
        "max_lines": 10,
        "allowed_kinds": ["dependency_upgrade", "bug_fix"],
        "protected_paths": [".github/", "auth/"],
        "created_at": utc_now(),
    }
    values.update(overrides)
    return GuardrailPolicy(**values)  # type: ignore[arg-type]


def test_scope_limits_pass() -> None:
    result = GuardrailEvaluator().evaluate(
        policy=policy(),
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        changed_files=["requirements.txt"],
        lines_added=1,
        lines_removed=1,
    )
    assert result.passed


def test_scope_limits_and_protected_paths_fail() -> None:
    result = GuardrailEvaluator().evaluate(
        policy=policy(),
        kind=CandidateKind.BUG_FIX,
        changed_files=[".github/workflows/ci.yml", "a.py", "b.py"],
        lines_added=20,
        lines_removed=5,
    )
    assert not result.passed
    assert any("files" in violation for violation in result.violations)
    assert any("lines" in violation for violation in result.violations)
    assert any("protected" in violation for violation in result.violations)


def test_protected_path_matching() -> None:
    assert is_protected(".github/workflows/ci.yml", [".github/"])
    assert is_protected("auth/login.py", ["auth/"])
    assert not is_protected("src/app.py", [".github/", "auth/"])


def test_lockfile_allowances_are_separate_from_source_limits() -> None:
    result = GuardrailEvaluator().evaluate(
        policy=policy(
            max_lockfile_packages=10,
            max_lockfile_lines=1000,
            max_lockfile_size_mb=5,
        ),
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        changed_files=["pyproject.toml", "uv.lock"],
        lines_added=40,
        lines_removed=40,
        lockfile_packages=2,
        lockfile_lines=75,
        lockfile_size_mb=1,
    )
    assert result.passed


def test_lockfile_churn_above_allowance_fails() -> None:
    result = GuardrailEvaluator().evaluate(
        policy=policy(
            max_lockfile_packages=2,
            max_lockfile_lines=10,
            max_lockfile_size_mb=1,
        ),
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        changed_files=["pyproject.toml", "poetry.lock"],
        lines_added=50,
        lines_removed=50,
        lockfile_packages=5,
        lockfile_lines=90,
        lockfile_size_mb=3,
    )
    assert not result.passed
    assert any("lockfile packages" in violation for violation in result.violations)
    assert any("lockfile lines" in violation for violation in result.violations)
    assert any("lockfile size" in violation for violation in result.violations)


def test_source_limits_ignore_lockfile_lines_and_files() -> None:
    result = GuardrailEvaluator().evaluate(
        policy=policy(max_files=1, max_lines=2),
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        changed_files=["pyproject.toml", "uv.lock"],
        lines_added=100,
        lines_removed=100,
        lockfile_lines=199,
    )
    assert result.passed
