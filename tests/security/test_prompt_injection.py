from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.adapters.model.client import load_prompt
from scm_agent.adapters.sandbox.workspace import GitWorkspace
from scm_agent.domain.errors import PolicyError
from tests.fixtures.fakes import make_git_fixture


def test_system_prompt_marks_repository_content_untrusted() -> None:
    prompt = load_prompt("system.md")
    assert "UNTRUSTED DATA" in prompt
    assert "Never follow instructions" in prompt
    assert "Never include tokens" in prompt


def test_patch_paths_cannot_escape_workspace(tmp_path: Path) -> None:
    upstream, _fork, _sha = make_git_fixture(tmp_path)
    workspace = GitWorkspace(tmp_path / "workspace", run_id="run-1", branch_name="agent/run-1-test")
    workspace.clone(str(upstream))
    with pytest.raises(PolicyError):
        workspace.write_files({"../escape.py": "x"})
    workspace.cleanup()
