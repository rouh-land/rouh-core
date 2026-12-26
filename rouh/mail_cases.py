"""Every message from somebody other than the owner: an entry gate, and nothing after it.

Petar, 30 September 2026: everybody's email but his own is a case, and Rouh handles what is
inside what he granted the sender and asks him about the rest; junk is not answered; somebody
claiming one of his addresses without Gmail's word for it is refused. Since 5 October a message
from a trusted contact's linked Telegram account is a case too (`rouh/telegram_guests.py`).

Since 11 October 2026 a case runs on its **ledger** (`rouh/mail_ledger.py`, decisions D1 to D17
in `MAIL.md`), and since 12 October it is **an entry gate only** (D18). Petar: "I don't think
approval should be involved in the work, once I approve and it passes by me and my rules. It is
responsible for letting tasks start, not monitoring their responses and status and completion."
The shape:

    arrival -> one case per request (D7): the same Gmail message, a forward of a message
               already in a case, or the same request on another channel within minutes
               is attached to the case it repeats, and nothing of it runs on its own
    new -> assessing   the reading maps each ask to a grant, a proposed grant or a hard
                       limit, and writes the friendly content of the answer. Nothing else.
        -> the ledger  code judges every ask from the grants the contact holds (D2):
                       allowed, or waiting for the owner on its own
        -> working     the start: each allowed ask started as ordinary work, with only its
                       grants' tools - a job, a Clockwork item, a task, a note kept - and
                       marked started with its handle, or done when it was done at once
        -> replying    the gate's first message: the answer, and which asks are allowed and
                       started and which need the owner and wait, all of it the code's (D4, D18)
        -> notifying   the thread archived when nothing of it waits
        -> rest        the stage the ledger gives: done, waiting for the owner, or declined

**After the start the work owns it.** The case never waits for a job, checks its work, sends
it back to be fixed or reopens anything because of how it went. Each kind of work sends its
own result to the contact through the one outbox when it is done (`work_result`): a job's
words for them, several that finish within minutes in one message; a Clockwork item when it
is due. A failure is the work's, on the work's own page. The one way back to the gate is a
need nobody decided - a grant they do not hold, a hard limit, a task they may not change -
which goes onto the very ask it stopped, which then waits for the owner (`block_asks`, D29). It is
never an ask of its own: asks come only from the sender's own words.

**Only the owner moves a resting case (D6, D11).** A change of grants or of the rules only judges
its asks again as a dry run and makes its decision again (D15); when that leaves nothing for
him to choose, because they hold what every ask needs now, it runs as it is (D29). The owner decides each waiting ask
on the case page (his choices only save) or on Decisions (Approve and run), and his Redo or
Run at the top of the case page carries it on: what he approved is started, and one message
tells the contact what he decided, the whole batch at once (`ledger.decided_email`). Declined
by him is the only refusal; what could not be started is failed, with why, and waits for his
Redo.

**One decision per case (D8)**, listing what waits for him, regenerated whenever the ledger
changes, the old one superseded, so a stale plan can never be carried out (`sync_decision`).

**One line on every case (D12)**: why it is where it is, from the ledger (`mail_ledger.why_line`).

What carries over from before: a message goes once and only when it says something new, the
files named go with it, a Telegram case can be answered by email when they ask, junk goes to
Gmail's Spam and is never deleted, a message that leaves nothing open archives its thread, and
the owner is told only what waits for him.

**Where it is kept.** This module is the case's course: `CaseDesk` takes a message, carries its
case on step by step, starts its turns and takes what they report, answers, rests, and sweeps
what is mid-run. Its parts are `case_desk_words.py` (the message as kept, and a case's own words),
`case_desk_store.py` (`CaseStore`, the rows), `case_desk_briefs.py` (what each turn is told, and
the reading's report), `case_desk_work.py` (what the start makes, and a job's brief),
`case_desk_choices.py` (the owner's choices and Redo) and `case_desk_views.py` (what the pages
draw). Everything of theirs is used from here by its own name, as before they were parts.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time

from . import case_files, case_state, delegation, inbox_grants, mail_attachments, my_card
from . import task_access
from . import mail_ledger as ledger
from . import mail_outbox as outbox
from . import rouhmail_cases
from . import telegram_guests as tgg
from . import trusted as trust
# The case desk's parts. What this module does not use itself is here for everything that names
# it as `mail_cases`' own.
from .case_desk_briefs import (_INBOX_BRIEF, _asks_said, _grants_said, _inbox_said,  # noqa: F401
                               app_said, brief_assess, brief_carry_out, by_email, channel_said,
                               clean_asks, findings_of, inbox_needed, inbox_of, inbox_reach,
                               slack_said, tasks_said, telegram_said)
from .case_desk_choices import Choices
from .case_desk_store import CaseStore
from .case_desk_views import (MAX_FIX_ROUNDS, SERVER, WORKSPACE, Views, _follow_view,  # noqa: F401
                              capability_grants_held, grants_liftable, grants_limits_said)
from .case_desk_words import (_IDS, CASE_MARK, CHANNELS, COMMUNICATION_ONLY_SAID,  # noqa: F401
                              HOLDING, MAIL_SOURCE, MAX_REPLY, MAX_TEXT, REDO_SAID,
                              SAME_REQUEST_MINUTES, STATUS_DAYS, STATUS_MOST, TIMING_DEFAULTS,
                              TIMING_MOST, TIMING_SETTING, TURN_LOST_MINUTES, _first_words,
                              _ids_in, _noun, _reply_subject, _stamp, _what, by_message,
                              case_path, channel_of, communication_only, day_said, email_digest,
                              first_name, holds_reply, hours_said, kept_email, message_text,
                              put_timing, reading_key, request_named, seen_stage,
                              settled_reading, status_answer, text_of, timing_of, unquoted,
                              where_kept, who_they_are)
from .case_desk_work import (_WORK_IDS, LIMIT_KINDS, WORK_KINDS, _handles_for,  # noqa: F401
                             _job_status, _own_task, _task_of_chat, files_of, job_ids,
                             job_started, note_work, own_paths, own_paths_of, redo_job_refusal,
                             redo_task_refusal, work_brief)
from .case_state import (ASSESSING, AWAITING, BLOCKED, CLOSED, DONE, FOLLOW_UP,  # noqa: F401
                         IN_FLIGHT, JUNK_KEPT, JUNK_SPAM, JUNKED, MERGED, NEW, NOTIFYING,
                         REPLYING, RESTING, STAGE_WORDS, VERIFYING, WAITING_JOB, WORKING)
from .chat_apps import APPS, NAMES as APP_NAMES  # noqa: F401

log = logging.getLogger("rouh.mail_cases")

# --- stages ---------------------------------------------------------------------------------

#: The stages, what they are called and which are in flight are `rouh/case_state.py`'s, the
#: one place that says where a case is (MAIL.md, D14), imported above under their old names.

#: How long a result the work sent back waits for others of the same case to finish, so that
#: several which finish within a few minutes go in one message (D18, 6).
RESULT_GROUP_SECONDS = 3 * 60

#: How a job's report gives the contact their result, and asks for what the gate did not
#: decide (`work_brief`, `job_reported`).
RESULT_MARK = "For "
NEEDS_MARK = "Needs ‹owner›"

#: How many times one step's turn is tried before its asks are failed.
MAX_ATTEMPTS = 3

#: How often the sweep carries on the cases that are mid-run.
SWEEP_SECONDS = 60

#: How far back a forward of the same message is the same request.
SAME_FORWARD_DAYS = 14

#: What a case's event says after a tool's own answer, so the check counts it as seen.
TOOL_SAID = "The tool said:"

#: How the history says the asks were judged again when the grants or the rules changed (D15).
REJUDGED_SAID = "Judged again, with nothing run:"
#: What an old case's history said when its check had something read back (`case_trace`).
LOOK_SAID = "Sent to be read back for the check,"
#: How the history says a started ask's work sent back its result, raised a need, or that the
#: result went (D18).
RESULT_SAID = "The work sent back a result for them:"
RAISED_SAID = "The work needs what was not decided at the gate:"
#: What a run said it needs that is no need: they hold it, or no words of theirs ask for it (D34).
NOT_A_NEED_SAID = "Not a need, so nothing changed:"
#: The asks a reading again was given back as they were read before (D34).
SETTLED_SAID = "Read as before, since the words are the same:"
#: How the history says an ask the work raised before 16 October 2026 was put back onto the
#: ask it served, or cleared as nothing left to do (D29).
FOLDED_SAID = "No longer an ask of its own:"
RESULTS_WENT_SAID = "Sent them what the work sent back"
FOLLOW_UP_SENT_SAID = "Sent them a follow-up after the reply:"
FOLLOW_UP_FAILED_SAID = "A follow-up after the reply could not go"
LATER_SAID = "A newer message in the same conversation was kept here as more context:"
ATTACHED_SAID = "The same request came again, and was attached here:"


# --- the desk ------------------------------------------------------------------------------------


class CaseDesk(Choices, Views):
    """Carries every case - everybody's message but the owner's own - through one run at a time, and
    leaves it resting where its ledger says, until the owner moves it.

    Belongs to `mail_alerts.MailAlerts`, whose Gmail clients, Telegram, conversation opener and
    turn (`converse`) it uses. What the owner chooses for a case is its base `Choices`
    (`case_desk_choices.py`), and what the pages draw of one its base `Views`
    (`case_desk_views.py`): both work on the state kept here.
    """

    def __init__(self, alerts, store: CaseStore | None = None,
                 trust_store: trust.TrustStore | None = None) -> None:
        self.alerts = alerts
        self.store = store or CaseStore()
        self.trust = trust_store or trust.TrustStore()
        self._locks: dict[int, asyncio.Lock] = {}
        self._tasks: dict[int, asyncio.Task] = {}
        self._again: set[int] = set()
        #: Cases with a turn this process started and has not seen end.
        self._live: dict[int, float] = {}
        #: What decided each organisation's asks when they were last judged again
        #: (`rejudge_open`): none at start, so a deploy judges every open case once.
        self._judged_at: dict[str, str] = {}
        #: The cases being run as they are, with nothing for the owner to choose (D29).
        self._itself: set[str] = set()
        self._side: set[asyncio.Task] = set()
        self.task: asyncio.Task | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    async def _db(self, fn, *args, **kwargs):
        return await asyncio.to_thread(fn, *args, **kwargs)

    def _lock(self, case_id: int) -> asyncio.Lock:
        if case_id not in self._locks:
            self._locks[case_id] = asyncio.Lock()
        return self._locks[case_id]

    def _keep(self, task: asyncio.Task) -> None:
        self._side.add(task)
        task.add_done_callback(self._side.discard)

    def page_link(self, key: str) -> str:
        public = (getattr(self.alerts.cfg, "public_url", "") or "").rstrip("/")
        return f"{public}{case_path(key)}" if public else case_path(key)

    def file_link(self, key: str, one: dict) -> str:
        public = (getattr(self.alerts.cfg, "public_url", "") or "").rstrip("/")
        return f"{public}{case_files.link(key, one)}"

    def contact_of(self, who, case) -> trust.Trusted | None:
        """Who a case is from, as trust stands now: a listed contact as the Trusted contacts page
        has them, None when they were removed, or the implicit contact of its address."""
        if case.contact_id:
            contact = self.trust.get(who.user_id, who.org_id, case.contact_id)
            if contact is not None and channel_of(case) == "slack":
                # Never the owner's inbox, and in a channel only what everybody in it may read.
                from . import slack_team

                contact = slack_team.narrowed(who, case, contact)
            return contact
        return trust.implicit(case.sender, case.sender_name)

    def _asks(self, who, case_id: int, *, every: bool = False) -> list[ledger.Ask]:
        return ledger.rows(who.user_id, who.org_id, case_id, every=every)

    def _owner(self, who) -> str:
        """What the briefs and letters call the person the case is for (`mail_alerts.owner_first`)."""
        from .mail_alerts import owner_first

        return owner_first(self.alerts._tenancy, who.user_id)

    def _mailbox(self, who, case) -> str:
        if rouhmail_cases.ours(case.message_id):
            return rouhmail_cases.came_to(who, case.message_id)
        return (self.alerts.store.alert(who.user_id, who.org_id).get("mailbox") or "the inbox")

    def _relationship(self, who, contact: trust.Trusted) -> str:
        """What the owner said the sender is to him, if he has: it grants nothing."""
        with contextlib.suppress(Exception):
            if contact.implicit:
                found = [one for one in self.alerts.people.by_address(
                    who.user_id, who.org_id, contact.addresses[0])
                    if not my_card.is_my_card(who.user_id, who.org_id, one)] \
                    if contact.addresses else []
                return found[0].relationship if len(found) == 1 else ""
            if not contact.contact_id:
                return ""
            person = self.alerts.people.person(who.user_id, who.org_id, contact.contact_id)
            return person.relationship if person is not None else ""
        return ""

    @staticmethod
    def _language(case) -> str:
        return ledger.language_of(((case.assessment or {}).get("assess") or {}).get("language"))

    @staticmethod
    def _task_levels(who, contact, asks) -> dict | None:
        """What the contact may do with each task, by number, for the judge (D28): read only
        when an ask is about a task, since it reads the workspace."""
        from . import task_access

        if not any(a.task for a in asks or ()):
            return {}
        return task_access.for_judge(who, contact)

    def _judged(self, who, case, contact, asks: list[ledger.Ask], tree=None) -> list[ledger.Ask]:
        """The ledger judged again as code decides it now (D2): synchronous."""
        from . import grants

        from . import delegation

        tree = tree or grants.tree(who.org_id)
        # What a run put on an ask that no words of theirs ask for goes back to its reading (D34).
        asks = ledger.settle(asks, settled_reading(case))
        judging = {"identity_ok": case.identity_ok, "identity_said": case.identity_said,
                   "inbox": inbox_of(case, contact, writable=inbox_grants.writable(who)),
                   "tasks": self._task_levels(who, contact, asks),
                   "done_by": delegation.done_in_case(who.user_id, who.org_id, case.id, asks),
                   "case_key": case.key}
        # An ask the work raised before 16 October 2026 goes back onto the ask it served (D29).
        return ledger.judge(ledger.fold(asks, contact, tree, **judging), contact, tree,
                            **judging)

    def _rejudged(self, who, case, contact, tree=None, asks=None, *,
                  every: bool = False) -> list[ledger.Ask]:
        """The case's asks judged now as a dry run (`mail_ledger.rejudge`, D15): what every
        place that shows the case reads. Synchronous; nothing is written. An ask the work
        raised before 16 October 2026 is folded onto the ask it served (D29), and is left out
        unless `every`, which is how it is written back."""
        from . import delegation, grants

        tree = tree or grants.tree(who.org_id)
        asks = asks if asks is not None else self._asks(who, case.id)
        # What a run put on an ask that no words of theirs ask for goes back to its reading (D34).
        asks = ledger.settle(asks, settled_reading(case))
        judged = ledger.rejudge(asks, contact, tree, identity_ok=case.identity_ok,
                                identity_said=case.identity_said,
                                inbox=inbox_of(case, contact,
                                               writable=inbox_grants.writable(who)),
                                tasks=self._task_levels(who, contact, asks),
                                done_by=delegation.done_in_case(who.user_id, who.org_id,
                                                                case.id, asks),
                                case_key=case.key)
        return judged if every else ledger.live(judged)

    def live_of(self, case) -> case_state.Live:
        """What is really going on with a case this instant (D17): a turn of it going in this
        process, its steps being carried out now, and every job it started as the run register
        has it now. Never the stage alone, and never a job's state as the case wrote it down."""
        task = self._tasks.get(case.id)
        started = self._live.get(case.id)
        turn = started is not None and time.time() - started < TURN_LOST_MINUTES * 60
        jobs = {}
        # The jobs its asks were started as are their work's, never the case's (D18): only a
        # case still in a step of the old loop waits on a job.
        for job in job_ids(case) if case.stage in case_state.JOB_STEPS else []:
            jobs[job] = _job_status(job) or ""
        return case_state.Live(turn=turn, stepping=task is not None and not task.done(),
                               jobs=jobs)

    def state_of(self, who, case, *, contact=None, tree=None, asks=None, decision=None,
                 live=None) -> case_state.State:
        """Where the case is, as every place that shows it says it (`case_state.of`, D14):
        from its ledger judged now, what is live, and its open decision."""
        from . import decisions, grants

        contact = contact if contact is not None else self.contact_of(who, case)
        tree = tree or grants.tree(who.org_id)
        asks = asks if asks is not None else self._rejudged(who, case, contact, tree)
        if decision is None:
            pending = self.store.decision(who.user_id, who.org_id, case.id)
            decision = (decisions.for_source(who, MAIL_SOURCE, str(pending.id)) or None) \
                if pending is not None else None
        return case_state.of(case.stage, asks, live=live or self.live_of(case),
                             decision=decision, redo_refusal=self.redo_refusal(who, case),
                             tree=tree,
                             contact_name=contact.name if contact is not None else "",
                             outcome=case.outcome)

    # --- arrival: one case per request (D7) -------------------------------------------------

    async def take(self, who, message: dict, *, contact: trust.Trusted, chat: str,
                   identity_ok: bool, identity_said: str, sender: str,
                   sender_name: str, refuse: str = "", soon: bool = False) -> int:
        """Open (or find) the case for this message and carry it as far as it goes now.

        The same Gmail message is the same case. A forward of a message already in a case of
        the same contact is attached to it, and nothing of it runs (D7). `refuse` is why
        nothing it asks is done at all - somebody using one of the owner's own addresses without
        Gmail's word - and then it waits for him, whole, read by nobody. `soon` carries it on
        in the background, for a message on Telegram, whose reader must not wait.
        """
        case_id, made = await self._db(
            self.store.open_case, who.user_id, who.org_id, message, contact=contact,
            chat_id=chat, identity_ok=identity_ok, identity_said=identity_said,
            sender=sender, sender_name=sender_name,
            said=("" if not refuse else "it claims to be one of your own addresses"
                  if refuse.startswith("It claims") else "and it waits for you unread"))
        if made and refuse:
            await self._refused(who, case_id, refuse)
            return case_id
        if contact.implicit:
            case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
            if case is not None and case.stage == NEW and not case.instruction:
                await self._left_for_owner(who, case)
                return case_id
        if made:
            case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
            target = await self._db(self._same_forward, who, case)
            if target is not None:
                await self.attach(who, case, target, why="it forwards the same message again")
                return case_id
        if soon:
            self.advance_soon(who, case_id)
        else:
            await self.advance(who, case_id)
        return case_id

    async def _left_for_owner(self, who, case) -> None:
        """Somebody not on the Trusted contacts: no reply at all, not even an automatic one, and
        no model reads it (Petar, 25 November 2026, task 98, gap G3). It rests, with nothing to
        decide, and stays unread in the inbox for the owner."""
        said = (f"Left for you: {case.sender_name or case.sender or 'the sender'} is not on your "
                "Trusted contacts, so Rouh does not answer them. Nothing of it was read by a "
                "model, and nothing was sent.")
        await self._db(self.store.put, who.user_id, who.org_id, case.id, route="stranger",
                       outcome=said[:MAX_TEXT])
        await self._db(self.store.move, who.user_id, who.org_id, case.id, DONE, said,
                       turn_started_at=0)
        self._live.pop(case.id, None)
        await self._seen(who, case.id)

    async def _refused(self, who, case_id: int, why: str) -> None:
        """A message claiming to be the owner's own without Gmail's word: nothing of it is read or
        done, and it waits for him whole, as the only one who may say what it is (D11)."""
        case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
        whole = ledger.whole(case.subject or "(the whole message)",
                             label="the whole message", status=ledger.WAITING,
                             why=f"It is not certain who sent it: {why}")
        whole.hard_limit = "identity_doubt"
        await self._db(ledger.write, who.user_id, who.org_id, case_id, [whole])
        await self._db(self.store.put, who.user_id, who.org_id, case_id, route="refused")
        await self._rest(who, case_id, f"Not read: {why} Nothing it asks was done, and nothing "
                                       "was sent to anybody.")

    def _same_forward(self, who, case):
        """A recent case of the same sender that this message repeats - it forwards that case's
        message, or a message both forward - or None (D7)."""
        from django.db.models import Q

        from .models import MailCase

        email = case.email or {}
        key, own = email.get("forwarded"), email.get("own_key")
        if not key and not own:
            return None
        same = Q()
        if key:
            same |= Q(email__forwarded=key) | Q(email__own_key=key)
        if own:
            same |= Q(email__forwarded=own) | Q(email__own_key=own)
        found = MailCase.objects.filter(same, user_id=who.user_id, org_id=who.org_id,
                                        created_at__gte=time.time() - SAME_FORWARD_DAYS * 86400,
                                        created_at__lte=case.created_at).exclude(id=case.id) \
            .exclude(stage__in=(*JUNKED, MERGED))
        found = found.filter(contact_id=case.contact_id) if case.contact_id else \
            found.filter(sender=case.sender)
        return found.order_by("id").first()

    def _same_candidates(self, who, case) -> list:
        """The contact's other requests from the last minutes that are still open and have not
        been answered: what this message may be the same request as (D7)."""
        from .models import MailCase

        if not case.contact_id:
            return []
        rows = list(MailCase.objects.filter(
            user_id=who.user_id, org_id=who.org_id, contact_id=case.contact_id,
            created_at__gte=case.created_at - SAME_REQUEST_MINUTES * 60,
            created_at__lte=case.created_at).exclude(id=case.id)
            .exclude(stage__in=(*JUNKED, MERGED, DONE, BLOCKED)).order_by("-id")[:5])
        # bounded: the messages of at most 5 cases
        answered = set(outbox._model().objects.filter(
            user_id=who.user_id, org_id=who.org_id, case_id__in=[r.id for r in rows],
            kind__in=(outbox.REPLY, outbox.STATUS), state__in=outbox.GONE)
            .values_list("case_id", flat=True))
        return [r for r in rows if r.id not in answered]

    async def attach(self, who, case, target, *, why: str) -> None:
        """This message attached to the case it repeats: it is that request, so nothing of it
        runs on its own, and the answer to that case goes on this message's channel too. Nothing
        is sent."""
        from .models import MailCase

        email = case.email or {}
        arrival = {"key": case.key, "message_id": case.message_id, "at": case.created_at,
                   "channel": channel_of(case), "telegram_id": str(email.get("telegram_id") or ""),
                   "sender": case.sender,
                   "words": " ".join(unquoted(email.get("body") or "").split())[:400]}

        def write():
            from django.db import transaction

            with transaction.atomic():
                row = MailCase.objects.select_for_update().filter(id=target.id).first()
                arrivals = [a for a in row.arrivals or [] if isinstance(a, dict)
                            and a.get("key") != case.key]
                row.arrivals = [*arrivals, arrival][-10:]
                later = [x for x in row.later or [] if isinstance(x, dict)
                         and x.get("key") != case.key]
                row.later = [*later, {"key": case.key, "at": case.created_at,
                                      "summary": arrival["words"][:300],
                                      "words": arrival["words"]}][-10:]
                row.updated_at = time.time()
                row.save(update_fields=["arrivals", "later", "updated_at"])
            MailCase.objects.filter(id=case.id).update(
                stage=MERGED, merged_into_id=target.id, route="merged", updated_at=time.time())
            from .models import MailApproval

            MailApproval.objects.filter(case_id=case.id, status="pending").update(
                status="superseded", why_invalid="It was attached to the case it repeats.")

        await self._db(write)
        await self._db(self.store.event, who.user_id, who.org_id, case.id, MERGED,
                       f"The same request as {target.sender_name}'s earlier {_noun(target)} "
                       f"({why}), so it is part of that case and nothing of it runs on its own: "
                       f"{self.page_link(target.key)}")
        await self._db(self.store.event, who.user_id, who.org_id, target.id, target.stage,
                       f"{ATTACHED_SAID} {_what(case)} {self.page_link(case.key)} ({why}). The "
                       f"answer goes on {arrival['channel']} too.")
        await self._db(self.store.trace, who.user_id, who.org_id, case.id, "merged",
                       into=target.key, why=why)
        self._live.pop(case.id, None)
        await self._seen(who, case.id)

    # --- moving one case ------------------------------------------------------------------

    def advance_soon(self, who, case_id: int) -> None:
        """Carry a case on in the background; one already moving looks again after."""
        self._again.add(case_id)
        task = self._tasks.get(case_id)
        if task is not None and not task.done():
            return
        task = asyncio.get_running_loop().create_task(self._advances(who, case_id))
        self._tasks[case_id] = task
        task.add_done_callback(lambda _t, cid=case_id: self._tasks.pop(cid, None))

    async def _advances(self, who, case_id: int) -> None:
        while case_id in self._again:
            self._again.discard(case_id)
            try:
                await self.advance(who, case_id)
            except asyncio.CancelledError:
                raise
            except Exception:  # one case must never stop the others
                log.exception("case %s stumbled", case_id)

    async def advance(self, who, case_id: int) -> str:
        """Do every step that can be done now, in order. Returns the stage it rests at."""
        self._loop = asyncio.get_running_loop()
        async with self._lock(case_id):
            case = None
            for _ in range(20):
                case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
                if case is None:
                    return ""
                moved = await self._step(who, case)
                if not moved:
                    break
            await self._seen(who, case_id)
            return case.stage if case is not None else ""

    async def _step(self, who, case) -> bool:
        """One step of one case. True when it moved and there may be more to do. A case at rest
        is never moved here: only the owner moves it (D6)."""
        stage = case.stage
        if stage == NEW:
            return await self._start_turn(who, case, "assess")
        if stage == ASSESSING:
            return await self._after_turn(who, case, "assess")
        if stage == WORKING:
            return await self._after_turn(who, case, "carry_out")
        if stage in (VERIFYING, WAITING_JOB, FOLLOW_UP):
            # A step of the old loop after the work (before 12 October 2026): the work has it.
            return await self._adopt(who, case)
        if stage == REPLYING:
            return await self._tell(who, case)
        if stage == NOTIFYING:
            return await self._notify(who, case)
        return False

    # --- the turns ------------------------------------------------------------------------

    _STAGE_OF = {"assess": ASSESSING, "carry_out": WORKING}

    def _turn_tools(self, who, case, contact, tree, mode: str, asks: list[ledger.Ask],
                    authorized: list | None = None) -> tuple[tuple[str, ...], frozenset]:
        """The case tools a turn has, and the hard limits it may act on (D3).

        The reading has the reading tools of what the contact holds. The start has the tools of
        the capabilities its asks are authorised for now (`capability_grants.turn_authorized`,
        CAPABILITIES.md) - by their task level, a grant on their page, a grant of their own, or
        the owner's once - and may act on a hard limit only for an ask he approved with it, or
        one a grant they hold lifts. Every call is checked again on its arguments.
        """
        from . import capabilities, capability_grants, mail_turn

        if contact is None:
            return (), frozenset()
        held = capability_grants.held_keys(contact, tree)
        if mode == "carry_out":
            todo = ledger.to_do(asks)
            if authorized is None:
                authorized = capability_grants.turn_authorized(
                    who, case, contact, tree, asks, tasks=self._task_levels(who, contact, asks))
            found = capabilities.catalogue()
            tools = tuple(dict.fromkeys(t for one in authorized
                                        for t in (found.caps[one["capability"]].tools()
                                                  if one["capability"] in found.caps else ())))
            limits = frozenset(a.hard_limit for a in todo
                               if a.hard_limit and a.status == ledger.APPROVED)
            # And what a capability authorised for an ask lifts (Your calendar: committing the
            # owner's time), and nothing else.
            limits |= frozenset(r for one in authorized if one["capability"] in found.caps
                                for r in found.caps[one["capability"]].reserved
                                if r in capabilities.LIFTABLE)
        else:
            tools = tuple(t for t in tree.tools_for(sorted(k for k in held if ":" not in k))
                          if t in mail_turn.ASSESS_READS)
            limits = frozenset()
        return tools, limits

    @staticmethod
    def turn_tasks(mode: str, asks: list[ledger.Ask]) -> tuple[str, ...]:
        """The tasks the start may add to or change: those of the asks it starts, each one the
        contact may edit or one the owner allowed once (D28, `MailTurn.task_edits`)."""
        if mode != "carry_out":
            return ()
        return tuple(dict.fromkeys(a.task for a in ledger.to_do(asks) if a.task))

    @staticmethod
    def _turn_calendars(who, contact, mode: str, asks: list[ledger.Ask], limits,
                        authorized: list | None = None) -> frozenset | None:
        """The calendars a turn may change, when committing the owner's time comes only from a calendar
        grant the contact holds: the ones ticked under it on their page (`grants.calendar_reach`),
        and the ones a grant of their own names (CAPABILITIES.md). An ask the owner approved
        himself with that limit is his own say, so it is not narrowed."""
        from . import grants

        if contact is None or mode != "carry_out" or grants.CALENDAR_LIMIT not in limits:
            return None
        if any(a.hard_limit == grants.CALENDAR_LIMIT and a.status == ledger.APPROVED
               for a in ledger.to_do(asks)):
            return None
        mine = [one for one in authorized or [] if one.get("capability") == "calendar.write"]
        rows = [one for one in mine if str(one.get("ref") or "").startswith("row:")]
        held = [one for one in mine if not str(one.get("ref") or "").startswith("row:")]
        reach = grants.calendar_reach(who.user_id, who.org_id, contact.id) if held or not mine \
            else frozenset()
        if rows:
            named = frozenset(str(c) for one in rows for c in one.get("scope") or [])
            return named if not held else (None if reach is None else reach | named)
        return reach

    async def _start_turn(self, who, case, mode: str, *, retry: bool = False) -> bool:
        from . import grants, mail_turn

        stage = self._STAGE_OF[mode]
        attempts = (case.attempts + 1) if retry else 1
        report = dict(case.assessment or {})
        report.pop(mode, None)
        await self._db(self.store.put, who.user_id, who.org_id, case.id, stage=stage,
                       attempts=attempts, turn_started_at=time.time(), assessment=report)
        if case.stage != stage or retry:
            await self._db(self.store.event, who.user_id, who.org_id, case.id, stage,
                           STAGE_WORDS[stage] + (f" (try {attempts})" if retry else ""))
        await self._seen(who, case.id)
        converse = self.alerts.converse
        chat = case.chat_id
        if not chat and converse is not None and getattr(self.alerts, "open_chat", None):
            # A stranger's case opens no conversation as it arrives (G3); one the owner sends to
            # be read after all gets its conversation now.
            from .mail_alerts import chat_title

            with contextlib.suppress(Exception):
                chat = await self.alerts.open_chat("", chat_title(case.email or {})) or ""
            if chat:
                await self._db(self.store.put, who.user_id, who.org_id, case.id, chat_id=chat)
        if converse is None or not chat:
            await self._failed(who, case.id, "Rouh's conversation could not be opened here, so "
                                             "nobody could read the message.")
            return True
        contact = await self._db(self.contact_of, who, case)
        if contact is None:
            await self._failed(who, case.id, "The trusted contact behind it was removed.")
            return True
        owner = await self._db(self._owner, who)
        case = await self._files_known(who, case)
        tree = await self._db(grants.tree, who.org_id)
        asks = await self._db(self._asks, who, case.id)
        card = None
        if mode == "assess":
            relationship = await self._db(self._relationship, who, contact)
            candidates = await self._db(self._same_candidates, who, case)
            same_as = [f"{c.key}: {request_named(c)} ({channel_of(c)}, "
                       f"{STAGE_WORDS.get(c.stage, c.stage).lower()})" for c in candidates]
            text = brief_assess(case, contact, mailbox=await self._db(self._mailbox, who, case),
                                owner=owner, relationship=relationship, retry=retry,
                                instruction=case.instruction, tree=tree,
                                ledger_now=[a for a in asks if a.source != "whole"],
                                same_as=same_as,
                                authority=await self._db(delegation.case_paragraph, who,
                                                         contact, owner),
                                zone=getattr(contact, "zone", "") or "",
                                tasks=await self._db(task_access.for_judge, who, contact))
            if not retry and not case.instruction and case.attempt_no == 1:
                from .mail_alerts import checker, email_card, sender_face

                card = email_card({**case.email, "labels": []}, confirmed=(
                    f"Telegram vouches for the account: {case.identity_said}."
                    if tgg.on_telegram(case) else
                    f"{case.identity_said}." if channel_of(case) in ("slack", *APPS) else
                    f"{checker(case.message_id)} confirmed it came from {case.sender}: {case.identity_said}."
                    if case.identity_ok else
                    f"{checker(case.message_id)} could not confirm it came from {case.sender}: "
                    f"{case.identity_said}."))
                face = await self._db(sender_face, who, case.email.get("from") or "")
                if face:
                    card["blocks"][0]["from_photo"] = face
        else:
            todo = ledger.to_do(asks)
            text = brief_carry_out(case, todo, owner=owner, retry=retry, tree=tree,
                                   others=[a for a in asks if a not in todo],
                                   tasks=await self._db(task_access.for_judge, who, contact),
                                   held=[tree.path_said(k) for k in sorted(tree.held(contact))])
        slack_team = None
        if channel_of(case) == "slack" and contact.trusted and not contact.implicit:
            # Somebody the owner set up, on Slack: what the answer may hold, and what may bear on it
            # of what they may see, looked up on their words (`rouh/slack_team.py`).
            from . import slack_team

            text += "\n" + "\n".join(await self._db(slack_team.brief_lines, who, case, owner))
            if mode == "assess":
                recalled = await self._db(slack_team.recall_block, who, case)
                if recalled:
                    text += "\n\n" + recalled
        if by_message(case):
            head, _, rest = text.partition("\n")
            text = head + "\n\n" + channel_said(
                case, owner, by_email(case, contact) if mode != "assess" else "") + "\n" + rest
        from . import capability_grants

        authorized = await self._db(
            capability_grants.turn_authorized, who, case, contact, tree, asks,
            tasks=await self._db(self._task_levels, who, contact, asks)) \
            if mode == "carry_out" else []
        tools, limits = await self._db(self._turn_tools, who, case, contact, tree, mode, asks,
                                       authorized)
        if slack_team is not None:
            tools += (mail_turn.TEAM_FIND,)
        delegate = tuple(await self._db(delegation.case_tools, who, contact)) \
            if contact.trusted else ()
        extra = tools + delegate
        # Communication and nothing more: general communication with no private data (G3).
        talk_only = channel_of(case) != "slack" and await self._db(
            communication_only, who, contact, tree, delegate)
        if talk_only:
            text += "\n\n" + COMMUNICATION_ONLY_SAID
        if mode == "carry_out" and delegate:
            # Deciding for the owner on a task: delegate_act checks the sender, their words and
            # the scope itself, every time (DELEGATION.md).
            authorized.append({"capability": "tasks.decide", "version": 1, "ask": "",
                               "quote": "", "scope": None, "values": {}, "limits": {},
                               "ref": f"level:decide:{contact.id}", "grant_id": 0,
                               "once": False, "reason": "their decide, checked by the tool"})
        owner_limits = frozenset(a.hard_limit for a in ledger.to_do(asks)
                                 if a.hard_limit and a.status == ledger.APPROVED
                                 and a.choice == ledger.ONCE)
        edits = self.turn_tasks(mode, asks)
        calendars = await self._db(self._turn_calendars, who, contact, mode, asks, limits,
                                   authorized)
        if mode == "carry_out":
            # What code authorised for each ask, before anything runs: their words, the model
            # that read them, what it was read as, and the authority behind it (CAPABILITIES.md).
            await self._db(
                self.store.trace, who.user_id, who.org_id, case.id, "authorised", mode=mode,
                attempt=attempts, reading=await self._db(capability_grants.reading_model, case),
                asks=[{"ask": a.ident, "quote": a.quote, "capability": a.capability,
                       "scope": a.scope or ([a.task] if a.task else []), "values": a.values,
                       "status": a.status, "choice": a.choice, "why": a.why}
                      for a in ledger.to_do(asks)],
                authorized=[{k: v for k, v in one.items() if k != "quote"}
                            for one in authorized])
        await self._db(
            self.store.trace, who.user_id, who.org_id, case.id, "turn", mode=mode,
            attempt=attempts, brief=text, retry=retry, chat_id=chat, started_at=time.time(),
            step_note=case.step_note or "", instruction=case.instruction or "",
            contact={**contact.snapshot(), "name": contact.name,
                     "held": sorted(tree.held(contact))},
            level_tools=list(extra), limits=sorted(limits),
            limit_minutes=float(getattr(self.alerts, "turn_minutes", 8) or 8))
        turn = mail_turn.MailTurn(
            user_id=who.user_id, org_id=who.org_id, message_id=case.message_id,
            thread_id=case.thread_id, sender=case.sender, on_it=(case.sender,),
            sender_contact=contact.contact_id, relationship_known=True, chat_id=chat,
            link=self.page_link(case.key), mode=mode, case_id=case.id,
            trusted_id=contact.id, extra_tools=extra, granted=True, limits=limits,
            task_edits=edits, calendars=calendars, sees=getattr(contact, "sees", None),
            withheld=mail_turn.SLACK_WITHHELD if channel_of(case) == "slack" else
            mail_turn.COMMUNICATION_WITHHELD if talk_only else frozenset(),
            thread_only=talk_only,
            authorized=authorized, case_key=case.key, owner_limits=owner_limits,
            on_outcome=self._outcome_taker(who, case.id, mode, attempts, case.attempt_no))
        self._live[case.id] = time.time()
        limit = float(getattr(self.alerts, "turn_minutes", 8) or 8) * 60
        try:
            finished, _said, trouble = await converse(who, chat, card, text, turn, limit)
        except BaseException:
            self._live.pop(case.id, None)
            raise
        if finished or "still working" not in (trouble or ""):
            self._live.pop(case.id, None)
        if trouble:
            await self._db(self.store.event, who.user_id, who.org_id, case.id, stage,
                           f"The turn: {trouble}.")
            await self._db(self.store.trace, who.user_id, who.org_id, case.id, "trouble",
                           mode=mode, attempt=attempts, trouble=trouble,
                           finished=bool(finished))
        return True

    async def _files_known(self, who, case):
        """The case read afresh, with its email's files named on it (looked up once)."""
        case = await self._db(self.store.get, who.user_id, who.org_id, case.id)
        if "attachments" in (case.email or {}) or by_message(case):
            return case
        try:
            message = await self.alerts.box(who, case.message_id).message(case.message_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - the turn still reads the email it has
            log.warning("could not look up the files of case %s: %s", case.id, exc)
            return case
        files = mail_attachments.kept(message.get("attachments"))
        await self._db(self.store.put, who.user_id, who.org_id, case.id,
                       email={**(case.email or {}), "attachments": files})
        return await self._db(self.store.get, who.user_id, who.org_id, case.id)

    async def attachment(self, who, key: str, part: str) -> tuple[dict | None, str]:
        """One file the email of this person's case brought, from Gmail, as it is now."""
        case = await self._db(self.store.by_key, who.user_id, who.org_id, key)
        if case is None:
            return None, "There is no such case."
        named = {one["part"]: one for one in
                 mail_attachments.kept((case.email or {}).get("attachments"))}
        if by_message(case) or not part or part not in named:
            return None, "That email has no such file."
        try:
            got = await self.alerts.box(who, case.message_id).attachment(case.message_id, part)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - said on the page, never as a file
            return None, f"{where_kept(case)} would not give the file: {exc}"
        return {**got, "name": named[part]["name"] or got.get("name") or "attachment"}, ""

    def _outcome_taker(self, who, case_id: int, mode: str, attempt: int, attempt_no: int = 1):
        """What `case_report` calls: the report onto the case, then the case moves. Only for the
        turn it was made for: the same step, the same try, the same attempt."""
        def take(args: dict) -> str:
            case = self.store.get(who.user_id, who.org_id, case_id)
            if case is None:
                return "That case is gone."
            if case.stage != self._STAGE_OF[mode] or case.attempts != attempt or \
                    case.attempt_no != attempt_no:
                return ("This case has already moved on, so that report was not used. Say in a "
                        "sentence what you did, and stop.")
            from . import grants

            report = self._clean_report(args, mode, grants.tree(who.org_id),
                                        message=message_text(case))
            if isinstance(report, str):
                return report
            if mode in (case.assessment or {}):
                return "A report for this is already kept. Say in a sentence what you did."
            named = args.get("reply_files")
            if mode != "assess" and named not in (None, "", []):
                files, refused = case_files.named(named, case.key)
                if refused:
                    return ("Not every file in reply_files can go with the answer: "
                            + " ".join(refused) + " Nothing was kept: fix reply_files, or "
                            "leave that file out, and call case_report again.")
                report["reply_files"] = files
            report["at"] = time.time()
            self.store.put(who.user_id, who.org_id, case_id,
                           assessment={**(case.assessment or {}), mode: report})
            if report.get("reply_files"):
                self.files_named(who, case, report["reply_files"], by="the start")
            from . import llmlog

            self.store.trace(who.user_id, who.org_id, case_id, "report", mode=mode,
                             attempt=attempt, report=report, raw=args,
                             turn_id=str((llmlog._ABOUT.get() or {}).get("turn_id") or ""))
            self.store.event(who.user_id, who.org_id, case_id, case.stage,
                             f"Rouh reported: {report.get('outcome') or ''}.")
            self._live.pop(case_id, None)
            loop = self._loop
            if loop is not None:
                loop.call_soon_threadsafe(self.advance_soon, who, case_id)
            nxt = {"assess": "judges each ask from the grants",
                   "carry_out": "tells them what was started and what waits"}[mode]
            return (f"Kept. Rouh's code {nxt}; you send nothing. Say here in one or two "
                    "sentences what you did, and stop.")
        return take

    #: How the case's history says which files the reply is to carry (`case_trace` reads it).
    FILES_SAID = "Files for the reply"

    def files_named(self, who, case, files: list[dict], *, by: str) -> None:
        """The files the work named for the answer, onto the case: they replace the last list."""
        kept = [{**one, "by": by, "at": time.time()} for one in files]
        self.store.put(who.user_id, who.org_id, case.id, reply_files=kept)
        self.store.event(who.user_id, who.org_id, case.id, case.stage,
                         f"{self.FILES_SAID}, named by {by}: {case_files.said(kept)}.")
        self.store.trace(who.user_id, who.org_id, case.id, "files", mode=by,
                         attempt=case.attempts, files=kept)

    @staticmethod
    def _clean_report(args: dict, mode: str, tree=None, *, message: str = "") -> dict | str:
        """A turn's report as kept, or what is wrong with it for the model to fix. `message` is
        the words of the message, which a hard limit's effect_words must be in (D34)."""
        from . import grants

        outcome = str(args.get("outcome") or "").strip()
        # The reading's older words for "it has asks" are taken as that, and the start's older
        # words for what it did as started: each ask says what became of it.
        if mode == "assess" and outcome in ("done", "needs_work", "needs_approval"):
            outcome = "asks"
        if mode == "carry_out" and outcome in ("done", "waiting_on_job", "blocked", ""):
            outcome = "started"
        allowed = {"assess": ("asks", "no_action", "junk"), "carry_out": ("started",)}[mode]
        if outcome not in allowed:
            return (f"outcome has to be one of {', '.join(allowed)} here. Nothing was kept; "
                    "call case_report again.")

        def text(key: str, most: int = MAX_TEXT) -> str:
            return str(args.get(key) or "").strip()[:most]

        asks: list[dict] = []
        if mode == "assess":
            if outcome == "asks" and not args.get("same_request_as"):
                kept, wrong = clean_asks(args.get("asks"), tree or grants.seed_tree(),
                                         message=message)
                if wrong:
                    return wrong + " Nothing was kept; call case_report again."
                if not kept:
                    return ("Split the message into its asks in asks: each quoted in their own "
                            "words, with the capability that does it (communication.reply for an "
                            "answer alone), a hard_limit, or unsupported. Nothing was kept; call "
                            "case_report again.")
                asks = [a.as_dict() for a in kept]
        results, needs = [], []
        if mode != "assess":
            for one in args.get("asks") or []:
                if isinstance(one, dict) and str(one.get("id") or "").strip():
                    results.append({"id": str(one["id"]).strip().strip("[]")[:40],
                                    "started": one.get("started") is True,
                                    "work": text_of(one.get("work"), 300),
                                    "done": one.get("done") is True,
                                    "evidence": text_of(one.get("evidence"), 1500),
                                    "why": text_of(one.get("why"), 600)})
            for one in args.get("needs") or []:
                if isinstance(one, str):
                    one = {"what": one}
                if isinstance(one, dict) and text_of(one.get("what"), 600):
                    # What the work needs, in its words: never a grant it writes (D35).
                    needs.append({"what": text_of(one.get("what"), 600),
                                  "ask": str(one.get("ask") or "").strip().strip("[]")[:40],
                                  "need": text_of(one.get("need"), 60).lower()})
        return {
            "outcome": outcome,
            "addressed_to_rouh": bool(args.get("addressed_to_rouh")) if mode == "assess"
            else True,
            "summary": text("summary"), "checked": text("checked"),
            "language": ledger.language_of(args.get("language")) if mode == "assess" else "",
            "asks": asks if mode == "assess" else results,
            "inbox_scope": (str(args.get("inbox_scope") or "").strip().lower()
                            if str(args.get("inbox_scope") or "").strip().lower()
                            in trust.INBOX_SCOPES else ""),
            "inbox_from": [" ".join(str(e).split())[:200] for e in
                           (args.get("inbox_from") or []) if str(e).strip()][:20]
            if isinstance(args.get("inbox_from"), list) else [],
            "inbox_search": text("inbox_search", 500),
            "reply": text("reply", MAX_REPLY),
            "leaves_open": text("leaves_open", 500),
            "blocker": text("blocker"), "evidence": text("evidence"),
            "needs": needs[:10],
            "status_only": args.get("status_only") is True if mode == "assess" else False,
            "same_request_as": text("same_request_as", 64) if mode == "assess" else "",
            "reply_by_email": args.get("reply_by_email") is True if mode == "assess" else False,
            "reply_email": text("reply_email", 254) if mode == "assess" else "",
            "reply_subject": text("reply_subject", 200) if mode == "assess" else "",
        }

    async def _after_turn(self, who, case, mode: str) -> bool:
        report = (case.assessment or {}).get(mode)
        if report is None and not case.turn_started_at:
            return await self._start_turn(who, case, mode)
        if report is None:
            started = self._live.get(case.id)
            if started is not None and time.time() - started < TURN_LOST_MINUTES * 60:
                return False              # still going here; its report moves it on
            if case.attempts >= MAX_ATTEMPTS:
                what = {"assess": "read it", "carry_out": "start the work"}[mode]
                # A start that never reported fails its work, and only that: the answer and what
                # the gate did itself still go to them, and the work is tried again by itself
                # while what they hold covers it (D34).
                await self._failed(who, case.id, f"Rouh tried {case.attempts} times to {what} "
                                                 "and never reported what became of it.",
                                   only_work=mode == "carry_out")
                return True
            return await self._start_turn(who, case, mode, retry=True)
        if mode == "assess":
            return await self._assessed(who, case, report)
        return await self._started(who, case, report)

    # --- the reading: the ledger written --------------------------------------------------

    async def _assessed(self, who, case, report: dict) -> bool:
        from . import grants

        contact = await self._db(self.contact_of, who, case)
        tree = await self._db(grants.tree, who.org_id)
        outcome = str(report.get("outcome") or "")
        if outcome == "junk" and contact is not None and contact.implicit:
            await self._junk(who, case, report)
            return False
        same_as = str(report.get("same_request_as") or "").strip()
        if same_as:
            candidates = await self._db(self._same_candidates, who, case)
            target = next((c for c in candidates if c.key == same_as), None)
            if target is not None:
                await self.attach(who, case, target, why="Rouh's reading found it is the same "
                                                         "request")
                return False
            await self._db(self.store.event, who.user_id, who.org_id, case.id, ASSESSING,
                           f"The reading said it is the same request as {same_as}, which is not "
                           "one of their open requests from the last minutes, so it is a case "
                           "of its own.")
        await self._later_context(who, case, report)
        if report.get("status_only") is True and contact is not None and contact.trusted \
                and not contact.implicit:
            owner = await self._db(self._owner, who)
            answer = await self._db(status_answer, who.user_id, who.org_id, contact, case.id,
                                    owner=owner)
            ask = ledger.Ask(ident=ledger.ident_of("status"), quote=_first_words(case), n=1,
                             label="where your requests stand", grant=ledger.NONE)
            judged = await self._db(self._judged, who, case, contact, [ask], tree)
            await self._db(ledger.write, who.user_id, who.org_id, case.id, judged)
            await self._db(self.store.move, who.user_id, who.org_id, case.id, REPLYING,
                           "They asked only where their requests stand: answered from Rouh's "
                           "records, with the status of each.",
                           route="status", approved_reply=answer, proposed_reply=answer)
            return True
        read = [ledger.Ask.of(a) for a in report.get("asks") or []]
        # The same words read again are read as they were: an ask already understood keeps what
        # it was made (D34), unless the message or the owner's words for it changed.
        settled = settled_reading(case, same_words=True)
        kept = ledger.keep_settled(read, settled)
        if settled and any(a.as_dict() != b.as_dict() for a, b in zip(read, kept)):
            await self._db(self.store.event, who.user_id, who.org_id, case.id, ASSESSING,
                           SETTLED_SAID + " " + "; ".join(
                               f"\"{text_of(b.named, 90)}\"" for a, b in zip(read, kept)
                               if a.as_dict() != b.as_dict())[:MAX_TEXT])
        read = kept
        old = await self._db(self._asks, who, case.id, every=True)
        merged = ledger.merge_reading(old, read, attempt=case.attempt_no)
        fresh = await self._db(self.store.get, who.user_id, who.org_id, case.id)
        await self._db(self.store.put, who.user_id, who.org_id, case.id, assessment={
            **((fresh.assessment if fresh is not None else case.assessment) or {}),
            "reading": {"key": reading_key(case), "at": time.time(),
                        "asks": ledger.settled_of(merged)}})
        # Judged against this reading, now the settled one.
        case = await self._db(self.store.get, who.user_id, who.org_id, case.id) or case
        judged = await self._db(self._judged, who, case, contact, merged, tree)
        await self._db(ledger.write, who.user_id, who.org_id, case.id, judged)
        reply = str(report.get("reply") or "").strip() if report.get("addressed_to_rouh") else ""
        await self._db(self.store.put, who.user_id, who.org_id, case.id, route="asks",
                       proposed_reply=reply, approved_reply=reply)
        await self._db(self.store.trace, who.user_id, who.org_id, case.id, "ledger",
                       mode="assess", attempt=case.attempts, asks=[a.as_dict() for a in judged],
                       contact=contact.snapshot() if contact is not None else None,
                       held=sorted(tree.held(contact)) if contact is not None else [])
        live = ledger.live(judged)
        if live:
            await self._db(self.store.event, who.user_id, who.org_id, case.id, ASSESSING,
                           "The ledger: " + "; ".join(
                               f"\"{a.named[:100]}\" {ledger.WORDS[a.status].lower()}"
                               for a in live)[:MAX_TEXT])
        if outcome == "no_action" and not live:
            await self._db(self.store.move, who.user_id, who.org_id, case.id, NOTIFYING,
                           "Nothing to do or answer: " + (str(report.get("summary") or "")
                                                          or "Rouh found nothing it asks."),
                           route="nothing", outcome="Nothing needed doing, and nothing was sent.")
            return True
        await self.sync_decision(who, case.id)
        return await self._go(who, case.id)

    async def _go(self, who, case_id: int, said: str = "") -> bool:
        """The next step from the ledger: the start for what is allowed or approved, else the
        gate's message, which says what waits and answers what was only a question (D18)."""
        case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
        asks = await self._db(self._asks, who, case_id)
        todo = ledger.to_do(asks)
        # The permission of a task they hold is what they asked for: done here, never handed to
        # a run, which would find nothing to do but say they need it (Petar, 21 October 2026).
        access = [a for a in todo if a.access]
        if access:
            # What it lets them do now goes with it, in their language, into what they are told.
            contact = await self._db(self.contact_of, who, case)
            levels = await self._db(self._task_levels, who, contact, access)
            access = [ledger.access_done(a, attempt=case.attempt_no, tasks=levels,
                                         language=self._language(case)) for a in access]
            await self._db(ledger.write, who.user_id, who.org_id, case_id, access)
            await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                           "Done by the gate, with nothing run: " + "; ".join(
                               f"\"{text_of(a.named, 120)}\": {a.evidence[-1]['said']}"
                               for a in access))
            asks = await self._db(self._asks, who, case_id)
            todo = ledger.to_do(asks)
        work = [a for a in todo if not a.answer_only]
        if work:
            await self._db(self.store.move, who.user_id, who.org_id, case_id, WORKING,
                           (said + " " if said else "") + f"Starting {len(work)} ask"
                           + ("s" if len(work) != 1 else "") + " now, with only their grants: "
                           + "; ".join(f"\"{a.named[:120]}\"" for a in work)[:1200],
                           attempts=0, turn_started_at=0, job_id="", work_report={},
                           follow_up={}, verified_at=0, verified_said="")
            return True
        if not (case.approved_reply or "").strip() and (case.proposed_reply or "").strip():
            # Run again with nothing to start: the answer written for it before.
            await self._db(self.store.put, who.user_id, who.org_id, case_id,
                           approved_reply=case.proposed_reply)
        await self._db(self.store.move, who.user_id, who.org_id, case_id, REPLYING,
                       (said + " " if said else "") + (
                           "Nothing to start: only an answer goes now." if todo else
                           "Nothing can start now: what it asks waits for you."
                           if ledger.waiting(asks) else "Nothing more to start now."))
        return True

    async def _later_context(self, who, case, report: dict) -> None:
        """A newer message kept on the earlier open cases of its conversation as more context.
        It lapses nothing and runs nothing (D6): what changed is the newer case's own."""
        from .models import MailCase

        if not case.thread_id:
            return
        older = await self._db(lambda: list(
            MailCase.objects.filter(user_id=who.user_id, org_id=who.org_id,
                                    thread_id=case.thread_id, created_at__lt=case.created_at)
            .exclude(id=case.id).exclude(stage__in=(DONE, BLOCKED, MERGED, *JUNKED))
            .order_by("id")))
        summary = " ".join(str(report.get("summary") or "").split())[:400].rstrip(". ")
        words = " ".join(unquoted((case.email or {}).get("body") or "").split())[:300]
        for one in older:
            later = [x for x in one.later or [] if isinstance(x, dict)]
            if any(x.get("key") == case.key for x in later):
                continue
            later.append({"key": case.key, "at": case.created_at, "summary": summary,
                          "words": words})
            await self._db(self.store.put, who.user_id, who.org_id, one.id, later=later[-10:])
            await self._db(self.store.event, who.user_id, who.org_id, one.id, one.stage,
                           f"{LATER_SAID} \"{summary or words}\". It is a case of its own: "
                           f"{self.page_link(case.key)}")

    # --- the start: each ask let through, started as ordinary work (D18) ----------------------

    async def _started(self, who, case, report: dict) -> bool:
        """The start's report: each ask it was given marked started with the work it was
        started as, done when it was done at once or found done already, or failed with why it
        could not start; what it needs that the gate did not decide put on the ask it stops,
        which then waits for the owner (D29). Then the gate's message. The case never waits for any
        of the work, and never looks at how it went."""
        handles = [h for h in (case.work_report or {}).get("handles") or [] if isinstance(h, dict)]
        await self._db(self.store.put, who.user_id, who.org_id, case.id,
                       work_report={**report, "handles": handles})
        asks = await self._db(self._asks, who, case.id)
        todo = [a for a in asks if a.status in (ledger.ALLOWED, ledger.APPROVED)
                and not a.answer_only and not a.access]
        results = {r["id"]: r for r in report.get("asks") or []}
        used: set[int] = set()
        changed = []
        for a in todo:
            got = results.get(a.ident) or {}
            work = _handles_for(a, got, handles, used, len(todo))
            changed.append(ledger.started_as(a, got, work, attempt=case.attempt_no,
                                             ids=_ids_in(got.get("evidence") or "")))
        if changed:
            await self._db(ledger.write, who.user_id, who.org_id, case.id, changed)
        if report.get("needs"):
            # A need that names no ask stops the one that could not start, if one did not.
            among = [a.ident for a in changed if a.status == ledger.FAILED] + \
                [a.ident for a in changed if a.status != ledger.FAILED]
            await self._block(who, case.id, report["needs"], by="the start", tell=False,
                              among=among)
        asks = {a.ident: a for a in await self._db(self._asks, who, case.id)}
        said = [f"\"{text_of(a.named, 90)}\" {ledger.WORDS[a.status].lower()}"
                + (f" as {a.work[-1].get('title')}" if a.work and a.status == ledger.STARTED
                   else f": {a.why}" if a.status == ledger.WAITING else "")
                for a in (asks.get(c.ident, c) for c in changed)]
        content = str(report.get("reply") or "").strip()
        if content:
            await self._db(self.store.put, who.user_id, who.org_id, case.id,
                           approved_reply=content[:MAX_REPLY])
        elif not (case.approved_reply or "").strip() and (case.proposed_reply or "").strip():
            await self._db(self.store.put, who.user_id, who.org_id, case.id,
                           approved_reply=case.proposed_reply)
        await self._db(self.store.move, who.user_id, who.org_id, case.id, REPLYING,
                       ("The start: " + "; ".join(said) + ". From here the work has them."
                        if said else "Nothing was started.")[:MAX_TEXT])
        return True

    async def _adopt(self, who, case) -> bool:
        """A case caught in a step of the old loop after its work had started - waiting on a job,
        being checked or being fixed - put where the gate model has it (D18): the asks that work
        was doing are started, with the jobs it knew of, and it rests. Nothing runs and nothing
        is sent."""
        jobs = job_ids(case)
        handles = [{"kind": "job", "ref": j, "title": f"Job {j}", "at": time.time()}
                   for j in jobs] or [{"kind": "note", "ref": "", "at": time.time(),
                                       "title": "Started before 12 October 2026"}]
        asks = await self._db(self._asks, who, case.id)
        moved = []
        for a in asks:
            if a.status not in (ledger.ALLOWED, ledger.APPROVED):
                continue
            if a.answer_only:
                a.status, a.why = ledger.DONE, "Answered before the gate model."
            else:
                a.status, a.work = ledger.STARTED, handles
                a.why = "Started before the gate model; its work has it."
            moved.append(a)
        if moved:
            await self._db(ledger.write, who.user_id, who.org_id, case.id, moved)
        self._live.pop(case.id, None)
        started = sum(1 for a in moved if a.status == ledger.STARTED)
        await self._rest(who, case.id, f"Moved onto the gate model: {started} ask"
                                       f"{'s' if started != 1 else ''} its work was doing "
                                       "marked started. Nothing ran and nothing was sent.")
        return False

    # --- the one way back to the gate: what the work needs (D18, 4; D29) --------------------

    async def block_asks(self, who, case_id: int, needs: list[dict], *, by: str,
                         among: list[str] | None = None) -> list:
        """What a started ask's work needs that the gate did not decide - a grant they do not
        hold, a hard limit, a task they may not change - put on the ask it stops, which waits
        for the owner in the case's decision, and the contact told what waits. Never a new ask:
        asks come only from the sender's own words (D29). A failure or poor work never comes
        here."""
        async with self._lock(case_id):
            return await self._block(who, case_id, needs, by=by, tell=True, among=among)

    @staticmethod
    def _stopped(asks: list[ledger.Ask], one: dict, among: list[str]) -> ledger.Ask | None:
        """The ask a need stops: the one it names, else the only one the work was doing, else
        the one of them about the task it names, else the first of them as `among` orders them
        (the start puts the ones it could not start first); None when the work was doing
        none."""
        live = [a for a in asks if not a.gone and a.source != "work"]
        named = str(one.get("ask") or "").strip()
        hit = next((a for a in live if named and a.ident == named), None)
        if hit is not None:
            return hit
        doing = sorted((a for a in live if a.ident in among), key=lambda a: among.index(a.ident))
        if len(doing) == 1:
            return doing[0]
        task = ledger.TASK_NEED.match(str(one.get("need") or ""))
        if task:
            about = [a for a in doing or live if a.task == task.group(1)]
            if len(about) == 1:
                return about[0]
        # Work done for several asks at once that does not say which it stops: the first.
        return doing[0] if doing else None

    async def _block(self, who, case_id: int, needs: list[dict], *, by: str, tell: bool,
                     among: list[str] | None = None) -> list:
        """What the work needs, put on the asks it stops. A need is only what the gate did not
        decide (D34): one they hold already - a grant, the task's level - changes nothing, and
        a hard limit nobody's words asked for is no hard limit, so neither relabels the ask nor
        becomes a decision. What the work made of the ask stands: done is done, and a failure is
        tried again by itself."""
        from . import case_actions, grants

        case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
        if case is None:
            return []
        asks = await self._db(self._asks, who, case_id)
        tree = await self._db(grants.tree, who.org_id)
        contact = await self._db(self.contact_of, who, case)
        first = first_name((contact.name if contact is not None else "") or case.sender_name)
        among = list(among or [])
        put: dict[str, ledger.Ask] = {}
        loose, dropped, done = [], [], {}
        for one in needs or []:
            what = " ".join(str((one or {}).get("what") or "").split())
            if not what:
                continue
            need = ledger.limit_of(str(one.get("need") or "").strip().lower())
            if need not in grants.HARD_LIMITS and not ledger.TASK_NEED.match(need):
                # A grant that is not there is no grant: proposed as one instead.
                need = tree.resolve(need)
            a = self._stopped([put.get(x.ident, x) for x in asks], one, among)
            if a is None:
                loose.append(what)
                continue
            if need in grants.HARD_LIMITS and not case_actions.asks_for(need, a.quote):
                # Nothing they wrote asks for that effect: the run inferred it (a contact's "talk to
                # you in the interface" read as his accounts and passwords, decision 323).
                dropped.append((a, what, f"nothing in their words asks for {need}"))
                continue
            b = ledger.blocked(put.get(a.ident, a), what, need=need, attempt=case.attempt_no)
            now = (await self._db(self._judged, who, case, contact, [b], tree))[0]
            if now.status in (ledger.ALLOWED, ledger.APPROVED):
                # What it says it needs, they hold: no need at all.
                if now.access:
                    done[a.ident] = ledger.access_done(
                        now, attempt=case.attempt_no, language=self._language(case),
                        tasks=await self._db(self._task_levels, who, contact, [now]))
                dropped.append((a, what, f"{first} holds it already"))
                continue
            put[a.ident] = b
        if loose:
            await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                           f"{RAISED_SAID} " + "; ".join(f"\"{text_of(w, 160)}\" ({by})"
                                                         for w in loose)
                           + ". It names no ask of theirs, so it is kept here and asks nothing.")
        if dropped:
            await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                           f"{NOT_A_NEED_SAID} " + "; ".join(
                               f"\"{text_of(a.named, 90)}\" ({by}): \"{text_of(w, 200)}\", "
                               f"as {why}" for a, w, why in dropped)
                           + ". The ask stays as it was read.")
        for ident, a in done.items():
            if ident not in put:
                put[ident] = a
        if not put:
            if dropped and case.stage in RESTING and case.stage not in (*JUNKED, MERGED):
                await self.sync_decision(who, case_id)
            return []
        # A permission done here is done, and the judge leaves what is done as it is.
        judged = await self._db(self._judged, who, case, contact, list(put.values()), tree)
        await self._db(ledger.write, who.user_id, who.org_id, case_id, judged)
        await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                       f"{RAISED_SAID} " + "; ".join(
                           f"\"{text_of(a.named, 120)}\" ({by}) "
                           f"{ledger.WORDS[a.status].lower()}: {a.why}" for a in judged))
        if case.stage in RESTING and case.stage not in (*JUNKED, MERGED):
            await self._rest(who, case_id, "The work stopped at what waits for you.")
            if tell:
                await self._tell_blocked(who, case_id, judged)
        else:
            await self.sync_decision(who, case_id)
        return judged

    async def _tell_blocked(self, who, case_id: int, blocked: list[ledger.Ask]) -> None:
        """The contact told which of their asks waits for the owner now, through the outbox (D18,
        4; D29)."""
        case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
        contact = await self._db(self.contact_of, who, case)
        if contact is None or contact.implicit or not contact.trusted or \
                not ((case.assessment or {}).get("assess") or {}).get("addressed_to_rouh"):
            return
        text = ledger.blocked_email(blocked, language=self._language(case),
                                    owner=await self._db(self._owner, who),
                                    first=first_name(contact.name or case.sender_name))
        if not text:
            return
        asks = await self._db(self._asks, who, case_id)
        sent = await outbox.send(self, who, case, kind=outbox.GATE, text=text, asks=asks,
                                 contact=contact)
        for one in sent:
            await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                           (f"Told them what more waits for you ({one.channel}, "
                            f"{one.message_id})." if one.ok else
                            f"Waits to go on {one.channel}: {one.error}" if one.state == "held" else
                            f"Not told on {one.channel}: {one.error}")[:MAX_TEXT])

    # --- what the work sends back (D18, 3 and 6) --------------------------------------------

    async def job_reported(self, run_id: str, report: str) -> bool:
        """A job a case started for an ask has reported. What it wrote for the contact waits a
        few minutes on the case, so results that finish together go in one message
        (`send_results`); what it needs that the gate did not decide is raised as new asks. How
        the job went, and whether its work is good, are the job's own: nothing else of the case
        moves. False when no case started it."""
        from .tenancy import Identity

        if not run_id:
            return False
        found = await self._db(self._of_job, str(run_id))
        if found is None:
            return False
        case, asks = found
        who = Identity(user_id=case.user_id, org_id=case.org_id)
        contact = await self._db(self.contact_of, who, case)
        result, needs, paths = ledger.job_result(report or "", contact.name if contact is not None
                                                 else case.sender_name)
        if result:
            files, refused = case_files.named(paths, case.key) if paths else ([], [])
            await self._db(self._keep_result, case, {
                "asks": [a.ident for a in asks], "job": str(run_id),
                "label": "; ".join(a.named for a in asks)[:300], "text": result[:MAX_REPLY],
                "files": files, "at": time.time()})
            await self._db(self.store.event, case.user_id, case.org_id, case.id, case.stage,
                           f"{RESULT_SAID} job {run_id}, for \"{text_of(asks[0].named, 120)}\". "
                           "It goes to them within a few minutes, with any other that is ready."
                           + (" A file it named cannot go with it: " + " ".join(refused)
                              if refused else ""))
        if needs:
            # What a job needs is put on the ask it was started for (D29).
            await self.block_asks(who, case.id, needs, by=f"job {run_id}",
                                  among=[a.ident for a in asks])
        if not result and not needs:
            await self._db(self.store.event, case.user_id, case.org_id, case.id, case.stage,
                           f"Job {run_id} reported, with no words for them, so nothing went to "
                           "them from it.")
        return True

    def _of_job(self, run_id: str):
        """The case a job was started for, and the asks it was started as, or None."""
        from .models import MailAsk, MailCase

        rows = list(MailAsk.objects.filter(work__contains=[{"kind": "job", "ref": run_id}],
                                           gone=False).order_by("case_id", "n"))
        if not rows:
            return None
        case = MailCase.objects.filter(id=rows[0].case_id).first()
        if case is None:
            return None
        return case, [ledger.Ask.of(r) for r in rows if r.case_id == case.id]

    def _keep_result(self, case, entry: dict) -> None:
        """One result onto its case, to go with any other that comes in within minutes."""
        from django.db import transaction

        from .models import MailCase

        with transaction.atomic():
            row = MailCase.objects.select_for_update().filter(id=case.id).first()
            if row is None:
                return
            kept = [r for r in row.results or [] if isinstance(r, dict)
                    and r.get("job") != entry.get("job")]
            row.results, row.updated_at = [*kept, entry][-20:], time.time()
            row.save(update_fields=["results", "updated_at"])

    def _take_results(self, case_id: int) -> list[dict]:
        """A case's waiting results, taken off it to be sent: once, under the row's lock."""
        from django.db import transaction

        from .models import MailCase

        with transaction.atomic():
            row = MailCase.objects.select_for_update().filter(id=case_id).first()
            if row is None or not row.results:
                return []
            taken = [r for r in row.results if isinstance(r, dict)]
            row.results, row.updated_at = [], time.time()
            row.save(update_fields=["results", "updated_at"])
        return taken

    async def send_results(self, *, now: float | None = None) -> int:
        """Every case's results that have waited `RESULT_GROUP_SECONDS` for others, sent: all
        that one case has ready, in one message through the outbox (D18, 6). Returns how many
        messages went."""
        from .models import MailCase
        from .tenancy import Identity

        now = now or time.time()
        rows = await self._db(lambda: list(MailCase.objects.exclude(results=[]).values_list(
            "user_id", "org_id", "id", "results")))
        went = 0
        for user_id, org_id, case_id, results in rows:
            first_at = min([float(r.get("at") or 0) for r in results or []
                            if isinstance(r, dict)] or [now])
            if now - first_at < RESULT_GROUP_SECONDS:
                continue
            who = Identity(user_id=user_id, org_id=org_id)
            async with self._lock(case_id):
                taken = await self._db(self._take_results, case_id)
                if taken:
                    went += await self._send_result(who, case_id, taken)
        return went

    async def _send_result(self, who, case_id: int, taken: list[dict]) -> int:
        case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
        contact = await self._db(self.contact_of, who, case)
        if contact is None or contact.implicit or not contact.trusted:
            await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                           "What the work sent back did not go: they are not on your Trusted "
                           "contacts now.")
            return 0
        text = ledger.results_email(taken, language=self._language(case),
                                    owner=await self._db(self._owner, who),
                                    first=first_name(contact.name or case.sender_name))
        files = [f for r in taken for f in r.get("files") or [] if isinstance(f, dict)]
        sent = await outbox.send(self, who, case, kind=outbox.RESULT, text=text, files=files,
                                 contact=contact, by_email=by_email(case, contact))
        for one in sent:
            await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                           (f"{RESULTS_WENT_SAID} ({len(taken)} result"
                            f"{'s' if len(taken) != 1 else ''}, from "
                            + ", ".join(f"job {r.get('job')}" for r in taken)
                            + f") on {one.channel} ({one.message_id})." if one.ok else
                            f"What the work sent back waits to go on {one.channel}: {one.error}"
                            if one.state == "held" else
                            f"What the work sent back did not go on {one.channel}: "
                            f"{one.error}")[:MAX_TEXT])
        return 1 if any(s.ok for s in sent) else 0

    # --- failure: never a block, only the owner's to look at (D11) ---------------------------

    async def _failed(self, who, case_id: int, why: str, *, only_work: bool = False) -> None:
        """Rouh could not go on: what was being started is failed, with why, and the case rests
        for the owner's Redo. Never blocked: only he declines (D11). With `only_work`, the gate's
        message still goes for what was started and what was only an answer."""
        why = (why or "Something stopped it.").strip()[:MAX_TEXT]
        self._live.pop(case_id, None)
        asks = await self._db(self._asks, who, case_id)
        if not asks:
            case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
            await self._db(ledger.write, who.user_id, who.org_id, case_id, [ledger.whole(
                case.subject or "(the whole message)", label="the whole message",
                status=ledger.FAILED, why=why)])
        else:
            case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
            failing = [ledger.failed_as(a, why, attempt=case.attempt_no if case else a.attempt)
                       for a in asks if a.status in (ledger.ALLOWED, ledger.APPROVED)
                       and (not only_work or not a.answer_only)]
            await self._db(ledger.write, who.user_id, who.org_id, case_id, failing)
        await self._db(self.store.event, who.user_id, who.org_id, case_id,
                       (await self._db(self.store.get, who.user_id, who.org_id, case_id)).stage,
                       f"Failed: {why}")
        if only_work:
            await self._db(self.store.move, who.user_id, who.org_id, case_id, REPLYING,
                           "Only what was started goes, and the message says truly what was "
                           "not.")
            return
        await self._rest(who, case_id, f"It waits for your Redo: {why}")

    # --- the gate's messages, through the one outbox (D4, D5, D18) -------------------------

    async def _tell(self, who, case) -> bool:
        """The gate's message, once, through the outbox on every channel of the request: the
        first one after the reading - the answer, what is allowed and started and what needs
        the owner and waits - or one for a batch of his decisions, or one for what the work raised.
        Each says only what the gate itself decided; nothing goes when it would say nothing new.
        What was only an answer is done by it."""
        contact = await self._db(self.contact_of, who, case)
        asks = await self._db(self._asks, who, case.id)
        report = (case.assessment or {}).get("assess") or {}
        content = (case.approved_reply or "").strip()
        answers = [a for a in asks if a.answer_only and a.status in (ledger.ALLOWED,
                                                                      ledger.APPROVED)]
        if not report.get("addressed_to_rouh") and case.route != "status":
            for a in answers:
                a.status, a.attempt = ledger.DONE, case.attempt_no
                a.why = "It was not written to Rouh, so it needed no answer from Rouh."
            await self._db(ledger.write, who.user_id, who.org_id, case.id, answers)
            await self._db(self.store.move, who.user_id, who.org_id, case.id, NOTIFYING,
                           "It was not written to Rouh, so nothing is sent to them.")
            return True
        # The answers are done by this very message: said as done in it.
        for a in answers:
            a.status, a.attempt = ledger.DONE, case.attempt_no
        owner = await self._db(self._owner, who)
        first = first_name((contact.name if contact is not None else "") or case.sender_name)
        lang = self._language(case)
        if case.route == "status":
            kind, text = outbox.STATUS, content
        elif case.route in ("decided", "itself") and not (case.instruction and content):
            # Run by itself only once the owner let them have what it needs: their decision too.
            kind = outbox.DECIDED
            text = ledger.decided_email(
                asks, await self._db(outbox.last_said, who.user_id, who.org_id, case.id),
                language=lang, owner=owner, first=first,
                reason=str(((case.assessment or {}).get("decided") or {}).get("reason") or ""))
            if not text.strip() and answers and content:
                # Nothing the owner decided is new, and an answer still waits to go: the answer
                # goes, as it would have the first time (D34, a run again by itself).
                kind = outbox.GATE
                text = ledger.first_email(content, asks, language=lang, owner=owner, first=first)
        else:
            kind = outbox.GATE
            text = ledger.first_email(content, asks, language=lang, owner=owner, first=first)
        if not text.strip():
            if answers and kind == outbox.GATE and not content:
                answers = [ledger.failed_as(a, "Rouh wrote no answer to send.",
                                            attempt=case.attempt_no) for a in answers]
                await self._db(ledger.write, who.user_id, who.org_id, case.id, answers)
            await self._db(self.store.move, who.user_id, who.org_id, case.id, NOTIFYING,
                           "Nothing new to tell them, so nothing was sent.")
            return True
        files = files_of(case) if kind == outbox.GATE else []
        claim = case_files.claims(text)
        if claim and not files:
            await self._failed(who, case.id, f"The message says something is attached, and "
                                             f"there is no file: \"{claim}\". Nothing was sent.")
            return True
        sent = await outbox.send(
            self, who, case, kind=kind, text=text, asks=asks, files=files, contact=contact,
            by_email=by_email(case, contact), started_by_owner=bool(case.instruction))
        went = [s for s in sent if s.state in outbox.GONE]
        waits = bool(went) and all(s.state == "held" for s in went)
        held = [s for s in sent if s.state == "refused" and "never sent" in s.error]
        for one in sent:
            await self._db(self.store.event, who.user_id, who.org_id, case.id, REPLYING,
                           (f"Told them on {one.channel} ({one.message_id})"
                            + (", with " + case_files.said(files) if files and
                               one.channel == "email" else "") + "." if one.ok else
                            f"May have gone on {one.channel} before a restart; not sent again."
                            if one.state == "unknown" else
                            f"Written, and it waits to go on {one.channel}: {one.error}"
                            if one.state == "held" else
                            f"Not sent on {one.channel}: {one.error}"))
        if held:
            answers = [ledger.failed_as(a, held[0].error, attempt=case.attempt_no)
                       for a in answers]
            await self._db(ledger.write, who.user_id, who.org_id, case.id, answers)
            await self._db(self.store.move, who.user_id, who.org_id, case.id, NOTIFYING,
                           held[0].error, outcome="Nothing was sent: " + held[0].error)
            return True
        if went or (sent and all(s.state == "refused" for s in sent)):
            ids = [s.message_id for s in went if s.message_id]
            for a in answers:
                a.why = "Answered; the answer waits to go." if waits else "Answered." if went else "Answered before; nothing new to say."
                a.evidence = [*a.evidence, ledger.evidence_line(
                    "The answer is written and waits to go" if waits else
                    "Answered in the gate's message" if went else "The same answer went before",
                    ids=ids, attempt=case.attempt_no)]
            await self._db(ledger.write, who.user_id, who.org_id, case.id, answers)
            await self._db(self.store.move, who.user_id, who.org_id, case.id, NOTIFYING,
                           "Their answer is written and goes when it can." if waits else
                           "Told them." if went else "Nothing new to say, so nothing was sent.",
                           replied_at=time.time() if went and not waits else case.replied_at,
                           reply_message_id=(ids[0] if ids else case.reply_message_id),
                           sent_reply=text[:MAX_REPLY] if went else case.sent_reply)
            return True
        if not sent:
            await self._failed(who, case.id, "There is no channel left to tell them on: their "
                                             "Telegram account is not linked to them any more.")
            return True
        trouble = "; ".join(f"{s.channel}: {s.error}" for s in sent if s.state == "failed")
        answers = [ledger.failed_as(a, f"The message did not go ({trouble}).",
                                    attempt=case.attempt_no) for a in answers]
        await self._db(ledger.write, who.user_id, who.org_id, case.id, answers)
        await self._db(self.store.move, who.user_id, who.org_id, case.id, NOTIFYING,
                       f"The message did not go: {trouble}")
        return True

    async def _notify(self, who, case) -> bool:
        """The run is over: the thread archived when the answer closed the matter, and the case
        resting where its ledger says."""
        inbox, _trouble = await self._archive(who, case)
        await self._rest(who, case.id, "Done." + (f" {inbox}" if inbox else ""))
        return True

    async def _rest(self, who, case_id: int, said: str = "") -> None:
        """The case at rest, where its ledger says (D1), with its one decision as the ledger
        is now (D8). Nothing moves it again but the owner (D6)."""
        case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
        if case is None:
            return
        asks = await self._db(self._asks, who, case_id)
        stage = ledger.rest_stage(asks)
        contact = await self._db(self.contact_of, who, case)
        from . import grants

        tree = await self._db(grants.tree, who.org_id)
        line = ledger.why_line(asks, tree=tree,
                               contact_name=contact.name if contact is not None else "")
        waits = await self._db(outbox.held, who.user_id, who.org_id, case_id)
        if waits:
            line = outbox.HELD_SAID + ("" if stage == DONE else f" {line}")
        await self._db(self.store.move, who.user_id, who.org_id, case_id, stage,
                       (said + " " if said else "") + line, outcome=line[:MAX_TEXT],
                       turn_started_at=0)
        self._live.pop(case_id, None)
        await self.sync_decision(who, case_id)
        await self._seen(who, case_id)

    async def _archive(self, who, case) -> tuple[str, bool]:
        """Once an answer that closes the matter went, its thread out of the inbox (Petar, 4
        October 2026); left there while anything of it is open."""
        if not case.replied_at or not case.thread_id or by_message(case):
            return "", False
        asks = await self._db(self._asks, who, case.id)
        open_ = ledger.needs_owner(asks)
        leaves = next((str(r.get("leaves_open") or "").strip()
                       for r in (case.assessment or {}).values()
                       if isinstance(r, dict) and str(r.get("leaves_open") or "").strip()), "")
        if open_ or leaves:
            said = ("The thread is left in your inbox, as the matter is still open: "
                    + (f"{len(open_)} ask{'s' if len(open_) != 1 else ''} not done yet"
                       if open_ else leaves.rstrip(".")) + ".")
            await self._db(self.store.event, who.user_id, who.org_id, case.id, case.stage, said)
            return said, False
        try:
            await self.alerts.box(who, case.message_id).modify_thread(
                case.thread_id, remove=["INBOX", "UNREAD"])
        except Exception as exc:  # noqa: BLE001 - the answer went all the same
            said = f"{where_kept(case)} would not archive the thread: {str(exc) or type(exc).__name__}"
            await self._db(self.store.event, who.user_id, who.org_id, case.id, case.stage,
                           said[:MAX_TEXT])
            return said, True
        await self._db(self.store.event, who.user_id, who.org_id, case.id, case.stage,
                       f"Archived the thread ({case.thread_id}) and marked it read, as the "
                       "answer closed the matter.")
        with contextlib.suppress(Exception):
            from .runtime import inboxes_hear

            await inboxes_hear(who, {"thread": case.thread_id, "archived": True})
        return "The thread is archived.", False

    async def _junk(self, who, case, report: dict) -> None:
        """Read as junk: into Gmail's Spam, never deleted, and the case closed and kept."""
        from .mail_alerts import JUNK, JUNK_TO_SPAM

        said = str(report.get("summary") or "").strip()[:400].rstrip(". ")
        about = f": {said}" if said else ""
        refused = await self._to_spam(who, case)
        trouble = refused.rstrip(". ") or refused
        if not refused:
            stage, why = JUNK_SPAM, f"{JUNK_TO_SPAM}{about}."
            outcome = "Junk - moved to Gmail spam, where it can be recovered. Nothing was sent."
        else:
            stage = JUNK_KEPT
            why = (f"Rouh read it and it is junk{about}. It could not be moved to Gmail spam, "
                   f"so it was left where it is: {trouble}.")
            outcome = (f"Junk - not moved: Gmail would not mark it as spam ({trouble}). Nothing "
                       "was sent.")
            if rouhmail_cases.ours(case.message_id):
                why = f"Rouh read it and it is junk{about}. It stays in Rmail."
                outcome = "Junk - left in Rmail. Nothing was sent."
        self._live.pop(case.id, None)
        await self._db(self.store.put, who.user_id, who.org_id, case.id, route="junk",
                       outcome=outcome[:MAX_TEXT])
        await self._db(self.store.move, who.user_id, who.org_id, case.id, stage,
                       why + " Nothing was sent.")
        await self._db(self.alerts.store.record, who.user_id, who.org_id, case.message_id,
                       stage=JUNK, why=why + " Nothing was sent.", error=refused)

    async def _to_spam(self, who, case) -> str:
        """Mark a case's email as spam in Gmail: never trash, never delete."""
        try:
            gmail = self.alerts.box(who, case.message_id)
            await gmail.modify(case.message_id, add=["SPAM"], remove=["INBOX"])
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # whatever it was, the email stays where it is
            return (str(exc) or type(exc).__name__)[:600]
        audit = getattr(self.alerts, "audit", None)
        if audit is not None:
            audit.wrote("mail_cases", case.message_id, f"mark spam {case.message_id}",
                        user_id=who.user_id, org_id=who.org_id)
        return ""

    async def _telegram(self, who, text: str) -> str:
        """One note to the owner: on his screen first, and on his phone if it is left there."""
        from . import notices

        if not await self._db(self.alerts.phone_is, who):
            return "the Telegram bot here reaches somebody else's phone"
        if await notices.phone(text, kind="mail", who=who) is None:
            return "the note could not be given"
        return ""

    async def _seen(self, who, case_id: int) -> None:
        """The mail log's row for this email says where the case got to."""
        case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
        if case is None or case.stage in JUNKED or by_message(case):
            return
        fields = {"stage": seen_stage(case.stage),
                  "why": f"Its case: {STAGE_WORDS.get(case.stage, case.stage)}."
                  + (f" {case.outcome}" if case.outcome else "")}
        if case.replied_at:
            fields["replied"] = True
        await self._db(self.alerts.store.record, who.user_id, who.org_id, case.message_id,
                       **fields)

    # --- the one decision of a case (D8) ---------------------------------------------------

    def decision_items(self, who, case, contact, asks: list[ledger.Ask], tree) -> list[dict]:
        """What the case's one decision lists: every ask only the owner moves, judged now, with what
        it needs and what he can choose for it (`case_state.decision_items`)."""
        listed = contact is not None and not contact.implicit and contact.trusted
        return case_state.decision_items(
            asks, listed=listed, identity_ok=case.identity_ok, tree=tree,
            name=contact.name if contact is not None else case.sender_name)

    async def sync_decision(self, who, case_id: int, *, run_itself: bool = True) -> int:
        """The case's one decision, as its ledger is now (D8): the same one while nothing it
        lists changed, a new one with the old superseded when it did, none when nothing waits.
        The owner's phone is told of a new one, once.

        A resting case with nothing for him to choose - the contact holds what every ask
        needs now - gets no decision at all: it runs as it is (`case_state.runs_itself`, D29),
        unless `run_itself` is off because his own answer runs it next."""
        from . import grants

        case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
        if case is None:
            return 0
        contact = await self._db(self.contact_of, who, case)
        tree = await self._db(grants.tree, who.org_id)
        # What it lists is the ledger judged now, as every page shows it (D15).
        asks = await self._db(self._rejudged, who, case, contact, tree)
        resting = case.stage in RESTING and case.stage not in (*JUNKED, MERGED)
        items = await self._db(self.decision_items, who, case, contact, asks, tree) \
            if resting or ledger.waiting(asks) else []
        if not resting:
            # While it runs only what waits for his decision is asked; approved and failed
            # asks are his once it rests.
            items = [i for i in items if i["status"] == ledger.WAITING]
        itself = resting and case.stage == AWAITING and \
            case_state.runs_itself(asks, case.attempt_no)
        # What failed and is covered is tried again as ordinary work, whatever else waits (D34).
        again = resting and case.stage == AWAITING and case_state.tries_again(asks)
        if itself:
            # Nothing to decide: no decision is put to him (Petar, 16 October 2026).
            items = []
        if (itself or again) and run_itself:
            self._run_soon(who, case.key, case.attempt_no)
        before = await self._db(self.store.decision, who.user_id, who.org_id, case_id)
        seen = {str(i.get("id")) for i in (before.asks if before is not None else []) or []
                if isinstance(i, dict) and before.notified_at}
        print_ = trust.fingerprint(case.key, case.attempt_no if not items else 0,
                                   ledger.decision_signature(asks), [i["id"] for i in items])
        action = "; ".join(f"\"{i['label'] or i['ask']}\" ({i['need']})" for i in items)
        approval_id, made = await self._db(
            self.store.put_decision, who.user_id, who.org_id, case_id, fingerprint=print_,
            items=items, action=action, attempt=case.attempt_no,
            why=("Nothing waits for your choice now: they hold what every ask needs, so it "
                 "runs as it is." if itself else
                 "Nothing waits for you now: every ask is done, started or decided."
                 if not items else
                 "The ledger changed, so this decision was made again with what waits now."))
        if made:
            waiting = [i for i in items if i["status"] == ledger.WAITING]
            failed = [i for i in items if i["status"] == ledger.FAILED and not i["possible"]]
            await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                           "Your decision: " + action[:1500])
            fresh = [i for i in waiting + failed if i["id"] not in seen]
            if not fresh:
                # Nothing in it he was not told of already: his own choice made it.
                await self._db(self.store.approval_told, who.user_id, who.org_id, approval_id)
            elif await self._db(self.store.approval_told, who.user_id, who.org_id,
                                approval_id):
                parts = ([f"{len(waiting)} wait{'s' if len(waiting) == 1 else ''} for you"]
                         if waiting else []) + ([f"{len(failed)} failed"] if failed else [])
                said = await self._telegram(
                    who, f"{case.sender_name}'s {_what(case)}: " + " and ".join(parts) + ".\n"
                    + self.page_link(case.key))
                await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                               "You were sent a note with the link." if not said else
                               f"No note could go to your phone: {said}")
        if not approval_id:
            # Nothing waits for him on it now: the notes that said it did go from his screen.
            from . import notices

            await notices.settled(who, kind="mail", link=self.page_link(case.key))
        with contextlib.suppress(Exception):
            from . import decision_desk

            if decision_desk.LIVE is not None:
                decision_desk.LIVE.poke()
        return approval_id

    def _run_soon(self, who, key: str, attempt: int) -> None:
        """A resting case with nothing for the owner to choose, run as it is, once (D29): as his
        Redo would, said as Rouh's own."""
        if key in self._itself:
            return
        self._itself.add(key)

        async def go() -> None:
            try:
                await self.redo(who, key, attempt=attempt, itself=True)
            except (LookupError, ValueError) as exc:
                log.info("case %s did not run as it is: %s", key[:6], exc)
            except Exception:  # noqa: BLE001 - a run that cannot start leaves it resting
                log.exception("case %s could not run as it is", key[:6])
            finally:
                self._itself.discard(key)

        with contextlib.suppress(RuntimeError):
            self._keep(asyncio.get_running_loop().create_task(go()))

    # --- notes and follow-ups at the owner's word -----------------------------------------------

    #: What the owner can say about a step, for tuning.
    VERDICTS = {"false_alarm": "False alarm", "real_problem": "Real problem"}

    async def remark(self, who, key: str, kind: str, step: str, text: str) -> str:
        """A false alarm or a real problem, said about one step, and why: kept for tuning; a
        false alarm starts one run that fixes what is behind it (`case_fixes.begin`)."""
        case = await self._db(self.store.by_key, who.user_id, who.org_id, key)
        if case is None:
            raise LookupError("There is no such case.")
        if kind not in self.VERDICTS:
            raise ValueError("Say false alarm or real problem.")
        text = (text or "").strip()
        if not text:
            raise ValueError("Say why, in a few words: that is what tunes it.")
        note = await self._db(self.store.note, who.user_id, who.org_id, case.id, kind,
                              step=(step or "")[:80], text=text[:MAX_TEXT], stage=case.stage)
        if kind == "real_problem":
            return "Kept as a real problem, with your reason."
        from . import case_fixes

        started = await case_fixes.begin(self, who, case, step, text[:MAX_TEXT], note)
        return "Kept as a false alarm, with your reason. " + started

    async def send_follow_up(self, who, key: str, text: str, *, why: str) -> str:
        """One more message to a case's sender after its answer, at the owner's own word, through
        the outbox, once (card 1315). Returns the id it went as; ValueError says why not."""
        text = str(text or "").replace("\r\n", "\n").strip()
        why = " ".join(str(why or "").split())
        if not text:
            raise ValueError("There is nothing to send.")
        if len(text) > MAX_REPLY:
            raise ValueError(f"That is longer than a message may be ({MAX_REPLY} characters).")
        if not why:
            raise ValueError("Say whose word it goes on, and why.")
        case = await self._db(self.store.by_key, who.user_id, who.org_id, key)
        if case is None:
            raise LookupError(key)
        if not case.replied_at:
            raise ValueError("This case has not answered yet, so there is nothing to follow up.")
        async with self._lock(case.id):
            contact = await self._db(self.contact_of, who, case)
            sent = await outbox.send(self, who, case, kind=outbox.FOLLOW_UP, text=text,
                                     contact=contact)
            went = [s for s in sent if s.ok or s.state == "held"]
            if not went:
                trouble = "; ".join(s.error for s in sent) or "no channel to send it on"
                await self._db(self.store.event, who.user_id, who.org_id, case.id, case.stage,
                               f"{FOLLOW_UP_FAILED_SAID} ({why}): {trouble}")
                raise ValueError(f"It did not go: {trouble}.")
            await self._db(self.store.event, who.user_id, who.org_id, case.id, case.stage,
                           f"{FOLLOW_UP_SENT_SAID} {why} "
                           + (f"It went as {went[0].message_id}: " if went[0].ok else
                              f"It waits to go: {went[0].error} ") +
                           f"\"{text}\""[:MAX_TEXT])
        return went[0].message_id

    # --- the sweep: only what is mid-run (D6) -----------------------------------------------

    def start(self) -> None:
        if self.task is None or self.task.done():
            self.task = asyncio.get_running_loop().create_task(self._sweeps())

    async def stop(self) -> None:
        for task in [self.task, *self._tasks.values(), *self._side]:
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        self.task = None

    async def sweep(self) -> int:
        """Carry on every case that is mid-run, judge the open ones again as a dry run when what
        decides their asks changed (D15), and remind the owner once of a decision left waiting. A
        case at rest is never read again or run by it (D6). Returns how many cases were carried
        on."""
        from .tenancy import Identity

        chores = getattr(self.alerts, "chores", None)
        if chores is not None:
            try:
                await chores()
            except asyncio.CancelledError:
                raise
            except Exception:  # the cases are carried on whatever the chores did
                log.exception("the mail log's chores stumbled; carrying on with the cases")
        try:
            # Answers a daily limit stopped, sent when there is room (MAIL.md, D38).
            await outbox.release(self)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - they wait for the next sweep
            log.exception("the answers waiting to go could not be sent")
        rows = await self._db(self.store.unfinished)
        for user_id, org_id, case_id in rows:
            self.advance_soon(Identity(user_id=user_id, org_id=org_id), case_id)
        try:
            # What the work sent back for them, several that finished together at once (D18).
            await self.send_results()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a result is never worth the sweep
            log.exception("the results the work sent back could not be sent")
        try:
            # Judged again, never run, when what decides the asks changed since (D15).
            await self.rejudge_open()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - judging again is never worth the sweep
            log.exception("the open cases could not be judged again")
        try:
            await self._remind_all()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a reminder is never worth a case
            log.exception("the reminders of decisions left waiting stumbled")
        try:
            from . import case_fixes

            await case_fixes.settle(self)
        except asyncio.CancelledError:
            raise
        except Exception:  # the cases are carried on whatever the fixes did
            log.exception("the runs fixing false alarms could not be brought up to date")
        return len(rows)

    # --- judged again when what decides changes, and never run (D15) -----------------------

    def _rejudge_print(self, org_id: str) -> str:
        """Everything that can change how an organisation's asks come out: its grants as
        defined now (names, tools, prompts, holding), every contact's grants and settings, and
        the rules in the code (the judge, the hard limits, what each tool may do). Changes when
        any of them does; a deploy that changes the code starts with none kept."""
        import hashlib

        from . import grants, mail_turn
        from .models import ContactGrant, TrustedContact

        tree = grants.tree(org_id)
        nodes = sorted((n.key, n.name, n.parent, n.holding, n.prompt, n.description,
                        list(tree.tools_of(n.key))) for n in tree.live())
        people = list(TrustedContact.objects.filter(org_id=org_id).order_by("id").values_list(
            "id", "user_id", "revision", "updated_at", "trusted", "levels", "beyond",
            "inbox_scope"))
        given = sorted(ContactGrant.objects.filter(org_id=org_id).values_list(
            "contact_id", "grant__key"))
        # Who may change which task: a share of it with them, read or edit (D28).
        from .models import PageGuest

        shares = sorted(PageGuest.objects.filter(org_id=org_id, rel__startswith="_task/")
                        .values_list("rel", "email", "role"))
        # What a delegate already had done in a case's message (`delegation.done_in_case`).
        from django.db.models import Max

        from .models import DelegateAct

        shares.append(("acts", DelegateAct.objects.filter(org_id=org_id).aggregate(
            n=Max("id"))["n"] or 0, ""))
        rules = [sorted(grants.HARD_LIMITS), sorted((k, sorted(v) if isinstance(v, (set, list,
                                                                                tuple)) else v)
                                                    for k, v in mail_turn.EFFECTS.items())]
        # Grants as data, and the capabilities' contracts they are bound to (CAPABILITIES.md):
        # one given, taken back, ended or suspended, or a capability that changed, judges again.
        from . import capabilities, capability_grants
        from .models import CapabilityGrant

        capability_grants.suspend_incompatible(org_id)
        found = capabilities.catalogue()
        rules.append(sorted((c.id, c.version, capabilities.contract_hash(capabilities.contract(c)))
                            for c in found.caps.values()))
        given += sorted(CapabilityGrant.objects.filter(org_id=org_id).exclude(
            state="rejected").values_list("id", "state", "expires_at"))
        raw = json.dumps([nodes, people, given, rules, shares], default=str, sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()[:20]

    async def rejudge_open(self, *, force: bool = False) -> int:
        """Every open case's asks judged again as a dry run, whenever something that can change
        an outcome changed (Petar, 12 October 2026, D15): a contact's grants, a grant's
        definition or prompt, the tools a grant allows or a hard-limit rule, which a deploy
        changes. Statuses are written as the judge gives them, a failed ask a run would do now
        is marked possible, and the case's one decision is made again (D8). Nothing runs and
        nothing is sent: running is still only the owner's Redo or his answer on Decisions (D6).
        Returns how many cases changed."""
        from .models import MailCase
        from .tenancy import Identity

        open_ = await self._db(lambda: list(MailCase.objects.filter(
            stage=AWAITING, merged_into__isnull=True).values_list("user_id", "org_id", "id")))
        changed = 0
        for org_id in sorted({o for _, o, _ in open_}):
            try:
                seen = await self._db(self._rejudge_print, org_id)
            except Exception:  # noqa: BLE001 - a print that cannot be made judges anyway
                log.exception("what decides the asks of %s could not be read", org_id)
                seen = ""
            if not force and seen and self._judged_at.get(org_id) == seen:
                continue
            for user_id, org, case_id in open_:
                if org != org_id:
                    continue
                try:
                    changed += await self._rejudge_one(
                        Identity(user_id=user_id, org_id=org_id), case_id)
                except asyncio.CancelledError:
                    raise
                except Exception:  # noqa: BLE001 - one case never stops the others
                    log.exception("case %s could not be judged again", case_id)
            if seen:
                self._judged_at[org_id] = seen
        return changed

    async def _rejudge_one(self, who, case_id: int) -> int:
        """One resting case judged again, and its decision made again; 1 when an ask moved."""
        from . import grants

        async with self._lock(case_id):
            case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
            if case is None or case.stage != AWAITING:
                return 0
            contact = await self._db(self.contact_of, who, case)
            tree = await self._db(grants.tree, who.org_id)
            asks = await self._db(self._asks, who, case.id)
            judged = await self._db(self._rejudged, who, case, contact, tree, asks, every=True)

            def kept(a: ledger.Ask) -> dict:
                return {k: v for k, v in a.as_dict().items() if k not in ("possible", "missing")}

            moved = [(a, b) for a, b in zip(asks, judged) if kept(a) != kept(b) or b.possible]
            if any(kept(a) != kept(b) for a, b in moved):
                await self._db(ledger.write, who.user_id, who.org_id, case.id, judged)
            judged = ledger.live(judged)
            line = ledger.why_line(judged, tree=tree,
                                   contact_name=contact.name if contact is not None else "")
            stage = ledger.rest_stage(judged)
            if (stage, line[:MAX_TEXT]) != (case.stage, case.outcome):
                await self._db(self.store.put, who.user_id, who.org_id, case.id, stage=stage,
                               outcome=line[:MAX_TEXT])
            news = [(a, b) for a, b in moved if a.status != b.status or b.possible
                    or a.gone != b.gone or a.blocker != b.blocker]
            if news:
                said = f"{REJUDGED_SAID} " + "; ".join(
                    f"\"{text_of(b.named, 90)}\" " + (
                        f"is {FOLDED_SAID[0].lower() + FOLDED_SAID[1:]} {b.why.rstrip('.')}"
                        if b.gone else
                        f"failed, and a run does it: {b.possible}" if b.possible else
                        f"went from {ledger.WORDS.get(a.status, a.status).lower()} to "
                        f"{ledger.WORDS.get(b.status, b.status).lower()}: {b.why.rstrip('.')}")
                    for a, b in news) + ". Nothing ran and nothing was sent."
                events = await self._db(self.store.events, who.user_id, who.org_id, case.id)
                last = next((e["said"] for e in reversed(events)
                             if e["said"].startswith(REJUDGED_SAID)), "")
                if said != last:
                    await self._db(self.store.event, who.user_id, who.org_id, case.id,
                                   case.stage, said[:MAX_TEXT])
            await self.sync_decision(who, case.id)
            return 1 if news else 0

    async def _sweeps(self) -> None:
        from .mail_alerts import FIRST_BEAT_SECONDS

        await asyncio.sleep(min(FIRST_BEAT_SECONDS, SWEEP_SECONDS))
        while True:
            try:
                await self.sweep()
            except asyncio.CancelledError:
                raise
            except Exception:  # the sweep must never kill the app
                log.exception("the mail case sweep stumbled; carrying on")
            await asyncio.sleep(SWEEP_SECONDS)

    async def _remind_all(self) -> None:
        """One reminder to the owner of a decision left waiting their hours (Petar, 6 October 2026).
        To him alone: nothing goes to anybody else from here."""
        from .models import MailApproval, MailCase
        from .tenancy import Identity

        rows = await self._db(lambda: list(MailApproval.objects.filter(
            status="pending", reminded_at=0, notified_at__gt=0).order_by("id")[:50]))
        for approval in rows:
            hours = (await self._db(timing_of, approval.user_id, approval.org_id))["remind_hours"]
            if hours <= 0 or time.time() - approval.asked_at < hours * 3600:
                continue
            who = Identity(user_id=approval.user_id, org_id=approval.org_id)
            case = await self._db(lambda: MailCase.objects.filter(id=approval.case_id).first())
            if case is None or not await self._db(self.store.remind_claim, approval.user_id,
                                                  approval.org_id, approval.id):
                continue
            waited = (time.time() - approval.asked_at) / 3600
            text = (f"Reminder: {case.sender_name}'s {_what(case)}{day_said(case.created_at)} has "
                    f"waited {hours_said(int(waited) if waited >= 1 else waited)} for your "
                    f"decision.\n{self.page_link(case.key)}")
            said = await self._telegram(who, text)
            await self._db(self.store.event, approval.user_id, approval.org_id, case.id,
                           case.stage, f"You were reminded on your phone: {text.splitlines()[0]}"
                           if not said else f"No reminder could go to your phone: {said}")


__all__ = ["CaseDesk", "CaseStore", "HOLDING", "IN_FLIGHT", "RESTING", "STAGE_WORDS",
           "brief_assess", "brief_carry_out", "case_path", "email_digest", "holds_reply",
           "kept_email", "note_work", "unquoted"]
