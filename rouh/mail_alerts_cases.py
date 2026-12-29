"""Somebody else's email on its way to its case: what is noticed in it first, and what is skipped.

`Cases` is one part of `mail_alerts.MailAlerts`. `_handle_case` tells the owner what an email shows
whatever else becomes of it (a renewal, a failed payment, a new number in a signature, each from its
own module and behind its own switch), skips junk and machines' mail with the reason on the log, and
opens the case or carries it on (`rouh/mail_cases.py`). Nothing here answers anybody.
"""
from __future__ import annotations

import asyncio
import logging

from . import my_card
from .mail_alerts_senders import checker, junk_because, sender_said
from .mail_alerts_store import HANDLED, HANDLING, JUNK
from .tenancy import Identity

#: The new-mail path's own log, whichever of its files a line is written from.
log = logging.getLogger("rouh.mail_alerts")


class Cases:
    """Everybody's email but the owner's own, up to the case that carries it."""

    async def _handle_case(self, who: Identity, message: dict, row: dict, *, address: str,
                           confirmed: bool, how: str, pretender: bool, mailbox: str = "",
                           refuse: str = "") -> None:
        """Somebody else's email: skipped as junk, or its case opened (or found) and carried on.

        A contact on the Trusted contacts page is theirs, switched on or off;
        anybody else is the implicit contact, who holds nothing and gets no answer at all
        (`trusted.implicit`, G3): their case rests at once, left for the owner. Somebody using one of the owner's own addresses
        without Gmail's word for it is refused on the spot, and is never
        handed their own contact. A message the old path had already answered,
        from before there was one path, is never answered again.
        `mailbox` is the inbox it came to, and `refuse` why nothing of it is read, when that is
        not somebody using an address of the owner's (`rouhmail_cases`).
        """
        from . import trusted as trust
        from .mail_cases import JUNKED, STAGE_WORDS, seen_stage

        user_id, org_id, message_id = who.user_id, who.org_id, message.get("id") or ""
        services = self.services(who, message_id)
        existing = await self._db(self.store.case_keys, user_id, org_id, [message_id])
        if existing and row.get("replays"):
            # The owner asked for it again: a case closed as junk is read afresh,
            # its history kept, wherever the email is now.
            await self._db(self.cases.store.reopen, user_id, org_id, message_id,
                           "You asked for it to be handled again, so Rouh reads it afresh.")
        if not existing and (row.get("replied") or row.get("reply_id")):
            await self._db(self.store.record, user_id, org_id, message_id, stage=HANDLED,
                           why="It had already been answered before every email became a "
                               "case, so nothing more was sent.")
            return
        if not existing and not pretender and not row.get("replays"):
            # Renews soon (night 35, `rouh/renewal_notice.py`): a renewal or a trial's end coming
            # is told before the email is passed over, as a machine's or the nightly run's mail.
            from . import nightly_feature, renewal_notice

            if await asyncio.to_thread(renewal_notice.on, who):
                signed_up = await self._db(nightly_feature.signup_address_in, user_id, org_id,
                                           message.get("to", ""), message.get("cc", ""))
                told = await renewal_notice.seen(who, message, mailbox=mailbox,
                                                 signed_up=signed_up or "")
                if told:
                    log.info("mail alert %s: %s", message_id, told)
            # A payment that did not go through (night 48, `rouh/payment_failed.py`): a service's email
            # that a charge failed is told before it is passed over, as a machine's or the nightly run's mail.
            from . import nightly_feature, payment_failed

            if await asyncio.to_thread(payment_failed.on, who):
                signed_up = await self._db(nightly_feature.signup_address_in, user_id, org_id,
                                           message.get("to", ""), message.get("cc", ""))
                failed = await payment_failed.seen(who, message, mailbox=mailbox,
                                                   signed_up=signed_up or "")
                if failed:
                    log.info("mail alert %s: %s", message_id, failed)
            # Bank details that changed (night 49, `rouh/bank_changed.py`): a sender's email giving a bank
            # account they never gave before is told at once; the first one is only remembered.
            from . import bank_changed

            if await asyncio.to_thread(bank_changed.on, who):
                changed = await bank_changed.seen(who, message, mailbox=mailbox)
                if changed:
                    log.info("mail alert %s: %s", message_id, changed)
            # A document waiting for your signature (night 49, `rouh/sign_request.py`): a signing service's
            # request is told before it is passed over as a machine's mail, and a fake one named.
            from . import sign_request

            if await asyncio.to_thread(sign_request.on, who):
                asked = await sign_request.seen(who, message, mailbox=mailbox)
                if asked:
                    log.info("mail alert %s: %s", message_id, asked)
            # Away, after Rouh wrote (night 38, `rouh/away_after.py`): an out-of-office reply to
            # Rouh's own email is told to the person, then passed over as junk all the same.
            from . import away_after

            if away_after.is_away_reply(message):
                away = await away_after.seen(who, message, mailbox=mailbox)
                if away:
                    await self._db(self.store.record, user_id, org_id, message_id, stage=JUNK,
                                   why=f"{away} No case, and nothing was sent.")
                    return
            # Invited Rouh, not you (night 45, `rouh/rouh_invited.py`): an invitation that leaves the
            # person out and is not on their calendar is told, and the email goes on as before.
            from . import rouh_invited

            if message.get("calendar"):
                try:
                    left_out = await rouh_invited.seen(who, message, services,
                                                       mailbox=mailbox)
                except Exception:  # noqa: BLE001 - the email is handled all the same
                    log.exception("mail alert %s: the invitation could not be checked", message_id)
                    left_out = ""
                if left_out:
                    log.info("mail alert %s: %s", message_id, left_out)
            # A new number in their signature (night 39, `rouh/new_number.py`): a contact's email
            # whose signature has a phone their contact lacks is told, and the email goes on as before.
            from . import new_number

            try:
                number = await new_number.seen(who, message, mailbox=mailbox)
            except Exception:  # noqa: BLE001 - the email is handled all the same
                log.exception("mail alert %s: the signature's numbers could not be read", message_id)
                number = ""
            if number:
                log.info("mail alert %s: %s", message_id, number)
            # A new address for a contact (night 40, `rouh/new_address.py`): a contact writing from an
            # address on none of their cards is told, and the email goes on as before.
            from . import new_address

            try:
                moved = await new_address.seen(who, message, mailbox=mailbox)
            except Exception:  # noqa: BLE001 - the email is handled all the same
                log.exception("mail alert %s: the sender's address could not be checked", message_id)
                moved = ""
            if moved:
                log.info("mail alert %s: %s", message_id, moved)
            # A new company in their signature (night 41, `rouh/new_company.py`): a contact signing with a
            # company their contact does not say is told, and the email goes on as before.
            from . import new_company

            try:
                joined = await new_company.seen(who, message, mailbox=mailbox)
            except Exception:  # noqa: BLE001 - the email is handled all the same
                log.exception("mail alert %s: the signature's company could not be read", message_id)
                joined = ""
            if joined:
                log.info("mail alert %s: %s", message_id, joined)
            # A new job title in their signature (night 43, `rouh/new_title.py`): a contact signing with a
            # job title their contact does not say, at the same company, is told.
            from . import new_title

            try:
                promoted = await new_title.seen(who, message, mailbox=mailbox)
            except Exception:  # noqa: BLE001 - the email is handled all the same
                log.exception("mail alert %s: the signature's job title could not be read", message_id)
                promoted = ""
            if promoted:
                log.info("mail alert %s: %s", message_id, promoted)
            # A new address in their signature (night 44, `rouh/sig_address.py`): a contact signing from a
            # postal address their contact does not have is told.
            from . import sig_address

            try:
                moved_office = await sig_address.seen(who, message, mailbox=mailbox)
            except Exception:  # noqa: BLE001 - the email is handled all the same
                log.exception("mail alert %s: the signature's postal address could not be read", message_id)
                moved_office = ""
            if moved_office:
                log.info("mail alert %s: %s", message_id, moved_office)
            # A new address they told you (night 42, `rouh/told_address.py`): a contact whose email says
            # their address is now another one is told, and the email goes on as before.
            from . import told_address

            try:
                announced = await told_address.seen(who, message, mailbox=mailbox)
            except Exception:  # noqa: BLE001 - the email is handled all the same
                log.exception("mail alert %s: an announced address could not be read", message_id)
                announced = ""
            if announced:
                log.info("mail alert %s: %s", message_id, announced)
        listed = None if pretender else await self._db(
            self.cases.trust.listed_for, user_id, org_id, address)
        if not existing and listed is None and not pretender and not row.get("replays"):
            from . import nightly_feature

            signed_up = await self._db(nightly_feature.signup_address_in, user_id, org_id,
                                       message.get("to", ""), message.get("cc", ""))
            if signed_up:
                await self._db(self.store.record, user_id, org_id, message_id, stage=JUNK,
                               why=f"Kept for the nightly feature run: it was sent to "
                                   f"{signed_up}, an address the run signed up to a service "
                                   "with, and the run reads it there. No case, and nothing "
                                   "was sent.")
                return
            # Asked to open a file (night 46, `rouh/access_asked.py`): Google's request for access to a
            # file in Rouh's Drive is told to the person before it is passed over, as junk all the same.
            from . import access_asked

            try:
                asked = await access_asked.seen(who, message, services,
                                                mailbox=mailbox)
            except Exception:  # noqa: BLE001 - the email is handled all the same
                log.exception("mail alert %s: the request for access could not be read", message_id)
                asked = ""
            if asked:
                await self._db(self.store.record, user_id, org_id, message_id, stage=JUNK,
                               why=f"{asked} No case, and nothing was sent.")
                return
            # Asked in a comment (night 47, `rouh/comment_asks.py`): Google's email that a Docs comment
            # names Rouh is told to the person before it is passed over, as junk all the same.
            from . import comment_asks

            try:
                commented = await comment_asks.seen(who, message, services)
            except Exception:  # noqa: BLE001 - the email is handled all the same
                log.exception("mail alert %s: the comment asking Rouh could not be read", message_id)
                commented = ""
            if commented:
                await self._db(self.store.record, user_id, org_id, message_id, stage=JUNK,
                               why=f"{commented} No case, and nothing was sent.")
                return
            # Did not arrive (night 34, `rouh/not_arrived.py`): a bounce of mail Rouh sent is told
            # to the person before it is passed over, as junk all the same.
            from . import not_arrived

            bounced = await not_arrived.seen(who, message, mailbox=mailbox)
            if bounced:
                await self._db(self.store.record, user_id, org_id, message_id, stage=JUNK,
                               why=f"{bounced} No case, and nothing was sent.")
                return
            junk = junk_because(message)
            if junk:
                await self._db(self.store.record, user_id, org_id, message_id, stage=JUNK,
                               why=f"Skipped as junk: {junk} No case, and nothing was sent.")
                log.info("mail for user %s: message %s skipped as junk", user_id, message_id)
                return
        name = sender_said(message.get("from", ""))
        if listed is not None:
            contact = listed
        else:
            known = [] if pretender else [one for one in await self._db(
                self.people.by_address, user_id, org_id, address)
                if not await self._db(my_card.is_my_card, user_id, org_id, one)]
            contact = trust.implicit(address, name, known[0].id if len(known) == 1 else "")
        # No conversation for a pretender, or for somebody not on the Trusted contacts, whom Rouh
        # does not answer (G3): nothing reads it but the owner, on its page.
        chat = "" if pretender or contact.implicit else await self._chat_for(who, message)
        await self._db(self.store.record, user_id, org_id, message_id, stage=HANDLING,
                       chat_id=chat, thread_id=message.get("thread_id") or "",
                       from_petar=False,
                       model=await self._db(self._model_in, chat) if chat else "", error="")
        case_id = await self.cases.take(
            who, message, contact=contact, chat=chat, identity_ok=confirmed and not pretender,
            identity_said=how, sender=address,
            sender_name=(listed.name if listed is not None else "") or name,
            refuse=refuse or (f"It claims to be from {address}, one of your own addresses, and "
                              f"{checker(message_id)} could not confirm it ({how})."
                              if pretender else ""))
        case = await self._db(self.cases.store.get, user_id, org_id, case_id)
        if case is None or case.stage in JUNKED:
            # Junk on its reading, moved to Spam or left be: the log already says so.
            return
        # Handled only once the case is done: one waiting for the owner's decision,
        # or still being carried, is not (`mail_cases.seen_stage`).
        await self._db(self.store.record, user_id, org_id, message_id,
                       stage=seen_stage(case.stage),
                       why=f"Its case: {STAGE_WORDS.get(case.stage, case.stage)}."
                           + (f" {case.outcome}" if case.outcome else ""),
                       replied=bool(case.replied_at))
        log.info("mail for user %s: message %s is case %s at %s", user_id, message_id,
                 case_id, case.stage)

    def _case_said(self, who: Identity, message_id: str) -> str:
        """Where this message's case is, in words with its page, or "" when it has none."""
        from .mail_cases import STAGE_WORDS, CaseStore, case_path

        found = CaseStore()._q(who.user_id, who.org_id).filter(message_id=message_id).first()
        if found is None:
            return ""
        public = (getattr(self.cfg, "public_url", "") or "").rstrip("/")
        return (f"a case, at \"{STAGE_WORDS.get(found.stage, found.stage)}\""
                + (f" ({found.outcome})" if found.outcome else "")
                + f": {public}{case_path(found.key)}.")
