"""A conversation as a row, and the row as the page reads it.

What the other parts of `conversations` stand on is here: the one store
(`store`), what an untitled chat is called and what counts as untitled, how
long a name may be, a chat's row in the words the page uses (`_as_row`), and
which project a thing is filed under, whoever holds it (`project_of`).

Part of `conversations`; callers reach every name they use as
`conversations.<name>`.
"""
from __future__ import annotations

from . import chats as chat_titles
from . import objects

#: The id of the chat that was General, the one thread that was always there, until 17 December 2026.
#: Petar that day: "Separate chats, and no General at all ... The 'New chat…' box is the one place to write,
#: so a person never has to choose a chat before speaking. Rouh names the chat and files it, which covers
#: General's job" ("Okay, do that."). Its messages are an ordinary chat now, "Earlier messages"
#: (`0320_general_retired`, which keeps what it was so it can be undone), and nothing falls back to it:
#: what used to be said in General is said in a chat of its own (`fresh`). The id is kept for two things
#: only: that chat is long, so it is still sent as a window of its newest messages (`chatkinds.profile`),
#: and the running summary of what fell out of that window is told in every chat (`general_summary`).
GENERAL = "conversation"

#: What a chat with no title of its own is called. The same standing title
#: `memory.py` has always handed the page.
UNTITLED = "\N{SPEECH BALLOON} New chat"


def is_untitled(title: str | None) -> bool:
    """Whether a title is really no title at all.

    Empty is, and so are the words of the standing title, with or without a
    picture in front of them. Those words were once written down as a chat's
    name - a run started in a chat before it had been named copied what the
    row showed into it, on 22 September 2026 - and a chat with a name is never
    named again (`ChatNames`), so that chat said "New chat" for good. The page
    also offers the name on screen to be typed over, and pressing OK on
    "💬 New chat" is not choosing it. So those words are read as untitled
    wherever they came from, and never stored as a name.
    """
    words = " ".join((title or "").split())
    while words and chat_titles.is_emoji(words[0]):
        words = words[1:].strip()
    return words.casefold() in ("", "new chat")


#: The longest a chat's title may be, and a project's name. The same two
#: numbers `memory.py` kept when these were its own rows.
MAX_TITLE = 60
MAX_PROJECT_NAME = 40


def title_cut(title: str) -> str:
    """A chat's title within `MAX_TITLE`: a longer one ends after a whole word, with "…", never in the middle
    of a word as if the screen had lost the rest (trial 4630, 30 December 2026)."""
    title = str(title or "").strip()
    if len(title) <= MAX_TITLE:
        return title
    kept = title[:MAX_TITLE - 1]
    if not title[MAX_TITLE - 1].isspace() and " " in kept[MAX_TITLE // 2:]:
        kept = kept.rsplit(None, 1)[0]
    return kept.rstrip(" ,;:-") + "…"


def store() -> objects.ObjectStore:
    """The store every one of these tables is read and written through.

    `objects.shared_store` is the one connection: runs, artifacts and
    conversations are rows of the same five tables, and two connections to one
    file would be two locks that know nothing about each other.

    This one raises rather than answering None, which is the difference between
    the conversations and the other two. A run register that cannot be opened
    costs a task list and a card falls back to the old screen; a conversation
    store that cannot be opened means there are no conversations, and drawing
    an empty page over a database that is perfectly fine is worse than saying
    so. It is also why this is not behind `objects.enabled()`: since step three
    there is nowhere else for a conversation to live.
    """
    st = objects.shared_store(even_when_off=True)
    if st is None:                                           # pragma: no cover
        raise RuntimeError("the object store could not be opened")
    return st


def close() -> None:
    """Let the file go. Only a check of somebody's own needs this."""
    objects.close_shared()


def _as_row(chat: objects.Chat, *, task: objects.Task | None = None,
            project: str | None = None, said: int = 0,
            thread: bool = False, filed_at: float | None = None) -> dict:
    """One chat, in the words the page and the rest of Rouh already use.

    `task` is the task that owns it, if one does, and is what makes the row a
    piece of numbered work: `task` carries the folder the person says out loud
    and `number` carries the number. A loose chat has neither and says so.

    `thread` is whether this is **the** conversation of that task, the one
    opening the task opens (`_chat_of`), rather than another chat somebody
    put under it with Move this chat. The page needs to know which: the
    task's own address brings back its own conversation, so any other chat
    under it has to be named in the address beside it (`addrIsTheChats`).
    """
    title = (chat.title or "").strip()
    if is_untitled(title):
        title = ""
    if task is not None:
        title = _unnumbered(title, task.number)
    return {
        "id": chat.id,
        "title": title or UNTITLED,
        "titled": bool(title),
        "folder_id": project,
        # The workspace folder this chat **is**, written out from the task row
        # that owns it rather than matched to it by name.
        "task": task.folder if task else "",
        # And that task's id, because a folder is an address and not a name to
        # act on: deleting a thread that is a task deletes the task, and the
        # one delete takes ids (`owning.remove`).
        "task_id": task.id if task else "",
        "number": task.number if task else None,
        # The task's own words, and when the chat was given to it: a chat filed into a task stays in the
        # list under its own name, tagged with the task, "now in" it for a day after the move (Petar,
        # 16 December 2026: "A chat that was filed into a task does NOT disappear from the chat list").
        "task_title": task.title if task else "",
        "filed_at": filed_at if task is not None else None,
        "loose": task is None,
        "thread": bool(task is not None and thread),
        "pinned": bool(chat.pinned),
        "unread": bool(chat.unread),
        "created_at": chat.created_at,
        # What the page orders the list by and writes "3 min ago" from: when
        # the person last used this chat, which is speaking in it or editing
        # it and never opening it. `last_spoke` is the other clock and the
        # page has no use for it.
        "updated_at": chat.last_activity,
        "messages": said,
    }


def _unnumbered(title: str, number: int | None) -> str:
    """A task's chat's title without the task's number in front of it.

    Until 29 September 2026 the chat a task opened was titled "💬 3 Project
    documents", and every row that draws it puts the task's number at its end,
    so the Chats list read "💬 3 Project documents 3" (fr_056661da4c08). A chat
    is titled by its task's name alone now (`_drafted_title`); this is for the
    ones already written down with the number, and only takes it off when it
    is the number of the task that holds the chat.
    """
    if number is None or not title:
        return title
    head = ""
    if chat_titles.starts_with_emoji(title):
        head, _, rest = title.partition(" ")
        head += " "
    else:
        rest = title
    lead, _, name = rest.partition(" ")
    if lead != str(number) or not name.strip():
        return title
    return head + name.strip()


def _project_over(st: objects.ObjectStore, kind: str, obj_id: str) -> str | None:
    """Which project this is filed under, walking up whatever owns it.

    A chat a task owns is in the task's project, because ownership points down
    `project > task > chat` and a chat has one owner at most: filing the chat
    under a project would mean taking it away from its task. So the question is
    asked of whoever holds it.
    """
    seen = 0
    while seen < len(objects.KINDS):
        owner = st.owner_of(kind, obj_id)
        if owner is None:
            return None
        if owner[0] == "project":
            return owner[1]
        kind, obj_id = owner
        seen += 1
    return None


def project_of(kind: str, obj_id: str) -> str:
    """Which project this object is filed under, or "" for none.

    The public way to ask `_project_over`, for a caller that has an id and no
    store: a kept note wants the project the conversation is in
    (`rouh/keeping.py`), and reading the whole `chat` row to find it would be
    a page of work for one string.
    """
    return _project_over(store(), kind, obj_id) or ""
