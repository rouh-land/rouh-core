# SPDX-License-Identifier: Apache-2.0
"""Ask Rouh, from the Mac's menu bar or the bar on any screen of Rouh's: a chat of its own, answered at once,
and the answer read back there.

The owner, 25 December 2026, of the menu bar's Ask Rouh box: "I typed and pressed enter and nothing
happened. it just disappeared". What was typed had gone to `mac_companion.send`, which files a task
nobody answers, and the only word of it was a notification macOS may never show. So words typed there are
now a message to Rouh like any other: a new chat, answered at once, on every screen's list of chats, and
what sent it goes straight to that chat, which is where the answer is (0.5.26 and app/ask_box.js; from 0.5.23
to 0.5.25 the Mac's window showed the answer itself).

* ``POST /api/mobile/ask {id, text, files: [{id, session_id}]}``: `take`. `id` is the Mac's own for this message, so a press of Try
  again after an answer that never came back asks nothing twice. Answered as soon as the message is in a
  chat: ``{ok, id, chat, path, said}``. The words may be left out when there are files.
* ``POST /api/mobile/ask/files {id, name, type, size, at, b64}``: `take_piece`. One file for the next message, a
  piece at a time, each signed like every call of the Mac's; the last one is answered with ``file``, as above.
* ``GET /api/mobile/ask/<id>``: `state`. ``{state, answer, path, title, more, why}``, `state` being
  ``answering``, ``needs`` (Rouh asked something the chat has to be opened for), ``answered``, ``failed``
  (`why` says what went wrong, in words) or ``lost`` (Rouh was restarted before it could answer). For Rouh for
  Mac 0.5.23 to 0.5.25 only.

``POST /api/mobile/send`` is how the box of an app older than 0.5.23, Send to Rouh before 0.5.27 and Shortcuts
send. It is taken here too (`from_send`), with its note, files, link and text,
and its answer comes back as a notice of Rouh's, since that window is gone by then. The owner, 25 December 2026,
of a ticket sent from Finder with a note: "nothing told me where it went", and "I want us to create a chat".

The same for the bar inside Rouh and on the web (app/ask_box.js), signed in rather than signed: ``POST /api/ask``
(`rouh/web/ask.py`), kept per person as ``web-<user id>``; its files go up as every attached file does.

From a Mac, only the owner of this Rouh has chats, so for anybody else's Mac a bare note stays the task it was.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import contextlib
import logging
import os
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
#: The most files one message may have.
MOST_FILES = 20
#: The folder a Mac's files are kept in until the message with them is sent, as every upload has one.
UPLOADED_IN = "ask-from-mac"
#: How long half of a file is kept, in seconds.
HALF_KEPT = 24 * 3600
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


def _who(rec: dict):
    """The person, as `Tenancy.person_of` knows them. Sync: it reads the database."""
    from .tenancy import Tenancy

    return Tenancy().person_of(rec)


async def _ask(rec: dict, chat: str, text: str, source: str = "mac", files: list[dict] | None = None):
    """These words and files as the person's turn in this chat, on every screen."""
    from . import attachments, events, runtime, thoughts, uploads
    from .tenancy import SPEAKER

    who, files = await asyncio.to_thread(_who, rec), files or []
    events.emit("chat.message_sent", who=who, actor="person", source=source, chat_id=chat,
                object_type="chat", object_id=chat, count=len(text),
                props={"files": len(files), "voice": False, "messages_n": 1})
    await runtime.announce_chats()
    if files:
        uploads.take_in(files, ("chat", chat))
        await asyncio.to_thread(uploads.ready, files)
    content = attachments.stored_content(files, text) if files else text
    await runtime.Hub.mirror(None, "user", text, attachments.markers_in(content), chat=chat)
    listening = Listening()
    _listening[chat] = listening
    while len(_listening) > KEPT:
        _listening.pop(next(iter(_listening)))
    speaker_was = SPEAKER.set(who)
    how_was = thoughts.HOW.set("typed")
    try:
        await thoughts.keep_prefixed(who, text, chat)
        return await runtime.Turns.start(chat, content, asked_by=None, speak=False, answer_now=True,
                                         also=listening, person=True)
    finally:
        thoughts.HOW.reset(how_was)
        SPEAKER.reset(speaker_was)


def _words(text, needed: bool = True) -> str:
    words = str(text or "").replace("\r", "").strip()
    if needed and not words:
        raise Refused("There is nothing to send.", 400)
    if len(words) > MOST:
        raise Refused(f"That is longer than {MOST:,} characters. Send it as a file, or in Rouh itself.", 413)
    return words


async def _files(rec: dict, given) -> list[dict]:
    """The files that went up for this message. One that is gone is said, before any chat is made without it."""
    from . import runtime

    given = [f for f in given if isinstance(f, dict)] if isinstance(given, list) else []
    if len(given) > MOST_FILES:
        raise Refused(f"One message takes {MOST_FILES} files at most.", 413)
    found, missing = await asyncio.to_thread(lambda: runtime.files.resolve("", given, who=_who(rec)))
    if missing:
        raise Refused(f"Rouh no longer has {'one of the files' if len(given) > 1 else 'the file'}.", 409, "files_gone")
    return found


def _half(rec: dict, ident: str) -> str:
    """Where the pieces of one file from one Mac are put together."""
    from . import runtime

    folder = os.path.join(os.path.dirname(runtime.files.root), "ask-uploads")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    return os.path.join(folder, f"{_clean_id(rec['id'])}.{_clean_id(ident)}")


def _put_piece(rec: dict, body: dict) -> dict:
    from . import attachments, runtime, uploads
    from .tenancy import speaking

    path, name = _half(rec, body.get("id")), attachments.safe_name(str(body.get("name") or "file"))
    try:
        size, at = int(body.get("size")), int(body.get("at"))
        piece = base64.b64decode(str(body.get("b64") or ""), validate=True)
    except (TypeError, ValueError, binascii.Error):
        raise Refused(f"{name} did not arrive whole.", 400) from None
    if size > attachments.MAX_BYTES:
        raise Refused(f"{name} is larger than {attachments.human_size(attachments.MAX_BYTES)}, so it was not sent.", 413)
    if at == 0:
        folder = os.path.dirname(path)
        for old in os.listdir(folder):
            with contextlib.suppress(OSError):
                if time.time() - os.path.getmtime(os.path.join(folder, old)) > HALF_KEPT:
                    os.unlink(os.path.join(folder, old))
    elif not os.path.exists(path) or os.path.getsize(path) != at:
        raise Refused(f"{name} did not arrive whole.", 409)
    if not piece or at + len(piece) > size:
        raise Refused(f"{name} did not arrive whole.", 400)
    with open(path, "ab" if at else "wb") as fh:
        fh.write(piece)
    if at + len(piece) < size:
        return {"ok": True}
    try:
        with open(path, "rb") as fh, speaking(_who(rec)):
            fh.size = size
            record = runtime.files.save_upload(UPLOADED_IN, name, fh, str(body.get("type") or ""))
    except attachments.AttachmentError as exc:
        raise Refused(str(exc), 400) from None
    finally:
        with contextlib.suppress(OSError):
            os.unlink(path)
    uploads.read_soon(record)
    return {"ok": True, "file": {"id": record["id"], "session_id": record["session_id"], "name": record["name"]}}


async def take_piece(rec: dict, body: dict) -> dict:
    if not await is_owner(rec):
        raise Refused(NOT_OWNER, 403, "refused")
    return await asyncio.to_thread(_put_piece, rec, body)


async def take(rec: dict, body: dict, *, source: str = "mac") -> dict:
    """The message from the bar: in a chat of its own, and being answered. From the web it is a person signed
    in to this Rouh, who may write in its chats anyway; a Mac's has to be the owner's."""
    from . import conversations, runtime

    ident, text = _clean_id(body.get("id")), _words(body.get("text"), needed=not body.get("files"))
    if source == "mac" and not await is_owner(rec):
        raise Refused(NOT_OWNER, 403, "refused")
    async with _lock:
        had = await asyncio.to_thread(_asked, rec["id"], ident)
        chat = (had or {}).get("chat") or ""
        if chat and not await asyncio.to_thread(runtime.chat_is_there, chat):
            chat = ""
        # Sent again: only what never reached the chat is asked there now.
        if not chat or (not runtime.Turns.busy(chat) and not await asyncio.to_thread(runtime.memory.transcript, chat, 1)):
            files = await _files(rec, body.get("files"))
            if not chat:
                chat = await asyncio.to_thread(conversations.fresh)
                await asyncio.to_thread(_keep, rec["id"], ident, chat)
            await _ask(rec, chat, text, source, files)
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


# --- /api/mobile/send: older apps, and Shortcuts --------------------------------------------------


def is_request(body: dict) -> bool:
    """Whether anything came to /api/mobile/send at all: whatever is sent starts a chat, and Rouh answers it."""
    return any(str(body.get(k) or "").strip() for k in ("note", "text", "url")) or bool(body.get("files"))


#: Selected text longer than this goes along as a file, so the note stays what is read first.
TEXT_IN_WORDS = 2000


def _sent_with(rec: dict, raws: list) -> list[dict]:
    from . import attachments, runtime, uploads
    from .tenancy import speaking

    kept = []
    with speaking(_who(rec)):
        for name, media, raw in raws:
            try:
                record = runtime.files.save(UPLOADED_IN, name, raw, media)
            except attachments.AttachmentError as exc:
                raise Refused(str(exc), 400) from None
            uploads.read_soon(record)
            kept.append({"id": record["id"], "session_id": record["session_id"]})
    return kept


async def from_send(rec: dict, body: dict) -> dict:
    from . import conversations, mac_companion

    text, url = str(body.get("text") or "").strip(), str(body.get("url") or "").strip()[:2000]
    raws = mac_companion.sent_files(body)
    if len(text) > TEXT_IN_WORDS:
        raws.append(("Selected text.txt", "text/plain", text.encode()))
        text = ""
    words = _words("\n\n".join(part for part in (str(body.get("note") or "").strip(), url, text) if part), needed=not raws)
    files = await _files(rec, await asyncio.to_thread(_sent_with, rec, raws))
    chat = await asyncio.to_thread(conversations.fresh)
    turn = await _ask(rec, chat, words, files=files)
    log.info("mac %s sent %d files, answered in chat %s", rec["id"], len(files), chat)
    task = asyncio.get_running_loop().create_task(_say_answered(rec, chat, turn))
    _saying.add(task)
    task.add_done_callback(_saying.discard)
    return {"ok": True, "chat": chat, "path": path_of(chat),
            "said": "Rouh is answering in a new chat: open Rouh, then Chats."}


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


__all__ = ["from_send", "is_owner", "is_request", "path_of", "state", "take", "take_piece"]
