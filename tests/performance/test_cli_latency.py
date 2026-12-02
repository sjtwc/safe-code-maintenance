from __future__ import annotations

import time

from scm_agent.adapters.persistence.repositories import SqliteStore


def test_cli_read_paths_are_fast(store: SqliteStore) -> None:
    started = time.perf_counter()
    for _ in range(20):
        store.list_runs(limit=20)
    elapsed = time.perf_counter() - started
    assert elapsed < 0.2
