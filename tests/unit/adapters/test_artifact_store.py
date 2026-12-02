from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.adapters.artifacts.local_store import LocalArtifactStore
from scm_agent.domain.errors import PolicyError


def test_artifact_round_trip(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "artifacts")
    relative = store.write_text("run-1", "report.md", "hello")
    assert relative == "run-1/report.md"
    assert store.read_text("run-1", relative) == "hello"


def test_artifact_rejects_traversal(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "artifacts")
    with pytest.raises(PolicyError):
        store.write_text("run-1", "../escape.txt", "nope")
