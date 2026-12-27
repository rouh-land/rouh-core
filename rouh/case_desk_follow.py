"""What follows a case at rest: its one decision, notes and follow-ups, and the sweep.

`Follow` is one part of `mail_cases.CaseDesk`, which owns the store, the locks and the state the
sweep keeps. It makes the case's one decision again as its ledger changes (`sync_decision`,
MAIL.md D8), runs a case that has nothing for the owner to choose (`_run_soon`, D29), keeps their
remarks and sends their follow-up through the one outbox (`remark`, `send_follow_up`), and once a
minute carries on what is mid-run, judges the open cases again when what decides them changed and
reminds the owner once of a decision left waiting (`sweep`, `rejudge_open`, `_remind_all`).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time

from . import case_state
from . import mail_ledger as ledger
from . import mail_outbox as outbox
from . import trusted as trust
from .case_desk_words import (MAX_REPLY, MAX_TEXT, _what, day_said, hours_said, text_of, timing_of)
from .case_state import AWAITING, JUNKED, MERGED, RESTING

#: The case desk's own log, whichever of its files a line is written from.
log = logging.getLogger("rouh.mail_cases")

#: How often the sweep carries on the cases that are mid-run.
SWEEP_SECONDS = 60

#: How the history says the asks were judged again when the grants or the rules changed (D15).
REJUDGED_SAID = "Judged again, with nothing run:"
#: How the history says an ask the work raised before 16 October 2026 was put back onto the
#: ask it served, or cleared as nothing left to do (D29).
FOLDED_SAID = "No longer an ask of its own:"
FOLLOW_UP_SENT_SAID = "Sent them a follow-up after the reply:"
FOLLOW_UP_FAILED_SAID = "A follow-up after the reply could not go"


class Follow:
    """The case desk after a case rests, and the beat that carries on what does not."""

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
        # bounded: one organisation's trusted contacts, each added by hand
        people = list(TrustedContact.objects.filter(org_id=org_id).order_by("id").values_list(
            "id", "user_id", "revision", "updated_at", "trusted", "levels", "beyond",
            "inbox_scope"))
        # bounded: one row for each grant one of those contacts holds
        given = sorted(ContactGrant.objects.filter(org_id=org_id).values_list(
            "contact_id", "grant__key"))
        # Who may change which task: a share of it with them, read or edit (D28).
        from .models import PageGuest

        # bounded: three columns of the tasks shared by hand, for the sweep and never a page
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
        # bounded: three columns of the grants given by hand, for the sweep and never a page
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

        # bounded: the ids of the cases waiting for the owner now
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
