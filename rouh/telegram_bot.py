"""Rouh's own Telegram bot, set up by its owner on a page, never in a chat or a file by hand.

Petar, 12 November 2026: somebody setting up their new Rouh on a Mac was told by Rouh that the
bot token "has to be typed into the file by you", that its commands "can only read files", and that
they had to open ``stack.env``, add two lines and press Stop and Start. "That shouldn't be the case."

So the owner sets the bot in Anatomy, Connections, Telegram, on the card Rouh's Telegram bot:

- **The token goes one way.** It is typed into a password field on the page and posted once, over
  the page's own connection, to Rouh's core (`rouh/web/service_keys.py`). It is never in a
  conversation, a turn, a model's prompt, a tool result, an event or a log line, and no answer
  ever carries it back: the page is told the bot's @username and the chat, and nothing else.
- **Checked before it is kept.** Telegram is asked who the bot is (``getMe``), so a token copied
  wrong is refused with words, and the bot writes one short message to the chat, so a chat id
  that is wrong, or a bot nobody has pressed Start on, is refused too. A chat id left empty is
  found from the last private message the bot was sent.
- **Kept the way every other key is** (`rouh/service_keys.py`, Petar the same day: "this should be
  done for all such integrations"): sealed in the database, and taken up at once. `telegram.Telegram`
  asks Settings first on every call, so mail alerts and `send_telegram` use it on their next message,
  and the phone's chat (`telegram_chat.PhoneChat`) starts reading within `telegram_chat.IDLE_SECONDS`,
  with no restart. Nothing here gives the worker, a job or the model any way to read or write it.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import time
from pathlib import Path

from . import telegram

log = logging.getLogger("rouh.telegram_bot")

#: A bot token as BotFather gives it: the bot's id, a colon, and its secret.
TOKEN = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{30,64}$")
#: A chat id: the private chat's is the person's own id; a group's is negative.
CHAT = re.compile(r"^-?\d{1,20}$")
#: The message the bot writes to prove it can reach the chat.
HELLO = "Rouh is connected to this chat. Write here any time and Rouh answers."


class Refused(ValueError):
    """What was typed cannot be the bot, in words the page shows under the form."""


class _Candidate(telegram.Telegram):
    """The bot as typed, asked before anything is kept: never written anywhere, never logged."""

    def __init__(self, token: str, chat, api_base: str | None) -> None:
        super().__init__(os.devnull, api_base=api_base, timeout=10.0)
        self._pair = (token, chat)

    def _settings(self):
        return self._pair


def _clean(text) -> str:
    return re.sub(r"\s+", "", str(text or ""))


async def _find_chat(cand: _Candidate) -> str:
    """The private chat that last wrote to the bot, read without confirming anything."""
    try:
        got = await cand._call("getUpdates", {"timeout": 0, "limit": 100}, timeout=10.0)
    except telegram.Refused:
        raise Refused("Rouh could not look for your chat, because this bot is already being read. "
                      "Type the chat id instead.") from None
    for update in reversed(got if isinstance(got, list) else []):
        message = update.get("message") or update.get("edited_message") or {}
        chat = message.get("chat") or {}
        if chat.get("type") == "private" and chat.get("id") is not None:
            return str(chat["id"])
    raise Refused("Rouh could not find your chat yet. Open your bot in Telegram, press Start or "
                  "send it any message, then press Save again. Or type the chat id.")


async def check(token: str, chat, api_base: str | None) -> tuple[str, str]:
    """Ask Telegram whether this token is a bot that can write to this chat: its @username and the chat."""
    token = _clean(token)
    chat = _clean(chat)
    if not token:
        raise Refused("Paste the bot's token, from BotFather.")
    if not TOKEN.match(token):
        raise Refused("That does not look like a bot token. BotFather gives one like "
                      "123456789:AAH... - copy all of it, the numbers, the colon and the rest.")
    if chat and not CHAT.match(chat):
        raise Refused("A chat id is only digits, with a minus in front for a group.")
    cand = _Candidate(token, chat or "0", api_base)
    try:
        me = await cand._call(telegram.ME, {}, timeout=10.0)
    except telegram.Refused:
        raise Refused("Telegram did not accept that token. Copy it again from BotFather "
                      "(/mybots, your bot, API Token).") from None
    except telegram.Unreachable:
        raise Refused("Telegram could not be reached from this Rouh. Try again in a moment.") from None
    if not chat:
        chat = await _find_chat(cand)
        cand._pair = (token, chat)
    try:
        await cand._call("sendMessage", {"chat_id": int(chat), "text": HELLO}, timeout=10.0)
    except telegram.Refused:
        raise Refused(f"The bot could not write to chat {chat}. Open your bot in Telegram and press "
                      "Start, check the chat id, then press Save again.") from None
    except telegram.Unreachable:
        raise Refused("Telegram could not be reached from this Rouh. Try again in a moment.") from None
    return str((me or {}).get("username") or ""), chat


def _bot_id(token: str) -> str:
    return token.split(":", 1)[0] if token else ""


#: The bot this process last used, so a different one is noticed (`forget_held`).
_LAST = {"bot": ""}


def forget_held() -> None:
    """After the bot is set or removed in Settings: what this process held about the old bot
    forgotten - who it is, and where its messages had got to, which mean nothing to another bot."""
    from . import telegram_chat

    now = _bot_id(_effective_token())
    for held in _running().values():
        held._me = None
    if _LAST["bot"] and now != _LAST["bot"]:
        with contextlib.suppress(Exception):
            telegram_chat._set_state(telegram_chat.OFFSET, None)
    _LAST["bot"] = now


def _effective_token() -> str:
    found = telegram.Telegram()._settings()
    return found[0] if found else ""


def _running() -> dict:
    try:
        from . import runtime
    except Exception:  # noqa: BLE001 - outside the server there is nothing running
        return {}
    got = getattr(getattr(runtime, "tools", None), "telegram", None)
    return {id(got): got} if got is not None else {}


def carry_over() -> None:
    """A bot that is only in the core's secrets file, carried into Settings, where every copy of this Rouh
    carries it: sealed in the database, with the key that opens it beside it (`rouh/bundle.py`).

    The file's own folder is in no copy. On 9 December 2026 a restore brought everything back but the bot,
    nobody was told, and nothing reached Rouh on Telegram for nineteen days. The file itself is left where it
    is, beneath what Settings keeps, and goes when the owner takes the bot away (`forget`); the one this
    card wrote on 12 November 2026 is deleted once carried, as before."""
    from . import service_keys
    from .config import config
    from .encryption import box
    from .models import ServiceKey

    path = Path(config.telegram_file)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    token = str(data.get("bot_token") or "").strip()
    chat = str(data.get("chat_id") or "").strip()
    if not token or not chat:
        return
    if not ServiceKey.objects.filter(org_id=service_keys._org(), name="ROUH_TELEGRAM_BOT_TOKEN").exists():
        now = time.time()
        for name, v, last4 in (("ROUH_TELEGRAM_BOT_TOKEN", token, token[-4:]), ("ROUH_TELEGRAM_CHAT_ID", chat, "")):
            if v:
                ServiceKey.objects.update_or_create(org_id=service_keys._org(), name=name, defaults={
                    "value_sealed": box().seal(v), "last4": last4, "saved_by": "", "saved_at": now})
        service_keys.apply()
        log.info("the Telegram bot in %s was carried into Settings, Keys, which every backup holds", path)
    if "saved_at" in data and "bot_username" in data:
        with contextlib.suppress(OSError):
            os.unlink(path)


# --- a bot that worked and is gone ------------------------------------------------------------

#: What is remembered of a bot that worked (`app_state`, so a restored copy remembers it too): when it was
#: last read, and when the owner was told it is gone. Never its key.
WORKED = "telegram_bot_worked"
#: How often "it works" is written again, at most.
WORKED_EVERY = 3600.0
_WROTE = {"at": 0.0}


def worked() -> None:
    """The bot was read just now: remembered, so that its going is noticed; and a key that is only in the
    file is carried to where the copies hold it, with no restart."""
    from . import telegram_chat

    now = time.time()
    if now - _WROTE["at"] < WORKED_EVERY:
        return
    carry_over()
    telegram_chat._set_state(WORKED, json.dumps({"at": now}))
    _WROTE["at"] = now


def forget() -> None:
    """The owner took the bot away themselves: nothing to tell them, and no file to bring it back."""
    from . import telegram_chat
    from .config import config

    telegram_chat._set_state(WORKED, None)
    _WROTE["at"] = 0.0
    with contextlib.suppress(OSError):
        os.unlink(config.telegram_file)


async def tell_gone(refused: bool = False) -> None:
    """A bot that worked is not set up any more, or Telegram refuses its key: said to the owner once, in
    plain words. A Rouh that never had one hears nothing, and it is said again only after it worked again."""
    import asyncio

    from . import clock, notices, telegram_chat

    _WROTE["at"] = 0.0
    try:
        was = json.loads(await asyncio.to_thread(telegram_chat._state, WORKED) or "{}")
    except ValueError:
        was = {}
    if not was.get("at") or was.get("told"):
        return
    since = clock.moment(was["at"]).strftime("%-d %B, %H:%M")
    why = ("Telegram no longer accepts the bot's token, the long code that lets Rouh use it" if refused else
           "the bot's token, the long code that lets Rouh use it, is missing from this Rouh")
    text = (f"Rouh's Telegram bot stopped working\nIt last worked on {since}. Now {why}. Until you paste it again, "
            "Rouh cannot read or send anything on Telegram, for you or for the people you linked. You keep the "
            "same bot: in Telegram, open BotFather, send /mybots, pick your bot, press API Token, and copy it.")
    got = await notices.phone(text, kind="rouh", key=f"telegram-gone:{int(was['at'])}",
                              link="/anatomy/connections/telegram")
    if got is not None:
        log.warning("the Telegram bot that worked until %s is gone (refused: %s): the owner was told", since, refused)
        await asyncio.to_thread(telegram_chat._set_state, WORKED, json.dumps({**was, "told": time.time()}))
