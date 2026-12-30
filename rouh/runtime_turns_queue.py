"""Every turn being answered right now, by its chat, and the one way to start one (`Turns`).

Beneath the rest of the turns: `Turn` (`rouh/runtime_turns_turn.py`) asks this which turn is its chat's, so
the class it starts is imported inside the function that starts it.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
telling its tabs of the chats - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING

from . import (chatkinds, conversations, memory as memory_mod, modeldefaults, modelstandard, stopping, telegram_chat,
               thoughts)
from .config import config

if TYPE_CHECKING:
    from .runtime import Session
    from .runtime_turns_turn import Turn


class Turns:
    """Every turn being answered right now, by the thread it belongs to.

    One per thread: a second question asked in the same thread is the person
    talking over their own answer, and it replaces the turn that was running.
    Two different threads can be answered at once, which is the whole point -
    ask something, walk away to another thread, ask something there, and both
    answers land where they were asked.
    """

    running: dict[str, "Turn"] = {}
    #: The last turn of each thread, running or over. What "is this thread
    #: busy" is asked of is `running`; this is for the caller that wants the
    #: turn itself - to wait for it, or to read what it was - a moment after it
    #: has ended.
    latest: dict[str, "Turn"] = {}
    _last = 0

    @classmethod
    def of(cls, chat: str) -> "Turn | None":
        """The turn running in this thread, or None."""
        return cls.running.get(chat)

    @classmethod
    def busy(cls, chat: str) -> bool:
        return cls.of(chat) is not None

    @classmethod
    def anything_running(cls) -> bool:
        return bool(cls.running)

    @classmethod
    def forget(cls, turn: "Turn") -> None:
        """Take a turn off the register, if it is still the one on it."""
        if cls.running.get(turn.chat) is turn:
            cls.running.pop(turn.chat, None)

    @classmethod
    async def cancel(cls, chat: str) -> bool:
        """End the turn running in this thread, because something replaced it.

        Called for the two things that are allowed to: the next question in the
        same thread, and a deliberate interruption. Never for anything the
        person did with the screen.
        """
        turn = cls.running.get(chat)
        if turn is None:
            return False
        await turn.cancel()
        return True

    @classmethod
    async def start(cls, chat: str, user_content, *, asked_by: "Session | None",
                    speak: bool, answer_now: bool = False,
                    slot: "memory_mod.Slot | None" = None,
                    note: bool = False, also=None,
                    follows: "Turn | None" = None, heard: str = "",
                    tier: str = "", person: bool = False, theirs: str = "") -> "Turn":
        """Every turn starts here, so a deploy about to restart Rouh holds new ones back here
        (`rouh/answers_now.py`): the turn waits, and what the person asked on a screen is
        kept on disk too, so a restart that comes first does not lose it. A turn that carries
        on the one before it (`follows`) is part of that answer and is never held."""
        from . import answers_now

        starting = answers_now.enter("starting", chat)
        if not starting and follows is None:
            keep = None
            if asked_by is not None and telegram_chat.FROM_PHONE.get() is None and slot is None:
                keep = answers_now.person_turn(chat, user_content, note=note,
                                               heard=heard or thoughts.HOW.get() or "",
                                               who=getattr(asked_by, "me", None))
            while not starting:
                await answers_now.admit("chat", chat, keep=keep)
                keep = None
                starting = answers_now.enter("starting", chat)
        try:
            return await cls._start(chat, user_content, asked_by=asked_by, speak=speak,
                                    answer_now=answer_now, slot=slot, note=note, also=also,
                                    follows=follows, heard=heard, tier=tier, person=person,
                                    theirs=theirs)
        finally:
            answers_now.end(starting)

    @classmethod
    async def _start(cls, chat: str, user_content, *, asked_by: "Session | None",
                     speak: bool, answer_now: bool = False,
                     slot: "memory_mod.Slot | None" = None,
                     note: bool = False, also=None,
                     follows: "Turn | None" = None, heard: str = "",
                     tier: str = "", person: bool = False, theirs: str = "") -> "Turn":
        """Answer this, in this thread, and hand the turn back.

        The thread may be a draft - a task opened, or New chat pressed, with
        nothing said in it yet - and this is the moment it stops being one: the
        chat is written under the id the page already has, owned by what it
        was for, and every tab is told there is a chat, and who holds it now.

        Who answers is the thread's to say and nobody else's: its tier's model,
        General's or every other chat's (`chatkinds.model_for`). Whichever tab asked, and whatever woke it - a
        job's report, an email, a press on a card - the same chat is answered
        by the same model.

        `heard` is how the person's words came (`rouh/replymode.py`); left
        empty, it is read off `thoughts.HOW`, which the doorway set.

        `note` is `user_content` being a note of Rouh's own software rather
        than the person's words (`Turn.note`). `also` is given every message
        the turn sends (`Turn.also`).

        `tier` is a tier the person picked for this one answer (Cheaper, Daily
        or Best beside the "Model decision" line, Petar, 21 October 2026): the
        chat's use on that tier answers, with no router, whatever the chat is on.

        Whatever the person sent while the turn being replaced was running,
        and it never read, is carried into this one and read at its first step
        (`Turn.waiting`). `follows` is the turn whose model has just finished
        with messages still waiting (`Turn.follow_on`): it is not cancelled,
        because it is ending by itself, and the first of its messages is this
        turn's question, whatever `user_content` was handed in.
        """
        from .runtime import announce_chats, announce_objects
        from .runtime_turns_turn import Turn

        made = await asyncio.to_thread(conversations.make, chat)
        # A chat on Auto has no model until its turn has read the message and
        # picked a tier (`Turn.route`, `rouh/modelrouter.py`).
        tier = modelstandard.tier_id(tier) if tier else ""
        tier = tier if tier in modeldefaults.TIERS else ""
        # Cheap, Smart or Auto when the chat is set to one beside the composer, or starts on one
        # (`chatkinds.choice_now`): Smart and Cheap answer on their tier with no router, Auto always routes.
        own = "" if tier else await asyncio.to_thread(chatkinds.choice_now, chat)
        # A free chat's model is its own option, and no router is asked (`rouh/freechat.py`).
        from . import freechat

        free = await asyncio.to_thread(freechat.model_of, chat)
        if free:
            model = free
        elif tier:
            model = await asyncio.to_thread(chatkinds.tier_model, chat, tier, config)
        elif own in chatkinds.CHOICE_TIER:
            model = await asyncio.to_thread(chatkinds.tier_model, chat, chatkinds.CHOICE_TIER[own], config)
        elif own == chatkinds.AUTO:
            model = None
        else:
            routes = await asyncio.to_thread(chatkinds.routes, chat, config)
            model = None if routes else await asyncio.to_thread(chatkinds.model_for, chat, config)
        before = cls.running.get(chat)
        if follows is not None:
            if before is not follows or not follows.waiting:
                # Replaced meanwhile, and the turn that replaced it carried its
                # messages; or the model took them at its very last step.
                return follows
            cls.forget(follows)
        else:
            await cls.cancel(chat)
        # Read after the cancel and with nothing awaited from here until the
        # new turn is on the register, so a message sent in between is either
        # in this list or held by the new turn, and never by neither.
        carried: list[dict] = []
        if before is not None:
            carried, before.waiting = before.waiting, []
        question_of = None
        if follows is not None:
            question_of, carried = carried[0], carried[1:]
            user_content = question_of["content"]
        cls._last += 1
        turn = Turn(chat, cls._last, asked_by, model=model, speak=speak,
                    asked=user_content, slot=slot, note=note, also=also, heard=heard,
                    person=person, theirs=theirs)
        turn.picked_tier = tier
        turn.chat_choice = own
        turn.waiting = carried
        cls.running[chat] = turn
        cls.latest[chat] = turn
        # The turn is registered as stoppable before anything of it runs, so
        # Stop pressed in the same breath as the question still lands on it.
        stop = stopping.stops.begin(chat, turn.turn_id)
        turn.begin(user_content, answer_now, stop)
        if question_of is not None:
            # The message that was waiting is this turn's question now: the
            # page takes the mark off it and puts it under the answer it waited
            # behind (`steer_taken`).
            with contextlib.suppress(Exception):
                await turn.emit({"type": "steer_taken", "question": True, "root": None,
                                 "taken": [{"id": question_of["id"], "message_id": None,
                                            "text": question_of["text"],
                                            "attachments": question_of["files"]}]})
        # The rail says which threads are being answered, and one of them has
        # just started. Scheduled rather than awaited, and for two reasons:
        # it is a nicety that must never hold a question up, and a `start_turn`
        # that gave the loop a turn before it returned would let the whole
        # answer happen inside it.
        with contextlib.suppress(RuntimeError):
            asyncio.get_running_loop().create_task(announce_chats())
            if made is not None:
                # A task that had nothing under it has a chat now, which is
                # what its row in the tree and the count on its page are drawn
                # from.
                asyncio.get_running_loop().create_task(announce_objects())
        return turn
