from __future__ import annotations

import subprocess
from pathlib import Path

from scm_agent.adapters.persistence.db import create_db_engine, create_session_factory, init_db
from scm_agent.adapters.persistence.diagnostic_store import DiagnosticStore
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.adapters.sandbox.workspace import WorkspaceManager
from scm_agent.config import Settings
from scm_agent.domain.models import RepositoryConnection, utc_now
from scm_agent.services.dependency_service import DependencyService
from scm_agent.services.diagnostic_service import DiagnosticService
from tests.fixtures.fakes import LocalRepositoryHost


def make_diagnostic_repo(
    root: Path,
    files: dict[str, str],
    *,
    name: str = "repo",
) -> Path:
    repo = root / name
    repo.mkdir(parents=True, exist_ok=True)
    for relative, content in files.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"], cwd=repo, check=True, capture_output=True
    )
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "chore: initial"], cwd=repo, check=True, capture_output=True
    )
    return repo


def ready_files() -> dict[str, str]:
    return {
        "pyproject.toml": (
            '[project]\nname = "demo"\nversion = "0.1.0"\n'
            'dependencies = ["packaging>=24.0"]\n\n'
            '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
        ),
        "tests/test_ok.py": "def test_ok():\n    assert True\n",
    }


def blocked_files() -> dict[str, str]:
    return {
        "pyproject.toml": (
            '[project]\nname = "demo"\nversion = "0.1.0"\ndependencies = ["packaging>=24.0"]\n'
        ),
        "src/app.py": "VALUE = 1\n",
    }


def secret_files() -> dict[str, str]:
    files = ready_files()
    files["secret.py"] = 'TOKEN = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"\n'
    return files


def build_diagnostic_service(
    tmp_path: Path,
    upstream: Path,
    *,
    owner: str = "upstream",
    name: str = "repo",
    dependency_service: DependencyService | None = None,
    settings_overrides: dict[str, object] | None = None,
) -> tuple[DiagnosticService, SqliteStore, DiagnosticStore, SchedulingStore, LocalRepositoryHost]:
    fork = tmp_path / "fork.git"
    subprocess.run(["git", "init", "--bare", str(fork)], check=True, capture_output=True)
    values: dict[str, object] = {
        "database_url": f"sqlite:///{tmp_path / 'diagnostic.db'}",
        "artifact_dir": tmp_path / "artifacts",
        "github_token": "test-token",
        "github_bot_login": "bot",
        "llm_model": "test-model",
        "llm_api_key": "test-key",
        "max_repository_lines": 50000,
        "diagnostic_timeout_seconds": 30,
        "diagnostic_max_scan_files": 2000,
        "diagnostic_max_parallel": 2,
    }
    values.update(settings_overrides or {})
    settings = Settings(_env_file=None, **values)  # type: ignore[arg-type]
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    factory = create_session_factory(engine)
    store = SqliteStore(factory)
    scheduling = SchedulingStore(factory)
    diagnostic_store = DiagnosticStore(factory)
    host = LocalRepositoryHost(upstream, fork)
    host.repositories.add(f"{owner}/{name}")
    service = DiagnosticService(
        settings=settings,
        store=store,
        scheduling=scheduling,
        host=host,
        dependency_service=dependency_service or DependencyService(pypi_fetcher=lambda _name: None),
        diagnostic_store=diagnostic_store,
        workspace_manager=WorkspaceManager(tmp_path / "workspaces"),
    )
    return service, store, diagnostic_store, scheduling, host


def add_registered_repository(
    store: SqliteStore,
    *,
    owner: str = "upstream",
    name: str = "repo",
    is_active: bool = True,
) -> RepositoryConnection:
    now = utc_now()
    repo = RepositoryConnection(
        id=str(__import__("uuid").uuid4()),
        owner=owner,
        name=name,
        default_branch="main",
        bot_fork_owner="bot",
        is_active=is_active,
        created_at=now,
        updated_at=now,
    )
    store.add_repository(repo)
    return repo
