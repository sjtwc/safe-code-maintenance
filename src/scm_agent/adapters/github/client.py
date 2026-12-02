from __future__ import annotations

import time
from typing import Any, NoReturn

from scm_agent.domain.enums import PullRequestState
from scm_agent.domain.errors import (
    AuthenticationError,
    ForkConflictError,
    GitHubError,
    RateLimitError,
    RepositoryNotFoundError,
)
from scm_agent.domain.models import PullRequestInfo, RepoInfo, ReviewInfo


class GitHubRepositoryHost:
    """Thin PyGithub adapter with an explicit operation allowlist.

    There is intentionally no merge, auto-merge, or ready-for-review method.
    """

    def __init__(self, *, token: str, bot_login: str, api_url: str) -> None:
        from github import Github

        self._gh = Github(token, base_url=api_url)
        self._bot_login = bot_login

    def _repo(self, owner: str, name: str) -> Any:
        try:
            return self._gh.get_repo(f"{owner}/{name}")
        except Exception as exc:
            self._raise_github(exc, owner, name)

    def verify_access(self, owner: str, name: str) -> RepoInfo:
        repo = self._repo(owner, name)
        permissions = getattr(repo, "permissions", None)
        can_push = bool(getattr(permissions, "push", False))
        return RepoInfo(
            owner=owner,
            name=name,
            default_branch=str(repo.default_branch),
            private=bool(repo.private),
            can_push=can_push,
        )

    def ensure_fork(self, owner: str, name: str) -> RepoInfo:
        fork_name = f"{self._bot_login}/{name}"
        try:
            fork = self._gh.get_repo(fork_name)
        except Exception:
            upstream = self._repo(owner, name)
            try:
                fork = upstream.create_fork()
            except Exception as exc:
                self._raise_github(exc, owner, name)
            for _ in range(10):
                time.sleep(0.5)
                try:
                    fork = self._gh.get_repo(fork_name)
                    break
                except Exception:
                    continue
            else:
                raise GitHubError(f"Fork {fork_name} was not available after creation")
        return RepoInfo(
            owner=self._bot_login,
            name=name,
            default_branch=str(fork.default_branch),
            private=bool(fork.private),
            can_push=True,
        )

    def sync_fork(self, owner: str, name: str) -> None:
        try:
            fork = self._gh.get_repo(f"{self._bot_login}/{name}")
            self._gh.requester.requestJsonAndCheck(
                "POST",
                f"/repos/{self._bot_login}/{name}/merge-upstream",
                input={"branch": str(fork.default_branch)},
            )
        except Exception as exc:
            status = getattr(exc, "status", None)
            if status == 409:
                raise ForkConflictError("Fork cannot be synchronized with upstream") from exc
            self._raise_github(exc, owner, name)

    def recent_commits(self, owner: str, name: str, limit: int = 50) -> list[str]:
        repo = self._repo(owner, name)
        return [commit.sha for commit in repo.get_commits()[:limit]]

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
        repo = self._repo(owner, name)
        try:
            pr = repo.create_pull(
                title=title,
                body=body,
                head=f"{self._bot_login}:{head_ref}",
                base=base_ref,
                draft=True,
            )
        except Exception as exc:
            self._raise_github(exc, owner, name)
        return self._pr_info(pr)

    def get_pull_request(self, owner: str, name: str, number: int) -> PullRequestInfo:
        repo = self._repo(owner, name)
        try:
            pr = repo.get_pull(number)
        except Exception as exc:
            self._raise_github(exc, owner, name)
        return self._pr_info(pr)

    def list_reviews(self, owner: str, name: str, number: int) -> list[ReviewInfo]:
        pr = self.get_pull_request(owner, name, number)
        repo = self._repo(owner, name)
        try:
            reviews = repo.get_pull(pr.number).get_reviews()
            return [
                ReviewInfo(
                    reviewer=str(review.user.login),
                    state=str(review.state),
                    submitted_at=review.submitted_at.isoformat() if review.submitted_at else None,
                )
                for review in reviews
            ]
        except Exception as exc:
            self._raise_github(exc, owner, name)

    def update_pull_request_body(self, owner: str, name: str, number: int, body: str) -> None:
        repo = self._repo(owner, name)
        try:
            pr = repo.get_pull(number)
            pr.edit(body=body)
        except Exception as exc:
            status = getattr(exc, "status", None)
            if status == 403:
                return
            self._raise_github(exc, owner, name)

    def delete_branch(self, owner: str, name: str, branch: str) -> None:
        repo = self._repo(owner, name)
        try:
            repo.get_git_ref(f"heads/{branch}").delete()
        except Exception:
            return

    def clone_url(self, owner: str, name: str) -> str:
        return f"https://github.com/{owner}/{name}.git"

    def fork_url(self, owner: str, name: str) -> str:
        return f"https://github.com/{self._bot_login}/{name}.git"

    @staticmethod
    def _pr_info(pr: Any) -> PullRequestInfo:
        if getattr(pr, "merged", False):
            state = PullRequestState.MERGED
        elif str(pr.state) == "closed":
            state = PullRequestState.CLOSED
        elif getattr(pr, "draft", False):
            state = PullRequestState.DRAFT
        else:
            state = PullRequestState.OPEN
        return PullRequestInfo(
            number=int(pr.number),
            url=str(pr.html_url),
            head_ref=str(pr.head.ref),
            base_ref=str(pr.base.ref),
            state=state,
            is_draft=bool(getattr(pr, "draft", False)),
            merged_at=pr.merged_at.isoformat() if getattr(pr, "merged_at", None) else None,
            closed_at=pr.closed_at.isoformat() if getattr(pr, "closed_at", None) else None,
        )

    @staticmethod
    def _raise_github(exc: Exception, owner: str, name: str) -> NoReturn:
        status = getattr(exc, "status", None)
        if status == 401:
            raise AuthenticationError("GitHub rejected the token") from exc
        if status == 403:
            raise RateLimitError("GitHub permission denied or rate limited") from exc
        if status == 404:
            raise RepositoryNotFoundError(
                f"Repository {owner}/{name} was not found or is not accessible"
            ) from exc
        if status == 409:
            raise ForkConflictError("GitHub reported a conflict") from exc
        if status is not None and int(status) >= 500:
            raise GitHubError("GitHub is unavailable") from exc
        raise GitHubError(f"GitHub request failed: {exc}") from exc
