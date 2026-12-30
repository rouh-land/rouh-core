"""Where a chat sits: a fork closed (`close_fork`) or detached into a task (`detach_fork`), and a chat moved
under a task, a chat or nothing (`place_chat`).

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
its tabs, its task list - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from . import forks, owning
from .runtime_chats_switching import switch_chat
from .runtime_chats_tabs import announce_chats, announce_objects, tell_chats

if TYPE_CHECKING:
    from .runtime import Session

log = logging.getLogger("rouh")


async def close_fork(chat_id: str, tab: "Session") -> None:
    """Take a fork off this tab's strip, and put the tab back where it came off.

    The cross in the corner of a fork, and the person saying they are done
    with it: "I want to fully return to the main chat or thread". Every fork
    below it goes with it, because the strip now ends at the chat it came
    off. Nothing is deleted; the mark in the parent's conversation opens it
    again. A tab in the fork, or in a fork of it, moves to the chat it came
    off; a tab beside it is only sent its strip again.

    This tab and no other. The phone, the Mac and a second tab each keep
    their own strip: one that is in the fork stays in it, and a fork closed
    here is never laid out again here by anything they do.
    """
    parent = forks.close(chat_id)
    if not parent or chat_id not in forks.strip(tab.session_id, tab.tip):
        await tell_chats(tab)
        return
    if chat_id in forks.lineage(tab.session_id):
        await switch_chat(parent, tab, tip=parent)
        return
    tab.tip = parent
    await tell_chats(tab)


async def detach_fork(chat_id: str, task_id: str, emit) -> None:
    """Make a fork a chat of the task the person picked, and lay out every
    tab again.

    The tab that asked is answered as a move, because it is one: `attached`,
    the answer `attach` gives, so it says where the chat went (`movedTell`)
    or why it would not. It is sent before the lists, as `attach` sends it,
    because the page reads where the chat was out of the lists it still has.

    The unlinked chain on a fork's card, "Detach from parent chat", which
    since 6 October 2026 opens a picker of tasks first: a fork is detached
    into a task or not at all, so no chat is left loose
    (`owning.detach_fork_into`). Nobody is moved: a tab in the fork stays in
    it, now that task's chat with its own forks still beside it, and a tab in
    the chat it came off sees it gone from beside that chat and its mark
    saying it was detached. Every tab is sent the lists again, which the
    detached chat is in from now on, under its task.
    """
    from .runtime import Hub, task_list

    got = await asyncio.to_thread(owning.detach_fork_into, chat_id, task_id)
    await emit(dict(got, type="attached", kind="chat", id=chat_id))
    if not got.get("ok"):
        return
    log.info("fork %s is detached into task %s", chat_id, task_id)
    await announce_objects()
    await announce_chats()
    await Hub.broadcast({"type": "tasks", "tasks": await task_list()})


async def place_chat(chat_id: str, to: str, target: str, tab: "Session") -> None:
    """Move this chat: to Your Chats, a task or step, or under another chat (`rouh/chatmove.py`).

    Answered as every move is, `attached`, before the lists, so the page says where it went
    (`movedTell`); `under` names the chat it went under. The tab that moved the chat it is in, or one on
    its strip, is put in that chat again at once, laid out where it is now: alone, or beside the chat it
    went under. Its strip as it was still showed the chat it left, and the lists every tab is sent next
    can take seconds on a big workspace, longer than the page waits for a move (`moveAsked`).
    """
    from .runtime import Hub, task_list
    from . import chatmove

    got = await asyncio.to_thread(chatmove.move, chat_id, to, target)
    await tab.emit(dict(got, type="attached", kind="chat", id=chat_id))
    if not got.get("ok"):
        return
    log.info("chat %s is moved to %s %s", chat_id, to, target)
    if tab.session_id == chat_id or chat_id in (tab.beside or ()):
        await switch_chat(chat_id, tab, tip=chat_id)

    # Beside the tab, never in its way: the lists of every task can take seconds on a big workspace,
    # and the tab's next ask (Move this chat opened again, a word typed) waited behind them.
    async def tell_everyone() -> None:
        try:
            await announce_chats()
            await announce_objects()
            await Hub.broadcast({"type": "tasks", "tasks": await task_list()})
        except Exception:  # noqa: BLE001 - the move is made; the lists come with the next change
            log.exception("the lists after chat %s was moved could not be sent", chat_id)

    tab.errand(tell_everyone())
