"""Giving an object another name, in its row and in what its folder says it is.

`_write` is one column of one row, which a pin and a seen mark are written with too (`rouh/owning_marks.py`).
"""
from __future__ import annotations

import logging
from pathlib import Path

from . import objects
from .owning_describing import describe
from .owning_store import _workspace, store

log = logging.getLogger("rouh.owning")


def rename(kind: str, obj_id: str, title: str) -> dict:
    """Give it another name, and write that name where the name is kept.

    For a run and an artifact the row is the whole of it. For a project or a
    task that is a folder in the workspace the folder says what it is too, in
    its `.object.json`, so the sidecar is written with the new title and the
    two cannot disagree. **The folder itself is not renamed**: its name is the
    address of every page under it and of every link into it, and moving it is
    `objecttree.move`, which is a different thing a person asks for in a
    different place.
    """
    title = " ".join(str(title or "").split())[:200]
    if not title:
        return {"ok": False, "why": "A name cannot be empty."}
    got = _write(kind, obj_id, "title", title)
    if got.get("ok"):
        _retitle_folder(kind, obj_id, title)
    return got


def _one_of_five(kind: str) -> str | None:
    """The kind, when it is one this module writes. A chat is not."""
    kind = str(kind or "")
    return kind if kind in ("project", "task", "run", "artifact") else None


def _write(kind: str, obj_id: str, column: str, value) -> dict:
    """One column of one row, whichever of the four tables it is in."""
    name = _one_of_five(kind)
    if name is None:
        return {"ok": False, "why": f"A {kind} is not changed here."}
    st = store()
    if st is None:
        return {"ok": False, "why": "The object model is not on."}
    update = {"project": st.update_project, "task": st.update_task,
              "run": st.update_run, "artifact": st.update_artifact}[name]
    try:
        row = update(obj_id, **{column: value})
    except objects.Refused as exc:
        return {"ok": False, "why": str(exc)}
    except Exception:
        log.exception("could not set %s on %s %s", column, name, obj_id)
        return {"ok": False, "why": "That could not be written down."}
    if row is None:
        return {"ok": False, "why": "It is not there any more."}
    return {"ok": True, "object": describe(name, obj_id),
            "pinned": bool(getattr(row, "pinned", False))}


def _retitle_folder(kind: str, obj_id: str, title: str) -> None:
    """Write a renamed object's new title into its folder's `.object.json`.

    The sidecar is what a folder says it is, and `objecttree` reads it back to
    know what it found. Leaving it at the old title would be a row and a folder
    disagreeing about one thing, which is the exact shape of drift this model
    exists to be rid of. Never a reason a rename fails: the row is the truth,
    and a sidecar that could not be written is logged and left.
    """
    from . import objecttree

    if kind not in objects.NESTS:
        return
    st = store()
    row = None if st is None else (st.get_project(obj_id) if kind == "project"
                                   else st.get_task(obj_id))
    root = _workspace()
    if row is None or not row.folder or not root:
        return
    folder = Path(root) / row.folder
    try:
        said = objecttree.read_sidecar(folder, root)
        if said is None:
            return
        objecttree.write_sidecar(folder, dict(said, title=title), root)
        # Saved to main soon rather than at the next pass (`rouh/saving.py`),
        # so a deploy in between does not put the old name back on disk.
        objecttree._written()
    except Exception:
        log.warning("the row for %s %s was renamed but its .object.json was not",
                    kind, obj_id, exc_info=True)
    # A subtask is also named in its task's meta, which is what the
    # task's own page and the step's column read its title from
    # (`objecttree.title_of`), so the new name goes there too.
    owner = st.owner_of(kind, obj_id) if kind == "task" else None
    if not owner or owner[0] != "task":
        return
    held = st.get_task(owner[1])
    if held is None or not held.folder:
        return
    from . import steps as steps_mod
    try:
        steps_mod.retitle_step(Path(root) / held.folder, row.folder.split("/")[-1],
                               title, root)
    except Exception:
        log.warning("the subtask %s was renamed but its task's list of steps was not",
                    obj_id, exc_info=True)
