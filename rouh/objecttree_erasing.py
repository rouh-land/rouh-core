"""Taking deleted objects out of the workspace: `erase`, their folders and their
lines in the map.

Part of `objecttree`; callers reach every name they use as `objecttree.<name>`.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import subprocess
import time
from collections.abc import Iterable
from pathlib import Path

from .objecttree_disk import Refused, _git_root
from .objecttree_making import _written
from .objecttree_map import MAP_FILE, read_map

log = logging.getLogger("rouh.objecttree")


def erase(root: str | Path, idents: Iterable[str], folders: Iterable[str]) -> dict:
    """Take deleted objects out of the workspace: their folders and the map.

    The other end of `create`, and it has to do both halves for the same reason
    that one does. The folder is obvious. The map file is not, and leaving it
    is what would make a delete come undone: `ensure_imported` reads
    `_migration-map.json` on the next page load, notices an id in it with no
    row, and writes the row again. A task deleted at four o'clock would be back
    at five past, with its number, under its old owner.

    So the entries go with the folders, in one write, and the rows are already
    gone by the time this is called. Nothing here raises: what is on disk is
    derived from the rows, and a folder that could not be removed is litter to
    be said in the log rather than a reason to put a deleted object back.

    A folder inside another folder being removed is skipped, because removing
    the outer one already took it.
    """
    root = Path(root).resolve()
    gone = {"folders": [], "left": [], "entries": 0}
    for rel in _outermost(folders):
        if _remove_folder(root, rel):
            gone["folders"].append(rel)
        elif _already_gone(root, rel):
            # A row whose folder had gone before it did (fr_bb3ff32f17b9, a
            # subtask moved away under a row of its own): nothing to remove,
            # and it is still a folder that went, so the page drawing it takes
            # itself off it (`canvasLeftBehind` in app.js).
            gone["folders"].append(rel)
        else:
            gone["left"].append(rel)
    gone["entries"] = _forget_in_map(root, set(idents), list(folders))
    if gone["folders"]:
        _written()
    return gone


def _outermost(folders: Iterable[str]) -> list[str]:
    """The folders to remove, with anything already inside one of them dropped."""
    clean = sorted({str(f).strip().strip("/") for f in folders if str(f).strip()},
                   key=lambda f: (len(Path(f).parts), f))
    keep: list[str] = []
    for rel in clean:
        if any(rel == held or rel.startswith(held + "/") for held in keep):
            continue
        keep.append(rel)
    return keep


def _already_gone(root: Path, rel: str) -> bool:
    """Whether nothing at all is at that path under the workspace."""
    if not rel or rel.startswith("/") or ".." in Path(rel).parts:
        return False
    return not os.path.lexists(root / rel)


def _inside(root: Path, rel: str) -> Path | None:
    """That folder, if it really is one and really is under the workspace."""
    if not rel or rel.startswith("/") or ".." in Path(rel).parts:
        log.warning("refusing to remove %r: it is not a path inside the workspace", rel)
        return None
    whole = (root / rel)
    try:
        real = whole.resolve()
    except OSError:
        return None
    if real == root or root not in real.parents:
        log.warning("refusing to remove %s: it is not inside %s", rel, root)
        return None
    return whole if whole.is_dir() and not whole.is_symlink() else None


def _remove_folder(root: Path, rel: str) -> bool:
    """One object's folder, with `git rm` wherever git knows the path.

    `git rm -r` rather than a plain delete, for the mirror of the reason
    `_move_folder` uses `git mv`: the removal is staged, so the next commit in
    the workspace says the folder was deleted instead of leaving it as an
    unstaged disappearance somebody has to notice. A workspace that is not a
    checkout, or a path git has never heard of, is removed outright.
    """
    whole = _inside(root, rel)
    if whole is None:
        return False
    repo = _git_root(root)
    if repo is not None:
        # `-f`, because a file edited since the last commit is still a file
        # that is being deleted on purpose: without it `git rm` refuses the
        # whole folder over one modified file and leaves the deletion
        # unstaged, which is a delete nobody committing the workspace would
        # notice. The rows are already gone; this is the derived half.
        done = subprocess.run(
            ["git", "rm", "-r", "-q", "-f", "--ignore-unmatch", "--",
             str(whole.relative_to(repo))],
            cwd=str(repo), capture_output=True, text=True, timeout=300)
        if done.returncode != 0:
            log.warning("git rm %s said: %s", rel, done.stderr.strip())
    # `git rm` leaves anything it did not track, and there is no repository at
    # all in a world stood up from a copy, so the folder is finished off here
    # either way.
    shutil.rmtree(whole, ignore_errors=True)
    # The sidecar of a task that is its own repository sits beside the folder
    # rather than inside it, so `git rm` of the folder never touched it.
    beside = whole.parent / f".object.{whole.name}.json"
    with contextlib.suppress(OSError):
        beside.unlink()
    if whole.exists():
        log.warning("the folder %s could not be removed", rel)
        return False
    # `git rm -r` takes away a parent directory it has just emptied, and the
    # parent here is the folder of the project this one was in - an object of
    # its own, with a row that is not being deleted. So it is put back: a
    # project whose last task goes is an empty project, not a missing one.
    with contextlib.suppress(OSError):
        whole.parent.mkdir(parents=True, exist_ok=True)
    log.info("removed the folder %s", rel)
    return True


def _forget_in_map(root: Path, idents: set[str], folders: list[str]) -> int:
    """Take the deleted objects out of `_migration-map.json`. Says how many went.

    By id, and by path as well: an object made since the map was last written
    has no entry, and one whose folder was inside a deleted folder has an entry
    that names a path which is not there any more.
    """
    path = root / MAP_FILE
    if not path.is_file():
        return 0
    try:
        body = read_map(root)
    except Refused:
        log.warning("%s could not be read, so nothing was taken out of it", path)
        return 0
    under = [f.strip("/") for f in folders if f.strip("/")]

    def goes(entry: dict) -> bool:
        if entry.get("id") in idents:
            return True
        where = str(entry.get("new_path") or "").strip("/")
        return bool(where) and any(where == rel or where.startswith(rel + "/")
                                   for rel in under)

    kept = [e for e in body["objects"] if not goes(e)]
    went = len(body["objects"]) - len(kept)
    if not went:
        return 0
    body["objects"] = kept
    body["written_at"] = time.time()
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(body, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
    except OSError:
        log.exception("%s could not be written", path)
        return 0
    log.info("took %d object(s) out of %s", went, path)
    return went
