"""Files and folders of a run, outside git: removed, swept, written and dropped.

The ``rmtree``, ``sweep-scratch``, ``write`` and ``drop`` commands of ``asuser.py``. What counts as a
leftover is ``reaper.py``'s to say, and only its rules are read from there.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from .asuser_git import _inside, _out
from .asuser_worktrees import _a_run_folder


def rmtree(args) -> int:
    """Remove a run's folder that is not a git checkout: a scratch run's."""
    if not _a_run_folder(args.path, args.runs):
        return _out({"ok": False, "reason": f"{args.path} is not a run's folder inside {args.runs}"})
    shutil.rmtree(args.path, ignore_errors=True)
    return _out({"ok": True, "removed": not os.path.exists(args.path)})


def sweep_scratch(args) -> int:
    """Delete the leftover worlds in the scratch filesystem, as their owner.

    The other half of ``reaper.py``, and it is here rather than there because
    of who owns what. The program runs as ``one``; everything a run makes
    belongs to the run's own user, mode 0700, in a sticky ``/tmp`` where only
    the owner may unlink. So the program can see a leftover world and can
    neither measure nor delete it: on 22 September 2026 its sweep reported
    "7 loose folders, 0 MB" and freed nothing, which is exactly that.

    Processes needed no such help - a cgroup ends those whoever owns them - so
    this is the only part of the sweep that has to change hands, and the sudo
    rule that already lets the program run this file covers it with no new
    privilege of any kind.

    **What may be deleted is decided here, not by the caller.** The caller
    hands over a root and an age and nothing else; the rules are read from
    ``reaper.py``, the same ones the sweep and Jarvis's orb use, so there is
    one definition of a leftover and no list of paths that a mistake upstream
    could widen. A folder goes only when it is directly under the root, is
    named by one of the prefixes this repository's own tooling makes, is older
    than the age, and no live process is holding it open.
    """
    root = Path(args.root)
    older = max(float(args.older_than), 60.0)
    if not root.is_dir():
        return _out({"ok": False, "reason": f"{args.root} is not a folder"})
    reaper = _reaper()
    if reaper is None:
        return _out({"ok": False, "reason": "reaper.py could not be imported"})
    busy = reaper.folders_in_use()
    now = time.time()
    gone, freed, kept = [], 0, 0
    for folder in reaper.leftover_folders(root):
        try:
            if now - folder.stat().st_mtime < older:
                kept += 1
                continue
        except OSError:
            continue
        if any(where == folder or folder in where.parents for where in busy):
            kept += 1
            continue
        size = reaper.folder_bytes(folder)
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists():
            kept += 1
            continue
        gone.append(str(folder))
        freed += size
    return _out({"ok": True, "folders": len(gone), "bytes": freed,
                 "kept": kept, "removed": gone[:50]})


def _reaper():
    """``one.reaper``, for the rules about what a leftover is.

    This file is run as a script under ``python3 -I``, so its own folder is on
    the path and the package above it is not. The package is what holds the
    rules, and they are not written twice.
    """
    above = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if above not in sys.path:
        sys.path.insert(0, above)
    try:
        from one import reaper
        return reaper
    except Exception:
        return None


def write(args) -> int:
    if not _inside(args.path, args.runs):
        return _out({"ok": False, "reason": f"{args.path} is not inside {args.runs}"})
    data = sys.stdin.buffer.read()
    folder = os.path.dirname(args.path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".write-")
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    os.chmod(tmp, int(args.mode, 8))
    os.replace(tmp, args.path)
    return _out({"ok": True, "bytes": len(data)})


def drop(args) -> int:
    """Write a file dropped on a run's terminal into its own folder (D52).

    Unlike ``write`` it never overwrites: a second screenshot.png lands beside
    the first as screenshot-2.png. The name is chosen here, as the run's own
    user, because that user is the one who can read the folder; the program
    cannot, and would be guessing.
    """
    if not _inside(args.path, args.runs):
        return _out({"ok": False, "reason": f"{args.path} is not inside {args.runs}"})
    data = sys.stdin.buffer.read()
    folder = os.path.dirname(args.path)
    os.makedirs(folder, exist_ok=True)
    stem, ext = os.path.splitext(os.path.basename(args.path))
    mode = int(args.mode, 8)
    for nth in range(1, 1000):
        path = os.path.join(folder, stem + ("" if nth == 1 else f"-{nth}") + ext)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
        except FileExistsError:
            continue
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        return _out({"ok": True, "path": path, "bytes": len(data)})
    return _out({"ok": False, "reason": f"there are already a thousand files called {stem}{ext}"})
