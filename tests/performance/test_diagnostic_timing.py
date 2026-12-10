from __future__ import annotations

import time
from pathlib import Path

from tests.fixtures.diagnostics import build_diagnostic_service, make_diagnostic_repo, ready_files


def test_diagnostic_completes_within_budget(tmp_path: Path) -> None:
    upstream = make_diagnostic_repo(tmp_path, ready_files(), name="upstream")
    service, _store, _diagnostic_store, _scheduling, _host = build_diagnostic_service(
        tmp_path, upstream
    )
    started = time.perf_counter()
    report = service.diagnose_repository("upstream", "repo")
    elapsed = time.perf_counter() - started
    assert report.duration_seconds >= 0
    assert elapsed < 10.0
