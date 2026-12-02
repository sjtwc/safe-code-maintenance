from __future__ import annotations

import os
import socket

from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.domain.models import utc_now
from scm_agent.domain.scheduling import SchedulerLease


class SchedulerLeaseService:
    def __init__(self, store: SchedulingStore, *, ttl_seconds: int) -> None:
        self._store = store
        self.ttl_seconds = ttl_seconds
        self.holder = f"{socket.gethostname()}:{os.getpid()}"

    def acquire(self, now: str | None = None) -> bool:
        return self._store.acquire_lease(
            self.holder, ttl_seconds=self.ttl_seconds, now=now or utc_now()
        )

    def renew(self, now: str | None = None) -> bool:
        return self._store.renew_lease(
            self.holder, ttl_seconds=self.ttl_seconds, now=now or utc_now()
        )

    def release(self) -> None:
        self._store.release_lease(self.holder)

    def get(self) -> SchedulerLease | None:
        return self._store.get_lease()
