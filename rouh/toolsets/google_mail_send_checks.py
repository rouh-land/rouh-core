"""Every check an email passes before it goes: not sent or drafted twice, a day and its date that disagree, a
placeholder left in, a greeting to somebody not on it, a mistyped address, and what is known of who it goes to.

`GoogleMailSendChecks` is a part of `GoogleMailSendTools` (`google_mail_send.py`). `_held_before_sending` asks them all,
in their order, for whichever of Rouh's own addresses an email goes from (`rouh/mail_sends.py`). Each answers with why
it waits, or "" when it is switched off, all is well or it cannot tell, and notes in Evolution that it held an email.
What each looks for is in a module of its own. The two about what goes with an email, a file promised and a link
somebody cannot open, are in `google_mail_send_attached.py`.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from .. import (address_check, attach_promised, away_replies, clock, draft_twice, greeting_name, mail_placeholder,
                sent_twice, their_clock, their_language, their_questions, weekday_check)

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class GoogleMailSendChecks:
    """Why an email waits before it goes, or is not written at all."""

    @staticmethod
    def _not_from_their_turn(verb: str) -> str:
        """Somebody else's email is a case since 30 September 2026, and its reply goes from the case's own
        code, once, after its outcome is recorded (`rouh/mail_cases.py`). No turn about it writes to
        anybody, whatever the email talked it into."""
        return ("Nothing is written from a turn about somebody else's email: its reply is sent by Rouh from "
                f"its case. Put the reply in case_report. Nothing was {verb}.")

    async def _held_before_sending(self, args, *, to: str, cc: str, bcc: str, subject: str, body: str,
                                   reply_to: str, named, sending: bool, turn, box=None, address: str = "") -> str:
        """Why an email waits before it goes, or "" when it may: every check there is, for whichever of
        Rouh's own addresses it goes from (`rouh/mail_sends.py`).

        `box` is the mail of Rouh's rouhmail.com address and `address` that address, when it goes from
        there; left out, it goes from the Google inbox."""
        verb = "sent" if sending else "drafted"
        own = [a for a in (self.google.address() or "", address) if a]
        if sending and not args.get("even_if_sent") and not (args.get("draft_id") or "").strip():
            # Not sent twice (night 39, `rouh/sent_twice.py`): the same email already went today.
            stop = await self._sent_twice(to, cc, bcc, subject, body, box=box)
            if stop:
                return stop
        if (body or subject) and not args.get("days_checked"):
            # A day and its date that disagree (night 48, `rouh/weekday_check.py`): held before it goes.
            stop = await self._weekday_check(subject, body, verb)
            if stop:
                return stop
        if (body or subject) and not args.get("placeholders_checked"):
            # A placeholder left in an email (night 49, `rouh/mail_placeholder.py`): held before it goes.
            stop = await self._mail_placeholder(subject, body, verb)
            if stop:
                return stop
        if body and (to or cc) and not args.get("greeting_checked"):
            # A greeting to somebody not on the email (night 49, `rouh/greeting_name.py`): held before it goes.
            stop = await self._greeting_name(body, to, cc, verb)
            if stop:
                return stop
        if not sending and not args.get("even_if_drafted"):
            # Not drafted twice (night 40, `rouh/draft_twice.py`): the same draft is already in Drafts.
            stop = await self._draft_twice(to, cc, bcc, subject, body)
            if stop:
                return stop
        if sending and not named and not attach_promised.checked(args) and \
                not (args.get("draft_id") or "").strip() and (turn is None or turn.from_owner):
            # A file promised, not attached (night 34, with night 35's said attached, nothing
            # attached, `rouh/attach_promised.py`): the person's own turns only.
            stop = await self._attach_promised(args, subject, body, cards=box is None)
            if stop:
                return stop
        if sending and not args.get("address_checked"):
            # A mistyped address caught (night 33, second run, `rouh/address_check.py`).
            stop = await self._address_check(to, cc, bcc)
            if stop:
                return stop
        if sending and not args.get("links_checked") and not (args.get("draft_id") or "").strip():
            # A link they can open (night 46, `rouh/link_access.py`): a Drive file somebody cannot open.
            stop = await self._link_access(to, cc, bcc, body, own=own)
            if stop:
                return stop
        if turn is None or turn.from_owner:
            # A draft card already on the screen goes as the person sees it.
            on_card = sending and box is None and self._draft_card_for(self.memory.answering_chat(), args) is not None
            if sending and not on_card and not args.get("clock_checked"):
                # On their clock too (night 35, `rouh/their_clock.py`): a time written to
                # somebody on another clock says whose, before it goes.
                who = self.google.person()
                stop = await their_clock.note(
                    who, body, away_replies.people(to, cc, own=own),
                    clock.zone_of(who), sending=True)
                if stop:
                    return stop
            if sending and not on_card and not args.get("language_checked"):
                # In their language (night 36, `rouh/their_language.py`): an email in another
                # language than everybody it goes to writes in waits, and the model is told theirs.
                who = self.google.person()
                stop = await their_language.note(
                    who, body, away_replies.people(to, cc, own=own),
                    clock.zone_of(who), sending=True)
                if stop:
                    return stop
            if sending and not on_card and not args.get("asks_checked"):
                # Their other questions (night 37, `rouh/their_questions.py`): somebody it goes to
                # asked the person something else, still unanswered; held once, to answer it too.
                who = self.google.person()
                stop = await their_questions.note(
                    who, away_replies.people(to, cc, own=own),
                    clock.zone_of(who), reply_to=reply_to, sending=True)
                if stop:
                    return stop
        return ""

    async def _mail_placeholder(self, subject: str, body: str, verb: str) -> str:
        """A placeholder left in an email (night 49, `rouh/mail_placeholder.py`): why it is held, when
        "[Name]" or "{{first_name}}" is still in it; "" when it is off or there is none."""
        who = self.google.person()
        if not await asyncio.to_thread(mail_placeholder.on, who):
            return ""
        stop = mail_placeholder.check(subject, body, verb=verb)
        if stop:
            from .. import evolution

            first = mail_placeholder.found(subject, body)[0]
            await asyncio.to_thread(evolution.used, mail_placeholder.SWITCH, "held", who=who,
                                    detail=first[:200])
        return stop

    async def _greeting_name(self, body: str, to: str, cc: str, verb: str) -> str:
        """A greeting to somebody not on the email (night 49, `rouh/greeting_name.py`): why it is held,
        when the greeting's name is nobody's it goes to; "" when it is off or the name is right."""
        who = self.google.person()
        if not await asyncio.to_thread(greeting_name.on, who):
            return ""
        stop = greeting_name.check(body, to, cc, verb=verb)
        if stop:
            from .. import evolution

            missing = greeting_name.wrong(body, to, cc)[0]
            await asyncio.to_thread(evolution.used, greeting_name.SWITCH, "held", who=who,
                                    detail=", ".join(missing)[:200])
        return stop

    async def _weekday_check(self, subject: str, body: str, verb: str) -> str:
        """A day and its date that disagree (night 48, `rouh/weekday_check.py`): why it is held, when a
        weekday in it is not its date's; "" when it is off or every day is right."""
        who = self.google.person()
        if not await asyncio.to_thread(weekday_check.on, who):
            return ""
        today = datetime.now(clock.zone_of(who)).date()
        stop = weekday_check.check(subject, body, today, verb=verb)
        if stop:
            from .. import evolution

            first = weekday_check.found(f"{subject}\n{body}", today)[0]
            await asyncio.to_thread(evolution.used, weekday_check.SWITCH, "held", who=who,
                                    detail=f"{first['words']!r} is a {first['is']}"[:200])
        return stop

    async def _sent_twice(self, to: str, cc: str, bcc: str, subject: str, body: str, *, box=None) -> str:
        """Not sent twice (night 39, `rouh/sent_twice.py`): why not, when the same email already went
        from the same address of Rouh's in the last day; "" when it is off, new or cannot tell."""
        who = self.google.person()
        if not await asyncio.to_thread(sent_twice.on, who):
            return ""
        try:
            stop, there = await sent_twice.check(box or self.google.services().gmail, to=to, cc=cc, bcc=bcc,
                                                 subject=subject, body=body, zone=clock.zone_of(who))
        except Exception:  # noqa: BLE001 - sent as asked when the Sent mail itself cannot be read
            log.exception("the Sent mail could not be read for the same email")
            return ""
        if stop:
            from .. import evolution

            await asyncio.to_thread(evolution.used, sent_twice.SWITCH, "held", who=who,
                                    detail=f"{subject[:80]!r} already sent")
        return stop

    async def _draft_twice(self, to: str, cc: str, bcc: str, subject: str, body: str) -> str:
        """Not drafted twice (night 40, `rouh/draft_twice.py`): why not, when the same draft is already in
        Rouh's Drafts; "" when it is off, new or cannot tell."""
        who = self.google.person()
        if not await asyncio.to_thread(draft_twice.on, who):
            return ""
        try:
            stop, there = await draft_twice.check(self.google.services().gmail, to=to, cc=cc, bcc=bcc,
                                                  subject=subject, body=body, zone=clock.zone_of(who))
        except Exception:  # noqa: BLE001 - drafted as asked when the Drafts cannot be read
            log.exception("the Drafts could not be read for the same draft")
            return ""
        if stop:
            from .. import evolution

            await asyncio.to_thread(evolution.used, draft_twice.SWITCH, "held", who=who,
                                    detail=f"{subject[:80]!r} already in Drafts")
        return stop

    async def _address_check(self, to: str, cc: str, bcc: str) -> str:
        """A mistyped address caught (night 33, second run, `rouh/address_check.py`): why not,
        when an address is a letter or two off one the person has; "" when it is off or all is well."""
        who = self.google.person()
        if not await asyncio.to_thread(address_check.on, who):
            return ""
        try:
            stop, found = await asyncio.to_thread(address_check.check, who, to, cc, bcc)
        except Exception:  # noqa: BLE001 - sent as asked when the check itself cannot be made
            log.exception("the addresses could not be checked")
            return ""
        if stop:
            from .. import evolution

            await asyncio.to_thread(evolution.used, address_check.SWITCH, "held", who=who,
                                    detail=f"{len(found)} address{'es' if len(found) != 1 else ''} held")
        return stop
