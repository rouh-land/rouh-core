"""Forwarding an email, or a whole conversation, as it came: the one path of both, which inbox it goes from, and the
check that the same one did not already go.

`GoogleMailForwardTools` is a part of `GoogleMailSendTools` (`google_mail_send.py`), which declares these tools. Whose
inbox a call is about is in `google_mail_read.py`, and Gmail tidied once an email has gone in `google_mail.py`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import logging

from .. import clock, forward_twice, inbox, inboxes, mail_turn, untrusted
from .google_mail_read import _missing

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class GoogleMailForwardTools:
    """An email, or a whole conversation, passed on unchanged."""

    async def _forward_mail(self, args, emit):
        """Pass an email on as it came, with Gmail's forward header (`rouh/forwarding.py`).

        Petar, 27 September 2026: asked to forward an airline's flight receipt, Rouh
        read it as text and typed a contact a new email about it with `send_mail`.
        "Don't try to recreate the design, just forward the original." So the
        model names the message and who it goes to, and everything that goes
        out below its note is read out of Gmail here, never out of the model.
        """
        return await self._forward(args, emit, whole_thread=False)

    async def _forward_thread(self, args, emit):
        """Pass on a whole conversation as one email, as Gmail's Forward all does.

        Petar, 4 October 2026: "I have an email thread from Sam Rivera ...
        forward that entire thread to <a contact>". Every message of it, each as it
        came, with every file (`google_api.Gmail.forward_thread`).
        """
        return await self._forward(args, emit, whole_thread=True)

    async def _forward(self, args, emit, *, whole_thread: bool):
        """`forward_mail` and `forward_thread`: from Rouh's inbox, or one of the person's.

        From one of the person's own inboxes only when they allowed forwarding
        from it in Settings (`inboxes.open_to_forward`), and then it goes from
        their address and nothing of Rouh's inbox is touched afterwards.
        """
        from ..tools import _google_trouble

        message_id = (args.get("message_id") or "").strip()
        to = (args.get("to") or "").strip()
        cc, bcc = (args.get("cc") or "").strip(), (args.get("bcc") or "").strip()
        if not message_id:
            return "Say which email, by the id read_recent_mail or read_mail gave for it."
        if not to:
            return "Say who it goes to."
        turn = mail_turn.now()
        if turn is not None and not turn.from_owner:
            return untrusted.ours("An email from somebody else cannot have ‹owner›'s mail "
                                  "forwarded. Nothing was sent.")
        gmail, theirs, refused = await self._forwarding_from(args, message_id)
        if refused:
            return refused
        if not args.get("even_if_forwarded"):
            # Not forwarded twice (night 41, `rouh/forward_twice.py`): the same forward already went.
            stop = await self._forward_twice(gmail, message_id, to, cc, bcc, whole_thread)
            if stop:
                return untrusted.ours(stop)
        chat = self.memory.answering_chat()
        note = (args.get("note") or "").strip()
        try:
            if whole_thread:
                wrote = await gmail.forward_thread(
                    message_id, to, note=note, subject=(args.get("subject") or "").strip(),
                    cc=cc, bcc=bcc, with_files=not args.get("without_files"),
                    most=inbox.FORWARD_BYTES)
            else:
                wrote = await gmail.forward(
                    message_id, to, note=note, subject=(args.get("subject") or "").strip(),
                    cc=cc, bcc=bcc, keep=[] if args.get("without_files") else None,
                    most=inbox.FORWARD_BYTES)
        except Exception as exc:
            return _google_trouble(exc)
        count = int(wrote.get("messages") or 0)
        what = (f"the whole conversation of {count} email{'s' if count != 1 else ''} with "
                f"{message_id}" if whole_thread else message_id)
        said = f"Forwarded {what} to {wrote['to']}"
        if theirs is not None:
            said += f", from {theirs.said()}, as them"
        if wrote.get("cc"):
            said += f", copying {wrote['cc']}"
        said += f" - subject {wrote['subject']!r} - message id {wrote.get('id') or 'unknown'}"
        files = wrote.get("files") or []
        said += (f" - with {'its' if not whole_thread else 'their'} {len(files)} "
                 f"file{'s' if len(files) != 1 else ''}: " + ", ".join(files)) if files else ""
        tool = "forward_thread" if whole_thread else "send_mail"
        if theirs is not None:
            self.google.wrote(tool, wrote["to"], said, account=theirs.email)
            return untrusted.ours(
                said + ". It went as the original" + (" emails" if whole_thread else " email")
                + ", unchanged, under Gmail's forwarded message header"
                + (", with your note above it" if note else "")
                + ". Nothing else in that inbox was touched.")
        if wrote.get("id"):
            self._remember_sent(str(wrote["id"]), str(wrote.get("to") or ""))
        self.google.wrote(tool, wrote["to"], said)
        tidied = await self._after_sent(chat, wrote,
                                        conversation=str(wrote.get("forwarded_thread") or ""),
                                        drafts=False)
        await tidied.draw(emit)
        return untrusted.ours(
            said + ". It went as the original" + (" emails" if whole_thread else " email")
            + ", unchanged, under Gmail's forwarded message header"
            + (", with your note above it" if note else "") + "." + tidied.told())

    async def _forward_twice(self, gmail, message_id: str, to: str, cc: str, bcc: str,
                             whole_thread: bool) -> str:
        """Not forwarded twice (night 41, `rouh/forward_twice.py`): why not, when the same email was already
        forwarded to the same people in the last day; "" when it is off, new or cannot tell."""
        who = self.google.person()
        if not await asyncio.to_thread(forward_twice.on, who):
            return ""
        try:
            stop, there = await forward_twice.check(gmail, message_id, to=to, cc=cc, bcc=bcc,
                                                    zone=clock.zone_of(who), whole_thread=whole_thread)
        except Exception:  # noqa: BLE001 - forwarded as asked when the Sent mail itself cannot be read
            log.exception("the Sent mail could not be read for the same forward")
            return ""
        if stop:
            from .. import evolution

            await asyncio.to_thread(evolution.used, forward_twice.SWITCH, "held", who=who,
                                    detail=f"{str((there or {}).get('subject') or '')[:80]!r} already forwarded")
        return stop

    async def _forwarding_from(self, args, message_id: str):
        """Which inbox a forward goes from, as (gmail, theirs, refusal).

        `theirs` is None for Rouh's own inbox, and the person's inbox
        (`inboxes.Theirs`) otherwise. With no inbox named, a message Rouh's
        inbox does not hold is looked for in theirs, as every write does
        (`_refused_theirs`), so "forward that one" about one of their emails
        goes from theirs when they allowed it and is told why not when not.
        """
        from ..tools import _google_trouble

        asked, refused = await self._whose(args, default=inboxes.ROUH)
        if refused:
            return None, None, refused
        who = self.google.person()
        if asked == inboxes.ROUH:
            blocked = self.google.not_ready_because()
            named = str(args.get("inbox") or "").strip()
            if not blocked and (named or not message_id):
                return self.google.services().gmail, None, ""
            if not blocked:
                try:
                    await self.google.services().gmail.headers(message_id)
                    return self.google.services().gmail, None, ""
                except Exception as exc:  # noqa: BLE001
                    if not _missing(exc):
                        return self.google.services().gmail, None, ""
            one = None if named else await self._theirs_holding(message_id)
            if one is None:
                if blocked:
                    return None, None, blocked
                return self.google.services().gmail, None, ""
        else:
            held, why = await asyncio.to_thread(inboxes.picked, who, asked)
            if not held:
                return None, None, untrusted.ours(why)
            one = held[0]
            if len(held) > 1:
                found = await self._theirs_holding(message_id)
                one = found if found is not None and found in held else one
        try:
            opened = await asyncio.to_thread(inboxes.open_to_forward, who, one)
        except Exception as exc:  # noqa: BLE001 - CannotWrite, NotConnected: said as they are
            return None, None, _google_trouble(exc)
        return opened.gmail, one, ""
