"""Whether a job just started really started, looked at before anybody is told so.

Petar, 31 December 2026: "You shouldn't tell me something started if you haven't checked that it's
actually running." That day a chat handed a job over, was answered "starting" 0.1 s later, said "the job
is starting now", and the job died 13 seconds after that, while its checkout was being made. The answer
had said only that the request was written down.

So a start made inside a tool call (`LOOK`, set by `ToolRegistry.call`, the one door every kind of chat,
job and helper calls Rouh's tools through) is looked at (`seen_started`) until the program that runs jobs
says one of three things, for at most `MOST` seconds:

- **running**: its agent is up and at work;
- **queued**: it waits its turn, and for what;
- **failed**: `starting.start` raises `CannotStart` with the reason, so the tool answers with a failure.

A run that is still being set up at the end of that is answered as exactly that, `NOT_YET`: never as
started. A start nobody is told about in words (a button, the clock, the heartbeat's own code) is not
waited for; if it fails, `one_jobs.OneLander` says so where it reports.
"""
from __future__ import annotations

import asyncio
import contextvars
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

from .one_client import OneRefused

log = logging.getLogger("rouh.start_check")

#: Whether the start being made now is waited for: inside a call of one of Rouh's tools.
LOOK: contextvars.ContextVar[bool] = contextvars.ContextVar("rouh_look_at_start", default=False)

#: The longest a start is looked at, in seconds. Half of the workspace's jobs are at work within about
#: 8 seconds of being asked for and most of the rest within 25 (measured on 313 of them, 31 December 2026).
MOST = 25.0
#: Between two looks, in seconds.
EVERY = 0.7

RUNNING, QUEUED, STARTING, FAILED = "running", "queued", "starting", "failed"

#: The one program's own words for a run whose agent is up.
_UP = frozenset({"working", "idle", "asking", "saving", "done", "unfinished"})
_DEAD = frozenset({"failed", "lost", "refused", "reaped", "stopped"})

#: What the model is told of a run seen at work, and of one not seen at work yet.
SEEN = "Checked: it is running now. You may say it has started."
NOT_YET = ("NOT RUNNING YET. The job is on the list under this id and is still being set up. Do not say "
           "it has started or is running: say it is being set up and has not begun yet. If it does not "
           "start, this conversation is told by itself. check_tasks with its id says how it is now.")
#: What is added to a start tool's answer when the call itself broke or timed out.
UNKNOWN = ("It is NOT known whether the job started. Do not say that it did: look with check_tasks, and "
           "say plainly what you find.")


def with_unknown(tool: str, said: str) -> str:
    """The words of a call that broke, with `UNKNOWN` when it was one that starts a job."""
    from .brain_results import RUN_TOOLS

    return f"{said} {UNKNOWN}" if tool in RUN_TOOLS else said


@dataclass
class Seen:
    state: str
    why: str = ""
    behind: list[dict] = field(default_factory=list)


#: The starts being looked at now, by run: whether the tool's answer said that it failed. What the
#: listener that reports ended runs asks, so one failure is told once (`told`).
_looking: dict[str, asyncio.Future] = {}


def looking(run_id: str) -> None:
    """This start is going to be looked at. Called with nothing awaited since its id was known, so the
    news of its end can never be heard first."""
    _looking[run_id] = asyncio.get_running_loop().create_future()


def answered(run_id: str, failed: bool) -> None:
    """The look is over: ``failed`` when the tool's own answer says that the job did not start."""
    waiting = _looking.get(run_id)
    if waiting is None or waiting.done():
        return
    waiting.set_result(failed)
    if not failed:
        _looking.pop(run_id, None)
    while len(_looking) > 200:
        _looking.pop(next(iter(_looking)))


async def told(run_id: str, most: float = 3 * MOST) -> bool:
    """Whether the failure of this start is said by the answer of the tool that made it. Waits for a
    look still going, and is False when that never ends: then nobody was told."""
    waiting = _looking.get(run_id)
    if waiting is None:
        return False
    try:
        return bool(await asyncio.wait_for(asyncio.shield(waiting), most))
    except asyncio.TimeoutError:
        return False
    finally:
        _looking.pop(run_id, None)


#: An exception's own name at the start of a reason, and a step ended by a signal or that never answered.
_RAW = re.compile(r"^\s*(?:[A-Z][A-Za-z]*(?:Error|Exception)|CutOff)\s*:\s*")
_CUT = re.compile(r"said nothing \(exit -\d+\)")
_NO_COPY = re.compile(r"^could not make the run's (?:checkout|folder)[:\s]*")
_NO_ANSWER = re.compile(r"said nothing \(exit \d+\)|said something that is not JSON|took longer than \d+ seconds")


def why_words(why: str) -> str:
    """Why a run did not start, in words a person reads: no exception names, no exit codes."""
    said = " ".join(str(why or "").split())
    if not said:
        return "it did not say why"
    if _CUT.search(said):
        return "Rouh restarted for an update while the job was being set up"
    if _NO_ANSWER.search(said):
        return "it could not get its own copy of your files ready"
    said = _RAW.sub("", said) or said
    more = _NO_COPY.sub("", said)
    if more != said:
        return "it could not get its own copy of your files ready" + (f" ({more[:300]})" if more else "")
    return said[:400]


def machinery(why: str) -> bool:
    """Whether a run did not start because something of Rouh's own failed while it was set up, and went
    on failing when it was tried again (`one/run_launching.py`, ``_start_one``). Not a restart, and not
    the program's own no (``RunError``): a sign-in or a key that is missing is not a repair."""
    said = str(why or "")
    return bool(_RAW.match(said)) and not said.lstrip().startswith(("RunError", "CutOff")) and not _CUT.search(said)


def ended_why(run: dict) -> Any:
    """A run's ``ended_why`` as its row says it: in plain words when it never started."""
    why = run.get("ended_why")
    return why_words(str(why)) if why and run.get("how") == "failed-to-start" else why


def _ended_words(run: dict) -> str:
    why = str(run.get("ended_why") or "")
    if not why and run.get("launched_at"):
        return "it stopped by itself as soon as it was started"
    return why_words(why)


async def seen_started(one: Any, run_id: str, most: float = MOST) -> Seen:
    """Look at a run of the one program until it is running, queued or over, or `most` seconds pass.

    A program that does not answer is asked again: it may be restarting, and a run it had not started
    yet is started as it comes back (`one/run_launching.py`, ``_start_one``)."""
    until = time.monotonic() + most
    while True:
        run: dict = {}
        try:
            run = (await one.ask("run", run=run_id, entries=0)).get("run") or {}
        except OneRefused as exc:
            if "there is no run" in str(exc):
                return Seen(FAILED, "the program that runs jobs has no such job")
            log.info("run %s could not be looked at: %s", run_id, exc)
        except Exception as exc:  # noqa: BLE001 - asked again until the time is up
            log.info("run %s could not be looked at: %s", run_id, exc)
        state = str(run.get("state") or "")
        if state in _DEAD:
            return Seen(FAILED, _ended_words(run))
        if state in _UP:
            return Seen(RUNNING)
        if state == "queued" and run.get("queued_because"):
            return Seen(QUEUED, str(run["queued_because"]),
                        [b for b in run.get("queued_behind") or () if isinstance(b, dict)])
        if time.monotonic() + EVERY > until:
            return Seen(STARTING)
        await asyncio.sleep(EVERY)


async def seen_again(one: Any, run_id: str, before: dict, most: float = MOST) -> Seen:
    """A run that had ended and was carried on by a message, looked at until it is at work again.

    ``before`` is the run as it was before the message: its old end is not the news, a newer one is."""
    until = time.monotonic() + most
    while True:
        run: dict = {}
        try:
            run = (await one.ask("run", run=run_id, entries=0)).get("run") or {}
        except Exception as exc:  # noqa: BLE001 - asked again until the time is up
            log.info("run %s could not be looked at: %s", run_id, exc)
        state = str(run.get("state") or "")
        if state in _DEAD and run.get("ended_at") != before.get("ended_at"):
            return Seen(FAILED, _ended_words(run))
        if state in _UP and run.get("launched_at") != before.get("launched_at"):
            return Seen(RUNNING)
        if time.monotonic() + EVERY > until:
            return Seen(STARTING)
        await asyncio.sleep(EVERY)


async def find_asked(one: Any, title: str, since: float) -> str | None:
    """The run of Rouh's the program wrote down under this title since `since` (epoch seconds), "" when
    it has none, or None when the program does not answer. For a request whose answer never came."""
    from datetime import datetime

    try:
        rows = (await one.ask("runs", limit=60)).get("runs") or []
    except Exception:  # noqa: BLE001 - not there yet
        return None
    for run in rows:
        try:
            at = datetime.fromisoformat(str(run.get("requested_at") or "").replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        if (at >= since - 1 and str(run.get("title") or "") == title[:120]
                and run.get("by") in (None, getattr(one, "device_id", None))):
            return str(run.get("id") or "")
    return ""
