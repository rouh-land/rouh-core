"""Signposts for automatic moves: the first time Rouh moves a conversation, it says so in plain words.

Petar, 16 December 2026, after the first person other than him used a Rouh of her own and could not
tell where her conversations had gone: whenever a chat forks off General by itself, or is filed into a
task, the place it left keeps a line, "→ Continued in <name>" (the fork's mark, app/chats.js), the new
place opens with "← From your conversation on <day>" (`forks.came_off`), a chat filed into a task stays
in the chat list tagged with the task, and - this module - "the first time this happens for a person,
Rouh adds one plain sentence in the chat saying what happened and that the conversation is still
reachable".

One sentence, once per Rouh, as one of Rouh's messages where the person is (the chat that was made a
task, or General for a conversation forked off it) (`Memory.add_notice`: the
page draws it, the model is never sent it), and every tab in that chat is told at once (`TELL`, wired
to the page's socket in `runtime`). What it said is kept in `AppState` under `KEY`, so a second move,
on any device, says nothing.
"""
from __future__ import annotations

import logging
import time

log = logging.getLogger("rouh.signposts")

#: Where the first move is written down once it has been told.
KEY = "signposts.first_move_told"

#: Who tells the open tabs a sentence was written: each is called with the chat, the row id and the
#: words, from whatever thread wrote it (`runtime` puts it on the page's socket).
TELL: list = []


def words(where: str, *, fork: bool, general: bool = False) -> str:
    """The one sentence, for a chat moved into `where` ("task 132", which the page draws as a link with its name), or for a
    conversation Rouh started off General by itself and named `where` (`fork`), said in General."""
    if fork:
        return (f"I carried on in a conversation of its own, {where}, so General stays easy to read; "
                "the line above leads to it, and nothing is lost.")
    if general:
        return (f"I moved our conversation about it into {where}, and nothing is lost: the line \u201cContinued "
                "in\u201d above leads there, and it is still in your chat list, tagged with the task.")
    return (f"I moved this conversation into {where}, and nothing is lost: it is still in your chat list, "
            "tagged with the task.")


def moved(chat_id: str, where: str) -> int | None:
    """A chat was filed into `where` (a task). The sentence is said where the person is: in General when
    the chat came off General (a fork made into a task while they talked on there), naming the task,
    which General's line "Continued in" leads to; else in the chat itself."""
    try:
        from . import conversations, forks

        came = forks.came_off(chat_id)
    except Exception:                      # noqa: BLE001
        came = None
    if came and came.get("general"):
        return first_move(conversations.GENERAL, where, fork=False, general=True)
    return first_move(chat_id, where)


def told() -> bool:
    from .models.memory import AppState

    return AppState.objects.filter(key=KEY).exists()


def first_move(chat_id: str, where: str = "", *, fork: bool = False, general: bool = False,
               memory=None) -> int | None:
    """Say the sentence in `chat_id`, the first time a conversation is moved on this Rouh. The row it
    became, or None when it was said before (or there is nowhere to say it). Never raises: a move is
    never held up by its signpost."""
    if not chat_id:
        return None
    try:
        from django.db import IntegrityError

        from .models.memory import AppState

        if told():
            return None
        try:
            AppState.objects.create(key=KEY, value=str(time.time()))
        except IntegrityError:
            return None            # another move, a breath earlier, is telling it
        if memory is None:
            from . import runtime

            memory = runtime.memory
        text = words(where, fork=fork, general=general)
        row = memory.add_notice(chat_id, text)
        if row is not None:
            for tell in list(TELL):
                try:
                    tell(chat_id, row, text)
                except Exception:          # noqa: BLE001 - the tabs read it with the chat next time
                    log.exception("could not tell the tabs about the first move")
        log.info("first move told in %s", chat_id)
        return row
    except Exception:                      # noqa: BLE001
        log.exception("could not say the first move in %s", chat_id)
        return None
