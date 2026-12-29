"""Putting a job away: archived, stopped, tidied off the disk, or forgotten.

`Forgetting` is one of the parts `CrewManager` (`rouh/crew.py`) is made of. `archive` and `kill` close the job's
window, `tidy` removes what finished workers left on disk, and `forget` and `forget_test_jobs` take a job out of the
crew's books. Its window is closed first, so that no process is left running that nothing knows about.
"""
from __future__ import annotations

import contextlib
import logging
from pathlib import Path

from .crew_model import TERMINAL_STATUSES, Crewmate, UnknownCrewmate

LOG = logging.getLogger("rouh.crew")


class Forgetting:
    """A job stopped, and what it left on the list and on the disk taken away."""

    async def archive(self, id: str, on: bool = True) -> Crewmate:
        """Put a job out of the lists' way, or bring it back. Archiving stops it.

        Archiving used to be bookkeeping alone, and it left the worker running
        in a tmux window nobody was looking at any more. The person asked on
        16 September 2026 for the opposite: putting a job away is how they say
        they are done with it, so the terminal behind it is closed too. A job
        still alive is killed first, down the same path ``stop_task`` takes, and
        only then is the row marked.

        A job whose status says it has finished may still have its terminal
        open: "done" means Claude Code finished a turn and reported, not that
        its process exited, so the worker usually sits at its prompt in its
        window until somebody closes it. Every archive of a finished job used to
        leave that window running for good. So the status is not trusted for
        this: tmux is asked whether this job's own window is still there, and if
        it is, it is closed, down the same narrow path ``kill`` uses, matching
        this job's session and window name and nothing else. The status is left
        as it was, because the job did finish. A window already gone is simply
        nothing to close.

        Bringing one back is bookkeeping in both directions: nothing is started
        again, and a job that was stopped stays stopped.

        Two things archiving still does not touch. The checkout is left where it
        is - this closes the terminal, it does not throw the work away - and
        ``updated_at`` is put back to what it was, because archiving is not the
        job doing something and must not move the row to the top of a list
        sorted by when it last did.
        """
        mate = self.get(id)
        if mate is None:
            raise UnknownCrewmate(f"no crewmate with id {id!r}")
        was = mate.updated_at
        if on and mate.alive:
            try:
                await self.kill(id)
            except Exception as exc:
                # The row goes away whatever the terminal did. A window that has
                # already gone, or a tmux that will not answer, must not leave
                # the person with an error message and the job still on the
                # list: the failure goes in the log and the archiving carries on.
                LOG.exception("could not stop %s while archiving it", id)
                self._log_event(id, "archive_stop_failed", mate.status,
                                {"error": f"{type(exc).__name__}: {exc}"[:300]})
            mate = self.get(id) or mate
        elif on:
            try:
                await self._close_finished(mate)
            except Exception as exc:
                LOG.exception("could not close the window of %s while archiving it", id)
                self._log_event(id, "archive_stop_failed", mate.status,
                                {"error": f"{type(exc).__name__}: {exc}"[:300]})
        if bool(mate.archived) != bool(on):
            self._update(mate, archived=int(bool(on)), updated_at=was)
            mate.archived = bool(on)
            self._log_event(mate.id, "archived", mate.status, {"on": bool(on)})
            LOG.info("%s %s", mate.id, "archived" if on else "unarchived")
        elif mate.updated_at != was:
            # Already archived and still running: it was stopped just now, and
            # the stop must not move the row either.
            self._update(mate, updated_at=was)
        return mate

    async def _close_finished(self, mate: Crewmate) -> bool:
        """Close the window of a job that has finished but may still be running.

        Returns whether there was a window to close. The status is not changed:
        the job finished, and closing its terminal does not make it killed.
        """
        target = await self._resolve_target(mate)
        if target:
            await self.tmux.kill_window(target)
            LOG.info("closed the window %s of the finished job %s", mate.window_name, mate.id)
            self._log_event(mate.id, "closed", mate.status, {"window": mate.window_name})
        await self.close_tmux_dir(mate.id)
        return bool(target)

    async def tidy(self, id: str | None = None, *, delete_branch: bool = False) -> dict:
        """Remove what a finished worker left on disk.

        Never touches one that is still going: a worktree pulled out from under
        a running job takes the job with it. Anything still alive is reported as
        skipped rather than silently ignored.
        """
        mates = [self.get(id)] if id else list(self._select_all())
        mates = [m for m in mates if m is not None]
        removed, skipped, freed = [], [], 0
        for mate in mates:
            if mate.status in ("running", "starting", "waiting"):
                skipped.append({"id": mate.id, "why": f"still {mate.status}"})
                continue
            workdir = Path(mate.workdir)
            size = 0
            if workdir.exists():
                size = sum(f.stat().st_size for f in workdir.rglob("*") if f.is_file())
            try:
                await self.kill(mate.id, remove_worktree=True, delete_branch=delete_branch)
                removed.append({"id": mate.id, "title": mate.title,
                                "freed_mb": round(size / 1048576, 1)})
                freed += size
            except Exception as exc:
                skipped.append({"id": mate.id, "why": f"{type(exc).__name__}: {exc}"})
        return {"removed": removed, "skipped": skipped,
                "freed_mb": round(freed / 1048576, 1)}

    #: What a live check titles every job it starts with. The only jobs
    #: :meth:`forget_test_jobs` will touch.
    TEST_JOB_SUFFIX = "- safe to delete"

    async def forget_test_jobs(self) -> dict:
        """Remove every finished test job as if it had never been started.

        A live check starts a throwaway job to see it on the orb, and each run
        left one to three of them on the person's task list for good. This
        stops such a job's tmux window and then deletes its row, its event log,
        its telemetry and its scratch folder - but only for a job that is
        plainly one of them:

        * titled ``... - safe to delete``;
        * already over. One still going is reported and left alone, never
          stopped, so a check that has not finished loses nothing;
        * working in a scratch folder of its own, not a repository, which is
          never true of the assistant's jobs or of Rouh changing itself;
        * whose folder sits directly in this manager's scratch area and is not
          a link. A folder anywhere else, or reached through a link, is not
          ours to delete, and the job is left whole rather than half removed.

        The window is stopped first, and only for a job that passes every guard
        above. A job that is skipped is never stopped, so a check still running
        loses nothing.

        Jobs without the suffix are not looked at and not reported. Returns
        exactly what was removed and what was skipped, and why.
        """
        import shutil

        removed: list[dict] = []
        skipped: list[dict] = []
        scratch = self.scratch_dir.resolve()
        for mate in self._select_all():
            if not mate.title.strip().lower().endswith(self.TEST_JOB_SUFFIX):
                continue
            folder = mate.workdir_path
            why = None
            if mate.status not in TERMINAL_STATUSES:
                why = f"still {mate.status}"
            elif mate.mode == "auto":
                why = "an assistant job"
            elif mate.repo or mate.is_worktree:
                why = "it works in a repository, not a scratch folder"
            elif folder.is_symlink():
                why = "its folder is a link"
            elif folder.exists():
                try:
                    inside = folder.parent.resolve() == scratch and folder.name == mate.id
                except (OSError, ValueError):
                    inside = False
                if not inside:
                    why = "its folder is outside the scratch area"
            # Stop it before forgetting it. A finished Claude Code is still
            # running: it printed its summary, went back to its prompt and sits
            # there on an open pty for ever. Deleting the row without killing
            # the window orphans that process, because every way of stopping one
            # - reconcile, tidy, kill - starts from the database and a forgotten
            # job is in none of them. Twenty-five were found this way on
            # 16 September 2026, holding 7.4 GB, the oldest five days old.
            if why is None:
                target = await self._resolve_target(mate)
                if target is not None:
                    await self.tmux.kill_window(target)
                    LOG.info("stopped the window of test job %s before forgetting it", mate.id)
                await self.close_tmux_dir(mate.id)
            if why is None and folder.is_dir():
                try:
                    shutil.rmtree(folder)
                except OSError as exc:
                    why = f"its folder could not be removed: {exc}"
            if why:
                skipped.append({"id": mate.id, "title": mate.title, "why": why})
                continue
            self._delete_rows(mate.id)
            # And out of the run register, or a job forgotten here would stay
            # on the task list and on the orb for ever: the register is what
            # both are answered from now (`rouh/runs.py`).
            with contextlib.suppress(Exception):
                from . import runs

                runs.forget(mate.id)
            removed.append({"id": mate.id, "title": mate.title})
            LOG.info("forgot test job %s (%s)", mate.id, mate.title)
        if removed:
            self._tree_changed()
        return {"removed": removed, "skipped": skipped}

    async def forget(self, id: str) -> bool:
        """Stop a job and take it out of the crew's books for good.

        What a person means by deleting a run: the record goes, from this
        database and from the run register, and the terminal behind it goes
        with it. A job still alive is stopped first, down the same path
        ``archive`` and ``stop_task`` take, because deleting the row without
        killing the window orphans the process - every way of stopping one
        starts from the database, and a forgotten job is in none of them. That
        is how twenty-five of them were found holding 7.4 GB on 16 September
        2026.

        **The checkout is left exactly where it is.** Deleting a record is not
        throwing away work: the worktree, its branch and its commits stay, the
        same promise ``archive`` makes. What is on the list goes; what is on
        the disk is the person's.

        False when there was no such job, which is not an error: two tabs
        pressing the same cross is an ordinary thing to happen.
        """
        mate = self.get(id)
        if mate is None:
            return False
        if mate.alive:
            try:
                await self.kill(id)
            except Exception:
                # The row goes whatever the terminal did. A window that has
                # already gone, or a tmux that will not answer, must not leave
                # the person with the job still on the list.
                LOG.exception("could not stop %s while deleting it", id)
        with contextlib.suppress(Exception):
            await self.close_tmux_dir(mate.id)
        self._delete_rows(mate.id)
        LOG.info("deleted the job %s (%s); its checkout is untouched", mate.id, mate.title)
        self._tree_changed()
        return True

    async def kill(self, id: str, *, remove_worktree: bool = False,
                   delete_branch: bool = False) -> Crewmate:
        """Stop the window. Optionally remove the worktree it was working in.

        The worktree is only ever removed when this manager created it, and only from
        under its own workspace, so a mistaken call cannot delete somebody's checkout.
        """
        mate = self.get(id)
        if mate is None:
            raise UnknownCrewmate(f"no crewmate with id {id!r}")

        target = await self._resolve_target(mate)
        if target:
            await self.tmux.kill_window(target)
            LOG.info("killed window %s for %s", mate.window_name, mate.id)

        # Whatever this crewmate started inside its own tmux world goes with it.
        # Without this a worker that ran tmux leaves a server behind for ever:
        # a detached tmux server has nothing to make it exit.
        await self.close_tmux_dir(mate.id)

        if remove_worktree:
            await self._maybe_remove_workdir(mate, delete_branch=delete_branch)

        self._set_status(mate, "killed")
        self._log_event(mate.id, "killed", "killed", {"removed_worktree": remove_worktree})
        return mate
