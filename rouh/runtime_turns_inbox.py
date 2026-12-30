"""What the person did on a card, put into its chat (`tell_thread`, `InboxNotes`), and said to every inbox card
of theirs (`inboxes_hear`).

A press that did something outside Rouh is told to the chat as a note of Rouh's own: answered in a turn, or
only written down.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
its tabs, its voice, its memory - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

from . import clock, turnmarks
from .runtime_turns_queue import Turns

if TYPE_CHECKING:
    from .runtime import Session


async def inboxes_hear(who, changed: dict) -> None:
    """Tell every tab of this person's that a message in their mailbox changed.

    Archived, read or unread, by a press on an inbox card or by Rouh itself -
    reading an email, archiving the conversation once a reply went - so every
    inbox card on every screen of theirs follows (`card_inbox_changed`), and
    what the card shows is what Gmail now holds.
    """
    from .runtime import Hub

    if who is None or not changed:
        return
    said = {"type": "card_inbox_changed", **changed}
    for tab in list(Hub.sockets):
        me = getattr(tab, "me", None)
        if tab.closed or me is None or (me.user_id, me.org_id) != (who.user_id, who.org_id):
            continue
        await tab.emit(said)


async def tell_thread(chat: str, note: str, *, pressed_in: "Session | None" = None) -> None:
    """Tell a thread what the person just did on a card, as a note of Rouh's own.

    A press on a card that did something outside Rouh - saved a contact, sent
    an email - is put to the thread the card was drawn in, so the assistant
    says it is done and knows not to do it a second time. That is a turn of
    its own, answered now, and it stands down whatever was being said there,
    because the person has just done the thing it was about. An inbox card's
    archive or mark is not one of these: it is written down without a turn
    (`InboxNotes`).

    Written down as a note (`Turn.note`): it is the model's to read and never
    the person's, so it is never drawn under their name. The card buttons used
    to start it as though the person had typed it, and reading the chat back
    showed "[A note from Rouh's own software...]" as something they had said,
    the very thing feedback fr_2f27e92125ba was about.

    The tab it answers into is the one that pressed, when that tab is in the
    thread, and otherwise the newest tab that is; with none, it is answered in
    silence, there to read when they come back.
    """
    from .runtime import Hub, memory, voice

    if not note or not chat or memory.chat(chat) is None:
        return
    here = [s for s in list(Hub.sockets) if not s.closed and s.session_id == chat]
    tab = pressed_in if pressed_in in here else (
        max(here, key=lambda s: getattr(s, "opened_at", 0.0)) if here else None)
    await Turns.start(chat, f"{turnmarks.NOTE} {note}]", asked_by=tab,
                      speak=bool(tab is not None and tab.voice_replies and voice.ready),
                      answer_now=True, note=True)


class InboxNotes:
    """What the person did on an inbox card, written into its thread.

    Most of what the card does is written down without a word. Archiving,
    putting back, marking read or unread - anything that only moves a message
    in the mailbox - used to start a turn that said it back out loud, and Petar
    did not want that (25 September 2026): the card already shows it, and a
    sentence about every press talks over the person going down their inbox. So those are kept as a note of Rouh's own in
    the conversation and nothing else: no turn, nothing spoken, nothing drawn.
    The next turn reads the note with the rest of the history, which is how
    Rouh still knows what was archived when it is asked, and knows not to do
    it a second time.

    A person going down their inbox archives one message after another, a
    second or two apart, so the presses in a thread are gathered into one note
    once they stop for a moment (`WAIT`). The note is never written in the
    middle of a turn in that thread: a row put between a tool call and its
    result breaks the conversation for every turn after it
    (`memory.repair_history`), so it waits for the turn to end.

    A send is the one that is still answered (`inbox.Answer.turn`): it is told
    at once as a turn of its own, and Rouh says in a sentence what went, as the
    draft card's Send does. Whatever was waiting to be written down is written
    first, so the thread holds everything in the order it happened.
    """

    #: How long after the last press the note is written.
    WAIT = 4.0

    pending: dict[str, list[str]] = {}
    #: When the first of the waiting presses in each thread was made.
    since: dict[str, float] = {}
    timers: dict[str, asyncio.TimerHandle] = {}
    #: The notes on their way, held so none is collected half told.
    telling: set[asyncio.Task] = set()

    @classmethod
    def add(cls, chat: str, line: str, *, pressed_in: "Session | None" = None,
            turn: bool = False) -> None:
        if not chat or not line:
            return
        waiting = cls.timers.pop(chat, None)
        if waiting is not None:
            waiting.cancel()
        if turn:
            cls._run(cls._told(chat, line, pressed_in, cls._take(chat)))
            return
        cls.pending.setdefault(chat, []).append(line)
        cls.since.setdefault(chat, time.time())
        cls.timers[chat] = asyncio.get_running_loop().call_later(
            cls.WAIT, lambda: cls._run(cls._written(chat, cls._take(chat))))

    @classmethod
    def _take(cls, chat: str) -> tuple[list[str], float]:
        """The presses waiting in this thread, and when the first was made."""
        cls.timers.pop(chat, None)
        return cls.pending.pop(chat, []), cls.since.pop(chat, 0.0)

    @classmethod
    def _run(cls, work) -> None:
        task = asyncio.get_running_loop().create_task(work)
        cls.telling.add(task)
        task.add_done_callback(cls.telling.discard)

    @classmethod
    async def _written(cls, chat: str, waiting: tuple[list[str], float]) -> None:
        """Write the presses into the thread as a note, and start nothing."""
        from .runtime import memory

        lines, at = waiting
        if not lines:
            return
        while (running := Turns.of(chat)) is not None and running.task is not None:
            await asyncio.wait({running.task})
        # Nothing is awaited from here to the write, so no turn can start in
        # this thread in between and the note lands between two turns. The
        # chat is asked after the wait: one deleted meanwhile is not made again.
        if memory.chat(chat) is None:
            return
        note = (f"{turnmarks.NOTE} at {clock.stamp(at or time.time())} the person used "
                "the inbox card on the screen, and this was done in their mailbox: "
                + "; then ".join(lines)
                + ". Nothing was said about it, because the card already shows it and "
                "the person does not want it confirmed. This is here so you know it was "
                "done if it comes up. Do not answer this note or bring it up, and do not "
                "do any of it again.]")
        memory.add_message(chat, "user", note, note=True)

    @classmethod
    async def _told(cls, chat: str, line: str, tab: "Session | None",
                    waiting: tuple[list[str], float]) -> None:
        """A send: what was waiting written down first, then a turn about it."""
        if waiting[0]:
            # The send's own turn stands down whatever is running here anyway
            # (`Turns.start`), and doing it first is what lets what was
            # pressed before it go in ahead of it.
            await Turns.cancel(chat)
            await cls._written(chat, waiting)
        note = ("the person used the inbox card on the screen rather than asking out "
                "loud, and Rouh did this in their mailbox: " + line
                + ". Say in one short sentence what was done. Do not do any of it again.")
        await tell_thread(chat, note, pressed_in=tab)
