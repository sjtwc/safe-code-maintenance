from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from scm_agent.adapters.sandbox.docker_runner import DockerSandboxRunner
from scm_agent.domain.enums import CandidateKind, RiskLevel, RunStatus
from scm_agent.domain.models import CandidateChange, utc_now
from tests.fixtures.fakes import FakeDependencyAnalyzer
from tests.integration.test_run_happy_path import _build_service

pytestmark = [pytest.mark.docker, pytest.mark.e2e]


@pytest.mark.skipif(shutil.which("docker") is None, reason="Docker is unavailable")
def test_real_docker_draft_pr_flow(tmp_path: Path) -> None:
    sandbox = DockerSandboxRunner(image="scm-agent-sandbox:dev", timeout=180)
    try:
        sandbox.check_available()
    except Exception:
        pytest.skip("sandbox image is not built")

    candidate = CandidateChange(
        id="candidate-1",
        run_id="placeholder",
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        target="packaging==24.1",
        summary="Upgrade packaging from 24.0 to 24.1",
        rationale="A newer patch release is available.",
        confidence=0.8,
        risk=RiskLevel.LOW,
        evidence={
            "package": "packaging",
            "current": "24.0",
            "latest": "24.1",
            "source": "requirements.txt",
            "location": "line 1",
            "security": False,
        },
        created_at=utc_now(),
    )
    service, store, host, upstream, fork, base_sha = _build_service(
        tmp_path,
        verify_sequences=[],
        dependency_analyzer=FakeDependencyAnalyzer(candidate),
        requirements="packaging==24.0\n",
        sandbox=sandbox,
    )
    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="deps")

    assert run.status is RunStatus.AWAITING_HUMAN
    pr = store.get_pull_request_for_run(run.id)
    assert pr is not None and pr.is_draft is True
    assert host.merge_calls == 0
    assert (
        "agent/"
        in __import__("subprocess")
        .run(
            ["git", "--git-dir", str(fork), "branch", "--list"],
            check=True,
            capture_output=True,
            text=True,
        )
        .stdout
    )
    assert upstream.exists()
    assert base_sha
