"""The conversation a chat's Claude Code session has not seen, as words.

What it missed, or the whole chat for a new session (`_missed`, `_history_words`), and what a fork carries of its
parent chats, told once (`_parents_due`).
"""
from __future__ import annotations

import logging

log = logging.getLogger("rouh.claude_code_chats")

#: How much of a chat's earlier conversation a session is given when it has not seen it, in characters.
HISTORY_MOST = 60_000


def _cap(words: str) -> str:
    return ("…" + words[-HISTORY_MOST:]) if len(words) > HISTORY_MOST else words


def _rows_words(brain, chat: str, after: int, before: int | None = None) -> str:
    """The chat's own messages after the row `after` (and before the row `before`), as words. Sync."""
    rows = brain.memory.transcript(chat, 200)
    lines = []
    for r in rows:
        rid = int(r.get("id") or 0)
        if rid <= after or (before is not None and rid >= before):
            continue
        role = str(r.get("role") or "")
        text = str(r.get("text") or "").strip()
        if role not in ("user", "assistant") or not text:
            continue
        lines.append(("The person" if role == "user" else "Rouh") + ": " + text)
    return _cap("\n\n".join(lines))


def _history_words(brain, chat: str, before: int | None = None) -> str:
    """The chat's conversation as a turn on the API reads it, as words: Chat Options' history switches, the
    parent chats a fork carries, the window of its kind (`memory.history`); tool calls named, pictures said.
    What a new session is told, and a session started again because the one asked for was lost. Sync."""
    from . import chatkinds

    try:
        messages = brain.memory.history(chat, chatkinds.profile(chat, brain.cfg).history, before=before,
                                        limit_of=lambda c: chatkinds.profile(c, brain.cfg).history,
                                        files=None, turn=True)
    except Exception:  # noqa: BLE001 - the chat's own rows, as before
        log.exception("the history of %s could not be read as a turn reads it", chat)
        return _rows_words(brain, chat, 0, before)
    return _words_of(messages)


def _words_of(messages: list[dict]) -> str:
    """Messages in Anthropic's shape as words: tool calls named, pictures said."""
    lines = []
    for m in messages:
        role = m.get("role")
        content = m.get("content")
        parts: list[str] = []
        if isinstance(content, str):
            parts.append(content.strip())
        else:
            for b in content or []:
                if not isinstance(b, dict):
                    continue
                kind = b.get("type")
                if kind == "text" and str(b.get("text") or "").strip():
                    parts.append(str(b["text"]).strip())
                elif kind == "tool_use":
                    parts.append(f"[used the tool {b.get('name')}]")
                elif kind in ("image", "document"):
                    parts.append("[a picture]" if kind == "image" else "[a document]")
        words = "\n".join(p for p in parts if p)
        if role in ("user", "assistant") and words:
            lines.append(("The person" if role == "user" else "Rouh") + ": " + words)
    return _cap("\n\n".join(lines))


def _parents_on(chat: str) -> list[list]:
    """The parent chats this chat carries and is sent, nearest first, each with the last message of it carried
    (``[parent, at]``): the chain a fork hangs off (`forks.carried_chain`) less those switched off in the strip's
    panel (`reading.parents_off`). [] for a chat that is no fork. Sync."""
    from . import forks, reading

    try:
        off = reading.parents_off(chat)
        return [[p, int(at)] for p, at in forks.carried_chain(chat) if p not in off]
    except Exception:  # noqa: BLE001 - told as a chat that carries none
        log.exception("the parent chats of %s could not be read", chat)
        return []


def _carried_words(brain, chat: str) -> str:
    """What this chat carries of its parent chats, as words: the very messages a turn on the API is sent of them
    (`memory.carried_sent`, each parent switched on, cut where the chat below it came off). Sync."""
    from . import chatkinds, reading

    try:
        carried = brain.memory.carried_sent(chat, chatkinds.profile(chat, brain.cfg).history,
                                            limit_of=lambda c: chatkinds.profile(c, brain.cfg).history,
                                            files=None, off=reading.parents_off(chat))
    except Exception:  # noqa: BLE001 - the turn goes on, as on the API when its history cannot be read
        log.exception("what %s carries of its parent chats could not be read", chat)
        return ""
    return _words_of(carried)


def _parents_due(brain, chat: str, record: dict, *, rewind: bool = False) -> tuple[str, list[list]]:
    """What the session must still be told of the parent chats this chat carries, as words, and the parent chats
    it will then have been told (kept as the record's ``parents``).

    A fork carries its parent chats up to where it came off, and the strip's panel says they are sent with every
    message (Petar, 4 December 2026, of a fork that did not know the AX42 was ordered in the message just above
    it: "this chat is supposed to keep its history of parents"). A new session is told them with the
    conversation (`_history_words`). One that carries on is told them when it has not been yet: a session
    started before it was (a fork's session, until 4 December 2026, was given only the fork's own messages), a
    parent switched on since, or a session started again after ``/new``. Sync."""
    now = _parents_on(chat)
    if not now:
        return "", now
    whole = (not record.get("session") or rewind) and not record.get("from")
    told = record.get("parents")
    if whole or (isinstance(told, list) and all(p in told for p in now)):
        return "", now
    return _carried_words(brain, chat), now


def _missed(brain, chat: str, record: dict, *, rewind: bool = False, before: int | None = None) -> str:
    """The chat's messages its session has not seen, as words. A session that carries on: what came after the
    last message it saw (answers of the API while the switch was off). A new one: the conversation as a turn on
    the API reads it (`_history_words`), or after ``/new`` only what came since (``from``). A session started
    again from before an edited message (`rewind`): the same, up to that message. Sync."""
    if record.get("session") and not rewind:
        return _rows_words(brain, chat, int(record.get("upto") or 0))
    since = int(record.get("from") or 0)
    if since:
        return _rows_words(brain, chat, since, before)
    return _history_words(brain, chat, before)
