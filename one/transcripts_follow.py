"""One run's transcript, followed as the agent writes it, for everybody reading it.

:class:`Follower` runs ``asuser.py transcript --follow`` as the run's user, feeds every line
to a :class:`one.transcripts_reading.Reading`, and pushes what changed to whoever watches.
It starts again by itself when the reader stops, and lingers a while after the last one has
gone. ``one/transcripts.py`` owns the followers, one for each run, and says why.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from typing import TYPE_CHECKING, Any

from .transcripts_lines import sent
from .transcripts_reading import Reading

if TYPE_CHECKING:  # pragma: no cover
    from .transcripts import Transcripts

#: The transcripts' own log, whichever of their files a line is written from.
log = logging.getLogger("one.transcripts")

#: How long a follower is kept once nobody is reading it.
LINGER = 60.0
#: A single record longer than this is passed over rather than parsed.
LINE_MAX = 48 * 1024 * 1024
#: How long to wait before reading again after the reader stopped by itself.
AGAIN_AFTER = (1.0, 3.0, 10.0, 30.0)


def sealed_args(run: dict[str, Any] | None) -> list[str]:
    """For a run handed boxes, while they are in its folder: the folder, so ``asuser.py
    transcript`` takes what they hold out of every line it reads (``sealed.py``). Once they
    are shredded the transcript on disk has been scrubbed of them already."""
    if not run or not run.get("boxes") or run.get("boxes_shredded") or not run.get("cwd"):
        return []
    return ["--secrets", f"{run['cwd']}/.secrets"]


class Follower:
    """One run's transcript, read as it grows, for everybody reading it."""

    def __init__(self, owner: "Transcripts", run_id: str, path: str, user: str) -> None:
        self.owner = owner
        self.run_id = run_id
        self.path = path
        self.user = user
        self.reading = Reading()
        self.watchers: set[Any] = set()
        self.ready = asyncio.Event()
        #: Why it cannot be read, in words, when it cannot.
        self.why = ""
        #: Where the reader has got to in the file, which is where it starts again.
        self._offset = 0
        self._proc: asyncio.subprocess.Process | None = None
        self._stopping = False
        self._linger: asyncio.TimerHandle | None = None
        self.task = asyncio.create_task(self._run(), name=f"transcript-{run_id}")

    def push(self, message: dict[str, Any]) -> None:
        for client in list(self.watchers):
            client.push(message)

    async def _run(self) -> None:
        attempt = 0
        while not self._stopping:
            started = asyncio.get_running_loop().time()
            with contextlib.suppress(asyncio.CancelledError):
                await self._read()
            if self._stopping or self.why:
                break
            # It stopped by itself: its own time ran out, or it could not be
            # started. Read again, from where it had got to, a little later.
            if asyncio.get_running_loop().time() - started > 60:
                attempt = 0
            await asyncio.sleep(AGAIN_AFTER[min(attempt, len(AGAIN_AFTER) - 1)])
            attempt += 1
        self.ready.set()

    async def _read(self) -> None:
        docs = self.owner.p.documents
        argv = docs.asuser_argv("transcript", "--path", self.path, "--from", str(self._offset),
                                "--follow", *sealed_args(self.owner.p.views.runs.get(self.run_id)),
                                user=self.user)
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL)
        except OSError as exc:
            log.warning("could not read the transcript of %s: %s", self.run_id, exc)
            return
        self._proc = proc
        buffer = bytearray()
        skipping = False
        try:
            assert proc.stdout is not None
            while True:
                chunk = await proc.stdout.read(1 << 16)
                if not chunk:
                    break
                buffer += chunk
                changed: dict[str, dict[str, Any]] = {}
                marked = False
                while True:
                    cut = buffer.find(b"\n")
                    if cut < 0:
                        if len(buffer) > LINE_MAX:
                            buffer.clear()
                            skipping = True
                        break
                    line = bytes(buffer[:cut])
                    del buffer[:cut + 1]
                    if skipping:
                        skipping = False
                        continue
                    if line.startswith(b"#"):
                        marked |= self._mark(line.decode("utf-8", "replace"))
                        continue
                    try:
                        record = json.loads(line)
                    except ValueError:
                        continue
                    for item in self.reading.feed(record):
                        changed[item["id"]] = item
                if changed and self.ready.is_set():
                    self.push({"t": "transcript", "run": self.run_id,
                               "items": [sent(i) for i in changed.values()]})
                if marked and not self.ready.is_set():
                    self.ready.set()
                if self.why:
                    self.push({"t": "transcript", "run": self.run_id, "items": [],
                               "why": self.why})
                    break
        finally:
            self._proc = None
            with contextlib.suppress(ProcessLookupError, OSError):
                if proc.stdin:
                    proc.stdin.close()
            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.terminate()
                with contextlib.suppress(asyncio.TimeoutError, ProcessLookupError):
                    await asyncio.wait_for(proc.wait(), 5)

    def _mark(self, line: str) -> bool:
        """One of the reader's own lines. True when it has caught up."""
        word, _, rest = line[1:].partition(" ")
        if word == "at":
            with contextlib.suppress(ValueError):
                self._offset = int(rest)
            return True
        if word == "reset":
            # The file was cut back, so it is read again from the start.
            self.reading = Reading()
            self._offset = 0
            if self.ready.is_set():
                self.push({"t": "transcript", "run": self.run_id, "reset": True, "items": []})
            return False
        if word == "refused":
            self.why = rest or "that is not a transcript the program may read"
            return True
        return False

    def linger(self) -> None:
        """Nobody is reading it now: stop in a minute, unless somebody comes back."""
        self.cancel_linger()
        self._linger = asyncio.get_running_loop().call_later(
            LINGER, lambda: None if self.watchers else self.owner.drop(self))

    def cancel_linger(self) -> None:
        if self._linger is not None:
            self._linger.cancel()
            self._linger = None

    async def stop(self) -> None:
        self._stopping = True
        self.cancel_linger()
        proc = self._proc
        if proc is not None:
            with contextlib.suppress(ProcessLookupError, OSError):
                if proc.stdin:
                    proc.stdin.close()
            with contextlib.suppress(ProcessLookupError):
                proc.terminate()
        self.task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await self.task
