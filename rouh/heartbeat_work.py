"""The heartbeat's work on quests: a beat on one, its chat, its brief and ledger, and the owner's switches.

`HeartbeatWork` is one of the parts `Heartbeat` (`heartbeat.py`) is made of: a beat on a quest, skipped in code or
run (`work_beat`), the quest's own chat, the plan, notebook and money a beat on it writes, and what the owner
presses on it: made, Check now, paused or resumed, carried or left alone. The quests are kept in `rouh/quests.py`.
"""
from __future__ import annotations

import asyncio
import logging
import time

from . import questcheck, quests
from .heartbeat_policy import BEAT, CHATS
from .heartbeat_rows import _save, _Who, ensure, skipped
from .heartbeat_settings import config_of

log = logging.getLogger("rouh.heartbeat")


class HeartbeatWork:
    """Beats on quests, what they write, and the owner's controls of each quest."""

    async def work_beat(self, who, work_id, trigger: str, asked=None) -> int:
        """One beat on a quest: skipped in code with its reason, or a turn in its own chat.

        `asked` is the row of a check the owner asked for (`questcheck.ask`), which becomes the
        beat, with what he asked first among what woke it."""
        async with self.lock:
            row = await asyncio.to_thread(ensure, who)
            cfg = config_of(row)
            work = await asyncio.to_thread(quests.get, who, work_id)
            asked_id = asked.id if asked is not None else None
            if work is None:
                if asked_id is not None:
                    await asyncio.to_thread(skipped, who, trigger, list(asked.events or []),
                                            "The quest is gone.", work_id, asked_id)
                    await self._changed()
                return 0
            now = time.time()
            events = list(work.pending or [])
            if asked is not None:
                why = await asyncio.to_thread(questcheck.still_allowed, who, work, asked)
                if why:
                    beat_id = await asyncio.to_thread(
                        skipped, who, trigger, list(asked.events or []) + events, why, work.id,
                        asked_id)
                    await self._changed()
                    return beat_id
            await asyncio.to_thread(quests.save, work, last_beat_at=now)
            if trigger in ("event", "answer"):
                await asyncio.to_thread(_save, row, wakes=self._wakes_now(row, now, cfg))
            reason, hold = await self._skip_because(row, cfg, trigger, events, now, work=work)
            if hold:
                self.retry_at = hold
            if reason:
                beat_id = await asyncio.to_thread(
                    skipped, who, trigger, list(asked.events or []) + events if asked else events,
                    reason, work.id, asked_id)
                await self._changed()
                return beat_id
            return await self._full(who, row, cfg, trigger, work=work, asked=asked)

    async def _work_chat(self, work) -> str:
        """A quest's own chat, owned by its task, made at its first beat and again if it was
        deleted."""
        chat = work.chat_id
        if not await self._exists(chat):
            chat = await self.new_chat(f"{quests.CHAT_MARK} {work.title}"[:120], work.task_id)
            await asyncio.to_thread(quests.save, work, chat_id=chat)
        CHATS.add(chat)
        return chat

    def _on_work(self, name: str):
        beat = BEAT.get()
        if beat is None:
            return None, f"{name} is only for a beat."
        if beat.work_id is None:
            return None, (f"{name} is for a beat on a quest; this beat is on the "
                          "heartbeat's own duties, which have no brief or ledger.")
        return beat, ""

    async def brief(self, part: str, text: str, mode: str = "replace") -> str:
        beat, why = self._on_work("heartbeat_brief")
        if beat is None:
            return why
        part = str(part or "").strip().lower()
        if part not in ("plan", "notebook"):
            return "part is plan or notebook. The goal and the rules are ‹owner›'s."
        if not str(text or "").strip():
            return "The text was empty."
        work = await asyncio.to_thread(quests.by_id, beat.user_id, beat.org_id, beat.work_id)
        if work is None:
            return "The quest is gone."
        return await asyncio.to_thread(quests.write_brief, work, part, str(text or ""),
                                       str(mode or "replace"))

    async def ledger(self, direction, amount, currency, what) -> str:
        beat, why = self._on_work("heartbeat_ledger")
        if beat is None:
            return why
        try:
            row = await asyncio.to_thread(
                quests.ledger_add, _Who(beat.user_id, beat.org_id), beat.work_id,
                direction=direction, amount=amount, currency=currency, what=what, by="heartbeat")
        except ValueError as exc:
            return str(exc)
        await self._changed()
        return f"In the ledger: {row.direction} {row.amount} {row.currency}, {row.what}."

    async def quest_made(self, who, work) -> None:
        """A new quest: its chat made now, owned by its task, which is filed into the project
        it belongs in, and the loop woken so its first beat is a minute away."""
        try:
            await self._work_chat(work)
        except Exception:
            log.exception("quest %s's chat could not be made", work.task_number)
        self.poke()
        await self._changed()

    async def work_now(self, who, work_id, *, while_paused: bool = False,
                       where: str = "") -> str:
        """Check now: one beat on a quest, queued under a lock (`questcheck.ask`) and run
        by the loop. Never a resume: a paused quest is checked once only `while_paused`,
        and stays paused. Raises `questcheck.Refused` with the reason when nothing runs."""
        work = await asyncio.to_thread(quests.get, who, work_id)
        if work is None:
            raise ValueError("There is no such quest.")
        got = await asyncio.to_thread(questcheck.ask, who, work, while_paused=while_paused,
                                      where=where)
        self.poke()
        await self._changed()
        return got["said"]

    async def work_state(self, who, work_id, *, paused: bool | None = None,
                         carried: bool | None = None) -> str:
        work = await asyncio.to_thread(quests.get, who, work_id)
        if work is None:
            raise ValueError("There is no such quest.")
        fields = {}
        if paused is not None:
            fields["state"] = "paused" if paused else "on"
        if carried is not None:
            fields["carried"] = bool(carried)
        await asyncio.to_thread(quests.save, work, **fields)
        self.poke()
        await self._changed()
        if paused is not None:
            return (f"Quest {work.task_number} “{work.title}” is paused: no beat works on it "
                    "until it is resumed." if paused
                    else f"Quest {work.task_number} “{work.title}” is on again.")
        return (f"The heartbeat carries quest {work.task_number} “{work.title}”." if carried
                else f"The heartbeat leaves quest {work.task_number} “{work.title}” alone.")
