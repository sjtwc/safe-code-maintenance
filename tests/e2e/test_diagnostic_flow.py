from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from scm_agent.adapters.persistence.db import create_db_engine, create_session_factory
from scm_agent.cli.app import app
from scm_agent.cli.context import AppContext
from tests.fixtures.diagnostics import build_diagnostic_service, make_diagnostic_repo, ready_files

pytestmark = pytest.mark.e2e


def test_repo_doctor_cli_end_to_end(monkeypatch, tmp_path: Path) -> None:
    upstream = make_diagnostic_repo(tmp_path, ready_files(), name="upstream")
    service, store, _diagnostic_store, _scheduling, _host = build_diagnostic_service(
        tmp_path, upstream
    )
    settings = service.settings
    engine = create_db_engine(settings.database_url)
    ctx = AppContext(
        settings=settings,
        engine=engine,
        session_factory=create_session_factory(engine),
        store=store,
        json_output=True,
    )
    ctx._diagnostic_service = service  # type: ignore[attr-defined]
    monkeypatch.setattr(AppContext, "build", staticmethod(lambda **kwargs: ctx))

    result = CliRunner().invoke(app, ["--json", "repo", "doctor", "upstream/repo"])

    assert result.exit_code == 0
    assert '"overall_status": "ready"' in result.output
    assert '"remote_side_effects": false' in result.output
    assert store.find_repository("upstream", "repo") is None
