"""Opening, switching and leaving a chat: the chat on a tab's screen, changed.

By its own id or by the task it is (`open_thread`), the move itself (`switch_chat`), the branch of a
conversation put on the screen (`branch_redraw`), and what a move brings with it: an incognito chat left by
everybody ended (`incognito_left`), and Claude Code started ahead of the first message (`warm_later`).

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
its turns, its brain, its memory - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING

from . import artifacts, conversations
from .config import config
from .runtime_chats_snapshots import chat_is_there, fork_snapshot, strip_ids, TRANSCRIPT_PAGE
from .runtime_chats_tabs import announce_chats, open_tabs, tell_chats, tip_after

if TYPE_CHECKING:
    from .runtime import Session

log = logging.getLogger("rouh")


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
