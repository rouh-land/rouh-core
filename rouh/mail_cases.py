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

**Where it is kept.** This module is the case's course: `CaseDesk` holds the state, takes a
message, judges its asks and carries its case on step by step. What each step does is in its
bases, every one of them working on the state kept here: `case_desk_turns.py` (`Turns`, starting a
turn), `case_desk_answers.py` (`Answers`, what a turn reports and what the work needs),
`case_desk_results.py` (`Results`, what goes to the contact, and the rest), `case_desk_follow.py`
(`Follow`, the one decision, follow-ups and the sweep), `case_desk_choices.py` (`Choices`, the
owner's choices and Redo) and `case_desk_views.py` (`Views`, what the pages draw). Under them are
`case_desk_words.py` (the message as kept, and a case's own words), `case_desk_store.py`
(`CaseStore`, the rows), `case_desk_briefs.py` (what each turn is told, and the reading's report)
and `case_desk_work.py` (what the start makes, and a job's brief). What other modules use of
theirs is reached from here by its own name, as before they were parts.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from . import case_files, case_state, inbox_grants, my_card
from . import mail_ledger as ledger
from . import mail_outbox as outbox
from . import rouhmail_cases
from . import trusted as trust
# The case desk's parts. What this module does not use itself is here for the modules that name
# it as `mail_cases`' own.
from .case_desk_answers import Answers
from .case_desk_briefs import (brief_assess, brief_carry_out, channel_said, findings_of,  # noqa: F401
                               inbox_of)
from .case_desk_choices import Choices
from .case_desk_follow import (FOLLOW_UP_FAILED_SAID, FOLLOW_UP_SENT_SAID,  # noqa: F401
                               SWEEP_SECONDS, Follow)
from .case_desk_results import Results
from .case_desk_store import CaseStore
from .case_desk_turns import MAX_ATTEMPTS, Turns  # noqa: F401
from .case_desk_views import Views, _follow_view  # noqa: F401
from .case_desk_words import (CHANNELS, HOLDING, MAIL_SOURCE, MAX_TEXT, REDO_SAID,  # noqa: F401
                              SAME_REQUEST_MINUTES, TURN_LOST_MINUTES, _noun, _stamp, _what,
                              by_message, case_path, channel_of, email_digest, first_name,
                              holds_reply, hours_said, kept_email, message_text, put_timing,
                              seen_stage, settled_reading, timing_of, unquoted)
from .case_desk_work import (_job_status, job_ids, job_started, note_work, own_paths,  # noqa: F401
                             own_paths_of, redo_job_refusal, redo_task_refusal, work_brief)
from .case_state import (ASSESSING, AWAITING, BLOCKED, CLOSED, DONE, FOLLOW_UP,  # noqa: F401
                         IN_FLIGHT, JUNK_KEPT, JUNK_SPAM, JUNKED, MERGED, NEW, NOTIFYING,
                         REPLYING, RESTING, STAGE_WORDS, VERIFYING, WAITING_JOB, WORKING)

log = logging.getLogger("rouh.mail_cases")

# --- stages ---------------------------------------------------------------------------------

#: The stages, what they are called and which are in flight are `rouh/case_state.py`'s, the
#: one place that says where a case is (MAIL.md, D14), imported above under their old names.

#: How a job's report gives the contact their result, and asks for what the gate did not
#: decide (`work_brief`, `job_reported`).
RESULT_MARK = "For "
NEEDS_MARK = "Needs ‹owner›"

#: How far back a forward of the same message is the same request.
SAME_FORWARD_DAYS = 14

#: What a case's event says after a tool's own answer, so the check counts it as seen.
TOOL_SAID = "The tool said:"

#: What an old case's history said when its check had something read back (`case_trace`).
LOOK_SAID = "Sent to be read back for the check,"
#: How the history says the same request came again, and was attached to its case (D7).
ATTACHED_SAID = "The same request came again, and was attached here:"


# --- the desk ------------------------------------------------------------------------------------


class CaseDesk(Turns, Answers, Results, Follow, Choices, Views):
    """Carries every case - everybody's message but the owner's own - through one run at a time, and
    leaves it resting where its ledger says, until the owner moves it.

    Belongs to `mail_alerts.MailAlerts`, whose Gmail clients, Telegram, conversation opener and
    turn (`converse`) it uses. The state is kept here, with a message's arrival and the step a
    case takes next; what each step does is in its bases, which work on that state: `Turns`,
    `Answers`, `Results`, `Follow`, `Choices` and `Views`.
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


__all__ = ["CaseDesk", "CaseStore", "HOLDING", "IN_FLIGHT", "RESTING", "STAGE_WORDS",
           "brief_assess", "brief_carry_out", "case_path", "email_digest", "holds_reply",
           "kept_email", "note_work", "unquoted"]
