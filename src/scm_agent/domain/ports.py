from __future__ import annotations

from pathlib import Path
from typing import Protocol

from scm_agent.domain.models import (
    CheckResult,
    CheckSpec,
    CommandResult,
    PatchProposal,
    PullRequestInfo,
    RepoInfo,
    ReviewInfo,
)


class RepositoryHost(Protocol):
    def verify_access(self, owner: str, name: str) -> RepoInfo: ...

    def ensure_fork(self, owner: str, name: str) -> RepoInfo: ...

    def sync_fork(self, owner: str, name: str) -> None: ...

    def recent_commits(self, owner: str, name: str, limit: int = 50) -> list[str]: ...

    def create_draft_pull_request(
        self,
        owner: str,
        name: str,
        *,
        title: str,
        body: str,
        head_ref: str,
        base_ref: str,
    ) -> PullRequestInfo: ...

    def get_pull_request(self, owner: str, name: str, number: int) -> PullRequestInfo: ...

    def list_reviews(self, owner: str, name: str, number: int) -> list[ReviewInfo]: ...

    def update_pull_request_body(self, owner: str, name: str, number: int, body: str) -> None: ...

    def delete_branch(self, owner: str, name: str, branch: str) -> None: ...


class SandboxRunner(Protocol):
    def prepare(
        self, workspace: Path, commands: list[list[str]], *, timeout: int | None = None
    ) -> list[CommandResult]: ...

    def verify(
        self, workspace: Path, commands: list[CheckSpec], *, timeout: int | None = None
    ) -> list[CheckResult]: ...

    def cleanup(self) -> None: ...


class ModelClient(Protocol):
    def propose_patch(
        self,
        *,
        candidate_kind: str,
        target: str,
        summary: str,
        failure_context: str,
        files_context: str,
    ) -> PatchProposal: ...


class ArtifactStore(Protocol):
    def write_text(self, run_id: str, name: str, content: str) -> str: ...

    def read_text(self, run_id: str, relative_path: str) -> str: ...

    def delete_run(self, run_id: str) -> None: ...


class CheckRunner(Protocol):
    def run(self, workspace: Path, specs: list[CheckSpec]) -> list[CheckResult]: ...


class SecretScanner(Protocol):
    def scan(self, workspace: Path, paths: list[str]) -> list[str]: ...


class Clock(Protocol):
    def now(self) -> str: ...


class IdGenerator(Protocol):
    def new_id(self) -> str: ...
