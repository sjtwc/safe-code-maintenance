from __future__ import annotations

from typing import Any


class ScmAgentError(Exception):
    """Base class for all typed agent errors."""

    code = "internal_error"
    exit_code = 1

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "details": self.details}


class ConfigError(ScmAgentError):
    code = "config_error"
    exit_code = 2


class UsageError(ScmAgentError):
    code = "usage_error"
    exit_code = 2


class NotFoundError(ScmAgentError):
    code = "not_found"
    exit_code = 3


class PolicyError(ScmAgentError):
    code = "policy_error"
    exit_code = 4


class ExternalServiceError(ScmAgentError):
    code = "external_service_error"
    exit_code = 5


class CheckValidationError(ScmAgentError):
    code = "validation_failed"
    exit_code = 6


class ConflictError(ScmAgentError):
    code = "conflict"
    exit_code = 7


class AgentTimeoutError(ScmAgentError):
    code = "timeout"
    exit_code = 8


class InvalidTransitionError(PolicyError):
    code = "invalid_transition"


class AuthenticationError(ExternalServiceError):
    code = "authentication_error"


class PermissionDeniedError(PolicyError):
    code = "permission_denied"


class RateLimitError(ExternalServiceError):
    code = "rate_limited"


class RepositoryNotFoundError(NotFoundError):
    code = "repository_not_found"


class UnsupportedRepositoryError(PolicyError):
    code = "unsupported_repository"


class NoCandidateError(PolicyError):
    code = "no_candidate"


class BaselineFailureError(CheckValidationError):
    code = "baseline_failed"


class GuardrailViolationError(PolicyError):
    code = "guardrail_violation"


class SandboxError(ExternalServiceError):
    code = "sandbox_error"


class SandboxUnavailableError(SandboxError):
    code = "sandbox_unavailable"


class SandboxTimeoutError(AgentTimeoutError):
    code = "sandbox_timeout"


class ModelError(ExternalServiceError):
    code = "model_error"


class GitHubError(ExternalServiceError):
    code = "github_error"


class ForkConflictError(ConflictError):
    code = "fork_conflict"


class ConcurrentRunError(ConflictError):
    code = "concurrent_run"


class DependencyError(ScmAgentError):
    """Base class for lockfile-aware dependency failures."""

    code = "dependency_error"


class UnsupportedLockfileError(PolicyError):
    code = "unsupported_lockfile_setup"


class InconsistentLockfileError(PolicyError):
    code = "inconsistent_lockfile"


class LockfileTooLargeError(PolicyError):
    code = "lockfile_too_large"


class UnsupportedLockfileFormatError(PolicyError):
    code = "unsupported_lockfile_format"


class DependencyToolUnavailableError(DependencyError):
    code = "dependency_tool_unavailable"


class DependencyToolError(DependencyError):
    code = "dependency_tool_failed"


class NoCompatibleVersionError(PolicyError):
    code = "no_compatible_version"


class TargetNotResolvedError(DependencyError):
    code = "target_not_resolved"


class DependencyResolutionError(DependencyError):
    code = "resolution_conflict"


class UnrelatedChurnError(PolicyError):
    code = "unrelated_churn"


class SourceChangeError(PolicyError):
    code = "source_change"


class LockfileFormatChangedError(PolicyError):
    code = "lockfile_format_changed"


class ManifestLockMismatchError(DependencyError):
    code = "manifest_lock_mismatch"


class ConstraintChangeRequiredError(PolicyError):
    code = "constraint_change_required"


class ValidationBlockedError(CheckValidationError):
    code = "validation_blocked"


class DryRunViolationError(PolicyError):
    code = "dry_run_violation"


class DiagnosticReadOnlyError(PolicyError):
    code = "diagnostic_read_only"
