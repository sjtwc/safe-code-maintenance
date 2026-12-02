from __future__ import annotations

import uuid

from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.config import Settings
from scm_agent.domain.errors import PermissionDeniedError
from scm_agent.domain.models import RepoInfo, RepositoryConnection, utc_now
from scm_agent.domain.ports import RepositoryHost


class RepositoryService:
    def __init__(self, store: SqliteStore, host: RepositoryHost, settings: Settings) -> None:
        self._store = store
        self._host = host
        self._settings = settings

    def add(
        self,
        owner: str,
        name: str,
        *,
        default_branch: str | None = None,
        check_commands: list[str] | None = None,
        bot_fork_owner: str | None = None,
    ) -> RepositoryConnection:
        info: RepoInfo = self._host.verify_access(owner, name)
        if info.can_push:
            raise PermissionDeniedError(
                "The bot has write access to the upstream repository; use a read-only bot account"
            )
        fork = self._host.ensure_fork(owner, name)
        now = utc_now()
        repo = RepositoryConnection(
            id=str(uuid.uuid4()),
            owner=owner,
            name=name,
            default_branch=default_branch or info.default_branch,
            bot_fork_owner=bot_fork_owner or fork.owner,
            check_commands=check_commands or [],
            created_at=now,
            updated_at=now,
        )
        self._store.add_repository(repo)
        return repo

    def list(self) -> list[RepositoryConnection]:
        return self._store.list_repositories()

    def get(self, owner: str, name: str) -> RepositoryConnection | None:
        return self._store.find_repository(owner, name)

    def remove(self, repo_id: str) -> None:
        self._store.remove_repository(repo_id)

    def clone_url(self, repo: RepositoryConnection) -> str:
        builder = getattr(self._host, "clone_url", None)
        if builder is not None:
            return str(builder(repo.owner, repo.name))
        return f"https://github.com/{repo.owner}/{repo.name}.git"

    def fork_url(self, repo: RepositoryConnection) -> str:
        builder = getattr(self._host, "fork_url", None)
        if builder is not None:
            return str(builder(repo.owner, repo.name))
        return f"https://github.com/{repo.bot_fork_owner}/{repo.name}.git"
