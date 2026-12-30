"""The numbered work as its pages and lists ask for it: every task, and the chat each one opens.

The list of tasks (`tasks`), and the conversation a press on a task's or a
step's own page leads to: its own or a draft of it (`open_for_task`), a new one
about it (`start_for_task`), the one its question is answered in
(`answer_for_task`), and the one the bottom bar's Chats goes to
(`chat_for_page`).

Part of `conversations`; callers reach every name they use as
`conversations.<name>`.
"""
from __future__ import annotations

from . import objects
from .conversations_chats import chat, task_by_folder
from .conversations_drafts import draft_row, open_draft
from .conversations_rows import store


def _chat_of(st: objects.ObjectStore, task_id: str) -> dict | None:
    """The conversation a task owns, if it has one yet.

    A task owns one chat in practice and the store would allow several, so the
    oldest link wins and the rest are ignored rather than being an error: two
    rows both claiming to be task 30 is what this whole model exists to stop,
    and the way to stop it is to answer with one.
    """
    for _kind, obj_id in st.children_of("task", task_id, "chat"):
        found = chat(obj_id)
        if found is not None:
            return found
    return None


def _task_at(rel: str) -> objects.Task | None:
    """The task at this folder, taking in a folder made by hand on the way."""
    rel = (rel or "").strip().strip("/")
    task = task_by_folder(rel)
    if task is None:
        reconcile()
        task = task_by_folder(rel)
    return task


def open_for_task(rel: str) -> dict | None:
    """The conversation that **is** this task: its own, or a draft of it.

    Opening a task is opening its conversation, but opening is not saying
    anything. A task that has a chat hands that chat back. A task that has
    none is handed a draft of one (`open_draft`): an id and a title and no
    row, so the page can stand in the task's conversation and say nothing in
    it, and nothing is left behind when it walks away. The chat is written the
    moment something is put in it (`make`), under the same id, owned by the
    task and titled by its name.

    Until 23 September 2026 the chat was made here, on the press. Every task
    the person ever clicked on was left owning an empty chat: fifteen of them
    on the live database that day, task 08 among them, which is how a task
    nobody had ever talked about came to say "1 chat" on its own page.

    None when there is no such task, which after a reconcile means there is no
    such folder either.
    """
    task = _task_at(rel)
    if task is None:
        return None
    st = store()
    found = _chat_of(st, task.id)
    if found is not None:
        return found
    return draft_row(open_draft(task_id=task.id))


def chat_for_page(rel: str, up: str = "") -> dict | None:
    """The chat the bottom bar's Chats goes to from a task's or a step's own page.

    Petar, 17 December 2026, on a phone on step 197-09: "I press chat and I expect to go to a chat that
    is relevant to the tasks either the main 197 or the specific chat of 197-09 if it exists. Instead it
    takes me to the list of chats." So: of the chats this task or step holds, the one last written in;
    a step that holds none goes to its task's (`up`) own conversation, and a task that holds none is
    handed the draft of its own (`open_for_task`), exactly as opening it would. None when there is no
    such task.
    """
    task = _task_at(rel)
    if task is None:
        return open_for_task(up) if up else None
    st = store()
    held = [row for row in (st.get_chat(obj_id) for _kind, obj_id
                            in st.children_of("task", task.id, "chat")) if row is not None]
    if held:
        newest = max(held, key=lambda row: (row.last_activity or 0, row.last_spoke or 0, row.created_at or 0))
        return chat(newest.id)
    if up and up.strip("/") != (rel or "").strip("/"):
        found = open_for_task(up)
        if found is not None:
            return found
    return open_for_task(rel)


def start_for_task(rel: str) -> str | None:
    """A new conversation about this task, not written down yet, and its id.

    The one chat button on a task's or a step's own page, **Start chat**
    (`taskpage.js`). Petar, 23 September 2026: "i don't need a button to
    continue chat, I need a button to start a chat". So the press always puts
    the person in an empty conversation about the task, never back into one
    with something in it:

    - A task nobody has talked about yet is handed the draft of its own
      conversation, the same draft opening the task hands out
      (`open_for_task`), and the first thing said makes it the task's own.
    - A task that has its conversation already is handed a draft of another
      one, which the first thing said files under the task as a chat of its
      own, named from what is said in it (`make`). The task's own is left
      where it is: opening the task, its line in the rail and its number said
      out loud all still go back to it, and the task's page lists every chat
      it holds under Chats.

    Pressed again before anything is said, it hands back the same draft
    (`open_draft`), so two presses are not two chats. None when there is no
    such task.
    """
    task = _task_at(rel)
    if task is None:
        return None
    return open_draft(task_id=task.id)


def answer_for_task(rel: str) -> str | None:
    """The conversation an answer from this task's question box goes into,
    and its id.

    Petar, 24 September 2026 (fr_d262eeec7d44): "when a decision is required
    of me, the cards provide choices, but that should go to the main chat,
    not opne a new chat. only open a new chat If there was no such chat
    before that." Until then an answer was Start chat with words on it
    (`start_for_task`), so a task that had its chat already was handed a
    second one for every answer: task 61 had "Acme website architecture
    review", and answering its question made "Website content integration
    task" beside it.

    So an answer goes into the chat the task already has (`answering_chat`),
    where what was said before it is, and a task that has none is handed the
    draft of its own conversation, which the answer makes the task's own
    (`open_draft`), exactly as opening the task would. None when there is no
    such task.
    """
    task = _task_at(rel)
    if task is None:
        return None
    found = answering_chat(task.id)
    return found.id if found is not None else open_draft(task_id=task.id)


def answering_chat(task_id: str) -> objects.Chat | None:
    """Of the chats this task holds, the one its question is answered in, or
    None when it holds none yet.

    The one the question was raised in: a task asks because a job working on
    it stopped to ask, and that job was started from a conversation (the
    `from` reference every job the voice starts carries), so of the task's
    own chats it is the one the newest job about it came from. Where no job
    was ever started from any of them, it is the task's own conversation,
    the oldest, which is the one opening the task brings back (`_chat_of`).
    A job started from a chat the task does not hold - General, a loose chat,
    a fork - says nothing about which of the task's is meant, and is not
    counted.
    """
    st = store()
    held = [row for row in (st.get_chat(obj_id) for _kind, obj_id
                            in st.children_of("task", task_id, "chat")) if row is not None]
    if not held:
        return None
    raised, newest = "", None
    for row in held:
        for link in st.refs("from", src_type="run", dst_type="chat", dst_id=row.id):
            run = st.get_run(link.src_id)
            if run is not None and (newest is None or run.started_at > newest):
                raised, newest = row.id, run.started_at
    return next((row for row in held if row.id == raised), held[0])


def tasks(*, reconcile_first: bool = True) -> list[dict]:
    """Every piece of numbered work, highest number first.

    Answered from the rows, which are the truth. The workspace is read on the
    way past so that a folder somebody made by hand is taken in first: that is
    an inbound change, not an override, and after it the row is what this
    answers from.
    """
    if reconcile_first:
        reconcile()
    st = store()
    rows = [t for t in st.list_tasks(limit=None) if t.number is not None]
    rows.sort(key=lambda t: (-(t.number or 0), t.folder))
    mine: dict[str, str] = {}
    for link in st.refs(objects.OWNS, src_type="task", dst_type="chat"):
        mine.setdefault(link.src_id, link.dst_id)
    filed: dict[str, str] = {}
    for link in st.refs(objects.OWNS, src_type="project", dst_type="task"):
        filed[link.dst_id] = link.src_id
    return [{
        "rel": t.folder,
        "number": t.number,
        "name": t.title,
        "slug": t.slug,
        # The workspace's own word for the state, because this is what the
        # page colours a row by and what the workspace's index shows.
        "status": t.status,
        "state": t.state,
        "chat": mine.get(t.id, ""),
        "folder_id": filed.get(t.id),
        # Its emoji (`rouh/taskicons.py`), which the page names it by in Back's list and the tab
        # (`navFaces`, app/address.js); "" for a picture, which words cannot show.
        "icon": _icon_of(t),
    } for t in rows]


def _icon_of(t) -> str:
    """A task's emoji, as the pages are sent it, or "" (a picture, or none to be had)."""
    try:
        from . import taskicons

        return str(taskicons.shown(str(getattr(t, "icon", "") or ""), str(t.title or ""))["icon"] or "")
    except Exception:
        return ""


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `conversations` and its modules load in either order.
from .conversations_reconcile import reconcile  # noqa: E402
