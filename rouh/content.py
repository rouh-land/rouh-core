"""Content: what was the task browser, and how an item opens (‹owner›'s plan of 2 January 2027).

‹owner›: "We need content management. Pages, folders, files, docs. Ironically, we have all of that and we can
structure it just like Notion. It is simply called tasks and this is confusing." So: **Content, project, item,
subitem**. An item opens on its main page, with its other pages, files, links, chats and subitems around it;
there is one kind of page, and its words are typed over where they stand.

**Every Rouh has it**, new and existing, with no switch. ‹owner›, the same day: "everything I do is for everybody."

- the words: `rouh/wording.py`
- its pages: `rouh/content_page.py`, and typing on them: `rouh/page_typing.py`

**The two things an item can be**, each a column of its own row and nothing else (`models.objects.Task`):

- a **task**: `status` is anything but `none`. `none` is an item and no task. Changed by `taskrecord.change`, every
  change kept in `TaskChange`; made a task again, it has the status it had before (`taskrecord.as_task`).
- **archived**: `archived_at` is a time. Any item or subitem; what is under it goes along and comes back with it.
  Changed by `archiving.archive`.

**What other people had before** keeps everything it has. What is carried over, once, is `carry_over` below.

Named for the screen only: the tables, `rouh-task`, the folders and the addresses keep the word task.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

log = logging.getLogger("rouh.content")

#: Who the changes of `carry_over` are by, in the history, which is what undoing them reads.
BY = "Content: never given a status"
#: `AppState`: when this Rouh's items were carried over, and how many.
CARRIED = "content_carried_over"


def on() -> bool:
    """Every Rouh has Content. Asked where what came before it was still drawn beside it."""
    return True


# --- carried over, once --------------------------------------------------------------------------


def never_given(store) -> list:
    """The rows that were made "not started" and have been nothing else, no step of a goal or a quest."""
    from . import taskmeta
    from .models import objects as tables

    touched = set(tables.TaskChange.objects.filter(field="status").exclude(by=BY).values_list("task_id", flat=True).distinct())  # bounded: one id an item, once in a Rouh's life
    rows = {r.id: r for r in store.list_tasks(limit=1_000_000)}
    planned = {ident for ident, meta in taskmeta.every().items()
               if meta.get("goal_step") or meta.get("goal") or meta.get("quest") or meta.get("question")
               or {"goal", "quest"} & {str(t).lower() for t in meta.get("tags") or []}}
    under = {r.folder for r in rows.values() if r.id in planned and r.folder}
    return [r for r in rows.values() if r.status == "not-started" and r.id not in touched and r.id not in planned
            and not any((r.folder or "").startswith(f + "/") for f in under)]


def written(root, folder: str) -> bool:
    """Whether there is something in an item to read: a page or a document of its own, past the notes Rouh keeps."""
    from . import content_page, objectindex

    if not folder or not Path(str(root), folder).is_dir():
        return False
    found, _ = content_page.split(root, folder, objectindex._contents(root, folder))
    return bool(found)


def kept_as_notes(root, store) -> list:
    """What loses a "not started" nobody gave it: it says something already, so it is a note, a page of research, a
    journal. An item with nothing in it yet may well be a thing somebody means to do, so it stays a task, "to do"; so does one with work still standing under it."""
    rows = store.list_tasks(limit=1_000_000)
    working = {r.folder.rpartition("/")[0] for r in rows if r.folder and r.status != "none"}
    return [r for r in never_given(store) if r.folder not in working and written(root, r.folder)]


def carry_over(root, store) -> int | None:
    """Once in a Rouh's life, at its first start with Content. How many lost their "not started"; None when it was
    done before. Nothing else of anybody's is changed: a document becomes a page when it is first opened, beside
    itself (`content_page.follow`). Undone by `manage.py content_status --undo`."""
    from .models.memory import AppState
    from .models.objects import TaskChange

    if AppState.objects.filter(key=CARRIED).exists() or TaskChange.objects.filter(by=BY).exists():
        return None
    rows = kept_as_notes(root, store)
    # Said before it is done: cut off half way, it is not begun again over what was given a status since.
    AppState.objects.update_or_create(key=CARRIED, defaults={"value": json.dumps({"at": time.time(), "items": len(rows)})})
    for row in rows:
        store.update_task(row.id, by=BY, status="none")
    return len(rows)


def start() -> None:
    """`carry_over` at a start, on a thread. Never raises: it is tried again at the next start."""
    from . import objects, owning

    try:
        store = objects.shared_store(even_when_off=True)
        done = carry_over(owning._workspace(), store) if store is not None else None
        if done is not None:
            log.info("carried over to Content: %d that say something had a \"not started\" nobody gave them", done)
    except Exception:  # noqa: BLE001 - a start is never held up by it
        log.exception("what was here before Content could not be carried over")
