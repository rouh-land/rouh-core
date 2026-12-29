"""Handing each message on: the owner's own to Rouh as their instruction, anybody else's to its case.

`Handling` is one part of `mail_alerts.MailAlerts`. `handle` is where it is decided whose words a
message is, by the checks in `mail_alerts_senders.py`: only mail from one of the owner's own addresses
that is confirmed to come from there is carried out in a conversation of theirs; everything else goes
to `_handle_case` (`mail_alerts_cases.py`). With it is what brings an email back: the owner asking for
it again (`replay`), and a job started for it that has reported or ended (`work_reported`,
`_reports_missed`).
"""
from __future__ import annotations

import asyncio
import logging
import time

from . import events, my_card, rouhmail_cases
from .mail_alerts_brief import brief, email_card, owner_first, plain_note, recall_words
from .mail_alerts_senders import (address_of, addresses_in, authenticated, checker, sender_checked,
                                  sender_said)
from .mail_alerts_store import GONE, HANDLED, HANDLING, PASSED, UNHANDLED, WAITING, WORKING
from .mail_alerts_words import did_said, excerpt
from .tenancy import Identity

#: The new-mail path's own log, whichever of its files a line is written from.
log = logging.getLogger("rouh.mail_alerts")


class Handling:
    """Each waiting message, one at a time, and what brings one back."""

    # --- handing each message to Rouh ------------------------------------------------------

    def handle_soon(self, who: Identity) -> None:
        """Hand every waiting message to Rouh, one at a time, in the background."""
        self._handle_again.add(who.user_id)
        task = self._handling.get(who.user_id)
        if task is not None and not task.done():
            return
        task = asyncio.get_running_loop().create_task(self._handle_all(who))
        self._handling[who.user_id] = task
        task.add_done_callback(lambda _t, uid=who.user_id: self._handling.pop(uid, None))

    async def _handle_all(self, who: Identity) -> None:
        from .google_api import GoogleSaidNo
        from .google_oauth import NeedsMoreAccess, NeedsReconnect, NotConnected

        while who.user_id in self._handle_again:
            self._handle_again.discard(who.user_id)
            gmail_away = False
            while True:
                row = await self._db(self.store.next_waiting, who.user_id, who.org_id,
                                     only=rouhmail_cases.PREFIX if gmail_away else "")
                if row is None:
                    break
                began = time.monotonic()

                def handled(outcome: str, message_id=row["message_id"]) -> None:
                    # Which email, how long and how it ended, never what it said
                    # (`rouh/events.py`).
                    events.emit("mail.handled", who=who, actor="rouh", source="mail",
                                object_type="mail", object_id=message_id,
                                duration_ms=(time.monotonic() - began) * 1000,
                                props={"outcome": outcome})

                try:
                    await self.handle(who, row)
                    handled("done")
                except asyncio.CancelledError:
                    raise
                except (NotConnected, NeedsReconnect, NeedsMoreAccess, GoogleSaidNo) as exc:
                    # Gmail itself, not the message: it stays waiting, and the
                    # next look tries again.
                    handled("waiting")
                    await self._db(self.store.record, who.user_id, who.org_id,
                                   row["message_id"], stage=WAITING,
                                   error=f"Gmail could not be read just now: {exc}")
                    log.warning("mail for user %s waits: %s", who.user_id, exc)
                    if gmail_away or rouhmail_cases.ours(row["message_id"]):
                        return
                    gmail_away = True   # mail to Rouh's own address does not wait for Google
                except Exception as exc:  # one message must never stop the rest
                    handled("stumbled")
                    log.exception("handling message %s for user %s stumbled",
                                  row["message_id"], who.user_id)
                    await self._db(self.store.record, who.user_id, who.org_id,
                                   row["message_id"], stage=UNHANDLED,
                                   error=f"Rouh stumbled over it ({type(exc).__name__}).")

    async def handle(self, who: Identity, row: dict) -> None:
        """One message, handed on: the owner's own to Rouh, anybody else's to its case.

        The owner's own mail - from one of their addresses, and Gmail confirmed
        it - is their instruction, carried out in a turn of theirs, with its job's report
        handed back to it (`rouh/mail_flow.py`), and this is the same whether it
        has just arrived, was handed back after a restart or because its job
        finished, or they asked for it to be handled again. Everybody else's is a
        case (`_handle_case`).
        """
        from . import mail_flow, mail_turn
        from .google_api import GoogleSaidNo

        user_id, org_id, message_id = who.user_id, who.org_id, row["message_id"]
        gmail = self.box(who, message_id)
        try:
            message = await gmail.message(message_id)
        except GoogleSaidNo as exc:
            if exc.status != 404:
                raise
            await self._db(self.store.record, user_id, org_id, message_id, stage=GONE,
                           why="It was deleted, or moved out of the mailbox, before Rouh "
                               "read it.")
            return
        alert = await self._db(self.store.alert, user_id, org_id)
        mailbox = (message.get("mailbox") or alert.get("mailbox") or "").strip().lower()
        address = address_of(message.get("from", ""))
        mine = await self._db(my_card.own_addresses, user_id, org_id)
        claims_owner = address in [one for one in mine if one != mailbox]
        confirmed, how = sender_checked(message, address, mailbox, mine)
        refuse = passed = ""
        if address != mailbox and await self._db(rouhmail_cases.from_rouh, who, address):
            passed = (f"It came from {address}, another of Rouh's own addresses, and Rouh never "
                      "answers itself.")
        elif rouhmail_cases.ours(message_id):
            # Mail to Rouh's own rouhmail.com address (MAIL.md, D38): what is never handled, and
            # what waits for the owner because nobody confirmed who wrote.
            known = await self._db(self.cases.trust.listed_for, user_id, org_id, address)
            passed = await self._db(rouhmail_cases.pass_over, who, message,
                                    known=claims_owner or known is not None)
            if not passed and confirmed and (claims_owner or (known is not None and known.trusted)):
                await self._db(rouhmail_cases.let_in, who, message)
            if known is not None and not claims_owner and not passed:
                refuse = (f"It says it is from {address}, who is on your Trusted contacts, and "
                          f"their own domain did not confirm it ({how})." if not confirmed else
                          await self._db(rouhmail_cases.too_many, who, address))
        if passed:
            await self._db(self.store.record, user_id, org_id, message_id, stage=PASSED,
                           why=f"{passed} Nothing was sent.")
            return
        if not (claims_owner and confirmed):
            await self._handle_case(who, message, row, address=address, confirmed=confirmed,
                                    how=how, pretender=claims_owner or bool(refuse),
                                    mailbox=mailbox, refuse=refuse)
            return

        if self.cases is not None:
            # Handled before as somebody else's - as before 10 December 2026, when Google Workspace's own
            # key for the owner's domain did not count - it is theirs now, and its case closes.
            closed = await self._db(
                self.cases.store.owners_own, user_id, org_id, message_id,
                f"It is your own email: it came from {address}, one of your own addresses, and "
                f"{checker(message_id)} confirmed it ({how}). So Rouh carries it out as your instruction, and "
                "nothing of it waits on you here.")
            if closed:
                log.info("mail alert %s: case %s closed, the owner's own", message_id, closed)
        owner = await self._db(owner_first, self._tenancy, user_id)
        found = await self._db(self.people.by_address, user_id, org_id, address)
        sender = found[0] if found else None
        on_it = tuple(one for one in addresses_in(message.get("from", ""),
                                                  message.get("to", ""),
                                                  message.get("cc", ""))
                      if one != mailbox)
        before = await self._db(mail_flow.row_of, user_id, org_id, message_id) or {}
        reports = mail_flow._finished_unseen(before)
        # Back to finish: in the conversation it was started in, while it is there.
        chat = await self._chat_for(who, message, was=before.get("chat_id") or "")
        link = self.link(chat)
        await self._db(self.store.record, user_id, org_id, message_id, stage=HANDLING,
                       chat_id=chat, thread_id=message.get("thread_id") or "",
                       from_petar=True, model=await self._db(self._model_in, chat), error="")
        if "UNREAD" in (message.get("labels") or ()):
            # "Mark the email as read if you have read it" - Petar, the same
            # day. It has been read, by the time Rouh is handed it.
            await self._write_mail(who, "mark read", message_id,
                                   gmail.modify(message_id, remove=["UNREAD"]))

        turn = mail_turn.MailTurn(
            user_id=user_id, org_id=org_id, message_id=message_id,
            thread_id=message.get("thread_id") or "", sender=address, on_it=on_it,
            sender_contact=sender.id if sender is not None else "",
            relationship_known=True, from_owner=True, chat_id=chat, link=link)
        # His own words, so automatic recall looks up what they name, as for a message he typed: only on a
        # first reading (a job's report handed back is not his words), and only when Gmail's own header
        # passed it, never on mail that merely claims his address (`authenticated`).
        if not reports and (confirmed if "confirmed" in message else authenticated(
                message.get("authentication") or "", address, mailbox, own=mine)):
            turn.recall_words = recall_words(message)
        loop = asyncio.get_running_loop()
        writes: list[asyncio.Task] = []

        def on_event(what: str, detail: str) -> None:
            task = loop.create_task(asyncio.to_thread(
                self.store.happened, user_id, org_id, message_id, what, detail, time.time()))
            writes.append(task)
            self._keep(task)

        turn.on_event = on_event
        key = user_id, org_id, message_id
        said, trouble, finished = await self._converse_owner_mail(
            who, chat, message, turn, key=key, before=before, reports=reports,
            owner=owner, mailbox=mailbox, address=address, how=how)
        await self._finish_owner_mail(
            who, message, turn, writes, key=key, gmail=gmail, sender=sender,
            link=link, said=said, trouble=trouble, finished=finished)

    async def _converse_owner_mail(self, who: Identity, chat: str, message: dict, turn, *,
                                   key: tuple[str, str, str], before: dict, reports: list,
                                   owner: str, mailbox: str, address: str,
                                   how: str) -> tuple[str, str, bool]:
        """Hand the owner's email, or its new job reports, to its conversation."""
        from . import mail_flow

        user_id, org_id, message_id = key
        said, trouble, finished = "", "", False
        limit = self.turn_minutes * 60
        if self.converse is not None and chat:
            if reports:
                # Back to finish what was started: the email is already on the
                # screen above, so what is said now is only what is new.
                text = mail_flow.resume_note(before, reports, owner=owner)
                finished, said, trouble = await self.converse(who, chat, None, text, turn,
                                                              limit)
                await self._db(mail_flow.seen_reports,
                               await self._db(mail_flow.row_of, user_id, org_id, message_id))
            else:
                text = brief(message, mailbox=mailbox or "the inbox", owner=owner, how=how,
                             done=mail_flow.done_so_far(before) or None,
                             replay=bool(before.get("replays")))
                card = await self._db(lambda: email_card(message, confirmed=(
                    f"{checker(message_id)} confirmed it came from {address}: {how}."), account=who))
                finished, said, trouble = await self.converse(
                    who, chat, card, text, turn, limit)
        else:
            trouble = "Rouh's conversation could not be opened here."
        return said, trouble, finished

    async def _finish_owner_mail(self, who: Identity, message: dict, turn,
                                 writes: list[asyncio.Task], *, key: tuple[str, str, str],
                                 gmail, sender, link: str, said: str, trouble: str,
                                 finished: bool) -> None:
        """Finish mailbox writes and event records before recording the turn's outcome."""
        from . import mail_flow

        user_id, org_id, message_id = key
        if turn.replied and turn.thread_id:
            # "... then reply with the output and results and then you can
            # archive this thread."
            await self._write_mail(who, "archive thread", turn.thread_id,
                                   gmail.modify_thread(turn.thread_id, remove=["INBOX"]))
        # What the tools wrote down is written by tasks of their own; they are
        # let finish before the row is read back, so it says all of it.
        if writes:
            await asyncio.gather(*writes, return_exceptions=True)
        now_row = await self._db(mail_flow.row_of, user_id, org_id, message_id) or {}
        working = bool(mail_flow._open_work(now_row))
        note_error, plain = await self._notify_silent_owner(
            who, message, sender, trouble, link, turn)
        if writes:
            await asyncio.gather(*writes, return_exceptions=True)
        now_row = await self._db(mail_flow.row_of, user_id, org_id, message_id) or {}
        stage = WORKING if working else (HANDLED if finished else UNHANDLED)
        why = did_said(turn.told, turn.replied, turn.drafted, from_owner=True, plain=plain)
        progress = mail_flow.said_for_log(now_row)
        await self._db(self.store.record, user_id, org_id, message_id, stage=stage,
                       why=f"{progress} {why}".strip() if progress else why,
                       answer=said.strip(), sent=bool(now_row.get("sent") or turn.told),
                       replied=bool(now_row.get("replied") or turn.replied),
                       error="; ".join(filter(None, [trouble, note_error])))
        log.info("mail for user %s: message %s %s (told %d, replied %d)", user_id, message_id,
                 stage, len(turn.told), len(turn.replied))

    async def _notify_silent_owner(self, who: Identity, message: dict, sender,
                                   trouble: str, link: str, turn) -> tuple[str, bool]:
        """Give the plain note only when the turn sent neither a note nor an answer."""
        note_error, plain = "", False
        if not turn.told and not turn.replied:
            # He hears of his own email by its answer; with neither an answer
            # nor a note, the plain one goes.
            text = plain_note(message, sender, trouble, link)
            if not await self._db(self.phone_is, who):
                note_error = ("Telegram on this server reaches somebody else's phone, so "
                              "no note went.")
            else:
                # On his screen first, and on his phone if it is left there
                # (`rouh/notices.py`).
                from . import notices

                if await notices.phone(text, kind="mail", who=who) is not None:
                    turn.happened("told", text)
                    plain = True
                else:
                    note_error = "The note could not be given."
        return note_error, plain

    async def replay(self, who: Identity, message_id: str) -> str:
        """The owner asked for one email to be handled as if it had just arrived.

        Wherever it is now - taken out of Spam, moved to another folder, never
        in the inbox at all - it goes down exactly the path new mail does,
        under the same record, keyed by its Gmail id: what was already done
        about it is kept and not done again, and an email Rouh is already in
        the middle of is not started twice.
        """
        from . import mail_flow
        from .google_api import GoogleSaidNo
        from .google_oauth import NeedsMoreAccess, NeedsReconnect, NotConnected

        message_id = (message_id or "").strip()
        if not message_id or len(message_id) > 200:
            return "Say which email, by the id read_recent_mail gave for it."
        try:
            message = await self.box(who, message_id).message(message_id)
        except (NotConnected, NeedsReconnect, NeedsMoreAccess) as exc:
            return f"The mailbox cannot be read: {exc}"
        except GoogleSaidNo as exc:
            if exc.status == 404:
                return f"There is no email {message_id} in the mailbox any more."
            return f"Gmail could not be read just now. Google said: {exc}"
        labels = set(message.get("labels") or ())
        if "DRAFT" in labels:
            return "That is a draft, not an email somebody sent. Nothing was done."
        alert = await self._db(self.store.alert, who.user_id, who.org_id)
        mailbox = (message.get("mailbox") or alert.get("mailbox") or "").strip().lower()
        if mailbox and address_of(message.get("from", "")) == mailbox:
            return f"That was sent from {mailbox} itself, so there is nothing to handle."
        row = await self._db(mail_flow.row_of, who.user_id, who.org_id, message_id)
        who_said = sender_said(message.get("from", ""))
        if row is not None and row.get("stage") in (HANDLING, WAITING):
            return (f"The email from {who_said} is already being handled; it is not started "
                    "twice.")
        if row is not None and row.get("stage") == WORKING:
            names = ", ".join(w.get("run", "") for w in mail_flow._open_work(row))
            return (f"The email from {who_said} is being worked on: the job {names} started "
                    "for it is still running, and the email is finished when its report "
                    "comes back. Nothing was started again.")
        address = address_of(message.get("from", ""))
        mine = await self._db(my_card.own_addresses, who.user_id, who.org_id)
        owners = address in [one for one in mine if one != mailbox] and sender_checked(
            message, address, mailbox, mine)[0]
        # The owner's own mail, confirmed, is never a case: one opened for it before (`handle`) is
        # closed as it is handled now, as theirs.
        case = "" if owners else await self._db(self._case_said, who, message_id)
        if case:
            # Somebody else's email is its case's, once: a second one is never
            # opened, and a blocked one is tried again from its own page.
            return f"The email from {who_said} is already {case} Nothing was started again."
        await self._db(self._replayed, who, message, row)
        self.handle_soon(who)
        return (f"Handed back to the new-mail path: the email from {who_said}, "
                f"\"{message.get('subject') or '(no subject)'}\". It is handled as new mail "
                "is - ‹owner›'s own in a conversation of its own, anybody else's as a case, "
                "never skipped as junk now ‹he› has asked - and ‹owner› is told on Telegram what "
                "came of it."
                + (" What was already done about it is kept and not done again."
                   if row is not None else ""))

    def _replayed(self, who: Identity, message: dict, row: dict | None) -> None:
        from django.db.models import F

        from .models import MailAlertSeen

        message_id = message.get("id") or ""
        if row is None:
            self.store.keep(who.user_id, who.org_id, message_id,
                            sender=sender_said(message.get("from", "")),
                            subject=message.get("subject") or "", stage=WAITING,
                            why="You asked for it to be handled as if it had just arrived.",
                            address=address_of(message.get("from", "")),
                            labels=" ".join(message.get("labels") or ()),
                            snippet=excerpt(message.get("body") or ""),
                            thread_id=message.get("thread_id") or "")
        MailAlertSeen.objects.filter(user_id=who.user_id, org_id=who.org_id,
                                     message_id=message_id).update(
            stage=WAITING, worth=True, at=time.time(), error="",
            labels=" ".join(message.get("labels") or ())[:600],
            replays=F("replays") + 1)
        log.info("mail for user %s: message %s handed back to Rouh on the owner's word",
                 who.user_id, message_id)

    async def work_reported(self, run_id: str, report: str) -> bool:
        """A job started for an email has finished: the email is handed back to Rouh.

        True when the job was an email's, whether or not this report is news,
        so the reporter says nothing about it in the email's conversation.
        """
        from . import mail_flow

        # A server job a case handed a step to (`mail_cases.CaseDesk._hand_off`).
        if await self.cases.job_reported(run_id, report):
            return True
        row = await self._db(mail_flow.email_of_run, run_id)
        if row is None:
            return False
        news = await self._db(mail_flow.work_finished, row, run_id, report)
        row = await self._db(mail_flow.row_of, row["user_id"], row["org_id"],
                             row["message_id"]) or row
        if news and row.get("stage") == WORKING and not mail_flow._open_work(row):
            await self._db(self.store.record, row["user_id"], row["org_id"],
                           row["message_id"], stage=WAITING)
            self.handle_soon(Identity(user_id=row["user_id"], org_id=row["org_id"]))
        log.info("job %s was mail %s's work; its report went back to it (%s)", run_id,
                 row["message_id"], "new" if news else "already had it")
        return True

    def _reports_missed(self, who: Identity) -> int:
        """Emails whose job has ended without its report reaching them, handed back.

        The report comes back by itself (`work_reported`); this is for the one
        that never did - Rouh restarting as it came, a job that died - so an
        email is never left saying it is being worked on for good.
        """
        from . import mail_flow, runs
        from .models import MailAlertSeen

        back = 0
        # bounded: one person's emails still being worked on, of the 500 rows kept for them (`KEEP_SEEN`)
        for row in (MailAlertSeen.objects.filter(user_id=who.user_id, org_id=who.org_id,
                                                 stage=WORKING).values()):
            for one in mail_flow._open_work(row):
                run = runs.get(one.get("run") or "")
                if run is None:
                    continue
                state = runs.status_of(run)
                ended = float(getattr(run, "ended_at", None) or 0) or float(
                    getattr(run, "updated_at", None) or 0)
                if state not in ("idle", "done", "failed", "lost", "killed", "reaped"):
                    continue
                if ended and time.time() - ended < mail_flow.REPORT_GRACE_SECONDS:
                    continue
                said = " ".join(filter(None, [str(getattr(run, "summary", "") or ""),
                                              str(getattr(run, "detail", "") or "")]))
                mail_flow.work_finished(row, one["run"], (
                    f"The job ended ({state}) without its report reaching this email. What "
                    f"the run list says about it: {said or 'nothing'}"))
            row = mail_flow.row_of(who.user_id, who.org_id, row["message_id"]) or row
            if not mail_flow._open_work(row):
                self.store.record(who.user_id, who.org_id, row["message_id"], stage=WAITING)
                back += 1
        return back
