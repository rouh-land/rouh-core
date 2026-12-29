"""What is said about new mail: in Settings, in the log, in Rouh's report, and when it cannot be on.

The sentences for a switch that cannot be pressed yet and for Gmail's refusals, Gmail's labels in the
words its inbox uses, what became of a message in a few words (`outcome_of`, `line_for`), and the lines
of the log page and of the `mail_alerts` tool's report. What Rouh itself is told about an email is
`mail_alerts_brief.py`.

One of the parts of `rouh/mail_alerts.py`.
"""
from __future__ import annotations

import re

from .mail_alerts_store import (GONE, HANDLED, HANDLING, JUNK, JUNK_TO_SPAM, MAX_SNIPPET_CHARS,
                                NEEDS_OWNER_STAGES, PASSED, UNHANDLED, WAITING, WORKING)

#: Gmail's own account, which publishes to the topic. It has to be granted the
#: Pub/Sub Publisher role on it, or Gmail refuses to watch anything.
GMAIL_PUSH_ACCOUNT = "gmail-api-push@system.gserviceaccount.com"

#: A Pub/Sub topic's full name. A project id is six to thirty lower-case
#: letters, digits and hyphens starting with a letter; a topic id starts with a
#: letter and is three to 255 of the characters Pub/Sub allows.
TOPIC_SHAPE = re.compile(
    r"^projects/[a-z][a-z0-9-]{4,28}[a-z0-9]/topics/[A-Za-z][A-Za-z0-9._~+%-]{2,254}$")

#: Gmail's own tabs, in the words its inbox shows them under.
CATEGORIES = {
    "CATEGORY_PERSONAL": "Primary",
    "CATEGORY_SOCIAL": "Social",
    "CATEGORY_PROMOTIONS": "Promotions",
    "CATEGORY_UPDATES": "Updates",
    "CATEGORY_FORUMS": "Forums",
}
HISTORY_GONE = ("Gmail no longer had the inbox's history from where Rouh last read it, "
                "so Rouh started again from now. Mail that arrived in between was not "
                "looked at.")

#: The sentences said when a switch cannot be pressed yet.
NO_GOOGLE = ("Google is switched off on this server: credentials cannot be encrypted "
             "here, so there is no mailbox to watch.")
NOT_CONNECTED = "Connect your Google account in the Google card above first."
WITHDRAWN = "Google has withdrawn your connection. Reconnect it in the Google card above first."
NO_TOPIC_ADMIN = "Enter your organisation's Pub/Sub topic above first."
NO_TOPIC_MEMBER = ("An administrator of your organisation has to set up Gmail push "
                   "notifications first.")
NO_TELEGRAM = ("Telegram is not set up on this server, so there is nowhere to send a "
               "note. It needs Rouh's bot token and a chat id in its file on the server.")

#: The same reasons, for somewhere that is not the Settings card: Rouh's own
#: report in a conversation, and the log. "Above" means nothing there.
SAID_ELSEWHERE = {
    NOT_CONNECTED: "The Google account is not connected yet: that is done in Settings, in "
                   "the Google card.",
    WITHDRAWN: "Google has withdrawn the connection, so it has to be connected again in "
               "Settings, in the Google card.",
    NO_TOPIC_ADMIN: "The organisation's Pub/Sub topic has not been entered in Settings yet.",
}


def check_topic(text: str) -> str:
    """The topic's full name, tidied, or a sentence saying what is wrong with it."""
    value = "".join((text or "").split())
    if not value:
        return ""
    if TOPIC_SHAPE.match(value):
        return value
    raise ValueError(
        "That is not a Pub/Sub topic's full name. It looks like "
        "projects/your-project-id/topics/gmail-alerts, and the Google Cloud console "
        "shows it on the topic's page as Topic name.")


def watch_refused(said: str, topic: str) -> str:
    """Gmail's refusal to watch, as the next thing to do about it."""
    low = (said or "").lower()
    if "not authorized" in low or "permission" in low:
        return (f"Gmail is not allowed to publish to {topic}. In the Google Cloud console, "
                f"open that topic, and under Permissions add {GMAIL_PUSH_ACCOUNT} with "
                f"the role Pub/Sub Publisher. Then turn alerts on again. Google said: {said}")
    if "does not match" in low or "invalid topicname" in low:
        return (f"Gmail will not use {topic}: the topic has to be in the same Google "
                f"Cloud project as your organisation's Google app. Google said: {said}")
    if "not found" in low:
        return (f"Google has no topic called {topic}. Check its full name on the topic's "
                f"page in the Google Cloud console. Google said: {said}")
    return f"Gmail would not start watching the inbox. Google said: {said}"


def _when(ts: float) -> str:
    """A moment gone, as the assistant is given every time: how long ago, and the time on the
    person's own clock."""
    from . import clock

    return f"{clock.ago(ts)} ({clock.stamp(ts)})" if ts else ""


def _day_time(ts: float) -> str:
    """'24 Sep 2026, 12:53:40', on the person's own clock, for a person to read."""
    from . import clock

    moment = clock.moment(ts) if ts else None
    return f"{moment.day} {moment:%b %Y, %H:%M:%S}" if moment else ""


#: Gmail's own labels, in the words its inbox uses. Anything else is one of the
#: person's own labels, which Gmail names by id, and says nothing here.
LABEL_WORDS = {"INBOX": "Inbox", "UNREAD": "unread", "IMPORTANT": "marked important",
               "STARRED": "starred", "SPAM": "Spam", "TRASH": "Bin", "DRAFT": "draft",
               "SENT": "sent", **CATEGORIES}


def labels_said(labels: str) -> str:
    """Gmail's labels as a person reads them: "Inbox, Primary, marked important"."""
    said = [LABEL_WORDS[one] for one in (labels or "").split() if one in LABEL_WORDS]
    return ", ".join(said)


def outcome_of(one: dict) -> tuple[str, str]:
    """What became of a message, as a class for its colour and the words for it."""
    stage = one.get("stage") or ""
    if stage == PASSED:
        return "passed", "Passed over"
    if stage == JUNK:
        if (one.get("why") or "").startswith(JUNK_TO_SPAM):
            return "passed", "Junk, moved to Spam"
        if one.get("error"):
            return "passed", "Junk, not moved"
        return "passed", "Skipped as junk"
    if stage == WAITING:
        return "waiting", "Waiting for Rouh"
    if stage == HANDLING:
        return "waiting", "Rouh is on it"
    if stage == WORKING:
        return "waiting", "Being worked on"
    if stage in NEEDS_OWNER_STAGES:
        return "waiting", "Waiting on you"
    if stage == GONE:
        return "passed", "Gone before Rouh read it"
    if stage in (HANDLED, UNHANDLED):
        if one.get("replied"):
            return "sent", "Answered by email"
        if stage == UNHANDLED:
            return ("failed" if not one.get("sent") else "sent",
                    "Not finished; the plain note went" if one.get("sent")
                    else "Not finished, and no note went")
        return ("sent", "Handled, and you were told") if one.get("sent") else (
            "failed", "Handled, and no note went")
    # Before 25 September 2026, when a small model judged each message.
    if one.get("sent"):
        return "sent", ("Sent without judging" if stage == "unjudged" else "Sent to Telegram")
    if one.get("worth"):
        return "failed", "Worth a note, not sent"
    return "quiet", "Kept quiet"


def line_for(one: dict) -> str:
    """One message in one line, for Settings: what Rouh did, or what became of it."""
    _outcome, said = outcome_of(one)
    stage, why = one.get("stage") or "", (one.get("why") or "").strip()
    if stage in (HANDLED, WORKING, *NEEDS_OWNER_STAGES) and why:
        return why
    if stage == UNHANDLED and why:
        return f"Rouh could not finish it. {why}"
    return f"{said}: {why}" if why else said


def _log_row(one: dict, public_url: str = "") -> dict:
    """One message, worded for the log."""
    from . import clock

    outcome, said = outcome_of(one)
    chat = one.get("chat_id") or ""
    return {
        **one,
        # The owner's own mail: kept in the column `from_petar` (`MailAlertSeen`), named as it is now.
        "from_owner": bool(one.get("from_owner", one.get("from_petar"))),
        "outcome": outcome,
        "said": said,
        "when": _day_time(one["at"]),
        "ago": clock.ago(one["at"]),
        "filed": labels_said(one["labels"]),
        "detailed": bool(one["stage"]),
        "legacy": (one.get("stage") or "") in ("judged", "unjudged", ""),
        "chat_link": f"{public_url.rstrip('/')}/chat/{chat}" if chat else "",
        "case_link": f"{public_url.rstrip('/')}/mail/case/{one['case_key']}"
                     if one.get("case_key") else "",
    }


def excerpt(body: str) -> str:
    """The start of a message as the log shows it: one line, cut short."""
    text = " ".join((body or "").split())
    return text if len(text) <= MAX_SNIPPET_CHARS else text[:MAX_SNIPPET_CHARS - 1] + "…"


def did_said(told: list, replied: list, drafted: list, *, from_owner: bool,
             plain: bool = False, closing: bool = False) -> str:
    """What Rouh did about a message, in one or two sentences, for the log.

    `plain` is the note this module sent because Rouh sent none of its own.
    """
    said = []
    if replied:
        said.append("Answered " + ("you" if from_owner else "them") + " by email")
    if drafted:
        said.append("drafted an answer for you")
    if told and closing:
        said.append("told you on Telegram what was done and what came of it")
    elif told and plain:
        said.append("no note of Rouh's own went to you, so the plain one did")
    elif told:
        said.append("told you on Telegram")
    if not said:
        return "Nothing went out."
    text = ", ".join(said)
    return text[:1].upper() + text[1:] + "."


def _report_watch_lines(row: dict, mailbox: str, now: float, phone: str, clock) -> list[str]:
    """The active watch and its last checks, worded for the assistant."""
    lines = []
    lines.append(f"Every new email in {mailbox} is handed to you, Rouh, the moment it "
                 f"arrives, each in a conversation of its own, and notes go to "
                 f"{phone}.")
    if row["watch_expires_at"] > now:
        lines.append("Gmail is watching the inbox until "
                     f"{clock.stamp(row['watch_expires_at'])}.")
    else:
        lines.append("Gmail's watch of the inbox has run out. Rouh makes it again on its "
                     "hourly look, and reads the inbox then as well.")
    lines.append(f"Gmail last said new mail had arrived {_when(row['last_push_at'])}."
                 if row["last_push_at"] else
                 "Gmail has not said that any new mail has arrived yet.")
    if row["last_checked_at"]:
        lines.append(f"Rouh last read the inbox {_when(row['last_checked_at'])}.")
    if row["trouble"]:
        lines.append(f"Trouble: {row['trouble']}")
    return lines


def _report_entry(one: dict) -> str:
    """One read message, with its sender first for the tool's chip."""
    _outcome, became = outcome_of(one)
    # Who and what first: the chip under the call shows the
    # first line of this list to the person.
    sender = one["from"] or "Somebody"
    if one["address"] and one["address"] not in sender.lower():
        sender += f" <{one['address']}>"
    entry = (f"{sender}, \"{one['subject'] or '(no subject)'}\", "
             f"{_when(one['at'])}: {became}")
    if one["why"]:
        said_why = "Why" if one["stage"] == PASSED else "What was done"
        entry += f". {said_why}: {one['why']}"
    if one["error"]:
        entry += f". What went wrong: {one['error']}"
    if one.get("chat_id"):
        entry += f". Handled in the conversation {one['chat_id']}"
    return entry


def _report_recent(seen: list[dict], wrap) -> list[str]:
    """The recent messages, boxed as their senders' words."""
    said = []
    for one in seen:
        said.append(_report_entry(one))
    return ["", "The one new message read, and what became of it:"
            if len(seen) == 1 else
            f"The last {len(seen)} new messages read, newest first, and what "
            "became of each:",
            wrap("\n".join(said), "the senders and subjects of new mail, written "
                                  "by whoever sent it, and what Rouh did")]


def _log_watch(row: dict, on: bool, now: float) -> str:
    """The watch's current status, in the log's shorter words."""
    return (f"until {_day_time(row['watch_expires_at'])}"
            if on and row["watch_expires_at"] > now else
            "run out, and made again on the hourly look" if on else "not watching")


def _log_last_push(row: dict, clock) -> str:
    """The last Gmail note, with its age before its clock time."""
    return (f"{clock.ago(row['last_push_at'])}, {_day_time(row['last_push_at'])}"
            if row["last_push_at"] else "none yet")
