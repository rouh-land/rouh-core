"""The heartbeat's loop: what runs for as long as Rouh does, and each look it takes.

`HeartbeatTicking` is one of the parts `Heartbeat` (`heartbeat.py`) is made of: stopping and waking the
loop, whose heartbeat it is, the loop itself (`_loop`), and one look (`tick`, `_tick`), which decides in
code whether anything calls for a beat and how long until the next look, with the flood guard on what
events may wake. Starting it is in `heartbeat.py`, beside `LIVE`, the one running in this process.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from . import clock, questcheck, quests
from .heartbeat_policy import CHATS
from .heartbeat_rows import _looked, _save, beat_chats, ensure, is_off
from .heartbeat_settings import DEFAULT_INTERVAL, WORK_DUTY, _mins, config_of, duty_on, until, within
from .heartbeat_shared import _in_brief

log = logging.getLogger("rouh.heartbeat")


class HeartbeatTicking:
    """The loop, each look it takes, and the flood guard."""

    async def stop(self) -> None:
        for task in [self.task, *self.jobs]:
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        self.task = None

    def poke(self) -> None:
        with contextlib.suppress(RuntimeError):
            self.wake.set()

    async def _who(self):
        return await asyncio.to_thread(self.owner)

    async def ready(self):
        """The owner's heartbeat, made if need be, with every chat its beats run in known."""
        who = await self._who()
        if who is None:
            return None, None
        row = await asyncio.to_thread(ensure, who)
        for chat in await asyncio.to_thread(beat_chats, row):
            CHATS.add(chat)
        return who, row

    async def _loop(self) -> None:
        # A beat a Rouh that stopped left queued or running never finishes: said so on it.
        try:
            if await asyncio.to_thread(questcheck.left_over):
                log.info("beats left queued or running before this start are marked failed")
        except Exception:
            log.exception("beats left over from before this start could not be settled")
        # Every quest a task of its own before the first beat on any (`quests.adopt`).
        try:
            for said in await asyncio.to_thread(quests.adopt):
                log.info("quests: %s", said)
        except Exception:
            log.exception("the quests could not be put into their tasks")
        # Its chats known at once, so a run it started reports nowhere but to it.
        with contextlib.suppress(Exception):
            await self.ready()
        await asyncio.sleep(8)
        while True:
            try:
                wait = await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:  # the heartbeat must never stop
                log.exception("the heartbeat hit a problem; carrying on")
                wait = 60.0
            self.wake.clear()
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.wake.wait(), timeout=max(1.0, min(wait, 600.0)))

    async def tick(self) -> float:
        """Look once: beat if something calls for it. Seconds until the next look."""
        who, row = await self.ready()
        if who is None:
            return 300.0
        with clock.person(who):
            return await self._tick(who, row)

    @staticmethod
    def _wakes(event: dict, cfg: dict) -> bool:
        kind = event.get("kind")
        if kind == "run":
            return bool(cfg["wakes"]["runs"])
        if kind == "mail":
            return bool(cfg["wakes"]["mail"])
        return True

    async def _tick(self, who, row) -> float:
        cfg = config_of(row)
        now = time.time()
        local = clock.now()
        await self._flush_held(row, cfg, local)
        interval = max(1, row.interval_minutes or DEFAULT_INTERVAL) * 60
        guard_at = self._guard_at(row, now, cfg)
        if self.asked_now:
            self.asked_now = False
            self.retry_at = 0.0
            await self.beat(who, row, "now")
            return 1.0
        # A check of a quest the owner asked for (`questcheck.ask`): before quiet hours, the
        # pause and the timer, which hold only the beats nobody asked for. A turn already
        # running is waited for rather than talked over.
        asked = await asyncio.to_thread(questcheck.next_asked, who)
        if asked is not None:
            if cfg["skip"]["busy"] and self.busy():
                return 10.0
            self.retry_at = 0.0
            await self.work_beat(who, asked.work_id, "now", asked=asked)
            return 1.0
        if self.retry_at and now < self.retry_at:
            # Held since the last skip: Rouh busy, or the heartbeat at its cap. Events wait
            # for the next look rather than skipping again.
            return self.retry_at - now
        if await asyncio.to_thread(is_off, who):
            # Off: nothing beats by itself, and what would wake it is not kept (`event`).
            return 600.0
        if row.state == "paused":
            return 600.0
        await self.settle_by_rule(who)
        hours = cfg["hours"]
        if hours["quiet_on"] and within(local, hours["quiet_from"], hours["quiet_to"]):
            return max(30.0, until(local, hours["quiet_to"]))
        working = within(local, hours["work_from"], hours["work_to"]) and cfg["wakes"]["timer"]
        nxt: list[float] = []
        waking = [e for e in (row.pending or []) if self._wakes(e, cfg)]
        if waking and guard_at <= now:
            trigger = "answer" if all(e.get("kind") == "answer" for e in waking) else "event"
            self.retry_at = 0.0
            await self.beat(who, row, trigger)
            return 1.0
        if waking:
            nxt.append(guard_at)
        if row.due_at and row.due_at <= now:
            await self.beat(who, row, "due")
            return 1.0
        if row.due_at:
            nxt.append(row.due_at)
        m = cfg["messages"]
        if m["worth"].get("summary") and (self.phone is not None and self.phone.configured()
                                          or await asyncio.to_thread(_in_brief, who)):
            today = local.strftime("%Y-%m-%d")
            if row.summary_day != today and local.hour * 60 + local.minute >= _mins(m["summary_at"]):
                await self.beat(who, row, "summary")
                return 1.0
            nxt.append(now + until(local, m["summary_at"]))
        if duty_on(cfg, WORK_DUTY):
            works = await asyncio.to_thread(quests.all_of, who)
            for work in works:
                if quests.running(work, now):
                    continue
                theirs = [e for e in (work.pending or []) if self._wakes(e, cfg)]
                if theirs and guard_at <= now:
                    await self.work_beat(who, work.id, "event")
                    return 1.0
                if theirs:
                    nxt.append(guard_at)
                if work.due_at and work.due_at <= now:
                    await self.work_beat(who, work.id, "due")
                    return 1.0
                if work.due_at:
                    nxt.append(work.due_at)
                # A quest's first beat, a minute after it is made; after that it beats for its
                # events, the times its beats set and Check now, and has no regular look
                # (18 November 2026: a look with nothing new was a beat that found nothing).
                if not work.last_beat_at:
                    at = (work.created_at or now) + 60
                    if working and now >= at:
                        await self.work_beat(who, work.id, "timer")
                        return 1.0
                    nxt.append(at)
        # The timer is a look in code, not a beat: what the duties find (`heartbeat_jobs.probe`).
        # Only when one finds something does a beat start a job; a look that finds nothing
        # leaves no row, only when it looked (18 November 2026: no regular look, no job for
        # nothing).
        timer_at = (row.last_beat_at or 0) + interval
        if not row.last_beat_at:
            timer_at = (row.created_at or now) + 60
        looking, self.look_now = self.look_now, False
        if working and (now >= timer_at or looking):
            items = await self._probe(who, row, cfg)
            if items:
                await self.beat(who, row, "timer", items=items)
                return 1.0
            await asyncio.to_thread(_save, row, last_beat_at=now)
            await asyncio.to_thread(_looked, row, now, "Looked: nothing for a duty to do.")
            timer_at = now + interval
        nxt.append(timer_at)
        if not working and cfg["wakes"]["timer"]:
            nxt.append(now + until(local, hours["work_from"]))
        if self.retry_at:
            nxt.append(self.retry_at)
        return max(1.0, min(nxt) - now)

    @staticmethod
    def _guard_at(row, now: float, cfg: dict) -> float:
        """When the flood guard lets the next event wake through."""
        f = cfg["flood"]
        window = f["window_minutes"] * 60
        wakes = [w for w in (row.wakes or []) if now - w < window]
        if not wakes:
            return now
        at = wakes[-1] + f["gap_seconds"]
        if len(wakes) >= f["most"]:
            at = max(at, wakes[-f["most"]] + window)
        return at
