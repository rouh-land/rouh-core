"""A chat's own checkout of the live workspace: made, brought up to main, landed, and taken away.

Part of `one/claude_chat.py`: `Checkout`, which a free chat run as a job works in and a live chat gets when
it first writes (`one/claude_live_landing.py`), what its session is told when its work collides with main,
and the words a checkout that could not be made is refused with. The read-only view every live chat starts
in is `one/claude_chat_view.py`.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
from pathlib import Path
from typing import Any

from . import rules

#: The chats' own log, whichever of their files a line is written from.
log = logging.getLogger("one.claude_chat")

#: What a chat is told when its own copy of the workspace cannot be made because the disk is full.
DISK_FULL = ("the machine's disk is full. This chat's own copy of the workspace could not be made (No space left "
             "on device): free some space on the machine Rouh runs on, then send the message again")


def checkout_full(words: str) -> bool:
    """Whether a checkout failed because the disk (or its inodes, or a quota) ran out."""
    low = words.lower()
    return any(s in low for s in ("no space left on device", "disk quota exceeded", "enospc"))


def checkout_failed(words: str) -> str:
    """A failed checkout in words a person can read: git's first line of complaint, without the noise."""
    words = re.sub(r"^could not make the run's checkout:\s*", "", words.strip())
    lines = [ln.strip() for ln in words.splitlines() if ln.strip()]
    first = next((ln for ln in lines if ln.startswith("fatal:")), lines[0] if lines else "no reason was given")
    first = re.sub(r"^(fatal|error):\s*", "", first)
    return "this chat's own copy of the workspace could not be made: " + first[:240]


#: How many times one answer's work goes back to its session to be merged before the person is told it waits.
MERGES = 2


def clashed(got) -> bool:
    """Whether a landing did not go through because the work collides with main, which its session can merge."""
    return isinstance(got, dict) and got.get("landed") is False and bool(got.get("clash")) \
        and not got.get("needs_person")


class Checkout:
    """An administrator's free chat's own checkout of the live workspace, as a run's is (Petar, 3 December
    2026: "the free chat doesn't have access to everything. is it in another workspace?").

    Until then a chat "in the workspace" worked in the worker's shared copy, ``settings.workspace``, which
    was on another run's branch and eleven days behind main, so a step made that day was not there, and
    nothing it changed reached the live workspace. Now it is a worktree of its own, made the way a run's
    is (`Documents.make_checkout`), at ``<runs>/<job>`` so its Claude Code session is found there turn
    after turn; brought up to main before every turn (`sync`); and landed after every turn through
    ``land.sh`` (`land`), which moves the live workspace Rouh serves.

    A landing that collides with what reached main meanwhile goes back to the chat's own session, which wrote
    the work and knows what it is for: it is told (`merge_words`), merges in this checkout, and the landing is
    tried again, in the same turn (`one/claude_live.py` `Pool._land`). Until 21 December 2026 it was asked of
    Rouh's merge pass, which runs where the landing does, the core, which has no Claude Code: every collision
    of a chat came back "not on this machine", its session was never told, and a page the person had been told
    was restored stayed off the live workspace for five hours."""

    def __init__(self, settings, docs, job: str, title: str = "") -> None:
        self.s, self.docs, self.job = settings, docs, job
        self.title = title or "Free Chat"
        self.path = Path(settings.runs_dir) / job
        self.base = ""
        #: The checkout's head and main's when a landing last did not go through, and what it said: the same
        #: two again are not handed to ``land.sh`` again (a turn that settles first and lands after, `sync`).
        self.refused: tuple[str, str, dict] | None = None
        #: What the session is told when what it holds could not be brought up to main (`sync`), or "".
        self.unmerged = ""

    #: The checkout's own commit its last landing took, so only what came after it can be unsaved (`tidy`,
    #: `unlanded`): kept beside the checkout, in its ``.one`` folder, since a landing that merged a file changes
    #: its patch, and a program started again since would otherwise take landed work for unlanded.
    @property
    def landed_head(self) -> str:
        with contextlib.suppress(OSError):
            return (self.path / ".one" / "landed-head").read_text(encoding="utf-8").strip()
        return ""

    @landed_head.setter
    def landed_head(self, sha: str) -> None:
        with contextlib.suppress(OSError):
            folder = self.path / ".one"
            folder.mkdir(exist_ok=True)
            (folder / "landed-head").write_text(sha, encoding="utf-8")

    def _target(self) -> str:
        sp = self.s.space("assistant")
        return sp.target if sp.target not in ("", "auto") else "main"

    async def _git(self, *args: str, timeout: float = 120) -> tuple[int, str]:
        proc = await asyncio.create_subprocess_exec(
            "git", *args, cwd=str(self.path), stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            return 124, "git took too long"
        return int(proc.returncode or 0), out.decode("utf-8", "replace").strip()

    async def ready(self) -> Path:
        """The checkout, made if it is not there yet, and brought up to main.

        A checkout that cannot be made is tried once more after a moment (a lock another run held, a
        fetch cut short), and then refused in plain words: on 5 December 2026 the machine's disk filled for
        a few minutes, every new Claude Code chat's checkout failed half-written, and the person was told
        only "something went wrong inside the program" (`one/protocol.py`, which says that of any error it
        does not know). The words now say what went wrong, the full disk first of all."""
        if not (self.path / ".git").exists():
            from .documents import DocumentsError

            try:
                got = await self.docs.make_checkout(self.job, "free chat", "assistant")
            except DocumentsError as exc:
                if checkout_full(str(exc)):
                    log.warning("free chat %s: its checkout could not be made, the disk is full: %s",
                                self.job, str(exc)[:300])
                    raise rules.Refused(DISK_FULL) from None
                log.warning("free chat %s: its checkout could not be made, trying once more: %s",
                            self.job, str(exc)[:300])
                await asyncio.sleep(2)
                try:
                    got = await self.docs.make_checkout(self.job, "free chat", "assistant")
                except DocumentsError as again:
                    log.warning("free chat %s: its checkout could not be made again: %s", self.job,
                                str(again)[:300])
                    raise rules.Refused(DISK_FULL if checkout_full(str(again))
                                        else checkout_failed(str(again))) from None
            self.path = Path(got["cwd"])
            self.base = str(got.get("base_sha") or "")
            if self.base:
                return self.path
        await self.sync()
        return self.path

    async def sync(self) -> None:
        """Main as it is now, under whatever this chat has not landed yet: a replay, never a merge, and
        nothing lost. A replay that collides is put back as it was, and said in the log."""
        target = self._target()
        code, said = await self._git("fetch", "-q", "origin", target)
        if code:
            log.warning("free chat %s: main could not be fetched: %s", self.job, said[:200])
        gitdir = (await self._git("rev-parse", "--absolute-git-dir"))[1]
        if any(os.path.isdir(os.path.join(gitdir, n)) for n in ("rebase-merge", "rebase-apply")):
            await self._git("rebase", "--abort")
        code, said = await self._git("rebase", "-q", "--autostash", f"origin/{target}")
        if code:
            await self._git("rebase", "--abort")
            # What an earlier answer left unlanded collides with what reached main since (another chat or a
            # job changed the same task). A landing settles some of it by itself (notes, a clash merged before);
            # what is left is the session's to merge, told to it with this message (`unmerged`).
            log.warning("free chat %s collides with main (%s); landing it first", self.job, said[:300])
            got = await self.land("", commits_only=True)
            log.info("free chat %s: its unlanded work settled before the turn: %s", self.job,
                     {k: got.get(k) for k in ("landed", "sha", "reason") if k in got})
            await self._git("fetch", "-q", "origin", target)
            code, said = await self._git("rebase", "-q", "--autostash", f"origin/{target}")
            if code:
                await self._git("rebase", "--abort")
                log.warning("free chat %s could not be brought up to main: %s", self.job, said[:300])
        self.unmerged = await self.merge_words(before=True) if code else ""
        self.base = (await self._git("rev-parse", f"origin/{target}"))[1]

    async def half_merged(self) -> bool:
        """Whether a replay is half done here, or a file still holds both sides: never committed or landed."""
        gitdir = (await self._git("rev-parse", "--absolute-git-dir"))[1]
        if any(os.path.exists(os.path.join(gitdir, n)) for n in ("rebase-merge", "rebase-apply", "MERGE_HEAD")):
            return True
        return bool((await self._git("ls-files", "-u"))[1].strip())

    async def marked(self) -> list[str]:
        """The files whose committed text still opens a conflict that main's does not: a merge not finished."""
        _, said = await self._git("diff", "--name-only", "-G", "^<<<<<<< ", f"origin/{self._target()}...HEAD")
        return [f for f in said.splitlines() if f.strip()]

    async def unlanded(self) -> list[str]:
        """The commits here that main does not have: by patch, and none a landing took already."""
        target = self._target()
        code, said = await self._git("cherry", f"origin/{target}", "HEAD", *([self.landed_head] if self.landed_head
                                                                               else []))
        return [] if code else [line[2:].strip() for line in said.splitlines() if line.startswith("+ ")]

    async def clashing(self) -> tuple[list[str], list[str]]:
        """The files that collide with main as it is now, and what landed there in them (newest first)."""
        there = f"origin/{self._target()}"
        await self._git("fetch", "-q", "origin", self._target())
        _, said = await self._git("merge-tree", "--write-tree", "--name-only", "--no-messages", there, "HEAD")
        files = [f for f in said.splitlines()[1:] if f.strip()]
        base = (await self._git("merge-base", there, "HEAD"))[1]
        code, log_ = await self._git("log", "--format=%h %s", "-6", f"{base}..{there}", "--", *files) if files else (1, "")
        return files, [] if code else [line for line in log_.splitlines() if line.strip()]

    async def merge_words(self, *, before: bool = False) -> str:
        """What the chat's session is told so it merges its own work: what collided, with what, and what to do.
        ``before`` is said with the person's next message, for work an earlier answer left."""
        there = f"origin/{self._target()}"
        marked = [] if before else await self.marked()
        if marked:
            return (f"[Rouh's software, not the person] Your merge in {self.path} still holds conflict markers, so it "
                    "was not landed, in:\n" + "\n".join(f"- {f}" for f in marked[:20]) + "\n\nWrite what both sides "
                    "meant in their place and commit it. Never push. Then say one short sentence for the person.")
        files, landed = await self.clashing()
        some = "\n".join(f"- {f}" for f in files[:20]) or "- (git names none; the rebase will)"
        if len(files) > 20:
            some += f"\n- and {len(files) - 20} more"
        since = "\n".join(f"- {line[:200]}" for line in landed) or "- (see the log)"
        return (
            "[Rouh's software, not the person] " +
            ("What an earlier answer of yours committed" if before else "What you just committed") +
            f" in {self.path} is NOT on the live workspace: something else landed on main first and changed the "
            f"same files, so the person cannot see your change yet.\n\nThese files collide:\n{some}\n\n"
            f"This landed in them meanwhile:\n{since}\n\n"
            + ("Settle this first, then answer the message. " if before else "") +
            f"In that folder run `git fetch origin && git rebase --autostash {there}`. Where it stops, keep what both sides meant to do, not "
            "one side's text; a file a script builds is built again from the merged sources, never merged by hand; "
            "a commit main already holds in substance is skipped (`git rebase --skip`). `git add` each file and "
            "`git rebase --continue` until it is finished, then check that no conflict marker is left and that both "
            "changes are really there. Never push: it is landed again by itself as soon as you finish. "
            + ("Say in one short sentence that the earlier change had not gone live and is merged now."
               if before else
               "Then say one short sentence for the person: what you merged it with. Do not repeat your answer, do "
               "not say it is live, and offer no replies."))

    async def land(self, words: str, *, commits_only: bool = False, merged: bool = False) -> dict[str, Any]:
        """What the turn changed, committed with the person's words as its title and landed through
        ``land.sh``, which moves the live workspace: its answer as a run's landing gives it. With
        ``commits_only`` what is not committed is left as it is: work of a turn that never ended. ``merged`` is
        said of a landing after its session merged a clash: one that left a conflict marker is not landed."""
        if await self.half_merged():
            return {"landed": False, "clash": True, "reason": "the merge with what landed first is half done"}
        code, changed = await self._git("status", "--porcelain")
        if code == 0 and changed.strip() and not commits_only:
            first = " ".join(words.split())[:72] or "an answer"
            await self._git("add", "-A")
            await self._git("commit", "-q", "-m", f"{self.title}: {first}\n\nWhat the answer to this message "
                            f"changed, in {self.title.lower()} {self.job}.")
        if merged and await self.marked():
            return {"landed": False, "clash": True, "reason": "its merge still holds conflict markers"}
        target = self._target()
        code, ahead = await self._git("rev-list", "--count", f"origin/{target}..HEAD")
        if code or ahead.strip() in ("", "0"):
            return {}
        both = ((await self._git("rev-parse", "HEAD"))[1], (await self._git("rev-parse", f"origin/{target}"))[1])
        if self.refused is not None and self.refused[:2] == both:
            return dict(self.refused[2])
        try:
            got = await self.docs.land(str(self.path), run_id=self.job, space="assistant", target=target,
                                       title=self.title, base=self.base, commits_only=commits_only)
        except Exception as exc:  # noqa: BLE001 - said in the chat, never lost: it stays in the checkout
            log.exception("free chat %s could not be landed", self.job)
            got = {"landed": False, "reason": f"the landing could not run: {exc}"}
        # Only a collision is not asked again of the same two commits; a landing that failed for another reason
        # (Rouh starting again, a full disk) may well go through the next time.
        if clashed(got) and not got.get("files"):
            # What the person is told is not live yet, by name (`rouh/freechat.py` `landed_words`).
            got["files"] = (await self.clashing())[0]
        self.refused = (both[0], both[1], dict(got)) if clashed(got) else None
        if isinstance(got, dict) and got.get("landed_head"):
            self.landed_head = str(got["landed_head"])
        return got

    async def tidy(self) -> bool:
        """The checkout taken away once everything in it is on main: True when it is gone.

        Petar, 9 December 2026: "once the chat completes work and merges the changes, the cloned work tree is not
        deleted". Each held a whole copy of the workspace (1.5 GB); 43 of them were 61 GB on 7 December. Removed
        only when its files are as committed (nothing changed, nothing new) and no commit of it is missing from
        main (`Documents.status`, the test a run's own checkout is removed by); the next message that writes makes
        a fresh one from main. Anything else keeps it, and the next turn lands it again."""
        if not (self.path / ".git").exists():
            return True
        try:
            got = await self.docs.status(str(self.path), space="assistant", target=self._target(),
                                         landed_head=self.landed_head or None)
        except Exception as exc:  # noqa: BLE001 - not knowing is never nothing to lose
            log.warning("chat checkout %s: whether it holds anything unsaved could not be read: %s", self.job, exc)
            return False
        if not got.get("ok") or got.get("dirty") or got.get("unsaved") != 0:
            return False
        branch = (await self._git("rev-parse", "--abbrev-ref", "HEAD"))[1].strip()
        try:
            gone = await self.docs.remove(str(self.path), branch if branch and branch != "HEAD" else None,
                                          space="assistant")
        except Exception as exc:  # noqa: BLE001 - kept, tried again after the next turn or by the sweep
            log.warning("chat checkout %s could not be removed: %s", self.job, exc)
            return False
        if gone.get("removed"):
            log.info("chat checkout %s removed: everything in it is on main", self.job)
            self.base, self.refused, self.unmerged = "", None, ""
            return True
        return False
