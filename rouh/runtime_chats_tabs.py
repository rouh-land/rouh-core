"""Where each open tab is, and telling the tabs that a chat, a task or a model has changed.

A tab is in a chat of its own with a strip of forks of its own (`tab_mark`, `tip_after`), so the lists every
tab is sent (`announce_chats`) are marked with its own. What the lists hold is
`rouh/runtime_chats_snapshots.py`.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
its tabs, the tasks of the workspace - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING

from . import conversations, forks
from .runtime_chats_snapshots import chat_is_there, chat_snapshot, fork_snapshot, objects_snapshot, strip_ids

if TYPE_CHECKING:
    from .runtime import Session


def open_tabs() -> list["Session"]:
    from .runtime import Hub

    return [tab for tab in list(Hub.sockets) if not tab.closed]


def tab_mark(tab: "Session") -> tuple[str, str, int]:
    """Where a tab is: its chat, the end of its strip, and its newest `ask`."""
    return tab.session_id, tab.tip, tab.asked


def tip_after(tab: "Session", chat_id: str, tip: str | None) -> str:
    """The end of the strip a tab moving into `chat_id` lays out.

    The one it was asked for, when it was (a fork just made, its address, the
    page connecting again). Otherwise its strip as it was, when the chat is
    on it, which is sliding along it; and the chat alone when it is not,
    which is opening another conversation."""
    if tip is not None:
        return forks.tip_for(chat_id, tip)
    if tab.session_id and chat_id in forks.strip(tab.session_id, tab.tip):
        return forks.tip_for(chat_id, tab.tip)
    return chat_id


async def tell_chats(tab: "Session") -> None:
    """The lists and this tab's own strip, to this tab alone: its strip
    changed and nothing else did, so no other tab has anything to redraw."""
    mark = tab_mark(tab)
    snapshot = await asyncio.to_thread(chat_snapshot, tab.session_id, tab.tip)
    if tab_mark(tab) == mark:
        tab.beside = strip_ids(snapshot["forks"])
    with contextlib.suppress(Exception):
        await tab.emit(dict(snapshot, type="chats", asked=mark[2]))


async def announce_chats() -> None:
    """Tell every tab that the list of chats has changed.

    Broadcast rather than answered to whoever asked, because a chat renamed on
    the phone is renamed on the desktop: there is one set of chats. Which of
    them is open is each tab's own, though (`switch_chat`), so every tab is
    sent the list marked with its own chat, and the strip of forks around it,
    which is the tab's own as well (`Session.tip`).
    """
    tabs = open_tabs()
    asked = [(tab.session_id, tab.tip) for tab in tabs]
    # Where each tab was when its lists were worked out. They are built on a
    # thread, and a tab that moves meanwhile - a fork closed, a chat opened -
    # is sent them stamped as they were (`asked`), which the page passes over,
    # and keeps the strip its move gave it here (23 October 2026: a list
    # worked out before a close laid the fork out again after it).
    marks = [tab_mark(tab) for tab in tabs]
    moving = [tab.moving for tab in tabs]

    # On a thread, all of it: every chat, and each strip of forks a tab lays
    # out. On the loop it held every socket still while it was read, after
    # every turn and every switch (23 October 2026).
    def built() -> tuple[dict, list[tuple[str, str]]]:
        base = chat_snapshot()
        mine: dict[tuple[str, str], dict] = {(base["active_chat"], ""): base}
        keys = []
        for session_id, tip in asked:
            chat = session_id or base["active_chat"]
            if not chat_is_there(chat):
                chat = base["active_chat"]
            key = (chat, tip if chat == session_id else "")
            if key not in mine:
                mine[key] = dict(base, active_chat=chat,
                                 draft=conversations.draft_row(chat),
                                 forks=fork_snapshot(*key))
            keys.append(key)
        return mine, keys

    mine, keys = await asyncio.to_thread(built)
    for tab, key, mark, on_its_way in zip(tabs, keys, marks, moving):
        snapshot = mine[key]
        # The strip can change without a switch - a fork detached or made a
        # task's chat - and whose turns each tab is shown changes with it.
        still = tab_mark(tab) == mark and not on_its_way
        if still:
            tab.beside = strip_ids(snapshot["forks"])
        # A move is counted when it is asked for and made a moment later, so a list begun between the two is
        # stamped as the newest and names the chat being left: the page went back to it in name, and passed over
        # the answer arriving in the chat it was showing (25 December 2026, a chat opened as it is answered).
        with contextlib.suppress(Exception):
            await tab.emit(dict(snapshot, type="chats", asked=mark[2] if still else mark[2] - 1))


async def _announce_workspace() -> None:
    from .runtime import Hub, workspace_tasks

    with contextlib.suppress(Exception):
        await Hub.broadcast({"type": "workspace",
                             "tasks": await asyncio.to_thread(workspace_tasks)})


async def announce_objects() -> None:
    """Tell every tab that a task, a project or an owner has changed.

    Broadcast, like the chats: there is one set of objects and one owner for
    each, so a run attached on the phone is under that task on the desktop.
    """
    from .runtime import desk, Hub

    # On a thread: it reads every task and project, which held the loop, and
    # with it the turn that made a new chat, for about 250 ms (5 October 2026).
    await Hub.broadcast(dict(await asyncio.to_thread(objects_snapshot), type="objects"))
    # A task's file taken in may have asked something, or stopped asking.
    desk.poke()


async def announce_task_chat() -> None:
    """A chat has just become a task's (`conversations.adopt_made_task`): the
    lists, the tasks and the strip of forks it left are drawn again on every tab."""
    await announce_chats()
    await _announce_workspace()
    await announce_objects()


async def announce_model_defaults() -> None:
    """Tell every tab the models have changed: a tab showing the Models page
    reads it again (`model_defaults`), and so does the This page side, which
    names Ask AI's model."""
    from .runtime import Hub

    await Hub.broadcast({"type": "model_defaults"})
