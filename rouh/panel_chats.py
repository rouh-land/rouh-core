# SPDX-License-Identifier: Apache-2.0
"""A chat of Rouh's, shown and continued in the side panel of Rouh in Your Browser.

Petar, 8 December 2026 (task 219): "the actions happen in the chat, not tasks. so if I ever asked
something from a chat, it should be paired with the chat not the task. chat can update then the task
as usual. ... if a chat is going on in rouh, and we need to open the extension to browse a site, maybe
the entire chat should be able to render in the extension and I should be able to continue the chat
from there. actually I am not wondering, I am sure I want it this way"

So the extension's side panel is one more screen of a chat, beside Rouh's own pages: it is handed the
chat's history when it opens it, then everything a turn of that chat sends (the words as they are
written, the tool lines, the questions a tool asks before it runs, Stop), and what is typed in the
panel goes into that same chat, as a turn of it or, while one is answering, into the answer being
written. Every browser command a turn sends carries its chat (`your_browser.run`), so the extension
knows which chat each of its tabs belongs to and opens that chat when the panel is opened on one.

All of it rides on the device's own signed socket (`rouh/device_socket.py`), never on a cookie:

* device -> Rouh, ``{"type": "event", "kind": ...}``:
  ``chats`` (the recent chats, for the panel's picker), ``chat_open {chat}`` (show this chat here;
  "" is General), ``chat_close``, ``chat_say {chat, words, id, url?, title?, tabs?}`` (chat "" or "new"
  starts a new chat), ``chat_permission {id, allow}`` (an answer to a tool's question), and
  ``chat_stop {chat}``.
* Rouh -> device: ``{"type": "chats", "chats", "general"}``, ``{"type": "chat", "chat", "title",
  "task", "transcript", "running"}`` (a snapshot), ``{"type": "chat_live", "chat", "m"}`` (one message
  of a turn, or a person's words from another screen, in the page's own protocol), and
  ``{"type": "chat_said", "id", "chat", "ok", "why"?}`` (a panel message taken, and which chat it
  went to).

Only the owner of this Rouh may do any of it, the same rule as the panel's old "Tell Rouh"
(`your_browser._on_say`, kept for extension 0.1.x).

**Nothing from the extension is ever a turn in General.** Petar, 10 December 2026 (task 219): "A chrome
plugin shouldn't post in general. If chat is not defined, it should start a new fork from the general. and
have it's own chat for the session." So a panel message with no chat (0.2.x's Start new conversation, or
the old Tell Rouh box of 0.1.x) starts a new fork off General (`fork_of_general`), and that fork is the
panel's chat from then on: 0.2.x is told which chat it went to (`chat_said`) and pairs its tab with it,
and 0.1.x's messages all go to the one fork its panel session has (`session_chat`). General itself is
never offered in the panel's picker, never opened there, and a message aimed at it is refused with why.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid

log = logging.getLogger("rouh.panel_chats")

#: Which chat each device's panel is showing now. One chat per panel.
_watching: dict[str, str] = {}
#: Each online browser's tabs that are paired with a chat: device -> {tab: {"chat", "title"}}. The extension
#: keeps them (for the browser's session) and sends the whole list whenever it changes and when it connects.
_pairs: dict[str, dict[int, dict]] = {}
#: A chat as a person names it: a link to one of Rouh's chats, `?chat=<id>`, or the bare id.
_LINK = re.compile(r"(?:/chat/|[?&]chat=)([A-Za-z0-9_-]{3,80})")
_BARE = re.compile(r"^\s*(chat-[A-Za-z0-9]{4,40}|conversation)\s*$")

#: The messages of a turn a panel draws. Everything else (the canvas, audio, cards) is the web page's.
LIVE = {"assistant_delta", "assistant_done", "assistant_retract", "transcript_add", "tool_start",
        "tool_update", "tool_end", "state", "turn_end", "permission_ask", "permission_done",
        "permission_gone", "stopped", "error", "steer_taken"}
#: The most of a tool's input or summary a panel is sent: it draws a line, not the call.
TOOL_MOST = 1500
HISTORY = 60
RECENT = 15
SEARCHED = 25
#: The fork each browser's old Tell Rouh box (0.1.x) writes in, in `app_state`, as JSON {device: {"chat",
#: "at"}}: kept across a restart of Rouh, and a fresh fork once the panel has been quiet this long.
SESSION_KEY = "panel_session_forks"
SESSION_QUIET = 6 * 3600
GENERAL_REFUSED = ("Messages from the side panel never go into General. Press Start new conversation: "
                   "it starts a chat of its own, off General.")
GENERAL_NOT_HERE = ("General is not opened in the side panel. Continue another conversation, or start "
                    "a new one, which comes off General as a chat of its own.")


def watching(device_id: str) -> str:
    return _watching.get(device_id, "")


def forget(device_id: str) -> None:
    _watching.pop(device_id, None)
    had = _pairs.pop(device_id, None)
    if had:
        _tell_chats({p["chat"] for p in had.values()})


def chat_id_in(text: str) -> str:
    """The chat id in what a person pasted (a link to a chat, or the id itself), or ''."""
    text = str(text or "").strip()[:2000]
    got = _LINK.search(text) or _BARE.match(text)
    return got.group(1) if got else ""


def pairs_of(chat: str) -> list[dict]:
    """The browser tabs paired with this chat, on browsers that are online now."""
    out = []
    for device, tabs in list(_pairs.items()):
        for tab, p in list(tabs.items()):
            if p.get("chat") == chat:
                out.append({"device": device, "tab": tab, "title": p.get("title") or ""})
    return out


def _tell_chats(chats: set) -> None:
    """Rouh's own pages showing these chats are told which browser tabs each is paired with."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(_tell(chats))


async def _tell(chats: set) -> None:
    from . import runtime

    for chat in chats:
        message = {"type": "browser_pairs", "chat": chat, "tabs": pairs_of(chat)}
        for tab in list(runtime.Hub.sockets):
            if tab.session_id == chat and not tab.closed:
                try:
                    await tab.emit(message)
                except Exception:  # noqa: BLE001 - one page never stops the others
                    pass


def _slim(message: dict) -> dict:
    out = {k: v for k, v in message.items() if k not in ("attachments", "results", "output", "trace", "usage", "spent")}
    for k in ("input", "summary", "detail", "what"):
        v = out.get(k)
        if v is None or isinstance(v, (int, float, bool)):
            continue
        text = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
        if len(text) > TOOL_MOST:
            out[k] = text[:TOOL_MOST] + "…"
    if isinstance(message.get("attachments"), list):
        out["files"] = len(message["attachments"])
    return out


def forward(message: dict) -> None:
    """One message of a chat, to every panel showing that chat. From the event loop; never raises."""
    if not _watching or not isinstance(message, dict):
        return
    chat = str(message.get("chat") or "")
    if not chat or message.get("type") not in LIVE or message.get("orb_only"):
        return
    devices = [d for d, c in list(_watching.items()) if c == chat]
    if not devices:
        return
    from . import device_socket

    frame = {"type": "chat_live", "chat": chat, "m": _slim(message)}
    for d in devices:
        try:
            if not device_socket.online(d):
                forget(d)
                continue
            device_socket.send_frame(d, frame)
        except Exception:  # noqa: BLE001 - a panel never breaks a turn
            log.debug("a chat message could not reach panel %s", d, exc_info=True)


# --- what the panel asks ------------------------------------------------------------------------


async def _owner_ok(rec: dict) -> bool:
    from . import runtime

    owner = await asyncio.to_thread(runtime.chat_app_hub.owner)
    return (owner is not None and str(owner.user_id) == str(rec["user_id"])
            and str(owner.org_id) == str(rec["org_id"]))


async def _send(rec: dict, frame: dict) -> None:
    from . import device_socket

    await asyncio.to_thread(device_socket.send_frame, rec["id"], frame)


NOT_OWNER = "Chats in the side panel are for the owner of this Rouh. Write in Rouh itself."


def row_of(chat: dict, general: str) -> dict:
    return {"id": chat["id"], "title": chat.get("title") or "New chat",
            "task": str(chat.get("number") or "") if chat.get("number") is not None else "",
            "at": chat.get("updated_at"), "general": chat["id"] == general}


def _general_forks(general: str, most: int = 40) -> list[dict]:
    """General's newest forks, which no list of chats shows (they hang off General), so the ones the panel
    started can be continued from it. From a thread."""
    from . import conversations
    from .models import ChatFork

    ids = list(ChatFork.objects.filter(parent_id=general, cut_at__isnull=True)
               .order_by("-created_at").values_list("chat_id", flat=True)[:most])
    return [c for c in (conversations.chat(i) for i in ids) if c]


def _matches(chat: dict, q: str) -> bool:
    """Whether a chat answers a search: its title, or its task's number or name."""
    words = " ".join([str(chat.get("title") or ""), str(chat.get("number") or ""),
                      str(chat.get("task") or "").replace("-", " ").replace(".", " ")]).lower()
    return all(w in words for w in q.lower().split())


def recent(q: str = "") -> dict:
    """The chats the panel offers, newest first, or those a search finds; never General, which takes nothing
    from the panel (Petar, 10 December 2026). From a thread."""
    from . import runtime

    general = runtime.memory.ensure_general()
    rows = runtime.memory.chats() + _general_forks(general)
    rows.sort(key=lambda r: float(r.get("updated_at") or 0), reverse=True)
    q = " ".join(str(q or "").split())[:120]
    pool = [r for r in rows if _matches(r, q)] if q else rows
    out, seen = [], {general}
    for c in pool:
        if c["id"] in seen:
            continue
        seen.add(c["id"])
        out.append(row_of(c, general))
        if len(out) >= (SEARCHED if q else RECENT):
            break
    return {"type": "chats", "chats": out, "general": general, "q": q}


def _line(row: dict) -> dict | None:
    """One row of the history, as the panel draws it: who, the words, and its tool lines."""
    role = row.get("role")
    if role not in ("user", "assistant"):
        return None
    text = str(row.get("text") or "")
    out = {"id": row.get("id"), "role": role, "text": text[:20000], "ts": row.get("ts")}
    if row.get("notice") or row.get("note"):
        out["note"] = True
    if row.get("attachments"):
        out["files"] = len(row["attachments"])
    if isinstance(row.get("parts"), list):
        # An answer as the page drew it live: its words and the tool lines between them (`memory._parts`).
        parts = []
        for p in row["parts"][:80]:
            if not isinstance(p, dict):
                continue
            if p.get("text"):
                parts.append({"kind": "text", "text": str(p["text"])[:20000]})
            for c in (p.get("tools") or [])[:40]:
                if isinstance(c, dict):
                    parts.append({"kind": "tool", "name": str(c.get("name") or ""), "done": True,
                                  "ok": c.get("ok") is not False, "summary": str(c.get("summary") or "")[:300],
                                  "detail": str(c.get("input") or "")[:300]})
        if parts:
            out["parts"] = parts
    if not text and not out.get("parts") and not out.get("files"):
        return None
    return out


def snapshot(chat: str) -> dict | None:
    """A chat as a panel opens it, or None when there is no such chat. From a thread."""
    from . import runtime

    general = runtime.memory.ensure_general()
    chat = chat or general
    if not runtime.chat_is_there(chat):
        return None
    row = runtime.memory.chat(chat) or {}
    if row.get("draft"):
        return None
    lines = [x for x in (_line(r) for r in runtime.memory.transcript(chat, HISTORY)) if x]
    turn = runtime.Turns.of(chat)
    running = None
    if turn is not None:
        pic = turn.picture()
        running = {"turn_id": pic.get("turn_id"), "state": pic.get("state"), "said": pic.get("said") or "",
                   "asked": pic.get("asked") or ""}
    asks = []
    try:
        for a in runtime.tools.gate.asks():
            asks.append({"id": a.get("id"), "name": a.get("name"), "question": a.get("question"),
                         "what": a.get("what"), "detail": str(a.get("detail") or "")[:TOOL_MOST]})
    except Exception:  # noqa: BLE001 - the chat still opens
        log.debug("the waiting questions could not be read", exc_info=True)
    return {"type": "chat", "chat": chat, "title": row.get("title") or "New chat",
            "task": str(row.get("number") or "") if row.get("number") is not None else "",
            "general": chat == general, "transcript": lines, "running": running,
            "asks": asks if running else [],
            # Rouh's clock: the panel (0.2.4) places each browser step, which carries the browser's time, in
            # the turn that made it, even when the two clocks differ.
            "now": time.time()}


async def on_chats(rec: dict, frame: dict) -> None:
    if not await _owner_ok(rec):
        await _send(rec, {"type": "chats", "chats": [], "general": "", "why": NOT_OWNER})
        return
    await _send(rec, await asyncio.to_thread(recent, str(frame.get("q") or "")))


async def on_open(rec: dict, frame: dict) -> None:
    if not await _owner_ok(rec):
        await _send(rec, {"type": "chat", "chat": "", "why": NOT_OWNER, "transcript": []})
        return
    asked = str(frame.get("chat") or "")[:2000]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", asked or "x"):
        # A pasted link to a chat: the id in it, and only a chat of this Rouh's, which is the owner's.
        asked = chat_id_in(asked)
        if not asked:
            await _send(rec, {"type": "chat", "chat": "", "gone": True, "transcript": [],
                              "why": "That is not a link to one of your chats in Rouh."})
            return
    general = await asyncio.to_thread(_general)
    if not asked or asked == general:
        await _send(rec, {"type": "chat", "chat": asked, "gone": True, "transcript": [], "why": GENERAL_NOT_HERE})
        return
    snap = await asyncio.to_thread(snapshot, asked)
    if snap is None:
        await _send(rec, {"type": "chat", "chat": asked, "gone": True, "transcript": [],
                          "why": "There is no such chat in your Rouh, or it is not there any more."})
        return
    _watching[rec["id"]] = snap["chat"]
    await _send(rec, snap)


async def on_close(rec: dict, frame: dict) -> None:
    forget(rec["id"])


def _with_tab(words: str, url: str, title: str) -> str:
    if not url:
        return words
    # The panel names the tab by its title and address, not its number: a model that guessed a number
    # got "That tab is closed" (task 220, step 220-07), so it is told where the number is.
    return words + (f"\n\n(Said in the Rouh side panel of my Chrome, about the tab \"{title or url}\" "
                    f"({url}), which is now in Rouh's tab group: use your_browser on it. Its tab id is "
                    f"the one at that address in your_browser's tabs; never guess a tab id.)")


def _tab_line(t: object) -> str:
    if not isinstance(t, dict):
        return ""
    url = str(t.get("url") or "")[:1000]
    title = " ".join(str(t.get("title") or "").split())[:160]
    if not url and not title:
        return ""
    tab = t.get("tab")
    num = f", tab {int(tab)}" if isinstance(tab, int) or str(tab or "").isdigit() else ""
    return f"\"{title or url}\" ({url or 'no address yet'}{num})"


def _with_tabs(words: str, tabs: dict) -> str:
    """The extension's tab context (0.2.1, Petar 8 December 2026: "yes, lets copy claude's way"): only
    the title and address of the tab in front and of the tabs in the window's Rouh group. Being in the
    group is the permission; Rouh reads a page only with your_browser, when the request needs it."""
    active = tabs.get("active") if isinstance(tabs.get("active"), dict) else None
    group = [g for g in (tabs.get("group") or []) if isinstance(g, dict)][:40]
    lines = []
    front = _tab_line(active)
    if front:
        lines.append(f"The tab in front: {front}, " + ("in Rouh's tab group." if active.get("in_group")
                     else "NOT in Rouh's tab group, so you may not read or use it; ask me to press Add this tab."))
    if group:
        lines.append("Tabs in Rouh's tab group, which you may read and act on with your_browser:")
        lines += ["- " + _tab_line(g) for g in group if _tab_line(g)]
    else:
        lines.append("No tab is in Rouh's tab group in that window.")
    return words + ("\n\n(Said in the Rouh side panel of my Chrome. " + " ".join(lines[:1]) + ("\n" if len(lines) > 1 else "")
                    + "\n".join(lines[1:]) + "\nRead a page only if my request needs it. Work in the tab I handed you, the "
                    "one in Rouh's group: to go to another address, your_browser open loads it in that same tab. "
                    "Take a tab's id from the tab numbers here or your_browser's tabs; never guess a tab id. Never use "
                    "a tab outside Rouh's tab group.)")


#: The first extension version whose side panel draws Rouh's Markdown (bold, lists, tables) as formatted text
#: (task 219, step 219-15). Older panels show the raw characters (Petar, 11 December 2026: "The text is raw Md
#: with ** rather than rendered"), so a message from one of them asks for an answer in plain words.
FORMATS_FROM = (0, 2, 5)


def plain_for_old_panel(content: str, rec: dict) -> str:
    """The person's words from a panel, with a line asking for a plain-text answer when that panel's
    extension is older than `FORMATS_FROM`. The line goes inside the tab note, which the panel hides."""
    from .your_browser import _version

    got = _version(rec.get("app_version"))
    if got and got >= FORMATS_FROM:
        return content
    note = ("This side panel shows your answer as plain text, so write it without Markdown: no ** or __, no # "
            "headings, no tables, no backticks; a list is lines starting with a dash.")
    if content.endswith(")") and "(Said in the Rouh side panel of my Chrome" in content:
        return content[:-1] + " " + note + ")"
    return content + "\n\n(Said in the Rouh side panel of my Chrome. " + note + ")"


def _general() -> str:
    from . import runtime

    return runtime.memory.ensure_general()


def fork_of_general() -> str:
    """A new fork off General, as a panel's own chat: never a turn in General itself. From a thread.

    General with nothing in it yet has nothing to carry, and a fork of nothing is a new chat (`forks.make`)."""
    from . import forks, runtime

    general = runtime.memory.ensure_general()
    return forks.make(general) or runtime.memory.new_chat()


def _sessions() -> dict:
    from .models import AppState

    raw = AppState.objects.filter(key=SESSION_KEY).values_list("value", flat=True).first() or ""
    try:
        got = json.loads(raw) if raw else {}
    except ValueError:
        got = {}
    return got if isinstance(got, dict) else {}


def _keep_sessions(all_: dict) -> None:
    from .models import AppState

    AppState.objects.bulk_create([AppState(key=SESSION_KEY, value=json.dumps(all_))], update_conflicts=True,
                                 unique_fields=["key"], update_fields=["value"])


def session_chat(device_id: str, now: float | None = None) -> tuple[str, bool]:
    """The chat an old panel (0.1.x, which knows no chats) writes in, and whether it was made now: its
    session's fork off General while that is still there and the panel was not quiet for `SESSION_QUIET`,
    else a new fork off General. From a thread."""
    from . import runtime

    now = time.time() if now is None else now
    all_ = _sessions()
    had = all_.get(device_id) if isinstance(all_.get(device_id), dict) else None
    general = runtime.memory.ensure_general()
    if (had and had.get("chat") and had["chat"] != general and now - float(had.get("at") or 0) < SESSION_QUIET
            and runtime.chat_is_there(had["chat"])):
        chat, made = had["chat"], False
    else:
        chat, made = fork_of_general(), True
    all_ = {k: v for k, v in all_.items() if isinstance(v, dict) and now - float(v.get("at") or 0) < 30 * 86400}
    all_[device_id] = {"chat": chat, "at": now}
    _keep_sessions(all_)
    return chat, made


async def _made(rec: dict, chat: str) -> None:
    """A fork off General was made for a panel: on every screen's list of chats, and counted as a fork."""
    from . import events, runtime
    from .tenancy import Identity

    events.emit("chat.forked", who=Identity(user_id=rec["user_id"], org_id=rec["org_id"]), actor="person",
                source="browser", chat_id=chat, object_type="chat", object_id=chat,
                props={"from_chat": await asyncio.to_thread(_general), "way": "side_panel"})
    await runtime.announce_chats()


async def ask_in(rec: dict, chat: str, words: str, content: str):
    """The person's words from the panel as a turn of `chat` (never General), on every screen showing it.
    Returns the turn that answers it: a new one, or the one already running there that took the words."""
    from . import events, runtime, thoughts
    from .tenancy import SPEAKER, Identity

    if chat == await asyncio.to_thread(_general):
        raise ValueError("a side-panel message aimed at General")
    who = Identity(user_id=rec["user_id"], org_id=rec["org_id"])
    events.emit("chat.message_sent", who=who, actor="person", source="browser", chat_id=chat,
                object_type="chat", object_id=chat, count=len(words),
                props={"files": 0, "voice": False, "messages_n": 1})
    running = runtime.Turns.of(chat)
    steer = "s" + uuid.uuid4().hex[:12] if running is not None else ""
    # On every screen in the chat (Rouh's own pages and this panel), as a message from another device is.
    await runtime.Hub.mirror(None, "user", words, [], chat=chat, steer=steer)
    speaker_was = SPEAKER.set(who)
    how_was = thoughts.HOW.set("typed")
    try:
        await thoughts.keep_prefixed(who, words, chat)
        if running is not None and running.wait_in(content, sid=steer, text=words, files=[], by=None):
            return running
        return await runtime.Turns.start(chat, content, asked_by=None, speak=False, answer_now=True)
    finally:
        thoughts.HOW.reset(how_was)
        SPEAKER.reset(speaker_was)


async def on_say(rec: dict, frame: dict) -> None:
    """What the person typed in the panel, into the chat it is showing; for "" or "new" (Start new
    conversation), a new fork off General, never General itself (Petar, 10 December 2026)."""
    from . import runtime

    ident = str(frame.get("id") or "")[:40]
    words = str(frame.get("words") or "").replace("\r", "").strip()[:8000]
    if not words:
        return
    if not await _owner_ok(rec):
        await _send(rec, {"type": "chat_said", "id": ident, "ok": False, "why": NOT_OWNER})
        return
    asked = str(frame.get("chat") or "")[:200]
    new = asked in ("", "new")
    if new:
        chat = await asyncio.to_thread(fork_of_general)
        await _made(rec, chat)
    elif asked == await asyncio.to_thread(_general):
        await _send(rec, {"type": "chat_said", "id": ident, "ok": False, "chat": asked, "why": GENERAL_REFUSED})
        return
    elif await asyncio.to_thread(runtime.chat_is_there, asked):
        chat = asked
    else:
        await _send(rec, {"type": "chat_said", "id": ident, "ok": False, "chat": asked,
                          "why": "That chat is not there any more. Pick another one."})
        return
    _watching[rec["id"]] = chat
    await _send(rec, {"type": "chat_said", "id": ident, "ok": True, "chat": chat, "new": new})
    url = str(frame.get("url") or "")[:1000]
    title = " ".join(str(frame.get("title") or "").split())[:160]
    tabs = frame.get("tabs")
    content = _with_tabs(words, tabs) if isinstance(tabs, dict) else _with_tab(words, url, title)
    content = plain_for_old_panel(content, rec)
    try:
        await ask_in(rec, chat, words, content)
    except Exception:  # noqa: BLE001 - said on the panel, never silent
        log.exception("a side-panel message could not be answered in chat %s", chat)
        await _send(rec, {"type": "chat_live", "chat": chat, "m": {
            "type": "error", "chat": chat, "fatal": False, "at": time.time(),
            "message": "Something went wrong on Rouh's side while answering that. Ask again, here or in Rouh."}})


async def on_tab_pairs(rec: dict, frame: dict) -> None:
    """The browser's tabs that are paired with a chat, all of them: shown in those chats in Rouh."""
    if not await _owner_ok(rec):
        return
    now: dict[int, dict] = {}
    for p in (frame.get("pairs") or [])[:300]:
        if not isinstance(p, dict) or not isinstance(p.get("tab"), int):
            continue
        chat = str(p.get("chat") or "")[:80]
        if chat:
            now[p["tab"]] = {"chat": chat, "title": " ".join(str(p.get("title") or "").split())[:160]}
    was = _pairs.get(rec["id"], {})
    _pairs[rec["id"]] = now
    changed = {p["chat"] for t, p in now.items() if was.get(t) != p} | {p["chat"] for t, p in was.items()
                                                                        if now.get(t) != p}
    if changed:
        await _tell(changed)


def unpair(user_id: str, org_id: str, device_id: str, tab: int, chat: str) -> bool:
    """Rouh's page unpairs a browser tab from a chat: the extension is told, and the line goes."""
    from . import device_socket, mobile

    try:
        rec = mobile._mine(user_id, org_id, device_id)
    except Exception:  # noqa: BLE001 - not this person's browser
        return False
    tabs = _pairs.get(rec["id"], {})
    if tabs.get(tab, {}).get("chat") != chat:
        return False
    tabs.pop(tab, None)
    device_socket.send_frame(rec["id"], {"type": "tab_unpair", "tab": tab, "chat": chat})
    _tell_chats({chat})
    return True


async def on_permission(rec: dict, frame: dict) -> None:
    """The person answered a tool's question in the panel. Any screen of theirs may: it is one chat."""
    from . import runtime

    if not await _owner_ok(rec):
        return
    ask_id = str(frame.get("id") or "")[:40]
    if not runtime.tools.gate.answer(ask_id, bool(frame.get("allow"))):
        chat = watching(rec["id"])
        await _send(rec, {"type": "chat_live", "chat": chat, "m": {"type": "permission_gone", "id": ask_id,
                                                                    "chat": chat}})


async def on_stop(rec: dict, frame: dict) -> None:
    """Stop, pressed in the panel: the same flag as Rouh's own Stop (`rouh/stopping.py`)."""
    from . import runtime, stopping

    if not await _owner_ok(rec):
        return
    chat = str(frame.get("chat") or "") or watching(rec["id"])
    if not chat or not await asyncio.to_thread(runtime.chat_is_there, chat):
        return
    stopped = stopping.stops.stop(chat)
    message = {"type": "stopped", "turns": stopped, "chat": chat}
    for tab in list(runtime.Hub.sockets):
        if tab.session_id == chat:
            try:
                await tab.emit(message)
            except Exception:  # noqa: BLE001
                pass
    forward(message)


def register() -> None:
    from . import device_socket

    device_socket.on_event("chats", on_chats)
    device_socket.on_event("chat_open", on_open)
    device_socket.on_event("chat_close", on_close)
    device_socket.on_event("chat_say", on_say)
    device_socket.on_event("chat_permission", on_permission)
    device_socket.on_event("chat_stop", on_stop)
    device_socket.on_event("tab_pairs", on_tab_pairs)


__all__ = ["ask_in", "chat_id_in", "fork_of_general", "forward", "pairs_of", "recent", "register", "session_chat",
           "snapshot", "unpair", "watching"]
