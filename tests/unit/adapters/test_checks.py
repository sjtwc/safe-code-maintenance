from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.adapters.checks.discovery import CheckDiscovery
from scm_agent.domain.errors import UnsupportedRepositoryError


def test_configured_checks(tmp_path: Path) -> None:
    specs = CheckDiscovery().discover(tmp_path, ["pytest -q"])
    assert len(specs) == 1
    assert specs[0].command == ["sh", "-lc", "pytest -q"]


def test_autodetect_pytest(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname='demo'\nversion='0.1.0'\n\n[tool.pytest.ini_options]\naddopts='-q'\n",
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    specs = CheckDiscovery().discover(tmp_path, [])
    assert [spec.name for spec in specs] == ["pytest"]


def test_unsupported_repository(tmp_path: Path) -> None:
    with pytest.raises(UnsupportedRepositoryError):
        CheckDiscovery().discover(tmp_path, [])


def test_no_discoverable_checks(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname='demo'\nversion='0.1.0'\n", encoding="utf-8"
    )
    with pytest.raises(UnsupportedRepositoryError):
        CheckDiscovery().discover(tmp_path, [])
