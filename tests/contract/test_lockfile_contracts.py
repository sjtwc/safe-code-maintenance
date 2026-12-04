from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.analyzers.lockfiles.detection import detect_lockfile
from scm_agent.domain.errors import (
    InconsistentLockfileError,
    UnsupportedLockfileError,
)
from tests.fixtures.lockfile_builders import FakeCommandRunner, write_uv_workspace


def test_unsupported_setup_reports_contract_code(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)
    (tmp_path / "poetry.lock").write_text('[[package]]\nname = "x"\nversion = "1"\n')
    with pytest.raises(UnsupportedLockfileError) as error:
        detect_lockfile(tmp_path, runner=FakeCommandRunner())
    assert error.value.to_dict()["code"] == "unsupported_lockfile_setup"


def test_inconsistent_lockfile_reports_contract_code(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)
    with pytest.raises(InconsistentLockfileError) as error:
        detect_lockfile(tmp_path, runner=FakeCommandRunner(consistency_ok=False))
    assert error.value.to_dict()["code"] == "inconsistent_lockfile"
    assert error.value.to_dict()["details"]["output"]


def test_lockfile_detection_returns_supported_pair(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)
    detected = detect_lockfile(tmp_path, runner=FakeCommandRunner())
    assert detected is not None
    assert detected.lockfile_path.name == "uv.lock"
    assert detected.manifest_path.name == "pyproject.toml"
