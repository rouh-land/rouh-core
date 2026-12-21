"""A chat's work that did not reach the live workspace: landed again by itself, and said when it is live.

‹owner›, 21 December 2026: "I don't see 21 magic on the html page 149 index". A chat on Claude Code had
committed the page and said it was restored. A job's change to the same files went live while it worked, so its
landing collided; the chat's session was never told, and the line that said so never reached the screen. They
found out five hours later, by looking for the page.

Now a chat's work that does not land goes three ways, in order:

1. **In the same answer.** The chat's own session is told what collided and merges it, and it is landed again
   (`one/claude_live.py` `Pool._land`). Most of it ends here, and the answer says nothing more than "Saved".
2. **The answer says so.** What still did not land ends the answer with **Not live yet**, in plain words
   (`freechat.landed_words`).
3. **By itself, later.** This sweep asks the one program which chats hold commits main does not have (`held`)
   and lands each again (`claude_code_chats.land_again`), its session started to merge when it collides: after
   five quiet minutes, then after each of `WAITS`. The chat is told once it is live, or once that it could not be.

The same sweep lands what an answer had committed before it was cut off (Rouh starting again in the middle of
it), which nothing looked at until the chat's next message. An answer the person stopped is left for their next
message: what they stopped is never put live behind their back.

What is known of each chat is one small row (`NOTE`): how often it was tried and when next, whether the person
was told it is not live, and whether they stopped it. A finished answer starts it again.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time

log = logging.getLogger("rouh.chat_landings")

NOTE = "chat_landing:"
#: How often the one program is asked, and how long after Rouh starts the first time, in seconds.
EVERY = 120.0
FIRST = 60.0
#: How long after each try that did not land the next one comes; after the last there is none.
WAITS = (10 * 60, 3600, 6 * 3600)
#: What the answer says of work this sweep will land.
AGAIN = "Rouh tries again by itself within 10 minutes, and says here when it is live."


def _note(who, chat: str) -> dict:
    from .models import UserSetting

    value = UserSetting.objects.filter(user_id=str(who.user_id), name=NOTE + chat).values_list("value", flat=True).first()
    with contextlib.suppress(ValueError, TypeError):
        got = json.loads(value) if value else {}
        return got if isinstance(got, dict) else {}
    return {}


def _keep(who, chat: str, note: dict) -> None:
    from .claude_code_chats import _put

    _put(who.org_id, who.user_id, NOTE + chat, note)


def forget(chats: list[str]) -> None:
    from .models import UserSetting

    UserSetting.objects.filter(name__in=[NOTE + c for c in chats]).delete()


def answered(who, chat: str, landed) -> None:
    """An answer finished, and what became of its work: nothing is left, or the person was told it is not live."""
    if isinstance(landed, dict) and landed.get("landed") is False and landed.get("reason") not in (
            "", None, "nothing new to land"):
        _keep(who, chat, {"told": True})
    else:
        forget([chat])


def ended(who, chat: str, stopped: bool) -> None:
    """An answer that did not finish: stopped by the person, whose next message lands its work, or cut off."""
    _keep(who, chat, {"stopped": True}) if stopped else forget([chat])


def live_words(landed: dict) -> str:
    from .freechat import named

    return f"**Now live.** The change to {named(landed.get('files'))} is on the live workspace."


def gave_up_words(landed: dict, tries: int) -> str:
    from .freechat import named, not_live_why

    return (f"**Still not live.** Rouh tried {tries} more times. The change to {named(landed.get('files'))} is safe here, but "
            f"{not_live_why(landed)}. Write \"merge it\" in this chat to have it tried again.")


async def one(brain, chat: str, who, say) -> None:
    """One chat's held work landed again, and the chat told what became of it."""
    from . import claude_code_chats as chats
    from .freechat import landed_words

    note = await asyncio.to_thread(_note, who, chat)
    tries = int(note.get("tries") or 0)
    if note.get("stopped") or tries > len(WAITS) or time.time() < float(note.get("next") or 0):
        return
    got = await chats.land_again(brain, chat, who)
    landed = got.get("landed")
    if got.get("skipped") or not isinstance(landed, dict):
        return
    # A message of the person's while it was landed wrote the chat's note again: theirs is the newer word.
    if await asyncio.to_thread(_note, who, chat) != note:
        return
    if landed.get("landed") and landed.get("deployed") is not False:
        log.info("chat %s: its work, left off main, is landed at %s", chat, str(landed.get("sha") or "")[:8])
        await asyncio.to_thread(forget, [chat])
        await say(chat, live_words(landed))
        return
    if not landed or landed.get("reason") == "nothing new to land" or landed.get("landed"):
        await asyncio.to_thread(forget, [chat])
        if landed.get("landed"):
            # On main and not live: nothing is left in the chat to land again, so this is the one time to say it.
            await say(chat, landed_words(landed))
        return
    tries += 1
    log.warning("chat %s: its work is still off main after %d tries: %s", chat, tries, str(landed.get("reason"))[:300])
    last = tries > len(WAITS)
    await asyncio.to_thread(_keep, who, chat, {**note, "tries": tries, "told": True,
                                               "next": time.time() + (0 if last else WAITS[tries - 1])})
    if last:
        await say(chat, gave_up_words(landed, tries))
    elif not note.get("told"):
        await say(chat, landed_words(landed, AGAIN))


async def sweep(brain, say) -> int:
    """Every chat that holds work main does not have, landed again when its time has come. How many were held."""
    from . import claude_code_chats as chats, freechat
    from .one_client import OneClient

    held = (await OneClient(timeout=120).ask("claude_live", do="held")).get("held") or []
    for h in held:
        chat = str(h.get("chat") or "")
        found = await asyncio.to_thread(chats.scope, chats.job_of(chat))
        if found is None or freechat.answering(chat):
            continue
        try:
            await one(brain, chat, found[1], say)
        except Exception as exc:  # noqa: BLE001 - one chat's landing never stops the next one's
            log.warning("chat %s: its work could not be landed again now: %s", chat, exc)
    return len(held)


async def sweeping(brain, say) -> None:
    await asyncio.sleep(FIRST)
    while True:
        try:
            await sweep(brain, say)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - the one program may be starting again
            log.info("the chats' unlanded work could not be looked at: %s", exc)
        await asyncio.sleep(EVERY)
