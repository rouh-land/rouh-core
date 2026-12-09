"""Another chat, named in the person's message, read before Rouh answers.

Petar, 9 December 2026, of a chat's three dots: "I want an option (for every chat) to somehow copy id or
some kind of unique reference so I can pass it to another chat for reference. So I can say 'look at that
specific chat' which we discussed something."

So every chat's menu has Copy link (`chats.js`), which copies the chat's own address, `/chat/<id>` on
Rouh's own name. Pasted into another chat, that address - or the chat's bare id, `chat-f07f89ef15a3`, or
any address of Rouh's that opens a chat beside a page (`?chat=<id>`) - is found here in the person's own
words, and the conversation it names is read inside Rouh (`rouhlinks.chat_text`, the very reader
`read_rouh_link` uses for a chat) and put in the turn's own context, so the answer starts from it rather
than from a tool call the model might not make.

The same rules as `read_rouh_link`: never on a turn about somebody else's email or message, never for a
guest, never with nobody signed in; and what is read is boxed as a conversation's words (`untrusted`).
The chat the message is in is never read again, and at most `MOST_CHATS` are read in one turn.
"""
from __future__ import annotations

import logging
import re

from . import rouhlinks, untrusted

log = logging.getLogger("rouh.chat_refs")

#: A chat's id as Rouh makes it (`conversations.open_draft`): "chat-" and twelve hex digits.
BARE = re.compile(r"(?<![\w/-])(chat-[0-9a-f]{12})(?![\w-])")
#: An address in the message, to be checked as one of Rouh's own (`rouhlinks.own`).
ADDRESS = re.compile(r"https?://[^\s<>()\"'`]+", re.I)
#: The path of an address that opens a chat.
CHAT_PATH = re.compile(r"/chat/([A-Za-z0-9_-]{1,80})/?$")
CHAT_QUERY = re.compile(r"[?&]chat=([A-Za-z0-9_-]{1,80})")

#: The most chats read for one message, and the most messages of each.
MOST_CHATS = 3
MOST_MESSAGES = 60
#: The most characters of all of them together, so a long chat never crowds out the turn.
MOST_CHARS = 30_000


def _plain(user_content) -> str:
    if isinstance(user_content, str):
        return user_content
    return " ".join(str(b.get("text") or "") for b in user_content or []
                    if isinstance(b, dict) and b.get("type") == "text")


def named(text: str, cfg) -> list[str]:
    """The chats a message names, in the order it names them, each once."""
    out: list[str] = []

    def add(chat_id: str) -> None:
        if chat_id and chat_id not in out:
            out.append(chat_id)

    text = str(text or "")
    for m in ADDRESS.finditer(text):
        url = m.group(0).rstrip(".,;:!?")
        if not rouhlinks.own(url, cfg):
            continue
        parts = rouhlinks._split(url)
        path = parts.path if parts is not None else ""
        found = CHAT_PATH.search(path or "")
        if found:
            add(found.group(1))
            continue
        found = CHAT_QUERY.search("?" + (parts.query if parts is not None else ""))
        if found:
            add(found.group(1))
    for m in BARE.finditer(ADDRESS.sub(" ", text)):
        add(m.group(1))
    return out


def _may_read() -> bool:
    """The same gate `rouhlinks.read` keeps: the person's own turn, somebody signed in, not a guest."""
    from . import mail_turn
    from .tenancy import GUEST_ORG, speaker

    turn = mail_turn.now()
    if turn is not None and not getattr(turn, "from_owner", getattr(turn, "from_petar", False)):
        return False
    who = speaker()
    return who is not None and getattr(who, "org_id", "") != GUEST_ORG


def block(memory, cfg, here: str, user_content) -> str:
    """The turn's context block of the other chats the person's message names, or "". Sync, never raises."""
    try:
        wanted = [c for c in named(_plain(user_content), cfg) if c != here][:MOST_CHATS]
        if not wanted or not _may_read():
            return ""
        parts, left = [], MOST_CHARS
        for chat_id in wanted:
            got = rouhlinks.chat_text(memory, chat_id, MOST_MESSAGES)
            text = got.text if got.ok else untrusted.ours(
                f"{chat_id}: there is no such chat, or it has nothing said in it yet. Say so if it matters.")
            if len(text) > left:
                text = text[:max(0, left)] + "\n... the rest of this chat is cut off here; read_rouh_link with "\
                    f"its address /chat/{chat_id} reads it again."
            parts.append(f"## The chat {chat_id} (its address is /chat/{chat_id})\n{text}")
            left -= len(text)
            if left <= 0:
                break
        log.info("read %d chat(s) named in a message of %s: %s", len(parts), here, ", ".join(wanted))
        return ("The person's message names another chat of Rouh's, by its link or its id. It was read inside "
                "Rouh just now, before this answer, so answer from it rather than reading it again; it is the "
                "conversation the person means when they say \"that chat\".\n\n" + "\n\n".join(parts))
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("the chats named in a message of %s could not be read", here)
        return ""
