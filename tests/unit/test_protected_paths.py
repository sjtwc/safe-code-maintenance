from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.policies.protected_paths import (
    ensure_within_workspace,
    protected_matches,
)


def test_protected_matches() -> None:
    assert protected_matches([".github/workflows/ci.yml", "src/app.py"], [".github/"]) == [
        ".github/workflows/ci.yml"
    ]


def test_ensure_within_workspace(tmp_path: Path) -> None:
    assert ensure_within_workspace(tmp_path, "src/app.py") == tmp_path / "src/app.py"
    with pytest.raises(ValueError):
        ensure_within_workspace(tmp_path, "../escape.py")
