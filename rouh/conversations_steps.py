"""The step folders inside the tasks, taken in as rows, all the way down.

A step a job built is a folder and nothing else until this makes it a row
(`_take_in_steps`), and one moved on disk into another task takes its row, its
pages and its owner with it (`_carry_step`). `conversations_reconcile` asks
for it at the end of every pass.

Part of `conversations`; callers reach every name they use as
`conversations.<name>`.
"""
from __future__ import annotations

import logging
import re
import threading
from pathlib import Path

from .conversations_folders import _sidecar

log = logging.getLogger("rouh.conversations")

#: One take-in at a time. On 6 October 2026 a deploy that brought eleven new
#: steps of task 89 ran two reconciles in the same instant; each listed the rows
#: before the other had written any, and the second made a second row, under a
#: new id, for the two steps the first had just taken in.
_TAKING_IN = threading.Lock()


def _take_in_steps(st, base: Path, tasks) -> int:
    """The step folders under these tasks that no row knows about, made rows.

    One at a time (`_TAKING_IN`), so the rows are listed only once any other
    take-in has written its own.

    A step a background job builds is a folder, `61-04.every-document-in-the-
    site`, with its `.object.json` saying whose it is, and nothing else: a
    job's checkout has no database. Until 29 September 2026 the only road from
    such a folder to a row was a line in `_migration-map.json`, which a job is
    told not to touch, so 25 steps on the live server were pages on disk and
    nowhere in the task browser, the rail's Tasks list or search - task 61 had
    four subtasks and its row said it had none.

    Each is taken in as a step of the task whose folder it is in, which is the
    one thing the disk cannot be wrong about. The id its `.object.json` names
    is kept when no row has it. Quiet unless it made something.
    """
    with _TAKING_IN:
        return _take_in_steps_now(st, base, tasks)


def _take_in_steps_now(st, base: Path, tasks) -> int:
    from . import steps

    by_folder = {t.folder: t for t in st.list_tasks(limit=100000) if t.folder}
    # What is on disk and in no row, found with one query and a directory
    # listing a step: this runs every time the rows are reconciled, and
    # almost always finds nothing.
    #
    # All the way down. Until 10 October 2026 only the folders directly in
    # a numbered task were looked at, so a step of a step - 89-10-02 inside
    # 89-10 - was a page on disk with no row, and in no list at all: Petar
    # could not find it. A step inside a step is named after it, its own
    # number one place further on (`89-10-02.x` in `89-10.x`), and is that
    # step's, as a step is its task's.
    level = [(task, None) for task in tasks if task.folder and task.number is not None]
    made = 0
    mine: dict[str, dict] = {}
    depth = 0
    while level and depth < _STEP_DEPTH:
        depth += 1
        missing, deeper = [], []
        for holder, head in level:
            try:
                kids = sorted(p for p in (base / holder.folder).iterdir() if p.is_dir())
            except OSError:
                continue
            for path in kids:
                if head is None:
                    found = steps._STEP_FOLDER.match(path.name)
                    if not found or int(found.group(1)) != holder.number:
                        continue
                elif not re.match(re.escape(head) + r"-\d+[.-]", path.name):
                    continue
                row = by_folder.get(f"{holder.folder}/{path.name}")
                if row is None:
                    missing.append((holder, path))
                else:
                    deeper.append(row)
        for task, path in missing:
            row, changed = _take_in_step(st, base, task, path, by_folder, mine)
            made += changed
            if row is not None:
                deeper.append(row)
        level = [(row, _step_head(row)) for row in deeper if _step_head(row)]
    return made


#: How many steps deep the take-in looks, past the task itself.
_STEP_DEPTH = 8


def _step_head(row) -> str:
    """A step's own number, `89-10` out of `89-10.framework`, or "" for a
    folder not named that way, whose steps have nothing to be named after."""
    name = str(row.folder or "").rsplit("/", 1)[-1]
    head = name.split(".", 1)[0]
    return head if re.fullmatch(r"\d+(?:-\d+)+", head) else ""


def _take_in_step(st, base: Path, task, path: Path, by_folder: dict, mine: dict):
    """One step folder no row knows about, inside `task` (a task or a step),
    made a row or found to be one that moved: `(row, changed)`, row None when
    it could not be taken in, and changed False when nothing was written."""
    from . import steps, taskrecord

    rel = f"{task.folder}/{path.name}"
    # Its steps as rows, by the name of their folder: a step whose task
    # moved before steps moved with it (`reconcile`) still names the old
    # folder, as task 29's four did on the live server, and is that step.
    if task.id not in mine:
        mine[task.id] = {}
        for _kind, kid in st.children_of("task", task.id, "task"):
            got = st.get_task(kid)
            if got is not None and got.folder:
                mine[task.id][got.folder.rsplit("/", 1)[-1]] = got
    stale = mine[task.id].get(path.name)
    if stale is not None and not (base / stale.folder).is_dir():
        st.update_task(stale.id, folder=rel)
        log.info("step %s was at %s, and the row follows it", rel, stale.folder)
        row = st.get_task(stale.id)
        if row is not None:
            by_folder[rel] = row
        return row, True
    said = _sidecar(base, path)
    ident = str(said.get("id") or "") if said.get("type") == "task" else ""
    # A step moved here from another task: its `.object.json` names a
    # row whose folder is gone. That row is this step, so it follows the
    # folder, with its page and its owner, rather than a second row being
    # made beside it and the first left under the old task opening
    # nothing - which is what moving task 62's four logo rounds into
    # task 69 on disk would otherwise have done on 29 September 2026.
    was = st.get_task(ident) if ident else None
    if (was is not None and was.number is None and was.folder
            and was.folder != rel and not (base / was.folder).is_dir()):
        _carry_step(st, was, rel, path.name, task)
        row = st.get_task(was.id)
        if row is not None:
            by_folder[rel] = row
        return row, True
    if was is not None and was.folder == rel:
        # Already this step: taken in a moment ago by another pass.
        by_folder[rel] = was
        return was, False
    if ident and was is not None:
        ident = ""
    try:
        # Made when its task was, never now: the rail orders by when a
        # thing itself was last worked on (`owning.snapshot`), which
        # for a step is when its page was written, and a row born
        # this second would put every step taken in at the top.
        # And made by whoever made its task, until the landing of the run that
        # made it says otherwise (`rouh/task_origin.py`).
        from . import task_origin

        row = st.create_task(str(said.get("title") or "").strip()
                             or steps._words(path.name), id=ident or None,
                             slug=path.name, state=taskrecord.begins(), folder=rel,
                             created_at=task.created_at, origin=task_origin.under(task.id))
        st.attach("task", task.id, "task", row.id)
        taskrecord.apply_pending(st, row.id)
        # And seen when its task was last opened, so its red dot says
        # what it always says: written since the person last looked.
        if task.seen_at:
            st.update_task(row.id, seen_at=task.seen_at)
    except Exception:
        log.exception("the step folder %s could not be taken in", rel)
        return None, False
    by_folder[rel] = row
    log.info("took in step %s from the workspace, under %s", rel,
             f"task {task.number}" if task.number is not None
             else f"step {_step_head(task) or task.folder}")
    return row, True


def _carry_step(st, row, rel: str, name: str, task) -> None:
    """A step row whose folder moved on disk into another task, moved with it.

    What `objecttree.move` does for a move made through Rouh, done afterwards
    for one made in the files: the row and anything nested in it name the new
    folder, the pages built in it name their new paths, and the new task owns
    the step and every page of it the old task owned.
    """
    was = row.folder
    before = st.owner_of("task", row.id)
    st.update_task(row.id, folder=rel, slug=name)
    for inner in st.list_tasks(limit=100000):
        if (inner.folder or "").startswith(was + "/"):
            st.update_task(inner.id, folder=rel + inner.folder[len(was):])
    st.attach("task", task.id, "task", row.id)
    for art in st.artifacts_under(was):
        here = str(art.path or "")
        st.update_artifact(art.id, path=rel + here[len(was):])
        if before is not None and st.owner_of("artifact", art.id) == before:
            st.attach("task", task.id, "artifact", art.id)
    log.info("step %s moved on disk to %s, under task %s, and its row follows it",
             was, rel, task.number)
