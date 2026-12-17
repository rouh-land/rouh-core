"""Signposts for automatic moves: the first time Rouh moves a conversation, it says so in plain words.

Petar, 16 December 2026, after the first person other than him used a Rouh of her own and could not
tell where her conversations had gone: whenever a chat forks off General by itself, or is filed into a
task, the place it left keeps a line, "→ Continued in <name>" (the fork's mark, app/chats.js), the new
place opens with "← From your conversation on <day>" (`forks.came_off`), a chat filed into a task stays
in the chat list tagged with the task, and - this module - "the first time this happens for a person,
Rouh adds one plain sentence in the chat saying what happened and that the conversation is still
reachable".

A chat filed into a task says nothing more: Petar, 17 December 2026, on General on his phone, where the
line "Continued in task 237 ... Open the task" already said it: "I think that paragraph here is not
needed 'I moved…'". So only a conversation Rouh forked off General by itself is told in a sentence.

One sentence, once per Rouh, as one of Rouh's messages in General, under the fork's mark
(`Memory.add_notice`: the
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


def words(where: str) -> str:
    """The one sentence for a conversation Rouh started off General by itself and named `where`, said
    in General."""
    return (f"I carried on in a conversation of its own, {where}, so General stays easy to read; "
            "the line above leads to it, and nothing is lost.")


def told() -> bool:
    from .models.memory import AppState

    return AppState.objects.filter(key=KEY).exists()


def first_move(chat_id: str, where: str = "", *, memory=None) -> int | None:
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
        text = words(where)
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


def filed(chat_id: str, where: str, *, title: str = "") -> int | None:
    """A chat was filed in `where` ("task 131"), with the task's own words in `title`: said in that chat
    itself, every time, and never in General.

    Petar, 17 December 2026 (Chats first, designs/chats-first/): filing never moves a chat, and Rouh says
    so in the chat: "This belongs with your bakery site, so I've filed this chat in task 131. It stays in
    your Chats too." The same day he asked that General carry no paragraph about it, its "Continued in"
    line saying it already, so this is said only in the chat that was filed. Never raises."""
    if not chat_id:
        return None
    lead = f"This belongs with {title}, so " if title else "So it is easy to find, "
    text = f"{lead}I've filed this chat in {where}. It stays in your Chats too."
    try:
        from . import runtime

        row = runtime.memory.add_notice(chat_id, text)
        if row is not None:
            for tell in list(TELL):
                try:
                    tell(chat_id, row, text)
                except Exception:          # noqa: BLE001 - the tabs read it with the chat next time
                    log.exception("could not tell the tabs about the filing")
        return row
    except Exception:                      # noqa: BLE001
        log.exception("could not say the filing in %s", chat_id)
        return None
