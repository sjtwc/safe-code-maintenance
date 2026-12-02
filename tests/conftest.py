from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.adapters.persistence.db import (
    create_db_engine,
    create_session_factory,
    init_db,
)
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        artifact_dir=tmp_path / "artifacts",
        github_token="test-token",
        github_bot_login="bot",
        llm_model="fake-model",
        llm_api_key="fake-key",
        max_files_changed=10,
        max_lines_changed=300,
        sandbox_image="test-sandbox",
    )


@pytest.fixture
def store(settings: Settings) -> SqliteStore:
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    return SqliteStore(create_session_factory(engine))
