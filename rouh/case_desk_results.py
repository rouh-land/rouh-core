"""What a case tells the contact, and how it comes to rest.

`Results` is one part of `mail_cases.CaseDesk`, which owns the store and the locks. It keeps what
a job sent back and sends what is ready in one message (`job_reported`, `send_results`), fails
what could not go on (`_failed`), sends the gate's message (`_tell`), archives the thread, moves
junk to Gmail's Spam, and rests the case where its ledger says (`_rest`). It also gives the
owner a note (`_telegram`) and keeps the mail log's row (`_seen`). Every message to a contact
goes through the one outbox (`mail_outbox.py`); nothing here sends one itself.
"""
from __future__ import annotations

import asyncio
import contextlib
import time

from . import case_files, rouhmail_cases
from . import mail_ledger as ledger
from . import mail_outbox as outbox
from .case_desk_briefs import by_email
from .case_desk_words import (MAX_REPLY, MAX_TEXT, by_message, first_name, seen_stage, text_of,
                              where_kept)
from .case_desk_work import files_of
from .case_state import (DONE, JUNK_KEPT, JUNK_SPAM, JUNKED, NOTIFYING, REPLYING, STAGE_WORDS)

#: How long a result the work sent back waits for others of the same case to finish, so that
#: several which finish within a few minutes go in one message (D18, 6).
RESULT_GROUP_SECONDS = 3 * 60

#: How the history says a started ask's work sent back its result, raised a need, or that the
#: result went (D18).
RESULT_SAID = "The work sent back a result for them:"
RESULTS_WENT_SAID = "Sent them what the work sent back"


class Results:
    """What goes to the contact of a case, and the case at rest after it."""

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

        # bounded: the asks one job was started for, at most a message's 20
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
        # bounded: the cases whose results came in the last few minutes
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
            if answers and not content:
                # Counted whichever message this would have been: a run by itself is a "decided"
                # one, and while its empty answer was not counted the case ran again without end.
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
