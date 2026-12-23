"""The Bot API of the stand-in Telegram: what Rouh's bot asks, answered as Telegram does.

Three families of routes, which `fake_telegram.build_app` adds in the order they were
always in: messages and topics; chats, menus, buttons and reactions; and what the bot
reads, which is the long poll and the files.
"""
from __future__ import annotations

import asyncio
import json
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from .fake_telegram_state import (BOT, LIMIT, UNKNOWN_CHAT, WRONG_TOKEN, TelegramState, bot_member,
                                  body_of, refused, scope_key)


def _units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def add_message_routes(app: FastAPI, telegram: TelegramState) -> None:
    """Sending a message, opening a topic, the bot itself, and a link into a group."""
    state = telegram.state
    shown = telegram.shown
    group_of = telegram.group_of
    chat_object = telegram.chat_object
    shown_message = telegram.shown_message
    write = telegram.write

    @app.post("/bot{token}/sendMessage")
    async def send_message(token: str, request: Request):
        body = await body_of(request)
        write("sendMessage", {"token": token, "body": body})
        text = str(body.get("text") or "")
        # A chat id nobody has ever written to is the one refusal worth
        # standing in for, because it is what a wrong chat id really gives:
        # a 400 with words in it, not a connection that fails.
        if str(body.get("chat_id") or "") == str(UNKNOWN_CHAT):
            return refused(400, "Bad Request: chat not found")
        if not text.strip():
            return refused(400, "Bad Request: message text is empty")
        if _units(text) > LIMIT:
            return refused(400, "Bad Request: message is too long")
        markup = body.get("reply_markup")
        if isinstance(markup, str):
            try:
                markup = json.loads(markup)
            except ValueError:
                markup = None
        buttons = (markup or {}).get("inline_keyboard") if isinstance(markup, dict) else None
        for row in buttons or []:
            for button in row:
                if len(str(button.get("callback_data") or "").encode()) > 64:
                    return refused(400, "Bad Request: BUTTON_DATA_INVALID")
        replying = (body.get("reply_parameters") or {}).get("message_id") \
            if isinstance(body.get("reply_parameters"), dict) else None
        found = group_of(body.get("chat_id"))
        thread = body.get("message_thread_id")
        if found is not None:
            if found["bot_status"] not in ("member", "administrator"):
                return refused(403, "Forbidden: bot is not a member of the supergroup chat")
            if thread and int(thread) not in found["topics"]:
                return refused(400, "Bad Request: message thread not found")
        elif thread:
            return refused(400, "Bad Request: message thread not found")
        state["message"] += 1
        sent = {
            "message_id": state["message"], "date": int(time.time()),
            "chat": chat_object(body.get("chat_id")),
            "from": {"id": 1, "is_bot": True, "first_name": "Rouh"},
            "text": text,
        }
        if thread:
            sent["message_thread_id"] = int(thread)
            sent["is_topic_message"] = True
            if replying is None:
                replying = int(thread)
        if buttons:
            sent["reply_markup"] = {"inline_keyboard": buttons}
        quoted = shown_message(replying)
        if quoted is not None:
            sent["reply_to_message"] = {k: v for k, v in quoted.items()
                                        if k != "reply_to_message"}
        shown.append(dict(sent))
        return JSONResponse({"ok": True, "result": sent})

    @app.post("/bot{token}/createForumTopic")
    async def create_forum_topic(token: str, request: Request):
        body = await body_of(request)
        write("createForumTopic", {"token": token, "body": body})
        found = group_of(body.get("chat_id"))
        name = str(body.get("name") or "")
        if found is None:
            return refused(400, "Bad Request: chat not found")
        if not found["is_forum"]:
            return refused(400, "Bad Request: the chat is not a forum")
        if found["bot_status"] != "administrator" or not found["can_manage_topics"]:
            return refused(400, "Bad Request: not enough rights to create a topic")
        if not 1 <= len(name) <= 128:
            return refused(400, "Bad Request: TOPIC_TITLE_EMPTY" if not name
                           else "Bad Request: topic name is too long")
        state["message"] += 1
        thread = state["message"]
        found["topics"][thread] = name
        shown.append({"message_id": thread, "date": int(time.time()),
                      "chat": chat_object(found["id"]),
                      "from": {"id": 1, "is_bot": True, "first_name": "Rouh"},
                      "message_thread_id": thread, "is_topic_message": True,
                      "forum_topic_created": {"name": name, "icon_color": 7322096}})
        return JSONResponse({"ok": True, "result": {"message_thread_id": thread, "name": name,
                                                    "icon_color": 7322096}})

    @app.post("/bot{token}/getMe")
    async def get_me(token: str):
        if token.partition(":")[2].startswith(WRONG_TOKEN):
            return refused(401, "Unauthorized")
        return JSONResponse({"ok": True, "result": BOT})

    @app.post("/bot{token}/createChatInviteLink")
    async def create_chat_invite_link(token: str, request: Request):
        body = await body_of(request)
        write("createChatInviteLink", {"token": token, "body": body})
        found = group_of(body.get("chat_id"))
        if found is None:
            return refused(400, "Bad Request: chat not found")
        if found["bot_status"] != "administrator":
            return refused(400, "Bad Request: not enough rights to manage chat invite link")
        return JSONResponse({"ok": True, "result": {
            "invite_link": f"https://t.me/+standin{abs(found['id'])}", "name": body.get("name"),
            "creator": BOT, "creates_join_request": False, "is_primary": False,
            "is_revoked": False}})


def add_chat_routes(app: FastAPI, telegram: TelegramState) -> None:
    """A chat and who is in it, the menus of commands, the buttons, and a reaction."""
    counter = telegram.counter
    toasts = telegram.toasts
    menus = telegram.menus
    group_of = telegram.group_of
    chat_object = telegram.chat_object
    shown_message = telegram.shown_message
    write = telegram.write

    @app.post("/bot{token}/getChat")
    async def get_chat(token: str, request: Request):
        body = await body_of(request)
        write("getChat", {"token": token, "body": body})
        found = group_of(body.get("chat_id"))
        if found is None and str(body.get("chat_id")).lstrip("-").isdigit() \
                and int(body["chat_id"]) < 0:
            return refused(400, "Bad Request: chat not found")
        return JSONResponse({"ok": True, "result": chat_object(body.get("chat_id"))})

    @app.post("/bot{token}/getChatMember")
    async def get_chat_member(token: str, request: Request):
        body = await body_of(request)
        write("getChatMember", {"token": token, "body": body})
        found = group_of(body.get("chat_id"))
        if found is None:
            return refused(400, "Bad Request: chat not found")
        if str(body.get("user_id")) == token.split(":")[0]:
            return JSONResponse({"ok": True, "result": bot_member(found, token)})
        return JSONResponse({"ok": True, "result": {
            "user": {"id": int(body.get("user_id") or 0), "is_bot": False, "first_name": "Alex"},
            "status": "creator"}})

    @app.post("/bot{token}/setMyCommands")
    async def set_my_commands(token: str, request: Request):
        body = await body_of(request)
        write("setMyCommands", {"token": token, "body": body})
        commands = body.get("commands") or []
        if isinstance(commands, str):
            commands = json.loads(commands)
        for one in commands:
            name = str(one.get("command") or "")
            if not name or len(name) > 32 or not all(c.islower() or c.isdigit() or c == "_"
                                                     for c in name):
                return refused(400, "Bad Request: BOT_COMMAND_INVALID")
            if not 1 <= len(str(one.get("description") or "")) <= 256:
                return refused(400, "Bad Request: BOT_COMMAND_DESCRIPTION_INVALID")
        menus[scope_key(body.get("scope"))] = commands
        return JSONResponse({"ok": True, "result": True})

    @app.post("/bot{token}/getMyCommands")
    async def get_my_commands(token: str, request: Request):
        body = await body_of(request)
        return JSONResponse({"ok": True, "result": menus.get(scope_key(body.get("scope")), [])})

    @app.post("/bot{token}/answerCallbackQuery")
    async def answer_callback_query(token: str, request: Request):
        body = await body_of(request)
        write("answerCallbackQuery", {"token": token, "body": body})
        if body.get("text"):
            toasts.append({"text": str(body["text"]), "at": time.time()})
        return JSONResponse({"ok": True, "result": True})

    @app.post("/bot{token}/editMessageReplyMarkup")
    async def edit_message_reply_markup(token: str, request: Request):
        body = await body_of(request)
        write("editMessageReplyMarkup", {"token": token, "body": body})
        found = shown_message(body.get("message_id"))
        if found is None or not found["from"].get("is_bot"):
            return refused(400, "Bad Request: message to edit not found")
        markup = body.get("reply_markup") or {}
        if isinstance(markup, str):
            markup = json.loads(markup or "{}")
        buttons = markup.get("inline_keyboard") or []
        if (found.get("reply_markup") or {}).get("inline_keyboard", []) == buttons:
            return refused(400, "Bad Request: message is not modified")
        if buttons:
            found["reply_markup"] = {"inline_keyboard": buttons}
        else:
            found.pop("reply_markup", None)
        return JSONResponse({"ok": True, "result": found})

    @app.post("/bot{token}/sendChatAction")
    async def send_chat_action(token: str, request: Request):
        body = await body_of(request)
        found = group_of(body.get("chat_id"))
        thread = body.get("message_thread_id")
        if thread and (found is None or int(thread) not in found["topics"]):
            return refused(400, "Bad Request: message thread not found")
        counter["actions"] += 1
        write("sendChatAction", {"token": token, "body": body})
        return JSONResponse({"ok": True, "result": True})

    @app.post("/bot{token}/setMessageReaction")
    async def set_message_reaction(token: str, request: Request):
        """A reaction on a message in the chat, as Got it puts one (`rouh/got_it.py`): shown
        on the message from then on, the bot's own replacing the last."""
        body = await body_of(request)
        found = shown_message(body.get("message_id"))
        if found is None or str(found["chat"].get("id")) != str(body.get("chat_id")):
            return refused(400, "Bad Request: message to react not found")
        reaction = body.get("reaction") or []
        if isinstance(reaction, str):
            reaction = json.loads(reaction or "[]")
        found["reactions"] = [r.get("emoji") for r in reaction if isinstance(r, dict)]
        write("setMessageReaction", {"token": token, "body": body})
        return JSONResponse({"ok": True, "result": True})


def add_update_routes(app: FastAPI, telegram: TelegramState) -> None:
    """What the bot reads: its updates, held open as a long poll, and the files in them."""
    counter = telegram.counter
    state = telegram.state
    held = telegram.held
    arrived = telegram.arrived
    files = telegram.files

    def waiting(offset) -> list[dict]:
        if offset is not None:
            try:
                offset = int(offset)
            except (TypeError, ValueError):
                offset = None
        if offset is not None:
            # Asking from here confirms everything before it, for good.
            state["confirmed_below"] = max(state["confirmed_below"], offset)
        floor = state["confirmed_below"]
        return [u for u in held if u["update_id"] >= floor]

    @app.get("/bot{token}/getUpdates")
    @app.post("/bot{token}/getUpdates")
    async def get_updates(token: str, request: Request):
        """A long poll: held open until something arrives or `timeout` runs out."""
        body = dict(request.query_params)
        if request.method == "POST":
            body.update(await body_of(request))
        counter["read"] += 1
        state["offsets"] = (state["offsets"] + [body.get("offset")])[-50:]
        if state["conflict"]:
            return refused(409, "Conflict: terminated by other getUpdates request; make "
                                "sure that only one bot instance is running")
        try:
            wait = min(float(body.get("timeout") or 0), 50.0)
        except (TypeError, ValueError):
            wait = 0.0
        got = waiting(body.get("offset"))
        end = time.monotonic() + wait
        while not got and time.monotonic() < end:
            arrived.clear()
            with _quietly():
                await asyncio.wait_for(arrived.wait(), timeout=max(0.05, end - time.monotonic()))
            got = waiting(body.get("offset"))
        return JSONResponse({"ok": True, "result": got[:100]})

    @app.post("/bot{token}/getFile")
    async def get_file(token: str, request: Request):
        body = await body_of(request)
        found = files.get(str(body.get("file_id") or ""))
        if found is None:
            return refused(400, "Bad Request: invalid file_id")
        return JSONResponse({"ok": True, "result": {
            "file_id": found["id"], "file_unique_id": found["id"] + "u",
            "file_size": len(found["data"]), "file_path": found["path"]}})

    @app.get("/file/bot{token}/{path:path}")
    async def file_itself(token: str, path: str):
        for found in files.values():
            if found["path"] == path:
                return Response(found["data"], media_type="application/octet-stream")
        return Response(b"not found", status_code=404)


class _quietly:
    """A wait that ran out is not an error here."""

    def __enter__(self):
        return self

    def __exit__(self, kind, exc, tb):
        return kind is asyncio.TimeoutError or kind is TimeoutError
