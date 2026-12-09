"""The copies runs make beside their checkouts, cleared once their run has ended.

A run often clones something next to its own checkout, in the runs folder: the person's
workspace (`<run>-workspace`, because the shared one is on other runs' branches), a second
checkout of Rouh's code (`<run>-code`), a landing rehearsal (`<run>-land`), an app (`<run>-site`).
The program removes a run's own checkout when it ends, and never knew about these. On 5 December
2026 there were 232 of them, 162 GB, the workspace clones 2.5 GB each, and the machine's disk ran
out with 147 KB left: Rouh stopped answering and Petar's messages were never sent.

So every tidy pass (`Runs.tidy_sweep`) looks at each folder in the runs folder named
`<8 hex>-<anything>` whose run is known to have ended, or is not known at all, and which nothing
has touched for a day (six hours while the disk is low, one hour while it is critical). A git repository is removed only after
whatever it holds that its own remote does not - commits on no remote branch, changes not
committed, files not tracked - is kept, as a bundle, a patch and an archive, in the program's data
directory (`leftovers/`), which nothing removes. A repository with no remote, one whose git cannot
be read, and anything that is not a git repository are left where they are.

Since 9 December 2026 (Petar: side folders "left after a run ends with everything on main" go too) a
folder whose run has ended and which holds nothing its remote's main lacks - no change, no new file, every
commit's change or title already on main - goes after half an hour (`LANDED_IDLE_S`), not a day: there is
nothing in it to keep. Anything else still waits the day and is kept before it goes, as above.
"""
from __future__ import annotations

import contextlib
import logging
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Iterable

log = logging.getLogger("one.leftovers")

NAME = re.compile(r"^([0-9a-f]{8})-[A-Za-z0-9._-]+$")
#: Untouched this long, a folder of an ended run is cleared.
IDLE_S = 24 * 3600
#: Untouched this long, a folder of an ended run whose work is all on its remote's main is cleared.
LANDED_IDLE_S = 30 * 60
#: The same while the disk is low.
IDLE_LOW_S = 6 * 3600
#: The same while the disk is critical: at zero Rouh stops answering.
IDLE_CRITICAL_S = 3600
#: The disk is low below this share free, and critical below the second.
LOW_SHARE = 0.15
CRITICAL_SHARE = 0.05
#: At most this many folders a pass, so one pass is never long.
PER_PASS = 12
GIT_TIMEOUT = 300


def _git(folder: Path, *args: str, timeout: float = GIT_TIMEOUT) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, timeout=timeout,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def free_share(path: Path) -> float:
    """The share of the writable space that is free, 1.0 when it cannot be read."""
    try:
        st = os.statvfs(path)
    except OSError:
        return 1.0
    free = st.f_bavail * st.f_frsize
    used = (st.f_blocks - st.f_bfree) * st.f_frsize
    return free / (used + free) if used + free > 0 else 1.0


def last_touched(folder: Path) -> float:
    """The newest change in the folder's top two levels, its git index and HEAD included."""
    newest = 0.0
    try:
        newest = folder.lstat().st_mtime
        for one in os.scandir(folder):
            newest = max(newest, one.stat(follow_symlinks=False).st_mtime)
            if one.is_dir(follow_symlinks=False) and one.name != ".git":
                for two in os.scandir(one.path):
                    newest = max(newest, two.stat(follow_symlinks=False).st_mtime)
        for name in ("index", "HEAD", "logs/HEAD"):
            got = folder / ".git" / name
            if got.exists():
                newest = max(newest, got.stat().st_mtime)
    except OSError:
        return time.time()
    return newest


def candidates(root: Path, checkouts: set[str], open_: set[str], *, idle_s: float,
               skip: set[str] = frozenset(), now: float | None = None) -> Iterable[Path]:
    """The folders of ended runs, untouched for `idle_s`, that are git repositories.

    `checkouts` are the runs' own checkouts by folder name, `open_` the ids of runs not ended,
    and `skip` the folders an earlier pass left, with its reason, so they do not fill every pass."""
    now = time.time() if now is None else now
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return
    for name in names:
        m = NAME.match(name)
        folder = root / name
        if not m or not folder.is_dir() or folder.is_symlink():
            continue
        owner = m.group(1)
        if owner in open_ or name in checkouts or name in skip:
            # A run's own checkout is the program's to remove, and an open run's copies are its own.
            continue
        if not (folder / ".git").is_dir():
            continue
        if now - last_touched(folder) < idle_s:
            continue
        yield folder


def all_on_main(folder: Path) -> bool:
    """Whether a clone holds nothing its remote's main lacks: nothing changed or new in it (ignored files
    aside, which are scratch), and every commit on no remote branch already on main, by its change (as
    ``land.sh`` compares) or by its title (a landing that replayed it changed it: task 195's test). Its remote
    is fetched first. False whenever it cannot be told."""
    try:
        status = _git(folder, "status", "--porcelain")
        if status.returncode or status.stdout.strip():
            return False
        main = ""
        for name in ("main", "master"):
            # Short: a remote that cannot be reached leaves the last copy of main, and the day's wait.
            with contextlib.suppress(subprocess.TimeoutExpired):
                _git(folder, "fetch", "-q", "origin", f"+refs/heads/{name}:refs/remotes/origin/{name}",
                     timeout=30)
            if _git(folder, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{name}").returncode == 0:
                main = f"origin/{name}"
                break
        if not main:
            return False
        mine = _git(folder, "rev-list", "--branches", "HEAD", "--not", "--remotes")
        if mine.returncode:
            return False
        commits = [c for c in mine.stdout.decode().split() if c]
        if not commits:
            return True
        if len(commits) > 200:
            return False
        titles = _git(folder, "log", "--format=%s", "-n", "20000", main)
        on_main = set(titles.stdout.decode("utf-8", "replace").splitlines()) if not titles.returncode else set()
        for c in commits:
            cherry = _git(folder, "cherry", main, c, f"{c}~1")
            if cherry.returncode == 0 and cherry.stdout.decode().strip().startswith("-"):
                continue
            title = _git(folder, "log", "-1", "--format=%s", c)
            if title.returncode == 0 and title.stdout.decode("utf-8", "replace").strip() in on_main:
                continue
            return False
        return True
    except Exception:  # noqa: BLE001 - not knowing is never nothing to lose
        return False


def keep_and_remove(folder: Path, keep_dir: Path) -> dict:
    """Keep what the clone holds that its remote does not, then remove it. Never raises."""
    name = folder.name
    out: dict = {"name": name, "removed": False}
    try:
        remotes = _git(folder, "remote")
        if remotes.returncode or not remotes.stdout.strip():
            out["left"] = "no remote" if not remotes.returncode else "git could not read it"
            return out
        status = _git(folder, "status", "--porcelain")
        unpushed = _git(folder, "rev-list", "--count", "--branches", "--not", "--remotes")
        if status.returncode or unpushed.returncode:
            out["left"] = "git could not read it"
            return out
        keep_dir.mkdir(parents=True, exist_ok=True)
        base = keep_dir / name
        if int(unpushed.stdout.strip() or 0):
            got = _git(folder, "bundle", "create", str(base) + ".bundle", "--branches", "--not",
                       "--remotes")
            if got.returncode:
                out["left"] = "its commits could not be kept"
                return out
            out["commits"] = int(unpushed.stdout.strip())
        if status.stdout.strip():
            diff = _git(folder, "diff", "HEAD", "--binary")
            if diff.returncode:
                out["left"] = "its changes could not be kept"
                return out
            if diff.stdout:
                Path(str(base) + ".uncommitted.patch").write_bytes(diff.stdout)
            loose = _git(folder, "ls-files", "--others", "--exclude-standard", "-z")
            files = [f.decode() for f in loose.stdout.split(b"\0") if f]
            if files:
                tar = subprocess.run(["tar", "-czf", str(base) + ".untracked.tgz", "-C", str(folder),
                                      "--", *files], capture_output=True, timeout=GIT_TIMEOUT)
                if tar.returncode:
                    out["left"] = "its new files could not be kept"
                    return out
            out["changes"] = True
        size = _size(folder)
        shutil.rmtree(folder)
        out.update(removed=True, bytes=size)
    except Exception as exc:  # noqa: BLE001 - one folder never stops the pass
        out["left"] = f"{type(exc).__name__}: {exc}"[:200]
    return out


def _size(folder: Path) -> int:
    try:
        got = subprocess.run(["du", "-sxb", str(folder)], capture_output=True, text=True, timeout=120)
        return int(got.stdout.split()[0])
    except Exception:  # noqa: BLE001
        return 0


def sweep(root: Path, keep_dir: Path, checkouts: set[str], open_: set[str],
          skip: set[str] | None = None) -> dict:
    """One pass: at most PER_PASS folders. What was removed, what was kept, what was left and why.

    A folder left is added to `skip`, which the caller keeps from pass to pass."""
    skip = set() if skip is None else skip
    if not root.is_dir() or not os.access(root, os.W_OK):
        return {"skipped": "the runs folder is not this program's to change"}
    share = free_share(root)
    low = share < LOW_SHARE
    idle_s = IDLE_CRITICAL_S if share < CRITICAL_SHARE else IDLE_LOW_S if low else IDLE_S
    done: dict = {"removed": 0, "bytes": 0, "kept": [], "left": {}, "low": low}
    now = time.time()
    n = 0
    for folder in candidates(root, checkouts, open_, skip=skip, idle_s=min(idle_s, LANDED_IDLE_S), now=now):
        if n >= PER_PASS:
            break
        if now - last_touched(folder) < idle_s and not all_on_main(folder):
            # Not a day yet, and something in it is not on main: it waits the day, and is kept before it goes.
            continue
        n += 1
        got = keep_and_remove(folder, keep_dir)
        if got.get("removed"):
            done["removed"] += 1
            done["bytes"] += got.get("bytes", 0)
            if got.get("commits") or got.get("changes"):
                done["kept"].append(got["name"])
        else:
            done["left"][got["name"]] = got.get("left", "")
            skip.add(got["name"])
    if done["removed"]:
        log.warning("cleared %d copies beside ended runs, %.1f GB%s", done["removed"],
                    done["bytes"] / 1024 ** 3,
                    f"; their unsaved work kept in {keep_dir}: {', '.join(done['kept'])}"
                    if done["kept"] else "")
    return done
