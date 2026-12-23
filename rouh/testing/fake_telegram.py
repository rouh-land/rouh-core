"""A stand-in for Telegram, both ways, so a test can write to Rouh from a "phone".

`fake_model.py` and `fake_voice.py` are the same idea either side of this one:
a real HTTP server in front of the real client, so what a test proves is what
really went over the wire rather than what a mock was asked to pretend.

**Sending.** It answers the Bot API's ``sendMessage``, ``sendChatAction`` and
``setMessageReaction`` (drawn on the message in the phone page below),
and writes down every request it was given, whole: the bot token out of the
address, the chat id, the text and the rest of the body. `rouh/telegram.py` is
unchanged in front of it, so a test asserting on those files is asserting on
the bytes Telegram itself would have received. It refuses a text longer than
Telegram takes, with Telegram's own words, so a reply that was not split
fails here as it would there.

**Receiving.** A test writes to the bot as a person would, with ``POST
/_send``, and the message waits here as an update until Rouh asks for it with
``getUpdates``, which is held open the way Telegram holds a long poll. Asking
with an offset confirms every update before it and they are gone, as on
Telegram; ``POST /_forget`` brings them all back, which is Telegram never
having heard the confirmation, so a test can prove Rouh's own record of where
it got to is what keeps a message from being answered twice. Photos,
documents and voice notes carry a file, handed over with ``getFile`` and the
file address, exactly as the real API has it. ``POST /_conflict`` makes every
read fail with the 409 Telegram gives when somebody else is reading the bot.

**Buttons.** A message sent with inline buttons keeps them, and ``POST
/_press`` presses one, as a finger on the phone would: the update Rouh reads
is a ``callback_query`` carrying the button's data and the message it was
under. ``answerCallbackQuery`` and ``editMessageReplyMarkup`` are answered and
written down like everything else, and the second changes the buttons the
message has from then on. ``reply_to_message_id`` in ``/_send`` writes a
reply to a message that is really in the chat, whole, buttons and all.

**Groups and topics.** ``POST /_group`` makes a group with the bot in it, as a
person adding the bot would, and Rouh is told with a ``my_chat_member``
update; ``POST /_group_change`` turns its Topics on or off, makes the bot an
admin or not, moves it to a supergroup (``migrate``) or takes the bot out.
``createForumTopic`` opens a topic only where the real one would - a forum,
with the bot an admin who can manage topics - and a message written or sent
into a topic carries its ``message_thread_id``, and, as on Telegram, a reply to
the message that opened the topic when it is not a reply to anything else.
``setMyCommands`` is kept per scope, and ``GET /_menu`` answers which commands
the menu of a chat shows a person, the way the apps work it out.

**The person's own account.** What Rouh does as the owner, with their own account
(`rouh/telegram_account.py`), it asks here under ``/_account/`` instead of
Telegram's MTProto: sending a login code (it is always ``CODE``), signing in
(a phone number ending in 99 has two-step verification, and its password is
``PASSWORD``), making a basic group with the bot in it, making the bot its
admin, posting in it as them, and logging out. The bot hears what it would on
Telegram, with its privacy mode on: in a group, a command, a reply to it, or
everything once it is an admin.

**The phone.** ``GET /phone?chat=4242`` is Telegram as the phone shows it: the
private chat and every group, each group's topics, every message either way,
the buttons under Rouh's, the "/" menu of commands, and a box to write in -
so a browser can do what the owner does.

The app is built here (:func:`build_app`) from its parts: `fake_telegram_state.py` holds
what one app remembers, and `fake_telegram_bot.py`, `fake_telegram_account.py` and
`fake_telegram_phone.py` its routes.

Point ``ROUH_TELEGRAM_API_BASE`` at it and give Rouh a secrets file of its
own with ``ROUH_TELEGRAM_FILE``.

    python -m rouh.testing.fake_telegram --port 8097 --record /tmp/telegram

    curl -s localhost:8097/_send -H 'content-type: application/json' \\
         -d '{"chat_id": 4242, "text": "What is on today?"}'
    curl -s localhost:8097/_send -H 'content-type: application/json' \\
         -d '{"chat_id": 4242, "photo": {"path": "/tmp/cat.jpg"}, "caption": "Who is this?"}'
    curl -s localhost:8097/how-it-went
"""
from __future__ import annotations

import argparse
import json
import os

from fastapi import FastAPI

from .fake_telegram_account import add_account_routes
from .fake_telegram_bot import add_chat_routes, add_message_routes, add_update_routes
from .fake_telegram_phone import PHONE, add_person_routes, add_phone_routes  # noqa: F401
from .fake_telegram_state import (BOT, CODE, LIMIT, PASSWORD, PERSON, UNKNOWN_CHAT,  # noqa: F401
                                  WRONG_TOKEN, TelegramState)

#: Where update ids start. Real ones are big numbers; nothing depends on it.
FIRST_UPDATE = 100_000


def build_app(record_dir: str | None = None, first_update: int = FIRST_UPDATE) -> FastAPI:
    app = FastAPI()
    telegram = TelegramState(record_dir, first_update)
    # The order the routes are added in is the order the app lists and tries them in.
    add_message_routes(app, telegram)
    add_account_routes(app, telegram)
    add_chat_routes(app, telegram)
    add_update_routes(app, telegram)
    add_person_routes(app, telegram)
    add_phone_routes(app, telegram)
    return app


def messages(record_dir: str) -> list[dict]:
    """Every request this server was given, oldest first. For a test to read."""
    out = []
    if not os.path.isdir(record_dir):
        return out
    for name in sorted(os.listdir(record_dir)):
        with open(os.path.join(record_dir, name), encoding="utf-8") as fh:
            one = json.load(fh)
        one["kind"] = name.rsplit("-", 1)[-1].removesuffix(".json")
        out.append(one)
    return out


def main() -> None:
    import uvicorn

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--record", default=None)
    # Telegram's numbering never starts again. A stand-in started again in
    # the middle of a test, as the network coming back, carries on from here.
    ap.add_argument("--first-update", type=int, default=FIRST_UPDATE)
    args = ap.parse_args()
    if args.record:
        os.makedirs(args.record, exist_ok=True)
    uvicorn.run(build_app(args.record, args.first_update), host="127.0.0.1", port=args.port,
                log_level="warning")


if __name__ == "__main__":
    main()
