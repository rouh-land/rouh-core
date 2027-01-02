"""The one read-only checkout of the workspace's main that every live chat reads from until it writes.

Part of `one/claude_chat.py`: `ReadingView`, and how its files are kept from being written
(`set_writable`). A chat that writes gets a checkout of its own (`one/claude_chat_checkout.py`).
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from pathlib import Path

from . import rules
from .claude_chat_checkout import DISK_FULL, checkout_failed, checkout_full

#: The chats' own log, whichever of their files a line is written from.
log = logging.getLogger("one.claude_chat")

#: The shared view's folder name in the runs folder: never a run's (`leftovers.NAME`) nor a chat's (``cc-``).
READING_NAME = "workspace-reading"


class ReadingView:
    """One read-only checkout of the workspace's main, shared by every Claude Code chat that has not written.

    Petar, 9 December 2026: chats that only read "copy a new worktree even if that is not needed". Until then
    every chat on Claude Code got its own whole checkout (`Checkout`, 1.5 GB) at its first message. Now a chat
    starts here, in ``<runs>/workspace-reading``, and gets its own checkout only when it first needs to write
    (``rouh-checkout``, `claude_live.Pool.checkout_for`).

    It is detached at main, brought up to main before each message (`ready`), and its files and folders have no
    write permission, so a chat that tries to change it is refused at once rather than changing what every
    other chat reads. Only its ``.one`` folder (the MCP servers a session is given) stays writable. Updating it
    gives write back to its folders alone (git replaces a file by removing it), so files that did not change keep
    their times and git's cached view of them."""

    def __init__(self, settings) -> None:
        self.s = settings
        self.path = Path(settings.runs_dir) / READING_NAME
        self._lock = asyncio.Lock()

    def _target(self) -> str:
        sp = self.s.space("assistant")
        return sp.target if sp.target not in ("", "auto") else "main"

    def _own_folder(self) -> None:
        """The view's ``.one`` folder, the one place in it that stays writable: where a session's MCP servers are
        written (`Documents.seed_trust`), ignored by git as a run's is (`Documents._hide_own_files`)."""
        own = self.path / ".one"
        own.mkdir(exist_ok=True)
        ignore = own / ".gitignore"
        if not ignore.exists():
            ignore.write_text("*\n")

    async def _git(self, *args: str, cwd: str | None = None, timeout: float = 300) -> tuple[int, str]:
        proc = await asyncio.create_subprocess_exec(
            "git", *args, cwd=cwd or str(self.path), stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            return 124, "git took too long"
        return int(proc.returncode or 0), out.decode("utf-8", "replace").strip()

    async def ready(self) -> Path:
        """The view, made if it is not there, at main as it is now."""
        async with self._lock:
            repo = self.s.space("assistant").repo
            if not repo:
                raise rules.Refused("there is no workspace repository to read here")
            target = self._target()
            if not (self.path / ".git").exists():
                await self._git("fetch", "-q", "origin", target, cwd=repo)
                if self.path.exists():
                    await asyncio.to_thread(set_writable, self.path, True)
                    await asyncio.to_thread(_rmtree, self.path)
                await self._git("worktree", "prune", cwd=repo)
                code, said = await self._git("worktree", "add", "-q", "--detach", str(self.path),
                                             f"origin/{target}", cwd=repo, timeout=900)
                if code:
                    with contextlib.suppress(Exception):
                        await self._git("worktree", "remove", "--force", str(self.path), cwd=repo)
                    raise rules.Refused(DISK_FULL if checkout_full(said) else checkout_failed(said))
                await asyncio.to_thread(self._own_folder)
                await asyncio.to_thread(set_writable, self.path, False)
                await self._git("update-index", "-q", "--refresh")
                return self.path
            code, said = await self._git("fetch", "-q", "origin", target)
            if code:
                log.warning("the chats' reading view: main could not be fetched: %s", said[:200])
            head = (await self._git("rev-parse", "HEAD"))[1]
            main = (await self._git("rev-parse", f"origin/{target}"))[1]
            # Untracked files, ignored ones included: nothing may be added to it either.
            changed = (await self._git("status", "--porcelain", "--ignored", "--", ".", ":(exclude).one"))[1]
            if head == main and not changed.strip() and (self.path / ".one").is_dir():
                return self.path
            if changed.strip():
                log.warning("the chats' reading view had changes in it; put back to main: %s", changed[:300])
            await asyncio.to_thread(set_writable, self.path, True, dirs_only=True)
            try:
                code, said = await self._git("checkout", "-q", "--force", "--detach", f"origin/{target}")
                if not code:
                    await self._git("clean", "-q", "-f", "-d", "-x", "-e", "/.one")
                await asyncio.to_thread(self._own_folder)
            finally:
                await asyncio.to_thread(set_writable, self.path, False)
            if code:
                log.warning("the chats' reading view could not be brought up to main: %s", said[:300])
            await self._git("update-index", "-q", "--refresh")
            return self.path


def _rmtree(path: Path) -> None:
    import shutil

    shutil.rmtree(path, ignore_errors=True)


def set_writable(root: Path, on: bool, *, dirs_only: bool = False) -> None:
    """Write permission given to (``on``) or taken from everything under ``root`` but its ``.one`` folder and
    ``.git``. Symbolic links are never followed: a link may lead out of the view (``node_modules``). Taking it
    away changes only what still has it, so an unchanged file keeps its times."""
    strip = ~0o222

    def one(path: str, is_dir: bool) -> None:
        try:
            st = os.lstat(path)
        except OSError:
            return
        if (st.st_mode & 0o170000) == 0o120000:
            return
        mode = st.st_mode & 0o7777
        new = (mode | 0o200) if on else (mode & strip)
        if on and dirs_only and not is_dir:
            return
        if new != mode:
            with contextlib.suppress(OSError):
                os.chmod(path, new)

    one(str(root), True)
    for here, dirs, files in os.walk(root):
        if here == str(root):
            dirs[:] = [d for d in dirs if d not in (".one", ".git")]
            files = [f for f in files if f != ".git"]
        for d in dirs:
            one(os.path.join(here, d), True)
        for f in files:
            one(os.path.join(here, f), False)
