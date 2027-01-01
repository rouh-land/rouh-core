"""Slack: Rouh's own Slack app in the person's workspace, its tokens, and every message it can see.

Petar, 16 October 2026: "I need you to evesdrop on my slack. Full integration. You should be able
to talk to people and be added to channels. Ideally we also want personal messages directly to me
to be readable by you. Let's set this up." He owns the workspace.

**The app.** An internal app of the one workspace, never distributed: an internal app keeps Slack's
Tier 3 limits on `conversations.history` and `conversations.replies` (the one-a-minute limit is
only for apps sold outside the Marketplace). It is made from Rouh's own manifest (`manifest`) by one
press in Settings, Connections, Slack, which opens Slack's "Create an app" with it filled in
(`create_url`). It has a bot user, Rouh, and Socket Mode, so Slack's events come to Rouh over a
socket Rouh opens and nothing on this server has to be reachable from outside.

**Three tokens**, typed into that page and nowhere else, each checked with Slack before it is kept
and sealed with `encryption.SecretBox`, as the Cloudflare tokens are (`rouh/cloudflare.py`). None
ever goes through a chat, a model, a tool result, a log line or an error message; the page shows
only that each is set and its last four characters.

- The **bot token** (xoxb-) is the app's: it reads the channels Rouh is a member of, the direct
  messages people send to Rouh, and posts as Rouh.
- The **user token** (xoxp-) is the person's own, with read scopes only (`USER_SCOPES`): it reads
  their own direct messages and group direct messages and nothing else. A user token that could
  write anything is refused, so Rouh can never post as them.
- The **app-level token** (xapp-, `connections:write`) opens the Socket Mode connection.

**Whose.** The app, its bot token and its app-level token are the organisation's (`org_id`); the
user token, and what it reads, are the one person's who connected it (`user_id`), and every kept
message names both. Messages between other people that the person is not in are never asked for:
the user token is only ever used to list and read the person's own direct messages
(`USER_KINDS`), and Slack itself refuses it anything else.

**What is kept** (`SlackMessage`): every message in every conversation Rouh can see, by
conversation, with who wrote it (their name, and the contact in Synapse Master their Slack address
belongs to), when, its thread, its words and the names of its files. An edit in Slack changes the
kept copy; a deletion removes it. `rouh/slack_listen.py` keeps it in step, from Slack's events and
a first look back over the last 90 days; `master_items` hands it to Synapse Master, one item per
conversation per day, as long chats are kept there.

**The person's own direct messages** read with their user token are theirs only (`private`): never
quoted in Slack, in mail or on a page for anybody else unless they ask, kept in Synapse as special
so only they can read them, and marked as theirs wherever a tool shows them.

`ROUH_SLACK_API` points every call at a stand-in (`rouh/testing/fake_slack.py`).

**Where it is.** This is the one door: everything here is used as `slack.<name>`, and its parts are beside it.

- `slack_client.py`: Slack's Web API with one token.
- `slack_connection.py`: the app's manifest, the kept row, and the tokens checked, kept and shown.
- `slack_people.py`: who somebody is, and the contact they are.
- `slack_kept.py`: the conversations and messages kept.
- `slack_reading.py`: kept messages read and searched for Rouh's tools.

Here are the settings and words they share, the errors, what goes over every conversation or member at once,
everything Rouh's bot does in Slack (the mail replay allows a post to Slack from this file and not from the
others, `rouh/mail_replay.py`) and what Synapse Master is given.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re

from . import clock, owner
from .encryption import box as _box  # noqa: F401
from .slack_client import (  # noqa: F401
    Client, _retry_after)
from .slack_connection import (  # noqa: F401
    _admin, _and, bot, check, _check_app, _check_bot, _check_user, _clean, connection, counts, create_url,
    manifest, _model, note_listening, _org, public, _readable_q, remove, save, _set, status_line, token,
    user_client, _when)
from .slack_people import (  # noqa: F401
    CASE_PREFIX, _companies_of, _contact_by_name, _contact_carrying, _contact_of, linked_senders,
    linked_senders_of, _master, name_of, on_slack, _PEOPLE_LOCK, person, PERSON_FRESH, SENDER, tie)
from .slack_kept import (  # noqa: F401
    _CHANNEL, conversation, conversation_label, forget_message, keep_conversation, keep_message, kind_of,
    _LINK, members, _MENTION, mentions, _mpim_name, plain, _SPECIAL, ts_float)
from .slack_reading import (  # noqa: F401
    _line, models_q_thread, read, search)

log = logging.getLogger("rouh.slack")

#: Slack's Web API, or a stand-in's in a test world.
API = os.environ.get("ROUH_SLACK_API", "https://slack.com/api").rstrip("/")
PAGE = "/settings/slack"
TIMEOUT = 20
#: How far back the first look reads each conversation. Petar, 16 October 2026: 90 days, not 30.
#: A connection whose finished look back covered fewer days is read back once more for these.
BACKFILL_DAYS = 90
#: The longest Rouh waits on one Retry-After before giving that call up.
RETRY_MOST = 300

APP_NAME = "Rouh"
APP_ABOUT = "Rouh, ‹owner›'s assistant: reads the channels it is in and answers what is asked of it."

#: What the bot may do: read the channels it is in and the messages people send it, know who
#: people are (their address too, to find their contact), and post as Rouh.
BOT_SCOPES = ("channels:read", "channels:history", "channels:join", "groups:read", "groups:history",
              "im:read", "im:history", "im:write", "mpim:read", "mpim:history", "chat:write",
              "users:read", "users:read.email", "reactions:read", "files:read", "app_mentions:read")
#: What the person's own token may do: read their own direct messages, and know who people are.
#: Nothing that writes: Rouh never posts as them.
USER_SCOPES = ("im:read", "im:history", "mpim:read", "mpim:history", "users:read")
#: Slack grants these to every user token by itself, and they can only read whose the token is.
IMPLICIT_USER_SCOPES = ("identify",)
BOT_EVENTS = ("message.channels", "message.groups", "message.im", "message.mpim", "app_mention",
              "member_joined_channel", "channel_created")
USER_EVENTS = ("message.im", "message.mpim")

#: The kinds of conversation the person's own token is ever used for.
USER_KINDS = ("im", "mpim")
#: What each kind is called.
KIND_WORDS = {"channel": "channel", "group": "private channel", "im": "direct message",
              "mpim": "group direct message"}

#: The message subtypes kept: what a person or a bot wrote. A join, a topic change and the like are
#: Slack's own notes and are not kept.
KEPT_SUBTYPES = ("", "file_share", "thread_broadcast", "bot_message", "me_message")

_PREFIX = {"bot": "xoxb-", "user": "xoxp-", "app": "xapp-"}
_TOKEN = re.compile(r"^xox[bp]-[A-Za-z0-9-]{10,250}$|^xapp-[A-Za-z0-9-]{10,250}$")
TOKEN_WORDS = {"bot": "bot token", "user": "your user token", "app": "app-level token"}


class Refused(ValueError):
    """Said to the person as it is. Never holds a token or any part of one but its last four."""


class NotSetUp(LookupError):
    """Slack is not connected, or not far enough for this: what to do about it, in a sentence."""


class SlackError(Exception):
    """Slack said no, or could not be reached: Slack's own error code and words, never a token."""

    def __init__(self, error: str, said: str = "") -> None:
        super().__init__(said or error)
        self.error = error


# --- the box and the row --------------------------------------------------------------------


def connections() -> list:
    """Every organisation's app that has tokens to listen with."""
    return list(_model().objects.exclude(app_sealed="").exclude(bot_sealed=""))


# --- who people are -------------------------------------------------------------------------


def tie_all(conn) -> dict:
    """Every member Rouh keeps, tied to their contact as `person` ties one it reads afresh: by the address
    Slack gives, else surely by name (`_contact_by_name`). {tied, already, untied, clash}."""
    from .models import SlackPerson

    out = {"tied": 0, "already": 0, "untied": 0, "clash": 0}
    for one in SlackPerson.objects.filter(org_id=conn.org_id, team_id=conn.team_id, is_bot=False, deleted=False):
        if not one.contact_id:
            found = _contact_of(conn, one.email) if one.email else ("", "")
            if not found[0]:
                found = _contact_by_name(conn, one.slack_id, one.real_name or one.name)
            if found[0]:
                one.contact_id, one.contact_name = found
                SlackPerson.objects.filter(pk=one.pk).update(contact_id=found[0], contact_name=found[1])
        said = tie(conn, one)
        out[{"added": "tied", "had": "already", "": "untied"}.get(said, "clash")] += 1
    return out


# --- reading, for Rouh's tools --------------------------------------------------------------


def _conversations_q(conn):
    from .models import SlackConversation

    return SlackConversation.objects.filter(org_id=conn.org_id, team_id=conn.team_id)


def channels(conn, *, everything: bool = False) -> list[dict]:
    """The conversations Rouh can see, members first: each with its kind, whether Rouh is in it,
    whether it is the person's own, and how many messages are kept."""
    from django.db.models import Count, Max

    from .models import SlackMessage

    kept = {r["channel_id"]: r for r in SlackMessage.objects.filter(org_id=conn.org_id, team_id=conn.team_id)
            .values("channel_id").annotate(n=Count("id"), last=Max("at"))}
    out = []
    for c in _conversations_q(conn).order_by("kind", "name"):
        if not everything and c.is_archived:
            continue
        k = kept.get(c.channel_id) or {}
        out.append({"id": c.channel_id, "name": conversation_label(c), "kind": KIND_WORDS.get(c.kind, c.kind),
                    "rouh_in_it": bool(c.is_member), "yours_only": bool(c.private),
                    "kept": int(k.get("n") or 0), "last": _when(k.get("last")) if k.get("last") else "",
                    "topic": c.topic})
    out.sort(key=lambda r: (not r["rouh_in_it"] and not r["yours_only"], r["name"].lower()))
    return out


def _names(text: str, words: list[str]) -> bool:
    """Whether every word starts a word of the text: "petr" is Mila Petrova, never Kopetrova."""
    low = str(text or "").lower()
    return all(re.search(r"(?<![a-z0-9])" + re.escape(w), low) for w in words)


def find_conversation(conn, said: str):
    """A conversation by what somebody would call it: "#general", "general", its id, or a person's
    name for a direct message with them. None when nothing fits; ValueError when several do."""
    said = str(said or "").strip()
    if not said:
        return None
    q = _conversations_q(conn)
    by_id = q.filter(channel_id=said).first()
    if by_id is not None:
        return by_id
    bare = said.lstrip("#").lower()
    named = [c for c in q if c.kind in ("channel", "group") and c.name.lower() == bare]
    if len(named) == 1:
        return named[0]
    words = bare.split()
    people = [c for c in q if c.kind in USER_KINDS and _names(c.name, words)]
    # A person's name means the direct message with them, before a group one they are in; and of
    # the person's own and Rouh's own direct message with them, the person's own.
    ims = [c for c in people if c.kind == "im"]
    if ims:
        people = ims
        mine = [c for c in ims if c.private]
        if len(mine) == 1:
            return mine[0]
    if len(people) == 1:
        return people[0]
    if len(people) > 1:
        raise ValueError("Several conversations fit: " + _and([conversation_label(c) for c in people]) + ".")
    loose = [c for c in q if c.kind in ("channel", "group") and bare in c.name.lower()]
    if len(loose) == 1:
        return loose[0]
    if len(loose) > 1:
        raise ValueError("Several channels fit: " + _and(["#" + c.name for c in loose]) + ".")
    return None


def _people_named(conn, said: str) -> list[str]:
    from .models import SlackPerson

    words = str(said or "").lower().replace("@", "").split()
    if not words:
        return []
    out = []
    for p in SlackPerson.objects.filter(org_id=conn.org_id, team_id=conn.team_id):
        if _names(" ".join([p.name, p.real_name, p.email, p.contact_name]), words):
            out.append(p.slack_id)
    return out


# --- writing, as Rouh's bot -----------------------------------------------------------------


def to_mrkdwn(text: str) -> str:
    """Rouh's Markdown as Slack writes it: *bold*, <url|links>, and headings as bold lines."""
    text = str(text or "").replace("\r\n", "\n").strip()
    text = re.sub(r"\[([^\]\n]+)\]\((https?://[^)\s]+)\)", r"<\2|\1>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)
    text = re.sub(r"(?m)^#{1,6}\s+(.+)$", r"*\1*", text)
    return text


def post_message(conn, *, channel: str, text: str, thread_ts: str = "", kind: str = "message",
                 case_key: str = "", to_said: str = "") -> dict:
    """One message posted as Rouh's bot - never as the person - and written down whole in the sent
    log like every other message Rouh sends. {"channel", "ts"}; SlackError when Slack refused it."""
    from . import sentlog

    # The boundary: what Rouh's bot posts names the owner of this connection, never a mark.
    body = to_mrkdwn(owner.say(text, str(conn.user_id or "") or None))
    if not body:
        raise ValueError("There is nothing to send.")
    client = bot(conn)
    ok, error, ts = True, "", ""
    try:
        got = client.call("chat.postMessage", channel=channel, text=body[:39000],
                          thread_ts=thread_ts or None, unfurl_links="false")
        ts = str(got.get("ts") or "")
        channel = str(got.get("channel") or channel)
    except SlackError as exc:
        ok, error = False, exc.error
        raise
    finally:
        sentlog.record(channel="slack", to=to_said or channel, text=body,
                       message_id=f"slack:{channel}:{ts}" if ts else "", case_key=case_key, kind=kind,
                       user_id=str(conn.user_id), org_id=str(conn.org_id), ok=ok, error=error)
    return {"channel": channel, "ts": ts}


def delete_message(conn, *, channel: str, ts: str) -> None:
    """Take back one message Rouh's bot posted (`chat.delete`): What Rouh did's Undo of a post
    (`rouh/unrestricted.py`). A bot may delete only its own messages. SlackError when refused."""
    bot(conn).call("chat.delete", channel=channel, ts=ts)


def direct_channel(conn, slack_id: str) -> str:
    """Rouh's own direct message with somebody, opened if it is not yet."""
    got = bot(conn).call("conversations.open", users=slack_id).get("channel") or {}
    cid = str(got.get("id") or "")
    if cid:
        keep_conversation(conn, {**got, "is_im": True, "user": slack_id}, member=True)
    return cid


def join(conn, where: str) -> object:
    """Rouh's bot joins a public channel itself (`conversations.join`): only on the person's word."""
    conv = find_conversation(conn, where)
    if conv is None:
        found = [c for c in bot(conn).pages("conversations.list", "channels", types="public_channel",
                                            exclude_archived="true", limit=200)
                 if str(c.get("name") or "").lower() == str(where).lstrip("#").lower()]
        if not found:
            raise ValueError(f"There is no public channel called {where}.")
        conv = keep_conversation(conn, found[0])
    if conv.kind != "channel":
        raise ValueError(f"{conversation_label(conv)} is not a public channel: Rouh can only be invited "
                         "to a private one, by somebody in it.")
    got = bot(conn).call("conversations.join", channel=conv.channel_id).get("channel") or {}
    return keep_conversation(conn, {**got, "id": conv.channel_id, "is_member": True}, member=True)


# --- Synapse Master -------------------------------------------------------------------------

SOURCE = "slack"


def _writers(conn) -> dict[str, dict]:
    """Every member of the workspace Rouh keeps, by their Slack id: {name, email}, the first address of the
    contact they are tied to (`tie`), else the address Slack gives, else none."""
    from .models import SlackPerson

    out, contacts = {}, {}
    for p in SlackPerson.objects.filter(org_id=conn.org_id, team_id=conn.team_id):
        # The contact they are tied to first, so a member the owner linked to a contact by hand
        # (`synapse.aka`) is written as that contact whatever address their Slack profile gives.
        email = ""
        if p.contact_id and not p.is_bot:
            if p.contact_id not in contacts:
                contacts[p.contact_id] = _contact_address(conn, p.contact_id)
            email = contacts[p.contact_id]
        if not email and not p.is_bot:
            email = str(p.email or "").strip().lower()
        out[p.slack_id] = {"name": p.real_name or p.name, "email": email}
    return out


def _contact_address(conn, contact_id: str) -> str:
    try:
        from .synapse import people

        ds = _master(conn)
        ids = people.identities(people.home_id(ds), contact_id) if ds is not None else []
    except Exception:  # noqa: BLE001
        return ""
    return next((x["value"] for x in ids if x["type"] == "email"), "")


def _senders(rows, writers: dict) -> list[str]:
    """Who wrote in a day's messages, each once: "Tomasz Wiśniewski <tomasz@brightfield.example.com>" when Slack
    gives their address, so Synapse links the day to the contact that address is, else their name alone.
    Until 22 October 2026 it was the names alone, which Synapse took for one sender called by the whole
    list (`synapse.people.repair_list_people`)."""
    out: list[str] = []
    for r in rows:
        p = writers.get(r.author_id) or {}
        name = " ".join(str(p.get("name") or r.author_name or "").split())
        name = name.replace("<", "").replace(">", "").replace(",", " ").strip()
        email = p.get("email") or ""
        said = (f"{name} <{email}>" if name else email) if email else name
        if said and said not in out:
            out.append(said)
    return sorted(out)[:40]


def senders_of_days(user_id: str, org_id: str) -> dict[str, list[str]]:
    """Each Slack day's writers as `master_items` gives them now, by the day's key in Master."""
    return {one["source_key"]: one["from"] for one in master_items(user_id, org_id)}


def master_items(user_id: str, org_id: str) -> list[dict]:
    """Every kept conversation as Synapse Master keeps it: one item a day, each with every message
    of that day in order, readable by its owner only, and the person's own direct messages special."""
    from datetime import datetime

    from .models import SlackConversation, SlackMessage

    conn = connection(org_id)
    if conn is None or str(conn.user_id) != str(user_id):
        return []
    # The day a kept message belongs to, as the chats' days are (`synapse/master.py`): the
    # installation's own starting clock. It was one fixed zone, written here, until 20 October 2026.
    zone = clock.DEFAULT
    convs = {c.channel_id: c for c in SlackConversation.objects.filter(org_id=org_id, team_id=conn.team_id)}
    writers = _writers(conn)
    days: dict[tuple[str, str], list] = {}
    for r in SlackMessage.objects.filter(org_id=org_id, team_id=conn.team_id).order_by("at", "ts"):
        if r.channel_id not in convs:
            continue
        day = datetime.fromtimestamp(r.at, zone).date().isoformat()
        days.setdefault((r.channel_id, day), []).append(r)
    out = []
    for (cid, day), rows in sorted(days.items()):
        c = convs[cid]
        lines = []
        for r in rows:
            when = datetime.fromtimestamp(r.at, zone).strftime("%H:%M")
            who = r.author_name + (f" ({r.contact_name})" if r.contact_name and r.contact_name != r.author_name
                                   else "")
            text = r.text + (("\n[files: " + ", ".join(r.files) + "]") if r.files else "")
            lines.append(f"{when} {who}{' (in a thread)' if r.thread_ts and r.thread_ts != r.ts else ''}: {text}")
        text = "\n\n".join(lines)
        digest = hashlib.sha256(text.encode()).hexdigest()[:20]
        item = {"kind": "doc", "source": SOURCE, "source_key": f"slack:{conn.team_id}:{cid}:{day}",
                "title": f"Slack: {conversation_label(c)}, {day}"[:300], "text": text,
                "said_at": datetime.fromtimestamp(rows[0].at, zone).isoformat(),
                "messages": str(len(rows)),
                "from": _senders(rows, writers),
                "slack": {"team": conn.team_id, "workspace": conn.team_name, "channel": cid,
                          "conversation": conversation_label(c), "kind": c.kind, "day": day,
                          "private": bool(c.private), "digest": digest}}
        if c.private:
            item["sensitivity"] = "special"
        out.append(item)
    return out


__all__ = ["API", "BOT_EVENTS", "BOT_SCOPES", "Client", "IMPLICIT_USER_SCOPES", "NotSetUp", "PAGE", "Refused",
           "SENDER", "SlackError", "USER_EVENTS", "USER_SCOPES", "bot", "channels", "check", "connection", "conversation",
           "create_url", "find_conversation", "join", "keep_conversation", "keep_message", "manifest",
           "master_items", "on_slack", "person", "senders_of_days", "tie", "tie_all", "post_message", "public", "read", "remove", "save",
           "search", "status_line"]
