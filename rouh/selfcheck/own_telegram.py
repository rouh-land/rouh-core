"""Rouh's own checks of its Telegram bot: its key is where every backup carries it, and whom it writes to.

28 December 2026: a restore on 9 December brought everything back but the bot, whose key was in a file no
copy holds, and nobody was told; and Rouh said its bot reaches only its owner, while a linked contact's
account was there all along. `own.py` lists these checks and is what runs them.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import tempfile
import time
import uuid

from . import expect

#: Made up, in a bot token's shape.
TOKEN = "123456789:" + "S" * 35


@contextlib.contextmanager
def _file(text: str):
    from rouh.config import config

    was = config.telegram_file
    with tempfile.TemporaryDirectory() as tmp:
        config.telegram_file = os.path.join(tmp, "bot.json")
        with open(config.telegram_file, "w", encoding="utf-8") as fh:
            fh.write(text)
        try:
            yield config.telegram_file
        finally:
            config.telegram_file = was


def _clear() -> None:
    from rouh import service_keys, telegram_bot, telegram_chat
    from rouh.models import ServiceKey

    ServiceKey.objects.filter(name__startswith="ROUH_TELEGRAM_").delete()
    telegram_chat._set_state(telegram_bot.WORKED, None)
    telegram_bot._WROTE["at"] = 0.0
    service_keys.apply()


def telegram_key_in_every_copy() -> None:
    from rouh import notices, service_keys, telegram, telegram_bot
    from rouh.models import ServiceKey

    told: list[str] = []

    async def phone(text, **_kw):
        told.append(text)
        return {"id": 1}

    real, notices.phone = notices.phone, phone
    _clear()
    try:
        with _file(json.dumps({"bot_token": TOKEN, "chat_id": 4242})) as path:
            telegram_bot.worked()
            sealed = ServiceKey.objects.filter(name="ROUH_TELEGRAM_BOT_TOKEN").values_list("value_sealed", flat=True)
            expect(len(sealed) == 1 and "SSSS" not in str(sealed[0]), "the file's key is not kept sealed in the database")
            # What a restore gives: the database and its key, and not the file.
            os.unlink(path)
            service_keys.apply()
            expect(telegram.Telegram(path)._settings() == (TOKEN, "4242"), "the bot did not come back without its file")
            # Gone from everywhere after it worked: told once, however often it is looked at.
            ServiceKey.objects.filter(name__startswith="ROUH_TELEGRAM_").delete()
            service_keys.apply()
            expect(not telegram.Telegram(path).configured(), "the bot is still set")
            asyncio.run(telegram_bot.tell_gone())
            asyncio.run(telegram_bot.tell_gone())
            expect(len(told) == 1, f"a bot that is gone was told {len(told)} times")
            expect("SSSS" not in told[0], "the key is in what the owner is told")
            # Taken away by the owner: nothing to tell.
            telegram_bot.worked()
            telegram_bot.forget()
            asyncio.run(telegram_bot.tell_gone())
            expect(len(told) == 1, "a bot the owner took away was told as gone")
    finally:
        notices.phone = real
        _clear()


def telegram_only_to_linked() -> None:
    from rouh import signups, tools
    from rouh.models import MailOutbox, TelegramLink, TrustedContact, UnrestrictedAction
    from rouh.tenancy import SPEAKER

    from .unrestricted import _owner

    who, now = _owner(), time.time()
    mark = uuid.uuid4().hex[:8]

    def contact(name: str, tg: str, state: str, *, trusted: bool = True):
        row = TrustedContact.objects.create(user_id=who.user_id, org_id=who.org_id, name=f"{name} {mark}",
                                            trusted=trusted, updated_at=now)
        TelegramLink.objects.create(user_id=who.user_id, org_id=who.org_id, contact=row, state=state,
                                    tg_user_id=tg, made_at=now, updated_at=now)
        return row

    rows = [contact("Vera", "71001", "linked"), contact("Ivo", "71002", "claimed"),
            contact("Nora", "71003", "linked", trusted=False)]
    went: list[tuple] = []

    class Bot:
        async def send_parts(self, text, *, remember=True, chat=None, **_kw):
            went.append((chat, text))
            return [len(went)]

    registry = object.__new__(tools.ToolRegistry)
    registry.telegram, registry.memory = Bot(), None

    def ask(to: str, text: str, *, his: bool = True, **more) -> str:
        async def go():
            SPEAKER.set(who)
            signups.PERSON_TURN.set(his)
            return str(await registry._send_telegram({"to": to, "text": text, **more}, None))

        return asyncio.run(go())

    try:
        said = ask("vera", f"The page is ready {mark}")
        expect(went == [(71001, f"The page is ready {mark}")] and said.startswith("Sent to Vera"), f"not sent: {said} {went}")
        row = MailOutbox.objects.filter(user_id=who.user_id, org_id=who.org_id, to="telegram:71001").first()
        expect(row is not None and row.kind == "asked" and row.state == "sent", "it is not in the one outbox")
        expect(UnrestrictedAction.objects.filter(tool="send_telegram", what__contains=f"Vera {mark}", ok=True).count() == 1,
               "it is not in What Rouh did")
        expect("already went" in ask("vera", f"The page is ready {mark}") and len(went) == 1, "the same words went twice")
        expect(ask("vera", f"The page is ready {mark}", even_if_sent=True).startswith("Sent") and len(went) == 2,
               "asked for again, it did not go")
        for to, why in ((f"Ivo {mark}", "not confirmed"), (f"Nora {mark}", "switched off"), ("71004", "a stranger")):
            said = ask(to, "Hello")
            expect(len(went) == 2 and "Nothing was sent" in said and f"Vera {mark}" in said, f"{why}: {said}")
        said = ask(f"Vera {mark}", "Another one", his=False)
        expect(len(went) == 2 and "Not sent" in said, f"it went in a turn the owner did not start: {said}")
        expect("never sent" in ask("vera", "The card is 4111 1111 1111 1111") and len(went) == 2, "a card number went")
        expect(f"Vera {mark}" in ask("vera", "") and len(went) == 2, "with no words it does not say who can be reached")
    finally:
        MailOutbox.objects.filter(to="telegram:71001").delete()
        UnrestrictedAction.objects.filter(what__contains=mark).delete()
        TrustedContact.objects.filter(id__in=[r.id for r in rows]).delete()
