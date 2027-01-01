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

**Where it is.** This file is the class (`Heartbeat`), made of a part for each subject, and is where
the rest of Rouh finds everything of the heartbeat's. Its parts: the loop and each look
(`heartbeat_ticking.py`), the events (`heartbeat_events.py`), one beat (`heartbeat_beats.py`), how it
ends and what it says (`heartbeat_sending.py`), what it asks and the answers (`heartbeat_asks.py`),
beats on quests (`heartbeat_work.py`), the owner's controls (`heartbeat_controls.py`), and what they
share (`heartbeat_shared.py`). Beside them: its settings and hours (`heartbeat_settings.py`), what a
beat may do by itself (`heartbeat_policy.py`), its rows, spend and approval queue
(`heartbeat_rows.py`), what a beat is told and the notes it leaves (`heartbeat_notes.py`), the
Heartbeat page (`heartbeat_page.py`) and the job a beat runs as (`heartbeat_jobs.py`).
"""
from __future__ import annotations

import asyncio
from typing import Awaitable, Callable

from .heartbeat_asks import HeartbeatAsks
from .heartbeat_beats import HeartbeatBeats
from .heartbeat_controls import HeartbeatControls
from .heartbeat_events import HeartbeatEvents
from .heartbeat_notes import NOTE_EACH, NOTE_HEAD, _event_line, prompt_block  # noqa: F401 - named here for the rest
from .heartbeat_page import view  # noqa: F401 - named here for the rest
from .heartbeat_policy import (  # noqa: F401 - named here for the rest
    APPROVED, BEAT, CHATS, STARTS, TURN_NOTE, Beat, _mail_refusal, _owners, check, current_work, held, job_beat,
    keep_beat, noted, offered, refused, saw, sent_in)
from .heartbeat_rows import (  # noqa: F401 - named here for the rest
    RULE_STATE, _midnight, _numbers_of, answer_as_decision, approval_ids_of, approval_line, beat_address,
    beat_reserve, cap_state, decision_holding, decision_numbers_of, delete_approvals, ensure, is_off, queue, spend,
    state_of, waiting, was_deleted)
from .heartbeat_sending import HeartbeatSending
from .heartbeat_settings import (  # noqa: F401 - named here for the rest
    DEFAULT_INTERVAL, WORK_DUTY, config_of, duty_label, duty_on, until, within)
from .heartbeat_shared import HOME  # noqa: F401 - named here for the rest
from .heartbeat_ticking import HeartbeatTicking
from .heartbeat_work import HeartbeatWork


class Heartbeat(HeartbeatTicking, HeartbeatEvents, HeartbeatBeats, HeartbeatSending, HeartbeatAsks, HeartbeatWork,
                HeartbeatControls):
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


#: The heartbeat running in this process, once runtime.py started it.
LIVE: "Heartbeat | None" = None
