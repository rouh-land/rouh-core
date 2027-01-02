"""Landing a run's work: what is committed first, and the answer of ``land.sh``, which alone pushes to main.

The ``land`` command of ``asuser.py``, with the reading of which commits and files are the run's own,
and the push of a run's branch for a pull request.
"""
from __future__ import annotations

import json
import os
import re
import subprocess

from .asuser_checkout import OWN_FILES, _links_away, _not_ours, _work_folder, left_files
from .asuser_git import _clean_env, _git, _inside, _out


def land(args) -> int:
    """Put a run's commits where they belong, through the one thing that may push.

    What is still this file's: anything the run left uncommitted is committed
    first, so nothing it made is lost; the program's own per-run files are
    refused outright, because they hold the run's hook key; and a repository
    with a development branch has its work pushed on the run's own branch for a
    pull request, which never touches main and so can never collide with it.

    What is not: the replaying and the pushing onto main. That is ``land.sh``
    at the root of this repository, and it is the only thing anywhere allowed
    to push to main (cards 488 and 489). It compares by patch rather than by
    text, so work already on main is reported as landed instead of colliding
    with itself; it takes an exclusive lock, so two runs never land in the same
    moment; it turns rerere on, so a conflict resolved once resolves itself; it
    keeps the work exactly as the run wrote it on a branch of its own before
    anything is resolved; and when it does collide it writes one record and
    hands the run a brief telling it to reconcile the intent rather than the
    text. See ``_land_sh`` below and ``rouh/conflicts.py``.

    With ``--leave-uncommitted``, what the run left uncommitted stays out of
    main and stays in the checkout, which is then kept for a person: Rouh's
    own code, where a change whose tests failed is left uncommitted on purpose.
    """
    path, target = args.path, args.target
    if not _inside(path, args.runs):
        return _out({"ok": False, "landed": False, "reason": f"{path} is not inside {args.runs}"})
    path = _work_folder(path, args.repo)
    if not path:
        return _out({"ok": True, "landed": False,
                     "reason": f"{NO_CHECKOUT}, so nothing of it could be saved to {target}"})
    rc, gitdir, _ = _git("rev-parse", "--absolute-git-dir", cwd=path)
    mid_rebase = rc == 0 and any(
        os.path.isdir(os.path.join(gitdir.strip(), name))
        for name in ("rebase-merge", "rebase-apply"))
    if mid_rebase:
        # Half of a replay somebody is in the middle of. What `git status` calls
        # changes here are conflict markers, and committing those would put
        # `<<<<<<<` on main.
        return _out({"ok": True, "landed": False, "clash": False,
                     "reason": "a replay is half done in its checkout, so nothing was "
                               "committed or pushed. Finish or abort the rebase first"})
    rc, work = left_files(path)
    left = False
    if rc == 0 and work and not args.leave_uncommitted:
        _, porcelain, _ = _git("status", "--porcelain", "--", ".", *_not_ours(), cwd=path)
        # A tool's link out of the checkout is never committed with the work.
        away = [f":(exclude,literal){name}" for name in _links_away(path, porcelain)]
        _git("add", "-A", "--", ".", *_not_ours(), *away, cwd=path)
        rc, _, _ = _git("commit", "-q", "-m", args.leftover_message, cwd=path)
        left = rc == 0
    rc, base, _ = _git("merge-base", "HEAD", f"origin/{target}", cwd=path)
    base = base.strip()
    if rc != 0 or not base:
        return _out({"ok": True, "landed": False, "committed_leftovers": left,
                     "reason": f"its branch shares no history with {target}"})
    rc, count, _ = _git("rev-list", "--count", f"{base}..HEAD", cwd=path)
    commits = int((count or "0").strip() or 0) if rc == 0 else 0
    if commits == 0:
        if not args.push_branch and _own_commits_on_target(path, args.base):
            # Nothing to replay because the run pushed its own commits already,
            # with `./land.sh` inside its turn, which is what a run in Rouh's
            # own code is told to do. That is work on main, not a run that
            # saved nothing, and it used to be answered here as "nothing new"
            # before land.sh was ever asked: every change that landed itself
            # from 20 September 2026 on was put in front of the person as
            # "Not saved", 3de0fe3 and 1bff291 among them. land.sh's `--from`
            # is written for exactly this, and says whether it is live too.
            got = _land_sh(args, path)
            if got.get("landed"):
                got["pushed_itself"] = True
                # What its own commits changed, which land.sh does not say on
                # this path and the card lists, and which Rouh reads as what
                # the run made (`conversations.adopt_made_task`). Only the
                # commits made in this checkout: when its land.sh replayed it
                # over something that landed meanwhile, `base..HEAD` holds
                # that too, and on 30 October 2026 a list like it gave task
                # 163 a chat that was never its own.
                got.setdefault("files", _own_files(path, args.base))
            got["committed_leftovers"] = left
            return _out(_with_head(got, path))
        return _out({"ok": True, "landed": False, "committed_leftovers": left,
                     "reason": "nothing new to land"})
    _, files, _ = _git("diff", "--name-only", f"{base}..HEAD", cwd=path)
    files_list = [line for line in files.splitlines() if line.strip()]
    own = [f for f in files_list if f.split("/", 1)[0] in OWN_FILES]
    if own:
        # The program's own files hold the run's hook key. They never leave.
        return _out({"ok": True, "landed": False, "files": files_list, "commits": commits,
                     "reason": "its commits include the program's own files "
                               f"({', '.join(own[:3])}), so nothing was pushed"})
    if args.push_branch:
        # A repository with a development branch (D42): the work goes up on
        # the run's own branch, for a pull request into it; nothing else moves.
        _, head, _ = _git("rev-parse", "HEAD", cwd=path)
        found, there, _ = _git("rev-parse", "--verify", "-q",
                               f"refs/remotes/origin/{args.push_branch}", cwd=path)
        if found == 0 and there.strip() == head.strip():
            return _out({"ok": True, "landed": False, "committed_leftovers": left,
                         "reason": "nothing new to land"})
        rc, _, err = _git("push", "-q", "origin", f"HEAD:refs/heads/{args.push_branch}", cwd=path)
        if rc != 0:
            return _out({"ok": True, "landed": False, "files": files_list, "commits": commits,
                         "reason": f"the push was refused: {err.strip()[:200]}"})
        return _out({"ok": True, "landed": True, "sha": head.strip(), "files": files_list,
                     "commits": commits, "branch": args.push_branch,
                     "compare": _compare_url(path, target, args.push_branch),
                     "landed_head": head.strip()})
    if args.no_push:
        rc, sha, _ = _git("rev-parse", "HEAD", cwd=path)
        return _out({"ok": True, "landed": False, "reason": "not pushed, as asked",
                     "sha": sha.strip(), "files": files_list, "commits": commits})
    got = _land_sh(args, path)
    got.setdefault("files", files_list)
    got.setdefault("commits", commits)
    got["committed_leftovers"] = left
    return _out(_with_head(got, path))


#: Said when there is no checkout to land from; `runs.technical` reads it (landing again cannot help).
NO_CHECKOUT = "its folder holds no checkout of the repository"


def _with_head(got: dict, path: str) -> dict:
    """A landing's answer with ``landed_head``: the run's own commit it took, when it landed.

    The landing knows exactly which of the run's commits it put on the target,
    and it is the only one that does: ``land.sh`` and the protected core often
    replay them under new ids, and a replay that meets a file the target already
    has makes a smaller commit with a different patch. Until 3 November 2026
    nothing wrote this down, so the run's end guessed by comparing patches, and
    run 5979a8ce, whose task's ``.object.json`` Rouh had saved to main a few
    minutes before the run's commit landed without it, was told to the person
    as "1 commit that never reached main" though every byte of it was there
    (docs/landing-architecture.md). The run is at its prompt while it lands,
    so its HEAD now is what was handed over; whatever it commits after this is
    what is left (``status --landed-head``).
    """
    if got.get("landed"):
        rc, head, _ = _git("rev-parse", "HEAD", cwd=path)
        if rc == 0 and head.strip():
            got["landed_head"] = head.strip()
    return got


#: Where ``land.sh`` is, from here: the root of this repository, which holds
#: both services. A deployment that keeps it somewhere else names it in the
#: environment; nothing on the server does.
LAND_SH = os.environ.get("ONE_LAND_SCRIPT") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "land.sh")

#: What a reflog entry of a commit made in this checkout starts with: one it
#: committed, or one of its own it replayed, picked or reverted. The start,
#: finish and abort of a replay, a reset, a checkout and a pull's fast-forward
#: are left out, because the commit they name is somebody else's.
_MADE_HERE = re.compile(r"^(commit\b|cherry-pick\b|revert\b|"
                        r"[\w -]*rebase[\w -]*\((pick|continue|reword|edit|squash|fixup)\))")


def _own_files(path: str, base: str) -> list[str]:
    """The files the checkout's own commits since ``base`` changed, in the order git names them.

    A commit counts when the checkout's reflog says it was made here and it
    is in ``base..HEAD`` now; a merge is never one, since what it brings in is
    the other side's. With no reflog to read, every commit since ``base``
    counts, which is what this answered before.
    """
    rc, listed, _ = _git("rev-list", "--no-merges", f"{base}..HEAD", cwd=path)
    since = [line.strip() for line in listed.splitlines() if line.strip()] if rc == 0 else []
    rc, log, _ = _git("reflog", "--format=%H %gs", "HEAD", cwd=path)
    read = rc == 0 and bool(log.strip())
    made = {line.split(" ", 1)[0] for line in log.splitlines()
            if read and " " in line and _MADE_HERE.match(line.split(" ", 1)[1])}
    mine = [sha for sha in since if sha in made]
    if not read:
        # No reflog to read at all. A reflog that names none of these commits
        # means none of them are the checkout's own, and their files are
        # somebody else's landing, which is how a new task was handed another
        # task's fork on 30 October 2026.
        _, files, _ = _git("diff", "--name-only", f"{base}..HEAD", cwd=path)
        return [line for line in files.splitlines() if line.strip()]
    seen: dict[str, None] = {}
    for sha in reversed(mine):
        _, files, _ = _git("diff-tree", "--no-commit-id", "--name-only", "-r", sha, cwd=path)
        for line in files.splitlines():
            if line.strip():
                seen.setdefault(line.strip(), None)
    return list(seen)


def _own_commits_on_target(path: str, base: str) -> bool:
    """Whether the run committed anything since ``base``, the commit its branch was made from.

    Asked only once HEAD is known to be on the target already, so a yes means
    the run's own commits reached it: it landed them itself. No base, or a base
    this checkout does not hold, is a no, and the run is answered as having
    nothing new, the way it always was.
    """
    if not base:
        return False
    rc, _, _ = _git("rev-parse", "--verify", "-q", f"{base}^{{commit}}", cwd=path)
    if rc != 0:
        return False
    rc, count, _ = _git("rev-list", "--count", f"{base}..HEAD", cwd=path)
    return rc == 0 and int((count or "0").strip() or 0) > 0


def _land_sh(args, path: str) -> dict:
    """Hand the replay and the push to ``land.sh``, and read its answer.

    Everything the ladder does lives there and not here: the patch-id check that
    catches work already on main, the lock that stops two jobs landing in the
    same moment, rerere, the branch that keeps the work as the job wrote it, the
    conflict record and the brief a worker is handed back. This turns its JSON
    into the answer ``Documents.land`` has always given, with these fields added:
    ``already`` when the work was on main before this ran, ``conflict`` naming the
    record, ``handback`` holding what to tell the run, and ``deployed`` with
    ``deploy_reason`` saying whether the commit it pushed is what this machine is
    now serving. A landing is not finished until it is, so the ``reason`` it
    gives already says which of the two happened, in the words a person hears.

    A failure to run it at all is a clash rather than a landing, because the one
    thing that must never happen here is reporting work as saved when it is not.
    """
    argv = [LAND_SH, "--path", path, "--target", args.target, "--quiet"]
    if getattr(args, "run", ""):
        argv += ["--run", args.run]
    if getattr(args, "title", ""):
        argv += ["--title", args.title]
    if getattr(args, "base", ""):
        argv += ["--from", args.base]
    if getattr(args, "land_dir", ""):
        argv += ["--land-dir", args.land_dir]
    if args.leave_uncommitted:
        # A change left uncommitted on purpose is put aside for the replay and
        # put back after it; git refuses to replay over it otherwise.
        argv += ["--autostash"]
    if getattr(args, "merge", False):
        argv += ["--merge"]
    if os.path.isdir(os.path.join(path, ".one")):
        argv += ["--beside", os.path.join(path, ".one")]
    extra = {"GIT_TERMINAL_PROMPT": "0"}
    if getattr(args, "claude", ""):
        # The Claude Code land.sh's merge pass runs (`rouh/merge_pass.py`): the
        # program's own, which in a test world is its stand-in.
        extra["ROUH_MERGE_CLAUDE"] = args.claude
    try:
        # land.sh itself is bash; the containers' own (bin/rouh-land) runs as what it is.
        proc = subprocess.run(["bash", *argv] if LAND_SH.endswith(".sh") else argv, capture_output=True, text=True,
                              timeout=1800, env=_clean_env(extra))
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": True, "landed": False, "clash": False,
                "reason": f"land.sh could not be run: {type(exc).__name__}: {exc}"}
    said = [line for line in proc.stdout.splitlines() if line.strip()]
    try:
        out = json.loads(said[-1]) if said else {}
    except ValueError:
        out = {}
    if not isinstance(out, dict) or "state" not in out:
        tail = (proc.stderr or proc.stdout).strip()[-300:]
        return {"ok": True, "landed": False, "clash": False,
                "reason": f"land.sh said nothing readable (exit {proc.returncode}): {tail}"}
    state = str(out.get("state") or "")
    answer: dict = {"ok": True, "landed": bool(out.get("landed")),
                    "sha": out.get("sha"), "reason": out.get("reason") or ""}
    for key in ("already", "conflict", "pre_branch", "question", "attempt", "handback",
                "both_rewrote", "dropped", "files", "commits",
                # Since 21 September 2026 landing includes deploying, and these
                # three are that half of the answer: whether the commit is being
                # served, one word for what happened, and the sentence saying it.
                "deployed", "deploy", "deploy_reason"):
        if out.get(key) not in (None, "", []):
            answer[key] = out[key]
    if state in ("handback", "needs-person"):
        # The same word ``runs.py`` has always read to send a run back to fix a
        # clash itself, so nothing downstream had to learn a new one. Which rung
        # of the ladder it is is in ``conflict`` and ``handback``.
        answer["clash"] = True
        answer["needs_person"] = state == "needs-person"
    elif state == "nothing":
        answer["reason"] = "nothing new to land"
    elif state == "parked":
        answer["parked"] = True
    return answer


def _compare_url(path: str, target: str, branch: str) -> str | None:
    """Where on GitHub the pull request of a branch into the target is opened."""
    rc, url, _ = _git("remote", "get-url", "origin", cwd=path)
    found = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", url.strip()) if rc == 0 else None
    return f"https://github.com/{found.group(1)}/compare/{target}...{branch}?expand=1" if found else None
