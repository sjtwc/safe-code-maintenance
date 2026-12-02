from __future__ import annotations

from scm_agent.adapters.github.client import GitHubRepositoryHost

FORBIDDEN = ("merge", "auto_merge", "ready_for_review", "enable_auto_merge")


def test_github_adapter_has_no_merge_surface() -> None:
    for name in FORBIDDEN:
        assert not hasattr(GitHubRepositoryHost, name)
    adapter_methods = {
        name
        for name in dir(GitHubRepositoryHost)
        if not name.startswith("_") and callable(getattr(GitHubRepositoryHost, name))
    }
    assert "create_draft_pull_request" in adapter_methods
    assert "get_pull_request" in adapter_methods
    assert "delete_branch" in adapter_methods


def test_fake_host_records_no_merge_calls() -> None:
    from pathlib import Path

    from tests.fixtures.fakes import LocalRepositoryHost

    host = LocalRepositoryHost(Path("/tmp/upstream"), Path("/tmp/fork"))
    assert host.merge_calls == 0
