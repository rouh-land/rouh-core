"""What wakes the heartbeat besides its timer: events, kept until a beat is handed them.

`HeartbeatEvents` is one of the parts `Heartbeat` (`heartbeat.py`) is made of: a run that finished, new mail
in Rouh's own inbox, an answer from the owner, each kept on the heartbeat or on the quest it belongs to, and a
run that may now be waiting on the owner, for which the duties are looked at in code at once.
"""
from __future__ import annotations

import asyncio
import logging
import time

from . import quests
from .heartbeat_rows import _add_event, is_off, own_thread

log = logging.getLogger("rouh.heartbeat")


class HeartbeatEvents:
    """The events a beat should hear about, and how the rest of Rouh hands them over."""

    # --- triggers ----------------------------------------------------------------------

    async def event(self, kind: str, what: str, *, work_id: int | None = None, **more) -> None:
        """Something happened that a beat should hear about: kept, and the loop woken."""
        try:
            who = await self._who()
            if who is None:
                return
            if await asyncio.to_thread(is_off, who):
                # Off: nothing is kept to wake a beat later, so turning it on is not a flood.
                log.debug("the heartbeat is off: %s event not kept", kind)
                return
            entry = {"kind": kind, "at": time.time(), "what": " ".join(str(what).split())[:400],
                     **{k: v for k, v in more.items() if v not in (None, "")}}
            work = (await asyncio.to_thread(quests.get, who, work_id)
                    if work_id is not None else None)
            if work is not None:
                await asyncio.to_thread(quests.add_event, work, entry)
                self.poke()
            elif await asyncio.to_thread(_add_event, who, entry):
                self.poke()
        except Exception:
            log.exception("an event could not be handed to the heartbeat")

    def run_finished(self, run_id: str, title: str = "", *, how: str = "finished",
                     kind: str = "run") -> None:
        """A run of any kind ended. A beat's own job ends its beat and is never an event: it
        would wake the heartbeat for ever. A run the heartbeat or a quest started, or one of
        Rouh's processes started that nobody has reported, is an event, the quest's own when a
        quest started it. A run the owner started is reported to them where they started it,
        and wakes nothing (`heartbeat_jobs.run_wakes`, 18 November 2026)."""
        from . import heartbeat_jobs

        run_id = str(run_id)
        ended = self.beat_runs.get(run_id)
        if ended is not None:
            ended.set()
            return
        words = f"{kind.replace('_', ' ').capitalize()} {run_id}"
        if title:
            words += f" “{title[:120]}”"
        words += f" {how}."

        async def go():
            who = await self._who()
            if who is None:
                return
            what, whose = await asyncio.to_thread(heartbeat_jobs.run_wakes, who, run_id)
            if what in (heartbeat_jobs.BEAT, heartbeat_jobs.PERSON):
                log.debug("run %s ended (%s): not the heartbeat's business", run_id, what)
                return
            task = await asyncio.to_thread(heartbeat_jobs._task_of_run, run_id)
            extra = " Nobody has reported it." if what == heartbeat_jobs.UNREPORTED else ""
            await self.event("run", words + extra, run=run_id, task=task,
                             work_id=whose.id if what == heartbeat_jobs.QUEST else None)
        self._soon(go())

    def mail_arrived(self, who, thread_id: str, sender: str, subject: str) -> None:
        """New mail in Rouh's own inbox: an event, the quest's own in a thread a quest started."""
        async def go():
            work = await asyncio.to_thread(quests.owning_of, who, "threads", thread_id)
            mine = (await asyncio.to_thread(own_thread, who, thread_id)) or work is not None
            await self.event("mail", f"New mail from {sender[:120]} in Rouh's inbox"
                                     + (" in a thread of yours" if mine else "")
                                     + f": “{subject[:160]}” (thread {thread_id}).",
                             thread=thread_id, work_id=work.id if work else None)
        self._soon(go())

    def look_soon(self) -> None:
        """A run may now be waiting on the owner: the duties are looked at in code at once, and a
        beat starts only if they find something new (`heartbeat_jobs.probe`)."""
        self.look_now = True
        self.poke()

    def _soon(self, coro) -> None:
        try:
            task = asyncio.get_running_loop().create_task(coro)
        except RuntimeError:
            coro.close()
            return
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)
