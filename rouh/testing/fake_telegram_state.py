"""What one stand-in Telegram holds, and the words its routes share.

`fake_telegram.build_app` makes one :class:`TelegramState` for each app and hands it to
every family of routes (`fake_telegram_bot.py`, `fake_telegram_account.py`,
`fake_telegram_phone.py`), so there is one line of updates, one event that wakes a long
poll, and one store of messages, groups, menus, files and sessions, however many files
the routes are written in. Nothing here is shared between two apps.

The routes read the dicts and lists below in place: they are filled and emptied, and
never replaced by another.
"""
from __future__ import annotations

import asyncio
import json
import os
import time

from fastapi import Request
from fastapi.responses import JSONResponse

#: The chat this stand-in refuses: a bot that has never been written to by
#: that person, which is what a chat id copied down wrong really gives.
UNKNOWN_CHAT = 999

#: Telegram's limit on one message, in UTF-16 code units.
LIMIT = 4096

#: The person whose phone this is: who writes in a group, and adds the bot to
#: one, unless a test says somebody else did.
PERSON = 4242

#: The login code Telegram "sends", and the two-step verification password of
#: a phone number that ends in 99.
CODE = "12345"
PASSWORD = "open sesame"

#: A token Telegram does not know: the secret after the colon starts with this. What a token
#: copied wrong really gives is a 401 from every method, getMe first (`rouh/telegram_bot.py`).
WRONG_TOKEN = "AAwrong"

#: The bot, as getMe says it.
BOT = {"id": 123456789, "is_bot": True, "first_name": "Rouh", "username": "rouh_telegram_bot",
       "can_join_groups": True, "can_read_all_group_messages": False}


def scope_key(scope) -> str:
    if isinstance(scope, str):
        try:
            scope = json.loads(scope)
        except ValueError:
            scope = {}
    scope = scope or {"type": "default"}
    return json.dumps({k: str(v) for k, v in sorted(scope.items())})


def bot_member(found: dict, token: str = "") -> dict:
    me = {"id": int(token.split(":")[0]) if token and token.split(":")[0].isdigit()
          else 123456789, "is_bot": True, "first_name": "Rouh"}
    out = {"user": me, "status": found["bot_status"]}
    if found["bot_status"] == "administrator":
        out.update(can_manage_topics=bool(found["can_manage_topics"]),
                   can_delete_messages=True, can_pin_messages=True,
                   can_manage_chat=True, can_invite_users=True)
    return out


def bot_hears(found: dict, message: dict) -> bool:
    """What a bot with privacy mode on is given in a group."""
    if found["bot_status"] == "administrator":
        return True
    if found["bot_status"] != "member":
        return False
    replied = message.get("reply_to_message") or {}
    return (str(message.get("text") or "").startswith("/")
            or bool((replied.get("from") or {}).get("is_bot")))


async def body_of(request: Request) -> dict:
    try:
        got = await request.json()
    except ValueError:
        form = await request.form()
        got = dict(form)
    return got if isinstance(got, dict) else {}


def refused(code: int, words: str, **extra) -> JSONResponse:
    return JSONResponse({"ok": False, "error_code": code, "description": words, **extra},
                        status_code=code)


class TelegramState:
    """Everything one app remembers, from the first message to the last press."""

    def __init__(self, record_dir: str | None, first_update: int) -> None:
        self.record_dir = record_dir
        self.counter = {"n": 0, "read": 0, "actions": 0}
        #: Every update ever written to the bot, oldest first, and the lowest id
        #: not yet confirmed.
        self.held: list[dict] = []
        self.state = {"next": first_update, "confirmed_below": 0, "message": 1, "conflict": False,
                      "offsets": []}
        self.files: dict[str, dict] = {}
        self.arrived = asyncio.Event()
        #: The chat as the phone shows it, oldest first: every message the bot
        #: sent and every one written to it, by id, with the buttons it has now.
        self.shown: list[dict] = []
        #: What the phone showed at the top for a moment after a press.
        self.toasts: list[dict] = []
        #: Every group the bot is in or was in, by id: its title, whether it has
        #: topics, the bot's place in it, and its topics by thread.
        self.groups: dict[int, dict] = {}
        #: The menus set with setMyCommands, by scope.
        self.menus: dict[str, list] = {}
        self.next_group = {"n": 0}
        #: Signed-in and half-signed-in sessions of the person's own account.
        self.sessions: dict[str, dict] = {}

    def group_of(self, chat_id) -> dict | None:
        try:
            return self.groups.get(int(chat_id))
        except (TypeError, ValueError):
            return None

    def chat_object(self, chat_id) -> dict:
        found = self.group_of(chat_id)
        if found is None:
            return {"id": int(chat_id), "type": "private", "first_name": "Alex"}
        out = {"id": found["id"], "type": found["type"], "title": found["title"]}
        if found["is_forum"]:
            out["is_forum"] = True
        return out

    def queue(self, update_body: dict) -> dict:
        update = {"update_id": self.state["next"], **update_body}
        self.state["next"] += 1
        self.held.append(update)
        self.arrived.set()
        return update

    def shown_message(self, message_id) -> dict | None:
        try:
            wanted = int(message_id)
        except (TypeError, ValueError):
            return None
        return next((m for m in self.shown if m["message_id"] == wanted), None)

    def write(self, name: str, body: dict) -> None:
        if not self.record_dir:
            return
        self.counter["n"] += 1
        at = f"{self.counter['n']:04d}-{int(time.time() * 1000)}-{name}.json"
        with open(os.path.join(self.record_dir, at), "w", encoding="utf-8") as fh:
            json.dump(body, fh)
