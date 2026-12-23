"""The phone in front of the stand-in Telegram: what a person does on it, and its page.

`add_person_routes` is a test's hands: writing to the bot, pressing a button, making a
group and changing it. `add_phone_routes` is what the phone shows and what a test reads or
turns: the chats, the menu, :data:`PHONE` (the page itself), and the updates still held.
"""
from __future__ import annotations

import base64
import os
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from .fake_telegram_state import (PERSON, TelegramState, body_of, bot_hears, bot_member,
                                  scope_key)


def add_person_routes(app: FastAPI, telegram: TelegramState) -> None:
    """What a test does as the person: a message, a press, a group made and changed."""
    state = telegram.state
    held = telegram.held
    arrived = telegram.arrived
    files = telegram.files
    shown = telegram.shown
    groups = telegram.groups
    next_group = telegram.next_group
    group_of = telegram.group_of
    chat_object = telegram.chat_object
    shown_message = telegram.shown_message
    queue = telegram.queue

    def keep(spec: dict, kind: str, default_name: str) -> dict:
        """A file a test sends, from a path on disk or from base64."""
        if spec.get("path"):
            with open(spec["path"], "rb") as fh:
                data = fh.read()
            name = spec.get("name") or os.path.basename(spec["path"])
        else:
            data = base64.b64decode(spec.get("b64") or "")
            name = spec.get("name") or default_name
        file_id = f"file-{len(files) + 1}"
        files[file_id] = {"id": file_id, "data": data,
                          "path": f"{kind}/{file_id}-{name}"}
        return {"file_id": file_id, "file_unique_id": file_id + "u", "file_size": len(data),
                "name": name}

    @app.post("/_send")
    async def a_person_writes(request: Request):
        """A message to the bot, as somebody on a phone would send it."""
        spec = await body_of(request)
        chat = int(spec.get("chat_id") or 0)
        found = group_of(chat)
        person = int(spec.get("from_id") or (PERSON if found is not None else chat))
        state["message"] += 1
        message: dict = {
            "message_id": state["message"],
            "date": int(spec.get("date") or time.time()),
            "chat": (chat_object(chat) if found is not None else
                     {"id": chat, "type": spec.get("chat_type") or "private",
                      "first_name": "Alex"}),
            "from": {"id": person, "is_bot": bool(spec.get("is_bot")),
                     "first_name": spec.get("first_name") or "Alex",
                     "username": spec.get("username") or "alex"},
        }
        thread = int(spec.get("thread") or 0)
        if thread:
            if found is None or thread not in found["topics"]:
                return JSONResponse({"ok": False, "why": "no such topic"}, status_code=404)
            message["message_thread_id"] = thread
            message["is_topic_message"] = True
            # Every message in a topic is a reply to the one that opened it,
            # unless it is a reply to something else, as on Telegram.
            opened = shown_message(thread)
            if opened is not None:
                message["reply_to_message"] = {k: v for k, v in opened.items()
                                               if k != "reply_to_message"}
        if spec.get("text"):
            message["text"] = str(spec["text"])
        if spec.get("caption"):
            message["caption"] = str(spec["caption"])
        if spec.get("media_group_id"):
            message["media_group_id"] = str(spec["media_group_id"])
        if spec.get("reply_to"):
            message["reply_to_message"] = {
                "message_id": 1, "date": int(time.time()) - 60,
                "chat": message["chat"], "from": {"id": 1, "is_bot": True, "first_name": "Rouh"},
                "text": str(spec["reply_to"])}
        quoted = shown_message(spec.get("reply_to_message_id"))
        if quoted is not None:
            message["reply_to_message"] = {k: v for k, v in quoted.items()
                                           if k != "reply_to_message"}
        if isinstance(spec.get("photo"), dict):
            got = keep(spec["photo"], "photos", "photo.jpg")
            message["photo"] = [
                {"file_id": got["file_id"], "file_unique_id": got["file_unique_id"] + "s",
                 "file_size": max(1, got["file_size"] // 10), "width": 90, "height": 90},
                {"file_id": got["file_id"], "file_unique_id": got["file_unique_id"],
                 "file_size": got["file_size"], "width": 1280, "height": 960}]
        if isinstance(spec.get("document"), dict):
            got = keep(spec["document"], "documents", "file.bin")
            message["document"] = {"file_id": got["file_id"],
                                   "file_unique_id": got["file_unique_id"],
                                   "file_name": got["name"],
                                   "mime_type": spec["document"].get("mime") or "",
                                   "file_size": got["file_size"]}
        if isinstance(spec.get("voice"), dict):
            voice = dict(spec["voice"])
            if not voice.get("path") and not voice.get("b64"):
                # An Ogg page header and some bytes: nothing reads the audio,
                # and the stand-in voice hears whatever its script says.
                voice["b64"] = base64.b64encode(b"OggS" + bytes(2000)).decode()
            got = keep(voice, "voice", "voice.oga")
            message["voice"] = {"file_id": got["file_id"], "file_unique_id": got["file_unique_id"],
                                "duration": int(voice.get("seconds") or 3),
                                "mime_type": "audio/ogg", "file_size": got["file_size"]}
        if spec.get("sticker"):
            message["sticker"] = {"file_id": "sticker-1", "emoji": "👍", "width": 512,
                                  "height": 512, "is_animated": False, "type": "regular"}
        shown.append(message)
        if found is not None and not bot_hears(found, message):
            # Written in the group, and never given to the bot.
            return JSONResponse({"update_id": None, "message_id": message["message_id"]})
        update = {"update_id": state["next"], "message": message}
        state["next"] += 1
        held.append(update)
        arrived.set()
        return JSONResponse({"update_id": update["update_id"],
                             "message_id": message["message_id"]})

    @app.post("/_press")
    async def a_person_presses(request: Request):
        """A finger on a button under one of the bot's messages.

        ``{"message_id", "data"}`` at the least; ``from_id`` and ``chat_id``
        say whose finger and whose chat, as in ``/_send``. The data is the
        button's own unless it is given, so a test can also press a button
        that is not there any more, which a phone left open for a day does.
        """
        spec = await body_of(request)
        found = shown_message(spec.get("message_id"))
        if found is None:
            return JSONResponse({"ok": False, "why": "no such message"}, status_code=404)
        data = spec.get("data")
        if data is None:
            wanted = str(spec.get("text") or "")
            for row in (found.get("reply_markup") or {}).get("inline_keyboard") or []:
                for button in row:
                    if not wanted or button.get("text") == wanted:
                        data = button.get("callback_data")
                        break
                if data is not None:
                    break
        if data is None:
            return JSONResponse({"ok": False, "why": "no such button"}, status_code=404)
        chat = int(spec.get("chat_id") or found["chat"]["id"] or 0)
        person = int(spec.get("from_id") or chat)
        on = dict(found, chat={"id": chat, "type": spec.get("chat_type") or "private",
                               "first_name": "Alex"})
        on.pop("reply_to_message", None)
        update = {"update_id": state["next"], "callback_query": {
            "id": f"press-{state['next']}",
            "from": {"id": person, "is_bot": bool(spec.get("is_bot")),
                     "first_name": spec.get("first_name") or "Alex",
                     "username": spec.get("username") or "alex"},
            "message": on, "chat_instance": "4242-rouh", "data": str(data)}}
        state["next"] += 1
        held.append(update)
        arrived.set()
        return JSONResponse({"update_id": update["update_id"], "data": data})

    @app.post("/_group")
    async def a_group_with_the_bot(request: Request):
        """A group made on the phone, with the bot added to it by `from_id`.

        ``{"title", "forum": bool, "admin": bool, "can_manage_topics": bool,
        "from_id"}``. Rouh hears it as Telegram tells a bot: a ``my_chat_member``
        update saying who put it there and as what.
        """
        spec = await body_of(request)
        next_group["n"] += 1
        chat_id = -1001000000000 - next_group["n"]
        admin = bool(spec.get("admin"))
        found = {"id": chat_id, "title": str(spec.get("title") or "Rouh forks"),
                 "type": "supergroup", "is_forum": bool(spec.get("forum")),
                 "bot_status": "administrator" if admin else "member",
                 "can_manage_topics": bool(spec.get("can_manage_topics", admin)),
                 "topics": {}}
        groups[chat_id] = found
        update = queue({"my_chat_member": {
            "chat": chat_object(chat_id), "date": int(time.time()),
            "from": {"id": int(spec.get("from_id") or PERSON), "is_bot": False,
                     "first_name": "Alex"},
            "old_chat_member": {"user": bot_member(found)["user"], "status": "left"},
            "new_chat_member": bot_member(found)}})
        return JSONResponse({"chat_id": chat_id, "update_id": update["update_id"]})

    @app.post("/_group_change")
    async def a_group_changes(request: Request):
        """Topics on or off, the bot made an admin or not, a move to a new id, or
        the bot taken out: ``{"chat_id", "forum"?, "admin"?, "can_manage_topics"?,
        "migrate"?, "left"?, "from_id"?}``."""
        spec = await body_of(request)
        found = group_of(spec.get("chat_id"))
        if found is None:
            return JSONResponse({"ok": False, "why": "no such group"}, status_code=404)
        who = {"id": int(spec.get("from_id") or PERSON), "is_bot": False, "first_name": "Alex"}
        was = bot_member(found)
        if "forum" in spec:
            found["is_forum"] = bool(spec["forum"])
        if spec.get("migrate"):
            # A basic group made a supergroup: a new id, and Telegram says so
            # in the old chat.
            next_group["n"] += 1
            new_id = -1001000000000 - next_group["n"]
            old_id = found["id"]
            state["message"] += 1
            queue({"message": {"message_id": state["message"], "date": int(time.time()),
                               "chat": chat_object(old_id), "from": who,
                               "migrate_to_chat_id": new_id}})
            groups.pop(old_id)
            found["id"] = new_id
            groups[new_id] = found
        if "admin" in spec:
            found["bot_status"] = "administrator" if spec["admin"] else "member"
            found["can_manage_topics"] = bool(spec.get("can_manage_topics", spec["admin"]))
        elif "can_manage_topics" in spec:
            found["can_manage_topics"] = bool(spec["can_manage_topics"])
        if spec.get("left"):
            found["bot_status"] = "left"
        now = bot_member(found)
        if now != was:
            queue({"my_chat_member": {"chat": chat_object(found["id"]),
                                      "date": int(time.time()), "from": who,
                                      "old_chat_member": was, "new_chat_member": now}})
        return JSONResponse({"ok": True, "chat_id": found["id"]})


def add_phone_routes(app: FastAPI, telegram: TelegramState) -> None:
    """What the phone shows, and what a test reads or turns."""
    counter = telegram.counter
    state = telegram.state
    held = telegram.held
    shown = telegram.shown
    toasts = telegram.toasts
    groups = telegram.groups
    menus = telegram.menus
    group_of = telegram.group_of

    @app.get("/_chat")
    async def the_chat(chat: str = ""):
        """The chat as the phone shows it, for the page below and for a test."""
        mine = [m for m in shown if not chat or str(m["chat"].get("id")) == str(chat)]
        return JSONResponse({"messages": mine, "toasts": toasts[-5:]})

    @app.get("/_chats")
    async def the_chats(person: str = str(PERSON)):
        """The phone's list of chats: the private chat, then every group and its topics."""
        out = [{"id": int(person), "title": "Rouh", "type": "private", "topics": []}]
        for found in groups.values():
            if found["bot_status"] == "left":
                continue
            out.append({"id": found["id"], "title": found["title"], "type": found["type"],
                        "is_forum": found["is_forum"],
                        "topics": [{"thread": t, "name": n} for t, n in found["topics"].items()]})
        return JSONResponse({"chats": out})

    @app.get("/_menu")
    async def the_menu(chat: str, person: str = str(PERSON)):
        """The commands the "/" menu of a chat shows a person, found the way the
        apps find them: the narrowest scope that has any."""
        if group_of(chat) is not None:
            tries = [{"type": "chat_member", "chat_id": chat, "user_id": person},
                     {"type": "chat", "chat_id": chat}, {"type": "all_group_chats"},
                     {"type": "default"}]
        else:
            tries = [{"type": "chat", "chat_id": chat}, {"type": "all_private_chats"},
                     {"type": "default"}]
        for scope in tries:
            got = menus.get(scope_key(scope))
            if got:
                return JSONResponse({"commands": got, "scope": scope})
        return JSONResponse({"commands": [], "scope": None})

    @app.get("/_state")
    async def the_state():
        return JSONResponse({"groups": {str(k): v for k, v in groups.items()}, "menus": menus})

    @app.get("/phone")
    async def phone():
        return Response(PHONE, media_type="text/html")

    @app.post("/_forget")
    async def forget():
        """As though Telegram never heard a confirmation: every update is back."""
        state["confirmed_below"] = 0
        return JSONResponse({"ok": True, "held": len(held)})

    @app.post("/_conflict")
    async def conflict(request: Request):
        spec = await body_of(request)
        state["conflict"] = bool(spec.get("on", True))
        return JSONResponse({"ok": True, "conflict": state["conflict"]})

    @app.get("/_updates")
    async def updates():
        return JSONResponse({"held": held, "confirmed_below": state["confirmed_below"]})

    @app.get("/how-it-went")
    async def how_it_went():
        """What a test asks, when it would rather not read the directory."""
        return JSONResponse({"sent": counter["n"], "reads": counter["read"],
                             "actions": counter["actions"], "offsets": state["offsets"],
                             "confirmed_below": state["confirmed_below"],
                             "held": len(held)})


#: The phone, as far as a browser needs one: the chats and the topics in them,
#: every message, the buttons, the "/" menu, and a box.
PHONE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Telegram (stand-in)</title>
<link rel="icon" href="data:,">
<style>
  :root { --bg: #d9e4ec; --me: #e1ffc7; --bot: #ffffff; --ink: #111; --soft: #6b7b88;
          --key: #f4f7fa; --line: #c7d3dc; --side: #ffffff; --pick: #e3edf6; --head: #517da2; }
  * { box-sizing: border-box; }
  body { margin: 0; font: 15px/1.4 system-ui, sans-serif; color: var(--ink);
         background: var(--bg); display: flex; height: 100vh; }
  nav { width: 260px; flex: none; background: var(--side); border-right: 1px solid var(--line);
        overflow-y: auto; }
  nav h2 { font-size: 13px; color: var(--soft); margin: 14px 16px 6px; font-weight: 600; }
  nav button { display: block; width: 100%; text-align: left; border: 0; background: none;
               font: inherit; padding: 9px 16px; cursor: pointer; color: var(--ink); }
  nav button.topic { padding-left: 32px; font-size: 14px; }
  nav button[aria-current="true"] { background: var(--pick); font-weight: 600; }
  main { flex: 1; display: flex; flex-direction: column; min-width: 0; }
  header { background: var(--head); color: #fff; padding: 10px 16px; font-weight: 600; }
  #log { flex: 1; overflow-y: auto; padding: 12px 16px; display: flex;
         flex-direction: column; gap: 8px; }
  .msg { max-width: 85%; padding: 7px 10px; border-radius: 12px; white-space: pre-wrap;
         overflow-wrap: anywhere; box-shadow: 0 1px 1px rgba(0,0,0,.12); }
  .msg.me { align-self: flex-end; background: var(--me); }
  .msg.bot { align-self: flex-start; background: var(--bot); }
  .msg.service { align-self: center; background: rgba(0,0,0,.18); color: #fff;
                 font-size: 13px; box-shadow: none; }
  .quote { border-left: 3px solid var(--head); padding-left: 6px; margin-bottom: 4px;
           color: var(--soft); font-size: 13px; max-height: 3.2em; overflow: hidden; }
  .keys { display: flex; flex-direction: column; gap: 4px; margin-top: 6px; }
  .keys div { display: flex; gap: 4px; }
  .keys button { flex: 1; border: 1px solid var(--line); background: var(--key);
                 border-radius: 8px; padding: 7px; font: inherit; color: #2a6496;
                 cursor: pointer; }
  .reactions { display: inline-block; margin-top: 4px; padding: 1px 7px; border-radius: 10px;
               background: rgba(81,125,162,.15); font-size: 14px; }
  .actions { font-size: 12px; margin-top: 2px; }
  .actions button { border: 0; background: none; padding: 0; font: inherit;
                    color: var(--soft); cursor: pointer; }
  #toast { position: fixed; top: 52px; left: 50%; transform: translateX(-50%);
           background: rgba(0,0,0,.75); color: #fff; padding: 6px 12px; border-radius: 8px;
           display: none; }
  #replying { padding: 4px 16px; background: #eef3f7; color: var(--soft); font-size: 13px;
              display: none; }
  #menu { display: none; background: #fff; border-top: 1px solid var(--line);
          max-height: 260px; overflow-y: auto; }
  #menu button { display: flex; gap: 12px; width: 100%; border: 0; background: none;
                 font: inherit; text-align: left; padding: 8px 16px; cursor: pointer; }
  #menu button:hover { background: var(--pick); }
  #menu b { color: #2a6496; min-width: 80px; }
  #menu span { color: var(--soft); }
  form { display: flex; gap: 8px; padding: 10px 16px; background: #fff; }
  #box { flex: 1; font: inherit; padding: 8px; border: 1px solid var(--line);
         border-radius: 8px; min-width: 0; }
  form button { font: inherit; padding: 8px 14px; border: 0; border-radius: 8px;
                background: var(--head); color: #fff; cursor: pointer; }
  form #menuBtn { background: var(--key); color: #2a6496; border: 1px solid var(--line); }
</style></head>
<body>
<nav aria-label="Chats"></nav>
<main>
<header id="title">Rouh</header>
<div id="log" aria-label="Messages"></div>
<div id="toast" role="status"></div>
<div id="replying"></div>
<div id="menu" role="menu" aria-label="Commands"></div>
<form id="send"><button type="button" id="menuBtn" aria-label="Menu"
 aria-expanded="false">/</button>
<input id="box" aria-label="Message" autocomplete="off" placeholder="Message">
<button type="submit">Send</button></form>
</main>
<script>
const person = Number(new URLSearchParams(location.search).get("chat") || 4242);
let here = {chat: person, thread: 0, title: "Rouh"};
let replyTo = 0, drawn = "", lastToast = 0, listed = "";
async function post(path, body) {
  await fetch(path, {method: "POST", headers: {"content-type": "application/json"},
                     body: JSON.stringify(body)});
  setTimeout(draw, 150);
}
function go(chat, thread, title) {
  here = {chat, thread: thread || 0, title};
  drawn = ""; replyTo = 0;
  document.getElementById("replying").style.display = "none";
  closeMenu(); draw();
}
function inHere(m) {
  if (String(m.chat.id) !== String(here.chat)) return false;
  if (m.chat.type === "private") return true;
  const t = m.is_topic_message ? (m.message_thread_id || 0) : 0;
  return t === here.thread;
}
async function drawChats() {
  const got = await (await fetch("/_chats?person=" + person)).json();
  const key = JSON.stringify(got.chats) + JSON.stringify(here);
  if (key === listed) return;
  listed = key;
  const nav = document.querySelector("nav");
  nav.textContent = "";
  for (const c of got.chats) {
    if (c.is_forum) {
      const h = document.createElement("h2"); h.textContent = c.title; nav.appendChild(h);
    }
    const b = document.createElement("button"); b.type = "button";
    b.textContent = c.type === "private" ? "Rouh" : (c.is_forum ? "General" : c.title);
    b.setAttribute("aria-current", String(String(here.chat) === String(c.id) && !here.thread));
    b.onclick = () => go(c.id, 0, c.type === "private" ? "Rouh"
                         : (c.is_forum ? c.title + " · General" : c.title));
    nav.appendChild(b);
    for (const t of c.topics) {
      const tb = document.createElement("button"); tb.type = "button"; tb.className = "topic";
      tb.textContent = "# " + t.name;
      tb.setAttribute("aria-current", String(String(here.chat) === String(c.id)
                                             && here.thread === t.thread));
      tb.onclick = () => go(c.id, t.thread, c.title + " · " + t.name);
      nav.appendChild(tb);
    }
  }
}
async function draw() {
  drawChats();
  document.getElementById("title").textContent = here.title;
  const got = await (await fetch("/_chat?chat=" + here.chat)).json();
  const mine = got.messages.filter(inHere);
  const key = JSON.stringify(mine);
  if (key !== drawn) {
    drawn = key;
    const log = document.getElementById("log");
    log.textContent = "";
    for (const m of mine) {
      const el = document.createElement("div");
      el.dataset.id = m.message_id;
      if (m.forum_topic_created || m.group_chat_created) {
        el.className = "msg service";
        el.textContent = m.group_chat_created ? "Alex created the group “" + m.chat.title + "”"
                         : "Topic created: " + m.forum_topic_created.name;
        log.appendChild(el);
        continue;
      }
      el.className = "msg " + (m.from && m.from.is_bot ? "bot" : "me");
      const r = m.reply_to_message;
      if (r && !r.forum_topic_created) {
        const q = document.createElement("div");
        q.className = "quote";
        q.textContent = r.text || "";
        el.appendChild(q);
      }
      el.appendChild(document.createTextNode(m.text || m.caption || ""));
      if ((m.reactions || []).length) {
        const re = document.createElement("div");
        re.className = "reactions";
        re.setAttribute("aria-label", "Reactions: " + m.reactions.join(" "));
        // Named beside it too, for a screen with no emoji font (a headless browser's).
        const NAMES = {"👀": "eyes", "👍": "thumbs up"};
        re.textContent = m.reactions.map(e => e + (NAMES[e] ? " " + NAMES[e] : "")).join("  ");
        el.appendChild(re);
      }
      const rows = (m.reply_markup || {}).inline_keyboard || [];
      if (rows.length) {
        const keys = document.createElement("div");
        keys.className = "keys";
        for (const row of rows) {
          const line = document.createElement("div");
          for (const b of row) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.textContent = b.text;
            btn.onclick = () => post("/_press", {chat_id: here.chat, message_id: m.message_id,
                                                 data: b.callback_data});
            line.appendChild(btn);
          }
          keys.appendChild(line);
        }
        el.appendChild(keys);
      }
      if (m.from && m.from.is_bot) {
        const acts = document.createElement("div");
        acts.className = "actions";
        const a = document.createElement("button");
        a.type = "button";
        a.textContent = "Reply";
        a.setAttribute("aria-label", "Reply to: " + (m.text || "").slice(0, 60));
        a.onclick = () => { replyTo = m.message_id; const rp = document.getElementById("replying");
          rp.textContent = "Replying to: " + (m.text || "").slice(0, 80);
          rp.style.display = "block"; document.getElementById("box").focus(); };
        acts.appendChild(a);
        el.appendChild(acts);
      }
      log.appendChild(el);
    }
    log.scrollTop = log.scrollHeight;
  }
  const t = got.toasts[got.toasts.length - 1];
  if (t && t.at > lastToast) {
    lastToast = t.at;
    const el = document.getElementById("toast");
    el.textContent = t.text; el.style.display = "block";
    setTimeout(() => { el.style.display = "none"; }, 2500);
  }
}
function send(text) {
  const body = {chat_id: here.chat, text};
  if (here.thread) body.thread = here.thread;
  if (replyTo) body.reply_to_message_id = replyTo;
  replyTo = 0;
  document.getElementById("replying").style.display = "none";
  post("/_send", body);
}
function closeMenu() {
  document.getElementById("menu").style.display = "none";
  document.getElementById("menuBtn").setAttribute("aria-expanded", "false");
}
document.getElementById("menuBtn").onclick = async () => {
  const menu = document.getElementById("menu");
  if (menu.style.display === "block") { closeMenu(); return; }
  const got = await (await fetch("/_menu?chat=" + here.chat + "&person=" + person)).json();
  menu.textContent = "";
  if (!got.commands.length) {
    const none = document.createElement("div");
    none.style.padding = "8px 16px"; none.style.color = "#6b7b88";
    none.textContent = "This bot has no commands here.";
    menu.appendChild(none);
  }
  for (const c of got.commands) {
    const b = document.createElement("button");
    b.type = "button"; b.setAttribute("role", "menuitem");
    const k = document.createElement("b"); k.textContent = "/" + c.command;
    const d = document.createElement("span"); d.textContent = c.description;
    b.appendChild(k); b.appendChild(d);
    // Pressing a command in the menu sends it, as the apps do.
    b.onclick = () => { closeMenu(); send("/" + c.command); };
    menu.appendChild(b);
  }
  menu.style.display = "block";
  document.getElementById("menuBtn").setAttribute("aria-expanded", "true");
};
document.getElementById("send").onsubmit = (e) => {
  e.preventDefault();
  const box = document.getElementById("box");
  if (!box.value.trim()) return;
  const text = box.value; box.value = "";
  send(text);
};
draw(); setInterval(draw, 700);
</script>
</body></html>
"""
