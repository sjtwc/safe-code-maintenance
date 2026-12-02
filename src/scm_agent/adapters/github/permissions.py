from __future__ import annotations

from scm_agent.domain.errors import PermissionDeniedError
from scm_agent.domain.models import RepoInfo


def ensure_upstream_read_only(repo: RepoInfo) -> None:
    if repo.can_push:
        raise PermissionDeniedError(
            "The bot has write access to the upstream repository. "
            "Use a read-only bot account so it cannot merge or push to the default branch."
        )
