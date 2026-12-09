"""The worker's half of the nightly clean-up: run folders of finished work, and caches nobody used.

The owner, 9 December 2026, after the machine's old drive filled up (card 3006): leftovers of finished
work are cleared by limits, every night, and what went is written into What Rouh did. Rouh's core runs
the clean-up (`rouh/disk_cleanup.py`) and asks this program for the worker's part over its socket
(`disk_cleanup`), because the worker's home is a volume the core never mounts.

- **Run folders whose work has landed, three days on.** A folder in the runs folder named after a
  run (``<8 hex>``, or ``<8 hex>-<anything>`` beside it) goes once its run is no longer open, nothing
  has touched it for three days (`RUN_DAYS`), and everything in it is on its remote's main
  (`leftovers.all_on_main`: nothing changed, no new file, every commit already there). A run still
  going, a folder whose work has not landed, and anything that is not a git repository are never
  touched. The program already takes a landed run's own checkout away as the run ends (`Runs._tidy`);
  this is the backstop for what that missed: runs it no longer knows, a checkout settled later.
- **Caches unused for two weeks.** Each entry of a tool's cache (``.cache/<tool>/<entry>``, ``.npm/<entry>``)
  and each downloaded model or test database under ``.local/share`` (`SHARE_CACHES`) goes when no file
  in it was read or written for fourteen days (`CACHE_DAYS`). Read means the file's access time, which
  the disk keeps (relatime); a disk that does not keep it (noatime) cannot say what is unused, so then
  no cache is cleared, and the answer says why. A directory's own access time is never counted:
  looking at a folder, this pass included, is not using it.
- **Never touched**: Claude Code's and Codex's own folders (``.claude``, ``.claude.json``, ``.codex``),
  where every job's record and the memory notes are, and the programs themselves (Claude Code's
  versions, the GitHub setup) under ``.local/share``.

Only the standard library and `leftovers`, in the program's own process.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import stat
import time
from pathlib import Path

from . import leftovers

log = logging.getLogger("one.disk_cleanup")

DAY = 86400
#: A run folder whose work has landed goes this many days after anything last touched it.
RUN_DAYS = 3
#: A cache entry nobody read or wrote for this many days goes.
CACHE_DAYS = 14
RUN_NAME = re.compile(r"^([0-9a-f]{8})(-[A-Za-z0-9._-]+)?$")
#: Under ``.local/share``, only these are caches or downloads made again when needed (by prefix).
SHARE_CACHES = ("ollama", "rouh-e2e", "pnpm", "huggingface")
#: Never cleared, wherever they are: Claude Code's and Codex's own, and the GitHub setup.
NEVER = ("claude", ".claude", "codex", ".codex", "rouh-github")
#: At most this many run folders a night, so one night's pass is never long (each asks git).
RUN_FOLDERS_PER_NIGHT = 40


def _newest_use(path: Path, stop_after: float) -> float:
    """The newest read or write of any file under `path` (its own access and change times; a
    directory's access time is not use). Stops early once one is newer than `stop_after`."""
    try:
        st = path.lstat()
    except OSError:
        return time.time()
    if not stat.S_ISDIR(st.st_mode):
        return max(st.st_atime, st.st_mtime)
    newest = st.st_mtime
    todo = [str(path)]
    while todo:
        here = todo.pop()
        try:
            entries = list(os.scandir(here))
        except OSError:
            return time.time()      # cannot be read whole: never taken for unused
        for e in entries:
            try:
                s = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if stat.S_ISDIR(s.st_mode):
                newest = max(newest, s.st_mtime)
                todo.append(e.path)
            else:
                newest = max(newest, s.st_atime, s.st_mtime)
            if newest > stop_after:
                return newest
    return newest


def last_worked(folder: Path) -> float:
    """When anybody last worked in a checkout: the newest change in its top two levels and its git HEAD and
    HEAD's log (a commit, a checkout), but not the rest of ``.git``: the landed check's own fetch and
    ``git status`` write there every night (`leftovers.last_touched` counts it, so a folder looked at
    nightly would never be idle)."""
    try:
        newest = folder.lstat().st_mtime
        for one in os.scandir(folder):
            if one.name == ".git":
                continue
            newest = max(newest, one.stat(follow_symlinks=False).st_mtime)
            if one.is_dir(follow_symlinks=False):
                for two in os.scandir(one.path):
                    newest = max(newest, two.stat(follow_symlinks=False).st_mtime)
        for name in ("HEAD", "logs/HEAD"):
            got = folder / ".git" / name
            if got.exists():
                newest = max(newest, got.stat().st_mtime)
    except OSError:
        return time.time()
    return newest


def _size(path: Path) -> int:
    try:
        st = path.lstat()
    except OSError:
        return 0
    if not stat.S_ISDIR(st.st_mode):
        return st.st_size
    total = 0
    for root, dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def atime_kept(path: Path) -> bool:
    """Whether the disk under `path` keeps files' access times (not mounted noatime)."""
    best, opts = "", ""
    try:
        real = os.path.realpath(path)
        with open("/proc/self/mounts", encoding="utf-8") as fh:
            for line in fh:
                bits = line.split()
                if len(bits) < 4:
                    continue
                point = bits[1].replace("\\040", " ")
                if (real == point or real.startswith(point.rstrip("/") + "/")) and len(point) >= len(best):
                    best, opts = point, bits[3]
    except OSError:
        return True     # no /proc (a Mac's own process): the disk keeps them unless told otherwise
    return "noatime" not in opts.split(",")


def cache_entries(home: Path) -> list[Path]:
    """Every entry the cache rule looks at, never one of `NEVER`."""
    out: list[Path] = []

    def never(name: str) -> bool:
        return any(name == n or name.startswith(n) for n in NEVER)

    cache = home / ".cache"
    if cache.is_dir() and not cache.is_symlink():
        for tool in sorted(cache.iterdir()):
            if never(tool.name) or tool.is_symlink():
                continue
            if tool.is_dir():
                out += [e for e in sorted(tool.iterdir()) if not never(e.name)]
            else:
                out.append(tool)
    npm = home / ".npm"
    if npm.is_dir() and not npm.is_symlink():
        out += sorted(npm.iterdir())
    share = home / ".local" / "share"
    if share.is_dir() and not share.is_symlink():
        out += [e for e in sorted(share.iterdir())
                if e.name.startswith(SHARE_CACHES) and not never(e.name) and not e.is_symlink()]
    return out


def caches(home: Path, *, now: float, dry: bool) -> dict:
    """Cache entries no file of which was used for CACHE_DAYS, removed unless `dry`."""
    done: dict = {"removed": [], "bytes": 0, "left": {}}
    if not home.is_dir() or not os.access(home, os.W_OK):
        done["skipped"] = "the worker's home is not this program's to change"
        return done
    if not atime_kept(home):
        done["skipped"] = "the disk does not keep when a file was last read (noatime), so what is unused cannot be told"
        return done
    cut = now - CACHE_DAYS * DAY
    for entry in cache_entries(home):
        if _newest_use(entry, cut) > cut:
            continue
        size = _size(entry)
        rel = str(entry.relative_to(home))
        if not dry:
            try:
                _remove(entry)
            except OSError as exc:
                done["left"][rel] = f"{type(exc).__name__}: {exc}"[:200]
                continue
        done["removed"].append({"path": rel, "bytes": size, "what": "cache"})
        done["bytes"] += size
    return done


def run_folders(runs_dir: Path, open_: set[str], ended: dict[str, float], *, now: float, dry: bool) -> dict:
    """Folders of runs that are not open, untouched RUN_DAYS, whose work is all on main.

    `open_` are the 8-character ids of runs not ended; `ended` when each known run ended (epoch)."""
    done: dict = {"removed": [], "bytes": 0, "left": {}, "names": []}
    if not runs_dir.is_dir() or not os.access(runs_dir, os.W_OK):
        done["skipped"] = "the runs folder is not this program's to change"
        return done
    cut = now - RUN_DAYS * DAY
    looked = 0
    for folder in sorted(runs_dir.iterdir()):
        m = RUN_NAME.match(folder.name)
        if not m or folder.is_symlink() or not folder.is_dir():
            continue
        run = m.group(1)
        if run in open_:
            continue                                    # a run still going: never
        if ended.get(run, 0) > cut:
            continue                                    # ended less than three days ago
        if not (folder / ".git").is_dir():
            continue                                    # not a git repository: cannot tell it landed
        if last_worked(folder) > cut:
            continue
        if looked >= RUN_FOLDERS_PER_NIGHT:
            break
        looked += 1
        if not leftovers.all_on_main(folder):
            continue                                    # its work has not landed: kept
        size = _size(folder)
        if not dry:
            try:
                _remove(folder)
            except OSError as exc:
                done["left"][folder.name] = f"{type(exc).__name__}: {exc}"[:200]
                continue
        done["removed"].append({"path": f"runs/{folder.name}", "bytes": size, "what": "run folder"})
        done["names"].append(folder.name)
        done["bytes"] += size
    return done


def sweep(home: Path, runs_dir: Path, open_: set[str], ended: dict[str, float], *, dry: bool = False,
          now: float | None = None) -> dict:
    """The worker's part of one night's clean-up. Never raises: a part that fails says so."""
    now = time.time() if now is None else now
    out: dict = {"dry": dry, "removed": [], "bytes": 0, "left": {}, "skipped": {}, "run_names": []}
    for name, part in (("run_folders", lambda: run_folders(runs_dir, open_, ended, now=now, dry=dry)),
                       ("caches", lambda: caches(home, now=now, dry=dry))):
        try:
            got = part()
        except Exception as exc:  # noqa: BLE001 - one part never stops the other
            log.exception("the nightly clean-up's %s failed", name)
            out["skipped"][name] = f"{type(exc).__name__}: {exc}"[:200]
            continue
        out["removed"] += got["removed"]
        out["bytes"] += got["bytes"]
        out["left"].update(got["left"])
        out["run_names"] += got.get("names", [])
        if got.get("skipped"):
            out["skipped"][name] = got["skipped"]
    if out["removed"] and not dry:
        log.warning("nightly clean-up: removed %d run folders and caches, %.1f GB", len(out["removed"]),
                    out["bytes"] / 1024 ** 3)
    return out
