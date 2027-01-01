"""A run's own transcript, read as a conversation: the Read tab.

On a phone a run's terminal is a poor thing to read. Claude Code draws on the
terminal's full screen, so a swipe over it travels to the server as scroll
reports, Claude Code draws its whole screen again a line further on, and the
picture comes back: it lags behind the finger, moves a line at a time and runs
on past where the finger stopped (card 723, 24 September 2026). And a long
answer set in a terminal 40 columns wide is cramped however well it scrolls.

Claude Code already writes everything a run says to a file of its own, the
transcript its hooks name (``agent.session``), one JSON record per line. This
reads that file and turns it into what a person reads: what was asked, what the
run answered, and each tool call as one line with what it was for, which the
page opens on a tap. The page scrolls it as an ordinary page scrolls, on the
phone itself.

**The file is the run's user's.** Claude Code writes it in that user's home,
readable by that user alone, and the program is another user. So it is read
through ``asuser.py transcript``, which the sudo rule already lets the program
run as that user, and which refuses any path that is not an agent's own
transcript. With ``--follow`` it stays, and hands on every line the agent adds
as it adds it, which is what makes the Read tab live.

**One follower per run, however many read it.** A follower starts when the
first connection asks to read a run and lingers a minute after the last one
stops, so flicking between Read and Terminal, or reloading, does not read the
whole file again each time. Whoever asks gets everything read so far at once,
and from then on only what changed: a new item, or a tool call whose result
has arrived.

Codex writes a transcript too, in its own shape, and the same reader takes it.

Nothing here is ever written to the list: the transcript is the agent's own
record, and it is read, never kept a second time.

This file is every run somebody is reading and who is reading it
(:class:`Transcripts`). One run's file followed as it grows is in
``transcripts_follow.py``, a record made into what a person reads in
``transcripts_reading.py``, a tool call's line and what is cut for sending in
``transcripts_lines.py``, and Codex's own shapes in ``transcripts_codex.py``.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import re
from typing import TYPE_CHECKING, Any

from .transcripts_follow import Follower, sealed_args
from .transcripts_reading import _calls_of

if TYPE_CHECKING:  # pragma: no cover
    from .program import Program

#: How long a first read may take before the page is answered with what there is.
FIRST_READ = 20.0

#: A sub-agent's id in what its call handed back (``agentId``).
_AGENT_ID = re.compile(r"agentId\W{1,4}([a-z0-9]{6,40})")


class Transcripts:
    """Every run somebody is reading, and who is reading it."""

    def __init__(self, program: "Program") -> None:
        self.p = program
        self.followers: dict[str, Follower] = {}
        #: Connections that asked to read a run before it had a transcript.
        self.waiting: dict[str, set[Any]] = {}

    def _user_for(self, run: dict[str, Any]) -> str:
        return self.p.settings.space(run.get("space")).user

    def _follower(self, run: dict[str, Any]) -> Follower:
        f = self.followers.get(run["id"])
        if f is not None and f.path != run["transcript"]:
            self.drop(f)
            f = None
        if f is None:
            f = Follower(self, run["id"], str(run["transcript"]), self._user_for(run))
            self.followers[run["id"]] = f
        f.cancel_linger()
        return f

    async def read(self, client: Any, run_id: str, *, watch: bool) -> dict[str, Any]:
        """Everything read of a run's transcript so far, and, with ``watch``,
        every change after it pushed to ``client``."""
        run = self.p.views.runs[run_id]
        if run.get("kind") != "agent":
            return {"items": [], "found": False,
                    "why": "A shell keeps no transcript: its terminal is the whole of it."}
        if not run.get("transcript"):
            if watch:
                self.waiting.setdefault(run_id, set()).add(client)
            return {"items": [], "found": False, "waiting": True,
                    "why": "Its transcript appears here once it has started."}
        f = self._follower(run)
        if watch:
            f.watchers.add(client)
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(asyncio.shield(f.ready.wait()), FIRST_READ)
        if not watch and not f.watchers:
            f.linger()
        if f.why:
            return {"items": [], "found": False, "why": f.why}
        return {"items": f.reading.snapshot(), "found": True}

    def whole(self, run_id: str, item_id: str) -> dict[str, Any]:
        """One item of a run being read, with nothing cut from it: what the
        page's Show all asks for."""
        f = self.followers.get(run_id)
        item = f.reading.whole(item_id) if f is not None else None
        if item is None:
            raise ValueError("that part of its transcript is not being read now; open Read again")
        return {"item": item}

    def leave(self, client: Any, run_id: str) -> None:
        """``client`` has stopped reading this run."""
        waiting = self.waiting.get(run_id)
        if waiting is not None:
            waiting.discard(client)
            if not waiting:
                self.waiting.pop(run_id, None)
        f = self.followers.get(run_id)
        if f is not None and client in f.watchers:
            f.watchers.discard(client)
            if not f.watchers:
                f.linger()

    def forget(self, client: Any) -> None:
        """A connection has closed: it reads nothing any more."""
        for run_id in list(self.waiting):
            self.leave(client, run_id)
        for run_id, f in list(self.followers.items()):
            if client in f.watchers:
                self.leave(client, run_id)

    def hear(self, entry: dict[str, Any]) -> None:
        """A run that somebody is waiting to read has told the program where its
        transcript is: start reading it, and send them what there is."""
        if entry.get("kind") != "agent.session":
            return
        run_id = entry.get("run") or ""
        run = self.p.views.runs.get(run_id)
        if run is None or not run.get("transcript"):
            return
        waiting = self.waiting.pop(run_id, set())
        f = self.followers.get(run_id)
        if not waiting and (f is None or f.path == run["transcript"]):
            return
        watchers = set(waiting) | (set(f.watchers) if f is not None else set())
        f = self._follower(run)
        f.watchers |= watchers
        asyncio.get_running_loop().create_task(self._send_first(f))

    async def calls(self, run_id: str) -> dict[str, Any]:
        """Every tool call a run made, and every call its sub-agents made, whole.

        What a reader of a run uses to see whether what it did stayed in the
        workspace or reached somebody (card 1307, 6 October 2026). The Read tab's own
        reading leaves a sub-agent's calls out - they are in files of their
        own, `<transcript>/subagents/agent-<id>.jsonl`, named by the agent id
        in the call's result - so they are read here as well, through the same
        ``asuser.py transcript``, which reads only an agent's own transcript.

        Each call is ``name``, ``line`` and ``detail`` exactly as the Read tab
        has them, never cut, and ``agent``, the sub-agent's id or "". What a
        file write put in the file is left out: the path says where it went.
        ``found`` is False, with ``why``, when the run's transcript could not
        be read; ``unread`` names each sub-agent whose own could not.
        """
        run = self.p.views.runs[run_id]
        if run.get("kind") != "agent":
            return {"found": False, "calls": [], "why": "a shell keeps no transcript"}
        path = str(run.get("transcript") or "")
        if not path:
            return {"found": False, "calls": [], "why": "it never said where its transcript is"}
        user = self._user_for(run)
        records, why = await self._whole(path, user, sealed_args(run))
        if why:
            return {"found": False, "calls": [], "why": why}
        calls = _calls_of(records, "")
        agents = list(dict.fromkeys(_AGENT_ID.findall(
            "\n".join(json.dumps(r.get("toolUseResult") or "") for r in records
                      if isinstance(r, dict) and r.get("toolUseResult")))))
        unread = []
        base = path[:-len(".jsonl")] if path.endswith(".jsonl") else path
        for agent in agents:
            inner, why = await self._whole(f"{base}/subagents/agent-{agent}.jsonl", user,
                                           sealed_args(run))
            if why:
                unread.append(agent)
                continue
            calls += _calls_of([{k: v for k, v in r.items() if k != "isSidechain"}
                                for r in inner if isinstance(r, dict)], agent)
        return {"found": True, "calls": calls, "agents": agents, "unread": unread}

    async def whole_records(self, run: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        """A run's own transcript as it is now, read once, or why it could not be read.

        For the program's own questions of it, such as whether the turn the
        run is idle after was cut off by an API error (`Runs._cut_off`).
        """
        if not run.get("transcript"):
            return [], "it has no transcript yet"
        return await self._whole(str(run["transcript"]), self._user_for(run), sealed_args(run))

    async def _whole(self, path: str, user: str,
                     sealed: list[str] = ()) -> tuple[list[dict[str, Any]], str]:
        """A transcript's records as they are now, read once, or why it could not be read."""
        argv = self.p.documents.asuser_argv("transcript", "--path", path, "--from", "0",
                                            *sealed, user=user)
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL)
            out, _ = await asyncio.wait_for(proc.communicate(), 60)
        except (OSError, asyncio.TimeoutError) as exc:
            return [], f"its transcript could not be read ({exc or type(exc).__name__})"
        records: list[dict[str, Any]] = []
        for line in out.splitlines():
            if line.startswith(b"#refused"):
                return [], line[1:].decode("utf-8", "replace")
            if line.startswith(b"#"):
                continue
            with contextlib.suppress(ValueError):
                record = json.loads(line)
                if isinstance(record, dict):
                    records.append(record)
        if not records:
            return [], "its transcript is empty or gone"
        return records, ""

    async def _send_first(self, f: Follower) -> None:
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(asyncio.shield(f.ready.wait()), FIRST_READ)
        f.push({"t": "transcript", "run": f.run_id, "reset": True,
                "items": f.reading.snapshot(), "why": f.why or None})

    def drop(self, f: Follower) -> None:
        if self.followers.get(f.run_id) is f:
            del self.followers[f.run_id]
        asyncio.get_running_loop().create_task(f.stop())

    async def close(self) -> None:
        followers = list(self.followers.values())
        self.followers.clear()
        self.waiting.clear()
        for f in followers:
            await f.stop()
