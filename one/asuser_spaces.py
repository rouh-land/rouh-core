"""The repositories runs work in: cloned, looked at, linked, and the workspace's copy kept up to main.

The ``clone``, ``inspect``, ``link``, ``follow`` and ``land-kept`` commands of ``asuser.py``. Commits
made straight on the copy's own main are put on a branch of their own, and landed from there.
"""
from __future__ import annotations

import argparse
import contextlib
import os
import shutil
import time

from .asuser_checkout import _where_from
from .asuser_git import _git, _inside, _out
from .asuser_landing import _land_sh


def clone(args) -> int:
    """Make a space: one clone of a repository, directly inside the spaces folder."""
    real, root = os.path.realpath(args.path), os.path.realpath(args.root)
    if os.path.dirname(real) != root:
        return _out({"ok": False, "reason": f"{args.path} is not directly inside {args.root}"})
    if os.path.exists(real):
        return _out({"ok": False, "reason": f"there is already a space called {os.path.basename(real)}"})
    os.makedirs(root, exist_ok=True)
    rc, _, err = _git("clone", "-q", args.url, real, timeout=1800)
    if rc != 0:
        shutil.rmtree(real, ignore_errors=True)
        return _out({"ok": False, "reason": err.strip()[:400] or "git clone failed"})
    target, flow = _where_from(real)
    return _out({"ok": True, "path": real, "target": target, "flow": flow})


def inspect(args) -> int:
    """What a path on this server is, as the run's user sees it."""
    path = args.path
    bare = (os.path.isfile(os.path.join(path, "HEAD")) and os.path.isdir(os.path.join(path, "objects"))
            and not os.path.exists(os.path.join(path, ".git")))
    return _out({"ok": True, "exists": os.path.exists(path), "dir": os.path.isdir(path),
                 "bare": bare, "git": os.path.exists(os.path.join(path, ".git"))})


def link(args) -> int:
    """Make a space of a folder already on this server: a link to it in the spaces folder.

    Runs in it work in the folder itself, so it is never a folder the
    program keeps for itself, and never the whole machine.
    """
    real, root = os.path.realpath(args.path), os.path.realpath(args.root)
    here = os.path.join(root, args.name)
    if real == "/" or _inside(real, root) or _inside(real, os.path.realpath(args.runs)):
        return _out({"ok": False, "reason": f"{real} cannot be a space"})
    if os.path.dirname(here) != root or os.path.lexists(here):
        return _out({"ok": False, "reason": f"there is already a space called {args.name}"})
    made = False
    if args.create and not os.path.exists(real):
        # A new project: its folder, and any folder above it, is made (D44).
        try:
            os.makedirs(real)
            made = True
        except OSError as exc:
            return _out({"ok": False,
                         "reason": f"could not make the folder {real} on the server: {exc.strerror}"})
    if not os.path.isdir(real):
        return _out({"ok": False, "reason": f"{args.path} is not a folder on the server"})
    os.makedirs(root, exist_ok=True)
    os.symlink(real, here)
    return _out({"ok": True, "path": real, "name": args.name, "made": made})


def follow(args) -> int:
    """Bring a copy of the workspace up to main, and do nothing else.

    The server's own copy is the one everything on the server reads (stage 4).
    Only a fast-forward is ever made, so nothing in that copy is merged away.

    It takes `sync.lock` in the git directory before it touches anything, so
    two of these can never run at once. That lock was shared with the
    workspace's own `bin/sync`, which fetched and pushed the same checkout on a
    30-second timer until the separate workspace was retired on 22 September
    2026; the script is gone and this is the only thing that takes the lock
    now, which is why a name that says "sync" is kept rather than invented
    again: a copy of this program from before that day is still held off by it.
    """
    repo = args.repo
    code, gitdir, err = _git("rev-parse", "--absolute-git-dir", cwd=repo)
    if code:
        return _out({"ok": False, "reason": err.strip() or "not a git repository"})
    gitdir = gitdir.strip()
    code, branch, _ = _git("symbolic-ref", "--short", "-q", "HEAD", cwd=repo)
    if code == 0 and branch.strip() and branch.strip() != args.target:
        # A run that switched the shared copy onto its own branch and left it there: from 20 November
        # to 3 December 2026 the copy sat on run 7f5ada42's branch, nothing followed main, and what
        # read it (Free Chat, Rouh's read-only shell) saw a workspace eleven days old. The branch keeps
        # that run's commits whatever happens here, so with nothing uncommitted the copy goes back to
        # main, where it belongs; anything uncommitted and it is left as it is, and says so.
        code, dirty, _ = _git("status", "--porcelain", "--untracked-files=no", cwd=repo)
        if code or dirty.strip():
            return _out({"ok": False, "reason": f"the copy is on {branch.strip()}, not {args.target}, "
                                                "with changes nobody committed"})
        code, _, err = _git("switch", "-q", args.target, cwd=repo)
        if code:
            return _out({"ok": False, "reason": f"the copy is on {branch.strip()}, not {args.target}, "
                                                f"and could not go back: {err.strip()[:200]}"})
        code, branch = 0, args.target
    if code or branch.strip() != args.target:
        return _out({"ok": False, "reason": f"the copy is not on {args.target}"})
    lock = os.path.join(gitdir, "sync.lock")
    try:
        os.mkdir(lock)
    except FileExistsError:
        with contextlib.suppress(OSError):
            if time.time() - os.stat(lock).st_mtime > 300:  # left by a follow that was killed
                os.rmdir(lock)
        try:
            os.mkdir(lock)
        except OSError:
            return _out({"ok": True, "skipped": "another follow is running"})
    try:
        for busy in ("index.lock", "MERGE_HEAD", "rebase-merge", "rebase-apply"):
            if os.path.exists(os.path.join(gitdir, busy)):
                return _out({"ok": True, "skipped": f"git is busy ({busy})"})
        code, _, err = _git("fetch", "-q", "origin", args.target, cwd=repo)
        if code:
            return _out({"ok": False, "reason": err.strip()[:300]})
        kept = None
        code, ahead, _ = _git("rev-list", "--count", f"origin/{args.target}..HEAD", cwd=repo)
        if code == 0 and int(ahead.strip() or 0):
            kept, why = _keep_aside(repo, args.target)
            if not kept:
                return _out({"ok": False, "reason": why})
        else:
            code, _, err = _git("merge", "--ff-only", "-q", f"origin/{args.target}", cwd=repo)
            if code:
                return _out({"ok": False, "reason": err.strip()[:300]})
        code, sha, _ = _git("rev-parse", "HEAD", cwd=repo)
        return _out({"ok": True, "sha": sha.strip(), **({"kept": kept} if kept else {})})
    finally:
        with contextlib.suppress(OSError):
            os.rmdir(lock)


def _keep_aside(repo: str, target: str) -> tuple[dict | None, str]:
    """Commits made straight on the copy's own main: put them on a branch, and follow main.

    Nothing may commit there, but on 27 October 2026 run e9df64d0, working
    in Rouh's code, wrote step 139-06 into this copy and committed it on its
    main three times. Main moved on, a fast-forward was no longer possible,
    and the copy stopped following for eleven hours, saying so to the
    person every half hour. So the commits are kept on a branch of their
    own, ``kept/<target>-<when>-<commit>``, which is never deleted here, and
    main is moved onto the remote's with ``reset --keep``, which carries
    every uncommitted change and leaves every untracked file where it is,
    and refuses rather than overwrite one. The branch is then landed like
    any other work (``land_kept``). Returns what was kept, or why not.
    """
    _, head, _ = _git("rev-parse", "HEAD", cwd=repo)
    head = head.strip()
    _, there, _ = _git("for-each-ref", "--format=%(refname:short)", "--points-at", head,
                       "refs/heads/kept/", cwd=repo)
    branch = there.split()[0] if there.split() else \
        f"kept/{target}-{time.strftime('%Y-%m-%d-%H%M')}-{head[:8]}"
    if not there.split():
        code, _, err = _git("branch", branch, head, cwd=repo)
        if code:
            return None, f"could not keep its own commits on a branch: {err.strip()[:200]}"
    _, log, _ = _git("log", "--format=%h %s", f"origin/{target}..{head}", cwd=repo)
    commits = [line for line in log.splitlines() if line.strip()]
    code, _, err = _git("reset", "-q", "--keep", f"origin/{target}", cwd=repo)
    if code:
        return None, (f"its own {len(commits)} commit(s) are kept on {branch}, but it could not "
                      f"move onto {target} without touching a file changed there: "
                      f"{err.strip()[:200]}")
    return {"branch": branch, "sha": head, "commits": commits}, ""


def land_kept(args) -> int:
    """Land a branch ``_keep_aside`` made, through land.sh, from a checkout of its own.

    There is no run behind these commits to hand a clash back to, so a
    collision goes straight to Rouh's merge pass (``--merge``). The branch
    stays whatever happens; the checkout goes once the work is on main.
    """
    repo, branch = args.repo, args.branch
    code, sha, _ = _git("rev-parse", "--verify", "-q", f"refs/heads/{branch}", cwd=repo)
    if code:
        return _out({"ok": False, "landed": False, "reason": f"there is no branch {branch}"})
    path = os.path.join(args.runs, f"kept-{sha.strip()[:8]}")
    if not os.path.isdir(path):
        code, _, err = _git("worktree", "add", "-q", path, branch, cwd=repo)
        if code:
            return _out({"ok": False, "landed": False,
                         "reason": f"could not check {branch} out: {err.strip()[:200]}"})
    _, base, _ = _git("merge-base", branch, f"origin/{args.target}", cwd=repo)
    got = _land_sh(argparse.Namespace(
        target=args.target, run=f"kept-{sha.strip()[:8]}", base=base.strip(),
        title=f"Commits made straight on the server's copy of {args.target}",
        land_dir=args.land_dir, leave_uncommitted=True, claude=args.claude, merge=True), path)
    got["branch"] = branch
    if got.get("landed"):
        _git("worktree", "remove", "--force", path, cwd=repo)
    return _out(got)
