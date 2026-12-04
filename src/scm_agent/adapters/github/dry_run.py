"""Remote-write guard used by dry-run analysis."""

from __future__ import annotations

from typing import Any

from scm_agent.domain.errors import DryRunViolationError
from scm_agent.domain.models import PullRequestInfo, RepoInfo, ReviewInfo
from scm_agent.domain.ports import RepositoryHost

_BLOCKED = frozenset(
    {
        "ensure_fork",
        "sync_fork",
        "create_draft_pull_request",
        "update_pull_request_body",
        "delete_branch",
    }
)


class RemoteWriteGuard:
    """Delegates reads and rejects every repository write in dry-run mode."""

    def __init__(self, host: RepositoryHost) -> None:
        self._host = host
        self.violations: list[str] = []

    def __getattr__(self, name: str) -> Any:
        if name in _BLOCKED:
            return self._block(name)
        return getattr(self._host, name)

    def _block(self, method: str) -> Any:
        def _raise(*_args: object, **_kwargs: object) -> None:
            self.violations.append(method)
            raise DryRunViolationError(
                f"Dry-run attempted a forbidden remote write: {method}",
                details={"method": method},
            )

        return _raise

    def verify_access(self, owner: str, name: str) -> RepoInfo:
        return self._host.verify_access(owner, name)

    def recent_commits(self, owner: str, name: str, limit: int = 50) -> list[str]:
        return self._host.recent_commits(owner, name, limit)

    def get_pull_request(self, owner: str, name: str, number: int) -> PullRequestInfo:
        return self._host.get_pull_request(owner, name, number)

    def list_reviews(self, owner: str, name: str, number: int) -> list[ReviewInfo]:
        return self._host.list_reviews(owner, name, number)

    def ensure_fork(self, owner: str, name: str) -> RepoInfo:
        self._block("ensure_fork")(owner, name)
        raise AssertionError("unreachable")

    def sync_fork(self, owner: str, name: str) -> None:
        self._block("sync_fork")(owner, name)

    def create_draft_pull_request(
        self,
        owner: str,
        name: str,
        *,
        title: str,
        body: str,
        head_ref: str,
        base_ref: str,
    ) -> PullRequestInfo:
        self._block("create_draft_pull_request")(
            owner,
            name,
            title=title,
            body=body,
            head_ref=head_ref,
            base_ref=base_ref,
        )
        raise AssertionError("unreachable")

    def update_pull_request_body(self, owner: str, name: str, number: int, body: str) -> None:
        self._block("update_pull_request_body")(owner, name, number, body)

    def delete_branch(self, owner: str, name: str, branch: str) -> None:
        self._block("delete_branch")(owner, name, branch)
