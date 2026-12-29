"""A job's own checkout: made, looked at, landed on main, and removed.

`Checkouts` is one of the parts `CrewManager` (`rouh/crew.py`) is made of. A job given a repository works in a git
worktree on a branch of its own (`_prepare_workdir`); `changes` says what it did to the files, `land` moves its
commits onto main through ``land.sh``, the only thing allowed to push there, and `_maybe_remove_workdir` takes the
checkout away, only ever from inside the crew's own folders. git runs as the user the repository belongs to
(`_git_argv`).
"""
from __future__ import annotations

import json
import logging
import os
from datetime import date
from pathlib import Path
from typing import Any, Sequence

from . import clock
from .crew_model import TERMINAL_STATUSES, CrewError, Crewmate, UnknownCrewmate, _expects
from .crew_profiles import WorkerProfile, _running_as_root
from .crew_tmux import _run

LOG = logging.getLogger("rouh.crew")


def _worktree_admin(workdir: Path) -> Path | None:
    """A worktree's own directory inside the repository it belongs to.

    `<repo>/.git/worktrees/<id>`, which is where git writes that worktree's
    HEAD, its index and the lock it takes to commit. It is named by the one
    line of the `.git` file in the worktree itself, so this follows what git
    wrote rather than guessing at a layout.
    """
    marker = Path(workdir) / ".git"
    try:
        said = marker.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not said.startswith("gitdir:"):
        return None
    where = Path(said.split(":", 1)[1].strip())
    return where if where.is_dir() else None


def _same_dir(a: str, b: str) -> bool:
    try:
        return Path(a).expanduser().resolve() == Path(b).expanduser().resolve()
    except OSError:
        return False


def _give_dir(path: Path, user: str) -> None:
    """Make ``path`` if it is missing and hand it to ``user``, when it is not theirs."""
    import pwd

    path.mkdir(parents=True, exist_ok=True)
    who = pwd.getpwnam(user)
    if path.stat().st_uid != who.pw_uid:
        os.chown(path, who.pw_uid, who.pw_gid)


class Checkouts:
    """The worktree a job works in, from the moment it is made until it is removed."""

    @staticmethod
    def _home_of(user: str) -> str:
        try:
            import pwd

            return pwd.getpwnam(user).pw_dir
        except Exception:
            return f"/home/{user}"

    def _git_argv(self, user: str | None, *args: str) -> list[str]:
        """git, run as ``user`` when this process is root and a user is named.

        HOME is stated because runuser keeps root's, and git reads its identity
        and settings from $HOME. ssh finds the user's own key without it, since
        it looks the home up itself; git does not.
        """
        argv = [self.git_binary, *args]
        if user and _running_as_root():
            argv = ["runuser", "-u", user, "--", "env", f"HOME={self._home_of(user)}", *argv]
        return argv

    def already_working_on(self, expects: Sequence[str] | None
                           ) -> tuple[str, set[str]] | None:
        """A job still running whose declared files overlap these, and what they share.

        A folder counts as everything in it, so a job that says
        ``rouh/static/`` and a job that says ``rouh/static/app.js`` are
        working on the same thing. Matching the strings alone would miss exactly
        the case worth catching.
        """
        mine = _expects(expects)
        if not mine:
            return None
        for mate in self._select_all():
            if mate.status in TERMINAL_STATUSES:
                continue
            theirs = _expects((mate.meta or {}).get("expects"))
            shared = {a if len(a) >= len(b) else b
                      for a in mine for b in theirs
                      if a == b or a.startswith(b + "/") or b.startswith(a + "/")}
            if shared:
                return mate.id, shared
        return None

    async def _prepare_workdir(
        self, crew_id: str, repo: str | None, slug: str, base: str,
        prof: WorkerProfile | None = None,
    ) -> tuple[Path, Path | None, str | None, bool]:
        """Return ``(workdir, repo_root, branch, is_worktree)``.

        A scratch directory is only ever for a job given no repository. A job
        given one gets a worktree of it or is refused here, before any worker
        exists: on 27 October 2026 job 55a6f8a1 was given the person's
        workspace, git run as the ``assistant`` user refused the root-owned
        checkout, the job was started in an empty scratch directory instead,
        changed nothing, and only said "no repository to land in" at the end.
        """
        user = prof.git_user if prof else None
        if not repo:
            workdir = self.scratch_dir / crew_id
            workdir.mkdir(parents=True, exist_ok=True)
            return workdir, None, None, False

        given = repo
        if prof and prof.given_repo and prof.own_checkout and _same_dir(repo, prof.given_repo):
            repo = prof.own_checkout
            LOG.info("%s: %s is made from %s, %s's own checkout of it",
                     crew_id, given, repo, user or "this user")
        repo_root, why = await self._git_root(repo, user)
        if repo_root is None:
            raise CrewError(
                f"{given} could not be opened as a git repository"
                + (f" ({repo})" if repo != given else "")
                + (f" by the user {user}" if user else "")
                + f": {why}. Nothing was started.")

        # A repository with no commits yet cannot have a worktree added to it.
        rc, _, _ = await _run(self._git_argv(user, "rev-parse", "--verify", "HEAD"), cwd=repo_root)
        if rc != 0:
            raise CrewError(
                f"{repo_root} has no commits yet, so no checkout of it can be made for "
                f"the job. Nothing was started.")

        if prof and prof.base:
            # Start from what is on the remote now, not from whenever this
            # checkout last pulled: another job may have landed since.
            rc, _, err = await _run(self._git_argv(user, "fetch", "-q", "origin"),
                                    cwd=repo_root, timeout=120.0)
            if rc != 0:
                LOG.warning("%s: could not fetch before starting: %s", crew_id, err.strip())
            base = prof.base

        branch = f"rouh/{date.today().isoformat()}-{slug}-{crew_id}"
        worktrees_dir = (Path(prof.worktrees_dir) if prof and prof.worktrees_dir
                         else self.worktrees_dir)
        workdir = worktrees_dir / crew_id
        if user and _running_as_root():
            # git makes the worktree as ``user``, so the folder it goes in has
            # to be theirs: /srv/assistant-jobs was made by root and stayed root's.
            _give_dir(worktrees_dir, user)
        rc, out, err = await _run(
            self._git_argv(user, "worktree", "add", "-b", branch, str(workdir), base),
            cwd=repo_root,
            timeout=120.0,
        )
        if rc != 0:
            raise CrewError(
                f"could not create a git worktree for {repo_root} at {workdir}: {err.strip()}"
            )
        LOG.info("%s: worktree %s on branch %s", crew_id, workdir, branch)
        rc, sha, _ = await _run(self._git_argv(user, "-C", str(workdir), "rev-parse", "HEAD"))
        self._base_shas[crew_id] = sha.strip() if rc == 0 else ""
        return workdir, repo_root, branch, True

    async def _git_root(self, repo: str, user: str | None = None) -> tuple[Path | None, str]:
        """The repository's top, asked of git as ``user``; else None and git's own reason."""
        path = Path(repo).expanduser()
        if not path.is_dir():
            return None, "there is no such folder"
        rc, out, err = await _run(self._git_argv(user, "rev-parse", "--show-toplevel"), cwd=path)
        if rc != 0 or not out.strip():
            said = " ".join((err or "").strip().splitlines()[:1]) or f"git exited {rc}"
            return None, said
        return Path(out.strip()), ""

    async def changes(self, id: str) -> dict:
        """What this worker actually did to the files.

        Reading the screen says what it claims to have done and the log says
        what it tried. Neither says what changed, which is the thing you
        actually want before trusting a job or throwing it away.
        """
        mate = self.get(id)
        if mate is None:
            raise UnknownCrewmate(f"no crewmate with id {id!r}")
        workdir = Path(mate.workdir)
        out: dict[str, Any] = {
            "id": mate.id, "title": mate.title, "status": mate.status,
            "workdir": str(workdir), "branch": mate.branch,
            "is_worktree": bool(mate.is_worktree),
        }
        if not workdir.exists():
            out["gone"] = "the working directory has been removed"
            return out

        git_user = (mate.meta or {}).get("git_user")

        async def git(*args: str) -> str:
            rc, stdout, _ = await _run(
                self._git_argv(git_user, "-C", str(workdir), *args), timeout=20
            )
            return stdout.strip() if rc == 0 else ""

        if mate.is_worktree and mate.branch:
            # Compare against where the branch started, not against main, or a
            # worker that started an hour ago reports everyone else's work too.
            base = await git("merge-base", "HEAD", "origin/main") or "HEAD~1"
            out["commits"] = [
                line for line in (await git("log", "--oneline", f"{base}..HEAD")).splitlines()
            ]
            out["diffstat"] = (await git("diff", "--stat", f"{base}..HEAD")).splitlines()[-12:]
            out["uncommitted"] = (await git("status", "--porcelain")).splitlines()[:20]
            remote = await git("ls-remote", "--heads", "origin", mate.branch)
            out["pushed"] = bool(remote)
            merged = await git("branch", "--contains", "HEAD", "-a")
            out["in_main"] = "origin/main" in merged
        else:
            files = []
            for path in sorted(workdir.rglob("*")):
                if path.is_file() and ".rouh" not in path.parts and ".claude" not in path.parts:
                    files.append(f"{path.relative_to(workdir)} ({path.stat().st_size}b)")
            out["files"] = files[:30]
        return out

    async def land(self, id: str, *, target: str = "main") -> dict:
        """Move a finished job's commits onto the remote's ``target`` branch.

        A job works on its own branch in its own checkout, so it never has to
        know about anyone else's work. Landing is the one moment the two meet:
        anything the job left uncommitted is committed here, so nothing it made
        is lost, and then ``land.sh`` does the rest, because it is the only
        thing anywhere allowed to push to ``main``.

        What that buys, and what this used to do instead (cards 488 and 489):
        work already on the target is recognised by patch rather than by text
        and reported as landed, instead of colliding with itself; one landing
        happens at a time, so the next one replays onto a target that has
        stopped moving; a conflict resolved once is remembered; the work exactly
        as the job wrote it is kept on a branch of its own before anything is
        resolved; and a real collision comes back as ``clash`` with a brief in
        ``handback`` for the job itself to fix, or, twice failed, as
        ``needs_person`` with a record the person is asked from.

        Safe to call twice. Once landed there is nothing new, and it says so.
        """
        mate = self.get(id)
        if mate is None:
            raise UnknownCrewmate(f"no crewmate with id {id!r}")
        out: dict[str, Any] = {"id": mate.id, "title": mate.title, "landed": False}
        if not (mate.is_worktree and mate.repo):
            out["reason"] = "this job has no repository to land in"
            return out
        workdir = Path(mate.workdir)
        if not workdir.exists():
            out["reason"] = "its working directory is gone"
            return out
        user = (mate.meta or {}).get("git_user")
        # The brief and the hook settings Rouh wrote into the checkout are
        # not the job's work and must never reach the repository.
        own_files = (":(exclude).rouh", ":(exclude).claude/settings.local.json")

        async def git(*args: str, timeout: float = 60.0) -> tuple[int, str, str]:
            return await _run(self._git_argv(user, "-C", str(workdir), *args), timeout=timeout)

        rc, status, _ = await git("status", "--porcelain", "--", ".", *own_files)
        if rc == 0 and status.strip():
            await git("add", "-A", "--", ".", *own_files)
            rc, _, _ = await git("commit", "-q", "-m",
                                 f"Job {mate.id}: work left uncommitted when it stopped")
            out["committed_leftovers"] = rc == 0

        got = await self.run_land_script(mate, target=target)
        out.update(got)
        if out.get("landed"):
            self.set_meta(mate.id, landed_sha=out.get("sha"), landed_at=clock.utc_iso(timespec="seconds"))
            self._log_event(mate.id, "landed", mate.status,
                            {"sha": out.get("sha"), "files": (out.get("files") or [])[:40],
                             **({"already": True} if out.get("already") else {})})
        elif out.get("reason") != "nothing new to land":
            self._log_event(mate.id, "land_failed", mate.status,
                            {"reason": out.get("reason"),
                             **({"conflict": out["conflict"]} if out.get("conflict") else {})})
        return out

    #: Where ``land.sh`` is. Beside this package, which is the root of the one
    #: repository both services come out of, so a job in any checkout climbs the
    #: same ladder. ``Config.land_script`` points it elsewhere for a test.
    LAND_SCRIPT = Path(__file__).resolve().parent.parent / "land.sh"

    async def run_land_script(self, mate: "Crewmate", *, target: str = "main",
                             answer: str = "", conflict: str = "") -> dict[str, Any]:
        """Run ``land.sh`` for one job and read the JSON it always prints.

        Run as the job's own git user where it has one, because the repository
        is that user's and git refuses another's ("dubious ownership"), and
        because the key that may push is theirs.

        ``answer`` carries the person's pick back to the same checkout, which is
        the other half of the conflict card: ``1`` replays the job's side over
        the target, ``2`` keeps the target's, ``3`` comes back here as a brief
        for the job to reconcile both, and ``4`` parks it with nothing moved.
        """
        user = (mate.meta or {}).get("git_user")
        script = str(getattr(self, "land_script", "") or self.LAND_SCRIPT)
        argv = ["bash", script, "--path", str(mate.workdir), "--target", target,
                "--run", mate.id, "--title", (mate.title or mate.id)[:120], "--quiet"]
        if (base := (mate.meta or {}).get("base_sha")):
            argv += ["--from", str(base)]
        if (land_dir := getattr(self, "land_dir", "")):
            argv += ["--land-dir", str(land_dir)]
        if answer:
            argv += ["--answer", str(answer)]
        if conflict:
            argv += ["--conflict", str(conflict)]
        if user and _running_as_root():
            # The same shape ``_git_argv`` uses, and for the same two reasons:
            # the repository is that user's, so git refuses another's outright,
            # and HOME has to be stated because runuser keeps root's and git
            # reads its identity and its ssh key out of it.
            argv = ["runuser", "-u", user, "--", "env", f"HOME={self._home_of(user)}", *argv]
        rc, stdout, stderr = await _run(argv, timeout=1900.0)
        said = [line for line in (stdout or "").splitlines() if line.strip()]
        try:
            out = json.loads(said[-1]) if said else {}
        except ValueError:
            out = {}
        if not isinstance(out, dict) or "state" not in out:
            tail = ((stderr or stdout) or "").strip()[-300:]
            LOG.warning("land.sh said nothing readable for %s (exit %s): %s", mate.id, rc, tail)
            return {"landed": False,
                    "reason": f"land.sh said nothing readable (exit {rc}): {tail}"}
        state = str(out.get("state") or "")
        answer_out: dict[str, Any] = {"landed": bool(out.get("landed")),
                                      "reason": str(out.get("reason") or "")}
        for key in ("sha", "files", "commits", "already", "conflict", "pre_branch",
                    "question", "attempt", "both_rewrote", "handback", "dropped",
                    # Landing includes deploying since 21 September 2026: these
                    # say whether what was pushed is what the machine is serving.
                    "deployed", "deploy", "deploy_reason"):
            if out.get(key) not in (None, "", []):
                answer_out[key] = out[key]
        if state in ("handback", "needs-person"):
            answer_out["clash"] = True
            answer_out["needs_person"] = state == "needs-person"
        elif state == "nothing":
            answer_out["reason"] = "nothing new to land"
        elif state == "parked":
            answer_out["parked"] = True
        return answer_out

    async def _maybe_remove_workdir(self, mate: Crewmate, *, delete_branch: bool) -> None:
        workdir = mate.workdir_path
        roots = [self.workspace] + [Path(p.worktrees_dir) for p in self.profiles.values()
                                    if p.worktrees_dir]
        inside = False
        for root in roots:
            try:
                if workdir.resolve().is_relative_to(Path(root).resolve()):
                    inside = True
                    break
            except (OSError, ValueError):
                continue
        if not inside:
            LOG.warning(
                "refusing to remove %s for %s: it is not inside the crew workspace %s",
                workdir, mate.id, self.workspace,
            )
            return

        if mate.is_worktree and mate.repo:
            await self._remove_worktree(Path(mate.repo), workdir,
                                        mate.branch if delete_branch else None,
                                        (mate.meta or {}).get("git_user"))
        else:
            import shutil

            shutil.rmtree(workdir, ignore_errors=True)
            LOG.info("removed scratch dir %s", workdir)

    async def _remove_worktree(self, repo_root: Path, workdir: Path, branch: str | None,
                               user: str | None = None) -> None:
        rc, _, err = await _run(
            self._git_argv(user, "worktree", "remove", "--force", str(workdir)),
            cwd=repo_root, timeout=60.0,
        )
        if rc != 0:
            LOG.warning("could not remove worktree %s: %s", workdir, err.strip())
            return
        LOG.info("removed worktree %s", workdir)
        if branch:
            rc, _, err = await _run(
                self._git_argv(user, "branch", "-D", branch), cwd=repo_root, timeout=30.0
            )
            if rc != 0:
                LOG.warning("could not delete branch %s: %s", branch, err.strip())
