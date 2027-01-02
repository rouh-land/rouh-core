"""The registry's mail tools that send, as they are declared: an email sent, drafted or forwarded, one or a whole
conversation.

`GoogleMailSendTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of: `_mail_sending_tools` declares
the tools through the registry's `_own`. The registry calls the declaration in its own order
(`ToolRegistry._google_tools`) and holds the connected Google account and what was sent (`self._sent_mail`). What the
tools run is in the parts it inherits, one for each subject:

- `google_mail_send_write.py`: the one path of sending and drafting (`_post_mail`).
- `google_mail_send_checks.py`: every check an email passes before it goes, from whichever of Rouh's own addresses
  (`_held_before_sending`, `rouh/mail_sends.py`).
- `google_mail_send_attached.py`: the checks of what goes with it: a file promised and not attached, and a link to a
  Drive file somebody cannot open.
- `google_mail_send_forward.py`: the one path of forwarding (`_forward`).

The draft's card, and Gmail tidied once an email has gone, are in `google_mail.py`; whose inbox a call is about is in
`google_mail_read.py`. What the messaging tools (`messaging.py`) share with these is importable from here.
"""
from __future__ import annotations

from .. import (address_check, attach_promised, composing, draft_twice, forward_twice, greeting_name, inboxes,
                link_access, mail_placeholder, mailfiles, sent_twice, their_clock, their_language, their_questions,
                weekday_check)
from .google_mail_send_attached import GoogleMailAttachedChecks
from .google_mail_send_checks import GoogleMailSendChecks
from .google_mail_send_forward import GoogleMailForwardTools
from .google_mail_send_write import GoogleMailWriteTools, _case_holds_reply  # noqa: F401 - keeps its name here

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


class GoogleMailSendTools(GoogleMailWriteTools, GoogleMailSendChecks, GoogleMailAttachedChecks, GoogleMailForwardTools):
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
