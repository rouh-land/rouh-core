"""Kept Slack messages, read and searched for Rouh's tools.

`read` gives the newest messages of one conversation, one thread or one person, and `search` those holding
every word given, each at most a page of them, as the lines the model reads (`_line`).

Listing the conversations, and finding one or a person by what somebody would call them, stays in
`rouh/slack.py` (`channels`, `find_conversation`, `_people_named`).

Used as `slack.<name>`, by Rouh's other Slack modules, its tools and its pages.

What a function here needs of Rouh's Slack, its neighbours in this file included, it asks `slack` for as it
runs. So a name put in place of one on `slack` is the one used, and either module may be imported first.
"""
from __future__ import annotations

import re


def _line(conn, r, *, with_where: str = "") -> str:
    from . import clock

    moment = clock.moment(r.at)
    when = moment.strftime("%-d %b %H:%M") if moment else ""
    bits = [when, r.author_name + (f" ({r.contact_name})" if r.contact_name and r.contact_name != r.author_name
                                   else "")]
    head = " ".join(b for b in bits if b)
    if with_where:
        head += f" in {with_where}"
    if r.thread_ts and r.thread_ts != r.ts:
        head += " (in a thread)"
    elif r.reply_count:
        head += f" ({r.reply_count} repl{'y' if r.reply_count == 1 else 'ies'})"
    if r.edited_at:
        head += " (edited)"
    text = r.text or ""
    if r.files:
        text += ("\n" if text else "") + "[files: " + ", ".join(r.files) + "]"
    return f"[{r.ts}] {head}: {text}"


def read(conn, *, where: str = "", person_said: str = "", thread: str = "", most: int = 30) -> dict:
    """Messages of one conversation (or one thread of it), or everything one person wrote, newest
    first. {"title", "lines", "private"}; ValueError when what was named is not found."""
    from .models import SlackMessage
    from .slack import conversation_label, find_conversation, _line, models_q_thread, _people_named

    most = max(1, min(int(most or 30), 200))
    q = SlackMessage.objects.filter(org_id=conn.org_id, team_id=conn.team_id)
    title, private = "", False
    conv = None
    if where:
        conv = find_conversation(conn, where)
        if conv is None:
            raise ValueError(f"Rouh sees no conversation called {where}. slack_channels lists them.")
        q = q.filter(channel_id=conv.channel_id)
        title, private = conversation_label(conv), conv.private
    if person_said:
        ids = _people_named(conn, person_said)
        if not ids:
            raise ValueError(f"Nobody called {person_said} has written anything Rouh keeps.")
        q = q.filter(author_id__in=ids)
        title = (title + ", " if title else "") + f"what {person_said} wrote"
    if thread:
        q = q.filter(models_q_thread(thread))
        title += f", the thread {thread}"
    rows = list(q.order_by("-at")[:most])
    names = {}
    if conv is None:
        from .models import SlackConversation

        # bounded: the channels of `rows`, at most the 200 messages read above
        names = {c.channel_id: (conversation_label(c), c.private) for c in SlackConversation.objects.filter(
            org_id=conn.org_id, channel_id__in={r.channel_id for r in rows})}
    lines = [_line(conn, r, with_where=names.get(r.channel_id, ("", False))[0] if conv is None else "")
             for r in rows]
    return {"title": title or "Slack", "lines": lines,
            "private": private or any(r.private for r in rows), "count": len(rows)}


def models_q_thread(thread_ts: str):
    from django.db.models import Q

    return Q(ts=thread_ts) | Q(thread_ts=thread_ts)


def search(conn, words: str, *, where: str = "", most: int = 30) -> dict:
    """Kept messages holding every word given, newest first, across what Rouh can see."""
    from django.db.models import Q

    from .models import SlackConversation, SlackMessage
    from .slack import conversation_label, find_conversation, _line

    terms = [w for w in re.split(r"\s+", str(words or "").strip()) if w]
    if not terms:
        raise ValueError("Give the words to find.")
    q = SlackMessage.objects.filter(org_id=conn.org_id, team_id=conn.team_id)
    if where:
        conv = find_conversation(conn, where)
        if conv is None:
            raise ValueError(f"Rouh sees no conversation called {where}.")
        q = q.filter(channel_id=conv.channel_id)
    for t in terms:
        q = q.filter(Q(text__icontains=t) | Q(author_name__icontains=t) | Q(files__icontains=t))
    rows = list(q.order_by("-at")[:max(1, min(int(most or 30), 100))])
    # bounded: the channels of `rows`, at most the 100 messages read above
    names = {c.channel_id: conversation_label(c) for c in SlackConversation.objects.filter(
        org_id=conn.org_id, channel_id__in={r.channel_id for r in rows})}
    return {"lines": [_line(conn, r, with_where=names.get(r.channel_id, "")) for r in rows],
            "private": any(r.private for r in rows), "count": len(rows)}
