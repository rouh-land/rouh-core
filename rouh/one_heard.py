"""Which of the one program's entries Rouh has heard, kept across its restarts.

Rouh hears a run of the one program finish by reading the program's list as it
grows (`one_client.OneClient.watch`, the ``tail`` message). Until 30 November
2026 every connection asked for the list from "now" - the newest entry at the
hello - so whatever the list took while Rouh was not connected was never read.
And Rouh is not connected every time it restarts, which is every time a change
to its own code is deployed: about twenty seconds, several times an evening.

Run 2254933a ("Robot chat title and icon") ended its turn at 22:42:13 on 29
November 2026, seven seconds into the restart of a deploy that began at
22:42:06 and attached again at 22:42:26. Its ``work.nothing-new`` was in the
list and nothing in Rouh ever read it, so the chat that started it, told "the
result will come back here", heard nothing - which is what the person kept
seeing. A run that lands a change to Rouh restarts Rouh itself, and so do the
deploys of every other run, so the runs that change Rouh were the ones most
often lost.

So the number of the last entry heard is kept on disk (``one-heard.json`` in
the data directory), and every connection asks for the list from there: after
a dropped connection, and after a restart. An entry whose report was started
and never finished - the restart cut it off - is kept on the list of the ones
still open and is read again once, by the next process only. A process never
re-reads its own open entries: those are still being reported.

How far back is bounded (`REPLAY_MAX`), so a Rouh that was down for days does
not narrate a week; what is older stays on its run, as it always did.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from typing import Any

log = logging.getLogger("rouh.one_heard")

#: The most entries read again after a gap. The list takes about 12,000 a day,
#: most of them a tool opening or closing, so this is several hours of it - far
#: longer than any restart - and well inside what the program queues for one
#: connection before it drops it (``QUEUE_LIMIT`` in one/protocol.py).
REPLAY_MAX = 5_000

#: How often the newest number is written down for entries nothing acts on.
#: An entry something acts on is written down at once (`open`, `close`).
SAVE_EVERY = 2.0


class Heard:
    """The newest entry heard, and the entries whose reports have not finished.

    ``path`` None keeps it in memory only, which still mends a dropped
    connection within one process.
    """

    def __init__(self, path: str | None) -> None:
        self.path = path
        self._lock = threading.Lock()
        #: The newest entry number heard, or None before anything was.
        self.n: int | None = None
        #: Entries acted on by this process whose work is not finished.
        self._open: set[int] = set()
        #: Entries a process before this one opened and never closed: each is
        #: read once more, by this process, and then forgotten either way.
        self.unfinished: set[int] = set()
        self._saved_at = 0.0
        self._dirty = False
        self._load()

    # -- reading and writing it down ---------------------------------------------

    def _load(self) -> None:
        if not self.path:
            return
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
            self.n = int(data["n"]) if data.get("n") is not None else None
            self.unfinished = {int(x) for x in data.get("open") or []}
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError, KeyError):
            log.warning("could not read %s; hearing the one program from now", self.path)
            self.n, self.unfinished = None, set()

    def _save(self) -> None:
        if not self.path:
            return
        with self._lock:
            data = {"n": self.n, "open": sorted(self._open | self.unfinished),
                    "at": time.time()}
            self._saved_at, self._dirty = time.monotonic(), False
        tmp = f"{self.path}.{os.getpid()}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            os.replace(tmp, self.path)
        except OSError:
            log.exception("could not write down which entries of the one program were heard")

    # -- the connection ----------------------------------------------------------

    def since(self, newest: int) -> int:
        """Where a connection should start reading, given the newest entry at its hello.

        From the last entry heard, or from the oldest one a process before this
        cut off, whichever is earlier; never more than `REPLAY_MAX` back, and
        from ``newest`` when nothing was ever heard or the program's list is
        younger than what was (it started over).
        """
        with self._lock:
            if self.n is None or self.n > newest:
                if self.n is not None:
                    log.warning("the one program's list is at %d, behind the %d heard; "
                                "hearing it from now", newest, self.n)
                self.n, self.unfinished = newest, set()
                fresh_start = True
            else:
                fresh_start = False
        if fresh_start:
            # Written down at once, so a restart before anything is heard still
            # reads on from here rather than from its own "now".
            self._save()
            return newest
        with self._lock:
            start = min([self.n, *[u - 1 for u in self.unfinished]])
            floor = max(0, newest - REPLAY_MAX)
            if start < floor:
                log.warning("Rouh missed %d entries of the one program; reading the last %d",
                            newest - start, REPLAY_MAX)
                self.unfinished = {u for u in self.unfinished if u > floor}
                start = floor
            if start < newest:
                log.info("reading the one program's list again from entry %d (it is at %d)",
                         start, newest)
            return start

    def fresh(self, entry: dict[str, Any]) -> bool:
        """Whether this entry is news: newer than any heard, or one a restart cut off."""
        try:
            n = int(entry.get("n") or 0)
        except (TypeError, ValueError):
            return True
        if not n:
            return True
        with self._lock:
            if n in self.unfinished:
                self.unfinished.discard(n)
                return True
            return self.n is None or n > self.n

    def saw(self, entry: dict[str, Any]) -> None:
        """This entry has been handed on. Written down at most every `SAVE_EVERY` seconds."""
        try:
            n = int(entry.get("n") or 0)
        except (TypeError, ValueError):
            return
        with self._lock:
            if n and (self.n is None or n > self.n):
                self.n, self._dirty = n, True
            due = self._dirty and time.monotonic() - self._saved_at >= SAVE_EVERY
        if due:
            self._save()

    # -- the work an entry starts ------------------------------------------------

    def open(self, entry: dict[str, Any]) -> int:
        """Something is acting on this entry: kept on disk until it `close`s."""
        try:
            n = int(entry.get("n") or 0)
        except (TypeError, ValueError):
            return 0
        if not n:
            return 0
        with self._lock:
            self._open.add(n)
            if self.n is None or n > self.n:
                self.n = n
        self._save()
        return n

    def close(self, n: int) -> None:
        if not n:
            return
        with self._lock:
            self._open.discard(n)
        self._save()


_HEARD: Heard | None = None


def heard() -> Heard:
    """This process's record, in the data directory."""
    global _HEARD
    if _HEARD is None:
        from .config import config

        path = None
        try:
            os.makedirs(config.data_dir, exist_ok=True)
            path = os.path.join(config.data_dir, "one-heard.json")
        except OSError:
            log.exception("no data directory to keep what the one program said in")
        _HEARD = Heard(path)
    return _HEARD
