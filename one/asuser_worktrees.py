"""A run's own checkout: made on its own branch, and taken away again.

The ``worktree-add`` and ``worktree-remove`` commands of ``asuser.py``. One checkout is filled at a
time, one that was cut off half way is cleared and made again, and a folder that was there before is
moved aside and put back inside it.
"""
from __future__ import annotations

import contextlib
import fcntl
import os
import shutil
import sys
import tempfile
from pathlib import Path

from .asuser_checkout import _where_from
from .asuser_git import _git, _git_in_time, _inside, _out


@contextlib.contextmanager
def _repo_lock(repo: str, name: str = "one-checkouts.lock"):
    """One change at a time to a repository's shared records.

    A new checkout writes its branch's upstream into the repository's own
    config, and removing one deletes it again. On 15 September two runs
    started at the same moment collided on .git/config.lock, and the second
    could not start. The lock goes when the process ends, however it ends.
    """
    code, gitdir, _ = _git("rev-parse", "--absolute-git-dir", cwd=repo)
    if code:
        yield
        return
    with open(os.path.join(gitdir.strip(), name), "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def _said(err: str, limit: int = 500) -> str:
    """What git said, short enough to carry, with its last lines kept: git says the cause (``fatal: ... No
    space left on device``) after a list of every file it could not write, and cutting the front only lost
    it (5 December 2026)."""
    err = err.strip()
    if len(err) <= limit:
        return err
    lines = err.splitlines()
    tail = [ln for ln in lines if ln.startswith("fatal:")][-1:] or lines[-1:]
    keep = limit - len(tail[0]) - 5
    return (err[:max(keep, 0)] + "\n...\n" + tail[0])[:limit + 40]


def worktree_add(args) -> int:
    if not _inside(args.path, args.runs):
        return _out({"ok": False, "reason": f"{args.path} is not inside {args.runs}"})
    if args.fetch:
        rc, _, err = _git_in_time("fetch", "-q", "origin", cwd=args.repo)
        if rc != 0:
            # Not fatal, a fetch that took too long included: the base may still be there from the last fetch.
            sys.stderr.write(f"fetch failed: {err.strip()}\n")
    if args.base == "auto":
        target, flow = _where_from(args.repo)
        base = f"origin/{target}"
    else:
        target, flow, base = args.base.split("/", 1)[-1], "main", args.base
    with _repo_lock(args.repo, "one-filling.lock"):
        # One checkout is filled at a time: two at once share the disk and each takes twice as long.
        _clear_half_made(args)
        # A folder already there that is no checkout: what the program kept for a run whose checkout was
        # taken away, such as a picture sent with the message that carries it on. Git makes no checkout
        # over it, so it steps aside and comes back inside the checkout.
        aside = _step_aside(args.path, args.runs)
        why = _new_checkout(args, base)
        if aside:
            _bring_back(aside, args.path)
    if why:
        return _out({"ok": False, "reason": why})
    rc, sha, _ = _git("rev-parse", "HEAD", cwd=args.path)
    return _out({"ok": True, "path": args.path, "branch": args.branch, "base_sha": sha.strip(),
                 "target": target, "flow": flow})


#: The longest git may take to write a checkout's files, in seconds. A limit against a git that hangs,
#: never one a slow disk reaches: the workspace is 28,000 files and 1.8 GB, 8 seconds on a quiet disk and
#: a minute or two on a busy one. Until 1 January 2027 it was the 120 seconds of every other git command,
#: and runs 9ea23fa9, e7ddb7c0 and 07aab80c were killed there with nearly every file written.
FILL_LIMIT = 900.0

#: In a checkout's own folder of the repository's records while its files are being written. What still
#: has it was cut off half way and never given to anybody.
HALF_MADE = "one-half-made"


def _die_with_parent() -> None:
    """Ask the kernel to end this process with the one that started it (Linux only), so a git whose
    asuser.py was killed does not go on writing a checkout that is being made again."""
    with contextlib.suppress(Exception):
        import ctypes

        ctypes.CDLL(None).prctl(1, 9)  # PR_SET_PDEATHSIG, SIGKILL


def _new_checkout(args, base: str) -> str:
    """Make the checkout and its branch: "" when it is whole, else why not, with nothing left behind.

    In the two steps ``git worktree add`` has itself, so that only the first, a moment long, holds the
    repository's records, and the second is a git of ours that ends when it is told to: killed at its
    limit, ``git worktree add`` left the git it had started for the files writing on by itself."""
    with _repo_lock(args.repo):
        had = _git("rev-parse", "--verify", "-q", f"refs/heads/{args.branch}", cwd=args.repo)[0] == 0
        rc, _, err = _git_in_time("worktree", "add", "-q", "--no-checkout", "-b", args.branch, args.path,
                                  base, cwd=args.repo)
        if rc == 0:
            _half_made_mark(args.path).touch()
    if rc == 0:
        rc, _, err = _git_in_time("reset", "-q", "--hard", "--no-recurse-submodules", cwd=args.path,
                                  timeout=FILL_LIMIT, preexec_fn=_die_with_parent)
        if rc == 0:
            _half_made_mark(args.path).unlink()
            return ""
    elif had or "already exists" in err or "already registered" in err:
        return _said(err)  # the folder or the branch is somebody's: nothing of it is ours to clear
    # A checkout that failed half way (a full disk, 5 December 2026) leaves its new branch, and
    # often its half-written folder: both go, so the next try makes the same checkout again rather
    # than one beside it, and the half-written copy does not hold the disk.
    _take_away(args)
    return _said(err) or "git did not say why"


def _half_made_mark(path: str) -> Path:
    """Where ``HALF_MADE`` is for this checkout, whether or not it is there."""
    rc, gitdir, _ = _git("rev-parse", "--absolute-git-dir", cwd=path)
    return Path(gitdir.strip() if rc == 0 else path) / HALF_MADE


def _clear_half_made(args) -> None:
    """Take away what an earlier try at this same checkout left when it was cut off. Called with the
    filling lock held, so a try still at work is never taken for one that was cut off."""
    if os.path.isfile(os.path.join(args.path, ".git")) and _half_made_mark(args.path).exists():
        _take_away(args)


def _take_away(args) -> None:
    """This checkout and its branch, half made or not registered at all, gone."""
    with _repo_lock(args.repo):
        if os.path.isdir(args.path) and _a_run_folder(args.path, args.runs):
            # Forced twice: one cut off inside ``worktree add`` is still locked.
            _git_in_time("worktree", "remove", "--force", "--force", args.path, cwd=args.repo,
                         timeout=FILL_LIMIT)
            shutil.rmtree(args.path, ignore_errors=True)
        _git("worktree", "prune", cwd=args.repo)
        _git("branch", "-D", args.branch, cwd=args.repo)


def _step_aside(path: str, runs: str) -> str:
    """Move a run's folder that is not a checkout out of the way. Where it went, or ""."""
    if not os.path.isdir(path) or os.path.lexists(os.path.join(path, ".git")) \
            or not _a_run_folder(path, runs):
        return ""
    aside = tempfile.mkdtemp(prefix=f"{os.path.basename(path)}-aside-", dir=os.path.dirname(path))
    os.rmdir(aside)
    os.rename(path, aside)
    return aside


def _bring_back(aside: str, path: str) -> None:
    """Put back what ``_step_aside`` moved: each file the checkout does not have itself."""
    if not os.path.lexists(path):
        os.rename(aside, path)
        return
    for name in os.listdir(aside):
        source, there = os.path.join(aside, name), os.path.join(path, name)
        if not os.path.lexists(there):
            os.rename(source, there)
        elif (os.path.isdir(source) and os.path.isdir(there)
              and not os.path.islink(source) and not os.path.islink(there)):
            _bring_back(source, there)
    shutil.rmtree(aside, ignore_errors=True)


def _a_run_folder(path: str, runs: str) -> bool:
    """Inside the runs folder, and never the runs folder itself or its scratch area."""
    real, root = os.path.realpath(path), os.path.realpath(runs)
    return _inside(real, root) and real not in (root, os.path.join(root, "scratch"))


def worktree_remove(args) -> int:
    if not _a_run_folder(args.path, args.runs):
        return _out({"ok": False, "reason": f"{args.path} is not a run's folder inside {args.runs}"})
    with _repo_lock(args.repo):
        rc, _, err = _git("worktree", "remove", "--force", args.path, cwd=args.repo)
        if rc != 0 and os.path.isdir(args.path):
            shutil.rmtree(args.path, ignore_errors=True)
            _git("worktree", "prune", cwd=args.repo)
        if args.branch:
            _git("branch", "-D", args.branch, cwd=args.repo)
    return _out({"ok": True, "removed": not os.path.exists(args.path)})
