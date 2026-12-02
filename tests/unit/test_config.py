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


def test_scheduler_settings_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.scheduler_poll_seconds == 30
    assert settings.scheduler_lease_ttl_seconds == 90
    assert settings.schedule_grace_seconds == 3600
    assert settings.scheduler_catchup_limit == 24
    assert settings.max_repositories_per_batch == 50
    assert settings.batch_time_budget_seconds == 3600


def test_settings_requires_credentials() -> None:
    settings = Settings(_env_file=None, github_token=None, github_bot_login=None)
    with pytest.raises(ValueError):
        settings.require_github()
    settings = Settings(_env_file=None, llm_model=None, llm_api_key=None)
    with pytest.raises(ValueError):
        settings.require_llm()
