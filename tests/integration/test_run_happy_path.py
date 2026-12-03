from __future__ import annotations

import subprocess
from pathlib import Path

from scm_agent.adapters.artifacts.local_store import LocalArtifactStore
from scm_agent.adapters.persistence.db import (
    create_db_engine,
    create_session_factory,
    init_db,
)
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.adapters.sandbox.workspace import WorkspaceManager
from scm_agent.config import Settings
from scm_agent.domain.enums import RunStatus
from scm_agent.services.audit_service import AuditService
from scm_agent.services.guardrail_service import GuardrailService
from scm_agent.services.repository_service import RepositoryService
from scm_agent.services.run_service import RunService
from tests.fixtures.fakes import (
    FakeDependencyAnalyzer,
    FakeModelClient,
    FakeSandboxRunner,
    LocalRepositoryHost,
    make_git_fixture,
)


def _build_service(
    tmp_path: Path,
    *,
    verify_sequences: list[list[bool]],
    model: FakeModelClient | None = None,
    dependency_analyzer: object | None = None,
    settings_overrides: dict[str, object] | None = None,
    requirements: str = "demo==1.0.0\n",
    sandbox: object | None = None,
    dependency_service: object | None = None,
) -> tuple[RunService, SqliteStore, LocalRepositoryHost, Path, Path, str]:
    upstream, fork, base_sha = make_git_fixture(tmp_path, requirements)
    values: dict[str, object] = {
        "database_url": f"sqlite:///{tmp_path / 'test.db'}",
        "artifact_dir": tmp_path / "artifacts",
        "github_token": "test-token",
        "github_bot_login": "bot",
        "llm_model": "fake",
        "llm_api_key": "fake",
        "max_files_changed": 10,
        "max_lines_changed": 300,
    }
    values.update(settings_overrides or {})
    settings = Settings(_env_file=None, **values)  # type: ignore[arg-type]
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    store = SqliteStore(create_session_factory(engine))
    host = LocalRepositoryHost(upstream, fork)
    sandbox_runner = sandbox or FakeSandboxRunner(verify_sequences)
    model_client = model or FakeModelClient()
    artifacts = LocalArtifactStore(settings.artifact_dir, store)
    audit = AuditService(store)
    guardrails = GuardrailService(store, settings)
    repo = RepositoryService(store, host, settings).add("upstream", "repo", check_commands=["true"])
    service = RunService(
        settings=settings,
        store=store,
        host=host,
        sandbox=sandbox_runner,  # type: ignore[arg-type]
        model=model_client,
        artifacts=artifacts,
        workspace_manager=WorkspaceManager(tmp_path / "workspaces"),
        audit=audit,
        guardrails=guardrails,
        dependency_analyzer=dependency_analyzer or FakeDependencyAnalyzer(),  # type: ignore[arg-type]
        dependency_service=dependency_service,  # type: ignore[arg-type]
    )
    service._test_repo = repo  # type: ignore[attr-defined]
    return service, store, host, upstream, fork, base_sha


def _git(path: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=path, check=True, capture_output=True, text=True
    ).stdout.strip()


def test_dependency_upgrade_opens_draft_pr(tmp_path: Path) -> None:
    service, store, host, upstream, fork, base_sha = _build_service(
        tmp_path, verify_sequences=[[True], [True]]
    )
    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="deps")

    assert run.status is RunStatus.AWAITING_HUMAN
    pr = store.get_pull_request_for_run(run.id)
    assert pr is not None
    assert pr.is_draft is True
    assert host.merge_calls == 0
    assert all("merge" not in name for name, _ in host.calls)
    assert _git(upstream, "rev-parse", "main") == base_sha
    branches = _git(fork, "branch", "--list")
    assert "agent/" in branches
    actions = [event.action for event in store.list_audit_events(run.id)]
    assert "run.created" in actions
    assert "baseline.passed" in actions
    assert "candidate.selected" in actions
    assert "validation.passed" in actions
    assert "pr.created" in actions
    assert "run.awaiting_human" in actions
    report = service.report(run.id)
    assert report["pull_request"]["is_draft"] is True
    assert report["guardrails"]["secret_scan_status"] == "passed"


def test_bug_fix_path_uses_model_and_opens_draft_pr(tmp_path: Path) -> None:
    model = FakeModelClient(files={"src/example.py": "VALUE = 2\n"})
    service, store, host, upstream, fork, base_sha = _build_service(
        tmp_path, verify_sequences=[[False], [True]], model=model
    )
    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="bug")

    assert run.status is RunStatus.AWAITING_HUMAN
    assert model.calls
    assert host.merge_calls == 0
    assert _git(upstream, "rev-parse", "main") == base_sha
    pr = store.get_pull_request_for_run(run.id)
    assert pr is not None and pr.is_draft is True
    assert "agent/" in _git(fork, "branch", "--list")
