"""What is kept of Slack: a conversation and a message as Slack gave them, written down.

`keep_conversation` and `keep_message` keep one or bring it up to date, and `forget_message` removes what was
deleted in Slack. `conversation` finds one by its id, asking Slack when it is not kept, `members` is who is in
it now, and `conversation_label` and `plain` are it and its messages in words. The person's own token is only
ever used here for their own direct messages (`slack.USER_KINDS`).

Used as `slack.<name>`, by Rouh's other Slack modules, its tools and its pages.

What a function here needs of Rouh's Slack, its neighbours in this file included, it asks `slack` for as it
runs. So a name put in place of one on `slack` is the one used, and either module may be imported first.
"""
from __future__ import annotations

import html
import re
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .slack_client import Client


# --- conversations ---------------------------------------------------------------------------


def kind_of(info: dict) -> str:
    if info.get("is_im"):
        return "im"
    if info.get("is_mpim"):
        return "mpim"
    if info.get("is_private") or info.get("is_group"):
        return "group"
    return "channel"


def keep_conversation(conn, info: dict, *, private: bool = False, member: bool | None = None):
    """A conversation as Slack described it, kept or brought up to date."""
    from .models import SlackConversation
    from .slack import kind_of, _mpim_name, name_of, USER_KINDS

    cid = str(info.get("id") or "")
    if not cid:
        return None
    kind = kind_of(info)
    if private and kind not in USER_KINDS:
        return None     # the person's token reads only their own direct messages
    other = str(info.get("user") or "") if kind == "im" else ""
    if kind == "im":
        name = name_of(conn, other) if other else "a direct message"
    elif kind == "mpim":
        name = _mpim_name(str(info.get("name") or ""), info.get("purpose"))
    else:
        name = str(info.get("name") or cid)
    fields = {"user_id": str(conn.user_id), "kind": kind, "name": name[:200],
              "is_archived": bool(info.get("is_archived")),
              "topic": str(((info.get("topic") or {}).get("value")) or "")[:500],
              "other_id": other, "updated_at": time.time()}
    row = SlackConversation.objects.filter(org_id=conn.org_id, team_id=conn.team_id, channel_id=cid).first()
    if private:
        # Seen through the person's own token. One the bot sees too - Rouh's own direct message
        # with them - stays the bot's: everybody in it knows Rouh is there.
        if row is not None and not row.private:
            SlackConversation.objects.filter(id=row.id).update(**fields)
            return SlackConversation.objects.get(id=row.id)
        flags = {"is_member": False, "private": True}
    else:
        member_now = bool(info.get("is_member")) if member is None else member
        flags = {"is_member": bool(member_now) or kind in USER_KINDS, "private": False}
    if row is None:
        return SlackConversation.objects.create(org_id=conn.org_id, team_id=conn.team_id, channel_id=cid,
                                                **flags, **fields)
    SlackConversation.objects.filter(id=row.id).update(**flags, **fields)
    return SlackConversation.objects.get(id=row.id)


def _mpim_name(name: str, purpose) -> str:
    # "mpdm-alex--sam--jordan-1" is how Slack names a group direct message.
    if name.startswith("mpdm-"):
        people = [p for p in re.sub(r"-\d+$", "", name[5:]).split("--") if p]
        return "group: " + ", ".join(people)
    return name or "a group direct message"


def conversation(conn, channel_id: str, *, hint: str = ""):
    """A conversation by its id: kept, or asked of Slack - the bot's first, and the person's own
    token only for one of their own direct messages. None when neither can see it."""
    from .models import SlackConversation
    from .slack import bot, keep_conversation, log, NotSetUp, SlackError, user_client, USER_KINDS

    row = SlackConversation.objects.filter(org_id=conn.org_id, team_id=conn.team_id,
                                           channel_id=channel_id).first()
    if row is not None:
        return row
    try:
        info = bot(conn).call("conversations.info", channel=channel_id).get("channel") or {}
        return keep_conversation(conn, info)
    except SlackError as exc:
        if exc.error not in ("channel_not_found", "not_in_channel", "missing_scope"):
            log.info("slack: conversation %s could not be read with the bot: %s", channel_id, exc.error)
    except NotSetUp:
        return None
    mine = user_client(conn)
    if mine is None or (hint and hint not in USER_KINDS):
        return None
    try:
        info = mine.call("conversations.info", channel=channel_id).get("channel") or {}
    except SlackError:
        return None
    return keep_conversation(conn, info, private=True)


def members(conn, channel_id: str, *, most: int = 1000) -> list[str]:
    """Everybody in a conversation, by Slack id, as Slack says now (`conversations.members`), the
    bots and Rouh's own included. SlackError when Slack would not say."""
    from .slack import bot

    return [str(m) for m in bot(conn).pages("conversations.members", "members", channel=channel_id,
                                             limit=200, most=most) if m]


def conversation_label(row) -> str:
    """A conversation in words: "#general", "the private channel #board", "your direct message
    with Sam", "Rouh's direct message with Sam"."""
    if row is None:
        return "a conversation"
    if row.kind == "channel":
        return f"#{row.name}"
    if row.kind == "group":
        return f"the private channel #{row.name}"
    whose = "your" if row.private else "Rouh's"
    if row.kind == "im":
        return f"{whose} direct message with {row.name}"
    return f"{whose} {row.name.replace('group: ', 'group direct message with ')}"


# --- messages --------------------------------------------------------------------------------


def ts_float(ts) -> float:
    try:
        return float(ts)
    except (TypeError, ValueError):
        return 0.0


_MENTION = re.compile(r"<@([UWB][A-Z0-9]+)(?:\|([^>]*))?>")
_CHANNEL = re.compile(r"<#([CGD][A-Z0-9]+)(?:\|([^>]*))?>")
_LINK = re.compile(r"<((?:https?|mailto):[^|>]+)(?:\|([^>]*))?>")
_SPECIAL = re.compile(r"<!(here|channel|everyone)(?:\|[^>]*)?>")


def plain(conn, text: str) -> str:
    """Slack's message text as a person reads it: @names, #channels and links written out."""
    from .models import SlackConversation
    from .slack import _CHANNEL, _LINK, _MENTION, name_of, _SPECIAL

    text = str(text or "")

    def who(m):
        return "@" + (m.group(2) or name_of(conn, m.group(1)))

    def where(m):
        if m.group(2):
            return "#" + m.group(2)
        row = SlackConversation.objects.filter(org_id=conn.org_id, channel_id=m.group(1)).first()
        return "#" + (row.name if row is not None else m.group(1))

    def link(m):
        url, label = m.group(1), m.group(2)
        url = url[7:] if url.startswith("mailto:") else url
        return f"{label} ({url})" if label and label != url else url

    text = _MENTION.sub(who, text)
    text = _CHANNEL.sub(where, text)
    text = _LINK.sub(link, text)
    text = _SPECIAL.sub(lambda m: "@" + m.group(1), text)
    return html.unescape(text)


def mentions(text: str, slack_id: str) -> bool:
    """Whether a message's raw text mentions this member."""
    from .slack import _MENTION

    return bool(slack_id) and any(m.group(1) == slack_id for m in _MENTION.finditer(str(text or "")))


def keep_message(conn, conv, m: dict, *, client: Client | None = None) -> tuple[object | None, bool]:
    """One message as Slack gave it, kept: (the row, whether it is new). One whose subtype is a
    note of Slack's own, or that is in a conversation the person's token may not read, is not kept."""
    from django.db import IntegrityError, transaction

    from .models import SlackMessage
    from .slack import KEPT_SUBTYPES, person, plain, ts_float, USER_KINDS

    if conv is None or not m.get("ts"):
        return None, False
    if conv.private and conv.kind not in USER_KINDS:
        return None, False
    subtype = str(m.get("subtype") or "")
    if subtype not in KEPT_SUBTYPES:
        return None, False
    author = str(m.get("user") or m.get("bot_id") or "")
    one = person(conn, m.get("user"), client) if m.get("user") else None
    author_name = ((one.real_name or one.name) if one is not None else
                   str(m.get("username") or (m.get("bot_profile") or {}).get("name") or author or "somebody"))
    files = [str(f.get("name") or f.get("title") or "a file")[:200] for f in m.get("files") or []
             if isinstance(f, dict)]
    by_rouh = bool(conn.bot_user_id) and (
        str(m.get("user") or "") == conn.bot_user_id
        or str((m.get("bot_profile") or {}).get("user_id") or "") == conn.bot_user_id)
    fields = {
        # A thread's first message carries its own ts as thread_ts, as Slack gives it.
        "user_id": str(conn.user_id), "thread_ts": str(m.get("thread_ts") or ""),
        "reply_count": int(m.get("reply_count") or 0),
        "author_id": author, "author_name": author_name[:200],
        "contact_id": one.contact_id if one is not None else "",
        "contact_name": one.contact_name if one is not None else "",
        "text": plain(conn, m.get("text") or "")[:40000], "files": files, "subtype": subtype,
        "at": ts_float(m["ts"]), "edited_at": ts_float((m.get("edited") or {}).get("ts")),
        "private": bool(conv.private), "by_rouh": by_rouh, "updated_at": time.time(),
    }
    found = SlackMessage.objects.filter(org_id=conn.org_id, team_id=conn.team_id,
                                        channel_id=conv.channel_id, ts=str(m["ts"])).first()
    if found is not None:
        SlackMessage.objects.filter(id=found.id).update(**fields)
        return SlackMessage.objects.get(id=found.id), False
    try:
        with transaction.atomic():
            return SlackMessage.objects.create(org_id=conn.org_id, team_id=conn.team_id,
                                               channel_id=conv.channel_id, ts=str(m["ts"]),
                                               made_at=time.time(), **fields), True
    except IntegrityError:
        return SlackMessage.objects.filter(org_id=conn.org_id, team_id=conn.team_id,
                                           channel_id=conv.channel_id, ts=str(m["ts"])).first(), False


def forget_message(conn, channel_id: str, ts: str) -> int:
    """A message deleted in Slack, removed here."""
    from .models import SlackMessage

    return SlackMessage.objects.filter(org_id=conn.org_id, team_id=conn.team_id, channel_id=channel_id,
                                       ts=str(ts)).delete()[0]
