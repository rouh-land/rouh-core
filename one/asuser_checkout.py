"""What a run's checkout holds: its own work, what never reached main, and where it starts from.

The ``status`` command of ``asuser.py`` is here, with what it and the landing both read: the files a
run left uncommitted (never the program's own, a tool's scratch, or a link out of the checkout), the
commits the target does not hold yet, the folder the work is really in, and the branch a run starts
from.
"""
from __future__ import annotations

import os
import subprocess

from .asuser_git import _git, _inside, _out


#: The files the program writes into a run's checkout. They are never part of
#: the run's work and never reach the repository.
#: ``.secrets`` is where a box handed to a run is put (``sealed.py``): never committed, whatever
#: the run does, and shredded when it ends.
OWN_FILES = (".one", ".secrets")

#: What a tool leaves in a run's checkout that is never the run's work, at any depth: the test
#: world's venv (`./e2e.sh` links another run's ``.venv-e2e`` in, and a link is not matched by a
#: ``.venv-*/`` in .gitignore), a browser's snapshots, a package manager's and Python's caches.
#: Never counted as work left behind and never committed by a landing. On 10 December 2026 runs
#: 90c1bcab and d82018c8 had landed and gone live, and each still ended "unfinished" and sent
#: the person "Needs you" for nothing but a ``.venv-e2e`` link.
SCRATCH = ("**/.venv-*", "**/.playwright-mcp", "**/node_modules", "**/__pycache__",
           "**/.pytest_cache", "**/*.pyc", "**/.design")


def _not_ours() -> list[str]:
    """The pathspecs that leave the program's own files and every tool's scratch out."""
    return ([f":(exclude){name}" for name in OWN_FILES]
            + [f":(exclude,glob){pattern}{tail}" for pattern in SCRATCH for tail in ("", "/**")])


def _porcelain_paths(porcelain: str) -> list[str]:
    """The paths of a ``git status --porcelain`` (v1), the new name of a rename."""
    paths = []
    for line in porcelain.splitlines():
        if len(line) < 4:
            continue
        path = line[3:].split(" -> ")[-1]
        if path.startswith('"') and path.endswith('"'):
            try:
                path = path[1:-1].encode("latin-1").decode("unicode_escape").encode(
                    "latin-1").decode("utf-8")
            except (UnicodeError, ValueError):
                path = path[1:-1]
        paths.append(path)
    return paths


def _links_away(path: str, porcelain: str) -> list[str]:
    """New symbolic links in the checkout that lead out of it: a tool's borrowing, never work.

    A run's own work never needs a link to another folder on this machine, and a borrowed one
    (another run's venv, a shared cache) means nothing anywhere else.
    """
    root = os.path.realpath(path)
    away = []
    for line, name in zip([x for x in porcelain.splitlines() if len(x) >= 4],
                          _porcelain_paths(porcelain)):
        if not line.startswith("??"):
            continue
        full = os.path.join(path, name.rstrip("/"))
        if os.path.islink(full) and not _inside(os.path.realpath(full), root):
            away.append(name.rstrip("/"))
    return away


def left_files(path: str) -> tuple[int, list[str]]:
    """What in a checkout is the run's own work never committed, as ``(rc, paths)``.

    The program's own files, every tool's scratch (``SCRATCH``) and links out of the checkout
    are left out, so what is left is what a person would call work.
    """
    rc, porcelain, _ = _git("status", "--porcelain", "--", ".", *_not_ours(), cwd=path)
    if rc != 0:
        return rc, []
    away = set(_links_away(path, porcelain))
    return rc, [p for p in _porcelain_paths(porcelain) if p.rstrip("/") not in away]


#: A repository with one of these branches follows its own path to main: a
#: run's work goes up on a branch of its own, for a pull request into it, and
#: never straight to main (D42, the person's rule of 15 September).
DEVELOPMENT = ("develop", "development")


def _default_branch(repo: str) -> str:
    """The branch the remote calls its own; main when it does not say."""
    rc, out, _ = _git("symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", cwd=repo)
    name = out.strip()
    return name.split("/", 1)[1] if rc == 0 and "/" in name else "main"


def _where_from(repo: str) -> tuple[str, str]:
    """The branch a run starts from, and how its work is saved: "main" or "branch"."""
    for name in DEVELOPMENT:
        rc, _, _ = _git("rev-parse", "--verify", "-q", f"refs/remotes/origin/{name}", cwd=repo)
        if rc == 0:
            return name, "branch"
    return _default_branch(repo), "main"


def status(args) -> int:
    """Whether a run's checkout holds anything not yet on the remote's main.

    ``dirty`` is changed files never committed, the program's own .one folder
    left out; ``unsaved`` is commits whose change is not on origin/main.

    Since the move into the containers a run's commits reach main through the
    protected core, which pushes from somewhere else and often replays them
    under new ids, so this checkout's origin/main is neither brought up to
    date nor holds the run's own commit ids. On 31 October 2026 that made
    every run that had landed and deployed end "unfinished: it left 1 commit
    that never reached main" (1d79af90, 2d6c494e, f2f3d5ad, 9cac1ec6,
    f18345b8). So the target is fetched first, and a commit counts as unsaved
    only when no commit on the target carries the same patch, which is how
    land.sh itself decides what is already landed (git cherry).

    Since 3 November 2026 it reads the landing's own record first
    (``--landed-head``, the run's commit the last landing took), and only a
    run with no record is compared by patch; see ``_unsaved``.

    A fetch that fails leaves the last copy of the target to compare with, as
    before, and a count that cannot be made is ``None``, never 0: not knowing
    is never nothing to lose.
    """
    if not os.path.isdir(args.path):
        return _out({"ok": True, "exists": False})
    args.path = _work_folder(args.path, args.repo)
    if not args.path:
        # The folder is there and holds no checkout, nor is there another of the run's: no git
        # work is kept in it, which is an answer. Read as "could not be read", it kept a run open
        # for good.
        return _out({"ok": True, "exists": False})
    rc, left = left_files(args.path)
    branches = [args.target] + ([args.also] if args.also else [])
    for name in branches:
        # Bring the remote's copy up to date; on failure the last one stands.
        try:
            _git("fetch", "-q", "origin", f"+refs/heads/{name}:refs/remotes/origin/{name}",
                 cwd=args.path, timeout=60.0)
        except (OSError, subprocess.SubprocessError):
            pass
    against = f"origin/{args.target}"
    if args.also:
        # A run whose work goes up on its own branch: once pushed, that is where it is saved.
        pushed, _, _ = _git("rev-parse", "--verify", "-q", f"refs/remotes/origin/{args.also}",
                            cwd=args.path)
        if pushed == 0:
            against = f"origin/{args.also}"
    unsaved = _unsaved(args.path, against, getattr(args, "landed_head", "") or "")
    # The checkout's commit and the tip it was compared with: what a landing that was cut
    # off is reported against when its work turns out to be there (`runs._after_cut_off`).
    _, head, _ = _git("rev-parse", "HEAD", cwd=args.path)
    _, tip, _ = _git("rev-parse", "--verify", "-q", against, cwd=args.path)
    return _out({"ok": rc == 0 and unsaved is not None, "exists": True,
                 "dirty": bool(left), "unsaved": unsaved,
                 # Which files, for the words said about them (`views.work_left`).
                 "left_files": left[:20], "left_count": len(left),
                 "head": head.strip(), "target_sha": tip.strip()})


def _work_folder(path: str, repo: str) -> str:
    """Where a run's work is: its own checkout, or the one it made beside it. "" when neither is there.

    Run 5e75b4bc, 22 December 2026: carried on in a folder that was no checkout any more, it made
    ``<its folder>-code`` itself and landed from there twice, and both times its landing was asked of
    the empty folder and answered "its branch shares no history with main". Only a worktree of the
    run's own repository counts, and only one named after the run's folder: ``<folder>-code``, the
    name its brief gives, or else the single one there is.
    """
    if os.path.lexists(os.path.join(path, ".git")) or not repo:
        return path
    rc, listed, _ = _git("worktree", "list", "--porcelain", cwd=repo)
    beside = [line[len("worktree "):] for line in listed.splitlines()
              if line.startswith("worktree ")] if rc == 0 else []
    start = os.path.realpath(path) + "-"
    beside = [one for one in beside if os.path.realpath(one).startswith(start) and os.path.isdir(one)]
    named = [one for one in beside if os.path.realpath(one) == start + "code"]
    return named[0] if named else beside[0] if len(beside) == 1 else ""


def _unsaved(path: str, against: str, landed_head: str) -> int | None:
    """How many of the checkout's commits are not on ``against``; None when it cannot be told.

    Read from the landing's own record first: ``landed_head`` is the run's
    commit the last landing took (`_with_head`), so only what was committed
    after it can be left, whatever ids or shape the replay gave the rest. A
    run with no such record (one that never landed, or one from before 3
    November 2026) is compared by patch, as before.

    Either way a commit still counted is then looked at once more: when the
    target holds every file it touched byte for byte as the commit left it,
    its change is there. That is exactly run 5979a8ce, whose commit added a
    file Rouh had already saved to main and so landed one file smaller, with
    another patch (docs/landing-architecture.md). It can only ever say a
    commit is saved when the target really has what it wrote.
    """
    if landed_head and _git("merge-base", "--is-ancestor", landed_head, "HEAD",
                            cwd=path)[0] == 0:
        rc, listed, _ = _git("rev-list", f"{landed_head}..HEAD", cwd=path)
    else:
        rc, listed, _ = _git("rev-list", "--right-only", "--cherry-pick",
                             f"{against}...HEAD", cwd=path)
    if rc != 0:
        return None
    commits = [line.strip() for line in listed.splitlines() if line.strip()]
    if commits:
        # Those whose patch the target has are there too (a run that ran ./land.sh itself).
        rc, patched, _ = _git("rev-list", "--right-only", "--cherry-pick",
                              f"{against}...HEAD", cwd=path)
        if rc == 0:
            still = {line.strip() for line in patched.splitlines() if line.strip()}
            commits = [c for c in commits if c in still]
    return sum(1 for c in commits if not _on_target(path, c, against))


def _on_target(path: str, commit: str, against: str) -> bool:
    """Whether ``against`` holds every file ``commit`` touched exactly as it left them."""
    rc, files, _ = _git("diff-tree", "--no-commit-id", "--name-only", "-r", "-m",
                        "--first-parent", commit, cwd=path)
    names = sorted({line.strip() for line in files.splitlines() if line.strip()})
    if rc != 0 or not names:
        return False
    rc, _, _ = _git("diff", "--quiet", commit, against, "--", *names, cwd=path)
    return rc == 0
