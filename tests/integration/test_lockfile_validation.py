from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.domain.errors import CheckValidationError
from scm_agent.services.dependency_install import install_commands
from tests.fixtures.lockfile_builders import write_poetry_workspace, write_uv_workspace


def test_uv_lockfile_installs_with_uv_sync(tmp_path: Path) -> None:
    write_uv_workspace(tmp_path)
    assert install_commands(tmp_path) == [
        ["uv", "venv", "--allow-existing", ".sandbox-venv"],
        ["uv", "sync", "--frozen"],
    ]


def test_poetry_lockfile_installs_with_poetry(tmp_path: Path) -> None:
    write_poetry_workspace(tmp_path)
    assert install_commands(tmp_path) == [
        ["uv", "venv", "--allow-existing", ".sandbox-venv"],
        ["poetry", "install", "--sync"],
    ]


def test_requirements_path_is_preserved(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("demo==1.0.0\n", encoding="utf-8")
    assert install_commands(tmp_path)[-1][:3] == ["uv", "pip", "install"]


def test_missing_manifest_fails(tmp_path: Path) -> None:
    with pytest.raises(CheckValidationError):
        install_commands(tmp_path)
