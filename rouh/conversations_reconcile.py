"""The rows and the workspace on disk, brought back together (`reconcile`).

A numbered folder no row knows about is taken in, a renamed one hands its new
place to its row, and a row whose folder is missing has it written out again.
The step folders inside them are `conversations_steps`.

Part of `conversations`; callers reach every name they use as
`conversations.<name>`.
"""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path

from . import objects
from .conversations_folders import _sidecar, _the_folder, write_out
from .conversations_rows import store
from .conversations_steps import _take_in_steps

log = logging.getLogger("rouh.conversations")

#: A task folder: a number, a separator, and the slug.
_FOLDER = re.compile(r"^(\d+)[.-](.+)$")

#: A task's five-word status as the three-word state the row also keeps.
#: Kept by this name for the callers that have always said it; the vocabulary
#: is the models' (`STATUS_STATE`), and both words are the row's alone since
#: 6 October 2026 (`rouh/taskrecord.py`).
DISK_STATE: dict[str, str] = {"": "open", **objects.STATUS_STATE}


def _take_in(st, path: Path, rel: str, number: int, slug: str, said: dict):
    """A numbered task folder no row knows about, made a row, as it says it is.

    Its `.object.json` names its id, its title and the project it belongs to,
    and until 24 September 2026 none of that was read: the row was named from
    the folder alone and owned by nothing. A task owned by nothing is filed
    into Misc by `objecttree.tidy`, with `git mv`, in this machine's checkout,
    and the next deploy put the committed files straight back where they were
    - which left task 02 under Misc as an empty folder and a row pointing at
    it, while what it was stayed a step of task 01. So a folder that says
    whose it is, is that project's from the first moment.

    The id it names is kept when no row has it already, and the one its
    number gives (`artifacts.task_id`) otherwise. None when neither is free,
    which is said in the log rather than raised: one folder that cannot be
    taken in is never a reason the rest are not.
    """
    from . import artifacts, steps, taskrecord

    ident = str(said.get("id") or "") if said.get("type") == "task" else ""
    if not ident or st.get_task(ident) is not None:
        ident = artifacts.task_id(rel)
    if st.get_task(ident) is not None:
        log.warning("the task folder %s could not be taken in: the row %s is "
                    "already another task's", rel, ident)
        return None
    # Whoever made it, the landing of the run that made it says (`rouh/task_origin.py`):
    # never whatever is running as it is found.
    made = st.create_task(str(said.get("title") or "").strip() or steps._words(path.name),
                          id=ident, number=number, slug=slug, state=taskrecord.begins(), folder=rel,
                          origin={})
    # What the job that made it said about it while it had no row (`rouh-task`).
    if taskrecord.apply_pending(st, made.id):
        made = st.get_task(made.id) or made
    owner = str(said.get("owner") or "")
    if owner and st.get_project(owner) is not None:
        try:
            st.attach("project", owner, "task", made.id)
        except Exception:
            log.exception("task %s says it is %s's, and could not be filed there",
                          number, owner)
    return made


def reconcile(root: str = "") -> dict:
    """Reconcile the rows with the workspace on disk. What changed, as counts.

    Three things, and the direction of each is the decision the person made:

    - **a folder no row knows about** is a task somebody made by hand, and it
      is taken in as a row. An addition is an inbound change: nothing in the
      database said it should not exist.
    - **a folder that was renamed** hands its new place to the row, which is
      the truth again afterwards.
    - **a task's status and summary are never read off the disk.** Since 6
      October 2026 they are kept in the row and nowhere else, changed through
      `rouh/taskrecord.py` (`rouh-task`), and nothing on disk is asked.
    - **a row whose folder is missing** has the folder written out again,
      because that is a disagreement and the database wins it.

    Quiet unless something actually changed, and it says in the log what it
    took in - a task appearing out of nowhere should be explainable.
    """
    from . import objecttree

    root = root or conversations._root()
    out = {"took_in": 0, "renamed": 0, "written_out": 0, "steps": 0}
    if not root:
        return out
    base = Path(root).resolve()
    st = store()
    # The tree first, because it is the only thing that knows the projects and
    # which project owns which task. Taking the folders in without it would
    # give every task a row and no owner: "Nowhere" under a task the browser
    # shows under Personal and Assistant, and nothing to move it back with.
    # It costs one query once the rows are there (`objecttree.ensure_imported`).
    try:
        objecttree.ensure_imported(base, st)
    except Exception:
        log.exception("the workspace tree at %s could not be taken in", base)
    # And a column that is a row and nothing else is given its folder here as
    # well as when the browser is drawn, so the chat list says the same thing
    # about Rouh the task browser does from the first start after a deploy.
    objecttree.columns_are_folders(base, st)
    rows = {t.number: t for t in st.list_tasks(limit=None) if t.number is not None}
    seen: set[int] = set()
    from . import steps
    # Every numbered task folder wherever it sits, rather than the contents of
    # one top folder. A task is under the project that owns it since the tree
    # was reshaped on 21 September 2026, so a walk of `tasks/` found nothing at
    # all and this went on to write every row's folder out again.
    folders = sorted(steps.task_folders(base))
    # One folder for each number, the same one on every pass (`_the_folder`).
    # Walked one folder at a time, a number in two folders renamed its row to
    # each of them in turn, so the row ended on the other one every pass.
    by_number: dict[int, list[Path]] = {}
    for path in folders:
        found = _FOLDER.match(path.name)
        if found:
            by_number.setdefault(int(found.group(1)), []).append(path)
    for number, paths in sorted(by_number.items()):
        path = _the_folder(base, number, paths, rows.get(number))
        found = _FOLDER.match(path.name)
        rel = str(path.relative_to(base)).replace(os.sep, "/")
        slug = found.group(2)
        row = rows.get(number)
        said = _sidecar(base, path)
        if row is None:
            made = _take_in(st, path, rel, number, slug, said)
            seen.add(number)
            if made is None:
                continue
            rows[number] = made
            out["took_in"] += 1
            log.info("took in task %s from the workspace: %s", number, rel)
            continue
        seen.add(number)
        if row.folder != rel:
            st.update_task(row.id, folder=rel, slug=slug,
                           title=str(said.get("title") or "").strip()
                           or steps._words(path.name))
            out["renamed"] += 1
            log.info("task %s was renamed on disk to %s, and the row follows it",
                     number, rel)
            # Its steps are inside it, so they moved with it: a step row left
            # naming the old folder was a step that opened nothing, and one the
            # take-in below would have made a second row for.
            # So are the pages built in them, named by file: left at the old
            # path, the task's own page listed its step's page a second time,
            # as a loose page with that path written over its name.
            # `objecttree.move` has always carried both; a rename on disk is
            # the same move made by somebody else.
            if row.folder:
                for inner in st.list_tasks(limit=100000):
                    if (inner.folder or "").startswith(row.folder + "/"):
                        st.update_task(inner.id,
                                       folder=rel + inner.folder[len(row.folder):])
                for art in st.artifacts_under(row.folder):
                    here = str(art.path or "")
                    st.update_artifact(art.id, path=rel + here[len(row.folder):])
    for number, row in rows.items():
        if number in seen or not row.folder:
            continue
        if write_out(root, row):
            out["written_out"] += 1
    out["steps"] = _take_in_steps(st, base, [rows[n] for n in seen if n in rows])
    if out["took_in"] or out["steps"]:
        # One made for somebody outside is marked so now, which keeps it out of the
        # person's own views (`rouh/task_origin.py`), and shared with them
        # (`rouh/requester_share.py`).
        from . import requester_share, task_origin

        task_origin.sweep_quietly()
        requester_share.wake()
    if any(out.values()):
        # What a task's line in `_tasks.md` says may have changed with it.
        from . import tasklist

        tasklist.changed()
    return out


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `conversations` and its modules load in either order.
# `_root` is read off `conversations` each time, so whoever puts another there is heard here.
from . import conversations  # noqa: E402
