"""What each run was for, in one sentence, written in the background (`RunSummaries`).

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
telling its tabs of the runs - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import logging
import time

from . import runs, runsummary

log = logging.getLogger("rouh")


class RunSummaries:
    """What each run was for, in one sentence, written in the background.

    `runsummary.py` says why and what. This is when: the moment a run is
    written down with its brief (`runs.record` calls `want`), whenever the one
    program says a run changed (`on_runs`), and once at start for every run of
    the last few days that has none yet. One at a time, because nobody is
    waiting on any of them and a backfill of a hundred must not hold up the
    naming of a chat.
    """

    #: Every run the model was asked about since this process started,
    #: answered or not, so a run that could not be given a sentence is not
    #: asked again on every tool call it makes (`runsummary.py`, "Written
    #: once"). A run looked at before its brief was written down is not in it:
    #: the one program's news of a run can arrive before `starting` has
    #: recorded what it was asked, and that run is asked about once it has.
    asked: set[str] = set()
    #: The runs being looked at this instant, so two news of one run do not
    #: ask twice, and the ones that had news while they were: looked at again
    #: straight after, because that news may be the brief arriving.
    working: set[str] = set()
    again: set[str] = set()
    loop: asyncio.AbstractEventLoop | None = None
    _one_at_a_time: asyncio.Semaphore | None = None

    @classmethod
    async def start(cls) -> None:
        """Take the running loop, and give the recent runs with none a sentence."""
        cls.loop = asyncio.get_running_loop()
        cls._one_at_a_time = asyncio.Semaphore(1)
        runs.on_brief = cls.want
        since = time.time() - runsummary.BACKFILL_DAYS * 86400
        every = await asyncio.to_thread(runs.all_runs, parent=None)
        wanting = [row.id for row in every
                   if row.brief and not row.summary and row.started_at >= since]
        if wanting:
            log.info("%d run(s) of the last %d days have no sentence yet; writing them",
                     len(wanting), runsummary.BACKFILL_DAYS)
        for run_id in wanting:
            cls.want(run_id)

    @classmethod
    def want(cls, run_id: str) -> None:
        """Give this run its sentence if it has none. Returns at once, from any thread."""
        loop = cls.loop
        if not run_id or run_id in cls.asked or loop is None or loop.is_closed():
            return
        if run_id in cls.working:
            cls.again.add(run_id)
            return
        cls.working.add(run_id)
        try:
            loop.call_soon_threadsafe(lambda: asyncio.ensure_future(cls._write(run_id)))
        except RuntimeError:                      # the loop is going away
            cls.working.discard(run_id)

    @classmethod
    async def _write(cls, run_id: str) -> None:
        from .runtime import _announce_tasks

        try:
            async with cls._one_at_a_time:
                row = await asyncio.to_thread(runs.get, run_id)
                if row is None or not row.brief:
                    return
                cls.asked.add(run_id)
                if row.summary or row.parent_run_id:
                    return
                said = await runsummary.write(row.title, row.brief, subject=run_id)
                if not said:
                    return
                await asyncio.to_thread(runs.record, run_id, make=False, summary=said)
                log.info("run %s is for: %s", run_id, said)
            await _announce_tasks()
        except Exception as exc:  # noqa: BLE001 - a sentence is never worth an error
            log.warning("run %s was given no sentence: %s", run_id, exc)
        finally:
            cls.working.discard(run_id)
            if run_id in cls.again:
                cls.again.discard(run_id)
                cls.want(run_id)
