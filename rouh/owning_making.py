"""Making an object, moving one, and the subtask that is only a folder taken in as a row.

`new_task`, `make` and `move` go through `objecttree.py`, the one create path and the one move path.
`task_at` finds the task whose folder a page is at, and takes it in first when it has no row
(`_take_in_step`). `running_in` is the runs a move of a task would pull the floor from.
"""
from __future__ import annotations

import logging
from pathlib import Path

from . import objects
from .owning_removing import KEEP
from .owning_store import MAX_STEPS_DEEP, _workspace, store
from .wording import w

log = logging.getLogger("rouh.owning")


# ---------------------------------------------------------------------------
# Making things on their own
# ---------------------------------------------------------------------------


def new_task(title: str) -> objects.Task | None:
    """A task, through the one create path. None when there is no store.

    **It used to be a row and nothing else** - no number, no folder, no
    project - on the reasoning that a task of its own is in nobody's workspace
    and the task browser would not show it. The browser showed it anyway: it
    lists every task row there is, so a task made with **New task** landed on
    the board under "Not sorted" as a line that could not be opened, because
    there was no folder to open, and could not be moved, because `move` has
    nothing to move and says so. "Weekend plans", 22 September 2026, was
    exactly that, and the whole of what the person could do with it was drag
    it onto Miscellaneous and read the refusal.

    So a task made here is a task like any other: `objecttree.create` writes
    the row, the number, the folder, the sidecar and the AGENTS.md, and the
    filing model then puts it under the project it belongs in
    (`server.NewTasks`). On a machine with no workspace on it there is nothing
    to write a folder into, and there the row on its own is still the answer.
    """
    from . import objecttree

    st = store()
    if st is None:
        return None
    title = str(title or "").strip()[:200] or w("A task")
    root = _workspace()
    if root and objecttree.has_map(root):
        try:
            made = objecttree.create(root, st, type="task", title=title)
            return st.get_task(made["id"])
        except (objecttree.Refused, OSError):
            log.exception("a task folder could not be made for %r", title)
    return st.create_task(title)


def task_at(folder: str) -> str:
    """The id of the task or subtask whose folder this is, or "".

    How a task's own page names what its three dots act on: the page is at the
    folder, and the page around it reads the folder off the address it framed
    (`taskPageAct` in app.js), never off anything the page says.
    """
    folder = "/".join(p for p in str(folder or "").split("/") if p)
    st = store()
    if st is None or not folder or ".." in folder.split("/"):
        return ""
    try:
        row = st.by_folder("task", folder)
        if row is None:
            return _take_in_step(st, folder)
    except Exception:
        log.exception("could not look up the task at %s", folder)
        return ""
    return row.id


def _take_in_step(st: objects.ObjectStore, folder: str, depth: int = 0) -> str:
    """A subtask that is a folder and nothing else, given the row it lacks.

    Most subtasks are: a job writes its step folder by hand, and the rows
    never hear of it (`objectindex._step_on_disk`). Its page is drawn all the
    same, and its three dots have to rename it and delete it like any other,
    which the one path for both does from a row. So it is taken in: the id
    and the title its `.object.json` says, where it has one, owned by the task
    it is inside - taken in first the same way, when it is a folder alone
    too. Exactly what the folder already says, and nothing more. "" for a
    folder that is not a subtask inside a task.
    """
    from . import objecttree

    root = _workspace()
    parent, _, name = folder.rpartition("/")
    if (not root or not parent or depth > MAX_STEPS_DEEP
            or name in objecttree.NOT_OBJECTS
            or not objecttree.is_a_task(name, inside_a_task=True)):
        return ""
    base = Path(root)
    path = base / folder
    try:
        if path.is_symlink() or not path.is_dir() or base.resolve() not in path.resolve().parents:
            return ""
    except OSError:
        return ""
    over = st.by_folder("task", parent)
    over_id = over.id if over is not None else _take_in_step(st, parent, depth + 1)
    if not over_id:
        return ""
    try:
        said = objecttree.read_sidecar(path, base) or {}
    except Exception:
        said = {}
    ident = str(said.get("id") or "") if said.get("type", "task") == "task" else ""
    if ident and (st.get_task(ident) is not None or st.get_project(ident) is not None):
        # Its id is somebody else's row already: a copy of a folder. Not this.
        ident = ""
    title = objecttree.title_of(path, name) or str(said.get("title") or "").strip()
    from . import task_origin

    row = st.create_owned("task", title, owner=("task", over_id), id=ident or None,
                          slug=name, folder=folder, origin=task_origin.under(over_id))
    log.info("took in the subtask at %s as %s, so it can be renamed or deleted",
             folder, row.id)
    return row.id


# ---------------------------------------------------------------------------
# The two writes that change the shape of the workspace
# ---------------------------------------------------------------------------
#
# `objecttree.py` is the one create path and the one move path; this is where
# the task browser's filing reaches them (`objectindex.change`). Nothing here
# decides anything: it finds the workspace, calls, and turns a refusal into the
# same `{"ok": False, "why": ...}` the attach above hands back, so one sentence
# written in one place is what the person reads whichever way they asked.


def make(type: str, title: str, owner: str = "") -> dict:
    """Make a project, a task or a step, through the one create path."""
    from . import objecttree

    st = store()
    root = _workspace()
    if st is None or not root:
        return {"ok": False, "why": "There is no workspace on this machine."}
    try:
        made = objecttree.create(root, st, type=type, title=title, owner=owner)
    except objecttree.Refused as exc:
        return {"ok": False, "why": str(exc)}
    except OSError as exc:
        log.exception("a %s called %r could not be made", type, title)
        return {"ok": False, "why": f"It could not be written: {exc}"}
    return {"ok": True, "did": f"{made['title']} is at {made['rel']}", "made": made}


def move(ident: str, owner: str = "") -> dict:
    """Move an object under a different owner, through the one move path."""
    from . import objecttree

    st = store()
    root = _workspace()
    if st is None or not root:
        return {"ok": False, "why": "There is no workspace on this machine."}
    try:
        done = objecttree.move(root, st, ident, owner)
    except objecttree.Refused as exc:
        return {"ok": False, "why": str(exc)}
    except OSError as exc:
        log.exception("%s could not be moved", ident)
        return {"ok": False, "why": f"It could not be moved: {exc}"}
    if not done["moved"]:
        return {"ok": True, "did": "It is already there."}
    return {"ok": True, "did": f"{done['was']} is now {done['rel']} ({done['how']})",
            "moved": done}


def running_in(task_id: str) -> list[dict]:
    """The runs still working on this task, which a move would pull the floor from.

    Two ways a run is a task's: it is owned somewhere under it, or it was
    started from a conversation the task owns and carries only the `from`
    reference to it, which is how every job the voice starts is linked
    (`runtime.py`). Either one is working in a checkout that says the task's
    folder is where it was when the job began, and a folder moved under it
    makes its work land in the old place, or collide on the way in.
    """
    st = store()
    if st is None or not task_id:
        return []
    held = st.owned_tree("task", task_id, keep=KEEP)
    ids = {ident for kind, ident in held if kind == "run"}
    for kind, ident in held:
        if kind == "chat":
            ids.update(link.src_id for link in
                       st.refs("from", src_type="run", dst_type="chat", dst_id=ident))
    out = []
    for run_id in sorted(ids):
        row = st.get_run(run_id)
        if row is not None and row.state == "running":
            out.append({"id": run_id, "title": row.title})
    return out
