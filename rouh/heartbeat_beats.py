"""One beat of the heartbeat: whether it is skipped and why, the job it runs as, and what it keeps.

`HeartbeatBeats` is one of the parts `Heartbeat` (`heartbeat.py`) is made of: what the duties find in code, a
beat on the duties (`beat`), the reasons it is skipped (`_skip_because`), a beat with something to do as one
background job from its brief to its cost (`_full`), the wake-up check read before it, the Heartbeat chat, and
what a beat calls for itself: its next time, a mail thread of its own, a subject's record and a run reported.
A beat on a quest starts in `heartbeat_work.py`, and how a beat ends is in `heartbeat_sending.py`.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from decimal import Decimal

from . import clock, owner, quests
from .heartbeat_notes import note_for_duties, note_for_work, wake_check
from .heartbeat_policy import BEAT, CHATS
from .heartbeat_rows import (
    OFF_SAID, _beat_row, _chat_spend, _dollars, _midnight, _models, _own_add, _put_back, _save, _take_events, _Who,
    _whose, beat_reserve, cap_reached, ensure, is_off, skipped, spend, state_of, waiting)
from .heartbeat_settings import DEFAULT_INTERVAL, WORK_DUTY, config_of, duty_on, until
from .heartbeat_shared import (
    BUSY_AGAIN, CHAT_TITLE, CHECK_SECONDS, CHECKED, NEXT_LEAST, NEXT_MOST, OLD_CHAT_TITLE)

log = logging.getLogger("rouh.heartbeat")


class HeartbeatBeats:
    """One beat, from whether it runs at all to what it cost, and what it keeps as it works."""

    # --- one beat ----------------------------------------------------------------------

    async def _probe(self, who, row, cfg: dict) -> list:
        """What the duties find in code (`heartbeat_jobs.probe`), the calendar read first when
        its duty is on. Never raises: a duty that cannot be looked at finds nothing."""
        from . import heartbeat_jobs

        calendar = []
        if duty_on(cfg, "calendar") and heartbeat_jobs.hooks.calendar is not None:
            try:
                calendar = list(await asyncio.wait_for(heartbeat_jobs.hooks.calendar(who), 30.0)
                                or [])
            except Exception:  # noqa: BLE001 - no calendar read is nothing in it
                log.info("the heartbeat could not read the calendar ahead", exc_info=True)
        try:
            return await asyncio.to_thread(heartbeat_jobs.probe, who, row, cfg,
                                           calendar=calendar)
        except Exception:  # noqa: BLE001 - nothing found
            log.exception("the heartbeat's duties could not be looked at")
            return []

    async def beat(self, who, row, trigger: str, items: list | None = None) -> int:
        """One beat on the heartbeat's duties: skipped in code with its reason, or a background
        job (`_full`). `items` are what its duties found in code. Its row id."""
        async with self.lock:
            row = await asyncio.to_thread(ensure, who)
            cfg = config_of(row)
            now = time.time()
            events = list(row.pending or [])
            # Every look counts as the timer's, skipped or not.
            fields = {"last_beat_at": now}
            if trigger in ("event", "answer"):
                fields["wakes"] = self._wakes_now(row, now, cfg)
            if trigger == "summary":
                fields["summary_day"] = clock.now().strftime("%Y-%m-%d")
            await asyncio.to_thread(_save, row, **fields)
            reason, hold = await self._skip_because(row, cfg, trigger, events, now,
                                                    items=items)
            if hold:
                self.retry_at = hold
            if reason:
                beat_id = await asyncio.to_thread(skipped, who, trigger, events, reason)
                await self._changed()
                return beat_id
            return await self._full(who, row, cfg, trigger, items=items)

    @staticmethod
    def _wakes_now(row, now: float, cfg: dict) -> list:
        window = cfg["flood"]["window_minutes"] * 60
        return [w for w in (row.wakes or []) if now - w < window] + [now]

    async def _skip_because(self, row, cfg: dict, trigger: str, events: list, now: float,
                            work=None, items: list | None = None) -> tuple[str, float]:
        """Why this beat is skipped, or "", and until when to hold off every beat (0 for not).

        Held off when Rouh is busy or the daily cap is reached, so the events that keep
        arriving wait for the next look rather than each skipping again.
        """
        asked = trigger == "now"
        next_look = now + max(1, row.interval_minutes or DEFAULT_INTERVAL) * 60
        if not asked and await asyncio.to_thread(is_off, row):
            return OFF_SAID, next_look
        if row.state == "paused" and not asked:
            return "The heartbeat is paused.", next_look
        if cfg["skip"]["busy"]:
            busy = self.busy()
            if busy:
                return (f"A turn of Rouh's is already running, in {busy}; looking again in a "
                        "few minutes."), now + BUSY_AGAIN
        spent = await asyncio.to_thread(spend, row, _midnight())
        reserve = await asyncio.to_thread(beat_reserve, row)
        capped = cap_reached(row, cfg, spent, reserve)
        if capped:
            return capped, min(next_look, now + until(clock.now(), "00:00") + 5)
        if work is not None:
            why = quests.running(work, now)
            if why and not asked:
                return f"“{work.title}”: {why}", 0.0
            if work.budget:
                cash = await asyncio.to_thread(quests.money, work)
                if cash["left"] <= 0:
                    return (f"“{work.title}”'s {_dollars(cash['budget'])} budget is spent "
                            f"({_dollars(cash['out'])} out)."), 0.0
        elif (cfg["skip"]["nothing_on"] and trigger not in ("now", "answer", "summary")
              and not cfg.get("extra")
              and not any(d.get("on") and d["id"] != WORK_DUTY for d in cfg["duties"])):
            return "No duty is on, and nothing else was asked of it.", 0.0
        holder = work if work is not None else row
        due = bool(holder.due_at and holder.due_at <= now)
        first = work is not None and not work.last_full_at
        # Nothing to do is never a job (18 November 2026): no event, nothing due, nothing a duty
        # found, not asked for and not the summary's time. There is no regular look any more.
        if (not asked and trigger not in ("answer", "summary") and not events and not due
                and not items and not first):
            return owner.say("Nothing to look at: no finished work of its own, no new mail, "
                             "nothing due, no answer from ‹owner›, and nothing a duty found"
                             + (f" on “{work.title}”" if work is not None else "") + ".",
                             str(holder.user_id)), 0.0
        return "", 0.0

    async def _full(self, who, row, cfg: dict, trigger: str, work=None, asked=None,
                    items: list | None = None) -> int:
        """A beat with something to do: its brief written fresh, and one background job started
        on it (`rouh/heartbeat_jobs.py`), waited for under the beat lock, stopped at its limit
        or the daily cap. No chat is sent anywhere. Its row id."""
        from . import heartbeat_jobs

        work_id = work.id if work is not None else None
        events = await asyncio.to_thread(
            quests.take_events if work is not None else _take_events, work or row)
        if asked is not None:
            events = list(asked.events or []) + events
        items = list(items or [])
        subjects = heartbeat_jobs.subjects_of(events, items, work)
        found = [{"kind": "duty", "at": time.time(), "what": it["what"], "duty": it["duty"],
                  **({"subject": it["subject"]} if it.get("subject") else {})} for it in items]
        beat_id = await asyncio.to_thread(_beat_row, who, trigger, events + found,
                                          status="running", work_id=work_id,
                                          beat_id=asked.id if asked is not None else None,
                                          subjects=subjects)
        if items:
            # Handed to this beat: never found again as new (`heartbeat_jobs.probe`).
            await asyncio.to_thread(heartbeat_jobs.mark_handled, row, [it["key"] for it in items])
        started = time.time()
        await self._changed()
        number = await asyncio.to_thread(
            lambda: _models().HeartbeatBeat.objects.filter(
                **_whose(who), work_id=work_id).exclude(status="skipped").count())
        spent_today = await asyncio.to_thread(spend, row, _midnight())
        phone = bool(self.phone and self.phone.configured())
        records = await asyncio.to_thread(heartbeat_jobs.records_for, str(who.user_id),
                                          str(who.org_id), subjects)
        if work is not None:
            waiting_rows = await asyncio.to_thread(waiting, who, work.id)
            cash = await asyncio.to_thread(quests.money, work)
            # In a thread: the note reads the waiting approvals' decision numbers.
            note = await asyncio.to_thread(
                note_for_work, work, row, cfg, events, trigger, number=number,
                waiting_rows=waiting_rows, spent_today=spent_today, cash=cash, phone=phone,
                records=records)
            if trigger == "due":
                await asyncio.to_thread(quests.save, work, due_at=0, due_what="")
        else:
            waiting_rows = await asyncio.to_thread(waiting, who)
            # What was told about a model company failing goes once its requests work again,
            # so no beat reads it as still true and a new failure is told (`provider_check`).
            from . import provider_check

            if await asyncio.to_thread(provider_check.forget_over, who.user_id, who.org_id):
                row = await asyncio.to_thread(state_of, who) or row
            works = await asyncio.to_thread(
                lambda: [quests.line(w) for w in quests.all_of(who)])
            note = await asyncio.to_thread(
                note_for_duties, row, cfg, events, trigger, number=number,
                waiting_rows=waiting_rows, spent_today=spent_today, works=works, phone=phone,
                items=items, records=records)
            if trigger == "due":
                await asyncio.to_thread(_save, row, due_at=0, due_what="")
        # The brief, with the owner's name written in: it leaves Rouh for the job.
        note = await asyncio.to_thread(owner.say, note, who)
        session = f"heartbeat-beat-{beat_id}"
        if trigger in CHECKED:
            slept = await self._wake_check(who, session, note, beat_id, started)
            if slept:
                return beat_id
        title = (f"{heartbeat_jobs.TITLE} {number}"
                 + (f", quest {work.task_number}" if work is not None and work.task_number else ""))
        status, problem, run_id = "done", "", ""
        ended = asyncio.Event()
        try:
            got = await heartbeat_jobs.start(who, brief=note, title=title, work_id=work_id)
            run_id = str(got.get("id") or "")
            if not run_id:
                raise RuntimeError("nothing took the job")
        except Exception as exc:  # noqa: BLE001 - written on the beat
            log.exception("a heartbeat beat's job could not be started")
            status, problem = "failed", f"Its job could not start: {exc}"
            await asyncio.to_thread(quests.put_back if work is not None else _put_back,
                                    work or row, events)
        if run_id:
            self.beat_runs[run_id] = ended
            await asyncio.to_thread(
                lambda: _models().HeartbeatBeat.objects.filter(id=beat_id).update(run_id=run_id))
            await self._changed()

            async def over_cap() -> str:
                cap = Decimal(row.daily_cap or 0)
                spent = await asyncio.to_thread(spend, row, _midnight())
                return (f"Stopped at the daily cap: {_dollars(spent)} spent of {_dollars(cap)}."
                        if spent >= cap else "")
            try:
                how, why = await heartbeat_jobs.wait(run_id, ended, over_cap=over_cap)
            finally:
                self.beat_runs.pop(run_id, None)
            if how in ("limit", "cap", "waiting"):
                status, problem = "failed", why
                if heartbeat_jobs.hooks.stop is not None:
                    with contextlib.suppress(Exception):
                        await heartbeat_jobs.hooks.stop(run_id)
            elif how == "failed":
                status, problem = "failed", "Its job failed."
            await asyncio.to_thread(heartbeat_jobs.mark_seen, run_id)
        # The log of requests is written by a thread of its own: a moment for the last row.
        await asyncio.sleep(1.5)
        cost = await asyncio.to_thread(_chat_spend, session, str(who.user_id), started - 1)
        if run_id:
            _state, run_cost = await asyncio.to_thread(heartbeat_jobs.run_state, run_id)
            cost += Decimal(str(run_cost or 0))
        mine = await asyncio.to_thread(
            lambda: _models().HeartbeatBeat.objects.filter(id=beat_id).first())
        outcome = (mine.outcome if mine is not None else "") or "nothing"
        said = (mine.said if mine is not None else "") or ""
        if outcome == "nothing":
            # An empty beat leaves only its status and why, and no text anywhere.
            problem = problem or " ".join(said.split())[:300]
            said = ""
        await asyncio.to_thread(
            lambda: _models().HeartbeatBeat.objects.filter(id=beat_id).update(
                status=status, reason=problem[:600], outcome=outcome, said=said[:2000],
                cost=cost, finished_at=time.time()))
        if work is not None:
            await asyncio.to_thread(quests.save, work, last_full_at=time.time())
        else:
            await asyncio.to_thread(_save, row, last_full_at=time.time())
        log.info("heartbeat beat %s (%s%s): job %s, %s, %s, cost %s", beat_id, trigger,
                 f", work {work_id}" if work_id else "", run_id or "none", status, outcome, cost)
        from . import events as eventlog

        eventlog.emit("schedule.ran", who=who, actor="rouh", source="scheduler",
                      object_type="work", object_id=f"quest {work_id}" if work_id else "heartbeat",
                      duration_ms=(time.time() - started) * 1000,
                      props={"outcome": str(status)[:40], "trigger": str(trigger)[:40],
                             "beat_id": beat_id})
        await self._changed()
        return beat_id

    async def _wake_check(self, who, chat: str, note: str, beat_id: int, started: float) -> bool:
        """The first step of a beat: whether the decision needs asking at all.

        True when the check said nothing needs attention, and the beat is written down as
        skipped with its reason and cost; False when the decision is to be asked - the
        check woke it, is off, or could not answer, which never costs a beat.
        """
        from . import modeldefaults
        from .config import model_name

        model = await asyncio.to_thread(modeldefaults.use_model, "heartbeat_check",
                                        str(who.org_id) or None)
        if not model or model == modeldefaults.OFF:
            return False
        try:
            wake, why = await asyncio.wait_for(wake_check(who, chat, note), CHECK_SECONDS)
        except Exception as exc:  # noqa: BLE001 - the decision is asked instead
            log.warning("the heartbeat's wake-up check on %s could not answer (%s); asking "
                        "the decision", model, exc)
            return False
        if wake:
            log.info("heartbeat beat %s: the wake-up check (%s) woke the decision: %s",
                     beat_id, model, why)
            return False
        await asyncio.sleep(1.5)        # the log of requests is written by a thread of its own
        cost = await asyncio.to_thread(_chat_spend, chat, str(who.user_id), started - 1)
        reason = (f"The wake-up check ({model_name(model)}) found nothing that needs a "
                  f"decision: {why or 'nothing new'}")
        await asyncio.to_thread(
            lambda: _models().HeartbeatBeat.objects.filter(id=beat_id).update(
                status="skipped", reason=reason[:600], outcome="nothing", cost=cost,
                finished_at=time.time()))
        log.info("heartbeat beat %s: %s", beat_id, reason)
        await self._changed()
        return True

    async def _chat(self, row) -> str:
        """The Heartbeat chat, made the first time and again if it was deleted."""
        chat = row.chat_id
        if not await self._exists(chat):
            chat = await self.new_chat(CHAT_TITLE)
            await asyncio.to_thread(_save, row, chat_id=chat)
        else:
            from . import conversations

            await asyncio.to_thread(conversations.retitle, chat, OLD_CHAT_TITLE, CHAT_TITLE)
        CHATS.add(chat)
        return chat

    @staticmethod
    async def _exists(chat: str) -> bool:
        if not chat:
            return False
        from . import conversations

        return await asyncio.to_thread(lambda: conversations.store().get_chat(chat) is not None)

    async def _changed(self) -> None:
        if self.changed is not None:
            with contextlib.suppress(Exception):
                await self.changed()

    async def next_beat(self, in_minutes, why: str) -> str:
        beat = BEAT.get()
        if beat is None:
            return "heartbeat_next is only for a beat."
        try:
            minutes = int(float(in_minutes))
        except (TypeError, ValueError):
            return "in_minutes is a number of minutes."
        minutes = max(NEXT_LEAST, min(NEXT_MOST, minutes))
        at = time.time() + minutes * 60
        what = " ".join(str(why or "").split())[:300]
        m = _models()
        if beat.work_id is not None:
            await asyncio.to_thread(
                lambda: m.LongWork.objects.filter(
                    user_id=beat.user_id, org_id=beat.org_id, id=beat.work_id)
                .update(due_at=at, due_what=what, updated_at=time.time()))
        else:
            await asyncio.to_thread(
                lambda: m.HeartbeatState.objects.filter(user_id=beat.user_id, org_id=beat.org_id)
                .update(due_at=at, due_what=what, updated_at=time.time()))
        self.poke()
        return f"Your next beat is set for {clock.clock(at)}, in {minutes} minutes."

    async def thread(self, thread_id: str) -> str:
        beat = BEAT.get()
        if beat is None:
            return "heartbeat_thread is only for a beat."
        thread_id = str(thread_id or "").strip()
        if not re.fullmatch(r"[0-9a-fA-F]{8,40}", thread_id):
            return "thread_id is the Gmail thread's id, as read_mail gives it."
        await asyncio.to_thread(_own_add, beat, "threads", thread_id)
        return "Marked as yours: new mail in it wakes " + (
            "a beat on this quest." if beat.work_id is not None else "the heartbeat.")

    async def record(self, subject: str, text: str, title: str = "") -> str:
        """One line of what this beat did about one subject, on that subject's own record: the
        next beat about it is handed it, and no beat about anything else is
        (`heartbeat_jobs.write_record`)."""
        beat = BEAT.get()
        if beat is None:
            return "heartbeat_record is only for a beat."
        from . import heartbeat_jobs

        return await asyncio.to_thread(heartbeat_jobs.write_record, beat.user_id, beat.org_id,
                                       subject, text, beat_id=beat.id, title=str(title or ""))

    async def reported(self, run: str, text: str = "") -> str:
        """A finished run this beat read and dealt with: marked reported, so no duty finds it
        again, with a line on its record when one is given."""
        beat = BEAT.get()
        if beat is None:
            return "heartbeat_reported is only for a beat."
        from . import heartbeat_jobs

        run = str(run or "").strip()
        if not run or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", run):
            return "run is the run's id, as one_runs or check_tasks gives it."
        row = await asyncio.to_thread(state_of, _Who(beat.user_id, beat.org_id))
        if row is None:
            return "There is no heartbeat here."
        # Never quietly: a run that came from a conversation which was never told about it is
        # told there first, by the same report its end would have given (`OneLander.
        # tell_unreported`). On 5 December 2026 a beat marked run 3fd049d1 reported, an hour
        # after it had stopped 90 seconds in, and its chat never heard a word.
        said = await _tell_if_untold(run)
        if said is None:
            return (f"Run {run} was not marked reported: the chat it came from was never told about "
                    "it, and the one program is not answering, so it cannot be told now. Call this "
                    "again at a later beat.")
        await asyncio.to_thread(heartbeat_jobs.mark_handled, row,
                                [f"unreported:{run}", f"reported:{run}"])
        if str(text or "").strip():
            await asyncio.to_thread(heartbeat_jobs.write_record, beat.user_id, beat.org_id,
                                    heartbeat_jobs.subject("run", run), text, beat_id=beat.id)
        if said:
            return (f"Run {run} had never been reported in the chat it came from: {said}. "
                    "It is marked reported: no duty brings it up again.")
        return f"Run {run} is marked reported: no duty brings it up again."


async def _tell_if_untold(run_id: str) -> str | None:
    """Tell the chat a run came from about it, when nothing of its report was ever said there.

    What was said, or "": for a run with no chat of its own (its report stays on the run,
    `runs.report_stays`), one already told (`job_phone.told`), one still going, or where
    Rouh is not attached to the one program. None when the program did not answer, so the
    chat is still untold. Never raises."""
    from . import job_phone, runs
    from .one_client import OneUnavailable

    try:
        if await asyncio.to_thread(runs.report_stays, run_id):
            return ""
        if await asyncio.to_thread(job_phone.told, run_id):
            return ""
        from .runtime import OneFeed

        lander = getattr(OneFeed, "lander", None)
        if lander is None or not hasattr(lander, "tell_unreported"):
            return ""
        return await lander.tell_unreported(run_id)
    except OneUnavailable:
        log.warning("run %s's chat is still untold: the one program does not answer", run_id)
        return None
    except Exception:  # noqa: BLE001 - marking it still goes on
        log.exception("could not tell run %s's chat about it", run_id)
        return ""
