from __future__ import annotations

from pathlib import Path

from scm_agent.adapters.checks.discovery import CheckDiscovery
from scm_agent.adapters.persistence.db import create_db_engine, create_session_factory, init_db
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.adapters.secrets.scanner import DetectSecretsScanner
from scm_agent.config import Settings
from scm_agent.domain.enums import DiagnosticCheckStatus
from scm_agent.domain.models import RepoInfo, utc_now
from scm_agent.services import diagnostic_checks as checks
from scm_agent.services.dependency_service import DependencyService
from tests.fixtures.diagnostics import (
    blocked_files,
    make_diagnostic_repo,
    ready_files,
    secret_files,
)


def test_access_check() -> None:
    passed = checks.check_access(RepoInfo("a", "b", "main"), None)
    assert passed.status is DiagnosticCheckStatus.PASS
    failed = checks.check_access(None, "unauthorized")
    assert failed.status is DiagnosticCheckStatus.FAIL
    assert failed.remediation


def test_registration_check() -> None:
    assert checks.check_registration(None).status is DiagnosticCheckStatus.PASS
    now = utc_now()
    from scm_agent.domain.models import RepositoryConnection

    active = RepositoryConnection(
        id="r1",
        owner="a",
        name="b",
        default_branch="main",
        bot_fork_owner="bot",
        created_at=now,
        updated_at=now,
    )
    inactive = active.model_copy(update={"is_active": False})
    assert checks.check_registration(active).status is DiagnosticCheckStatus.PASS
    assert checks.check_registration(inactive).status is DiagnosticCheckStatus.WARN


def test_size_check(tmp_path: Path) -> None:
    repo = make_diagnostic_repo(tmp_path, ready_files(), name="ready")
    passed = checks.check_size(repo, 50000, 30)
    assert passed.status is DiagnosticCheckStatus.PASS
    failed = checks.check_size(repo, 1, 30)
    assert failed.status is DiagnosticCheckStatus.FAIL


def test_checks_discovery(tmp_path: Path) -> None:
    ready = make_diagnostic_repo(tmp_path, ready_files(), name="ready")
    assert checks.check_checks(ready, [], CheckDiscovery()).status is DiagnosticCheckStatus.PASS
    blocked = make_diagnostic_repo(tmp_path, blocked_files(), name="blocked")
    result = checks.check_checks(blocked, [], CheckDiscovery())
    assert result.status is DiagnosticCheckStatus.FAIL
    assert result.remediation


def test_dependency_check_manifest_only(tmp_path: Path) -> None:
    ready = make_diagnostic_repo(tmp_path, ready_files(), name="ready")
    result = checks.check_dependencies(ready, DependencyService(pypi_fetcher=lambda _n: None), 30)
    assert result.status is DiagnosticCheckStatus.PASS
    assert result.details["manager"] == "manifest"


def test_dependency_check_missing_manifest(tmp_path: Path) -> None:
    empty = make_diagnostic_repo(tmp_path, {"README.md": "hello\n"}, name="empty")
    result = checks.check_dependencies(empty, DependencyService(pypi_fetcher=lambda _n: None), 30)
    assert result.status is DiagnosticCheckStatus.FAIL


def test_secret_check_does_not_expose_value(tmp_path: Path) -> None:
    repo = make_diagnostic_repo(tmp_path, secret_files(), name="secret")
    result = checks.check_secrets(repo, DetectSecretsScanner(), 100, 30)
    assert result.status is DiagnosticCheckStatus.FAIL
    rendered = str(result.details)
    assert "ghp_" not in rendered
    assert result.remediation


def test_protected_paths_are_informational(tmp_path: Path) -> None:
    files = ready_files()
    files["auth/login.py"] = "VALUE = 1\n"
    repo = make_diagnostic_repo(tmp_path, files, name="protected")
    result = checks.check_protected_paths(repo, ("auth/",), 30)
    assert result.status is DiagnosticCheckStatus.PASS
    assert result.details["paths"]


def test_configuration_check() -> None:
    settings = Settings(
        _env_file=None,
        github_token="t",
        github_bot_login="bot",
        llm_model=None,
        llm_api_key=None,
    )
    warn = checks.check_configuration(settings, "deps")
    assert warn.status is DiagnosticCheckStatus.WARN
    fail = checks.check_configuration(settings, "auto")
    assert fail.status is DiagnosticCheckStatus.FAIL


def test_active_work_and_branch_checks(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'checks.db'}",
    )
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    factory = create_session_factory(engine)
    store = SqliteStore(factory)
    scheduling = SchedulingStore(factory)
    assert checks.check_active_work(None, store, scheduling).status is DiagnosticCheckStatus.PASS
    repo = make_diagnostic_repo(tmp_path, ready_files(), name="ready")
    branch = checks.check_agent_branches(repo, 30)
    assert branch.status is DiagnosticCheckStatus.SKIP
