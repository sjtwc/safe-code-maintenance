from __future__ import annotations

import threading

from scm_agent.domain.errors import ConcurrentRunError
from scm_agent.services.scheduler_service import SchedulerService


class SchedulerLoop:
    def __init__(
        self,
        service: SchedulerService,
        *,
        poll_seconds: int = 30,
        stop_event: threading.Event | None = None,
    ) -> None:
        self._service = service
        self._poll_seconds = poll_seconds
        self._stop = stop_event or threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        if not self._service.lease.acquire():
            raise ConcurrentRunError("Another scheduler instance holds the lease")
        try:
            while not self._stop.is_set():
                self._service.tick()
                self._service.execute_queued_batches()
                self._service.lease.renew()
                self._stop.wait(self._poll_seconds)
        finally:
            self._service.lease.release()
