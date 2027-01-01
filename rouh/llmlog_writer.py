"""The one thread that writes the log, and the last of it written when the process ends."""
from __future__ import annotations

import atexit
import logging
import queue
import threading

log = logging.getLogger("rouh.llmlog")


class _Writer:
    """One thread that writes the log, one job at a time, in order.

    In order matters: a request's row is made before its answer is written
    onto it. One thread is what makes that true without anybody waiting.
    """

    def __init__(self) -> None:
        self._jobs: queue.SimpleQueue = queue.SimpleQueue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def put(self, job) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="rouh-llmlog",
                                                 daemon=True)
                self._thread.start()
        self._jobs.put(job)

    def _run(self) -> None:
        while True:
            job = self._jobs.get()
            try:
                job()
            except Exception:                        # noqa: BLE001 - never a turn's problem
                log.warning("a request made of the model could not be written down",
                            exc_info=True)

    def flush(self, timeout: float = 10.0) -> bool:
        """Wait until everything asked of the writer so far is written."""
        if self._thread is None:
            return True
        done = threading.Event()
        self.put(done.set)
        return done.wait(timeout)


WRITER = _Writer()

# What is still waiting to be written when the process ends is written first.
atexit.register(WRITER.flush, 5.0)
