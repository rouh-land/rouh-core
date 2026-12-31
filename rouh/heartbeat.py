"""The heartbeat: a turn of Rouh's that nobody asked for. General, part of Rouh's arsenal.

Petar, 5 October 2026, first: "Build a heartbeat for Rouh: a turn that nobody asked
for, so that Rouh can keep a long experiment going on its own." And then, the same
day: "Heartbeat is the functionality you have to have in general. It has nothing to do
with the money project/experiment. Heartbeat is yet another functionality that we are
adding to the arsenal. Experiment is yet another thing I am testing you with that uses
the full arsenal. But those two are separate."

So the heartbeat is Rouh's own unprompted turn, with duties of its own, and it carries
quests (`rouh/quests.py`), the long-running work it does for the owner. Nothing of any one quest is kept here.

**Every beat is a background job** since 18 November 2026 (Petar, task 182, step 182-08 found
why): until then a beat was a turn in one Heartbeat chat that was sent whole every time, so each
beat re-sent all the beats before it, and a blank Rouh beat four times a day with nothing to do.
Now code decides whether there is anything to do, and only then does a beat start a Claude Code
or Codex job (`rouh/heartbeat_jobs.py`), fresh, from a written brief, with no chat behind it:
what happened, the records of only the subjects it is about, the one ledger of what the owner
was told, what waits on them, its duties and what it may do. The job reaches the heartbeat's own
tools through the `rouh` MCP server, held to exactly the rules below (`job_gateway`, scope
`beat`). The Heartbeat chat is kept as the history it is, and is never sent anywhere again.

Task 47 found that nothing woke Rouh on a timer, and recommended OpenClaw's design, which
is this one: events are the main trigger and a timer the backstop; whether a beat is worth
a model call at all is decided in code first; and a beat may note something silently for
the next real turn rather than speak.

**Its settings** (`config_of`, the Heartbeat page's Settings at `/anatomy/behaviour/heartbeat/settings`, the
`heartbeat` tool): on or off; the interval; working hours, in which the timer beats, and
quiet hours, in which nothing beats at all, both on the owner's clock (`clock.person`); what
wakes it - the timer, finished jobs and runs, new mail in Rouh's own inbox - with the
flood guard; the skips, checked in code; a daily cap on its own model spend across every
beat; messaging limits; and its duties, an editable list with each on or off, and free
text.

**Two kinds of beat.** A beat on its duties runs in its own chat, Heartbeat. A beat on a
quest runs in that quest's own chat, with the quest's standing brief; the duty `work`
decides whether the heartbeat works on quests at all, and each quest's own switch
(carried) whether on that one. Every beat and every approval says which duty or which
quest raised it.

**Triggers.** A timer, every `interval_minutes` within working hours. Events: a run
finishing - an assistant job, a delegated task, an improve_myself worker, a run of the one
program (`run_finished`) - new mail in Rouh's own inbox (`mail_arrived`), and the owner
answering the approval queue (`answer`). A run or a mail thread a quest started
is that quest's event and wakes a beat on it. Events wake it at most once every
`flood.gap_seconds` and `flood.most` times in `flood.window_minutes`; the rest wait and
are handed to the next beat together. And the daily summary's time, when that is a
message worth sending. And Check now on a quest, from its page or its goal's map
(`questcheck.ask`): one beat on it, queued as a row of its own under a lock so a double
press makes one, run even in quiet hours and never a resume; what happens next on a quest
is worked out in `rouh/questcheck.py`, from the same state this loop acts on.

**On or Off, and paused.** Whether this Rouh has a heartbeat at all is a setting of what Rouh
keeps and runs (`lean`, item `heartbeat`, task 185): Off on every new install, On on the Creator
Rouh, and kept On as its own choice on a Rouh that had one when the setting came (migration 0257).
It has two places to change it, its Settings here and Anatomy, Meta, What Rouh keeps and runs,
and one value. Off, nothing beats by itself: no timer, no event, no due time, no summary, and an
event that arrives is not kept for later (`is_off`, `lean.HEARTBEAT_OFF`). A yes in its queue still
runs exactly what was queued, a job's request still reaches the owner, and Beat now and a quest's
Check now still run one beat when pressed, as while paused. Pause is the temporary hold of a
heartbeat that is On: it keeps the events for when it is resumed.

**Skipped in code, with the reason written down** (`Heartbeat._skip_because`): off; paused; in
quiet hours; a turn of Rouh's already running; today's spend at the daily cap; for a
quest, paused, not carried, before its start, after its end or its budget spent; no duty
on; or nothing new since the last beat with a full beat less than `skip.nothing_new_hours`
ago.

**How a beat ends** (`heartbeat_end`): with nothing; with a silent note, kept for Rouh's
next real turn with the owner and capped in size (`NOTES_MOST`, `prompt_block`); or with a
Telegram, only for what the owner ticked as worth a message, within the limits an hour and a
day, and kept back in their quiet hours for messages and sent when they end.

**What it may do by itself is decided here, in code** (`check`, read by
`tools.ToolRegistry.definitions` and `.call` for every turn that `held`): research
(`FREE`), reading Rouh's own mail, calendar, goals and runs, starting assistant jobs and
runs and steering the ones it started, marking and labelling mail in Rouh's own inbox,
mailing the owner themselves and, in a beat on a quest, the trusted contacts who decide for or
edit it, from Rouh's own inbox (`_mail_refusal`), private Docs and Drive files, its own goal steps, Stripe's reads,
Stripe products, prices and links and the card for a quest only, and the live
browser up to the last button (`protected.commit_step`). Everything else is refused, and
goes to the approval queue (`heartbeat_ask`) to run exactly as queued, and only on the owner's
yes (`answer`). What it reads never widens any of this.

**Whose.** One heartbeat per person, the install's owner (`telegram.phone_owner`), and
every row is keyed and queried by `org_id` and `user_id`.

**Where it is.** This file is the loop, the beats and what they call, and the owner's controls
(`Heartbeat`), and is where the rest of Rouh finds everything of the heartbeat's. Beside it:
its settings and hours (`heartbeat_settings.py`), what a beat may do by itself
(`heartbeat_policy.py`), its rows, spend and approval queue (`heartbeat_rows.py`), what a beat
is told and the notes it leaves (`heartbeat_notes.py`), the Heartbeat page (`heartbeat_page.py`)
and the job a beat runs as (`heartbeat_jobs.py`).
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from decimal import Decimal, InvalidOperation
from typing import Awaitable, Callable

from . import clock, owner, questcheck, quests
from .heartbeat_notes import (  # noqa: F401 - named here for the rest
    NOTE_EACH, NOTE_HEAD, _event_line, _keep_note, note_for_duties, note_for_work, prompt_block, wake_check)
from .heartbeat_page import view
from .heartbeat_policy import (  # noqa: F401 - named here for the rest
    APPROVED, BEAT, CHATS, CONTROL, OWN, STARTS, TURN_NOTE, Beat, _mail_refusal, _owners, check, current_work, held,
    job_beat, keep_beat, noted, offered, refused, saw, sent_in)
from .heartbeat_rows import (  # noqa: F401 - named here for the rest
    OFF_SAID, RULE_STATE, _add_event, _beat_row, _chat_spend, _dollars, _looked, _midnight, _models, _name_of,
    _numbers_of, _own_add, _put_back, _save, _state_own_add, _take_events, _Who, _whose, answer_as_decision,
    approval_ids_of, approval_line, beat_address, beat_chats, beat_reserve, cap_reached, cap_state,
    decision_holding, decision_numbers_of, delete_approvals, ensure, is_off, own_thread, queue, skipped, spend,
    state_of, waiting, was_deleted)
from .heartbeat_settings import (  # noqa: F401 - named here for the rest
    DEFAULT_INTERVAL, TELL_WHY, WORK_DUTY, _int_of, _mins, config_of, config_patch, duty_label, duty_on, until,
    within)

log = logging.getLogger("rouh.heartbeat")

#: The heartbeat's own page, its Today view (`heartbeatpage.js`); its beats are at
#: `/anatomy/behaviour/beats` and its settings at `/anatomy/behaviour/heartbeat/settings`.
HOME = "/anatomy/behaviour/heartbeat"

#: What the chat its own duties are done in is called.
CHAT_TITLE = "\U0001f493 Heartbeat (Background checks)"
#: What it was called before the plain name was added after it (task 232, 13 December 2026).
OLD_CHAT_TITLE = "\U0001f493 Heartbeat"

#: A busy Rouh is looked at again this soon.
BUSY_AGAIN = 180.0
#: How far apart a beat may set its own next one (`heartbeat_next`).
NEXT_LEAST, NEXT_MOST = 5, 24 * 60
#: The most of what it told the owner it keeps, so it never tells them twice.
TOLD_MOST = 200

TRIGGERS = ("timer", "event", "due", "now", "answer", "summary")

#: The beats the wake-up check reads first, when a model is picked for it. Petar, 5
#: October 2026 (fr_74d5e6383c34): "if possible split the heartbeat between first wake up
#: call and if something is present make a decision with a second action, that can be
#: different model." So a beat is two steps: a small model reads the note the beat would
#: be handed and says whether anything in it needs attention, and only then is the
#: decision - the beat's own turn - asked, with a model of its own. Both are picked on
#: the Models page (`modeldefaults.USES`: heartbeat_check, heartbeat_decide). A beat
#: the owner asked for, their answer, something set to come due and the daily summary always
#: need the decision, so the check reads only the timer's and the events'.
CHECKED = ("timer", "event")
#: The check reads the note and answers in a line; it is never waited on for long, and
#: when it cannot answer the beat goes on to the decision, so nothing is missed.
CHECK_SECONDS = 60.0
ENDINGS = ("nothing", "note", "telegram")


# --- the loop ---------------------------------------------------------------------------------


def _in_brief(who) -> bool:
    """Whether the daily summary goes into this person's morning brief: it is on, so nothing sends it."""
    from . import morning_brief

    return bool(morning_brief.settings_of(_Who(str(who.user_id), who.org_id or ""))["on"])


class Heartbeat:
    """What wakes Rouh with nobody asking: the timer, the events, and each beat.

    Handed Rouh's running pieces by runtime.py, as the timekeeper is, so this
    file stands up with nothing else running: `start_turn(chat, note)` starts
    a turn of Rouh's own and hands it back, `busy()` names a chat being answered
    or "", `owner()` is the install's owner, `new_chat(title, task_id="")` makes a
    chat, owned by that task when one is named (a quest's),
    `call_tool(who, name, args, chat)` runs one tool as the owner would, and `phone` is the
    Telegram bot.
    """

    def __init__(self, *, start_turn: Callable[[str, str], Awaitable],
                 busy: Callable[[], str], owner: Callable[[], object],
                 new_chat: Callable[..., Awaitable[str]],
                 call_tool: Callable[..., Awaitable[str]] | None = None,
                 phone=None, public_url: str = "", cancel: Callable[[str], Awaitable] | None = None,
                 changed: Callable[[], Awaitable] | None = None):
        self.start_turn = start_turn
        self.busy = busy
        self.owner = owner
        self.new_chat = new_chat
        self.call_tool = call_tool
        self.phone = phone
        self.public_url = (public_url or "").rstrip("/")
        self.cancel = cancel
        self.changed = changed
        self.task: asyncio.Task | None = None
        self.wake = asyncio.Event()
        self.asked_now = False
        self.lock = asyncio.Lock()
        self.jobs: set[asyncio.Task] = set()
        #: When a busy Rouh, or one at its cap, is looked at again.
        self.retry_at = 0.0
        #: The beat jobs running now, by run id: set when the run says it ended (`run_finished`).
        self.beat_runs: dict[str, asyncio.Event] = {}
        #: Something a duty looks for may have appeared (a run now waits on the owner): the
        #: next tick looks in code at once rather than at the timer's time (`look_soon`).
        self.look_now = False

    # --- running -------------------------------------------------------------------

    def start(self) -> None:
        global LIVE
        LIVE = self
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self._loop(), name="heartbeat")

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

    async def _work_chat(self, work) -> str:
        """A quest's own chat, owned by its task, made at its first beat and again if it was
        deleted."""
        chat = work.chat_id
        if not await self._exists(chat):
            chat = await self.new_chat(f"{quests.CHAT_MARK} {work.title}"[:120], work.task_id)
            await asyncio.to_thread(quests.save, work, chat_id=chat)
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

    async def ask(self, *, tool: str, args, what: str, to_whom: str, why: str, cost: str,
                  blocking: bool, known: Callable[[str], bool], duty: str = "") -> str:
        beat = BEAT.get()
        if beat is None:
            return "heartbeat_ask is only for a beat."
        tool = str(tool or "").strip()
        if tool and not known(tool):
            return f"There is no tool called {tool}. Leave tool out for a decision with nothing to run."
        if tool in OWN or tool in CONTROL:
            return "That is the heartbeat's own tool, and is not queued."
        if args is not None and not isinstance(args, dict):
            return "args is an object: exactly the arguments the tool will be called with."
        missing = [k for k, v in (("what", what), ("why", why), ("cost", cost)) if not str(v or "").strip()]
        if missing:
            return "Say " + ", ".join(missing) + ": ‹owner› is told exactly that."
        from . import mail_sends

        sends, judged = mail_sends.as_send(tool, args or {})
        if sends == "send_mail" and not await asyncio.to_thread(
                _mail_refusal, (beat.user_id, beat.org_id), beat.work_id, judged):
            return ("Not queued: this mail needs nobody's yes. It goes from Rouh's own inbox to "
                    "the people you work with on this quest, about it, so send it yourself with "
                    f"{tool} now, exactly as you would have queued it, keeping to the quest's "
                    "own rules on when and how often.")
        duty = str(duty or "").strip()
        ident = await asyncio.to_thread(
            queue, beat, (beat.user_id, beat.org_id), tool=tool, args=args or {},
            what=str(what).strip(), to_whom=str(to_whom or "").strip(), why=str(why).strip(),
            cost=str(cost).strip(), blocking=bool(blocking), duty=duty)
        await self._changed()
        number = (await asyncio.to_thread(_numbers_of, beat.user_id, beat.org_id,
                                          [ident])).get(str(ident))
        queued = f"Queued as Decision {number}" if number else "Queued"
        if beat.work_id is not None and not tool:
            from . import delegation

            decides = await asyncio.to_thread(delegation.work_line, beat.user_id, beat.org_id,
                                              quest_id=str(beat.work_id))
            if decides:
                return (f"{queued}, for the person who decides for this quest, who is "
                        "emailed it with its decision's number. Do not tell ‹owner›'s phone for it; the next "
                        "beat hears the answer.")
        return (f"{queued}. Nothing runs until ‹owner› says yes; on a yes exactly this "
                "runs and nothing else, and the next beat hears the answer. If ‹he› should know "
                + (f"now, end with heartbeat_end how \"telegram\" reason \"needs_yes\" approvals [{number}]."
                   if number else "now, end with heartbeat_end how \"telegram\" reason \"needs_yes\"."))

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

    # --- the owner's controls -------------------------------------------------------------

    async def pause(self, who) -> str:
        row = await asyncio.to_thread(ensure, who)
        await asyncio.to_thread(_save, row, state="paused")
        await self._changed()
        if await asyncio.to_thread(is_off, who):
            return ("The heartbeat is paused. It is also off on this Rouh, so nothing beats by "
                    "itself either way.")
        return "The heartbeat is paused. Nothing beats until it is resumed."

    async def resume(self, who) -> str:
        row = await asyncio.to_thread(ensure, who)
        await asyncio.to_thread(_save, row, state="on")
        self.retry_at = 0.0
        self.poke()
        await self._changed()
        if await asyncio.to_thread(is_off, who):
            return ("The pause is lifted, but the heartbeat is off on this Rouh, so nothing beats "
                    "by itself until it is turned on in Heartbeat (Background checks), Settings.")
        return (f"The heartbeat is on again, every {row.interval_minutes} minutes in working "
                "hours, with events in between.")

    def setting_changed(self) -> None:
        """Its On / Off was changed (`lean`): the loop looks again now rather than in ten minutes."""
        self.retry_at = 0.0
        self.poke()

    async def now(self, who) -> str:
        await asyncio.to_thread(ensure, who)
        self.asked_now = True
        self.poke()
        return ("A beat on the heartbeat's duties is starting now, as a background job of its "
                "own; it is on the orb and on the Beats page.")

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

    async def settings(self, who, changes: dict) -> str:
        """Change any of its settings: interval_minutes, daily_cap, and the parts of `config`."""
        row = await asyncio.to_thread(ensure, who)
        changes = changes if isinstance(changes, dict) else {}
        fields, said = {}, []
        if changes.get("interval_minutes") not in (None, ""):
            minutes = _int_of(changes["interval_minutes"], "The interval in minutes", 5, 24 * 60)
            fields["interval_minutes"] = minutes
            said.append(f"every {minutes} minutes")
        if changes.get("daily_cap") not in (None, ""):
            try:
                cap = Decimal(str(changes["daily_cap"]).strip().lstrip("$")).quantize(Decimal("0.01"))
            except (InvalidOperation, TypeError, ValueError):
                raise ValueError("daily_cap is a number of dollars, such as 3.") from None
            if not Decimal("0") <= cap <= Decimal("100"):
                raise ValueError("The daily cap is between 0 and 100 dollars.")
            fields["daily_cap"] = cap
            said.append(f"a daily cap of {_dollars(cap)}")
        parts = {k: changes[k] for k in ("hours", "wakes", "flood", "skip", "messages",
                                         "duties", "extra") if k in changes}
        if parts:
            # Kept with the owner's name written in: a duty starts as `DUTIES` says it, with marks.
            fields["config"] = owner.say_all(config_patch(config_of(row), parts), str(row.user_id))
            said += [{"hours": "its hours", "wakes": "what wakes it", "flood": "its flood guard",
                      "skip": "its skips", "messages": "its messaging limits",
                      "duties": "its duties", "extra": "your own words"}[k] for k in parts]
        if not fields:
            raise ValueError("Say what to change: interval_minutes, daily_cap, hours, wakes, "
                             "flood, skip, messages, duties or extra.")
        await asyncio.to_thread(_save, row, **fields)
        self.retry_at = 0.0
        self.poke()
        await self._changed()
        return "Saved: " + (", ".join(said[:-1]) + " and " + said[-1] if len(said) > 1
                            else said[0]) + "."

    async def answer(self, who, approval_id, yes: bool, *, on: str, words: str = "") -> str:
        """The owner's yes or no to one entry of the queue. On a yes exactly the queued action runs.

        An entry a background job queued through Rouh's gateway (`job_gateway.DUTY`) is the job's,
        not a beat's: the jobs that asked are told the answer, with `words` if the owner gave any,
        and no beat is woken for it (`job_gateway.answered`)."""
        m = _models()
        try:
            ident = int(str(approval_id).strip().lstrip("#"))
        except (TypeError, ValueError):
            return "Which one? Give its number."
        row = await asyncio.to_thread(
            lambda: m.HeartbeatApproval.objects.filter(**_whose(who), id=ident).first())
        if row is None:
            if await asyncio.to_thread(was_deleted, who, ident):
                return f"Approval #{ident} no longer exists: it was deleted. Nothing was done."
            return f"There is no heartbeat approval #{ident}."
        name = await asyncio.to_thread(_name_of, row)
        if row.state != "waiting":
            return f"{name} was already answered: {row.state}."
        now = time.time()
        won = await asyncio.to_thread(
            lambda: m.HeartbeatApproval.objects.filter(id=row.id, state="waiting").update(
                state="yes" if yes else "no", answered_on=on, answered_at=now))
        if not won:
            if await asyncio.to_thread(was_deleted, who, ident):
                return f"Approval #{ident} no longer exists: it was deleted. Nothing was done."
            return f"{name} was already answered."
        result, state = "", "yes" if yes else "no"
        if yes and row.tool:
            if self.call_tool is None:
                result, state = "Nothing here can run it.", "failed"
            else:
                chat = ""
                work = (await asyncio.to_thread(quests.get, who, row.work_id)
                        if row.work_id is not None else None)
                if work is not None:
                    chat = work.chat_id
                # A job's call keeps its undo steps, for What Rouh did when the switch to
                # Unrestricted let it through (`unrestricted.ran_released`).
                from . import unrestricted

                steps: list = []
                kept = (unrestricted.UNDO.set(steps) if str(row.duty or "").startswith("job:")
                        else None)
                try:
                    result = str(await self.call_tool(who, row.tool, dict(row.args or {}), chat))
                except Exception as exc:  # noqa: BLE001 - written on the entry
                    log.exception("approved heartbeat action #%s failed", ident)
                    result, state = f"It failed: {type(exc).__name__}: {exc}", "failed"
                finally:
                    if kept is not None:
                        unrestricted.UNDO.reset(kept)
                if kept is not None:
                    await asyncio.to_thread(unrestricted.ran_released, row, state=state,
                                            result=result, steps=steps)
            await asyncio.to_thread(
                lambda: m.HeartbeatApproval.objects.filter(id=row.id).update(
                    state=state, result=result[:4000]))
        from . import job_gateway

        if job_gateway.is_jobs(row):
            await job_gateway.answered(row, state, result, words)
        else:
            said = {"yes": "yes", "no": "no", "failed": "yes, and it failed"}[state]
            # Kept with the beat's events, so the name is written in, not a mark.
            await self.event("answer", owner.say(f"‹owner› answered {name} ({row.what[:200]}): "
                                                 f"{said}." + (f" It answered: "
                                                               f"{' '.join(result.split())[:300]}"
                                                               if result else ""),
                                                 str(row.user_id)),
                             approval=ident, work_id=row.work_id)
        await self._changed()
        hears = "the job that asked is told" if job_gateway.is_jobs(row) else "the heartbeat will hear it"
        if not yes:
            return f"{name}: no. Nothing was done, and {hears}."
        if state == "failed":
            return f"{name}: yes, but it could not run: {result[:300]}"
        return (f"{name}: yes. " + (f"It ran, and answered: {' '.join(result.split())[:300]}"
                                      if row.tool else f"Nothing runs; {hears}."))

    async def settle_by_rule(self, who) -> list[int]:
        """Run, once, each waiting approval a beat on its quest may now do by itself, and say so
        on it as the rule's and never as ‹owner›'s yes (state "rule", `RULE_STATE`).

        A mail queued before a beat could write to the people it works with on a quest
        (`_mail_refusal`) waits for no answer: it goes exactly as queued, from Rouh's own
        inbox. A quest paused, or a mail its gate would still refuse, is left waiting."""
        if self.call_tool is None:
            return []
        from . import mail_sends

        m = _models()
        # bounded: one person's emails still waiting for their yes, a handful
        rows = await asyncio.to_thread(lambda: list(m.HeartbeatApproval.objects.filter(
            **_whose(who), state="waiting", tool__in=("send_mail", "rouh_mail"), work_id__isnull=False)
            .order_by("id")))
        done = []
        for row in rows:
            work = await asyncio.to_thread(quests.get, who, row.work_id)
            if work is None or getattr(work, "state", "on") != "on":
                continue
            sends, judged = mail_sends.as_send(row.tool, dict(row.args or {}))
            if sends != "send_mail" or await asyncio.to_thread(
                    _mail_refusal, (str(who.user_id), str(who.org_id)), row.work_id, judged):
                continue
            won = await asyncio.to_thread(
                lambda: m.HeartbeatApproval.objects.filter(id=row.id, state="waiting").update(
                    state=RULE_STATE, answered_on="rule", answered_at=time.time()))
            if not won:
                continue
            ok = True
            try:
                result = str(await self.call_tool(who, row.tool, dict(row.args or {}),
                                                  work.chat_id))
            except Exception as exc:  # noqa: BLE001 - written on the entry, never tried again
                log.exception("heartbeat approval #%s, allowed by the rule, failed", row.id)
                result, ok = f"It failed: {type(exc).__name__}: {exc}", False
            await asyncio.to_thread(
                lambda: m.HeartbeatApproval.objects.filter(id=row.id).update(result=result[:4000]))
            log.info("heartbeat approval #%s ran by the rule (%s): %s", row.id,
                     "ok" if ok else "failed", " ".join(result.split())[:200])
            name = await asyncio.to_thread(_name_of, row)
            await self.event("answer", f"{name} ({row.what[:200]}) needed nobody's yes: it is "
                             "mail from Rouh's own inbox to the people you work with on this "
                             "quest, about it, so it "
                             + ("went exactly as queued." if ok else
                                "was tried exactly as queued, and failed.")
                             + (f" It answered: {' '.join(result.split())[:300]}" if result
                                else ""), approval=row.id, work_id=row.work_id)
            done.append(row.id)
        if done:
            await self._changed()
        return done

    async def delete_approvals(self, who, ids) -> str:
        """Delete waiting approvals for good (`delete_approvals`), and tell the open pages."""
        said = await asyncio.to_thread(delete_approvals, who, ids)
        await self._changed()
        return said

    async def phone_words(self, who, text: str) -> str | None:
        """What the owner wrote on Telegram, when it is for the heartbeat: the reply to send, else None.

        "Pause the heartbeat", "resume the heartbeat", and "yes 351" / "no 351" for the queue,
        by the decision's number.
        Done here, in code, and not left to a turn's reading of it.
        """
        words = " ".join(str(text or "").split()).strip()
        if not words or len(words) > 120:
            return None
        low = words.lower().rstrip(".!")
        # "yes 42", "yes #42", "yes decision 42": the approval's decision, by its number
        # (`decision_numbers`), the only number he is shown. Until 29 October 2026 a bare
        # number here was the queue's own id, so "yes 16" meant Decision 351.
        found = re.fullmatch(r"(yes|no|y|n)[\s,:#]+(.+?)(?:[\s,]+(confirm(?:ed)?))?", low)
        if found:
            from . import decisions

            ident = await asyncio.to_thread(decisions.source_of_ref, who, found.group(2),
                                            "approval")
            row = (await asyncio.to_thread(decision_holding, who, ident)
                   if ident is not None else None)
            if row is not None:
                # Through `decisions.answer`, as a press on its page or its own buttons is
                # (191-02 package 1.4): a risk named and confirmed, then its undo window.
                yes = found.group(1).startswith("y")
                got = await answer_as_decision(
                    who, row, yes, channel="telegram",
                    confirm=row.risk if found.group(3) else "")
                if got["confirm"]:
                    return (got["said"] + f" To confirm that, write: yes {row.number} confirm. "
                            "Or answer it on its page.")
                return got["said"]
        if "heartbeat" not in low:
            return None
        if re.search(r"\b(pause|stop|hold|halt|turn off|switch off)\b", low):
            return await self.pause(who)
        if re.search(r"\b(resume|restart|unpause|turn on|switch on|start)\b", low):
            return await self.resume(who)
        return None

    async def status(self, who) -> str:
        v = await asyncio.to_thread(view, who)
        s, c = v["state"], v["config"]
        on = [d["text"] for d in c["duties"] if d.get("on")]
        lines = [f"Heartbeat: {'off on this Rouh' if s['off'] else 'paused' if s['paused'] else 'on'}, every {s['interval_minutes']} "
                 f"minutes between {c['hours']['work_from']} and {c['hours']['work_to']}"
                 + (f", silent {c['hours']['quiet_from']}-{c['hours']['quiet_to']}"
                    if c["hours"]["quiet_on"] else "")
                 + f"; daily cap {s['daily_cap']} across every beat (spent today "
                   f"{s['spent_today']}).",
                 *([s["capped"]] if s.get("capped") and not s["paused"] and not s["off"] else []),
                 *([s["setting"]["off_means"]] if s["off"] else []),
                 f"Duties on ({len(on)}): " + ("; ".join(t[:80] for t in on) or "none") + "."]
        if s["last_full"]:
            lines.append(f"Last full beat: {s['last_full']}.")
        if s["next"]:
            lines.append(f"Next look: {s['next']}.")
        waiting_now = [a for a in v["approvals"] if a["state"] == "waiting"]
        if waiting_now:
            lines.append("Waiting for your yes: " + "; ".join(a["line"] for a in waiting_now[:5]))
        last = next((b for b in v["beats"] if b["status"] != "skipped"), None)
        if last:
            lines.append(f"Last beat ({last['raised']}): {last['outcome'] or last['status']}"
                         + (f", {last['said'][:200]}" if last["said"] else ""))
        if v["works"]:
            lines.append("Quests it carries:")
            lines += [f"- {w['line']}" for w in v["works"]]
        else:
            lines.append("It carries no quests.")
        return "\n".join(lines)


#: The heartbeat running in this process, once runtime.py started it.
LIVE: "Heartbeat | None" = None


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
