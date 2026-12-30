"""A conversation that is not written down until something is said in it.

What a draft is, where it is remembered, what it was opened for and how the
page reads it, and the id a new chat takes (`fresh_id`). Writing a draft down
as a chat is `make`, in `conversations_chats`, beside the other ways a chat
comes to be.

Part of `conversations`; callers reach every name they use as
`conversations.<name>`.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid

from . import chats as chat_titles
from . import objects
from .conversations_rows import MAX_TITLE, UNTITLED, _project_over, store
from .models.memory import AppState

log = logging.getLogger("rouh.conversations")


def fresh_id() -> str:
    """A new chat's id: the one kept for the next new chat of the person making it, whose Claude Code process
    is already started (`claude_code_chats.take_spare`, task 232), else a new one."""
    spare = ""
    try:
        from . import claude_code_chats

        spare = claude_code_chats.take_spare()
    except Exception:  # noqa: BLE001 - a new id, as always
        log.exception("the spare chat id could not be taken")
    if spare and store().get_chat(spare) is None and not any(d.get("id") == spare for d in _read_drafts()):
        return spare
    return "chat-" + uuid.uuid4().hex[:12]


def _talked_about(st: objects.ObjectStore, task_id: str) -> bool:
    """Whether this task has a conversation written down yet.

    `_chat_of`'s question without the row it answers with, which counts every
    chat's messages to build: this is asked each time a draft is drawn.
    """
    return any(st.get_chat(obj_id) is not None
               for _kind, obj_id in st.children_of("task", task_id, "chat"))


# Opening a task and pressing New chat both put the person in a conversation
# before anything has been said, and neither may leave a row behind if nothing
# ever is. The person's rule, 23 September 2026: a chat is created on the first
# message, and never for a task until there is something to put in it.
#
# So both hand out a **draft**: the id the chat will have, and what it will
# belong to, remembered in `app_state` and nowhere else. The page stands in it
# exactly as it stands in a chat - the id is the one its turns, its uploads and
# its address are keyed by - and the chat is written, under that same id, by
# the first thing that puts something in it: a turn (`Turns.start`, and
# `memory.add_message` under it), or a card (`artifacts.ensure_chat`). Because
# the id does not change, nothing on the screen has to move when that happens.
#
# A draft is not a chat. It is in no list, it is under no task, it has no
# messages and nobody can rename, keep or delete it; `chat()` does not answer
# for it and `draft_row()` does.

#: Where the drafts are remembered, in `app_state`: a short list, newest last,
#: of `{"id", "task", "project", "at"}`.
DRAFTS = "draft_chats"

#: How many drafts are remembered. The active one is always the newest; the
#: few before it are kept so that a turn asked from a tab one switch behind the
#: others still finds the draft it was asked in rather than writing into an id
#: nothing will ever make.
DRAFTS_KEPT = 8

#: Two turns making the same draft at once, from two threads, must make one
#: chat. The store's own lock is per write; this one is around the whole of
#: "is it still a draft, then write it".
_MAKING = threading.Lock()


def _drafts() -> list[dict]:
    # Once inside an `objects.holding`: a panel asks it of every chat it looks at.
    return objects.held(("app_state", DRAFTS), _read_drafts)


def _read_drafts() -> list[dict]:
    raw = AppState.objects.filter(key=DRAFTS).values_list("value", flat=True).first()
    try:
        got = json.loads(raw) if raw else []
    except ValueError:
        return []
    return [d for d in got if isinstance(d, dict) and d.get("id")] if isinstance(got, list) else []


def _keep_drafts(rows: list[dict]) -> None:
    AppState.objects.bulk_create(
        [AppState(key=DRAFTS, value=json.dumps(rows[-DRAFTS_KEPT:]))],
        update_conflicts=True, unique_fields=["key"], update_fields=["value"])


def open_draft(*, task_id: str = "", project_id: str = "") -> str:
    """The id of a conversation that is not written down yet, and what it is for.

    About a task, when `task_id` is given: its own conversation while it has
    none, and another one beside it once it has (`start_for_task`). A loose
    chat filed under a project, when `project_id` is; a loose chat and nothing
    more when neither is. Opening the same task's draft again hands back the
    same id, so a file attached in it and a reload of the page both come back
    to the same place.
    """
    task_id = task_id or ""
    # A task's conversation is the task's, whatever project it sits in.
    project_id = "" if task_id else (project_id or "")
    rows = _read_drafts()
    for row in reversed(rows):
        if (row.get("task") or "") == task_id and (row.get("project") or "") == project_id \
                and store().get_chat(row["id"]) is None:
            rows.remove(row)
            rows.append(row)
            _keep_drafts(rows)
            return str(row["id"])
    made = {"id": fresh_id(), "task": task_id,
            "project": project_id, "at": time.time()}
    rows.append(made)
    _keep_drafts(rows)
    return made["id"]


def draft_choice(chat_id: str, choice: str) -> bool:
    """Keep the model a draft is set to (`chatkinds.set_choice`) until it is written down. False
    when the id is no draft."""
    with _MAKING:
        if draft(chat_id) is None:
            return False
        rows = _read_drafts()
        for row in rows:
            if row.get("id") == chat_id:
                row["model_choice"] = choice
        _keep_drafts(rows)
    return True


def draft(chat_id: str) -> dict | None:
    """What this id was drafted for, while it is a draft and nothing more.

    None once the chat has been written, and None for a draft whose task has
    since been deleted: there is nothing left for it to be the conversation
    of, and the person is put back in General like anybody whose chat went.
    """
    chat_id = (chat_id or "").strip()
    if not chat_id:
        return None
    held = next((d for d in _drafts() if d.get("id") == chat_id), None)
    if held is None:
        return None
    st = store()
    if st.get_chat(chat_id) is not None:
        return None
    if held.get("task") and st.get_task(held["task"]) is None:
        return None
    return held


def _drafted_title(task: objects.Task | None) -> str:
    """What a draft will be called: its task's name, or nothing.

    The name alone. The number is the task's, and every place that draws the
    chat puts it beside the name rather than in it (`_unnumbered`).
    """
    if task is None:
        return ""
    return chat_titles.ensure_emoji(task.title or "")[:MAX_TITLE].strip()


def draft_row(chat_id: str) -> dict | None:
    """A draft, in the shape the page reads a chat in, or None.

    `draft` is what tells the two apart, and `messages` is 0 because a draft
    has none. `owned_by` is on it here rather than being worked out from the
    link table, because a draft has no link: it is what the chat will belong to
    once it is made, which is what the page names above the conversation.
    """
    held = draft(chat_id)
    if held is None:
        return None
    st = store()
    task = st.get_task(held["task"]) if held.get("task") else None
    project = (st.get_project(held["project"])
               if not task and held.get("project") else None)
    # The task's own conversation while the task has none, and then titled by
    # it; another one about it once it has, which is named by what is said in
    # it like any other chat (`start_for_task`).
    own = task is not None and not _talked_about(st, task.id)
    title = _drafted_title(task) if own else ""
    if task is not None:
        owner = {"type": "task", "id": task.id, "label": task.title,
                 "number": task.number, "folder": task.folder or ""}
        # A subtask's chat is the subtask's, and says which task is above it
        # (`rouh/subtasknotes.py`).
        from . import subtasknotes

        parent = subtasknotes.describe_parent(task.id)
        if parent is not None:
            owner["parent"] = parent
            owner["step"] = subtasknotes.step_number(task)
        over = _project_over(st, "task", task.id)
    elif project is not None:
        owner = {"type": "project", "id": project.id, "label": project.title,
                 "number": project.number}
        over = project.id
    else:
        owner, over = None, None
    at = float(held.get("at") or time.time())
    return {
        "id": held["id"],
        "title": title or UNTITLED,
        "titled": bool(title),
        "folder_id": over,
        "task": task.folder if task else "",
        "task_id": task.id if task else "",
        "number": task.number if task else None,
        "loose": task is None,
        "thread": own,
        "pinned": False,
        "unread": False,
        "created_at": at,
        "updated_at": at,
        "messages": 0,
        "draft": True,
        "owned_by": owner,
        "project_id": over or "",
    }
