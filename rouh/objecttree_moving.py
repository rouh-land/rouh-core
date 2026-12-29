"""Putting an object under a different owner: `move`, the one move path.

The link first, then the folder with `git mv` (`_move_folder`), then everything
that names a path under it. With `renumber`, the person's own Move, a task and
the subtasks inside it take the numbers of where they went (`_renumbered`,
`_renumber_inside`, `_restep`).

Part of `objecttree`; callers reach every name they use as `objecttree.<name>`.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
from pathlib import Path

from . import objects, steps
from .objecttree_content import refresh
from .objecttree_disk import (STEP_FOLDER, STEP_NAME, Refused, _git_root, _skip, read_sidecar,
                              sidecar_path, write_sidecar)
from .objecttree_making import UNFILED, _may_hold, _one_at_a_time, _written, tree_now
from .objecttree_map import ensure_imported
from .objecttree_numbers import (_free_folder, _next_step_label, _number_above,
                                 free_task_number)

log = logging.getLogger("rouh.objecttree")


def move(root: str | Path, store: objects.ObjectStore, ident: str,
         owner: str = "", *, renumber: bool = False) -> dict:
    """Reparent an object: the link table first, then the folder with `git mv`.

    The one move path. Whatever files a card into a task, whatever the person
    drags on a screen, and the command below all come through here, so the
    one-owner index and the tree on disk can never say different things.

    In this order:

    1. the three rules are asked, and a move that would put a project inside a
       task is refused with a sentence saying why;
    2. the `owns` link is written, which is one upsert - so there is never a
       moment where the object has two owners or none - and a move that would
       put something inside itself is refused there;
    3. the folder is moved with `git mv`, so `git log --follow` and `git blame`
       go on reaching the commit that wrote each line. A workspace that is not
       a git checkout is moved with a plain rename instead;
    4. the row's folder, and the folder of everything under it, follow; so do
       the paths of every artifact whose file is in there, the sidecar's owner,
       and the content index for all of them.

    If the folder will not move, the link is put back, because a row that says
    one thing and a disk that says another is the state this whole stage exists
    to make impossible.

    `renumber` is the person's own Move, from the three dots on a task's or a
    subtask's page (`rouh/moving.py`). Petar, 29 September 2026
    (fr_2c31bc88941c): "We want to be able to move any subtask or task to any
    other task or project. If moved to project it becomes top level task with
    the next available number". So a task may go inside a task, and gives up
    its number to be that task's next subtask (`62-16`); a subtask put in a
    project takes the next free task number; and every subtask inside what
    moved takes the new number in front of its own (`61-02` becomes
    `62-02`). A task that already has a number and goes to another project
    keeps it, because it is the number the person says out loud. Without it,
    a folder keeps its name, and a numbered task is never put in a task.
    """
    root = Path(root).resolve()
    with _one_at_a_time:
        ensure_imported(root, store)
        rows, owners, under = tree_now(store)
        node = rows.get(ident)
        if node is None:
            raise Refused(f"There is nothing in the workspace with the id {ident}.")
        was = node.get("folder") or ""
        if not was:
            raise Refused(f"“{node['title']}” has no folder in the workspace, "
                          "so there is nothing to move.")
        owner_row = None
        if owner:
            owner_row = rows.get(owner)
            if owner_row is None:
                raise Refused(f"There is nothing in the workspace with the id {owner}.")
            if owner_row["id"] == ident:
                raise Refused("Nothing can be put inside itself.")
        _may_hold(owner_row, node["type"], node["title"])
        if (not renumber and owner_row is not None and owner_row["type"] == "task"
                and node.get("number") is not None):
            raise Refused(
                f"Task {node['number']} has a number you say out loud, and a step "
                "inside a task has none. Moving it there would take its number "
                "away, so it stays under a project.")

        # Inside itself. `objects.attach` refuses this too, in the same
        # transaction it would write the edge in, and that refusal names ids
        # rather than titles because that module has no screen in mind. This is
        # the one a person reads, so it is asked here first and says what they
        # pressed.
        at = owner_row["id"] if owner_row else None
        seen: set[str] = set()
        while at is not None and at not in seen:
            if at == ident:
                raise Refused(
                    f"\u201c{owner_row['title']}\u201d is already inside "
                    f"\u201c{node['title']}\u201d, so it cannot hold it as well.")
            seen.add(at)
            at = owners.get(at)

        name = was.rsplit("/", 1)[-1]
        number: int | None | _Keep = KEEP
        if renumber and node["type"] == "task":
            if owners.get(ident) == (owner_row["id"] if owner_row else None):
                return {"id": ident, "rel": was, "moved": False,
                        "how": "it is already there"}
            name, number = _renumbered(root, store, rows, owners, under, node,
                                       owner_row)
        if owner_row is None:
            to = f"{UNFILED}/{name}" if node["type"] == "task" else name
        else:
            to = f"{owner_row['folder']}/{name}"
        if to == was:
            # The folder is already where it belongs, and the link may not be.
            # A task folder written by hand is taken in as a row with no owner
            # (`conversations.reconcile`), and `tidy` filed task 58 into Misc
            # on every page load while this said "already there" and wrote
            # nothing: the log said it was filed, and the board, which draws
            # only a task that is in a project, never showed it.
            want = owner_row["id"] if owner_row else None
            if owners.get(ident) == want:
                return {"id": ident, "rel": was, "moved": False,
                        "how": "it is already there"}
            if owner_row is None:
                store.detach(node["type"], ident)
            else:
                try:
                    store.attach(owner_row["type"], owner_row["id"], node["type"], ident)
                except objects.Refused as exc:
                    raise Refused(str(exc)) from exc
            side = read_sidecar(root / was, root)
            if side is not None and side.get("owner") != want:
                side["owner"] = want
                write_sidecar(root / was, side, root)
                steps.own_as_workspace(sidecar_path(root / was, root), root)
            log.info("%s was already in %s, and is filed under %s now", ident, was,
                     want or "nothing")
            return {"id": ident, "rel": was, "moved": False, "owner": want,
                    "how": "it was already there, and is filed there now"}
        if node["type"] == "project":
            # A project moved to another column keeps its name where it can,
            # and takes the next free one where that column has it already.
            to = _free_folder(root, rows, to)
        if (root / to).exists():
            raise Refused(f"There is already a folder at {to}.")

        before = owners.get(ident)
        if owner_row is None:
            store.detach(node["type"], ident)
        else:
            try:
                store.attach(owner_row["type"], owner_row["id"], node["type"], ident)
            except objects.Refused as exc:
                raise Refused(str(exc)) from exc
        try:
            how = _move_folder(root, was, to)
        except BaseException:
            if before and before in rows:
                store.attach(rows[before]["type"], before, node["type"], ident)
            else:
                store.detach(node["type"], ident)
            raise

        # The subtasks inside it, where the number in front of theirs changed,
        # and what the task pages say about where each of them is.
        renamed: list[tuple[str, str, str]] = []
        if not isinstance(number, _Keep):
            old_front = (node.get("number") if node.get("number") is not None
                         else _number_above(rows, owners, before or ""))
            new_front = (number if number is not None
                         else _number_above(rows, owners, owner_row["id"]
                                            if owner_row else ""))
            if old_front is not None and new_front is not None \
                    and int(old_front) != int(new_front):
                renamed = _renumber_inside(root, to, int(old_front), int(new_front))
            _restep(root, was, to, node["title"], owner_row, renamed)

        def now_of(here: str) -> str:
            now = to + here[len(was):]
            for parent, old, new in renamed:
                at = f"{parent}/{old}"
                if now == at or now.startswith(at + "/"):
                    now = f"{parent}/{new}" + now[len(at):]
            return now

        # Every row whose folder was under the old path, this one included.
        moved = []
        for row in rows.values():
            here = row.get("folder") or ""
            if here == was or here.startswith(was + "/"):
                now = now_of(here)
                if row["type"] == "task":
                    change: dict = {"folder": now}
                    if now.rsplit("/", 1)[-1] != here.rsplit("/", 1)[-1]:
                        change["slug"] = now.rsplit("/", 1)[-1]
                    if row["id"] == ident and not isinstance(number, _Keep):
                        change["number"] = number
                    store.update_task(row["id"], **change)
                elif now.rsplit("/", 1)[-1] != here.rsplit("/", 1)[-1]:
                    store.update_project(row["id"], folder=now,
                                         slug=now.rsplit("/", 1)[-1])
                else:
                    store.update_project(row["id"], folder=now)
                moved.append(row["id"])

        # And every artifact whose bytes are a file under that folder. A page
        # built into a step is named by `artifact.path`, which is a file and
        # not a folder, so it was left behind by every move until 23 September
        # 2026: a task moved from Personal to Misc went on listing its own page
        # at the Personal address, and pressing it answered 404 on a white
        # screen. The folder moved, so the rows that name files in it move too.
        for art in store.artifacts_under(was):
            here = str(art.path or "")
            store.update_artifact(art.id, path=now_of(here))
        side = read_sidecar(root / to, root)
        if side is not None:
            side["owner"] = owner or None
            write_sidecar(root / to, side, root)
            steps.own_as_workspace(sidecar_path(root / to, root), root)
        # The content index names a file against the nearest object above it,
        # and a subtask with no `.object.json` of its own is part of its
        # task's files, not an object: so the objects it was inside and is
        # inside now are read again too. Until 1 October 2026 only the moved
        # rows were, and search went on finding such a subtask's pages at the
        # folder it had left, under the task it had left, and not at all
        # where it was.
        held = {_holder(root, was.rpartition("/")[0]), _holder(root, to.rpartition("/")[0])}
        refresh(root, store, list(dict.fromkeys(moved + sorted(h for h in held if h))))
        # And every share, comment and Ask AI row that names a page under
        # it, so a link somebody was sent keeps opening the same page
        # (`rouh/pageplaces.py`).
        from . import pageplaces

        pageplaces.moved(root, was, now_of)
    log.info("moved %s from %s to %s (%s)", ident, was, to, how)
    _written()
    done = {"id": ident, "rel": to, "was": was, "moved": True, "how": how,
            "owner": owner or None, "objects": len(moved)}
    if not isinstance(number, _Keep):
        done["number"] = number
        done["renumbered"] = [f"{parent}/{new}" for parent, _old, new in renamed]
        # And what each was called, in the same order: the numbers a move took
        # away are kept on the rows (`moving.remember`).
        done["renumbered_from"] = [old for _parent, old, _new in renamed]
    return done


def _holder(root: Path, folder: str) -> str:
    """The id of the nearest object at or above `folder`: whose files its files are."""
    parts = [p for p in str(folder or "").split("/") if p]
    while parts:
        try:
            side = read_sidecar(root.joinpath(*parts), root)
        except (Refused, OSError):
            side = None
        if side and side.get("id"):
            return str(side["id"])
        parts.pop()
    return ""


class _Keep:
    """A number `move` leaves as it is, which None cannot say: None is a
    number taken away."""


KEEP = _Keep()

#: What is in front of a task's or a step's name: `62.`, `62-09.`, and the
#: early tasks' `01-`. What follows it is the name, which a move keeps.
_FRONT = re.compile(r"^\d+(?:-\d+)?[-.]")


def _renumbered(root: Path, store: objects.ObjectStore, rows: dict, owners: dict,
                under: dict, node: dict, owner_row: dict | None) -> tuple[str, int | None | _Keep]:
    """The folder name a task moved by the person gets, and its number.

    Into a task, the next subtask number there and no number of its own. Into
    a project, the number it has when it has one, and the next free task
    number when it was a subtask.
    """
    name = str(node.get("folder") or "").rsplit("/", 1)[-1]
    rest = _FRONT.sub("", name, count=1) or name
    if owner_row is not None and owner_row["type"] == "task":
        front = _number_above(rows, owners, owner_row["id"])
        return f"{_next_step_label(root, rows, under, owner_row, front)}.{rest}", None
    if node.get("number") is not None:
        return name, KEEP
    number = free_task_number(root, store)
    return f"{number}.{rest}", number


def _renumber_inside(root: Path, top: str, old: int, new: int) -> list[tuple[str, str, str]]:
    """Every subtask folder under `top` that wears `old` in front, given `new`.

    Parents before their children, and each as (the folder it is in, now; its
    old name; its new name), which is the order `move` maps paths in. Only the
    folders that are subtasks are walked, the way `_contents` finds them: what
    a subtask made - its pages, its `source-code` - keeps its names.
    """
    done: list[tuple[str, str, str]] = []
    todo = [top]
    while todo:
        here = todo.pop(0)
        try:
            with os.scandir(root / here) as found:
                names = sorted(e.name for e in found
                               if e.is_dir(follow_symlinks=False) and not _skip(e.name)
                               and STEP_NAME.match(e.name))
        except OSError:
            continue
        for name in names:
            step = STEP_FOLDER.match(name)
            now = name
            if step and int(step.group(1)) == old:
                want = f"{new}-{step.group(2)}.{step.group(3)}"
                if not (root / here / want).exists():
                    _move_folder(root, f"{here}/{name}", f"{here}/{want}")
                    done.append((here, name, want))
                    now = want
            todo.append(f"{here}/{now}")
    return done


def _restep(root: Path, was: str, to: str, title: str, owner_row: dict | None,
            renamed: list[tuple[str, str, str]]) -> None:
    """What the tasks' lists of steps say, after a move by the person.

    The task it left stops naming it, the task it went into names it with what
    the old one said about it (its group is the old task's, and stays there),
    and every task one of its subtasks was renumbered in says the new name.
    """
    old_parent, _, old_name = was.rpartition("/")
    new_name = to.rsplit("/", 1)[-1]
    said = steps.listed_steps(root / old_parent).get(old_name) if old_parent else None
    if old_parent:
        steps.forget_step(root / old_parent, old_name, root)
    if owner_row is not None and owner_row["type"] == "task":
        about = said.get("description") if isinstance(said, dict) else None
        steps.note_step(root / owner_row["folder"], new_name, title, root,
                        description=about or None)
    for parent, old, new in renamed:
        steps.rename_step(root / parent, old, new, root)


def _move_folder(root: Path, was: str, to: str) -> str:
    """Move an object's folder, with `git mv` wherever git knows the path.

    `git mv` rather than a rename, because the history has to keep following.
    The whole point of bringing this workspace in with its 380 commits was that
    `git log --follow` and `git blame` on any file in it still reach the commit
    that wrote the line, and a move git was not told about is a delete and an
    add. A workspace that is not a checkout - a copy a world stood up - is
    renamed instead, and says so.
    """
    (root / to).parent.mkdir(parents=True, exist_ok=True)
    repo = _git_root(root)
    if repo is not None:
        src = (root / was).relative_to(repo)
        dst = (root / to).relative_to(repo)
        done = subprocess.run(["git", "mv", "--", str(src), str(dst)],
                              cwd=str(repo), capture_output=True, text=True,
                              timeout=300)
        if done.returncode == 0:
            _move_beside(root, was, to)
            return "git mv"
        log.warning("git mv %s %s said: %s", src, dst, done.stderr.strip())
    os.rename(root / was, root / to)
    _move_beside(root, was, to)
    return "renamed"


def _move_beside(root: Path, was: str, to: str) -> None:
    """Carry a sidecar that sits beside its folder rather than inside it.

    A task that is its own git repository is never written into, so its
    `.object.json` lives in the project above it under the folder's name
    (`sidecar_path`). `git mv` of the folder knows nothing about that file, so
    it is moved here or the object loses its identity on the way.
    """
    old = root / was
    new = root / to
    beside = old.parent / f".object.{old.name}.json"
    if not beside.is_file():
        return
    want = new.parent / f".object.{new.name}.json"
    if beside.resolve() == want.resolve():
        return
    want.parent.mkdir(parents=True, exist_ok=True)
    repo = _git_root(root)
    if repo is not None:
        done = subprocess.run(
            ["git", "mv", "--", str(beside.relative_to(repo)), str(want.relative_to(repo))],
            cwd=str(repo), capture_output=True, text=True, timeout=120)
        if done.returncode == 0:
            return
    os.rename(beside, want)
