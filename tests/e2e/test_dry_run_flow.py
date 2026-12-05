from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.domain.enums import DryRunOutcome, RunMode, RunStatus
from tests.fixtures.dry_run import dry_run_candidate
from tests.fixtures.fakes import FakeDependencyAnalyzer
from tests.integration.test_run_happy_path import _build_service

pytestmark = pytest.mark.e2e


def test_dry_run_flow_reports_without_delivery(tmp_path: Path) -> None:
    service, store, _host, _upstream, _fork, _base_sha = _build_service(
        tmp_path,
        verify_sequences=[[True], [True]],
        dependency_analyzer=FakeDependencyAnalyzer(dry_run_candidate()),
    )
    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="deps", mode=RunMode.DRY_RUN)

    assert run.status is RunStatus.COMPLETED
    assert run.analysis_outcome is DryRunOutcome.ANALYSIS_COMPLETED
    report = service.report(run.id)
    assert report["run"]["mode"] == "dry_run"
    assert report["dry_run_report"]["delivery_preview"]["is_preview"] is True
    assert report["pull_request"] is None
    assert store.get_pull_request_for_run(run.id) is None
    assert report["change_set"]["diff_summary"]
    assert report["validations"]
