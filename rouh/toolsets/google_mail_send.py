"""The registry's mail tools that send: an email sent, drafted or forwarded, and every check it passes first.

`GoogleMailSendTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of: `_mail_sending_tools` declares
the tools, and the handlers follow. `_post_mail` is the one path of sending and drafting, `_held_before_sending` every
check there is for whichever of Rouh's own addresses an email goes from (`rouh/mail_sends.py`), and `_forward` the one
path of forwarding. The registry calls the declaration in its own order (`ToolRegistry._google_tools`) and holds the
connected Google account and what was sent (`self._sent_mail`). The draft's card, and Gmail tidied once an email has
gone, are in `google_mail.py`; whose inbox a call is about is in `google_mail_read.py`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from .. import (address_check, artifacts, attach_promised, away_replies, clock, composing, draft_twice,
                forward_twice, greeting_name, heartbeat, inbox, inboxes, link_access, mail_placeholder, mail_turn,
                mailfiles, not_arrived, rouhmail_cases, sent_twice, telegram_chat, their_clock, their_language,
                their_questions, untrusted, weekday_check)
from .google_mail import _other_drafts_said, _same_email, _with_files
from .google_mail_read import _missing

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")

#: How send_mail and draft_mail end the body. Only in the email tools' own
#: descriptions, never the system prompt, so nothing else carries it. The
#: signature from Settings is joined on the very next line
#: (`google_api.with_signature`), so the closing sits right over it.
_CLOSING = (
    "End the body with a closing that fits the message, such as Best, Regards, or "
    "Thanks, on its own last line, and never a name under it: the signature the "
    "person set in Settings is added directly under that line by itself, and over "
    "any quoted text, so a name of yours would sign it twice.\n\n")


#: What send_mail and draft_mail say about files, and the argument that names
#: them (`rouh/mailfiles.py`). The folders are written out because the model
#: has to be able to tell, before it calls, whether a path it holds can go.
_ATTACHING = (
    "To send files with it - a photo or a document the person dropped into this "
    "conversation, a file from the workspace, something a job made in /tmp - pass "
    "attachments. A file attached in this conversation can be named by its file "
    "name alone, such as IMG_8997.jpeg: every one is named to you with the path it "
    "is saved at. Any other file by its whole path, or by its path in the workspace "
    "the way read_workspace names it. Only files under "
    + mailfiles.where() +
    " can go, and nothing hidden. Gmail takes 25 MB on one message, files and all. "
    "The answer says which files went and how big each was.")

_ATTACHMENTS_ARG = {
    "type": "array", "items": {"type": "string"},
    "description": ("Files to attach, each either the name of a file attached in this "
                    "conversation (IMG_8997.jpeg), a path in the workspace "
                    "(work/acme/61.messaging/plan.pdf), or a whole path under the "
                    "attachments folder, the workspace or /tmp."),
}


class GoogleMailSendTools:
    """Tools that send, draft and forward mail: declared, then run."""

    def _mail_sending_tools(self) -> None:
        """Sending, forwarding and drafting mail."""
        # --- mail: writing ---------------------------------------------------
        # The Send button on the draft card `draft_mail` draws
        # (`rouh/composing.py`).
        composing.register("send_mail", self._mail_card_send, what="sent the email")
        self._own(
            "send_mail",
            "Sends a real email from the person's own Gmail account, straight away, "
            "to whoever you address it to. There is no undo and no confirmation "
            "screen, so ask the person out loud first and read the recipient and the "
            "gist back to them before you call this. Pass reply_to_message_id to "
            "answer a message in its own thread, which keeps the subject and the "
            "conversation; leave it out to start a new one. Write the body as the "
            "person would write it, not as a summary of what they said. To forward "
            "an email, use forward_mail: never retype or rewrite one into this.\n\n"
            + _CLOSING +
            "If you drafted this with draft_mail and they have now said to send it, "
            "pass draft_id, the id that call gave you. That sends the very draft on "
            "the card in front of them, with anything they have changed on it, turns "
            "the card over to Sent, and leaves nothing behind in their Drafts. Without "
            "it you would be composing a second copy and their draft would still be "
            "sitting there. A draft written in another conversation, with no card in "
            "this one, is sent by its draft_id with no body at all: it goes exactly "
            "as it is in Gmail, to everybody on it and in its thread.\n\n"
            "Once a reply has gone, its conversation is archived and marked read in "
            "Gmail, and every other draft of it you wrote in this chat is taken out of "
            "Drafts, by itself: do not archive it or delete drafts yourself.\n\n"
            + _ATTACHING +
            " With draft_id, the files already on the draft go with it: name only "
            "the ones to add.",
            {
                "type": "object",
                "properties": {
                    "to": {"type": "string",
                           "description": "Who it goes to. Several addresses separated by commas. "
                                          "May be left out when replying, which answers the sender."},
                    "subject": {"type": "string",
                                "description": "The subject line. Left out on a reply it becomes "
                                               "'Re:' and the original subject."},
                    "body": {"type": "string",
                             "description": "The message itself, in full. Left out with "
                                            "draft_id, the draft goes as it is written."},
                    "cc": {"type": "string", "description": "Copied in, separated by commas."},
                    "bcc": {"type": "string", "description": "Blind copied in, separated by commas."},
                    "reply_to_message_id": {
                        "type": "string",
                        "description": "The id of the message this answers, to reply in thread."},
                    "draft_id": {
                        "type": "string",
                        "description": "The draft id draft_mail gave, to send that very "
                                       "draft as it now stands on its card rather than "
                                       "composing a second copy of it."},
                    "attachments": _ATTACHMENTS_ARG,
                    "inbox": inboxes.INBOX_WRITE_ARG,
                    # A mistyped address caught (night 33, second run, `rouh/address_check.py`).
                    "address_checked": address_check.FIELD,
                    # A link they can open (night 46, `rouh/link_access.py`).
                    "links_checked": link_access.FIELD,
                    # A file promised, not attached (night 34, with night 35's said attached,
                    # nothing attached, `rouh/attach_promised.py`). `attachment_checked` is taken too.
                    "files_checked": attach_promised.FIELD,
                    # On their clock too (night 35, `rouh/their_clock.py`).
                    "clock_checked": their_clock.FIELD,
                    # In their language (night 36, `rouh/their_language.py`).
                    "language_checked": their_language.FIELD,
                    # Their other questions (night 37, `rouh/their_questions.py`).
                    "asks_checked": their_questions.FIELD,
                    # Not sent twice (night 39, `rouh/sent_twice.py`).
                    "even_if_sent": sent_twice.FIELD,
                    # A day and its date that disagree (night 48, `rouh/weekday_check.py`).
                    "days_checked": weekday_check.FIELD,
                    # A placeholder left in an email (night 49, `rouh/mail_placeholder.py`).
                    "placeholders_checked": mail_placeholder.FIELD,
                    # A greeting to somebody not on the email (night 49, `rouh/greeting_name.py`).
                    "greeting_checked": greeting_name.FIELD,
                },
            },
            self._send_mail,
            brief="Send a real email from the person's Gmail, now (a gate on it holds rouh_mail's sends too)",
        )
        self._own(
            "forward_mail",
            "Forwards an email from the mailbox to somebody, straight away, exactly as "
            "Gmail's own Forward does: the original goes out unchanged - its design, "
            "pictures, links and files - under the usual 'Forwarded message' header "
            "with its From, Date, Subject and To. You never write or retell the "
            "original: pass its message_id and nothing of it. Use this whenever they "
            "say forward, pass on or send somebody an email they have. There is no "
            "undo, so say who it goes to before you call it, as for send_mail.\n\n"
            "note is only what they asked to add above the forwarded email, written "
            "as they would write it, ending, like any email, with a fitting closing "
            "word or phrase and no name - the signature is added directly under it; "
            "leave it out if they asked for nothing. "
            "Its files all go with it unless they say to leave them off "
            "(without_files). The forwarded conversation is then archived and marked "
            "read by itself.",
            {
                "type": "object",
                "properties": {
                    "message_id": {"type": "string",
                                   "description": "The id of the email to forward, as "
                                                  "read_recent_mail or read_mail gave it."},
                    "to": {"type": "string",
                           "description": "Who it goes to. Several addresses separated by commas."},
                    "note": {"type": "string",
                             "description": "Words to put above the forwarded email, if "
                                            "they asked for any. Never a copy or summary "
                                            "of the email itself."},
                    "cc": {"type": "string", "description": "Copied in, separated by commas."},
                    "bcc": {"type": "string", "description": "Blind copied in, separated by commas."},
                    "subject": {"type": "string",
                                "description": "Only if they asked for a different one. "
                                               "Left out it is 'Fwd:' and the original's."},
                    "without_files": {"type": "boolean",
                                      "description": "Leave the email's attached files off."},
                    "inbox": inboxes.INBOX_WRITE_ARG,
                    # Not forwarded twice (night 41, `rouh/forward_twice.py`).
                    "even_if_forwarded": forward_twice.FIELD,
                },
                "required": ["message_id", "to"],
            },
            self._forward_mail,
            brief="Forward one email unchanged, now",
        )
        self._own(
            "forward_thread",
            "Forwards a whole email conversation to somebody as one email, straight "
            "away, exactly as Gmail's own Forward all does: every message in it, oldest "
            "first, each unchanged under its own 'Forwarded message' header, with every "
            "message's files. Use it when they say forward the thread, the conversation, "
            "the whole exchange or all the emails about something; forward_mail is for "
            "one email. Pass message_id of any one email in the conversation, as "
            "read_recent_mail or read_mail gave it, and nothing of what it says. There "
            "is no undo, so say which conversation, how many emails and who it goes to "
            "before you call it, as for send_mail.\n\n"
            "inbox is whose inbox the conversation is in. From Rouh's own (\"rouh\", "
            "the default) it goes from Rouh's address. From the person's own "
            "(\"person\" or their address) it goes from their address, as them, and only "
            "if they allowed forwarding from that inbox in Settings; when they have not, "
            "it says so and sends nothing, and you tell them where to allow it rather "
            "than forwarding it from your own inbox instead. note is only what they "
            "asked to add on top, ending with a fitting closing and no name.",
            {
                "type": "object",
                "properties": {
                    "message_id": {"type": "string",
                                   "description": "Any one email of the conversation, by "
                                                  "the id read_recent_mail or read_mail "
                                                  "gave it, or the conversation's own id."},
                    "to": {"type": "string",
                           "description": "Who it goes to. Several addresses separated by commas."},
                    "note": {"type": "string",
                             "description": "Words to put above the forwarded conversation, "
                                            "if they asked for any. Never a copy or summary "
                                            "of it."},
                    "cc": {"type": "string", "description": "Copied in, separated by commas."},
                    "bcc": {"type": "string", "description": "Blind copied in, separated by commas."},
                    "subject": {"type": "string",
                                "description": "Only if they asked for a different one. "
                                               "Left out it is 'Fwd:' and the conversation's."},
                    "without_files": {"type": "boolean",
                                      "description": "Leave the emails' attached files off."},
                    "inbox": inboxes.INBOX_WRITE_ARG,
                    # Not forwarded twice (night 41, `rouh/forward_twice.py`).
                    "even_if_forwarded": forward_twice.FIELD,
                },
                "required": ["message_id", "to"],
            },
            self._forward_thread,
            brief="Forward a whole email conversation as one email, now",
        )
        self._own(
            "draft_mail",
            "Writes a real email into the person's Gmail drafts, sends nothing, and "
            "puts it on the screen as a card they write in: the addresses, the "
            "subject and the message are all theirs to change, and there is a Send "
            "button on it. Use it whenever they want to look at something before it "
            "goes, or when they say draft, prepare or write me one. Same arguments as "
            "send_mail, including replying in thread and attaching files; the files "
            "are listed on the card, where they can take one off or add another.\n\n"
            "Say in one sentence what it says and who it is to, and that it is on the "
            "screen for them to change and send. Do not read the whole email out. If "
            "they then say send it, call send_mail with the draft_id this gave you.\n\n"
            + _CLOSING
            + _ATTACHING,
            {
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "Who it would go to, separated by commas."},
                    "subject": {"type": "string", "description": "The subject line."},
                    "body": {"type": "string", "description": "The message itself, in full."},
                    "cc": {"type": "string", "description": "Copied in, separated by commas."},
                    "bcc": {"type": "string", "description": "Blind copied in, separated by commas."},
                    "reply_to_message_id": {
                        "type": "string",
                        "description": "The id of the message this answers, to draft a reply in thread."},
                    "attachments": _ATTACHMENTS_ARG,
                    "inbox": inboxes.INBOX_WRITE_ARG,
                    # Not drafted twice (night 40, `rouh/draft_twice.py`).
                    "even_if_drafted": draft_twice.FIELD,
                    # A day and its date that disagree (night 48, `rouh/weekday_check.py`).
                    "days_checked": weekday_check.FIELD,
                    # A placeholder left in an email (night 49, `rouh/mail_placeholder.py`).
                    "placeholders_checked": mail_placeholder.FIELD,
                    # A greeting to somebody not on the email (night 49, `rouh/greeting_name.py`).
                    "greeting_checked": greeting_name.FIELD,
                },
                "required": ["body"],
            },
            self._draft_mail,
            brief="Write a Gmail draft, shown as a card they edit; sends nothing",
        )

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

    async def _attach_promised(self, args, subject: str, body: str, *, cards: bool = True) -> str:
        """A file promised, not attached (night 34, `rouh/attach_promised.py`): why not, when the
        email's words say a file is attached and none is; "" when it is off or all is well."""
        who = self.google.person()
        if not await asyncio.to_thread(attach_promised.on, who):
            return ""
        try:
            # A draft's own card in this thread carries its files itself: it is sent as it stands.
            if cards and self._draft_card_for(self.memory.answering_chat(), args) is not None:
                return ""
        except Exception:  # noqa: BLE001 - checked on the words alone
            log.debug("no draft card to look at for the file check", exc_info=True)
        stop = attach_promised.check(subject, body, has_files=False)
        if stop:
            from .. import evolution

            said = "; ".join(attach_promised.promised(subject, body))
            await asyncio.to_thread(evolution.used, attach_promised.SWITCH, "held", who=who,
                                    detail=("sending: " + said)[:200])
        return stop

    async def _attach_promised_draft(self, subject: str, body: str) -> str:
        """A file promised, not attached, on a draft (night 35's part, `rouh/attach_promised.py`):
        the line said after a draft whose words promise a file it does not carry; "" otherwise.
        Never raises: the draft is made either way."""
        try:
            who = self.google.person()
            if not await asyncio.to_thread(attach_promised.on, who):
                return ""
            note = attach_promised.draft_note(subject, body, has_files=False)
            if note:
                from .. import evolution

                said = "; ".join(attach_promised.promised(subject, body))
                await asyncio.to_thread(evolution.used, attach_promised.SWITCH, "held", who=who,
                                        detail=("drafting: " + said)[:200])
            return note
        except Exception as exc:  # noqa: BLE001 - the draft stands without the line
            log.info("a file promised: the draft's check did not finish: %s", exc)
            return ""

    async def _link_access(self, to: str, cc: str, bcc: str, body: str, *, own=()) -> str:
        """A link they can open (night 46, `rouh/link_access.py`): why not, when somebody the email
        goes to cannot open a Drive file it links to; "" when it is off, has no links or all is well."""
        files = link_access.ids(body)
        if not files:
            return ""
        who = self.google.person()
        if not await asyncio.to_thread(link_access.on, who):
            return ""
        people = link_access.recipients(to, cc, bcc, own={a.lower() for a in own})
        if not people:
            return ""
        if self.google.not_ready_because():
            return ""  # no Google account here to ask: it goes, as when a file cannot be read
        drive = self.google.services().drive
        read: list = []
        for file_id in files:
            try:
                about = await drive.metadata(file_id)
                read.append((about, await drive.permissions(file_id)))
            except Exception as exc:  # noqa: BLE001 - a file that cannot be read lets it through
                log.info("a link they can open: %s could not be read: %s", file_id, exc)
        stop, shut = link_access.held_back(read, people)
        if stop:
            from .. import evolution

            await asyncio.to_thread(evolution.used, link_access.SWITCH, "held", who=who,
                                    detail=f"{shut} recipient(s) could not open a linked file")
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
