"""A task's folder on disk: written out from the row, and read for what it says it is.

`write_out` writes the folder and its `.object.json` from the row, and nothing
else writes them from here. `_sidecar` reads what a folder's `.object.json`
says, and `_the_folder` picks the one folder of a number that is in two.
`conversations_reconcile` and `conversations_steps` are what ask.

Part of `conversations`; callers reach every name they use as
`conversations.<name>`.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from . import objects
from .conversations_rows import store

log = logging.getLogger("rouh.conversations")


def write_out(root: str, task: objects.Task) -> str:
    """Write this task's folder into the workspace. What it wrote, or "".

    The folder is a view of the row, for grep, for git and for the workspace's
    own index, and this is the only direction anything is written: the row
    first, the folder after it.

    It writes the folder and its `.object.json`, and nothing else: what the
    task is, its status, its summary and its meta, is the row's
    (`rouh/taskrecord.py`, `rouh/taskmeta.py`).
    """
    from . import objecttree, steps

    if not task.folder or task.number is None:
        return ""
    base = Path(root).resolve()
    folder = base / task.folder
    # A task that is its own git repository is never written into. That is the
    # workspace's own rule: task 08 is a submodule, and a file written into it
    # belongs to neither repository and goes the moment anybody runs
    # `git submodule update`.
    if objecttree.another_repo(folder, base):
        return task.folder
    try:
        if not folder.is_dir():
            folder.mkdir(parents=True, exist_ok=True)
            steps.own_as_workspace(folder, base)
            log.info("wrote out task %s as %s", task.number, task.folder)
        _write_object_json(folder, base, task)
    except OSError:
        log.exception("the folder for task %s could not be written", task.number)
        return ""
    return task.folder


def _write_object_json(folder: Path, base: Path, task: objects.Task) -> None:
    """The sidecar that makes the folder an object, where it has none yet.

    A folder with `.object.json` in it is an object and nothing else is
    (`objecttree.py`), so a task folder written out without one is a folder the
    tree cannot see: `map`, `import` and `verify` all walk for sidecars. The id
    in it is the row's own, which is what stops a later `sidecars` run minting a
    second identity for the same task.

    Only where there is none. The file on disk is the answer once it is written,
    and a task somebody has moved under a project has an owner this does not
    know about.
    """
    # `steps` as well as `objecttree`: the last line of this hands the new file
    # to `steps.own_as_workspace`, and this module has no `steps` at the top of
    # it, so a task folder written out with no sidecar raised NameError right
    # at the end of writing one.
    from . import objecttree, steps

    path = folder / objecttree.SIDECAR
    if path.is_file():
        return
    st = store()
    owner = st.owner_of("task", task.id)
    body = {"id": task.id, "type": "task", "title": task.title,
            "owner": owner[1] if owner else None}
    path.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    steps.own_as_workspace(path, base)


def _sidecar(base: Path, path: Path) -> dict:
    """What a task folder's `.object.json` says it is, or {} when it says nothing."""
    from . import objecttree

    try:
        return objecttree.read_sidecar(path, base) or {}
    except (objecttree.Refused, OSError):
        return {}


#: The numbers already said to be in two folders, so the log says it once per
#: process rather than on every pass, which is several times a second.
_TWINS_SAID: set[tuple[int, tuple[str, ...]]] = set()


def _work_in(path: Path) -> tuple[int, int]:
    """How much work a task folder holds: its step folders, then its pages."""
    from . import pages, steps

    try:
        held = [p for p in path.iterdir() if p.is_dir() and not p.name.startswith(".")
                and steps._STEP_NAME.match(p.name)]
    except OSError:
        return (0, 0)
    # An explainer's parts are one page with its index.html (`pages.explainer_parts`).
    built = sum(1 for p in [path, *held]
                for _ in (set(f.name for f in p.glob("*.html")) - pages.explainer_parts(p)))
    return (len(held), built)


def _the_folder(base: Path, number: int, paths: list[Path], row) -> Path:
    """Of the folders carrying one task's number, the one its row names.

    Nearly always there is one. Two is one task made twice: task 56 on 23
    September 2026 was a folder Rouh wrote under Misc when the task was made,
    empty and never committed, and a folder the job that did the work wrote
    and committed under Personal, with the step and its page in it, both
    `task-56`. Walked one at a time, each renamed the row to itself, so the
    row changed folder on every pass - 445 times on the live server that day -
    and the task's own page showed its page or did not depending on which
    folder the last pass had left it on.

    So one is chosen, and the same one every time: the one holding the most
    work (its steps, then its pages); between two that hold the same, the one
    the row names already; then the first by path. The others are left
    exactly as they are, and the log says so once: which of two tasks with
    one number is which is a person's to decide, not this.
    """
    if len(paths) == 1:
        return paths[0]
    names = [str(p.relative_to(base)).replace(os.sep, "/") for p in paths]
    now = getattr(row, "folder", "") or ""
    chosen = max(zip(paths, names), key=lambda pair: (_work_in(pair[0]), pair[1] == now))
    said = (number, tuple(names))
    if said not in _TWINS_SAID:
        _TWINS_SAID.add(said)
        log.warning("task %s is in %d folders (%s); its row names %s, which holds the "
                    "most work, and the others are left as they are", number,
                    len(paths), ", ".join(names), chosen[1])
    return chosen[0]
