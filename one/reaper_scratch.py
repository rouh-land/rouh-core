"""The scratch filesystem: which folders in it are leftovers, and what they hold.

What this repository's own tooling leaves in ``/tmp``, named by prefix, which
of those a live process is still using, how much each holds and how much of it
all has no owner. Nothing here deletes anything: the sweep in ``reaper.py``
does, and ``asuser.py sweep-scratch`` for a folder of the run's own user.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from .reaper_processes import _pids

#: Folders in the tmpfs that belong to this repository's own tooling, by the
#: prefix each one is made with. Named rather than inferred: ``/tmp`` holds
#: tmux's sockets, PostgreSQL's shared memory and systemd's private folders,
#: and a sweep that took everything old would take those too. Every prefix
#: here is made by something in this repository - the harness in
#: ``tests/e2e/``, the stand-ins in ``rouh/testing/``, Playwright, and the
#: temporary worlds a check of one's own builds.
SCRATCH_PREFIXES = (
    "e2e-serve-",                 # tests/e2e/serve.py, a world held for a browser
    "playwright-artifacts-",
    "playwright-pytest-",
    "playwright_",                # the browser profiles Playwright MCP leaves
    "rouh-test-data-",
    "rouh-objects-check-",
    # The same two under the name they had before 22 September 2026, for
    # anything still on disk from before the rename (RENAME.md).
    "jarvis-test-data-",
    "jarvis-objects-check-",
    "context-editing-",
    "tree-check-",
    "one-dev-",
    "yt-",                        # what the YouTube tool unpacks into
)

#: Folders that are not leftovers themselves but hold one per session, so it is
#: their children that are swept and never the folder itself.
#:
#: ``pytest-of-<user>`` is the one that matters and the one that taught this.
#: pytest makes it once and then a numbered folder inside it for every session,
#: keeping the last three and deleting the rest - except that a session killed
#: part way never deletes anything, so they pile up. On 22 September 2026 it
#: held 2.9 GB in sessions up to three days old while its own modification time
#: was eleven minutes old, because a new session had just made a folder inside
#: it. Swept by its own age it would never go at all; swept by its children's
#: it empties correctly and the folder itself is left for pytest to keep using.
SCRATCH_CONTAINERS = (
    "pytest-of-",
)


# Module functions rather than methods, because two very different callers ask
# the same question and neither should answer it its own way: the sweep in
# ``reaper.py``, which deletes what it finds, and Rouh's orb, which only draws it
# (`rouh/machine_load.py`). A rule written twice is a rule that drifts, and
# the number on the screen has to be the number the sweep acts on or the screen
# is lying.


def leftover_folders(root: Path) -> list[Path]:
    """Every folder under ``root`` this repository's own tooling left behind.

    A container's children rather than the container, so that a folder whose
    own modification time is refreshed by every new session is still emptied of
    the sessions nobody wants.
    """
    found: list[Path] = []
    try:
        here = sorted(root.iterdir())
    except OSError:
        return found
    for path in here:
        if not path.is_dir():
            continue
        if path.name.startswith(SCRATCH_PREFIXES):
            found.append(path)
        elif path.name.startswith(SCRATCH_CONTAINERS):
            try:
                found += [child for child in path.iterdir() if child.is_dir()]
            except OSError:
                continue
    return found


def folders_in_use() -> set[Path]:
    """Every folder a live process is standing in or holding a file open in.

    Its working directory and its open files both count: a world whose server
    has a log open inside it is in use even when nothing stands in the folder.
    """
    busy: set[Path] = set()
    for name in _pids():
        try:
            busy.add(Path(os.readlink(f"/proc/{name}/cwd")))
        except OSError:
            pass
        try:
            fds = os.listdir(f"/proc/{name}/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                busy.add(Path(os.readlink(f"/proc/{name}/fd/{fd}")))
            except OSError:
                continue
    return busy


def scratch_report(root: Path, older_than: float, *, busy: set[Path] | None = None) -> dict:
    """What the scratch filesystem is holding, and how much of it has no owner.

    ``bytes`` is the whole filesystem, ``leftover_bytes`` is what our own
    tooling left in it, and ``loose_bytes`` is the part of that which is old
    enough and unheld enough for the sweep to delete. Only the last of those is
    a number to act on; the first two are what it is a share of.
    """
    found: dict = {"path": str(root), "tmpfs": False, "bytes": 0, "total_bytes": 0,
                   "folders": 0, "leftover_bytes": 0, "loose": 0, "loose_bytes": 0,
                   "unreadable": 0}
    if not root.is_dir():
        return found
    try:
        stat = os.statvfs(root)
        found["bytes"] = (stat.f_blocks - stat.f_bfree) * stat.f_frsize
        found["total_bytes"] = stat.f_blocks * stat.f_frsize
        found["tmpfs"] = _is_tmpfs(root)
    except OSError:
        pass
    held = folders_in_use() if busy is None else busy
    now = time.time()
    for folder in leftover_folders(root):
        found["folders"] += 1
        if not readable(folder):
            # Somebody else's, and not to be reported as empty. The sweep hands
            # these to `asuser.py sweep-scratch`, which is that somebody.
            found["unreadable"] += 1
            continue
        size = folder_bytes(folder)
        found["leftover_bytes"] += size
        try:
            stale = now - folder.stat().st_mtime >= older_than
        except OSError:
            continue
        if stale and not any(where == folder or folder in where.parents for where in held):
            found["loose"] += 1
            found["loose_bytes"] += size
    return found


def _is_tmpfs(path: Path) -> bool:
    """Whether a folder is on a filesystem that lives in memory.

    It is the difference between a leftover folder costing disk, which is
    nothing on a machine with 395 GB of it, and costing memory, which is what
    made this file necessary.
    """
    try:
        target = os.path.realpath(path)
        with open("/proc/self/mounts") as fh:
            for line in fh:
                fields = line.split()
                if len(fields) > 2 and fields[1] == target:
                    return fields[2] == "tmpfs"
    except OSError:
        pass
    return False


def folder_bytes(folder: Path) -> int:
    """How much a folder holds, following nothing and counting each file once."""
    total = 0
    for here, _, files in os.walk(folder, followlinks=False):
        for name in files:
            try:
                total += os.lstat(os.path.join(here, name)).st_size
            except OSError:
                continue
    return total


def readable(folder: Path) -> bool:
    """Whether this user can look inside a folder at all.

    The program runs as ``one`` and a leftover world belongs to the run's own
    user, mode 0700, so the answer on the server is no - and a walk of it
    returns zero bytes rather than an error. Zero is the dangerous answer: it
    reads as "nothing there" on a screen and as "nothing freed" in a sweep. So
    it is asked directly and reported as its own number.
    """
    try:
        os.listdir(folder)
        return True
    except OSError:
        return False
