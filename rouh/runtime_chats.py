"""The chats as every tab sees them: the lists, the chat a tab is in, and the forks beside it.

- the snapshots a page is drawn from (`chat_snapshot`, `conversation_snapshot`, `fork_snapshot`,
  `objects_snapshot`) and what tells the tabs they have changed (`announce_chats`, `announce_objects`);
- opening, switching and leaving a chat (`open_thread`, `switch_chat`), a task's chats, and a fork closed,
  detached or moved (`close_fork`, `detach_fork`, `place_chat`);
- what is written in the background once something has been said: a chat's name (`ChatNames`), a run's one
  sentence (`RunSummaries`) and the project a new task belongs in (`NewTasks`).

A turn answered in a chat is `rouh/runtime_turns.py`; what is kept of a chat is `rouh/conversations.py`.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. It imports this module as it
loads, so what this needs of the process - its tabs, its turns, its memory - is imported from `runtime`
inside the function that uses it, and a name set on `runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from typing import TYPE_CHECKING

from . import (artifacts, chats as chatnames, conversations, filing, forks, memory as memory_mod, modeldefaults, owning,
               runs, runsummary)
from .config import config

if TYPE_CHECKING:
    from .runtime import Session

log = logging.getLogger("rouh")


def chat_snapshot(active: str | None = None, tip: str = "") -> dict:
    """Every chat, every folder, and which chat is the active one.

    `active` is the chat of the tab it is for. Each tab is in a chat of its
    own (`switch_chat`), so the one the list marks open is that tab's; left
    out, it is the chat the person opened last, anywhere. `tip` is the far
    end of that tab's strip of forks (`forks.strip`), which is the tab's too.

    One message rather than three, because the page draws them as one thing:
    the folders with their chats nested under them, and the unfiled chats
    below. Sending them apart means the middle column can be drawn from half
    an answer, with a chat in a folder that has not arrived yet.

    Reads every chat, so it is built on a thread, never on the loop.
    """
    from .runtime import memory

    head = conversation_snapshot(active, tip)
    # Every chat has an owner or is an orphan, and an orphan is the default.
    # Read off the one link table rather than guessed from the folder: a chat
    # can be a project's or a task's, and being a task's is what takes it out
    # of a project (`rouh/owning.py`).
    return {
        "chats": owning.decorate(memory.chats(), "chat"),
        "folders": memory.folders(),
        **head,
    }


def conversation_snapshot(active: str | None = None, tip: str = "") -> dict:
    """The part of `chat_snapshot` about the one chat a tab is in, without the lists.

    What the handshake needs to draw the conversation, and nothing that reads
    every chat: which chat it is, its row (`chat`, for its head, until the
    whole list arrives a moment later), the draft it may be, General's id, the
    chats being answered and its forks. Since 23 October 2026 the handshake is
    this and the transcript, and the lists follow it as messages of their own
    (`Session.after_ready`): until then the page waited for all of it at once,
    714 KB built one piece after another, before it showed a single message.
    """
    from .runtime import memory

    if not active or not chat_is_there(active):
        active = memory.active_chat()
    row = memory.chat(active)
    if row is not None and not row.get("draft"):
        row = (owning.decorate([row], "chat") or [row])[0]
    return {
        "active_chat": active,
        "chat": row,
        # The conversation the person is in when it is not written down yet: a
        # task opened and not talked about, or New chat with nothing said. It
        # is in none of the lists, because it is not a chat; the page keeps it
        # beside them so the head of the conversation can still say whose it
        # is. Null when the active chat is a real one.
        "draft": conversations.draft_row(active),
        # There is no General since 17 December 2026 (`conversations.GENERAL`): "" says so to the page.
        "general": "",
        # Which threads are being answered this instant. A turn belongs to the
        # thread it was asked in and goes on there after the person has opened
        # another one, so the rail is where they can see that it is still
        # talking (`Turn`). A thread they are not in that has finished
        # something carries `unread` on its own row instead.
        "answering": _answering(),
        # The forks: the chats laid out beside this one, and the ones marked
        # in its conversation (`fork_snapshot`).
        "forks": fork_snapshot(active, tip),
    }


def _answering() -> list[str]:
    """`Turns.running`, sorted, read safely from a thread while the loop may be changing it."""
    from .runtime import Turns

    for _ in range(5):
        try:
            return sorted(Turns.running)
        except RuntimeError:  # it changed size while it was read
            continue
    return []


#: How many rows of a conversation the page is sent at a time: the last ones with the
#: handshake and each switch, and each page before them as it is scrolled up to.
TRANSCRIPT_PAGE = 40


#: How much of each chat on a strip the page is handed to draw it with beside
#: the one being talked in: the last things said, each cut short. At a desk it
#: is a sliver's worth; on a phone it is the whole card a finger slides into
#: view, which has to read as the chat itself (`forkPane` in app.js).
PEEK_TURNS = 10
PEEK_CHARS = 1200


def fork_snapshot(active: str, tip: str = "") -> dict:
    """The forks, as the page lays them out around the chat the person is in.

    `strip` is every chat laid out left to right with this one among them -
    the chat it all started in, then each fork down to the tab's `tip` - with
    the last few things said in each, which is what the slivers either side of
    the conversation are drawn from. Empty when there is nothing beside this
    chat, which is nearly always. `marks` is every fork this chat has had,
    open or closed, and the message each came off after: the lines its
    conversation carries at those points, which open them again
    (`rouh/forks.py`). `bare` is whether it may be forked before anything
    is said in it (`forks.bare`), which is when the page shows Fork in a chat
    with nothing in it.
    """
    from .runtime import memory

    # Sent with every list of the chats, so the question "is this a chat" is
    # asked of its row alone: a draft has none, and nothing hangs off a draft.
    # The draft of a task's chat may still be forked from its first message,
    # which makes it a chat with nothing in it (`forks.bare`, `forks.make`).
    if not active or conversations.store().get_chat(active) is None:
        return {"strip": [], "marks": [], "bare": bool(active) and forks.bare(active)}
    laid = forks.strip(active, tip)
    strip = []
    if len(laid) > 1:
        for chat_id in laid:
            row = memory.chat(chat_id)
            if row is None:
                continue
            said = [{"role": t.get("role"), "text": (t.get("text") or "")[:PEEK_CHARS]}
                    for t in memory.transcript(chat_id, PEEK_TURNS * 2)
                    if (t.get("text") or "").strip()][-PEEK_TURNS:]
            strip.append({"id": chat_id, "title": row.get("title") or "",
                          "titled": bool(row.get("titled")),
                          "messages": int(row.get("messages") or 0),
                          "unread": bool(row.get("unread")),
                          "fork_of": row.get("fork_of") or "",
                          # The folder of the task that owns it, or "": a strip that starts in a task's
                          # chat is that task's, whether or not its row is in the page's lists yet
                          # (`chatsHomeWanted` in app/chats.js).
                          "task": row.get("task") or "",
                          "said": said})
    return {"strip": strip if len(strip) > 1 else [], "marks": forks.children(active),
            "bare": forks.bare(active)}


def objects_snapshot() -> dict:
    """The tasks and the projects, and what a new run may be started with.

    The other half of `chat_snapshot`: the chats are there, and the things a
    chat, a run or an artifact can belong to are here. One message, because the
    page draws the owner dialog from all of it at once and half of it is not a
    picture of anything.
    """
    return owning.snapshot()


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


async def open_thread(tab: "Session", chat_id: str = "", task: str = "", *,
                      alone: bool = False, redraw: bool = False, page: bool = False,
                      up: str = "") -> str:
    """Open a thread, by its own id or by the workspace task it is.

    Picking the thread is picking the task, so this is also how a task is
    opened from the index: name the task, and the conversation that task owns
    is opened in the tab that asked. Where it does not have one yet, a draft
    of one is opened instead - its id and its title, "19 Pricing", and no row - and the
    chat is written the moment something is said in it (`Turns.start`).
    Opening a task and saying nothing leaves nothing behind.

    Which conversation a task owns is a row in the link table and not a name
    that happens to match: see `rouh/conversations.py`.

    `alone` opens the chat with no fork beside it in this tab: its strip ends
    at the chat (`forks.strip`). That is Rouh in the navigation, which is the
    main conversation and nothing else (fr_5c306c1cf386). A tab already in
    the chat is not switched into it again, which would read it back for
    nothing; it is only sent its strip, now empty.

    Unless the page says it has none of it on screen (`redraw`): a page at
    the front door is in no chat, while its tab is still held in the chat it
    was in, and Rouh pressed there was answered with nothing at all
    (fr_5fcd2acebed7).

    `page` is the bottom bar's Chats pressed on a task's or a step's own page: the chat of that
    page rather than the task's own, the one it last talked in, else its task's (`up`) own
    (`conversations.chat_for_page`).
    """
    task = (task or "").strip().strip("/")
    if chat_id and alone:
        if tab.session_id == chat_id and not redraw:
            if tab.tip != chat_id:
                tab.tip = chat_id
                await tell_chats(tab)
            return chat_id
        return await switch_chat(chat_id, tab, tip=chat_id)
    if chat_id:
        return await switch_chat(chat_id, tab)
    if not task:
        return tab.session_id
    if page:
        row = await asyncio.to_thread(conversations.chat_for_page, task, (up or "").strip().strip("/"))
    else:
        row = await asyncio.to_thread(conversations.open_for_task, task)
    if row is None:
        log.warning("there is no task %s to open a thread for", task)
        return tab.session_id
    return await switch_chat(row["id"], tab)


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


async def announce_model_defaults() -> None:
    """Tell every tab the models have changed: a tab showing the Models page
    reads it again (`model_defaults`), and so does the This page side, which
    names Ask AI's model."""
    from .runtime import Hub

    await Hub.broadcast({"type": "model_defaults"})


def chat_is_there(chat_id: str) -> bool:
    """Whether a tab can be in this chat: a real one, or a draft of one."""
    return bool(chat_id) and (conversations.chat(chat_id) is not None
                              or conversations.draft(chat_id) is not None)


def open_tabs() -> list["Session"]:
    from .runtime import Hub

    return [tab for tab in list(Hub.sockets) if not tab.closed]


def chat_peek(chat_id: str, beside) -> dict | None:
    """One chat of a tab's strip of forks as that tab will read it back on sliding onto it.

    The very transcript and marks `switch_chat` would send, for a chat the
    page only shows beside the one it is in: the card it draws there is
    otherwise the last few things said, in words only, and the conversation
    read back in its place a moment after the slide - tool lines, the lines
    under each message, its own forks' marks - was the refresh Petar saw
    after the snap (fr_60918f90d0bb). Only a chat on the strip the tab is
    standing beside, which is the only chat it has any card of.
    """
    from .runtime import memory

    if not chat_id or chat_id not in (beside or ()):
        return None
    row = memory.chat(chat_id)
    if row is None:
        return None
    return {"type": "chat_peek", "id": chat_id,
            "messages": int(row.get("messages") or 0),
            "transcript": memory.transcript(chat_id, 40),
            "marks": forks.children(chat_id)}


def chat_glance(chat_id: str) -> dict | None:
    """A chat as `switch_chat` would hand it to a tab, read ahead of the press that opens it.

    Petar, 21 December 2026: "the most important thing is that chats and tasks load blazingly fast.
    I don't want to be clicking the active buttons on the side and waiting few seconds before I see
    changes on the screen." The page asks for this while the pointer rests on a chat in Active or a
    list, and for the chats in Active once it is idle, and keeps it: the press then draws the chat at
    once from what it kept, and the server's own answer to the press finds it already on the screen
    (`quickOpen` in app/chats.js). Read only: nobody is moved, nothing is marked read, and a chat
    that is not there is nothing, as `open_chat` would refuse it. The newest page of the chat, the
    same `TRANSCRIPT_PAGE` rows the switch sends, so what is drawn first is what the switch confirms.
    """
    from .runtime import memory
    from . import incognito

    if not chat_is_there(chat_id) or incognito.quiet(chat_id):
        # An incognito chat is not read ahead: it ends once nobody is in it, so nothing of it is kept.
        return None
    row = memory.chat(chat_id) or {"id": chat_id}
    transcript, older = memory.transcript_page(chat_id, TRANSCRIPT_PAGE)
    return {"type": "chat_glance", "id": chat_id, "chat": row, "transcript": transcript,
            "older": older, "last_id": memory.last_message_id(chat_id),
            "marks": forks.children(chat_id), "bare": forks.bare(chat_id)}


def strip_ids(laid: dict) -> frozenset[str]:
    """The chats of a strip, from what `fork_snapshot` said of it."""
    return frozenset(c["id"] for c in (laid or {}).get("strip") or [] if c.get("id"))


async def tell_chats(tab: "Session") -> None:
    """The lists and this tab's own strip, to this tab alone: its strip
    changed and nothing else did, so no other tab has anything to redraw."""
    mark = tab_mark(tab)
    snapshot = await asyncio.to_thread(chat_snapshot, tab.session_id, tab.tip)
    if tab_mark(tab) == mark:
        tab.beside = strip_ids(snapshot["forks"])
    with contextlib.suppress(Exception):
        await tab.emit(dict(snapshot, type="chats", asked=mark[2]))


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


async def incognito_left(chat_ids) -> None:
    """End each incognito chat among these that no open tab is in any more (`rouh/incognito.py`): it is
    deleted with everything in it."""
    from rouh import incognito

    # No list shows an incognito chat (`conversations.all_chats`), so ending one tells no tab anything.
    for chat_id in set(chat_ids or ()):
        if not incognito.quiet(chat_id):
            continue
        if any(tab.session_id == chat_id for tab in open_tabs()):
            continue
        try:
            await asyncio.to_thread(incognito.end, chat_id)
        except Exception:  # noqa: BLE001 - the next start sweeps it
            log.exception("an incognito chat could not be ended")


async def switch_chat(chat_id: str, tabs, tip: str | None = None, *,
                      redraw: bool = False, focus: int | None = None) -> str:
    """Put one chat on the screen of the tabs that asked for it, and no other.

    `tabs` is a tab, or the tabs, being moved: nearly always the one the
    press was made in. Until 29 September 2026 every open tab moved with it,
    on the grounds that the person is one person. Petar asked for the
    opposite (fr_349273a9377e): "I want to have different tabs doing different
    things for comparison purposes and multitasking". So a tab's chat is its
    own, and two tabs are two conversations side by side. The chat opened
    last, in any tab, is still written down as the active one, which is what
    a tab that names no chat of its own opens on.

    A chat that is not there, and is not a draft of one, moves nobody: a
    stale button in a tab that has been open for a day must not be able to
    move it into a conversation that does not exist.

    Each tab is handed that chat's transcript rather than being told to reload:
    what is on the screen is the conversation, and a page that had to be
    reloaded to catch up would lose whatever was half typed in the box.

    **Nothing is cancelled here.** A turn belongs to the thread it was asked
    in and goes on to the end there whatever the screen moves to, and what it
    writes is in that thread when the person comes back (`Turn`).

    **Nor is any other tab's strip touched.** Each tab moved gets the strip
    of forks it is to lay out (`tip_after`), and no other tab hears of it
    beyond the lists. Until 22 October 2026 opening a fork marked it open in
    the database for every tab, so a fork closed on one screen came back by
    itself when another screen opened it (task 62, step 62-23).

    `redraw` is the chat already on those tabs drawn again from the top, which is
    how a branch of its conversation is put on the screen (`branch_redraw`), and
    `focus` the exchange the page scrolls back to once it has.
    """
    from .runtime import memory, Session

    if isinstance(tabs, Session):
        tabs = [tabs]
    # A device stays in its own chat (`rouh/devices.py`): nothing moves it.
    tabs = [tab for tab in (tabs or []) if not tab.closed and getattr(tab, "device", None) is None]
    # The chats these tabs are leaving: an incognito one ends when nobody is in it any more.
    leaving = {tab.session_id for tab in tabs if tab.session_id and tab.session_id != chat_id}

    # The reading, on a thread: on the loop it held every socket still for as
    # long as General's forks took to read (23 October 2026). Whether it had
    # an unread mark is read before opening it takes the mark off.
    def opened() -> tuple[str, dict, list, str, bool] | None:
        if not chat_is_there(chat_id):
            return None
        from . import incognito

        unread = bool((memory.chat(chat_id) or {}).get("unread"))
        active = memory.set_active_chat(chat_id)
        transcript, older = memory.transcript_page(active, TRANSCRIPT_PAGE)
        row = memory.chat(active) or {"id": active}
        # Said on the row, so the page keeps no copy of it to draw the next time (`quickKeep`).
        if incognito.quiet(active):
            row = dict(row, incognito=True)
        return (active, row, transcript, older, unread, memory.last_message_id(active))

    for tab in tabs:
        tab.moving += 1
    try:
        return await _switched(chat_id, tabs, tip, opened, leaving, redraw=redraw, focus=focus)
    finally:
        for tab in tabs:
            tab.moving -= 1


async def _switched(chat_id: str, tabs: list, tip: str | None, opened, leaving: set, *,
                    redraw: bool, focus: int | None) -> str:
    """The move itself (`switch_chat`)."""
    from .runtime import memory, Turns

    got = await asyncio.to_thread(opened)
    if got is None:
        return tabs[0].session_id if tabs else await asyncio.to_thread(memory.active_chat)
    active, row, transcript, older, was_unread, last_id = got
    strips: dict[str, dict] = {}

    # Where each tab's strip ends now, the forks laid along it and the line under its box, in one trip
    # to a thread: they were three, one after another, and each waited its turn for a thread and for
    # Python's lock, which made a switch of 50 ms of reading answer in 200 to 300 (Petar, 21 December
    # 2026: "chats and tasks load blazingly fast").
    def laid_out(tab) -> tuple[str, dict, dict]:
        from . import claude_code_chats

        end = tip_after(tab, active, tip)
        laid = strips.get(end)
        if laid is None:
            laid = fork_snapshot(active, end)
        try:
            line = claude_code_chats.status_of(getattr(tab, "me", None), active, config)
        except Exception:  # noqa: BLE001 - a chat opens without its line
            log.exception("the Claude Code line of %s could not be read", active)
            line = {"on": False}
        return end, laid, line

    for tab in tabs:
        end, laid, line = await asyncio.to_thread(laid_out, tab)
        # The conversation may have gone on since it was read above: a chat opened as its first message is asked
        # was drawn with no answer when the answer was whole by now, and stayed so (25 December 2026).
        for _ in range(3):
            newest = await asyncio.to_thread(memory.last_message_id, active)
            if newest == last_id:
                break
            (transcript, older), last_id = await asyncio.to_thread(
                lambda: (memory.transcript_page(active, TRANSCRIPT_PAGE), newest))
        strips.setdefault(end, laid)
        tab.tip = end
        tab.session_id = active
        # In the same breath, before anything can be sent: a turn in the chat
        # being left goes on reaching this tab while it is on the same strip.
        tab.beside = strip_ids(laid)
        # Words said into the chat being left are not a question asked in the
        # one being opened, and neither is the clock that was going to answer
        # them (`Session.not_finished_yet`).
        tab.stop_waiting()
        tab.pending.clear()
        # A turn already running in the chat being opened, so a page that walks
        # back into one shows it still running, with what it has written so far,
        # and goes on receiving the rest of it live. Read now, when the tab is in the
        # chat, or what is written before then reaches neither.
        turn = Turns.of(active)
        running = turn.picture(last_id) if turn is not None else None
        with contextlib.suppress(Exception):
            said = {"type": "chat_switched", "chat": row,
                    "transcript": transcript, "older": older, "running": running,
                    "last_id": last_id, "forks": laid, "asked": tab.asked,
                    # The line under the message box when Claude Code answers the chat (`claude_code_chats`).
                    "claude_code": line}
            if redraw:
                said["redraw"] = True
                if focus:
                    said["focus"] = int(focus)
            await tab.emit(said)
    # The lists, to every tab, only when opening the chat changed them: its
    # unread dot went. The tab that moved has its chat and its strip in the
    # switch itself, and every other tab's lists are as they were. Until 23
    # October 2026 every move along a strip of forks sent the whole list of
    # chats to every tab, and each tab drew it all again.
    if was_unread:
        await announce_chats()
    if leaving:
        await incognito_left(leaving)
    for tab in tabs:
        warm_later(tab, active)
    return active


def warm_later(tab, chat: str, *, spare: bool = False) -> None:
    """The chat a tab has just opened started on Claude Code before its message, once the tab is still on it
    `claude_code_chats.WARM_AFTER` seconds later, so scrolling through chats wakes none of them; and with
    `spare`, the next new chat too (`claude_code_chats.warm`, task 232). Beside the tab, never in its way."""
    from .runtime import brain
    from . import claude_code_chats

    who = getattr(tab, "me", None)
    if who is None or not chat or getattr(tab, "device", None) is not None:
        return

    async def later() -> None:
        try:
            await asyncio.sleep(claude_code_chats.WARM_AFTER)
            if tab.closed or tab.session_id != chat:
                return
            await claude_code_chats.warm(brain, chat, who, "open")
            if spare and not tab.closed:
                await claude_code_chats.warm_spare(brain, who)
        except Exception:  # noqa: BLE001 - the message starts it, as it always did
            log.exception("chat %s could not be started on Claude Code ahead of its message", chat)

    errand = getattr(tab, "errand", None)
    if errand is not None:
        errand(later())


async def _claude_code_line(tab, chat: str) -> dict:
    """What the line under the message box says of a chat answered by Claude Code: its model, how full its
    session is and what it has cost at list prices; ``{"on": False}`` for any other chat (`claude_code_chats`)."""
    from . import claude_code_chats

    try:
        return await asyncio.to_thread(claude_code_chats.status_of, getattr(tab, "me", None), chat, config)
    except Exception:  # noqa: BLE001 - a chat opens without its line
        log.exception("the Claude Code line of %s could not be read", chat)
        return {"on": False}


async def branch_redraw(chat_id: str, root: int, changed) -> None:
    """Put the branch of a chat's conversation that is being read on every tab in it.

    `changed` is the tries that came on or off the screen (`memory.pick_version`,
    `memory.took_branch`). When any of them is outside the exchange `root`, what
    follows it is another conversation now, so the chat is drawn again from the top,
    canvas and all, and the page goes back to the exchange. When only that exchange
    changed, the page already has it, and only the cards a try of it revised are
    drawn again as this branch has them (`artifacts.on_branch`).
    """
    from .runtime import memory

    changed = set(changed or ())
    if not changed:
        return
    tabs = [tab for tab in open_tabs() if tab.session_id == chat_id and not tab.closed]
    if any(key[0] != int(root) for key in changed):
        if tabs:
            await switch_chat(chat_id, tabs, tip=None, redraw=True, focus=int(root))
        return
    if not artifacts.enabled():
        return
    firsts = await asyncio.to_thread(memory.tries_of, chat_id, changed)
    specs = await asyncio.to_thread(artifacts.made_in_any, firsts, chat_id)
    for spec in specs:
        for tab in tabs:
            with contextlib.suppress(Exception):
                await tab.send({"type": "ui", "spec": spec, "in_place": True})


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


class ChatNames:
    """A chat named in the background, from its first message and else from its first exchange.

    It starts the moment the person's first words in a new chat arrive, beside
    the answer and never in front of it (`early`): Petar, 17 December 2026, "It
    bugs me that a new chat gets title and emoji only after the answer has come
    back." Naming is a nicety and the answer is not: the call is never waited
    for by the turn, and a naming that fails or is slow leaves the turn
    untouched. When it gave nothing, the chat is named after the turn from its
    first exchange, as it always was (`maybe_name`).

    A chat is named once. `titled` is what says whether it has been, so a title
    the person typed themselves is never written over, nor one Rouh gave it
    because they asked (`rename_this_chat`), and a chat whose naming
    failed is tried again after the next turn - which is what "still untitled
    after a couple of turns" means in practice. Nothing retries inside one
    attempt: if the model is down, the next turn is soon enough.
    """

    #: Chats being named this instant, so two turns finishing together do not
    #: ask for the same title twice.
    working: set[str] = set()

    @classmethod
    def maybe_name(cls, chat_id: str) -> None:
        """Name this chat if it still needs one. Returns at once."""
        from .runtime import memory

        if not chat_id or chat_id in cls.working:
            return
        row = memory.chat(chat_id)
        if row is None or row["titled"] or row["messages"] < 2:
            return
        from . import incognito

        if incognito.quiet(chat_id):   # its words go to no model but the one answering in it
            return
        from . import freechat

        if freechat.is_free(chat_id):  # named after its first message, by nobody (`freechat._name_it`)
            return
        cls.working.add(chat_id)
        try:
            task = asyncio.ensure_future(cls._name(chat_id))
        except RuntimeError:                       # no loop: nothing to name on
            cls.working.discard(chat_id)
            return
        task.add_done_callback(lambda _t: cls.working.discard(chat_id))

    #: How long a title written from the first message waits for the chat to be
    #: written down. The question is written once the answer starts, and the
    #: title is usually back before that; a turn that never answers leaves it
    #: to the naming after the next one.
    EARLY_WAIT = 120.0

    @classmethod
    def early(cls, chat_id: str, words: str) -> None:
        """Name this chat from its first message, now, beside the answer. Returns at once.

        Only a chat with nothing said in it yet and no title, and never General, which is
        always called General. A task's own
        conversation is called after its task, and anything already named or
        already talked in is `maybe_name`'s.
        """
        from .runtime import memory

        if (not chat_id or chat_id == conversations.GENERAL or chat_id in cls.working
                or not (words or "").strip()):
            return
        try:
            row = memory.chat(chat_id)
        except Exception:  # noqa: BLE001 - a title is never worth a turn
            log.exception("chat %s could not be read to name it", chat_id)
            return
        if row is None or row["titled"] or row["messages"]:
            return
        from . import incognito

        if incognito.quiet(chat_id):
            return
        from . import freechat

        if freechat.is_free(chat_id):
            return
        cls.working.add(chat_id)
        try:
            task = asyncio.ensure_future(cls._name_early(chat_id, words))
        except RuntimeError:
            cls.working.discard(chat_id)
            return
        task.add_done_callback(lambda _t: cls.working.discard(chat_id))

    @classmethod
    async def _name_early(cls, chat_id: str, words: str) -> None:
        from .runtime import memory

        named = False
        try:
            began = time.monotonic()
            try:
                title = await chatnames.suggest(chatnames.first_words_text(words), memory_mod.MAX_TITLE,
                                                session_id=chat_id)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - no model to ask is the case words_name is for
                log.info("chat %s could not be named by a model: %s", chat_id, exc)
                title = ""
            # No model could name it (chat not set up, or the call failed): named from the person's
            # own first words rather than left as one more "New chat" (words_name, `rouh/first_ready.py`).
            from_words = False
            if not title:
                from . import first_ready

                if await asyncio.to_thread(first_ready.on_here, "words_name"):
                    title = chatnames.ensure_emoji(first_ready.words_title(words))
                    from_words = bool(title)
            if not title:
                return
            # The chat is a draft until its question is written, which is when
            # the answer starts; the title waits for it rather than being lost.
            while True:
                row = await asyncio.to_thread(memory.chat, chat_id)
                if row is None:
                    return
                if not row.get("draft"):
                    break
                if time.monotonic() - began > cls.EARLY_WAIT:
                    log.info("chat %s was never written; its early title %r is dropped", chat_id, title)
                    return
                await asyncio.sleep(0.25)
            named = await cls._give(chat_id, title)
            if named:
                log.info("named chat %s %r from its first message in %.1f s", chat_id, title,
                         time.monotonic() - began)
                if from_words:
                    from . import first_ready

                    await asyncio.to_thread(first_ready.named, chat_id, title)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a title is never worth an error
            log.warning("could not name chat %s from its first message: %s", chat_id, exc)
        finally:
            if not named:
                # The turn may have finished while this was asking, and its
                # naming was left to this one: it is the exchange's turn now.
                cls.working.discard(chat_id)
                cls.maybe_name(chat_id)

    @classmethod
    async def _give(cls, chat_id: str, title: str) -> bool:
        """Give the chat this title unless somebody named it meanwhile, and tell every page."""
        from .runtime import memory

        # Checked again here: the person may have typed a name of their own
        # while the model was writing one, and what they typed wins.
        row = memory.chat(chat_id)
        if row is None or row["titled"]:
            return False
        memory.rename_chat(chat_id, title)
        # A chat made a task before it had a name made an "Untitled task",
        # and the name it has now is the task's too.
        if await asyncio.to_thread(conversations.name_untitled_task, chat_id, title):
            await _announce_workspace()
            await announce_objects()
        await announce_chats()
        return True

    @classmethod
    async def _name(cls, chat_id: str) -> None:
        try:
            # How the chat began, and not how it is going: the newest rows of
            # a turn that called a few tools are tool calls with no words in
            # them, which named nothing, and a later quiet exchange then named
            # the chat after itself (`conversations.opening`).
            exchange = await asyncio.to_thread(
                lambda: chatnames.exchange_text(
                    conversations.opening(chat_id, chatnames.TURNS)))
            if not exchange:
                return
            title = await chatnames.suggest(exchange, memory_mod.MAX_TITLE, session_id=chat_id)
            if title and await cls._give(chat_id, title):
                log.info("named chat %s %r", chat_id, title)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a title is never worth an error
            log.warning("could not name chat %s: %s", chat_id, exc)


class RunSummaries:
    """What each run was for, in one sentence, written in the background.

    `runsummary.py` says why and what. This is when: the moment a run is
    written down with its brief (`runs.record` calls `want`), whenever the one
    program says a run changed (`on_runs`), and once at start for every run of
    the last few days that has none yet. One at a time, because nobody is
    waiting on any of them and a backfill of a hundred must not hold up the
    naming of a chat.
    """

    #: Every run the model was asked about since this process started,
    #: answered or not, so a run that could not be given a sentence is not
    #: asked again on every tool call it makes (`runsummary.py`, "Written
    #: once"). A run looked at before its brief was written down is not in it:
    #: the one program's news of a run can arrive before `starting` has
    #: recorded what it was asked, and that run is asked about once it has.
    asked: set[str] = set()
    #: The runs being looked at this instant, so two news of one run do not
    #: ask twice, and the ones that had news while they were: looked at again
    #: straight after, because that news may be the brief arriving.
    working: set[str] = set()
    again: set[str] = set()
    loop: asyncio.AbstractEventLoop | None = None
    _one_at_a_time: asyncio.Semaphore | None = None

    @classmethod
    async def start(cls) -> None:
        """Take the running loop, and give the recent runs with none a sentence."""
        cls.loop = asyncio.get_running_loop()
        cls._one_at_a_time = asyncio.Semaphore(1)
        runs.on_brief = cls.want
        since = time.time() - runsummary.BACKFILL_DAYS * 86400
        every = await asyncio.to_thread(runs.all_runs, parent=None)
        wanting = [row.id for row in every
                   if row.brief and not row.summary and row.started_at >= since]
        if wanting:
            log.info("%d run(s) of the last %d days have no sentence yet; writing them",
                     len(wanting), runsummary.BACKFILL_DAYS)
        for run_id in wanting:
            cls.want(run_id)

    @classmethod
    def want(cls, run_id: str) -> None:
        """Give this run its sentence if it has none. Returns at once, from any thread."""
        loop = cls.loop
        if not run_id or run_id in cls.asked or loop is None or loop.is_closed():
            return
        if run_id in cls.working:
            cls.again.add(run_id)
            return
        cls.working.add(run_id)
        try:
            loop.call_soon_threadsafe(lambda: asyncio.ensure_future(cls._write(run_id)))
        except RuntimeError:                      # the loop is going away
            cls.working.discard(run_id)

    @classmethod
    async def _write(cls, run_id: str) -> None:
        from .runtime import _announce_tasks

        try:
            async with cls._one_at_a_time:
                row = await asyncio.to_thread(runs.get, run_id)
                if row is None or not row.brief:
                    return
                cls.asked.add(run_id)
                if row.summary or row.parent_run_id:
                    return
                said = await runsummary.write(row.title, row.brief, subject=run_id)
                if not said:
                    return
                await asyncio.to_thread(runs.record, run_id, make=False, summary=said)
                log.info("run %s is for: %s", run_id, said)
            await _announce_tasks()
        except Exception as exc:  # noqa: BLE001 - a sentence is never worth an error
            log.warning("run %s was given no sentence: %s", run_id, exc)
        finally:
            cls.working.discard(run_id)
            if run_id in cls.again:
                cls.again.discard(run_id)
                cls.want(run_id)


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


def after_a_turn(chat_id: str) -> None:
    """What the chats do when a turn in one of them finishes.

    Two things, both of which the person sees in the middle column:

    1. the list is sent again, because that chat has just moved to the top of
       it and its message count has gone up. Without this a list left open
       while somebody talks is a list of what was true when they opened it;
    2. the chat is named, if it has no name yet.

    Neither is worth an error and neither is waited for. Returns at once.
    """
    ChatNames.maybe_name(chat_id)
    # General's running summary moves on, if enough fell out of its window (`rouh/general_summary.py`).
    try:
        from . import general_summary

        general_summary.after_a_turn(chat_id)
    except Exception:  # noqa: BLE001 - never worth the turn that finished
        log.exception("General's summary could not be started")
    # The loop is looked for before the coroutine is made, not after: a
    # coroutine handed to `ensure_future` outside a loop is left never awaited,
    # which Python reports as a warning from wherever the garbage collector
    # happens to be.
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(announce_chats())
    # And the objects, but only when this turn made a task: the person asked
    # for one out loud and the model called `make_a_task`, and the rail's Tasks
    # list would otherwise not show it until something else happened
    # (`conversations.promotion_to_announce`). A task made inside the project
    # the person named is already where it belongs, and `NewTasks` leaves it
    # there; one moved with `move_task` told every tab itself, at once.
    promoted = conversations.promotion_to_announce()
    if promoted:
        loop.create_task(announce_objects())
        loop.create_task(_announce_workspace())
        NewTasks.maybe_file(promoted)
