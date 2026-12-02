from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytest

from scm_agent.adapters.sandbox.docker_runner import DockerSandboxRunner

pytestmark = pytest.mark.docker


@pytest.mark.skipif(shutil.which("docker") is None, reason="Docker is unavailable")
def test_sandbox_startup_under_ten_seconds(tmp_path: Path) -> None:
    runner = DockerSandboxRunner(image="scm-agent-sandbox:dev", timeout=60)
    try:
        runner.check_available()
    except Exception:
        pytest.skip("sandbox image is not built")
    started = time.perf_counter()
    results = runner.prepare(tmp_path, [["true"]])
    elapsed = time.perf_counter() - started
    assert results[0].ok
    assert elapsed < 10
