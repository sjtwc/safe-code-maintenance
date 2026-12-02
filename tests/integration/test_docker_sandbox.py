from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from scm_agent.adapters.sandbox.docker_runner import DockerSandboxRunner
from scm_agent.domain.models import CheckSpec

pytestmark = pytest.mark.docker


@pytest.mark.skipif(shutil.which("docker") is None, reason="Docker is unavailable")
def test_real_sandbox_prepare_and_verify(tmp_path: Path) -> None:
    runner = DockerSandboxRunner(image="scm-agent-sandbox:dev", timeout=60)
    try:
        runner.check_available()
    except Exception:
        pytest.skip("sandbox image is not built")
    prepare = runner.prepare(tmp_path, [["sh", "-lc", "echo hello > /workspace/out.txt"]])
    assert prepare[0].ok
    checks = runner.verify(
        tmp_path,
        [CheckSpec(name="file", command=["sh", "-lc", "test -f /workspace/out.txt"])],
    )
    assert checks[0].result.ok
    assert (tmp_path / "out.txt").read_text(encoding="utf-8").strip() == "hello"
