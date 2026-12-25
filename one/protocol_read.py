"""What a client may look at: the messages that read and change nothing.

The runs and one run, a run's transcript and tool calls, the work tree, the open
questions, the processes this service holds, the list's tail, the paired devices
and the spaces; and what of a run or a device is sent out at all.

:class:`Reads` is one part of :class:`one.protocol.Client`, which owns the
connection, checks every message against the rules before a handler here is
looked up, and keeps the subscriptions (``subs``, ``tail_run``) these handlers
add to.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from collections import deque
from typing import Any

from . import codex_usage

#: The protocol's own log, whichever of its files a line is written from.
log = logging.getLogger("one.protocol")

#: Fields of a run that are not sent in a list of runs, to keep it small.
_LIST_SKIP = ("brief",)


def public_run(run: dict[str, Any], *, full: bool = False,
               terminal: bool | None = None) -> dict[str, Any]:
    out = dict(run)
    # Whether the run's terminal session is open this instant, asked of the
    # system rather than guessed from the run's state: "finished its turn" and
    # "its terminal has gone" are not the same thing, and both read as done.
    if terminal is not None:
        out["terminal"] = bool(terminal)
    if not full:
        for name in _LIST_SKIP:
            out.pop(name, None)
        out["files"] = list(out.get("files") or [])[:20]
    return out


def public_device(dev: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in dev.items() if k != "token_hash"}


class Reads:
    """The reading half of a client's messages, by the name each is sent under."""

    async def _do_runs(self, m):
        if m.get("watch"):
            self.subs.add("runs")
        runs = self.p.views.run_list(limit=int(m.get("limit") or 100),
                                     open_only=bool(m.get("open")))
        return {"runs": [self._run(r) for r in runs]}

    async def _do_run(self, m):
        """One run: what it is now, its last ``entries`` entries (300 when not said) and its screen.

        ``entries`` 0 is the run alone: nothing of the list or of the Codex sessions is read. The
        list is read in a thread, from the day the run was asked for, because the program answers
        nobody while its loop is busy. Until 25 December 2026 0 was taken for 300 and the whole
        list was parsed on the loop for every question about a run, so on a busy evening Rouh gave
        up waiting and a finished run's report was lost (run 9a705ef9).
        """
        run_id = self._run_id(m)
        wanted = 300 if m.get("entries") is None else max(0, int(m["entries"]))
        entries = await asyncio.to_thread(self._last_entries, run_id, wanted) if wanted else []
        terminal = self.p.terminals.get(run_id)
        # A screen only once the terminal is connected: `one claude` attaches
        # as soon as it sees one, and on 14 September it saw an empty screen
        # a moment before the connection, and the attach was refused.
        live = terminal is not None and terminal.connected
        run = self.p.views.runs[run_id]
        return {"run": self._run(run, full=True), "entries": entries,
                "screen": terminal.screen_text() if live else None,
                # Faint in its box: the agent's own suggested next prompt, which
                # nobody typed, and never a message left unsent (`terminals.Cell`).
                "suggested": terminal.suggestion() if live else "",
                "codex": await self._codex_inside(run) if wanted else None}

    def _last_entries(self, run_id: str, wanted: int) -> list[dict[str, Any]]:
        """A run's last ``wanted`` entries, oldest first. Called in a thread."""
        asked = str(self.p.views.runs[run_id].get("requested_at") or "")[:10]
        return list(deque(self.p.list.read(run=run_id, from_day=asked), maxlen=wanted))

    async def _codex_inside(self, run: dict[str, Any]) -> dict[str, Any] | None:
        """The Codex sessions that worked in this run's folder, counted (`one/codex_usage.py`).

        Read off the run user's own ``~/.codex/sessions``, so a run of Claude Code that
        called ``codex exec`` shows what it spent of the ChatGPT plan, and the plan's
        five-hour and weekly windows. Nothing when there were none, or they cannot be read.
        """
        folder = codex_usage.run_folder(run)
        if not folder:
            return None
        # The home the run's agent was given (`agent_environment`), which is its user's.
        home = os.environ.get("ONE_ASUSER_HOME") or ""
        if not home:
            try:
                home = self.p.runs._home(run)
            except Exception:  # noqa: BLE001 - a space gone since is the program's own home
                home = ""
        try:
            return await asyncio.to_thread(codex_usage.for_run, folder, home=home,
                                           since=codex_usage.requested_epoch(run))
        except Exception:  # noqa: BLE001 - the run's page is drawn whether or not this is
            log.warning("the Codex sessions of run %s could not be read", run.get("id"),
                        exc_info=True)
            return None

    async def _do_transcript(self, m):
        """A run's transcript as a conversation, for the Read tab.

        With ``watch`` every change after it is pushed as it happens, until the
        same message comes with ``watch`` false or the connection closes. With
        ``item`` it is that one item whole, which items are not when sent
        (``cut`` names what was cut from one).
        """
        run_id = self._run_id(m)
        if m.get("item"):
            return self.p.transcripts.whole(run_id, str(m["item"]))
        if m.get("watch") is False:
            self.p.transcripts.leave(self, run_id)
            return {}
        return await self.p.transcripts.read(self, run_id, watch=bool(m.get("watch")))

    async def _do_calls(self, m):
        """Every tool call a run and its sub-agents made, whole (`Transcripts.calls`)."""
        return await self.p.transcripts.calls(self._run_id(m))

    async def _do_tree(self, m):
        if m.get("watch"):
            self.subs.add("tree")
        return {"tree": self.p.tree(), "now": time.time()}

    async def _do_questions(self, m):
        if m.get("watch"):
            self.subs.add("questions")
        return {"questions": self.p.views.open_questions()}

    async def _do_processes(self, message: dict[str, Any]) -> dict[str, Any]:
        """What this service is holding, process by process.

        Read only, and read fresh: it walks /proc, so it is asked for rather
        than pushed, and it is never part of the tree a screen subscribes to.
        A machine with no cgroups answers with what it can and says the rest is
        empty, which is what a laptop does.
        """
        limit = int(message.get("limit") or 40)
        return await asyncio.to_thread(self.p.scheduler.reaper.picture,
                                       limit=max(1, min(limit, 200)))

    async def _do_tail(self, m):
        self.tail_run = str(m["run"]) if m.get("run") else None
        since = int(m.get("since") if m.get("since") is not None else max(0, self.p.list.last_n - 100))
        for entry in self.p.list.read(since=since, run=self.tail_run):
            self.push({"t": "entry", "entry": entry})
        self.subs.add("tail")
        return {"n": self.p.list.last_n}

    async def _do_devices(self, m):
        return {"devices": [public_device(d) for d in self.p.views.devices.values()]}

    async def _do_spaces(self, m):
        return {"spaces": self.p.documents.spaces(), "folders": self.p.settings.folders_dir}
