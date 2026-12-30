"""A task's chats, and what becomes a task: a conversation (`promote_thread`), a card (`file_card_as_step`),
and the project a new task belongs in, chosen in the background (`NewTasks`).

A chat opened on a task's page is a new one (`start_task_chat`) or the task's own (`answer_task_chat`).
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING

from . import artifacts, chats as chatnames, conversations, filing, modeldefaults, owning
from .config import config
from .runtime_chats_switching import switch_chat
from .runtime_chats_tabs import _announce_workspace, announce_chats, announce_objects

if TYPE_CHECKING:
    from .runtime import Session

log = logging.getLogger("rouh")


async def start_task_chat(tab: "Session", task: str) -> str:
    """Start chat, on a task's or a step's own page: a new conversation about it.

    Always an empty one, and never the task's conversation with something in
    it: that is what "start" says (`conversations.start_for_task`). A draft,
    like every chat before its first word, opened in the tab that asked.
    """
    drafted = await asyncio.to_thread(conversations.start_for_task, task)
    if drafted is None:
        log.warning("there is no task %s to start a chat about", task)
        return tab.session_id
    return await switch_chat(drafted, tab)


async def answer_task_chat(tab: "Session", task: str) -> tuple[str, bool]:
    """The question box on a task's page, answered: the chat the answer goes
    into, opened in the tab that asked, and whether that moved it.

    The chat the task already has, and a new one only when it has none
    (`conversations.answer_for_task`). ("", False) when there is no such
    task. Already the tab's own, nothing is switched: the tab is in it,
    and a switch would stop the voice and draw the conversation again for
    nothing, so the tab that asked is told instead (`answer_chat`).
    """
    chosen = await asyncio.to_thread(conversations.answer_for_task, task)
    if not chosen:
        log.warning("there is no task %s to answer", task)
        return "", False
    if chosen == tab.session_id:
        return chosen, False
    await switch_chat(chosen, tab)
    return chosen, True


async def promote_thread(chat_id: str) -> dict | None:
    """Make a loose conversation a numbered task, and tell every tab.

    The person saying "this one is work". It takes the next free number, keeps
    every message - it is the same conversation, nothing is copied - and the
    folder for it is written into the workspace from the row that was just
    made, which is the only direction anything is ever written.
    """
    made = await asyncio.to_thread(
        lambda: conversations.promote(chat_id, why="asked for it"))
    if made is None:
        return None
    await announce_chats()
    # And the task itself, in both the messages that carry one: the workspace
    # list the canvas names a task from, and the objects the rail's Tasks list,
    # the owner dialog and the run's "where this belongs" are drawn from.
    await _announce_workspace()
    await announce_objects()
    # Cleared here, so it is not announced twice - and it is also the answer
    # to "did this press make a task": a chat that was already one is handed
    # back its own, and nothing about it is new. Only a task that was just
    # made files itself (`NewTasks`).
    NewTasks.maybe_file(conversations.promotion_to_announce())
    return made


async def file_card_as_step(card) -> dict | None:
    """Write one card into the task that owns it, and tell every tab.

    The press on a card's own button, which is one of the three ways the
    person asks for numbered work and the only one that is about a single
    card. Nothing files a card by itself since 22 September 2026, so this is
    the whole of how a card reaches the workspace from the page
    (`rouh/artifacts.py`).

    The card comes back whatever happened, so the caller can draw it again
    with the number it was given; `filed_into` is empty when there was nowhere
    to put it.
    """
    got = await asyncio.to_thread(artifacts.file_as_step, card,
                                  root=config.assistant_repo)
    if got is not None and got.get("filed_into"):
        # A step is a task of its own, so both lists that draw the workspace
        # have something new in them.
        await _announce_workspace()
        await announce_objects()
    return got


class NewTasks:
    """A new task filed into the project it belongs in, in the background.

    Petar asked for this out loud: "New tasks should be automatically sorted in
    my folders. You can use a small model to do that. Haiku." The model reads
    the task and every project's description and answers with one project, and
    that is the whole of the decision (`rouh/filing.py`).

    After the task, never in front of it, and for the same reason naming a chat
    happens after the turn: the task is made, numbered and on the screen before
    anything here is asked, so a model that is slow, down or useless costs the
    person nothing.

    **Everything that can go wrong ends with the task in a project anyway.**
    It used to end with the task left where it landed, under a "Not sorted"
    heading at the top of the task browser, and on 23 September 2026 Petar
    asked for that heading gone: the projects are his and the model is meant to
    be sorting into them. So the last answer here is `filing.fallback` -
    Miscellaneous - rather than nowhere, and the model not being asked at all
    (`config.filing_auto` off, no key, no network) ends in the same place.

    **Only a task nobody has filed.** A task made inside a project, and a chat
    that was already under one when it was promoted, both arrive here owned,
    and an owned task is left exactly as it is: somebody has already said where
    that belongs, and it is not this model's to move. The same goes for a task
    whose project the person named out loud - `make_a_task` with a project, or
    `move_task` - even when what they named is the fallback itself
    (`filing.placed_by_person`).

    **Sitting in the fallback is not having been filed.** Miscellaneous is
    where a task waits when nobody has decided, and `objecttree.tidy` puts one
    there the moment the board is drawn, so treating it as a decision would
    mean whoever opened the task browser first got to decide. A task in the
    fallback is still asked about and still moves when there is an answer.
    """

    #: The tasks being filed this instant, so two ways of hearing about the
    #: same promotion do not ask twice.
    working: set[str] = set()

    @classmethod
    def maybe_file(cls, task_id: str) -> None:
        """File this task if nobody has. Returns at once."""
        if not task_id or task_id in cls.working:
            return
        cls.working.add(task_id)
        try:
            job = asyncio.ensure_future(cls._file(task_id))
        except RuntimeError:                      # no loop: nothing to file on
            cls.working.discard(task_id)
            return
        job.add_done_callback(lambda _j: cls.working.discard(task_id))

    @classmethod
    def _to_ask(cls, task_id: str) -> tuple[str, list] | None:
        """What the model is asked about this task, or None to leave it alone."""
        store = owning.store()
        if store is None:
            return None
        task = store.get_task(task_id)
        if task is None:
            return None
        offered = filing.choices(store)
        if not offered or cls._already_filed(store, task_id, offered):
            return None
        # The conversation it came out of, where there is one, read off the
        # link that says this task owns it rather than taken from whoever
        # called: a task called "Personal" says nothing on its own, and the
        # first exchange of its chat is what that title was shortened from.
        said = ""
        with contextlib.suppress(Exception):
            for kind, ident in store.children_of("task", task_id, "chat"):
                if kind == "chat":
                    said = chatnames.exchange_text(
                        conversations.opening(ident, chatnames.TURNS))
                    break
        return filing.about_text(task.title, said), offered

    @classmethod
    async def _file(cls, task_id: str) -> None:
        try:
            asked = await asyncio.to_thread(cls._to_ask, task_id)
            if asked is None:
                return
            about, offered = asked
            picked = ""
            if config.filing_auto:
                picked = await filing.choose(about, offered, subject=task_id)
            if not picked:
                # The model had no answer, or was never asked. Miscellaneous is
                # where a task waits then, because there is no bucket on the
                # screen for it to wait in any more (`rouh/filing.py`).
                picked = filing.fallback(offered)
            if not picked:
                log.info("nothing was filed for task %s and there is no project "
                         "to fall back on: it stays where it landed", task_id)
                return
            # Asked again on the way in, because the person may have filed it
            # themselves while the model was reading, and what they did wins.
            done = await asyncio.to_thread(cls._move, task_id, picked)
            if not done:
                return
            await _announce_workspace()
            await announce_objects()
            # And the chats, because the task's conversation is one of them and
            # every row of it carries the task's folder and its project
            # (`conversations._as_row`), both of which this has just changed.
            # Without it the page kept the folder the task was made in: the
            # head of the chat opened "That page is not here any more", and
            # the chat was listed under no project (fr_cd2c6e74472a). The
            # chats went out after this turn and after the naming, both of
            # which happen before this does.
            await announce_chats()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - filing is never worth an error
            log.warning("task %s could not be filed: %s", task_id, exc)

    @classmethod
    def _already_filed(cls, store, task_id: str, offered: list) -> bool:
        """Whether somebody has said where this task belongs. The fallback has not,
        unless it was the person who said it."""
        if filing.was_placed_by_person(task_id):
            return True
        owner = store.owner_of("task", task_id)
        return owner is not None and owner[1] != filing.fallback(offered)

    @classmethod
    def _move(cls, task_id: str, project_id: str) -> bool:
        """Put the task under that project, through the one move path."""
        store = owning.store()
        if store is None:
            return False
        if cls._already_filed(store, task_id, filing.choices(store)):
            return False
        if (store.owner_of("task", task_id) or ("", ""))[1] == project_id:
            return False
        done = owning.move(task_id, project_id)
        if not done.get("ok"):
            log.warning("task %s could not be moved into %s: %s", task_id,
                        project_id, done.get("why") or "")
            return False
        log.info("task %s was filed into %s by %s", task_id, project_id,
                 modeldefaults.use_model("filing", None, config))
        return True
