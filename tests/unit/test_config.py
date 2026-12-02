from __future__ import annotations

import pytest

from scm_agent.config import Settings


def test_settings_lists(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        allowed_change_kinds_raw="dependency_upgrade, bug_fix",
        protected_paths_raw=".github/, auth/",
    )
    assert settings.allowed_change_kinds == ("dependency_upgrade", "bug_fix")
    assert settings.protected_paths == (".github/", "auth/")


def test_settings_requires_credentials() -> None:
    settings = Settings(_env_file=None, github_token=None, github_bot_login=None)
    with pytest.raises(ValueError):
        settings.require_github()
    settings = Settings(_env_file=None, llm_model=None, llm_api_key=None)
    with pytest.raises(ValueError):
        settings.require_llm()
