"""The repairs the tree makes to itself (`tidy`), and checking the folders and
the rows against each other (`verify`).

Part of `objecttree`; callers reach every name they use as `objecttree.<name>`.
"""
from __future__ import annotations

import contextlib
import logging
import time
from pathlib import Path

from django.db import DatabaseError, IntegrityError

from . import objects
from .objecttree_content import refresh
from .objecttree_disk import Refused, _sidecar_id, _skip, _title_on_disk, read_tree
from .objecttree_making import UNFILED, _one_at_a_time, _write_object, _written, tree_now
from .objecttree_map import has_map
from .objecttree_moving import move
from .objecttree_numbers import slug_of

log = logging.getLogger("rouh.objecttree")


# ---------------------------------------------------------------------------
# The repairs the tree makes to itself
# ---------------------------------------------------------------------------
#
# `ensure_imported` (`objecttree_map`) is how a workspace gets into the
# database the first time. This is the other half: what to do when the two have already come
# apart, which they had by 23 September 2026 in three ways the person could
# see on one screen.
#
# It runs wherever the tree is about to be drawn, because that is the moment
# a repair is worth anything, and it is cheap: one pass over the rows the
# caller is reading anyway, and it writes nothing at all when there is nothing
# wrong, which is every call after the first.


def _unshadow(root: Path, store: objects.ObjectStore, rows: dict) -> list[str]:
    """One folder, one object: any second row claiming a folder is removed.

    **This is what was wrong with Research and Personal.** Both are projects
    in the private column, and both had a *task* row pointing at the project's
    own folder as well - `task-research` at `private/research`, `task-personal` at
    `private/personal` - minted by `artifacts.ensure_task` from the parent of a
    page it was taking in. The task browser drew each of them as a task nobody
    had filed, under "Not sorted", carrying the eleven and the five tasks of
    the project it was standing in front of. Clicking one gave the project's
    contents, because it was the project's folder; dragging one did nothing a
    person could make sense of, because the project was not going anywhere.

    The sidecar decides, because the sidecar is what makes a folder an object
    and it names exactly one id. Where there is no sidecar to ask, a project
    keeps the folder: a project is a folder the person made and a task can
    always be given another one.

    What the loser owned is given to the keeper first - everything it owned,
    the pages and the chats as well as the tasks - and the row goes after with
    no cascade, so nothing is orphaned and nothing is taken away.
    """
    gone: list[str] = []
    claims: dict[str, list[str]] = {}
    for ident, row in rows.items():
        folder = str(row.get("folder") or "")
        if folder:
            claims.setdefault(folder, []).append(ident)
    for folder, idents in claims.items():
        if len(idents) < 2:
            continue
        said = _sidecar_id(root, folder)
        keeper = said if said in idents else next(
            (i for i in idents if rows[i]["type"] == "project"), idents[0])
        kind_of_keeper = rows[keeper]["type"]
        for ident in idents:
            if ident == keeper:
                continue
            for kind, child in store.children_of(rows[ident]["type"], ident):
                if not objects.may_own(kind_of_keeper, kind):
                    continue
                with contextlib.suppress(objects.Refused, DatabaseError):
                    store.attach(kind_of_keeper, keeper, kind, child)
            store.delete(rows[ident]["type"], ident, cascade=False)
            gone.append(ident)
            log.info("%s was a second row for the folder %s, which is %s: it is "
                     "gone and what it held is now %s's", ident, folder, keeper,
                     keeper)
    return gone


def _retitle_from_disk(root: Path, store: objects.ObjectStore,
                       rows: dict) -> list[str]:
    """A project whose sidecar has been renamed under it follows the sidecar.

    The folder is the derived half for nearly everything, and the one thing it
    is not derived about is what it says it is: `.object.json` is committed, it
    travels with the workspace, and a rename made in it is an inbound change to
    take in rather than an override to argue with. `conversations.reconcile`
    has done exactly this for a numbered task's title since the tree was
    reshaped; this is the same rule for a project, and it is how **Private
    became Personal** - two committed files and no migration to run by hand.

    Projects only. A task's title is also written in its folder's name and in
    its meta, and `reconcile` already owns that argument.
    """
    changed: list[str] = []
    for ident, row in rows.items():
        if row["type"] != "project":
            continue
        said = _title_on_disk(root, str(row.get("folder") or ""))
        if not said or said == (row["title"] or ""):
            continue
        store.update_project(ident, title=said, updated_at=time.time())
        changed.append(ident)
        log.info("the project %s is called %r on disk and %r in the database: "
                 "the database follows it", ident, said, row["title"])
    return changed


def _give_it_a_folder(root: Path, store: objects.ObjectStore, rows: dict,
                      owners: dict, ident: str, home: str) -> str:
    """One task row with no folder gets the folder it should have had.

    Written out exactly the way `create` writes one - the row is already there,
    so this is step two of that function and nothing else - and put inside
    `home`, the project it is to live in.

    A task with no folder is a task nothing can be done to: it cannot be
    opened, because there is no page anywhere to open; and it cannot be moved,
    because `move` has nothing to move and says so. "Weekend plans" was one
    of those, made by **New task** on 22 September 2026, and the whole of what
    the person could do with it was drag it somewhere and read the refusal.
    """
    row = rows[ident]
    holder = rows.get(home) if home else None
    parent = str((holder or {}).get("folder") or "") if holder else ""
    number = row.get("number")
    for _try in range(5):
        if number is None:
            number = store.next_task_number()
        name = f"{number}.{slug_of(row['title'] or row.get('slug') or '')}"
        rel = f"{parent}/{name}" if parent else f"{UNFILED}/{name}"
        if (root / rel).exists():
            number = None
            continue
        try:
            store.update_task(ident, number=number, slug=name, folder=rel)
        except IntegrityError:
            number = None
            continue
        _write_object(root, rel, ident, "task", row["title"], home or None, number)
        if holder is not None and owners.get(ident) != home:
            with contextlib.suppress(objects.Refused, DatabaseError):
                store.attach("project", home, "task", ident)
        row["folder"], row["number"], row["slug"] = rel, number, name
        log.info("%s had no folder in the workspace, so it was given %s", ident, rel)
        return rel
    log.warning("%s could not be given a folder in the workspace", ident)
    return ""


def _columns_are_folders(root: Path, store: objects.ObjectStore, rows: dict,
                         owners: dict) -> list[str]:
    """A project at the top with no folder is given one, beside Work and Personal.

    A project at the top is a column: the task browser draws every one of them
    as one (`objectindex._Tree.tops`), and Manage projects offers each of them
    as a place a project can go. Work and Personal are folders of the
    workspace, `work/` and `private/`, with an `.object.json` naming them.

    **This is what was wrong with Rouh.** 🪸Rouh was a chat folder the person
    made in the sidebar on 19 September 2026, and moving the chats onto the
    object model made it a project row with no folder - one of the person's
    own projects for chats - at the top. So it was a column and not one: Manage
    projects listed it beside Work and Personal and refused every press on it
    ("It has no folder in the workspace, so nothing in the workspace can go
    inside it"), and the task browser, which draws only a column that has a
    folder to file into, left it out. Petar, 29 September 2026: "get
    understanding of what kind of model Rouh is and if it is the same object
    type as work and personal and make it if it is not".

    So it is made one. Its row keeps its id, which is what every chat filed
    under it points at, so nothing it holds moves. Where a folder at the top
    already names that id - one committed to main, as `rouh/` was - that folder
    is the one it takes; otherwise one is written out the way `create` writes
    one, named for its title. The picture at the front of a sidebar project's
    name is left off the folder's title, because a folder of the workspace is
    drawn with the folder picture and its plain name, as Work and Personal are.
    """
    from . import chats

    made: list[str] = []
    for ident, row in rows.items():
        if row["type"] != "project" or row.get("folder") or owners.get(ident):
            continue
        rel = next((kid.name for kid in sorted(root.iterdir())
                    if kid.is_dir() and not _skip(kid.name)
                    and _sidecar_id(root, kid.name) == ident), "")
        title = " ".join((row["title"] or "").split())
        while title and chats.is_emoji(title[0]):
            title = title[1:].strip()
        title = title or row["title"] or "Project"
        if not rel:
            base = slug_of(title)
            rel = base
            for n in range(2, 50):
                if not (root / rel).exists():
                    break
                rel = f"{base}-{n}"
            else:
                log.warning("%s could not be given a folder in the workspace", ident)
                continue
            _write_object(root, rel, ident, "project", title, None, None)
        store.update_project(ident, title=_title_on_disk(root, rel) or title,
                             slug=rel, folder=rel, updated_at=time.time())
        row["folder"], row["slug"] = rel, rel
        made.append(ident)
        log.info("the project %s was at the top with no folder, so it is the column"
                 " %s in the workspace now", ident, rel)
    return made


def columns_are_folders(root: str | Path, store: objects.ObjectStore) -> list[str]:
    """`_columns_are_folders` on its own, for a project just made at the top.

    `tidy` does the same on its way to drawing the browser; this is for the
    sidebar's New project, so a project made at the top is a column with its
    folder from its first moment rather than from the next time the browser is
    opened. Never raises.
    """
    if not has_map(root):
        return []
    base = Path(root).resolve()
    try:
        with _one_at_a_time:
            rows, owners, _under = tree_now(store)
            made = _columns_are_folders(base, store, rows, owners)
    except Exception:
        log.exception("the columns at %s could not be given their folders", base)
        return []
    if made:
        _written()
        with contextlib.suppress(Exception):
            refresh(base, store, made)
    return made


def _no_project(rows: dict, owners: dict, ident: str) -> bool:
    """Whether this task is in no project: unowned, or under a column itself.

    A top-level project is a column - Work, Personal - and a task hanging
    straight off one of those is in none of the projects the person made, which
    is what the browser used to draw under "Not sorted".
    """
    owner = owners.get(ident)
    if owner is None:
        return True
    row = rows.get(owner)
    return row is not None and row["type"] == "project" and owners.get(owner) is None


def tidy(root: str | Path, store: objects.ObjectStore) -> dict:
    """Put right whatever the tree and the rows disagree about. Never raises.

    Four repairs, in this order because each needs the one before it:

    0. **a column with no folder** - a project at the top that is a row and
       nothing else is given its folder beside Work and Personal
       (`_columns_are_folders`);
    1. **two rows for one folder** - one of them goes, and what it held moves
       to the one the folder itself names (`_unshadow`);
    2. **a project renamed in its committed sidecar** - the row follows it
       (`_retitle_from_disk`);
    3. **a task in no project** - it goes into the fallback, folder and all,
       and one with no folder at all is given one on the way
       (`_give_it_a_folder`), so it can be opened and dragged like every other
       task on the board.

    The third is what makes the board honest now that there is no "Not sorted"
    heading on it. A task in no project has nowhere to be drawn, and a task
    that is not drawn is worse than one under a heading nobody likes, so the
    answer is that there is no such task rather than that the page hides it.
    It costs nothing on a workspace that is already in order.

    It cannot take a decision away from the model that files a new task,
    because Miscellaneous is not a decision: `server.NewTasks` goes on asking
    about a task that is sitting in the fallback and moves it when it has an
    answer.

    Called wherever the browser is about to be drawn. It is a read and nothing
    else on every call but the first, so it costs one pass over rows the
    caller has already asked for.
    """
    counts = {"columns": 0, "unshadowed": 0, "retitled": 0, "given_a_folder": 0,
              "filed": 0}
    if not has_map(root):
        return counts
    base = Path(root).resolve()
    fresh: list[str] = []
    try:
        with _one_at_a_time:
            rows, owners, _under = tree_now(store)
            columns = _columns_are_folders(base, store, rows, owners)
            counts["columns"] = len(columns)
            fresh.extend(columns)
            gone = _unshadow(base, store, rows)
            counts["unshadowed"] = len(gone)
            if gone:
                rows, owners, _under = tree_now(store)
            counts["retitled"] = len(_retitle_from_disk(base, store, rows))
            adrift = [ident for ident, row in rows.items()
                      if row["type"] == "task" and _no_project(rows, owners, ident)]
            if adrift:
                from . import filing

                home = filing.where_it_goes(store)
                if home and rows.get(home, {}).get("folder"):
                    for ident in adrift:
                        if not (rows[ident].get("folder") or ""):
                            if _give_it_a_folder(base, store, rows, owners,
                                                 ident, home):
                                counts["given_a_folder"] += 1
                                fresh.append(ident)
                            continue
                        # It has a folder, so it moves the one move path's
                        # way: the link first, then `git mv`, so the history
                        # keeps following the folder. A refusal is said out
                        # loud rather than swallowed: it is the one shape of
                        # this that does not mend itself, and it would
                        # otherwise be tried again on every page load with
                        # nothing anywhere saying why.
                        try:
                            move(base, store, ident, home)
                        except (Refused, OSError, objects.Refused) as exc:
                            log.warning("%s is in no project and could not be "
                                        "filed into %s: %s", ident, home, exc)
                            continue
                        counts["filed"] += 1
                        log.info("%s was in no project, so it was filed into %s",
                                 ident, home)
    except Exception:
        # Derived work on a page somebody is waiting for: a repair that cannot
        # be made is never a reason the board does not draw.
        log.exception("the workspace tree at %s could not be tidied", base)
        return counts
    if any(counts.values()):
        log.info("the workspace tree was tidied: %s", counts)
        _written()
    if fresh:
        # A folder written a moment ago has files in it nothing has read.
        with contextlib.suppress(Exception):
            refresh(base, store, fresh)
    return counts


# ---------------------------------------------------------------------------
# Checking it both ways
# ---------------------------------------------------------------------------


def verify(root: str | Path, store: objects.ObjectStore) -> dict:
    """Does the database say what the tree says, and is it a tree at all.

    Four questions, and the answer names every object that fails one:

    - every object folder on disk has a row;
    - every row that names a folder has that folder on disk. A row that names
      no folder at all is not in the tree and is not claiming to be: a chat
      folder in the rail is a `project` row with nothing on disk behind it, and
      calling that a disagreement would make this say the workspace and the
      database had come apart every time somebody made one;
    - nothing is owned twice, which the database itself refuses but which is
      asked again here because a file can be older than the index that refuses
      it;
    - following ownership upwards from every object reaches a top with no
      owner, so there is no ring.
    """
    root = Path(root)
    on_disk = {node.id: node for node in read_tree(root)}
    rows = {row["id"]: row for row in store.objects()}

    missing_row = sorted(rel for ident, node in on_disk.items()
                         if ident not in rows for rel in [node.rel])
    missing_folder = []
    wrong_folder = []
    for ident, row in rows.items():
        if not row["folder"]:
            continue
        node = on_disk.get(ident)
        if node is None:
            missing_folder.append(f"{row['type']} {ident} ({row['folder']})")
        elif node.rel != row["folder"]:
            wrong_folder.append(f"{ident}: the row says {row['folder']!r},"
                                f" the disk says {node.rel!r}")
        elif not (root / row["folder"]).is_dir():
            missing_folder.append(f"{row['type']} {ident} ({row['folder']})")

    owners: dict[str, list[str]] = {}
    for src_type, src_id, dst_type, dst_id in store.owns_edges():
        if dst_type in objects.NESTS:
            owners.setdefault(dst_id, []).append(src_id)
    owned_twice = sorted(f"{ident} is owned by {', '.join(who)}"
                         for ident, who in owners.items() if len(who) > 1)

    rings = []
    for ident in rows:
        seen = {ident}
        at = (owners.get(ident) or [None])[0]
        while at is not None:
            if at in seen:
                rings.append(f"{ident} is inside itself, through {at}")
                break
            seen.add(at)
            at = (owners.get(at) or [None])[0]

    wrong_owner = []
    for ident, row in rows.items():
        for who in owners.get(ident, []):
            owner_row = rows.get(who)
            if owner_row is None:
                continue
            if not objects.may_own(owner_row["type"], row["type"]):
                wrong_owner.append(f"a {owner_row['type']} owns a {row['type']}:"
                                   f" {who} owns {ident}")

    tops = sorted(rows[i]["title"] for i in rows if not owners.get(i))
    counts = {
        "folders": len(on_disk),
        "rows": len(rows),
        "projects": sum(1 for r in rows.values() if r["type"] == "project"),
        "tasks": sum(1 for r in rows.values() if r["type"] == "task"),
        "owns_links": sum(len(v) for v in owners.values()),
        "at_the_top": tops,
    }
    problems = {
        "folders_with_no_row": missing_row,
        "rows_with_no_folder": sorted(missing_folder),
        "rows_pointing_elsewhere": sorted(wrong_folder),
        "owned_twice": owned_twice,
        "rings": sorted(set(rings)),
        "owners_the_rules_refuse": sorted(wrong_owner),
    }
    return {"counts": counts, "problems": problems,
            "ok": not any(problems.values())}
