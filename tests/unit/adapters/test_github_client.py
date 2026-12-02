from __future__ import annotations

from types import SimpleNamespace

import pytest

from scm_agent.adapters.github.client import GitHubRepositoryHost
from scm_agent.adapters.github.permissions import ensure_upstream_read_only
from scm_agent.domain.enums import PullRequestState
from scm_agent.domain.errors import (
    AuthenticationError,
    ForkConflictError,
    GitHubError,
    PermissionDeniedError,
    RateLimitError,
    RepositoryNotFoundError,
)
from scm_agent.domain.models import RepoInfo


def _pr(**overrides: object) -> SimpleNamespace:
    values: dict[str, object] = {
        "merged": False,
        "state": "open",
        "draft": True,
        "number": 1,
        "html_url": "https://example.test/pull/1",
        "head": SimpleNamespace(ref="agent/branch"),
        "base": SimpleNamespace(ref="main"),
        "merged_at": None,
        "closed_at": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_pr_info_states() -> None:
    assert GitHubRepositoryHost._pr_info(_pr()).state is PullRequestState.DRAFT
    assert (
        GitHubRepositoryHost._pr_info(_pr(merged=True, merged_at=None)).state
        is PullRequestState.MERGED
    )
    assert (
        GitHubRepositoryHost._pr_info(_pr(merged=False, state="closed")).state
        is PullRequestState.CLOSED
    )
    assert (
        GitHubRepositoryHost._pr_info(_pr(merged=False, state="open", draft=False)).state
        is PullRequestState.OPEN
    )


class FakeGithubError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"status {status}")
        self.status = status


def test_error_mapping() -> None:
    for status, error in [
        (401, AuthenticationError),
        (403, RateLimitError),
        (404, RepositoryNotFoundError),
        (409, ForkConflictError),
        (500, GitHubError),
        (422, GitHubError),
    ]:
        with pytest.raises(error):
            GitHubRepositoryHost._raise_github(FakeGithubError(status), "owner", "repo")


def test_permission_preflight() -> None:
    with pytest.raises(PermissionDeniedError):
        ensure_upstream_read_only(
            RepoInfo(owner="o", name="r", default_branch="main", can_push=True)
        )


def test_urls() -> None:
    host = GitHubRepositoryHost.__new__(GitHubRepositoryHost)
    host._bot_login = "bot"  # type: ignore[attr-defined]
    assert host.clone_url("owner", "repo").endswith("owner/repo.git")
    assert host.fork_url("owner", "repo").endswith("bot/repo.git")


class FakeRequester:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, object]] = []

    def requestJsonAndCheck(self, verb: str, url: str, input: object | None = None) -> object:
        self.calls.append((verb, url, input))
        return {}


class FakeGithub:
    def __init__(self) -> None:
        self.requester = FakeRequester()

    def get_repo(self, name: str) -> object:
        assert name == "bot/repo"
        return SimpleNamespace(default_branch="main")


def test_sync_fork_sends_branch_body() -> None:
    host = GitHubRepositoryHost.__new__(GitHubRepositoryHost)
    host._bot_login = "bot"  # type: ignore[attr-defined]
    host._gh = FakeGithub()  # type: ignore[attr-defined]
    host.sync_fork("owner", "repo")
    assert host._gh.requester.calls == [  # type: ignore[attr-defined]
        ("POST", "/repos/bot/repo/merge-upstream", {"branch": "main"})
    ]
