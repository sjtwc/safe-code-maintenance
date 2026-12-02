from __future__ import annotations

from dataclasses import dataclass, field

from scm_agent.domain.enums import PullRequestState
from scm_agent.domain.errors import PermissionDeniedError, RepositoryNotFoundError
from scm_agent.domain.models import PullRequestInfo, RepoInfo, ReviewInfo, utc_now


@dataclass
class FakeRepositoryHost:
    """In-memory GitHub host used by tests and local end-to-end runs."""

    repositories: set[str] = field(default_factory=lambda: {"upstream/repo"})
    writable_upstream: bool = False
    prs: dict[int, PullRequestInfo] = field(default_factory=dict)
    reviews: dict[int, list[ReviewInfo]] = field(default_factory=dict)
    calls: list[tuple[str, tuple[object, ...]]] = field(default_factory=list)
    next_number: int = 1
    merge_calls: int = 0

    def _check(self, owner: str, name: str) -> None:
        if f"{owner}/{name}" not in self.repositories:
            raise RepositoryNotFoundError(f"Repository {owner}/{name} not found")

    def verify_access(self, owner: str, name: str) -> RepoInfo:
        self._check(owner, name)
        self.calls.append(("verify_access", (owner, name)))
        return RepoInfo(
            owner=owner,
            name=name,
            default_branch="main",
            private=False,
            can_push=self.writable_upstream,
        )

    def ensure_fork(self, owner: str, name: str) -> RepoInfo:
        self._check(owner, name)
        self.calls.append(("ensure_fork", (owner, name)))
        if self.writable_upstream:
            raise PermissionDeniedError("Fake upstream is writable")
        return RepoInfo(owner="bot", name=name, default_branch="main", can_push=True)

    def sync_fork(self, owner: str, name: str) -> None:
        self.calls.append(("sync_fork", (owner, name)))

    def recent_commits(self, owner: str, name: str, limit: int = 50) -> list[str]:
        self.calls.append(("recent_commits", (owner, name, limit)))
        return ["a" * 40]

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
        self._check(owner, name)
        self.calls.append(("create_draft_pull_request", (owner, name, head_ref)))
        number = self.next_number
        self.next_number += 1
        info = PullRequestInfo(
            number=number,
            url=f"https://example.test/{owner}/{name}/pull/{number}",
            head_ref=head_ref,
            base_ref=base_ref,
            state=PullRequestState.DRAFT,
            is_draft=True,
        )
        self.prs[number] = info
        return info

    def get_pull_request(self, owner: str, name: str, number: int) -> PullRequestInfo:
        self.calls.append(("get_pull_request", (owner, name, number)))
        return self.prs[number]

    def list_reviews(self, owner: str, name: str, number: int) -> list[ReviewInfo]:
        self.calls.append(("list_reviews", (owner, name, number)))
        return self.reviews.get(number, [])

    def update_pull_request_body(self, owner: str, name: str, number: int, body: str) -> None:
        self.calls.append(("update_pull_request_body", (owner, name, number)))

    def delete_branch(self, owner: str, name: str, branch: str) -> None:
        self.calls.append(("delete_branch", (owner, name, branch)))

    def mark_merged(self, number: int) -> None:
        current = self.prs[number]
        self.prs[number] = PullRequestInfo(
            number=current.number,
            url=current.url,
            head_ref=current.head_ref,
            base_ref=current.base_ref,
            state=PullRequestState.MERGED,
            is_draft=False,
            merged_at=utc_now(),
        )

    def mark_closed(self, number: int) -> None:
        current = self.prs[number]
        self.prs[number] = PullRequestInfo(
            number=current.number,
            url=current.url,
            head_ref=current.head_ref,
            base_ref=current.base_ref,
            state=PullRequestState.CLOSED,
            is_draft=False,
            closed_at=utc_now(),
        )
