"""Waiting on a turn's work, and stopping it: a model's stream or a round of tools against the Stop press.

A turn waits for two things, the reply being streamed and the tools it asked for, and the person may
press Stop during either. `first_of` waits for the work or the Stop, whichever comes first,
`_quiet_guard` gives up on a model that says nothing at all, and `let_it_finish` lets the tools of a
stopped turn run on. The loops that use them are Anthropic's (`rouh/brain.py`), OpenAI's
(`rouh/luna.py`) and Google's and xAI's (`rouh/compat.py`).
"""
from __future__ import annotations

import asyncio
import contextlib
import logging

from . import retrying

log = logging.getLogger("rouh.brain")


class Stopped(Exception):
    """The person pressed Stop while this was being waited on."""


def is_stopped(stop: asyncio.Event | None) -> bool:
    return stop is not None and stop.is_set()


async def first_of(work: asyncio.Future, stop: asyncio.Event | None):
    """Wait for `work`, unless the person stops the turn first.

    Raises :class:`Stopped` in that case, with `work` left exactly as it was:
    what happens to it next is the caller's decision, and it is not the same
    decision for a model stream as it is for a round of tool calls.

    When both land together the work wins. It is finished, its result is real,
    and the stop is seen a moment later at the top of the loop instead.

    The `except` below is not tidiness, it is the whole of what makes this safe
    to put in the middle of a turn. A turn can still be cancelled outright from
    outside - barge-in, or switching to another chat while an answer is
    arriving - and `await something` passes that cancellation on to whatever is
    being awaited, while `asyncio.wait` deliberately does not. Without this the
    stream carried on reading and carried on emitting into a page that had
    moved on: pressing New chat while an answer was streaming put the last chat's
    answer into the new chat, drawn over the empty column. Found by
    a browser driven live, which does exactly that.
    """
    if stop is None:
        return await work
    waiting = asyncio.ensure_future(stop.wait())
    try:
        done, _ = await asyncio.wait({work, waiting}, return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:
        # Awaited rather than only cancelled: whoever cancelled this turn is
        # waiting for it to be over, and it is not over while something is
        # still streaming words at the browser.
        work.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await work
        raise
    finally:
        waiting.cancel()
    if work in done:
        return work.result()
    raise Stopped()


async def _quiet_guard(reading: asyncio.Future, said, *, company: str = "",
                       tick: float = 2.0):
    """`reading`, one request of the answer, watched for a model that says nothing at all.

    Nothing on the wire for `retrying.QUIET_NOTICE` seconds, not even a ping, and the label in
    place of the dots says so (`turntrace.Trace.quiet`); for `retrying.QUIET_GIVE_UP` seconds,
    while `said()` is still false, and the request is closed and `retrying.Quiet` raised, which
    the turn's retries take from there. Cancelled, it cancels the request with it.
    """
    from . import turntrace

    trace = turntrace.current()
    try:
        while True:
            done, _ = await asyncio.wait({reading}, timeout=tick)
            if done:
                return reading.result()
            quiet = trace.quiet_for() if trace is not None else None
            if quiet is None or quiet < retrying.QUIET_NOTICE:
                continue
            trace.quiet(quiet, company)
            if quiet >= retrying.QUIET_GIVE_UP and not said():
                reading.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await reading
                raise retrying.Quiet(quiet)
    except asyncio.CancelledError:
        reading.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await reading
        raise


#: Tool calls left running after the turn that asked for them was stopped. The
#: event loop keeps only a weak reference to a task, so without somewhere to
#: hold them they can be collected half way through - and half way through is
#: inside a tool that may be starting a background job.
_finishing: set = set()


def let_it_finish(work: asyncio.Future) -> None:
    """Let a round of tool calls run on, and throw away what it gives back.

    Never cancelled. A tool call that has reached `assistant_job`,
    `delegate_task` or the one program has already handed work over, and the
    person stopping Rouh is not stopping that work. What it returns is simply
    never sent to a model, because the turn that wanted it is over.
    """
    _finishing.add(work)

    def done(task):
        _finishing.discard(task)
        if not task.cancelled() and task.exception() is not None:
            log.warning("a tool of a stopped turn failed: %s", task.exception())

    work.add_done_callback(done)
