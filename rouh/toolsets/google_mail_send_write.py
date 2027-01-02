"""Sending an email and drafting one: one path, because the two differ only at the last call.

`GoogleMailWriteTools` is a part of `GoogleMailSendTools` (`google_mail_send.py`), which declares these tools.
`_post_mail` asks every check first (`google_mail_send_checks.py`), `_post_mail_checked` is the rest, and
`_remember_sent` keeps what went, for the forwarding tools, the draft's card, the inbox card and Rouh's rouhmail.com
address too. The draft's card, and Gmail tidied once an email has gone, are in `google_mail.py`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import logging

from .. import (artifacts, away_replies, clock, composing, heartbeat, inbox, mail_turn, mailfiles, not_arrived,
                rouhmail_cases, telegram_chat, their_clock, their_language, their_questions, untrusted)
from .google_mail import _other_drafts_said, _same_email, _with_files

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class GoogleMailWriteTools:
    """An email sent, or drafted onto a card."""

    async def _send_mail(self, args, emit):
        return await self._post_mail(args, sending=True, emit=emit)

    async def _draft_mail(self, args, emit):
        return await self._post_mail(args, sending=False, emit=emit)

    async def _post_mail(self, args, *, sending: bool, emit=None):
        """Send or draft. One path, because the two differ only at the last call.

        A draft is not only written into Gmail: it is put on the screen as a
        card the person writes in, with the addresses, the subject and the body
        theirs to change and a Send button on it (`rouh/composing.py`). Petar
        asked for exactly that on 24 September 2026, having watched a static
        card go on saying Draft after the reply had gone.

        Sending, when there is such a card in this thread for this message,
        sends **that draft** rather than composing a second copy of it, and
        turns the card over to Sent. That is the other half of what he found:
        "later the draft was still in my Gmail drafts next to the sent reply".

        Either can carry files (`attachments`, found and checked by
        `rouh/mailfiles.py`), and the answer says which went and how big each
        was, so "it has gone with the photo" is something the model read
        rather than something it assumed.
        """
        verb = "sent" if sending else "drafted"
        reply_to = (args.get("reply_to_message_id") or "").strip()
        if rouhmail_cases.ours(reply_to):
            return untrusted.ours("That email came to Rouh's own rouhmail.com address, so it is answered from there: "
                                  f"rouh_mail, action reply, id {rouhmail_cases.number(reply_to)}. Nothing was {verb}.")
        if str(args.get("inbox") or "").strip() or reply_to:
            # Mail goes from Rouh's own inbox only: the person's is read-only,
            # so neither a send from it nor a reply in one of its threads can
            # be made (`rouh/inboxes.py`).
            refused = await self._refused_theirs(
                args, reply_to, "send or draft from it, or reply in its conversations")
            if refused:
                return untrusted.ours(f"{refused} A new email from Rouh's own inbox, to "
                                      f"the same people, can be {verb} instead.")
        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        body = (args.get("body") or "").strip()
        to = (args.get("to") or "").strip()
        subject = (args.get("subject") or "").strip()
        cc, bcc = (args.get("cc") or "").strip(), (args.get("bcc") or "").strip()
        # A draft named by its id with no words for it is sent as it stands in
        # Gmail (`Gmail.send_draft_as_it_is`): its words are already written.
        if not body and not (sending and (args.get("draft_id") or "").strip()):
            return "There is nothing to send: write the message first."
        # A draft already says who it goes to: "send it" with the draft id and
        # nothing else is exactly what the draft's own answer asks for.
        if not to and not reply_to and not (sending and (args.get("draft_id") or "").strip()):
            return "Say who it goes to."
        try:
            named = mailfiles.names_of(args.get("attachments"))
        except mailfiles.Refused as exc:
            return untrusted.ours(f"{exc} Nothing was {verb}.")
        turn = mail_turn.now()
        if turn is not None and not turn.from_owner:
            return untrusted.ours(self._not_from_their_turn(verb))
        if sending and reply_to:
            # Somebody else's email that Rouh is still working through
            # (`rouh/mail_cases.py`) is answered from there, exactly as
            # approved and only once the work is verified, never by a turn
            # that happens to be in its conversation.
            held_by = await asyncio.to_thread(_case_holds_reply, self.google.person(),
                                              reply_to)
            if held_by:
                return untrusted.ours(held_by)
        if reply_to and turn is not None and turn.from_owner and \
                not (args.get("draft_id") or "").strip():
            to, cc = await self._reply_all_to_owner(turn, reply_to, to, cc)
        stop = await self._held_before_sending(args, to=to, cc=cc, bcc=bcc, subject=subject, body=body,
                                               reply_to=reply_to, named=named, sending=sending, turn=turn)
        if stop:
            return untrusted.ours(stop)
        result = await self._post_mail_checked(args, sending=sending, emit=emit, turn=turn,
                                               body=body, to=to, reply_to=reply_to,
                                               subject=subject, cc=cc, bcc=bcc, named=named)
        if turn is None or turn.from_owner:
            # Away, said their automatic reply (night 34, `rouh/away_replies.py`): only in the
            # person's own turns, never in a turn about somebody else's email.
            who = self.google.person()
            away = await away_replies.note(
                who, away_replies.people(to, cc, own=[self.google.address() or ""]), clock.zone_of(who))
            if not sending and not str(result).startswith(("Nothing", "There is nothing")):
                # On their clock too (night 35, `rouh/their_clock.py`): told after a draft.
                away += await their_clock.note(
                    who, body, away_replies.people(to, cc, own=[self.google.address() or ""]),
                    clock.zone_of(who), sending=False)
                # In their language (night 36, `rouh/their_language.py`): told after a draft.
                away += await their_language.note(
                    who, body, away_replies.people(to, cc, own=[self.google.address() or ""]),
                    clock.zone_of(who), sending=False)
                # Their other questions (night 37, `rouh/their_questions.py`): told after a draft.
                away += await their_questions.note(
                    who, away_replies.people(to, cc, own=[self.google.address() or ""]),
                    clock.zone_of(who), reply_to=reply_to, sending=False)
                if not named:
                    # A file promised, not attached (night 35's part, `rouh/attach_promised.py`):
                    # a draft is made, as the person reads it first, and its missing file is said.
                    away += await self._attach_promised_draft(subject, body)
            if away:
                said = str(result) + away
                return untrusted.ours(said) if isinstance(result, untrusted.Ours) else said
        return result

    async def _reply_all_to_owner(self, turn, reply_to: str, to: str, cc: str) -> tuple[str, str]:
        """Who an answer in the thread of the owner's own email goes to: everybody on it.

        Petar, 1 October 2026: when he writes to Rouh's inbox and copies
        others in, the answer goes to them all, as Gmail's Reply all would
        (`inbox.reply_all_with`), so nobody he wrote to is left out - and
        nobody who was not on the email is added by it. Only a reply in his
        email's own thread: an answer to somebody else's email that he asked
        for is written to whoever he said, as before. A draft named by its id
        already says who it goes to, and is never readdressed here.
        """
        try:
            found = await self.google.services().gmail.message(reply_to)
        except Exception as exc:  # noqa: BLE001 - answered as it was asked
            log.info("could not read %s to reply all to it: %s", reply_to, exc)
            return to, cc
        ours = reply_to == turn.message_id or (
            turn.thread_id and str(found.get("thread_id") or "") == turn.thread_id)
        if not ours:
            return to, cc
        own = set(inbox.own())
        if self.google.address():
            own.add(self.google.address())
        return inbox.reply_all_with(found, own, to, cc)

    async def _post_mail_checked(self, args, *, sending: bool, emit, turn, body: str, to: str,
                                 reply_to: str, subject: str, cc: str, bcc: str, named):
        """The rest of `_post_mail`, once whatever it may send has been checked."""
        from ..tools import _files_store, _google_trouble

        verb = "sent" if sending else "drafted"
        chat = self.memory.answering_chat()
        try:
            found = await asyncio.to_thread(mailfiles.find, named, chat, _files_store())
            files = await asyncio.to_thread(mailfiles.read, found)
        except mailfiles.Refused as exc:
            return untrusted.ours(f"{exc} Nothing was {verb}.")
        gmail = self.google.services().gmail
        held = self._draft_card_for(chat, args) if sending else None
        named_draft = (args.get("draft_id") or "").strip()
        #: The chat the draft's card is in: this one, or the conversation a
        #: note to the phone came from when this turn is his answer to it.
        card_chat = chat
        if sending and held is None and named_draft:
            # Rouh has started again since the card was drawn, or it is an
            # older draft of this chat's than the newest: found by its id among
            # the cards themselves, so it is still the card that is sent.
            held = next((one for one in await asyncio.to_thread(self._open_drafts, chat)
                         if one["draft_id"] == named_draft), None)
            if held is None and (turn is None or turn.from_owner):
                # "Send it" about a draft another conversation wrote: an
                # email's own, whose note on his phone he is answering in
                # General, from the phone or from the box. Its card is in that
                # conversation, and it goes as that card reads, exactly as
                # pressing its Send would send it. By its message id too, which
                # is what a search of Drafts hands back.
                try:
                    named_draft = await gmail.draft_named(named_draft)
                except Exception as exc:
                    return _google_trouble(exc)
                behind = [c for c, one in list(self._draft_cards.items())
                          if c != chat and one.get("draft_id") == named_draft]
                behind += [c for c in telegram_chat.chats_behind()
                           if c != chat and c not in behind]
                for other in behind:
                    held = next((one for one in
                                 await asyncio.to_thread(self._open_drafts, other)
                                 if one["draft_id"] == named_draft), None)
                    if held is not None:
                        card_chat = other
                        break
        card, block = None, {}
        if held is not None:
            # The card as it stands **now**, never as it was drawn: the person
            # has very likely changed it since, and sending anything other
            # than what they are looking at is the whole failure this feature
            # exists to end.
            card = await asyncio.to_thread(artifacts.read, held["card"])
            block = composing.waiting(card) or {}
            if not block:
                held = None
            elif not reply_to:
                # The reply it is a draft of, as the card was drawn: without it
                # the draft is written over as a new email and goes out of the
                # thread it was answering.
                reply_to = str(((composing.sealed(block) or {}).get("args") or {})
                               .get("reply_to_message_id") or "")
        # A draft named outright is sent as a draft whether or not this process
        # still remembers the card it was drawn on. Rouh restarting must not be
        # the difference between one sent message and a sent message with the
        # draft of it left beside it.
        draft_id = held["draft_id"] if held is not None else (args.get("draft_id") or "").strip()
        if sending and reply_to:
            # Somebody may have written in the thread since the message this answers
            # (`rouh/newest_first.py`): then it waits, and Rouh is told what they wrote.
            from .. import newest_first

            wait = await newest_first.held(gmail, self.google.person(), reply_to, pressed=False)
            if wait:
                return untrusted.ours(wait)
        on_card: list[dict] = []
        adding: list[dict] = []
        try:
            if sending and draft_id and held is None and not body:
                # "Send it" about a draft with no card here and no words for
                # it: a draft written in another conversation, sent exactly as
                # it is in Gmail. Never from a turn about a stranger's email,
                # where it could be any draft of the person's.
                if turn is not None and not turn.from_owner:
                    return "There is nothing to send: write the message first."
                draft_id = await gmail.draft_named(draft_id)
                wrote = await gmail.send_draft_as_it_is(draft_id)
                files = wrote.pop("files")
                reply_to = wrote.get("replied_to") or ""
            elif sending and draft_id:
                # The draft they are looking at, sent as it stands, and gone
                # from Drafts as it goes: with the files on its card, or, with
                # no card to read, the files on the draft itself, and any
                # named now that it did not already carry.
                said = {f.get("name"): f.get("value") or "" for f in block.get("fields") or []}
                html = block.get("body") or composing.from_text(body)
                if held is not None:
                    already = await self._mail_files(card_chat, block.get("attachments"))
                elif turn is None or turn.from_owner:
                    # No card here to read it from: the draft itself says who
                    # it goes to and what it carries, and anybody the call
                    # leaves out is kept (`Gmail.read_draft`).
                    draft_id = await gmail.draft_named(draft_id)
                    draft = await gmail.read_draft(draft_id)
                    already = draft["files"]
                    reply_to = reply_to or draft["reply_to_message_id"]
                    said = {"to": to or draft["to"], "cc": cc or draft["cc"],
                            "bcc": bcc or draft["bcc"],
                            "subject": subject or draft["subject"]}
                else:
                    # A draft named by its id from a turn about somebody
                    # else's email could be any draft of the person's, files
                    # and all; the files on one never go to a stranger.
                    already = []
                files, adding = mailfiles.together(already, files)
                wrote = await gmail.send_draft(
                    draft_id, said.get("to") or to, said.get("subject") or subject,
                    composing.as_text(html), cc=said.get("cc") or cc,
                    bcc=said.get("bcc") or bcc, reply_to_message_id=reply_to,
                    html=html, attachments=files)
            elif sending:
                wrote = await gmail.send(to, subject, body, cc=cc, bcc=bcc,
                                         reply_to_message_id=reply_to, attachments=files)
            else:
                # Kept as this conversation's own files before anything goes to
                # Gmail, so that a file the card cannot hold stops the draft
                # rather than leaving one in Gmail its card would send without.
                if self._can_draw_card(emit):
                    on_card = await asyncio.to_thread(self._card_files, chat, found, files)
                wrote = await gmail.draft(to, subject, body, cc=cc, bcc=bcc,
                                          reply_to_message_id=reply_to,
                                          html=composing.from_text(body), attachments=files)
        except composing.Refused as exc:
            return untrusted.ours(str(exc))
        except mailfiles.Refused as exc:
            return untrusted.ours(f"{exc} Nothing was {verb}.")
        except Exception as exc:
            return _google_trouble(exc)
        if sending and wrote.get("id"):
            self._remember_sent(str(wrote["id"]), str(wrote.get("to") or ""))
        if sending and wrote.get("thread_id"):
            # A thread a beat started is the heartbeat's own: an answer in it wakes it.
            heartbeat.sent_in(str(wrote["thread_id"]))
            # Did not arrive (night 34, `rouh/not_arrived.py`): where it was sent from, for its bounce.
            try:
                await asyncio.to_thread(not_arrived.sent, self.google.person(),
                                        thread_id=str(wrote["thread_id"]), chat=chat,
                                        to=str(wrote.get("to") or ""), subject=str(wrote.get("subject") or ""))
            except Exception as exc:  # noqa: BLE001 - the email has gone all the same
                log.info("did not arrive: the sent email could not be kept: %s", exc)
        if turn is not None:
            turn.happened("replied" if sending else "drafted", str(wrote.get("to") or to))
        where = "Sent to" if sending else "Drafted to"
        said = f"{where} {wrote['to']}"
        if wrote.get("cc"):
            said += f", copying {wrote['cc']}"
        said += f" - subject {wrote['subject']!r}"
        if reply_to:
            said += f" - a reply in the thread of {reply_to}"
        said += f" - message id {wrote.get('draft_id') or wrote.get('id') or 'unknown'}"
        said += _with_files(files)
        self.google.wrote("send_mail" if sending else "draft_mail", wrote["to"], said)
        if sending:
            # The cards of another chat are turned over where they are, and
            # not drawn on this chat's screen.
            here = emit if card_chat == chat else None
            tidied = await self._after_sent(
                card_chat, wrote, sent_card=held["card"] if held is not None else None,
                sent_draft=draft_id, archive=turn is None or turn.from_owner)
            if here is not None:
                await tidied.draw(here)
            if held is not None:
                await self._mail_card_sent(held, card, block, wrote, here, adding=adding,
                                           after=tidied.after())
                return untrusted.ours(
                    f"{said}. That is the draft on card {held['card']}, sent as it stood "
                    "on the screen, and the card now says Sent. Nothing is left in "
                    "Drafts." + tidied.told())
            return untrusted.ours(said + "." + tidied.told())
        number = await self._draft_card(chat, args, wrote, emit, files=on_card)
        if number:
            others = [one["card"] for one in await asyncio.to_thread(self._open_drafts, chat)
                      if one["card"] != number and _same_email(one, wrote)]
            return untrusted.ours(
                f"{said}. It is on the screen as card {number}, which they can "
                "change and send themselves with the Send button on it. If they ask "
                "you to send it, call send_mail with draft_id "
                f"{wrote.get('draft_id')} and the same body: that sends this very "
                "draft, with whatever they have changed on the card and the files "
                "on it, and leaves nothing behind in Drafts." + _other_drafts_said(others))
        return said

    def _remember_sent(self, message_id: str, to: str) -> None:
        """Keep a sent message for `worker_outbox`, the newest fifty.

        It marks a job's note sent only for a message that really went, and
        to the person, whichever button or tool sent it.
        """
        self._sent_mail[message_id] = to
        while len(self._sent_mail) > 50:
            self._sent_mail.pop(next(iter(self._sent_mail)))


def _case_holds_reply(who, reply_to: str) -> str:
    """Why a reply to this message is not sent from here, or "" when it may be."""
    if who is None or not reply_to:
        return ""
    from .. import mail_cases

    return mail_cases.holds_reply(who.user_id, who.org_id, reply_to)
