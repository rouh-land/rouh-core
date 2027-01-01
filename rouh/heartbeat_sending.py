"""What the heartbeat says: how a beat ends, and the messages it may send the owner.

`HeartbeatSending` is one of the parts `Heartbeat` (`heartbeat.py`) is made of: the limits an hour and a day,
one message sent and counted, what was kept back in the quiet hours for messages, and `heartbeat_end`: with
nothing, a silent note or a Telegram, put on the one ledger of what the owner was told, after a live check when
it says a model company is failing.
"""
from __future__ import annotations

import asyncio
import logging
import time

from . import clock, quests
from .heartbeat_notes import NOTE_EACH, _keep_note
from .heartbeat_policy import BEAT, Beat, keep_beat
from .heartbeat_rows import (
    _midnight, _models, _numbers_of, _save, _state_own_add, _Who, approval_ids_of, approval_line, beat_address)
from .heartbeat_settings import TELL_WHY, config_of, within
from .heartbeat_shared import ENDINGS, HOME, TOLD_MOST, _in_brief

log = logging.getLogger("rouh.heartbeat")


class HeartbeatSending:
    """How a beat ends and what it says, held to the owner's limits."""

    # --- messages ------------------------------------------------------------------------

    def _limited(self, row, cfg: dict, now: float, *, blocking: bool) -> str:
        """Why a Telegram may not go now, or ""."""
        m = cfg["messages"]
        sent = [t for t in (row.sent or []) if now - t < 86400]
        midnight = _midnight()
        today = [t for t in sent if t >= midnight]
        if len(today) >= m["per_day"]:
            return (f"the heartbeat has sent ‹owner› {len(today)} Telegrams today, the most a day "
                    "‹he› allows")
        hour = [t for t in sent if now - t < 3600]
        if len(hour) >= m["per_hour"] and not blocking:
            return (f"the heartbeat sent ‹owner› a Telegram at {clock.clock(hour[-1])}, and it sends "
                    f"at most {m['per_hour']} an hour unless a yes is blocking work")
        return ""

    async def _send(self, row, text: str) -> None:
        """One message, given and counted: a notice on the owner's screen, which goes to Telegram
        if they leave it there (`rouh/notices.py`)."""
        from . import notices
        from .telegram import NotSent

        if await notices.phone(text, kind="heartbeat") is None:
            raise NotSent("the notice could not be given")
        now = time.time()
        sent = [t for t in (row.sent or []) if now - t < 86400] + [now]
        await asyncio.to_thread(_save, row, sent=sent, last_telegram_at=now)

    async def _flush_held(self, row, cfg: dict, local) -> None:
        """What was kept back in quiet hours for messages, sent once they are over."""
        if not row.held or not (self.phone and self.phone.configured()):
            return
        m = cfg["messages"]
        if m["quiet_on"] and within(local, m["quiet_from"], m["quiet_to"]):
            return
        held_now = list(row.held)
        text = ("\U0001f493 Heartbeat: kept back during your quiet hours\n\n"
                + "\n\n".join(f"{clock.clock(h.get('at'))}: {h.get('text')}" for h in held_now))
        if self.public_url:
            text += f"\n\n{self.public_url}{HOME}"
        from .telegram import NotSent, NotSetUp

        try:
            await self._send(row, text[:3800])
        except (NotSent, NotSetUp):
            log.warning("the heartbeat's held messages did not go; kept for later")
            return
        await asyncio.to_thread(_save, row, held=[])

    # --- what a beat calls ------------------------------------------------------------

    async def end(self, how: str, text: str, reason: str = "", approvals=None, duties=None,
                  told=None, about=None) -> str:
        """How a beat ends: nothing, a silent note, or a Telegram, held to the owner's limits.

        A note or a Telegram goes on the one ledger of what the owner was told, with the subjects
        it was about (`about`, else the beat's own), so no later beat tells them again."""
        beat = BEAT.get()
        if beat is None:
            return "heartbeat_end is only for a beat."
        said = await self._end(beat, how, text, reason, approvals, duties, told)
        await asyncio.to_thread(keep_beat, beat)
        if beat.outcome in ("note", "telegram") and not getattr(beat, "_told", False):
            from . import heartbeat_jobs

            named = [str(a).strip() for a in (about if isinstance(about, list) else [])
                     if str(a).strip()][:8] or list(beat.subjects)[:8]
            what = "; ".join(" ".join(str(t).split())[:80] for t in (told or [])
                             if str(t).strip())[:200] if isinstance(told, list) else ""
            await asyncio.to_thread(heartbeat_jobs.add_told, beat.user_id, beat.org_id,
                                    how=beat.outcome, about=named,
                                    what=what or " ".join(str(text or "").split())[:200])
            beat._told = True
        return said

    async def _end(self, beat: "Beat", how: str, text: str, reason: str, approvals, duties,
                   told) -> str:
        how = str(how or "").strip().lower()
        if how not in ENDINGS:
            return "how is nothing, note or telegram."
        text = str(text or "").strip()
        m = _models()
        row = await asyncio.to_thread(
            lambda: m.HeartbeatState.objects.get(user_id=beat.user_id, org_id=beat.org_id))
        cfg = config_of(row)
        if how != "nothing" and text:
            over = await self._still_failing(beat, text)
            if over:
                return over
        ids = {d["id"] for d in cfg["duties"]}
        if isinstance(duties, list):
            beat.duties = [str(d) for d in duties if str(d) in ids][:20]
        if isinstance(told, list):
            for item in told[:20]:
                item = " ".join(str(item or "").split())[:200]
                if item:
                    await asyncio.to_thread(_state_own_add, beat.user_id, beat.org_id, "told",
                                            item, TOLD_MOST - 1)
        work = (await asyncio.to_thread(quests.by_id, beat.user_id, beat.org_id, beat.work_id)
                if beat.work_id is not None else None)
        if how == "nothing":
            beat.outcome, beat.said = "nothing", text[:400]
            return "Ended with nothing. Say in one short line what this beat did."
        if not text:
            return "Say what the note or the message is, in text."
        if how == "note":
            await asyncio.to_thread(_keep_note, row, text, work, beat.id)
            beat.outcome, beat.said = "note", text[:NOTE_EACH]
            return ("Kept as a silent note for Rouh's next conversation with ‹owner›. Say in one "
                    "short line what this beat did.")
        reason = str(reason or "").strip().lower()
        if reason not in TELL_WHY:
            return ("A Telegram needs a reason: " + ", ".join(TELL_WHY)
                    + ". Anything else is a note.")

        async def as_note(why: str) -> str:
            await asyncio.to_thread(_keep_note, row, text, work, beat.id)
            beat.outcome, beat.said = "note", text[:NOTE_EACH]
            return f"Not sent: {why}. It is kept as a silent note instead."

        if not cfg["messages"]["worth"].get(reason):
            return await as_note(f"‹owner› does not want a message for “{TELL_WHY[reason]}”")
        if reason == "summary" and beat.trigger != "summary":
            return await as_note("the daily summary is sent by the beat at its time, once a day")
        if reason == "summary" and await asyncio.to_thread(_in_brief, beat):
            # The next morning brief says it (`brief_sources/report._checks`), and nothing else does.
            beat.outcome, beat.said = "note", text[:1500]
            return ("Kept for ‹owner›'s next morning brief, which shows it. Nothing was sent. Say in one short "
                    "line what this beat did.")
        # Named by their decisions' numbers, the only name a beat is given for them.
        ids_asked = list((await asyncio.to_thread(
            approval_ids_of, _Who(beat.user_id, beat.org_id), approvals)).values()) \
            if isinstance(approvals, list) else []
        listed = await asyncio.to_thread(
            lambda: list(m.HeartbeatApproval.objects.filter(
                user_id=beat.user_id, org_id=beat.org_id, state="waiting",
                id__in=ids_asked or beat.asked).order_by("id")))
        blocking = reason == "needs_yes" and any(a.blocking for a in listed)
        now = time.time()
        limit = self._limited(row, cfg, now, blocking=blocking)
        if limit:
            return await as_note(limit)
        if not (self.phone and self.phone.configured()):
            return await as_note("‹owner›'s phone is not set up")
        head = (f"{quests.CHAT_MARK} Quest {work.task_number} “{work.title}”" if work is not None
                else "\U0001f493 Heartbeat (Background checks)")
        message = f"{head} ({TELL_WHY[reason]})\n\n{text[:1500]}"
        if listed:
            # Each with its decision's number, which is how the owner names it (`decisions`).
            numbers = await asyncio.to_thread(_numbers_of, beat.user_id, beat.org_id,
                                              [a.id for a in listed])

            message += "\n\n" + "\n".join(
                approval_line(a, numbers.get(str(a.id))) for a in listed)
            named = [f"decision {numbers[str(a.id)]}" for a in listed[:3] if numbers.get(str(a.id))]
            if named:
                message += "\n\nReply " + " or ".join(f"yes {n} / no {n}" for n in named) + "."
        if self.public_url:
            # The beat itself, with what it said and any yes it waits on: a quest's beat is
            # on its quest's page, the heartbeat's own on the beats' page, opened.
            message += "\n\n" + self.public_url + (
                quests.address(work) if work is not None else beat_address(beat.id))
        msg = cfg["messages"]
        local = clock.now()
        if msg["quiet_on"] and within(local, msg["quiet_from"], msg["quiet_to"]) and not blocking:
            held_now = list(row.held or []) + [{"at": now, "text": message[:1800]}]
            await asyncio.to_thread(_save, row, held=held_now[-10:])
            beat.outcome, beat.said = "note", message[:2000]
            return (f"‹owner›'s quiet hours for messages run until {msg['quiet_to']}: it is kept "
                    "and sent to ‹him› then. Say in one short line what this beat did.")
        from .telegram import NotSent, NotSetUp

        try:
            await self._send(row, message)
        except (NotSent, NotSetUp) as exc:
            return await as_note(f"the Telegram did not go ({exc})")
        beat.outcome, beat.said = "telegram", message[:2000]
        return ("Sent to ‹owner›: on ‹his› screen now, and on Telegram if ‹he› leaves it there. Say "
                "in one short line what this beat did.")

    async def _still_failing(self, beat: Beat, text: str) -> str:
        """"" when `text` says no model company is failing, or one it names still is, asked
        live (`rouh/provider_check.py`); else why it is not said, and what was kept as told
        about those companies failing is forgotten. 24 October 2026: a beat passed on a
        day-old report of Anthropic's spending cap, after Petar had raised it."""
        from . import provider_check

        companies = provider_check.named(text)
        if not companies:
            return ""
        checked = [await provider_check.check(c, user_id=beat.user_id, org_id=beat.org_id,
                                              session_id=beat.chat) for c in companies]
        failing = [c for c in checked if not c.working]
        if failing:
            log.info("the heartbeat's word that %s fails is still true: %s",
                     ", ".join(c.company for c in failing), "; ".join(c.said for c in failing))
            return ""
        await asyncio.to_thread(provider_check.forget_over, beat.user_id, beat.org_id, companies)
        names = " and ".join(provider_check.NAMES[c.company] for c in checked)
        return (f"Not sent and not kept: {names} answered a live check just now "
                f"({'; '.join(c.said for c in checked)}, {clock.clock(checked[-1].at)}), so "
                "what you read about it failing is over, whatever a run, a note or this chat "
                "said earlier. Do not tell ‹owner› it fails. End again with only what is still "
                "true, or with nothing.")
