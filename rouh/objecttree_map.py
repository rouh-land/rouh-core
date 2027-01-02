"""The migration map, `_migration-map.json`: written out of the tree, and read
into the database.

The map names every object of a workspace at once: where it was before the tree
was reshaped, where it is now, its id, its type and its owner. `build_map` works
it out from the sidecars and git's log, `import_map` makes the rows say what it
says, and `ensure_imported` does that the first time Rouh is asked to draw a
workspace, and again whenever the map names an object with no row.

Part of `objecttree`; callers reach every name they use as `objecttree.<name>`.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from . import objects, taskrecord
from .config import WORKSPACE_MAP
from .objecttree_disk import TASK_FOLDER, Refused, _title_on_disk, read_tree

#: The whole mapping, written when the tree was reshaped: old path, new path,
#: object id, type, owner id. At the workspace root, committed. The name is
#: `config.WORKSPACE_MAP`, because config has to know it as well: it is what
#: says a folder is a workspace Rouh can draw.
MAP_FILE = WORKSPACE_MAP


# ---------------------------------------------------------------------------
# The migration map
# ---------------------------------------------------------------------------


def first_seen(repo: str | Path, prefix: str) -> dict[str, float]:
    """When git first saw each file under a prefix, in one pass of the log.

    One `git log` for the whole workspace rather than one per folder: 380
    commits read once, against 400 objects asked one at a time.

    Rename detection is on, which is what makes the answer the date that
    matters. Without it the commit that reshaped the tree would look like 1,319
    files being added at once, and every task in the workspace would have been
    born on 21 September 2026. With it those are renames, `--diff-filter=A`
    passes over them, and what comes back is the day each file was really
    written - under the path it had then, which is why the lookup is by old
    path.
    """
    seen: dict[str, float] = {}
    try:
        out = subprocess.run(
            ["git", "log", "--reverse", "--format=@%at", "--name-only",
             "--find-renames", "--diff-filter=A", "--", prefix],
            cwd=str(repo), capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError):
        return seen
    when = 0.0
    for line in out.stdout.splitlines():
        if line.startswith("@"):
            when = float(line[1:] or 0)
        elif line.strip():
            seen.setdefault(line.strip(), when)
    return seen


def old_path_of(rel: str, old_prefix: str = "tasks") -> str:
    """Where an object was before the tree was reshaped, or "" for a project.

    A task was at `tasks/NN.name`, and a step was inside it under a path that
    did not change, so the old path is the new one from the numbered task
    folder downwards with `tasks/` in front of it.
    """
    parts = Path(rel).parts
    for at, part in enumerate(parts):
        if TASK_FOLDER.match(part):
            return "/".join((old_prefix, *parts[at:]))
    return ""


def build_map(root: str | Path, repo: str | Path | None = None,
              old_prefix: str = "tasks") -> dict:
    """The whole mapping, as it is written to `_migration-map.json`.

    One entry per object: where it was before the tree was reshaped, where it
    is now, its id, its type, the id of whatever owns it, and the day git first
    saw anything in it. A project has no old path, because a project is what
    the reshaping made, and its date is the earliest of what it holds.
    """
    root = Path(root)
    repo = Path(repo) if repo else root
    inside = "" if repo.resolve() == root.resolve() else (
        str(root.resolve().relative_to(repo.resolve())) + "/")
    born = first_seen(repo, inside or ".")

    def dates_under(where: str) -> list[float]:
        # The exact path as well as everything under it: a task that is its
        # own repository is one gitlink in the log and has no files of its own.
        want = f"{inside}{where}"
        return [when for path, when in born.items()
                if where and (path == want or path.startswith(want + "/"))]

    nodes = read_tree(root)
    entries = []
    for node in nodes:
        old = old_path_of(node.rel, old_prefix) if node.type == "task" else ""
        # The old path first, because that is the name the log holds for
        # everything that was here before the reshaping. A task written since
        # then was never at `tasks/`, and the log holds it where it is, so the
        # new path is asked when the old one answers nothing. Without this a
        # task added after 21 September 2026 has no date at all.
        dates = dates_under(old) or dates_under(node.rel)
        entries.append({
            "old_path": old,
            "new_path": node.rel,
            "id": node.id,
            "type": node.type,
            "owner": node.owner,
            "title": node.title,
            "number": node.number,
            "slug": Path(node.rel).name,
            "created_at": min(dates) if dates else None,
        })

    # A project's date is the earliest date of anything under it, worked out
    # from the bottom up so a project of projects gets one too.
    by_id = {e["id"]: e for e in entries}
    for entry in sorted(entries, key=lambda e: -len(Path(e["new_path"]).parts)):
        owner = by_id.get(entry["owner"] or "")
        if owner is None or entry["created_at"] is None:
            continue
        if owner["created_at"] is None or entry["created_at"] < owner["created_at"]:
            owner["created_at"] = entry["created_at"]

    return {
        "about": (
            "Every object in this workspace: where it was before the tree was "
            "reshaped on 21 September 2026, where it is now, its stable id, "
            "whether it is a project or a task, and the id of whatever owns it. "
            "The same four fields are in each folder's .object.json; this file "
            "is all of them at once, and is what the database is imported from."
        ),
        "written_at": time.time(),
        "objects": entries,
    }


def read_map(root: str | Path) -> dict:
    """The committed mapping, or a refusal saying it is not there."""
    path = Path(root) / MAP_FILE
    try:
        with open(path, encoding="utf-8") as fh:
            body = json.load(fh)
    except (OSError, ValueError) as exc:
        raise Refused(f"{path} could not be read: {exc}") from exc
    if not isinstance(body, dict) or not isinstance(body.get("objects"), list):
        raise Refused(f"{path} does not hold a list of objects")
    return body


def has_map(root: str | Path) -> bool:
    """Whether this workspace has been reshaped and carries its mapping."""
    return bool(root) and (Path(root) / MAP_FILE).is_file()


# ---------------------------------------------------------------------------
# Into the database
# ---------------------------------------------------------------------------


def import_map(root: str | Path, store: objects.ObjectStore) -> dict:
    """Make the database say exactly what the tree says, and answer with counts.

    Rows first, then the links, because a link needs both ends to be there. Run
    it twice and the second run writes nothing new: a row that is already there
    is updated to match the folder, and `attach` is one upsert.
    """
    body = read_map(root)
    entries = body["objects"]
    made = {"project": 0, "task": 0}
    changed = 0
    now = time.time()

    for entry in entries:
        type, ident = entry["type"], entry["id"]
        created = entry.get("created_at") or now
        if type == "project":
            if store.get_project(ident) is None:
                store.create_project(entry["title"], id=ident, number=entry.get("number"),
                                     slug=entry.get("slug") or "",
                                     status="open",
                                     folder=entry["new_path"], created_at=created,
                                     updated_at=now)
                made["project"] += 1
            else:
                store.update_project(ident, title=entry["title"],
                                     number=entry.get("number"),
                                     slug=entry.get("slug") or "",
                                     folder=entry["new_path"], updated_at=now)
                changed += 1
        else:
            if store.get_task(ident) is None:
                # Not started: the map says where a task is, never how far along
                # it is, which is the row's alone (`rouh/taskrecord.py`). What a
                # job said about it before it had a row is made now.
                store.create_task(entry["title"], id=ident, number=entry.get("number"),
                                  slug=entry.get("slug") or "", state=taskrecord.begins(),
                                  folder=entry["new_path"], created_at=created,
                                  updated_at=now, origin={})
                taskrecord.apply_pending(store, ident)
                made["task"] += 1
            else:
                # The title its folder says, where it says one: a task renamed
                # since the map was written has its new name in its
                # `.object.json` (`owning.rename`), and the map's line is the
                # name it had then.
                title = _title_on_disk(Path(root), entry["new_path"]) or entry["title"]
                # Never its status: until 6 October 2026 this put the map's
                # word for it back over every task's row whenever the map
                # grew, and only the next read of the files set them right
                # again.
                store.update_task(ident, title=title, number=entry.get("number"),
                                  slug=entry.get("slug") or "",
                                  folder=entry["new_path"], updated_at=now)
                changed += 1

    types = {e["id"]: e["type"] for e in entries}
    linked = 0
    for entry in entries:
        owner = entry.get("owner")
        if not owner:
            continue
        if owner not in types:
            raise Refused(f"{entry['new_path']} names an owner that is not in the map:"
                          f" {owner}")
        store.attach(types[owner], owner, entry["type"], entry["id"])
        linked += 1

    return {"projects": made["project"], "tasks": made["task"],
            "updated": changed, "links": linked, "objects": len(entries)}


def ensure_imported(root: str | Path, store: objects.ObjectStore) -> dict | None:
    """Take the tree in the first time Rouh is asked to draw it.

    Nothing runs the import by hand on a server, and nothing should: a
    workspace with a mapping in it and no rows for it is a workspace that has
    not been read yet, and reading it is what this does. It is skipped the
    moment the rows are there, so it costs one query on every later call.

    It is skipped once every object in the mapping has a row, rather than once
    the first one does. A workspace grows: a task written since the last import
    is a new line in the mapping and would otherwise never be read, and a task
    whose row was made before the tree existed - `task-50`, whose row pointed
    at a `tasks/` path that is not there any more - would go on pointing at
    nothing. One query answers it, over rows the caller is about to read anyway.

    A workspace with no mapping is not one Rouh draws, and this does nothing
    at all for it.
    """
    if not has_map(root):
        return None
    try:
        wanted = {entry["id"] for entry in read_map(root)["objects"]}
    except (Refused, KeyError, TypeError):
        return None
    if not wanted or wanted <= {row["id"] for row in store.objects()}:
        return None
    return import_map(root, store)
