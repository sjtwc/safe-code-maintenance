from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from scm_agent.domain.errors import ConflictError, DryRunViolationError, PolicyError, SandboxError

_IGNORED_SANDBOX_PATHS = (
    ".sandbox-venv/",
    ".venv/",
    "venv/",
    "__pycache__/",
    "*.pyc",
    ".pytest_cache/",
    ".ruff_cache/",
    ".mypy_cache/",
    ".coverage",
    "htmlcov/",
)


def _run_git(
    args: list[str],
    *,
    cwd: Path,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    completed = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if check and completed.returncode != 0:
        raise ConflictError(
            f"git {' '.join(args)} failed",
            details={"stderr": completed.stderr[-2000:]},
        )
    return completed


def authenticated_url(url: str, token: str | None) -> str:
    if not token or not url.startswith("https://"):
        return url
    return url.replace("https://", f"https://x-access-token:{token}@", 1)


class GitWorkspace:
    def __init__(
        self, root: Path, *, run_id: str, branch_name: str, read_only: bool = False
    ) -> None:
        self.root = root.resolve()
        self.run_id = run_id
        self.branch_name = branch_name
        self.read_only = read_only
        self.base_sha: str | None = None
        self.repo = self.root / "repo"
        self._token: str | None = None

    def clone(self, url: str, *, token: str | None = None, depth: int = 50) -> None:
        self._token = token
        self.root.mkdir(parents=True, exist_ok=True)
        _run_git(
            ["clone", "--depth", str(depth), authenticated_url(url, token), str(self.repo)],
            cwd=self.root,
        )
        self.base_sha = self.current_sha()
        self._prepare_excludes()
        _run_git(["config", "user.name", "scm-agent"], cwd=self.repo)
        _run_git(["config", "user.email", "scm-agent@users.noreply.github.com"], cwd=self.repo)

    def _prepare_excludes(self) -> None:
        exclude = self.repo / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        existing = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
        additions = "\n".join(_IGNORED_SANDBOX_PATHS)
        exclude.write_text(f"{existing.rstrip()}\n{additions}\n", encoding="utf-8")

    def _require_writable(self, operation: str) -> None:
        if self.read_only:
            raise DryRunViolationError(
                f"Dry-run workspace cannot perform {operation}",
                details={"operation": operation, "run_id": self.run_id},
            )

    def add_remote(self, name: str, url: str) -> None:
        self._require_writable("add_remote")
        _run_git(["remote", "add", name, url], cwd=self.repo, check=False)

    def set_remote(self, name: str, url: str) -> None:
        self._require_writable("set_remote")
        _run_git(["remote", "remove", name], cwd=self.repo, check=False)
        _run_git(["remote", "add", name, url], cwd=self.repo)

    def create_branch(self) -> None:
        self._require_writable("create_branch")
        _run_git(["switch", "-c", self.branch_name], cwd=self.repo)

    def write_files(self, files: dict[str, str]) -> None:
        for relative, content in files.items():
            target = (self.repo / relative).resolve()
            root = self.repo.resolve()
            if root not in target.parents and target != root:
                raise PolicyError(f"Patch path escapes workspace: {relative}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    def commit(self, message: str) -> str:
        self._require_writable("commit")
        _run_git(["add", "-A"], cwd=self.repo)
        _run_git(["commit", "-m", message], cwd=self.repo, check=False)
        return self.current_sha()

    def push(self, fork_url: str) -> None:
        self._require_writable("push")
        _run_git(
            ["push", authenticated_url(fork_url, self._token), self.branch_name],
            cwd=self.repo,
        )

    def current_sha(self) -> str:
        return _run_git(["rev-parse", "HEAD"], cwd=self.repo).stdout.strip()

    def _intent_to_add(self) -> None:
        _run_git(["add", "-N", "."], cwd=self.repo, check=False)

    def changed_files(self) -> list[str]:
        self._intent_to_add()
        base = self.base_sha or "HEAD"
        result = _run_git(["diff", "--name-only", base, "--"], cwd=self.repo, check=False)
        return [line for line in result.stdout.splitlines() if line.strip()]

    def diff_stats(self) -> tuple[int, int, int]:
        self._intent_to_add()
        base = self.base_sha or "HEAD"
        result = _run_git(["diff", "--numstat", base, "--"], cwd=self.repo, check=False)
        files = 0
        added = 0
        removed = 0
        for line in result.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            files += 1
            added += int(parts[0]) if parts[0].isdigit() else 0
            removed += int(parts[1]) if parts[1].isdigit() else 0
        return files, added, removed

    def diff_text(self) -> str:
        self._intent_to_add()
        base = self.base_sha or "HEAD"
        return _run_git(["diff", base, "--"], cwd=self.repo, check=False).stdout

    def status(self) -> str:
        return _run_git(["status", "--porcelain"], cwd=self.repo, check=False).stdout

    def cleanup(self) -> None:
        if self.root.exists():
            shutil.rmtree(self.root, ignore_errors=True)


class WorkspaceManager:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def create(self, run_id: str, branch_name: str, *, read_only: bool = False) -> GitWorkspace:
        workspace = GitWorkspace(
            self.root / run_id,
            run_id=run_id,
            branch_name=branch_name,
            read_only=read_only,
        )
        if workspace.root.exists():
            shutil.rmtree(workspace.root, ignore_errors=True)
        return workspace

    def cleanup(self, run_id: str) -> None:
        shutil.rmtree(self.root / run_id, ignore_errors=True)


def require_workspace(workspace: GitWorkspace) -> Path:
    if not workspace.repo.is_dir():
        raise SandboxError("Repository workspace is not ready")
    return workspace.repo
