"""How a job's status moves: what a hook means for it, and what tmux says became of it.

`_status_for_event` is the one answer to what a callback changes, and the kinds of hook are named above it.
`StateChanges` is one of the parts `CrewManager` (`rouh/crew.py`) is made of: `handle_event` takes one callback from a
worker's hook, `reconcile` compares the record with tmux and marks what died, both change a status in `_set_status`, and
`_notify` tells whoever asked to hear.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from typing import Any, Mapping

from . import clock
from .crew_model import STATUSES, TERMINAL_STATUSES, Crewmate

LOG = logging.getLogger("rouh.crew")


# --------------------------------------------------------------------------------------
# Event mapping
# --------------------------------------------------------------------------------------

_KIND_ALIASES = {
    "stop": "stop",
    "notification": "notification",
    "sessionend": "session_end",
    "session_end": "session_end",
    "sessionstart": "session_start",
    "session_start": "session_start",
    "subagentstop": "subagent_stop",
    "subagent_stop": "subagent_stop",
    "subagentstart": "subagent_start",
    "subagent_start": "subagent_start",
    "pretooluse": "pre_tool_use",
    "pre_tool_use": "pre_tool_use",
    "posttooluse": "post_tool_use",
    "post_tool_use": "post_tool_use",
    "stopfailure": "failed",
    "failed": "failed",
    "error": "failed",
    "started": "started",
    "running": "started",
}


def _normalise_kind(raw: str) -> str:
    return _KIND_ALIASES.get(raw.strip().lower(), raw.strip().lower() or "unknown")


#: The hooks that describe what a worker is doing rather than what became of it.
#: They arrive several a second from a busy worker and change its status only
#: once: the first tool call of a job still "starting" moves it to "running".
TELEMETRY_KINDS = frozenset({
    "pre_tool_use", "post_tool_use", "subagent_start", "subagent_stop",
})

#: The telemetry hooks that are a tool call opening or closing, the ones that
#: show a job has begun.
TOOL_KINDS = frozenset({"pre_tool_use", "post_tool_use"})

#: Everything the work tree is built from. The three lifecycle hooks are in here
#: as well because they close nodes: a stop ends every tool call under it.
TREE_KINDS = TELEMETRY_KINDS | {"stop", "session_end", "notification"}


def normalise_kind(raw: str) -> str:
    """The one spelling of an event name. ``PreToolUse`` and ``pre_tool_use`` agree.

    Public because the web layer has to know whether an incoming hook is
    telemetry before it decides how much work to do about it.
    """
    return _normalise_kind(raw)


def is_late_news(kind: str, status: str, payload: Mapping[str, Any] | None = None) -> bool:
    """True for news about a job that has ended which changes nothing about it.

    Claude Code goes on sending hooks after a job ends: "waiting for your input"
    about a minute after it finishes, SessionEnd about a second after it is
    stopped. handle_event leaves such a job's row alone. Public because the web
    layer must leave open pages alone too: telling them read the ended job's
    screen and sent its last line as the job's line.
    """
    return status in TERMINAL_STATUSES and _status_for_event(kind, status, payload) is None


def _is_idle_notification(payload: Mapping[str, Any] | None) -> bool:
    """What a notification says when nobody is actually needed.

    Claude Code fires its notification hook for two unrelated things, and
    reading them as one thing is what put finished jobs under "needs you" for
    ever. A permission prompt genuinely blocks: the worker cannot continue
    until somebody answers. Going idle at the prompt does not block anything -
    it is what every worker does about a minute after it finishes.

    One definition, in `rouh/tree.py`, because the work tree has to tell the
    two apart as well: a worker that is only idle must not be drawn red and
    dashed with NEEDS YOU against it either.
    """
    from .tree import is_idle_notification

    return is_idle_notification(payload)


def _status_for_event(kind: str, current: str,
                      payload: Mapping[str, Any] | None = None) -> str | None:
    """What a callback means for the record. None means "log it, change nothing"."""
    if kind == "stop":
        # Claude Code finished a turn. It is still alive and can be sent more work.
        return "done"
    if kind == "notification":
        if _is_idle_notification(payload):
            # It is sitting at its prompt with nothing to do. If it already said
            # it had finished, it has finished - do not un-finish it. If it never
            # did, then it is idle without having reported anything, and that is
            # worth a person looking at.
            return None if current in TERMINAL_STATUSES else "waiting"
        # A permission prompt. It cannot go on until somebody answers.
        return "waiting"
    if kind == "failed":
        return "failed"
    if kind == "started":
        return "running"
    if kind in TOOL_KINDS:
        # A tool call opening or closing is the first sure sign a job has begun,
        # so it moves a job that is still "starting", and nothing else. A job
        # "waiting" still needs its person: a tool run side by side can report
        # finishing after another stopped to ask. And news about an ended job
        # never touches it: a sub-agent can go on calling tools after the Stop.
        return "running" if current == "starting" else None
    if kind == "session_end":
        # If it already reported finishing, that verdict stands. Otherwise the session
        # ended without ever telling us how it went, which is exactly "lost".
        return None if current in TERMINAL_STATUSES else "lost"
    return None


#: Why Claude Code says a session ended (the `reason` of its SessionEnd hook),
#: as the reason a job that never said it had finished died of.
_SESSION_ENDED = {
    "clear": "its conversation was cleared before it said it had finished",
    "logout": "Claude Code was logged out before it said it had finished",
    "prompt_input_exit": "somebody typed exit at its prompt before it said it had finished",
    "other": "its terminal was closed before it said it had finished",
}


def _session_ended(payload: Mapping[str, Any]) -> str:
    """The words for a SessionEnd that came before any Stop, or "" for none."""
    if _normalise_kind(str(payload.get("kind") or payload.get("hook_event_name") or "")) \
            != "session_end":
        return ""
    reason = str(payload.get("reason") or "").strip()
    return _SESSION_ENDED.get(reason, f"Claude Code ended its session ({reason})"
                              if reason else "Claude Code ended its session")


class StateChanges:
    """A job moved along by its hooks, or corrected against tmux."""

    async def reconcile(self) -> list[Crewmate]:
        """Compare the record against tmux and correct it. Returns what changed."""
        live = await self.tmux.list_windows(None)
        by_name = {(w["session"], w["window_name"]): w for w in live}

        changed: list[Crewmate] = []
        for mate in self._select_all():
            if not mate.alive:
                continue
            window = by_name.get((mate.session, mate.window_name))
            if window is None:
                self._set_status(mate, "lost", reason="tmux window is gone")
                self._log_event(mate.id, "reconciled", "lost",
                                {"reason": "window not found", "window": mate.window_name})
                changed.append(mate)
                # Told like any other change, so a job that vanished is reported
                # to the person, not only corrected in the record.
                await self._notify(mate, "lost", {"reason": "its window is gone"})
                continue

            # The window id restarts at @0 when the tmux server restarts, so trust the
            # name and refresh the id from what tmux reports now.
            if window["window_id"] != mate.window_id or window["pane_id"] != mate.pane_id:
                mate.window_id = window["window_id"]
                mate.pane_id = window["pane_id"]
                self._update(mate, window_id=mate.window_id, pane_id=mate.pane_id)

            if window["dead"]:
                exit_code = window["exit_code"]
                # Its last screen, in case the log never got its last words:
                # a dead window is kept precisely so this can still be read.
                screen = ""
                with contextlib.suppress(Exception):
                    screen = await self.tmux.capture(window["window_id"] or window["pane_id"], 80)
                self._set_status(mate, "lost", exit_code=exit_code, screen=screen,
                                 reason="the process exited without reporting")
                self._log_event(mate.id, "reconciled", "lost",
                                {"reason": "pane dead", "exit_code": exit_code})
                changed.append(mate)
                await self._notify(mate, "lost", {"reason": "it exited without reporting",
                                                  "exit_code": exit_code})
        return changed

    async def handle_event(self, payload: Mapping[str, Any]) -> Crewmate | None:
        """Take one callback from a crewmate's hook and move it along.

        The web layer should merge the query string with the POSTed body and pass the
        result straight in::

            @app.post("/internal/crew-event")
            async def crew_event(request: Request):
                body = await request.json()
                merged = {**dict(request.query_params), **body}
                await crew.handle_event(merged)
                return {"ok": True}

        The id is read from ``crew``, ``crew_id`` or ``id``. If the web layer passes only
        the POSTed body and drops the query string, the crewmate is still found, by
        matching Claude Code's own ``cwd`` field against the worktree it was given. So
        the callback works whether or not the query string survives the trip.

        The kind is read from ``kind`` (which this module puts in the URL) or from
        Claude Code's own ``hook_event_name``. Unknown ids are logged and dropped, never
        raised, because this runs on an HTTP endpoint and must not be turned into a 500
        by a stale worktree that still has an old settings file.
        """
        data = dict(payload or {})
        crew_id = str(data.get("crew") or data.get("crew_id") or data.get("id") or "").strip()
        raw_kind = str(
            data.get("kind") or data.get("hook_event_name") or data.get("event") or ""
        ).strip()
        kind = _normalise_kind(raw_kind)

        mate = self.get(crew_id) if crew_id else None
        if mate is None and data.get("cwd"):
            mate = self.find_by_workdir(str(data["cwd"]))
            if mate is not None:
                LOG.debug("recovered crewmate %s from cwd %s", mate.id, data["cwd"])

        if mate is None:
            LOG.warning(
                "crew event ignored: no crewmate for id=%r cwd=%r (kind=%s)",
                crew_id or None, data.get("cwd"), kind,
            )
            return None
        crew_id = mate.id

        if kind in TELEMETRY_KINDS:
            # What the worker is doing, not what became of it. These arrive a
            # few a second from a busy worker, so they go straight to the tree's
            # own table and, but for one moment, touch nothing else: no status
            # change, no entry in the event log a person reads, and no listener
            # woken. The web layer returns immediately without reading anybody's
            # screen.
            self.record_tree_event(crew_id, kind, data)
            # The one moment: the first tool call of a job still "starting".
            # No hook says a job has begun, and one launched with its prompt
            # never goes through send(), so it read "starting" from launch to
            # finish (job 78d4e65c, 13 September 2026: 151 tool hooks in thirty
            # minutes). The change goes the way every status change goes, so
            # the orb and the task list hear of it at once. A job waiting for a
            # person, or already ended, is never moved: see _status_for_event.
            new_status = _status_for_event(kind, mate.status, data)
            if new_status and new_status != mate.status:
                self._log_event(crew_id, kind, new_status, data)
                self._set_status(mate, new_status, last_event=kind)
                LOG.info("crewmate %s -> %s (%s)", crew_id, new_status, kind)
                await self._notify(mate, kind, data)
            return mate

        new_status = _status_for_event(kind, mate.status, data)
        self._log_event(crew_id, kind, new_status or mate.status, data)
        # The three lifecycle hooks shape the tree as well: a notification means
        # a person is being asked, and a stop means nothing under that worker can
        # still be running.
        if kind in TREE_KINDS:
            self.record_tree_event(crew_id, kind, data)

        if new_status and new_status != mate.status:
            self._set_status(mate, new_status, last_event=kind,
                             because=_session_ended(data) if new_status == "lost" else "")
            LOG.info("crewmate %s -> %s (%s)", crew_id, new_status, kind)
        elif new_status is None and not mate.alive:
            # Late news about a job that has already ended, which changes
            # nothing about it: Claude Code's "waiting for your input" about a
            # minute after a job finishes, and its SessionEnd about a second
            # after one is stopped. It is in the event log above and goes no
            # further. Touching the row would move `updated_at`, which the tree
            # reads as the moment the job ended: a finished job's spike came
            # back on the orb a minute later, and its card said it had taken a
            # minute longer than it did.
            pass
        else:
            self._update(mate, last_event=kind, updated_at=clock.utc_iso(timespec="seconds"))
            mate.last_event = kind

        await self._notify(mate, kind, data)
        return mate

    async def _notify(self, mate: Crewmate, kind: str, payload: Mapping[str, Any]) -> None:
        for listener in list(self._listeners):
            try:
                result = listener(mate, kind, payload)
                if asyncio.iscoroutine(result):
                    await result
            except Exception:  # pragma: no cover - a listener must not break the callback
                LOG.exception("crew listener failed for %s (%s)", mate.id, kind)

    def _set_status(self, mate: Crewmate, status: str, *, exit_code: int | None = None,
                    reason: str | None = None, last_event: str | None = None,
                    clear_finished: bool = False, screen: str = "",
                    because: str = "") -> None:
        if status not in STATUSES:
            raise ValueError(f"unknown status {status!r}")
        fields: dict[str, Any] = {"status": status, "updated_at": clock.utc_iso(timespec="seconds")}
        if status in TERMINAL_STATUSES and not clear_finished:
            fields["finished_at"] = clock.utc_iso(timespec="seconds")
        if clear_finished:
            fields["finished_at"] = None
        if status == "lost" and mate.status != "lost":
            # Why it died, read now, while its log and its record are there to
            # read, and kept on the row: every path that finds a job dead comes
            # through here, so none of them can leave a death without a reason.
            try:
                death = self.death_of(mate, exit_code=exit_code, screen=screen,
                                      because=because)
            except Exception:  # a death with no reason is still a death
                LOG.exception("could not read why %s died", mate.id)
                death = {"at_launch": False, "exit_code": exit_code, "said": "", "line": "",
                         "lived": None}
            fields["meta"] = json.dumps({**(mate.meta or {}), "death": death})
            if exit_code is None:
                exit_code = death["exit_code"]
            LOG.info("crewmate %s died: %s", mate.id, death["line"] or "without a report")
        if exit_code is not None:
            fields["exit_code"] = exit_code
        if last_event is not None:
            fields["last_event"] = last_event
        ending = status in TERMINAL_STATUSES and mate.status not in TERMINAL_STATUSES
        self._update(mate, **fields)
        if status in TERMINAL_STATUSES and (mate.meta or {}).get("boxes"):
            # Done, failed, lost or killed: the boxes it was handed go now.
            self._shred_boxes(mate)
        if reason:
            LOG.info("crewmate %s -> %s (%s)", mate.id, status, reason)
        if ending:
            # How long it ran and how it ended (`rouh/events.py`), once, as it ends.
            from . import events

            began = clock.epoch(mate.created_at, zulu=False)
            events.emit("job.finished", actor=events.started_by(mate.id, "rouh"),
                        source="server", object_type="job", object_id=mate.id, owner=True,
                        duration_ms=(time.time() - began) * 1000 if began else None,
                        props={"outcome": status, "exit_code": exit_code})
