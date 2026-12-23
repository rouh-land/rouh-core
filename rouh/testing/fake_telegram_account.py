"""The person's own account at the stand-in Telegram, as Rouh's Telethon asks it.

What `rouh/telegram_account.py` asks under ``/_account/`` instead of Telegram's MTProto:
a login code, signing in, the two-step password, a group made as the person with the bot
its admin, a message posted in it, and logging out. The bot hears of each through the
same updates as everything else (`TelegramState.queue`).
"""
from __future__ import annotations

import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .fake_telegram_state import (BOT, CODE, PASSWORD, PERSON, TelegramState, body_of, bot_hears,
                                  bot_member)

REVOKED = ("Telegram no longer accepts Rouh's session: it was logged out, perhaps from "
           "the list of devices in Telegram's settings. Connect the account again in "
           "Rouh's Settings.")


def account_refused(words: str) -> JSONResponse:
    return JSONResponse({"error": words})


def add_account_routes(app: FastAPI, telegram: TelegramState) -> None:
    """The person's own account, from its login code to logging out."""
    state = telegram.state
    shown = telegram.shown
    groups = telegram.groups
    next_group = telegram.next_group
    sessions = telegram.sessions
    group_of = telegram.group_of
    chat_object = telegram.chat_object
    queue = telegram.queue
    write = telegram.write

    @app.post("/_account/send_code")
    async def account_send_code(request: Request):
        body = await body_of(request)
        write("account-send_code", {"api_id": body.get("api_id"), "phone": body.get("phone")})
        if int(body.get("api_id") or 0) <= 0 or len(str(body.get("api_hash") or "")) < 16:
            return account_refused("Telegram does not know that API id and hash. Copy them "
                                   "again from my.telegram.org, under API development tools.")
        phone = str(body.get("phone") or "")
        if len(phone) < 8:
            return account_refused("Telegram says that phone number is not valid. Write it "
                                   "with the country code.")
        n = len(sessions) + 1
        session = f"pending-{n}"
        sessions[session] = {"phone": phone, "authorized": False, "hash": f"hash-{n}",
                             "password": phone.endswith("99")}
        return JSONResponse({"session": session, "phone_code_hash": f"hash-{n}"})

    @app.post("/_account/sign_in")
    async def account_sign_in(request: Request):
        body = await body_of(request)
        write("account-sign_in", {"phone": body.get("phone")})
        held = sessions.get(str(body.get("session") or ""))
        if held is None or body.get("phone_code_hash") != held["hash"]:
            return account_refused("That code has expired. Start again for a new one.")
        if str(body.get("code") or "") != CODE:
            return account_refused("That code is not right. Check it in Telegram and type "
                                   "it again.")
        if held["password"]:
            return JSONResponse({"password_needed": True, "session": body["session"]})
        held["authorized"] = True
        return JSONResponse({"session": body["session"], "name": "Alex Morgan"})

    @app.post("/_account/password")
    async def account_password(request: Request):
        body = await body_of(request)
        write("account-password", {})
        held = sessions.get(str(body.get("session") or ""))
        if held is None:
            return account_refused("That code has expired. Start again for a new one.")
        if str(body.get("password") or "") != PASSWORD:
            return account_refused("That is not your Telegram password.")
        held["authorized"] = True
        return JSONResponse({"session": body["session"], "name": "Alex Morgan"})

    def signed_in(body: dict) -> dict | None:
        held = sessions.get(str(body.get("session") or ""))
        return held if held is not None and held["authorized"] else None

    @app.post("/_account/create_group")
    async def account_create_group(request: Request):
        """A basic group made as the person, with the bot in it."""
        body = await body_of(request)
        write("account-create_group", {"title": body.get("title"), "users": body.get("users")})
        if signed_in(body) is None:
            return account_refused(REVOKED)
        if [u for u in body.get("users") or [] if u != BOT["username"]]:
            return account_refused("Telegram said no (UsernameNotOccupiedError).")
        next_group["n"] += 1
        chat_id = -4000000000 - next_group["n"]
        found = {"id": chat_id, "title": str(body.get("title") or ""), "type": "group",
                 "is_forum": False, "bot_status": "member", "can_manage_topics": False,
                 "topics": {}}
        groups[chat_id] = found
        state["message"] += 1
        shown.append({"message_id": state["message"], "date": int(time.time()),
                      "chat": chat_object(chat_id),
                      "from": {"id": PERSON, "is_bot": False, "first_name": "Alex"},
                      "group_chat_created": True})
        queue({"my_chat_member": {
            "chat": chat_object(chat_id), "date": int(time.time()),
            "from": {"id": PERSON, "is_bot": False, "first_name": "Alex"},
            "old_chat_member": {"user": BOT, "status": "left"},
            "new_chat_member": {"user": BOT, "status": "member"}}})
        return JSONResponse({"chat_id": chat_id})

    @app.post("/_account/make_admin")
    async def account_make_admin(request: Request):
        body = await body_of(request)
        write("account-make_admin", {"chat_id": body.get("chat_id"), "user": body.get("user")})
        if signed_in(body) is None:
            return account_refused(REVOKED)
        found = group_of(body.get("chat_id"))
        if found is None:
            return account_refused("Telegram said no (ChatIdInvalidError).")
        was = bot_member(found)
        found["bot_status"] = "administrator"
        queue({"my_chat_member": {
            "chat": chat_object(found["id"]), "date": int(time.time()),
            "from": {"id": PERSON, "is_bot": False, "first_name": "Alex"},
            "old_chat_member": was, "new_chat_member": bot_member(found)}})
        return JSONResponse({"ok": True})

    @app.post("/_account/send")
    async def account_send(request: Request):
        """A message posted in a group as the person, with their own account."""
        body = await body_of(request)
        write("account-send", {"chat_id": body.get("chat_id"), "text": body.get("text")})
        if signed_in(body) is None:
            return account_refused(REVOKED)
        found = group_of(body.get("chat_id"))
        if found is None:
            return account_refused("Telegram said no (ChatIdInvalidError).")
        state["message"] += 1
        message = {"message_id": state["message"], "date": int(time.time()),
                   "chat": chat_object(found["id"]),
                   "from": {"id": PERSON, "is_bot": False, "first_name": "Alex",
                            "username": "alex"},
                   "text": str(body.get("text") or "")}
        shown.append(message)
        if bot_hears(found, message):
            queue({"message": message})
        return JSONResponse({"ok": True, "message_id": message["message_id"]})

    @app.post("/_account/log_out")
    async def account_log_out(request: Request):
        body = await body_of(request)
        write("account-log_out", {})
        sessions.pop(str(body.get("session") or ""), None)
        return JSONResponse({"ok": True})
