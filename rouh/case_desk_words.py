"""A case's own words: its message as it is kept, and how the code names it and speaks of it.

What makes a message the same message and the same request, its words without what they quote,
the reading that is settled for them, the case's channel and noun, its page's path, how a time
and a number of hours are said, the person's own reminder hours, the answer to "where do my
requests stand?" (`status_answer`), and why no ordinary turn may answer a case (`holds_reply`).
And the few marks and limits that more than one part of the case desk uses.

One of the parts of the case desk (`rouh/mail_cases.py`), under every other part: the store, the
briefs, the choices, the pages and the desk itself use it, and it uses none of them. Everything
here is used by its old name in `mail_cases` too. Nothing here sends anything.
"""
from __future__ import annotations

import contextlib
import json
import re
import time

from . import mail_attachments
from . import mail_ledger as ledger
from . import rouhmail_cases
from . import telegram_guests as tgg
from .chat_apps import APPS, NAMES as APP_NAMES
from . import trusted as trust
from .case_state import (AWAITING, BLOCKED, DONE, IN_FLIGHT, JUNK_KEPT, JUNK_SPAM, JUNKED, MERGED,
                         STAGE_WORDS)

#: Where a case holds its message's reply: nothing but the case desk answers it (`holds_reply`).
HOLDING = (*IN_FLIGHT, AWAITING)

#: How long a turn is given before it is taken to be lost, when this process did not see it end.
TURN_LOST_MINUTES = 20

#: How far back a message from the same contact may be the same request, on another channel
#: or again on the same (D7).
SAME_REQUEST_MINUTES = 30

MAX_REPLY = 20000
MAX_TEXT = 4000

#: How the notes that carry a case on after its reading begin (`testing/fake_model.CASE_BRIEF`).
CASE_MARK = "An email case"

#: How the history says Redo started an attempt (`case_trace`).
REDO_SAID = "Redo:"

#: The decisions source a case's one decision is listed under (`decision_sources.MailSource`).
MAIL_SOURCE = "mail"


def seen_stage(stage: str) -> str:
    """What the mail log says of a message whose case rests at this stage."""
    from .mail_alerts import HANDLED, HANDLING, JUNK, NEEDS_OWNER, UNHANDLED

    return {DONE: HANDLED, AWAITING: NEEDS_OWNER, BLOCKED: UNHANDLED, MERGED: HANDLED,
            JUNK_SPAM: JUNK, JUNK_KEPT: JUNK}.get(stage, HANDLING)


# --- the message, as a case keeps it -------------------------------------------------------------


def email_digest(message: dict) -> str:
    """What makes a message the same message: who from and to, the subject, the words."""
    return trust.fingerprint(*(str(message.get(k) or "") for k in
                               ("id", "from", "to", "cc", "subject", "body")))


def unquoted(body: str) -> str:
    """A message's own words, without what it quotes of earlier mail."""
    out = []
    for line in (body or "").splitlines():
        if re.match(r"^\s*On .{3,200} wrote:\s*$", line) or re.match(
                r"^\s*-{2,}\s*(Original|Forwarded) Message\s*-{2,}", line, re.I):
            break
        if line.lstrip().startswith(">"):
            continue
        out.append(line)
    return "\n".join(out)


def message_text(case) -> str:
    """The words a case came with - its subject and body - which a hard limit the reading names
    must quote (`case_actions.effect_ok`, D34)."""
    email = getattr(case, "email", None) or {}
    return "\n".join([str(email.get("subject") or getattr(case, "subject", "") or ""),
                      str(email.get("body") or "")])


def reading_key(case, instruction: str | None = None) -> str:
    """What a reading of this case is of: its words and the owner's own words for it (D34)."""
    email = getattr(case, "email", None) or {}
    return ledger.reading_key(email.get("subject") or getattr(case, "subject", "") or "",
                              email.get("body") or "",
                              getattr(case, "instruction", "") if instruction is None
                              else instruction)


def settled_reading(case, *, same_words: bool = False) -> list[dict]:
    """The case's settled reading: what the last accepted reading made of each ask (D34). With
    `same_words`, only while the message and the owner's words for it are what it was read with;
    a reading kept before 21 October 2026 has no key, and holds while the owner has added no words."""
    assessment = getattr(case, "assessment", None) or {}
    kept = assessment.get("reading") if isinstance(assessment.get("reading"), dict) else None
    if kept is not None:
        if same_words and kept.get("key") != reading_key(case):
            return []
        return [a for a in kept.get("asks") or [] if isinstance(a, dict)]
    old = (assessment.get("assess") or {}).get("asks") or []
    if same_words and (getattr(case, "instruction", "") or "").strip():
        return []
    return [{"ident": a.get("ident") or ledger.ident_of(a.get("quote") or ""),
             "quote": a.get("quote") or "", **{k: a[k] for k in ledger.READING if k in a}}
            for a in old if isinstance(a, dict) and (a.get("quote") or "").strip()]


def kept_email(message: dict) -> dict:
    """The message as its case keeps it: the addresses, the subject, the words, the files named
    (never their contents, read when needed: `rouh/mail_attachments.py`), and what makes it the
    same request again (`mail_ledger.message_key`, `mail_ledger.forward_key`)."""
    from .mail_alerts import MAX_BODY_CHARS

    kept = {k: str(message.get(k) or "")[: MAX_BODY_CHARS if k == "body" else 2000]
            for k in ("from", "to", "cc", "date", "subject", "body")}
    kept["attachments"] = mail_attachments.kept(message.get("attachments"))
    # What makes it the same request again (D7): its own key, and the key of what it forwards.
    from .mail_alerts import address_of

    own = ledger.message_key(address_of(str(message.get("from") or "")),
                             str(message.get("subject") or ""),
                             unquoted(str(message.get("body") or "")))
    forwarded = ledger.forward_key(message.get("body") or "")
    if own:
        kept["own_key"] = own
    if forwarded:
        kept["forwarded"] = forwarded
    # A message on Telegram (`rouh/telegram_guests.py`) says so, and which account.
    if message.get("channel") == "telegram":
        kept.update(channel="telegram", telegram_id=str(message.get("telegram_id") or ""),
                    telegram_account=str(message.get("telegram_account") or "")[:300])
    # And one on Discord, Signal or WhatsApp (`rouh/chat_apps.py`): which app, and which account.
    if message.get("channel") in APPS:
        kept.update(channel=str(message["channel"]), app_id=str(message.get("app_id") or "")[:80],
                    app_account=str(message.get("app_account") or "")[:300])
    # And one on Slack (`rouh/slack_listen.py`): where it was said, and where the answer goes.
    if message.get("channel") == "slack":
        kept.update({k: str(message.get(k) or "")[:300] for k in (
            "slack_team", "slack_workspace", "slack_channel", "slack_ts", "slack_thread", "slack_where",
            "slack_user", "slack_account")}, channel="slack")
        # And everybody else who reads the answer there, by Slack id (`rouh/slack_team.py`).
        kept["slack_audience"] = [str(s)[:40] for s in message.get("slack_audience") or []][:500]
        if message.get("slack_audience_unknown"):
            kept.update(slack_audience_unknown=True,
                        slack_audience_said=str(message.get("slack_audience_said") or "")[:300])
    return kept


# --- names ---------------------------------------------------------------------------------------

#: How the case page names what a case came as, by its channel (Petar, 8 October 2026).
CHANNELS = {"email": ("Email", "email"), "telegram": ("Telegram message", "message"),
            "slack": ("Slack message", "message"),
            # "iMessage" is already a message: never "iMessage message".
            **{app: (name if name == "iMessage" else f"{name} message", "message")
               for app, name in APP_NAMES.items()}}


def channel_of(case) -> str:
    """Which channel a case came on: email, telegram, or what its message says."""
    if tgg.on_telegram(case):
        return "telegram"
    return str((case.email or {}).get("channel") or "email")


def by_message(case) -> bool:
    """A case that came as a chat message - on Telegram or on Slack - and not by email: there is no
    Gmail thread, no file and no inbox row behind it."""
    return channel_of(case) in ("telegram", "slack", *APPS)


def _noun(case) -> str:
    """A case's item in a sentence: the email, or the message."""
    return CHANNELS.get(channel_of(case), ("", "message"))[1]


def where_kept(case) -> str:
    """Which mailbox an email case's message is in, by name."""
    return "Rmail" if rouhmail_cases.ours(case.message_id) else "Gmail"


def _what(case) -> str:
    """What a case is about, in a word: an email, or a message on Telegram or Slack."""
    return CHANNELS[channel_of(case)][0] if channel_of(case) in CHANNELS and channel_of(case) != "email" \
        else "email"


def first_name(name: str) -> str:
    return (" ".join(str(name or "").split()).split() or [""])[0]


def case_path(key: str) -> str:
    return f"/mail/case/{key}"


#: What a turn for a Communication-only contact is told (Petar, 25 November 2026, gap G3); what
#: holds is `mail_turn.COMMUNICATION_WITHHELD` and `MailTurn.thread_only`.
COMMUNICATION_ONLY_SAID = (
    "They hold Communication only: general communication, with no private data. Read this "
    "thread with them and public web pages, and answer from those and from what they wrote. "
    "The comments on a page shared with them are theirs to be answered about too "
    "(shared_page_comments). Never read or say anything from ‹owner›'s calendar, contacts or other mail, or anything "
    "private of ‹his›; an ask that needs it waits for ‹owner›, named in case_report.")


def communication_only(who, contact: trust.Trusted | None, tree, delegate=()) -> bool:
    """Whether a listed, switched-on contact holds Communication and nothing more: no task level,
    no Rouh for themselves, no inbox, no other grant, no grant of their own in force, no
    authority to decide, and no task shared with them. Their case's turn then reads only its own
    thread and public pages (`mail_turn.COMMUNICATION_WITHHELD`). Anybody holding more keeps
    what they hold."""
    if contact is None or contact.implicit or not contact.trusted:
        return False
    if delegate:
        return False
    if tree.held(contact) - {tree.resolve("communicate") or "communicate"}:
        return False
    from . import capabilities

    if any(g.get("state") == capabilities.ACTIVE for g in getattr(contact, "cap_grants", None) or []):
        return False
    from . import task_access

    with contextlib.suppress(Exception):
        if task_access.for_judge(who, contact):
            return False
    return True


def who_they_are(contact: trust.Trusted | None) -> str:
    """Which kind of sender a case is about, in a few words."""
    if contact is None or contact.implicit:
        return "not on the Trusted contacts, so Rouh does not answer them"
    return "a trusted contact" if contact.trusted else "a contact you switched off"


def holds_reply(user_id: str, org_id: str, message_id: str) -> str:
    """Why a reply to this message may not be sent by an ordinary turn, or "".

    Somebody else's message that is still a case is answered by this module alone, through the
    outbox. Once its case is done or declined, it is the owner's to answer again.
    """
    from .models import MailCase

    row = (MailCase.objects.filter(user_id=user_id, org_id=org_id, message_id=message_id)
           .values("stage", "key", "sender_name").first()) if message_id else None
    if row is None or row["stage"] not in HOLDING:
        return ""
    return (f"That message is a case ({row['sender_name'] or 'somebody'}'s), at "
            f"\"{STAGE_WORDS.get(row['stage'], row['stage'])}\". Its answer goes from Rouh, from "
            f"the case, {case_path(row['key'])}. Nothing was sent.")


def _stamp(ts: float) -> str:
    from . import clock

    if not ts:
        return ""
    moment = clock.moment(ts)
    return f"{moment.day} {moment:%b %Y, %H:%M}"


def day_said(at: float) -> str:
    """" from 5 October", on the person's clock, or "" when it cannot be said."""
    from . import clock

    moment = clock.moment(at or 0)
    return f" from {moment.day} {moment:%B}" if moment is not None else ""


def hours_said(hours: float) -> str:
    """A number of hours as words: "3 hours", "1 hour", "30 minutes"."""
    hours = float(hours or 0)
    if hours < 1:
        minutes = max(1, round(hours * 60))
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    return f"{hours:g} hour{'s' if hours != 1 else ''}"


#: The person's own setting for how long a decision waits before the owner is reminded of it, once
#: (Petar, 6 October 2026: 3 hours to start with). 0 is never.
TIMING_SETTING = "mail_case_timing"
TIMING_DEFAULTS = {"remind_hours": 3.0}
TIMING_MOST = 72.0


def timing_of(user_id: str, org_id: str) -> dict:
    """This person's reminder hours, with the defaults filled in."""
    from .models import UserSetting

    out = dict(TIMING_DEFAULTS)
    if not user_id:
        return out
    value = (UserSetting.objects.filter(user_id=str(user_id), org_id=org_id or "",
                                        name=TIMING_SETTING)
             .values_list("value", flat=True).first())
    try:
        held = json.loads(value) if value else {}
    except (TypeError, ValueError):
        held = {}
    for key in out:
        one = held.get(key) if isinstance(held, dict) else None
        if isinstance(one, (int, float)) and not isinstance(one, bool) \
                and 0 <= one <= TIMING_MOST:
            out[key] = float(one)
    return out


def put_timing(user_id: str, org_id: str, **hours) -> dict:
    """Keep this person's hours. ValueError says what cannot be kept."""
    from .models import UserSetting

    if not user_id or not org_id:
        raise ValueError("These settings belong to a person in an organisation.")
    kept = timing_of(user_id, org_id)
    for key, value in hours.items():
        if key not in TIMING_DEFAULTS or value is None:
            continue
        try:
            number = round(float(value), 2)
        except (TypeError, ValueError):
            raise ValueError("Each time is a number of hours.") from None
        if not 0 <= number <= TIMING_MOST:
            raise ValueError(f"Each time is between 0 (never) and {TIMING_MOST:g} hours.")
        kept[key] = number
    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(user_id), org_id=org_id, name=TIMING_SETTING,
                     value=json.dumps(kept), updated_at=time.time())],
        update_conflicts=True, unique_fields=["user_id", "name"],
        update_fields=["org_id", "value", "updated_at"])
    return kept


# --- where a contact's requests stand, when that is all they ask --------------------------------

#: How many of a contact's requests a status answer names, and for how many days one that has
#: ended is still named.
STATUS_MOST, STATUS_DAYS = 5, 7


def request_named(case) -> str:
    """One of their requests as they would know it: when they sent it, and their first words."""
    from . import clock

    moment = clock.moment(case.created_at or 0)
    day = f" of {moment.day} {moment:%B}" if moment is not None else ""
    email = case.email or {}
    if by_message(case):
        words = " ".join(unquoted(email.get("body") or "").split())
        kind = "Your message"
    else:
        words = " ".join(str(case.subject or email.get("subject") or "").split())
        kind = "Your email"
    cut = words.split()
    if len(cut) > 9:
        words = " ".join(cut[:9]).rstrip(",.;:!?") + "..."
    return f"{kind}{day}" + (f', "{words}"' if words else "")


def status_answer(user_id: str, org_id: str, contact: trust.Trusted, asking_id: int, *,
                  owner: str = "‹owner›") -> str:
    """The answer to "where do my requests stand?", from this contact's own ledgers alone (D4).

    Their open requests and those ended in the last `STATUS_DAYS` days, newest first, each named
    by when they sent it and its first words, with the status of every ask in it: the code's
    words, from the rows, never a model's.
    """
    from .models import MailCase

    if not user_id or not org_id or contact is None or not contact.id:
        return ""
    since = time.time() - STATUS_DAYS * 86400
    rows = [c for c in MailCase.objects.filter(user_id=user_id, org_id=org_id,
                                                contact_id=contact.id)
            .exclude(id=asking_id).exclude(stage__in=(*JUNKED, MERGED)).exclude(route="status")
            .order_by("-created_at", "-id")[:60]
            if c.stage not in (DONE, BLOCKED) or (c.updated_at or 0) >= since][:STATUS_MOST]
    out = []
    for c in rows:
        asks = ledger.rows(user_id, org_id, c.id)
        lines = ledger.status_lines(asks, owner=owner, doing=c.stage in IN_FLIGHT)
        if not lines:
            state = ("being worked on" if c.stage in IN_FLIGHT else
                     f"waiting for {owner}" if c.stage == AWAITING else "done")
            lines = [f"- {state[:1].upper()}{state[1:]}."]
        out.append(f"{request_named(c)}:\n" + "\n".join(lines))
    if not out:
        return (f"Nothing of yours is waiting for {owner}, and nothing is being worked on right "
                "now.")
    return "\n\n".join(out)


# --- a few more words of a case ------------------------------------------------------------------


def text_of(value, most: int) -> str:
    return " ".join(str(value or "").split())[:most]


#: What evidence names that shows a thing was done: a task, a page, a Gmail or Telegram message,
#: a Clockwork item, a share.
_IDS = re.compile(r"\b(?:task\s+\d+|(?:workspace/)?(?:private|work|rouh)/[\w./-]+|"
                  r"telegram:\d+:\d+|[0-9a-f]{16}|r-\d+|clockwork\s+\d+|#\d+)\b", re.I)


def _ids_in(text: str) -> list[str]:
    """The ids a piece of evidence names, as the ledger keeps them."""
    return list(dict.fromkeys(m.group(0) for m in _IDS.finditer(str(text or ""))))[:20]


def _first_words(case) -> str:
    words = " ".join(unquoted((case.email or {}).get("body") or "").split())
    return (words[:300] or case.subject or "(their message)")


def _reply_subject(case) -> str:
    """The subject an email case's answer goes with: theirs, as Gmail's reply makes it."""
    if channel_of(case) != "email":
        return ""
    theirs = str((case.email or {}).get("subject") or case.subject or "").strip()
    if not theirs:
        return ""
    return theirs if theirs.lower().startswith("re:") else f"Re: {theirs}"
