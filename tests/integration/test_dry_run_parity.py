from __future__ import annotations

import subprocess
from pathlib import Path

from scm_agent.domain.enums import DryRunOutcome, RunMode, RunStatus
from tests.fixtures.dry_run import dry_run_candidate
from tests.fixtures.fakes import FakeDependencyAnalyzer
from tests.integration.test_run_happy_path import _build_service


def _branches(fork: Path) -> str:
    return subprocess.run(
        ["git", "--git-dir", str(fork), "branch", "--list"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def test_manual_dry_run_produces_report_and_no_remote_state(tmp_path: Path) -> None:
    service, store, host, upstream, fork, base_sha = _build_service(
        tmp_path,
        verify_sequences=[[True], [True]],
        dependency_analyzer=FakeDependencyAnalyzer(dry_run_candidate()),
    )
    repo = service._test_repo  # type: ignore[attr-defined]
    host.calls.clear()
    run = service.start(repo, goal="deps", mode=RunMode.DRY_RUN)

    assert run.status is RunStatus.COMPLETED
    assert run.mode is RunMode.DRY_RUN
    assert run.analysis_outcome is DryRunOutcome.ANALYSIS_COMPLETED
    assert store.get_pull_request_for_run(run.id) is None
    assert host.merge_calls == 0
    called = {name for name, _args in host.calls}
    assert "ensure_fork" not in called
    assert "sync_fork" not in called
    assert "create_draft_pull_request" not in called
    assert "agent/" not in _branches(fork)
    assert (
        subprocess.run(
            ["git", "rev-parse", "main"],
            cwd=upstream,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        == base_sha
    )

    report = service.report(run.id)
    assert report["run"]["mode"] == "dry_run"
    assert report["dry_run_report"]["outcome"] == "analysis_completed"
    assert report["pull_request"] is None
    assert report["dependency_snapshot"] is None
    assert report["change_set"]["diff_summary"]

    actions = [event.action for event in store.list_audit_events(run.id)]
    assert "dry_run.started" in actions
    assert "dry_run.previewed" in actions
    assert "dry_run.completed" in actions
    assert not (tmp_path / "workspaces" / run.id).exists()
    assert service._workspaces == {}


def test_dry_run_and_real_mode_share_candidate_diff_and_validation(tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "dry").mkdir()
    real_service, real_store, real_host, real_upstream, _real_fork, _ = _build_service(
        tmp_path / "real",
        verify_sequences=[[True], [True]],
        dependency_analyzer=FakeDependencyAnalyzer(dry_run_candidate()),
    )
    dry_service, _dry_store, _dry_host, _dry_upstream, _dry_fork, _ = _build_service(
        tmp_path / "dry",
        verify_sequences=[[True], [True]],
        dependency_analyzer=FakeDependencyAnalyzer(dry_run_candidate()),
    )
    real_run = real_service.start(real_service._test_repo, goal="deps")  # type: ignore[attr-defined]
    dry_run = dry_service.start(  # type: ignore[attr-defined]
        dry_service._test_repo, goal="deps", mode=RunMode.DRY_RUN
    )

    real_change = real_store.get_change_set(real_run.id)
    dry_change = dry_service.store.get_change_set(dry_run.id)
    assert real_change is not None and dry_change is not None
    assert real_change.diff_summary == dry_change.diff_summary
    assert real_run.selected_candidate_id == dry_run.selected_candidate_id
    real_validations = real_store.list_validations(real_run.id)
    dry_validations = dry_service.store.list_validations(dry_run.id)
    assert [item.status for item in real_validations] == [item.status for item in dry_validations]
    assert real_store.get_pull_request_for_run(real_run.id) is not None
    assert dry_service.store.get_pull_request_for_run(dry_run.id) is None
    assert real_host.merge_calls == 0
    assert real_upstream.exists()
