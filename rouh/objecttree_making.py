"""Making a project, a task or a step: `create`, the one create path.

What every write to the tree goes through is here too, and `objecttree_moving`,
`objecttree_tidy` and `objecttree_erasing` use it from here: one create or move
at a time (`_one_at_a_time`), who is told when the tree on disk has changed
(`WRITTEN`), the rows and who owns each (`tree_now`), and the rules of what may
go inside what, in a sentence (`_may_hold`).

Part of `objecttree`; callers reach every name they use as `objecttree.<name>`.
"""
from __future__ import annotations

import contextlib
import logging
import threading
import time
import uuid
from pathlib import Path

from django.db import IntegrityError

from . import instructions, objects, steps
from .objecttree_content import refresh
from .objecttree_disk import Refused, sidecar_path, write_sidecar
from .objecttree_map import ensure_imported
from .objecttree_numbers import (_free_folder, _highest_on_disk, _next_step_number, _number_above,
                                 slug_of)
from .wording import w

log = logging.getLogger("rouh.objecttree")


# ---------------------------------------------------------------------------
# Making one, and moving one
# ---------------------------------------------------------------------------
#
# **This is the one create path and the one move path, and there is no other.**
# Reading the tree was solved on 21 September 2026 and writing it was not:
# everything that made an object still made a folder first, picked its number
# by reading the folder names beside it, and left the rows to catch up. So two
# things answered "what is the next number" - a walk on disk and a column - and
# they disagreed the moment anything was renamed.
#
# Now the row is made first, in one transaction with its owner link
# (`objects.create_owned`), and the folder, the AGENTS.md and the `.object.json`
# are written out of that row. A move is the same shape the other way up: the
# link table first, then `git mv`, so the history keeps following the folder.
#
# The three rules are asked at the point of the write and nowhere else: a
# project may own projects and tasks, a task may own tasks, and **a task may
# never own a project**. `objects.may_own` is where they live; this asks it and
# turns a no into a sentence a person can read.

#: One create or move at a time in this process. The number of a step is not a
#: unique column - step numbers repeat across the workspace, there are two
#: `30-12` folders - so the thing that keeps two filings from picking the same
#: one is this lock and, behind it, a `mkdir` that refuses a folder already
#: there. A numbered task has the unique index on `task.number` as well.
_one_at_a_time = threading.RLock()

#: Told whenever the shape of the tree on disk changes here - an object made,
#: moved or removed - and handed nothing, because what changed is read back off
#: the checkout. The running server puts its save in it (`rouh/saving.py`), so
#: what Rouh makes reaches main; the command a job runs in its own checkout puts
#: nothing, because that job's commit is its save.
WRITTEN: list = []


def _written() -> None:
    for tell in WRITTEN:
        with contextlib.suppress(Exception):
            tell()


#: Where an object with no owner goes: a task made before anybody has said
#: which project it belongs to. A conversation promoted into work is that - it
#: has a number the moment it is promoted and no project until it is filed.
#:
#: **Nothing stays here.** Until 23 September 2026 the task browser drew what
#: was here under a "Not sorted" heading above the two columns, and that
#: heading is gone: a task that landed here is filed within seconds by the
#: model that reads what each project is for, and one it cannot place goes to
#: the fallback (`rouh/filing.py`). Anything still here when the tree is next
#: read is filed by `tidy` (`objecttree_tidy`), so this is the few seconds between a task
#: being made and being filed and is never a place work sits.
#:
#: It was `tasks/` until 21 September 2026, which was every task's folder while
#: the workspace was flat; there is no `tasks/` in the tree, so a task written
#: there would be a folder nothing draws and nothing walks.
UNFILED = "unfiled"

#: What a new numbered task's AGENTS.md says on the day it is made. The
#: workspace's own rule is that a task has one and that it reads with the
#: current position first, so this is the shortest thing that is true: nothing
#: has happened yet.
NEW_TASK_NOTES = """# {number}. {title}

**Status:** not started.

## Where this is

Nothing has been done yet. Made on {when}.
"""


def tree_now(store: objects.ObjectStore) -> tuple[dict, dict, dict]:
    """The rows, who owns each, and what each owns. One pass, three answers."""
    rows = {row["id"]: row for row in store.objects()}
    owner: dict[str, str] = {}
    under: dict[str, list[str]] = {}
    for src_type, src_id, dst_type, dst_id in store.owns_edges():
        if dst_type in objects.NESTS and dst_id in rows and src_id in rows:
            owner[dst_id] = src_id
            under.setdefault(src_id, []).append(dst_id)
    return rows, owner, under


def _may_hold(owner_row: dict | None, type: str, what: str) -> None:
    """The three rules, at the point of the write, in a sentence.

    A project may own projects and tasks, a task may own tasks, and a task may
    never own a project. Nothing here is a new rule: `objects.may_own` is the
    rule, and this is what a refusal reads like on a screen.
    """
    if owner_row is None:
        return
    if not objects.may_own(owner_row["type"], type):
        raise Refused(
            f"“{owner_row['title']}{w("” is a task, and a task may never hold a ")}"
            f"project. A project goes under a project, or at the top on its own. "
            f"Put “{what}” somewhere else.")
    if not owner_row.get("folder"):
        raise Refused(
            f"“{owner_row['title']}” is one of your own projects for chats. "
            "It has no folder in the workspace, so nothing in the workspace can go "
            "inside it.")


def _write_object(root: Path, rel: str, ident: str, type: str, title: str,
                  owner: str | None, number: int | None) -> None:
    """The folder, its sidecar, and a task's AGENTS.md, written out of the row,
    and a task's empty list of steps put on the row.

    This direction and never the other: the row exists by the time anything is
    made on disk, so a folder here can never be an object the database has not
    heard of.
    """
    folder = root / rel
    folder.mkdir(parents=True)
    steps.own_as_workspace(folder, root)
    write_sidecar(folder, {"id": ident, "type": type, "title": title,
                           "owner": owner}, root)
    steps.own_as_workspace(sidecar_path(folder, root), root)
    if type == "task" and number is not None:
        page = folder / instructions.NAME
        page.write_text(NEW_TASK_NOTES.format(
            number=number, title=title,
            when=time.strftime("%-d %B %Y")), encoding="utf-8")
        steps.own_as_workspace(page, root)
        # A list of its steps, empty, which makes it a task that keeps one
        # (`steps.note_step`): its row's, never a file (`rouh/taskmeta.py`).
        from . import taskmeta

        taskmeta.change_id(ident, lambda was: was if was is not None else {"steps": {}})


def create(root: str | Path, store: objects.ObjectStore, *, type: str, title: str,
           owner: str = "") -> dict:
    """Make a project, a task or a step. The row first, then the folder.

    In this order, and the order is the whole of it:

    1. the id and the number are allocated out of the object rows, inside the
       transaction that writes the row and its `owns` link
       (`objects.create_owned`);
    2. the folder, the `.object.json` sidecar and, for a numbered task, its
       AGENTS.md are written out of that row;
    3. the content index for the new object is refreshed.

    Never the other way round, and never by reading the folder names beside it
    for the next free number. A numbered task takes the next free
    `task.number`, which is a unique column, so two creates in the same instant
    cannot both keep it: the second insert is refused and this asks again. A
    step takes the next number inside the task that owns it, and has no
    `number` of its own - step numbers repeat across the workspace and
    `task.number` is unique, so leaving it empty is the truth rather than a gap.

    `owner` is the id of whatever holds it, and "" is the top: a project with
    no owner is a group, and a task with no owner goes to `unfiled/` until
    somebody files it.
    """
    from . import artifacts

    root = Path(root).resolve()
    type = (type or "").strip().lower()
    if type not in objects.NESTS:
        raise Refused(f"{w("An object in the workspace is a project or a task, ")}"
                      "and nothing else.")
    title = " ".join(str(title or "").split())
    if not title:
        raise Refused("It needs a name.")
    with _one_at_a_time:
        ensure_imported(root, store)
        rows, owners, under = tree_now(store)
        owner_row = None
        if owner:
            owner_row = rows.get(owner)
            if owner_row is None:
                raise Refused(f"There is nothing in the workspace with the id {owner}.")
        _may_hold(owner_row, type, title)
        slug = slug_of(title)
        pair = ((owner_row["type"], owner_row["id"]) if owner_row else None)

        if type == "task" and (owner_row is None or owner_row["type"] == "project"):
            parent = owner_row["folder"] if owner_row else UNFILED
            row = None
            on_disk = _highest_on_disk(root)
            for _try in range(5):
                # And past any task already on disk that no row has taken in
                # yet: a job lands its task on main, the landing moves this
                # checkout onto it, and until something reads the tree again
                # the rows do not know. Handing out that number is how one
                # number came to be two tasks.
                number = max(store.next_task_number(), on_disk + 1)
                # And past a number a task gave up to go inside another task,
                # whose row is still called by it (`free_task_number`).
                while store.get_task(artifacts.task_id(f"{number}.x")) is not None:
                    number += 1
                name = f"{number}.{slug}"
                rel = f"{parent}/{name}"
                try:
                    row = store.create_owned(
                        "task", title, owner=pair, id=artifacts.task_id(name),
                        number=number, slug=name, folder=rel)
                    break
                except IntegrityError:
                    # Somebody else took that number between the read and the
                    # write. The unique index is what decides that race, and
                    # losing it is not losing the task: ask again.
                    log.warning("task number %s was taken; asking for the next", number)
            if row is None:
                raise Refused(w("No free task number could be found."))
            ident, number_of = row.id, row.number
        else:
            if type == "task":
                label = _next_step_number(
                    rows, under, owner_row["id"],
                    _number_above(rows, owners, owner_row["id"]))
                name = f"{label}.{slug}"
            else:
                name = slug
            rel = f"{owner_row['folder']}/{name}" if owner_row else name
            if type == "project":
                rel = _free_folder(root, rows, rel)
                name = rel.rsplit("/", 1)[-1]
            ident, number_of = str(uuid.uuid4()), None
            row = store.create_owned(type, title, owner=pair, id=ident, slug=name,
                                     folder=rel)

        try:
            if (root / rel).exists():
                raise Refused(f"There is already a folder at {rel}.")
            _write_object(root, rel, ident, type, title, owner or None, number_of)
            if owner_row is not None and owner_row["type"] == "task":
                # A step, so it goes in the task's list of steps as well: the
                # workspace's own rule is that a step missing from that list
                # lands in a "Not in a group yet" column on the task's page.
                steps.note_step(root / owner_row["folder"], name, title, root)
        except BaseException:
            # Nothing half-made. The row was the first thing written and it is
            # the first thing taken back, so a create that could not reach the
            # disk leaves the database exactly as it found it.
            #
            # Without the cascade, and it is the one place that asks for that:
            # a row made a moment ago owns nothing, and taking a create back is
            # not a person deleting anything.
            if type == "task":
                store.delete_task(ident, cascade=False)
            else:
                store.delete_project(ident)
            raise
        # The owner changed too where it keeps a list of its steps, so it is
        # indexed again beside the new object rather than left a step behind.
        refresh(root, store, [ident] + ([owner] if owner else []),
                under=owner_row["folder"] if owner_row else rel)
    log.info("made the %s %s at %s", type, ident, rel)
    _written()
    return {"id": ident, "type": type, "title": title, "rel": rel, "name": name,
            "number": number_of, "owner": owner or None}
