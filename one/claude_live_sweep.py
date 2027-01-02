"""The chats' checkouts whose work is all on main, removed: one pass of the program's tidy sweep.

Part of `one/claude_live.py`: `sweep_chat_checkouts`, which `Runs.tidy_sweep` calls, what it leaves alone,
and the folders some process is working in now.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
import time
from pathlib import Path
from typing import Any

from .claude_chat_checkout import Checkout

#: The live chats' own log, whichever of their files a line is written from.
log = logging.getLogger("one.claude_live")

#: A chat's own checkout in the runs folder: a live chat's (``cc-``) or a free chat's (``free-``).
CHAT_FOLDER = re.compile(r"^(?:cc|free)-[A-Za-z0-9_.-]{1,78}$")
#: A chat checkout touched more recently than this is left to its chat.
SWEEP_IDLE_S = 10 * 60
#: At most this many removed in one pass, so a pass is never long.
SWEEP_PER_PASS = 20


def _busy_folders(root: Path) -> set[str]:
    """The folders in the runs folder some process is working in now (its working directory), by name."""
    out: set[str] = set()
    prefix = str(root.resolve()) + os.sep
    with contextlib.suppress(OSError):
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            with contextlib.suppress(OSError):
                cwd = os.readlink(f"/proc/{pid}/cwd")
                if cwd.startswith(prefix):
                    out.add(cwd[len(prefix):].split(os.sep, 1)[0])
    return out


#: A chat checkout with commits main may lack, untouched this long, gives up its files and keeps its branch. A
#: week, a day until 21 December 2026: its work is landed again by itself meanwhile (`Pool.held`), and a message
#: in the chat can land it only while the checkout is there.
FILES_ONLY_IDLE_S = 7 * 24 * 3600


async def _files_only(settings, docs, folder: Path, now: float) -> bool:
    """A week-old chat checkout with nothing uncommitted, whose commits main does not hold by patch (a landing
    that merged them changes the patch): the folder goes and its branch stays, so every commit is still in the
    workspace's repository and nothing is lost. True when it was removed."""
    from . import leftovers

    if now - await asyncio.to_thread(leftovers.last_touched, folder) < FILES_ONLY_IDLE_S:
        return False
    try:
        got = await docs.status(str(folder), space="assistant")
        if not got.get("ok") or got.get("dirty") or not got.get("exists"):
            return False
        proc = await asyncio.create_subprocess_exec("git", "-C", str(folder), "status", "--porcelain", "--ignored",
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        out, _ = await proc.communicate()
        # Ignored files are scratch, but a branch keeps none of them: only a folder with none at all goes this way.
        if proc.returncode or any(not line.startswith("!! .one/") for line in out.decode().splitlines()):
            return False
        gone = await docs.remove(str(folder), None, space="assistant")
    except Exception as exc:  # noqa: BLE001 - kept, looked at again on the next pass
        log.warning("chat checkout %s could not be cleared: %s", folder.name, exc)
        return False
    if gone.get("removed"):
        log.info("chat checkout %s removed; its branch keeps its commits", folder.name)
        return True
    return False


async def sweep_chat_checkouts(settings, docs, in_use: set[str] = frozenset()) -> dict[str, Any]:
    """Every chat checkout whose work is all on main, removed: the clean-up the chats never had.

    Petar, 9 December 2026: a chat's copy of the workspace stayed after its work was merged, 43 of them 61 GB on
    7 December. A chat now removes its own after each landing (`Checkout.tidy`); this pass, from the program's tidy
    sweep (`Runs.tidy_sweep`), removes the ones left before that and any whose landing went through later. The
    test is task 195's: no process working in it, untouched for `SWEEP_IDLE_S`, nothing changed or new in it, and
    no commit of it missing from main (`Documents.status`). One with anything unsaved is never touched."""
    from . import leftovers

    root = Path(settings.runs_dir)
    done: dict[str, Any] = {"removed": [], "bytes": 0, "kept": {}}
    if docs is None or not root.is_dir():
        return done
    busy = await asyncio.to_thread(_busy_folders, root)
    now = time.time()
    for entry in sorted(os.listdir(root)):
        if len(done["removed"]) >= SWEEP_PER_PASS:
            break
        folder = root / entry
        if not CHAT_FOLDER.match(entry) or entry in in_use or folder.is_symlink() or not (folder / ".git").is_file():
            continue
        if entry in busy:
            done["kept"][entry] = "a process works in it"
            continue
        if now - await asyncio.to_thread(leftovers.last_touched, folder) < SWEEP_IDLE_S:
            done["kept"][entry] = "touched lately"
            continue
        size = await asyncio.to_thread(leftovers._size, folder)
        if await Checkout(settings, docs, entry, "Chat on Claude Code").tidy():
            done["removed"].append(entry)
            done["bytes"] += size
        elif await _files_only(settings, docs, folder, now):
            # Its commits stay on their branch in the workspace's repository; only the copy of the files goes.
            done["removed"].append(entry)
            done["bytes"] += size
            done["kept"][entry] = "its branch, with commits main may lack"
        else:
            done["kept"][entry] = "holds work not on main"
    repo = settings.space("assistant").repo
    if repo and done["removed"]:
        proc = await asyncio.create_subprocess_exec("git", "-C", repo, "worktree", "prune",
                                                    stdout=asyncio.subprocess.DEVNULL,
                                                    stderr=asyncio.subprocess.DEVNULL)
        await proc.wait()
    if done["removed"]:
        log.warning("removed %d chat checkouts with nothing unsaved in them, %.1f GB: %s", len(done["removed"]),
                    done["bytes"] / 1024 ** 3, ", ".join(done["removed"]))
    return done
