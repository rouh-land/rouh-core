"""What a page is drawn from: the chats, the one a tab is in, the forks beside it, and the tasks and projects.

Every reading here only reads. The lists (`chat_snapshot`, `objects_snapshot`), one chat for the handshake
(`conversation_snapshot`), its strip of forks (`fork_snapshot`), and a chat read ahead of being opened
(`chat_peek`, `chat_glance`). Telling the tabs that any of it changed is `rouh/runtime_chats_tabs.py`.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
its turns, its memory - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

from . import conversations, forks, owning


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


def chat_is_there(chat_id: str) -> bool:
    """Whether a tab can be in this chat: a real one, or a draft of one."""
    return bool(chat_id) and (conversations.chat(chat_id) is not None
                              or conversations.draft(chat_id) is not None)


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
