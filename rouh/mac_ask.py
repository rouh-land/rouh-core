# SPDX-License-Identifier: Apache-2.0
"""Ask Rouh, from the Mac's menu bar or the bar on any screen of Rouh's: a chat of its own, answered at once,
and the answer read back there.

The owner, 25 December 2026, of the menu bar's Ask Rouh box: "I typed and pressed enter and nothing
happened. it just disappeared". What was typed had gone to `mac_companion.send`, which files a task
nobody answers, and the only word of it was a notification macOS may never show. So words typed there are
now a message to Rouh like any other: a new chat, answered at once, on every screen's list of chats, and
the Mac's window shows that it was sent, the answer, and the way to the chat.

* ``POST /api/mobile/ask {id, text}``: `take`. `id` is the Mac's own for this message, so a press of Try
  again after an answer that never came back asks nothing twice. Answered as soon as the message is in a
  chat: ``{ok, id, chat, path, said}``.
* ``GET /api/mobile/ask/<id>``: `state`. ``{state, answer, path, title, more, why}``, `state` being
  ``answering``, ``needs`` (Rouh asked something the chat has to be opened for), ``answered``, ``failed``
  (`why` says what went wrong, in words) or ``lost`` (Rouh was restarted before it could answer).

Rouh for Mac older than 0.5.23 knows neither: its box posts a bare note to ``/api/mobile/send``. That is
taken here too (`from_old_box`), and its answer comes back as a notice of Rouh's, since that window is gone
by then. A note that comes with a file, a link or a piece of text is still a task.

The same two for the bar inside Rouh and on the web (app/ask_box.js), signed in rather than signed:
``POST /api/ask`` and ``GET /api/ask/<id>`` (`rouh/web/ask.py`), kept per person as ``web-<user id>``.

From a Mac, only the owner of this Rouh has chats, so for anybody else's Mac a bare note stays the task it was.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time

from . import mobile
from .mobile import Refused

log = logging.getLogger("rouh.mac_ask")

#: What each Mac asked, newest last, in `app_state`: [{"id", "chat", "at"}].
ASKS = mobile.PREFIX + "mac:asks:"
KEPT = 100
#: The most words one message may have. Longer is refused with why, never cut short.
MOST = 20000
#: The most of an answer the Mac's window is sent; the chat has all of it.
SHOWN = 6000

NOT_OWNER = "Only the owner of this Rouh can ask it from a Mac. Write in Rouh itself."
LOST = "Rouh was restarted before it could answer."
SILENT = "Rouh finished without writing anything. Open the chat to see what it did."

_lock = asyncio.Lock()


class Listening:
    """What a turn has sent so far that the Mac's window needs (`runtime.Turn.also`)."""

    def __init__(self) -> None:
        from .telegram_chat import Heard

        self.heard = Heard()
        self.asks: set[str] = set()

    def __call__(self, message: dict) -> None:
        kind = message.get("type")
        if kind == "permission_ask":
            self.asks.add(str(message.get("id") or ""))
        elif kind == "permission_done":
            self.asks.discard(str(message.get("id") or ""))
        self.heard(message)


#: The turns asked from a Mac since Rouh started, by chat. Afterwards the chat itself is read.
_listening: dict[str, Listening] = {}


def _asks(device_id: str) -> list[dict]:
    got = mobile._get(ASKS + device_id)
    return [a for a in got if isinstance(a, dict)] if isinstance(got, list) else []


def _asked(device_id: str, ident: str) -> dict | None:
    return next((a for a in _asks(device_id) if a.get("id") == ident), None)


def _keep(device_id: str, ident: str, chat: str) -> None:
    mobile._put(ASKS + device_id, (_asks(device_id) + [{"id": ident, "chat": chat, "at": time.time()}])[-KEPT:])


def path_of(chat: str) -> str:
    from . import addressing

    return addressing.url_for("chat", chat)


def _clean_id(value) -> str:
    ident = str(value or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", ident):
        raise Refused("That message has no id of its own.", 400)
    return ident


async def is_owner(rec: dict) -> bool:
    from . import panel_chats

    return await panel_chats._owner_ok(rec)


async def _ask(rec: dict, chat: str, text: str, source: str = "mac"):
    """These words as the person's turn in this chat, on every screen."""
    from . import events, runtime, thoughts
    from .tenancy import SPEAKER, Identity

    who = Identity(user_id=rec["user_id"], org_id=rec["org_id"])
    events.emit("chat.message_sent", who=who, actor="person", source=source, chat_id=chat,
                object_type="chat", object_id=chat, count=len(text),
                props={"files": 0, "voice": False, "messages_n": 1})
    await runtime.announce_chats()
    await runtime.Hub.mirror(None, "user", text, [], chat=chat)
    listening = Listening()
    _listening[chat] = listening
    while len(_listening) > KEPT:
        _listening.pop(next(iter(_listening)))
    speaker_was = SPEAKER.set(who)
    how_was = thoughts.HOW.set("typed")
    try:
        await thoughts.keep_prefixed(who, text, chat)
        return await runtime.Turns.start(chat, text, asked_by=None, speak=False, answer_now=True,
                                         also=listening, person=True)
    finally:
        thoughts.HOW.reset(how_was)
        SPEAKER.reset(speaker_was)


def _words(text) -> str:
    words = str(text or "").replace("\r", "").strip()
    if not words:
        raise Refused("There is nothing to send.", 400)
    if len(words) > MOST:
        raise Refused(f"That is longer than {MOST:,} characters. Send it as a file, or in Rouh itself.", 413)
    return words


async def take(rec: dict, body: dict, *, source: str = "mac") -> dict:
    """The message from the bar: in a chat of its own, and being answered. From the web it is a person signed
    in to this Rouh, who may write in its chats anyway; a Mac's has to be the owner's."""
    from . import conversations, runtime

    ident, text = _clean_id(body.get("id")), _words(body.get("text"))
    if source == "mac" and not await is_owner(rec):
        raise Refused(NOT_OWNER, 403, "refused")
    async with _lock:
        had = await asyncio.to_thread(_asked, rec["id"], ident)
        chat = (had or {}).get("chat") or ""
        if chat and not await asyncio.to_thread(runtime.chat_is_there, chat):
            chat = ""
        # Sent again: only what never reached the chat is asked there now.
        if not chat or (not runtime.Turns.busy(chat) and not await asyncio.to_thread(runtime.memory.transcript, chat, 1)):
            if not chat:
                chat = await asyncio.to_thread(conversations.fresh)
                await asyncio.to_thread(_keep, rec["id"], ident, chat)
            await _ask(rec, chat, text, source)
            log.info("%s asked in chat %s", rec["id"], chat)
    return {"ok": True, "id": ident, "chat": chat, "path": path_of(chat), "said": "Sent. Rouh is answering."}


def _first_answer(rows: list[dict]) -> str:
    """The answer to the first message of a chat, from its transcript, oldest row first."""
    out, asked = [], False
    for r in rows:
        if r.get("role") == "user" and not (r.get("notice") or r.get("note")):
            if asked:
                break
            asked = True
        elif asked and r.get("role") == "assistant" and str(r.get("text") or "").strip():
            out.append(str(r["text"]).strip())
    return "\n\n".join(out)


def _read(rec: dict, ident: str) -> dict:
    from . import runtime
    from .telegram_chat import plain

    had = _asked(rec["id"], _clean_id(ident))
    if had is None:
        raise Refused("Rouh has no such message from here.", 404, "unknown_ask")
    chat = had["chat"]
    out = {"ok": True, "id": ident, "chat": chat, "path": path_of(chat), "title": "", "answer": "", "more": False,
           "why": ""}
    row = runtime.memory.chat(chat)
    if row is None:
        return {**out, "path": "", "state": "failed", "why": "That chat was deleted in Rouh."}
    out["title"] = str(row.get("title") or "")
    turn, listening = runtime.Turns.of(chat), _listening.get(chat)
    rows = runtime.memory.transcript(chat, 200)
    answer = _first_answer(rows)
    if turn is not None and not answer:
        answer = "".join(turn.said)
    answer = plain(answer)
    out.update(answer=answer[:SHOWN], more=len(answer) > SHOWN)
    if turn is not None:
        return {**out, "state": "needs" if listening is not None and listening.asks else "answering"}
    if listening is not None and listening.heard.errors and not listening.heard.words()[0].strip():
        # What went wrong is written into the chat as Rouh's row there, so it is not mistaken for an answer.
        return {**out, "state": "failed", "answer": "", "more": False, "why": listening.heard.errors[-1][:600]}
    if answer:
        return {**out, "state": "answered"}
    if not rows:
        return {**out, "state": "lost", "why": LOST}
    if listening is None:
        return {**out, "state": "failed", "why": "Rouh stopped before it answered. Open the chat, or try again."}
    return {**out, "state": "answered", "answer": SILENT}


async def state(rec: dict, ident: str) -> dict:
    """How the answer to one message stands, for the Mac that sent it and no other."""
    return await asyncio.to_thread(_read, rec, ident)


# --- Rouh for Mac before 0.5.23 ---------------------------------------------------------------------


def is_bare_note(body: dict) -> bool:
    """Whether what came to /api/mobile/send is only words: the box, or a Shortcut's "tell"."""
    return bool(str(body.get("note") or "").strip()) and not (body.get("text") or body.get("url") or body.get("files"))


async def from_old_box(rec: dict, body: dict) -> dict:
    from . import conversations

    text = _words(body.get("note"))
    chat = await asyncio.to_thread(conversations.fresh)
    turn = await _ask(rec, chat, text)
    log.info("mac %s asked in chat %s, from a box that cannot show the answer", rec["id"], chat)
    task = asyncio.get_running_loop().create_task(_say_answered(rec, chat, turn))
    _saying.add(task)
    task.add_done_callback(_saying.discard)
    return {"ok": True, "chat": chat, "path": path_of(chat),
            "said": "Sent. Rouh is answering in a new chat: open Rouh, then Chats."}


_saying: set = set()


async def _say_answered(rec: dict, chat: str, turn) -> None:
    from . import notices, runtime
    from .tenancy import Identity

    task = getattr(turn, "task", None)
    if task is not None:
        await asyncio.wait({task})
    listening = _listening.get(chat)
    words = listening.heard.words()[0].strip() if listening is not None else ""
    failed = "" if words or listening is None or not listening.heard.errors else listening.heard.errors[-1]
    row = await asyncio.to_thread(runtime.memory.chat, chat) or {}
    name = str(row.get("title") or "")
    title = "Rouh could not answer what you sent from your Mac" if failed else (
        "Rouh answered what you sent from your Mac" + (f": {name}" if name else ""))
    await notices.notify(who=Identity(user_id=rec["user_id"], org_id=rec["org_id"]), kind="message",
                         key=f"mac-ask:{chat}", title=title[:140], body=failed or words or SILENT,
                         link=path_of(chat), link_label="Open the chat")


__all__ = ["from_old_box", "is_bare_note", "is_owner", "path_of", "state", "take"]
