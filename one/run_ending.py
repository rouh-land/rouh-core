"""The end of a run, and what comes after it: stopping, tidying away, and coming back after a restart.

:class:`RunEnding` is one part of :class:`one.runs.Runs`. It asks a run to leave and makes sure it
does, hears a run's process go and decides whether it is started again or has ended, says what an
ended run left behind, puts runs away or forgets them, takes checkouts and logs away, reconnects to
every open run when the program comes back (``adopt_all``), and waits for the runs being stopped as
the program goes (``close``).

``Runs`` creates and owns every piece of state used here, and supplies the other parts' operations
(``launch``, ``_relaunch``, ``_land``, ``what_is_left``, ``_messages_left``). The program, the
scheduler and a client's messages are what call these methods.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import pwd
import shutil
import signal
import time
from pathlib import Path
from typing import Any

from . import agents, billing
from .run_words import RunError, hours
from .terminals import read_exit, session_alive
from .views import (API_ERROR, ENDED, OVER_COST, OVER_MEMORY, between_turns, cut_off, delivered,
                    ended_state, still_waiting, stopped, work_left)

#: The runs' own log, whichever of their files a line is written from.
log = logging.getLogger("one.runs")

#: Why a run is over that went away in the middle of its turn and could not be carried on
#: (`views.cut_off`): said on the run, to the phone, and by Rouh in the chat it came from.
CUT_OFF_WHY = "it was interrupted on our side, not by anything you did, and could not be restarted"
#: What a restart reads out of the list for each run it adopts: the calls
#: already decided, and what became of its messages (Runs.messages_left).
ADOPT_KINDS = frozenset({
    "tool.opened", "permission.decided", "message.sent", "message.queued", "message.failed",
    "agent.prompted", "agent.stopped", "run.restarted", "run.ended"})


#: The list's entries for the program itself starting and stopping.
PROGRAM_KINDS = frozenset({"program.started", "program.stopping"})


def why_program_went(last: list[dict[str, Any]], *,
                     contained: bool | None = None) -> str:
    """What took the last program down, in words, for a run that went down with it.

    ``last`` is the list's last few ``PROGRAM_KINDS`` entries, oldest first.
    The last is the program that has just started; the one before it is the
    program before, which either wrote ``program.stopping`` (it was asked to
    stop: a deploy, which in the containers restarts the worker container with
    every run in it) or did not (it went down without stopping: a crash, or
    the container or the machine stopped under it). The ``program.started``
    before that says which commit it ran, so a deploy can be named as one.
    ``contained`` is whether the program runs in a container, where stopping
    it restarts the container and so ends every run in it; on a server of its
    own the runs' holders outlive it, and losing one there is something else.
    """
    if contained is None:
        contained = os.path.exists("/.dockerenv")
    if not last or last[-1].get("kind") != "program.started":
        return "the program went down while it was away"
    onto = (last[-1].get("body") or {}).get("commit")
    before = last[-2] if len(last) >= 2 else None
    if before is None or before.get("kind") != "program.stopping":
        return "the program went down without stopping (a crash, or its container or machine stopped)"
    at = str(before.get("at") or "")[11:16]
    said = f"the program was stopped at {at} UTC" if at else "the program was stopped"
    was = (last[-3].get("body") or {}).get("commit") if len(last) >= 3 else None
    if onto and was and onto != was:
        said += f" for the deploy of {onto}"
    return said + (", which restarts the worker container" if contained else "")


class RunEnding:
    """The ending of a run, on the same instance as the rest of ``Runs``."""

    # -- stopping ------------------------------------------------------------------------

    async def stop(self, run_id: str, *, by: str, how: str = "stopped",
                   why: str = "", source: str = "") -> None:
        """Ask a run to end. ``by`` is the device or ``program``; ``source`` says which part of
        it asked (a tool in which chat, the scheduler's idle sweep, a cost cap) and ``why`` in
        its own words, both written on ``run.stop-requested``.

        On 28 November 2026 run 60305efe was stopped by Rouh's device at 22:46:31 with nothing
        on the list to say what in Rouh had asked or why: it was a chat turn's ``one_stop``,
        found only in Rouh's log of model requests. Every stop now says where it came from.
        """
        run = self._run(run_id)
        if run["state"] in ENDED:
            raise RunError("that run has already ended")
        # Durable: it stands until the run is started again, so a stop this
        # program does not live to finish is finished by the next one.
        self.list.append("run.stop-requested", run=run_id, by=by, body={
            "how": how, "durable": True, "from": (source or by)[:200],
            **({"why": why[:400]} if why else {}),
            "state": run["state"], **({"paused": True} if run.get("waiting_on") else {})})
        if run["state"] == "queued" and not self.launching(run_id):
            self.list.append("run.ended", run=run_id, by=by, body={"how": how, "code": None})
            self.p.scheduler.wake()
            return
        self.stopping[run_id] = how
        self.switching.pop(run_id, None)
        self.p.questions.withdraw_run(run_id, "the run is being stopped")
        terminal = self.p.terminals.get(run_id)
        if terminal is None:
            if not self.launching(run_id) and run["state"] == "asking":
                # Paused with no process behind it (a conversation that would
                # not carry over to the key): there is nothing to ask to
                # leave, so it ends here.
                self.stopping.pop(run_id, None)
                await self._end(run, how=how, code=None, sig=None, forced=None)
            return
        self._close(run_id, terminal)

    def _close(self, run_id: str, terminal) -> asyncio.Task:
        """Ask this run's terminal to end, once, however many times it is asked for.

        A second ask while the first is still asking gets the first, so a stop
        and an archive, or a restart finding a stop still wanted, never press
        the keys twice over each other.
        """
        task = self.closing.get(run_id)
        if task is not None and not task.done():
            return task
        run = self.views.runs.get(run_id) or {}
        if run.get("kind") == "agent":
            coro = self._see_claude_out(run_id, terminal)
        else:
            coro = self._hang_up(run_id, terminal)
        task = asyncio.create_task(coro, name=f"close-{run_id}")
        self.closing[run_id] = task

        def done(t: asyncio.Task, run_id: str = run_id) -> None:
            if self.closing.get(run_id) is t:
                self.closing.pop(run_id, None)
            if not t.cancelled() and t.exception() is not None:
                log.error("asking run %s to end failed", run_id, exc_info=t.exception())

        task.add_done_callback(done)
        return task

    async def _hang_up(self, run_id: str, terminal) -> None:
        await terminal.signal(signal.SIGHUP)
        await self._make_sure_it_ends(run_id, terminal)

    #: Claude Code leaves on two Ctrl-C close together. One press on its own
    #: only arms "Press Ctrl-C again to exit", and that arming times out after
    #: a couple of seconds, so two presses far apart never end it.
    CTRL_C_GAP = 0.4
    #: How long to give it to go after a pair of presses, before asking again.
    CTRL_C_WAIT = 5.0
    #: How many times to ask before taking the terminal away from it.
    CTRL_C_ROUNDS = 3

    async def _see_claude_out(self, run_id: str, terminal) -> None:
        """Ask Claude Code to leave, and keep asking until it does.

        A press while it is still working interrupts the work instead of
        arming the exit, so the first pair can be swallowed: the program
        closes a run the moment its turn ends, and on 16 September six runs
        that had already saved their work sat at "Press Ctrl-C again to exit"
        until SIGTERM took the terminal away from them, which is where their
        exit code 143 came from. Asking again costs a few seconds and ends
        the session the way Claude Code ends it by itself, exit code 0.
        """
        for _ in range(self.CTRL_C_ROUNDS):
            await terminal.type(b"\x03")
            await asyncio.sleep(self.CTRL_C_GAP)
            await terminal.type(b"\x03")
            if await terminal.closed(timeout=self.CTRL_C_WAIT):
                return
        await self._make_sure_it_ends(run_id, terminal)

    async def _make_sure_it_ends(self, run_id: str, terminal) -> None:
        """It would not leave when asked. Take the terminal away from it, and say so."""
        self.forced[run_id] = "SIGTERM"
        await terminal.signal(signal.SIGTERM)  # the holder kills it ten seconds later
        if await terminal.closed(timeout=15):
            return
        self.forced[run_id] = "SIGKILL"
        await terminal.signal(signal.SIGKILL)
        await terminal.closed(timeout=5)

    # -- forgetting a run ------------------------------------------------------------------

    async def forget(self, run_id: str, *, by: str) -> int:
        """Forget an ended run for good: off every list, its entries out of the
        list's files, its own folder (terminal log, hooks, how it ended) deleted.

        For a run the person wants gone, not put away: ``archive`` keeps
        everything and only hides it. Only a run that has ended, so nothing is
        pulled from under work in progress. Its checkout and Claude Code's own
        transcript are not this program's and are not touched here. The number
        of list entries that went is returned.
        """
        run = self._run(run_id)
        if run["state"] not in ENDED:
            raise RunError(f"run {run_id} has not ended; stop it first")
        self.list.append("run.forgotten", run=run_id, by=by, body={})
        dropped = await asyncio.to_thread(self.list.scrub, run_id)
        self.p.terminals.forget(run_id)
        folder = self.p.terminals.folder(run_id)
        await asyncio.to_thread(shutil.rmtree, folder, True)
        log.info("run %s forgotten by %s: %d list entries and its folder deleted", run_id, by, dropped)
        return dropped

    #: A run's own logs in its folder: what it printed, its holder's own lines, Claude Code's debug log.
    LOG_FILES = ("tty.log", "holder.log", "claude-debug.log")

    async def trim_logs(self, days: float, *, dry: bool, by: str) -> dict[str, Any]:
        """The logs of every run that ended more than `days` days ago (at least one): counted, and
        deleted unless `dry`. Only the log files go: the run stays on every list with its report,
        and one carried on later starts a new log. A run that has not ended, or whose terminal is
        still connected, is never touched (Rouh's Anatomy, Meta, What Rouh keeps and runs, task 185)."""
        from .listfile import epoch

        if days != days or days < 1:
            raise ValueError("logs are kept at least a day after a run ends")
        cutoff = time.time() - days * 86400
        old = [run["id"] for run in list(self.p.views.runs.values())
               if run["state"] in ENDED and run.get("ended_at") and epoch(run["ended_at"]) < cutoff]
        every = list(self.p.views.runs)

        def go() -> dict[str, Any]:
            files = nbytes = runs = 0
            for run_id in old:
                if self.p.terminals.alive(run_id):
                    continue
                folder = self.p.terminals.folder(run_id)
                touched = False
                for name in self.LOG_FILES:
                    path = folder / name
                    try:
                        size = path.stat().st_size
                    except OSError:
                        continue
                    if not dry:
                        try:
                            path.unlink()
                        except OSError:
                            log.warning("run %s: its %s could not be removed", run_id, name)
                            continue
                    files += 1
                    nbytes += size
                    touched = True
                runs += touched
            total = 0
            for run_id in every:
                folder = self.p.terminals.folder(run_id)
                for name in self.LOG_FILES:
                    with contextlib.suppress(OSError):
                        total += (folder / name).stat().st_size
            return {"runs": runs, "files": files, "bytes": nbytes, "dry": dry, "days": days,
                    "total_bytes": total}

        got = await asyncio.to_thread(go)
        if not dry and got["files"]:
            log.info("the logs of %d runs ended more than %g days ago removed by %s: %d files, %d bytes",
                     got["runs"], days, by, got["files"], got["bytes"])
        return got

    async def disk_cleanup(self, *, dry: bool, by: str) -> dict[str, Any]:
        """The worker's part of Rouh's nightly clean-up (`one/disk_cleanup.py`): folders of runs whose
        work landed three days ago or more, and caches nobody used for two weeks, removed unless `dry`.
        Never a run still going, never work that has not landed, never Claude Code's or Codex's own
        folders. A known run whose checkout went is written down as such, as `_tidy` does."""
        from . import disk_cleanup
        from .listfile import epoch

        runs = list(self.views.runs.values())
        open_ = {str(r["id"])[:8] for r in runs if r.get("state") not in ENDED}
        ended: dict[str, float] = {}
        for r in runs:
            if r.get("state") in ENDED and r.get("ended_at"):
                with contextlib.suppress(Exception):
                    ended[str(r["id"])[:8]] = max(ended.get(str(r["id"])[:8], 0.0), float(epoch(r["ended_at"])))
        if self.s.cleanup_home:
            home = Path(self.s.cleanup_home)
        else:
            try:
                home = Path(pwd.getpwnam(self.s.run_as).pw_dir)
            except KeyError:
                home = Path.home()
        got = await asyncio.to_thread(disk_cleanup.sweep, home, Path(self.s.runs_dir), open_, ended, dry=dry)
        if not dry:
            gone = set(got.get("run_names") or [])
            for r in runs:
                if (r.get("cwd") and Path(r["cwd"]).name in gone and r.get("state") in ENDED
                        and r.get("checkout") != "removed"):
                    self.list.append("checkout.removed", run=r["id"], body={"cwd": r["cwd"]})
            if got.get("removed"):
                log.info("nightly clean-up asked by %s: %d removed, %d bytes", by, len(got["removed"]), got["bytes"])
        return got

    def forget_later(self, run_id: str, *, by: str, after: float) -> None:
        """Forget a run `after` seconds once it has ended, whether or not it has ended yet:
        the way a run is forgotten that is still working, its own included, so its report
        is delivered first (`Scheduler.forget_due`)."""
        self._run(run_id)
        self.list.append("run.forget-requested", run=run_id, by=by, body={"after": float(after)})

    # -- putting a run out of the way ----------------------------------------------------

    async def archive(self, run_id: str, *, by: str, on: bool = True,
                      how: str = "stopped") -> dict[str, Any]:
        """Put a run out of the list's way, or bring it back. Archiving stops it.

        The flag used to be all there was, and a run put away carried on working
        in a terminal nobody was watching. The person asked on 16 September 2026
        for putting a run away to mean they are done with it, so a run that has
        not ended is stopped first, down the same path ``stop`` takes when they
        ask for it by name, and then the flag goes on the list.

        A run that has already ended has nothing to stop, unless its terminal
        is somehow still there, and then that is closed. Bringing one back is
        the flag alone: it does not start anything again. The checkout is left
        where it is either way, and the flag survives a restart because the list
        does.

        The flag and the stop are written down before anything is waited on,
        and the stop stands until the run is started again. On 3 October 2026
        the stop itself lived only in this program, so a deploy that restarted
        it a moment after an archive cancelled the stop, and the program that
        came back adopted the session as if nothing had been asked: archived,
        and still running for good. Now the program that comes back finishes
        it (``adopt_all``), and the one going away waits for it first.

        ``how`` is what the stop is called, which the program's own garbage
        collection sets to ``succeeded`` (``Scheduler.archive_succeeded``).
        """
        run = self._run(run_id)
        if bool(run.get("archived")) != bool(on):
            self.list.append("run.archived", run=run_id, by=by, body={"on": bool(on)})
        if on and run["state"] not in ENDED:
            try:
                await self.stop(run_id, by=by, how=how, source=f"archived by {by}",
                                why="it was put out of the list's way")
            except Exception as exc:
                # The run goes off the list whatever its terminal did. A run
                # that ended between reading it and stopping it, or a terminal
                # that will not answer, must not leave the person with an error
                # and the run still in front of them.
                log.warning("could not stop %s while archiving it: %s", run_id, exc)
        elif on and session_alive(self.p.terminals.folder(run_id)):
            self.list.append("run.stop-requested", run=run_id, by=by, body={
                "how": "stopped", "durable": True,
                "why": "it was archived after it ended, and its terminal was still there"})
            await self._close_left_over(run_id)
        return self._run(run_id)

    async def _close_left_over(self, run_id: str) -> bool:
        """Close the terminal of a run that has ended but whose holder is still there.

        Reached only through the run's own folder: its holder's own socket,
        which answers only for that holder. Nothing is matched by name or
        pattern and no process id is signalled, so nothing but this run's own
        terminal can be touched. False when there is no holder to reach.
        """
        terminal = self.p.terminals.get(run_id) or await self.p.terminals.adopt(run_id)
        if terminal is None:
            return False
        terminal.on_exit = self._on_exit
        self.list.append("run.close-resumed", run=run_id, body={
            "holder": terminal.holder_pid,
            "why": "the run had ended and was asked to stay ended, and its terminal was still open"})
        self._close(run_id, terminal)
        return True

    # -- the end ----------------------------------------------------------------------------

    async def _on_exit(self, terminal, info: dict) -> None:
        run_id = terminal.run_id
        self.p.terminals.forget(run_id)
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED:
            self._not_handed_over(run_id, "the run ended before its turn did")
            self.stopping.pop(run_id, None)
            self.forced.pop(run_id, None)
            self.switching.pop(run_id, None)
            self._unwatch_codex(run_id)
            return
        self.takeovers.pop(run_id, None)
        self._context.pop(run_id, None)
        self.p.questions.withdraw_run(run_id, "the run ended")
        code, sig = (info or {}).get("code"), (info or {}).get("signal")
        # Asked to end, by this program or by the one before it: never a crash
        # to start again from.
        how = self.stopping.pop(run_id, None) or run.get("close_wanted")
        forced = self.forced.pop(run_id, None)
        switching = self.switching.pop(run_id, None)
        if switching is not None and how is None:
            # It left because it was asked to, so it can start again the way
            # the person chose: on the API key (billing.py).
            self._relaunch(run_id, switching)
            return
        over = (info or {}).get("over_memory")
        if over and how is None:
            # Its holder ended it for holding more memory than a run may
            # (holder.Holder._watch, where there is no cgroup to hold it to).
            # Never started again: it would only grow to the same place.
            await self._end(run, how=OVER_MEMORY, code=code, sig=sig, forced=forced, why=over)
            return
        if how in (OVER_COST, API_ERROR):
            # Stopped at its cost cap (`costcap.CostCap`): never started again either.
            await self._end(run, how=how, code=code, sig=sig, forced=forced,
                            why=self.stopped_why.pop(run_id, None))
            return
        # The one rule for what an ended run is called, so the list, every
        # screen and what the person is told all say the same thing. A run
        # that was asked to end is done whatever number it gave on the way
        # out; the number itself is kept below either way.
        died_badly = ended_state(run, how or "exited", code, sig) == "failed"
        what = f"signal {sig}" if sig is not None else f"exit code {code}"
        # Gone with exit code 0 in the middle of its turn (`views.cut_off`): a failure to
        # carry on from, never a finish, and said as what it was rather than as a number.
        cut = how is None and cut_off(run, "exited") and sig is None and code in (0, None)
        if cut:
            what = "nothing asking it to, in the middle of its turn"
        resuming = run_id in self._codex_resuming
        self._codex_resuming.discard(run_id)
        if (died_badly and run.get("billing_resuming")
                and agents.engine_of(run.get("engine")) == "codex"):
            # `codex resume` on the key would not even start. Starting it again
            # the way a crash is would start a new conversation with nobody
            # having said so, so the person is asked instead, and the run
            # waits with its checkout exactly as it was.
            self.list.append("codex.resume-failed", run=run_id, body={
                "why": f"codex resume ended with {what}", "code": code, "signal": sig})
            self._offer_fresh(run_id, f"codex resume ended with {what} before its first turn")
            return
        if died_badly and resuming:
            # Its conversation could not be opened again. Starting it again
            # the way a crash is would only fail the same way, and a fresh
            # Codex would not know what the run did, so it ends, saying so.
            self.list.append("codex.resume-failed", run=run_id, body={
                "why": f"Codex would not open its earlier conversation (codex resume ended "
                       f"with {what}), so no new one was started in its place",
                "code": code, "signal": sig})
            await self._end(run, how=how, code=code, sig=sig, forced=forced,
                            why=f"could not be carried on: Codex would not open its earlier "
                                f"conversation (codex resume ended with {what}), and no new "
                                f"one was started in its place")
            return
        if (died_badly and run["kind"] == "agent" and run.get("session_id")
                and int(run.get("restarts") or 0) < self.s.restarts):
            self.list.append("run.restarted", run=run_id, body={
                "why": f"it stopped by itself with {what}", "code": code, "signal": sig})
            self._spawn(self.launch(run_id, resume=True))
            return
        await self._end(run, how=how, code=code, sig=sig, forced=forced,
                        why=CUT_OFF_WHY if cut else None)

    def _sweeps(self, run: dict[str, Any], died_badly: bool) -> bool:
        """Whether a run's end lands what it left: an agent's, in a repository, between turns.

        Between turns includes a turn that ended paused, on a command or a helper it had
        started in the background (`views.between_turns`): its report is written, and only
        what it is waiting on is not. Until 29 November 2026 only a run at rest counted, so
        run 60305efe, paused on a leftover background shell after its final report, was
        stopped with its commit kept off main.
        """
        return (self._lands_at_end(run) and not died_badly and between_turns(run))

    def _lands_at_end(self, run: dict[str, Any]) -> bool:
        """An agent's run in a repository that saves its work to a branch."""
        return (run["kind"] == "agent" and bool(run.get("repo")) and bool(run.get("cwd"))
                and bool(self.s.space(run["space"]).repo))

    async def _end(self, run: dict[str, Any], *, how: str | None, code: Any, sig: Any,
                   forced: str | None, why: str | None = None) -> None:
        """Call a run whose process has gone ended, saying what it left behind."""
        run_id = run["id"]
        self._unwatch_codex(run_id)
        # Its boxes go first, done, failed or stopped, before anything else is read or said.
        await self._shred_boxes(run)
        self._not_handed_over(run_id, "the run ended before its turn did")
        self._never_heard(run_id)
        died_badly = ended_state(run, how or "exited", code, sig) == "failed"
        if run["kind"] == "shell" and self.s.space(run["space"]).repo and run.get("repo"):
            await self._land(run, driving=False)
        # What the run leaves behind is read here, before it is called anything,
        # because that is the whole question: "done" means committed and on
        # main, and a checkout that still holds work says it was not.
        leaves = await self.what_is_left(run)
        sweeps = self._sweeps(run, died_badly)
        # Committed after its last landing, or left in its tree, by a run that had
        # finished its turn: that is its work, and it is landed now, by the same
        # landing, rather than reported as lost (docs/landing-architecture.md, step 3).
        # Its uncommitted tree only when it was at rest: a run paused on something in
        # the background, or one that broke in the middle of a turn, may have half a
        # file written, and half a change does not go to main unasked.
        #
        # What it committed is landed whatever stopped it (Petar, 29 November 2026): a
        # commit is work the run meant, and a run that ends with commits off main is
        # reported unfinished only once landing them has been tried and has failed,
        # saying why. No run is left to hand a collision back to, so a collision goes
        # straight to Rouh's merge pass, which keeps both sides.
        whole = sweeps and delivered(run)
        commits = int(leaves.get("unsaved") or 0) > 0 and self._lands_at_end(run)
        land_why = ""
        if (whole and leaves.get("dirty")) or commits:
            self.list.append("work.swept", run=run_id, body={
                "dirty": bool(leaves.get("dirty")), "unsaved": leaves.get("unsaved"),
                **({} if whole else {"commits_only": True}),
                "why": ("its turn had ended" if whole else
                        "its turn had ended, paused on " + ", ".join(run.get("waiting_on") or [])[:200]
                        if sweeps else ("it was stopped in the middle of a turn" if how == "stopped"
                                       else f"it ended ({how or 'exited'}) in the middle of a turn"))})
            await self._land(run, driving=False, commits_only=not whole, merge=True, tell=False)
            leaves = await self.what_is_left(run)
            if leaves.get("unsaved"):
                land_why = str((self.views.runs.get(run_id) or {}).get("land_reason") or "")
        if sweeps:
            # Its own checkout of Rouh's code, beside it, is landed by the same rule.
            await self._land_beside(run)
        left = work_left({**leaves, "target": run.get("target")})
        state = ended_state(run, how or "exited", code, sig, left)
        self.list.append("run.ended", run=run_id, body={
            # A run the clock cleaned up with all its work on main is over and
            # not a failure (5cf20ca4, 0b4e1d37 on 2 November 2026).
            "how": how or "exited", "code": code, "signal": sig,
            # Nor is one somebody stopped: whoever asked knows, and nothing is reported of it.
            "ok": state == "done" or (state in ("reaped", "stopped") and not left),
            # Whether any of its work is really on main, and what is still not.
            "saved": bool(run.get("landed")), "target": run.get("target"), **leaves,
            **({"forced": forced} if forced else {}), **({"why": why} if why else {}),
            # Its commits were tried at its end and would not land: what the landing said.
            **({"land_reason": land_why[:400]} if land_why else {}),
            # Its change is being written again by a fresh run (``_redo``), which is what is said.
            **({"redone_as": run["redone_as"]} if run.get("redone_as") else {}),
            # Not a turn to report: the run is carried on to fix what a check refused, or the
            # landing mends the refusal by itself on its next try (Rouh reports neither as over).
            **({"sent_back": True} if run_id in self.carried_to_fix
               or (land_why and self.repairable({"reason": land_why})) else {})})
        if left and leaves.get("unsaved") and land_why:
            left = f"{left}: landing them was tried as it ended and failed, because {land_why[:300]}"
        # Stopped on purpose - asked of this program by the person, by Rouh or by its own tidying,
        # or sent a stopping signal from outside, the way one run stops another - is no news for
        # the phone: whoever stopped it knows, what it left stays in its checkout for the tidying,
        # and Rouh settles the rest itself (`rouh/one_jobs.py`, ``_settle_left``). Petar, 20
        # December 2026, of run 7975441e, stopped because he had stopped that work: "I shouldn't
        # receive that message."
        on_purpose = (how not in (None, "exited", "lost", "failed-to-start", OVER_MEMORY,
                                  API_ERROR, "codex-error", "reaped")
                      or (how is None and stopped(sig, code)))
        if run.get("redone_as"):
            # Not lost and not the person's: a fresh run writes the change again, and Rouh says so
            # once, from the entry that started it (``work.redone``).
            pass
        elif on_purpose and (state in ("unfinished", "failed") or (state == "stopped" and left)):
            self.list.append("work.unfinished", run=run_id, body={
                "why": (left or "it was stopped")[:400], "on_purpose": True, "told": False})
        elif state == "reaped" and left:
            # Cleaned up on the clock with its work not on main: that work is
            # in its checkout, which is kept, and somebody has to know.
            self.p.tell(run_id, f"{run['title']} was stopped after "
                                f"{hours(self.s.run_lifetime)} with nothing happening, "
                                f"and {left}.", reason="reaped")
        elif state == "unfinished" and (run_id in self.carried_to_fix
                                        or self.repairable({"reason": land_why})):
            # Not the person's: the run is carried on to fix what a check refused, or landing
            # mends it by itself on its next try (``land_stranded``). Written down, not said.
            self.list.append("work.unfinished", run=run_id, body={
                "why": left[:400], "carried_on": run_id in self.carried_to_fix, "told": False})
        elif state == "unfinished":
            self.p.tell(run_id, f"{run['title']} ended unfinished: {left}.", reason="unfinished")
        elif state == "lost":
            # Never silent: it says what killed it, and what of its work is left.
            self.p.tell(run_id, f"{run['title']} was lost"
                                + (f": {why}" if why else "") + (f", and {left}." if left else "."),
                        reason="lost")
        elif died_badly and why == CUT_OFF_WHY:
            self.p.tell(run_id, f"{run['title']} stopped part way through: {why}"
                                + (f", and {left}." if left else "."), reason="failed")
        elif died_badly and why:
            self.p.tell(run_id, f"{run['title']} {why}.", reason="failed")
        elif died_badly:
            # Plain words first, what it left and what to do; the code last, for whoever helps
            # (item 15 of task 197-09).
            self.p.tell(run_id, f"{run['title']} stopped with an error before it finished. "
                                + (f"Its work is not lost: {left}. " if left else "")
                                + "Open the run to see its last words, or start it again. ("
                                + (f"signal {sig}" if sig is not None else f"exit code {code}")
                                + ", for whoever helps.)",
                        reason="failed")
        self._spawn(self._tidy(run_id))
        self.p.scheduler.wake()

    # -- tidying away checkouts ---------------------------------------------------------------

    #: A scratch run's folder is kept this long after the run ends, for looking at.
    SCRATCH_KEEP = 7 * 24 * 3600.0

    async def _tidy(self, run_id: str) -> None:
        """``_tidy_once``, never twice at the same time for one run.

        A run's own end tidies it and so does the scheduler's sweep, and when
        the two overlap - a run lost as the program comes back, with the sweep
        starting beside it - both found the checkout there and both wrote it
        down as removed.
        """
        if run_id in self._tidying:
            return
        over = self._tidying[run_id] = asyncio.Event()
        try:
            await self._tidy_once(run_id)
        finally:
            del self._tidying[run_id]
            over.set()

    async def _tidied(self, run_id: str) -> None:
        """Wait until nothing is taking this run's checkout away.

        On 27 December 2026 a message sent to a run the moment it ended was lost this way: the
        run was started again in the checkout its own end was still removing, died with it, and
        was started once more without the message.
        """
        over = self._tidying.get(run_id)
        if over is not None:
            await over.wait()

    def _going_again(self, run_id: str) -> bool:
        """Whether a run being tidied was carried on meanwhile, so its checkout stays."""
        return (self.views.runs.get(run_id) or {}).get("state") not in ENDED

    async def _tidy_once(self, run_id: str) -> None:
        """Take an ended run's checkout away once nothing in it is unsaved.

        A workspace run's checkout is a whole copy of the workspace, so it goes
        as soon as the run has ended with everything on main; carrying the run
        on later makes a fresh one. One that still holds commits not on main,
        or changes never committed, is kept, and the list says why, so a
        person can decide what becomes of them. Nothing is ever landed here:
        a run stopped half-way does not put half its work on main. A scratch
        run's folder is kept a week, for looking at. A run in a folder added
        as it is leaves only its own files beside it, and they go as it ends.
        """
        from .listfile import epoch

        run = self.views.runs.get(run_id)
        if not run or run["state"] not in ENDED or run.get("checkout") in ("removed", "kept"):
            return
        cwd = run.get("cwd")
        if not cwd:
            return
        try:
            if run.get("repo"):
                if not os.path.isdir(cwd):
                    return
                status = await self.docs.status(cwd, space=run["space"], target=run.get("target"),
                                                branch=run.get("branch"), flow=run.get("flow"),
                                                landed_head=run.get("landed_head"))
                if not status.get("ok") or not status.get("exists", True):
                    return
                if self._going_again(run_id):
                    return
                if status.get("dirty") or status.get("unsaved"):
                    why = ("it has changes that were never committed" if status.get("dirty")
                           else f"it has {status['unsaved']} commit(s) that are not on main")
                    self.list.append("checkout.kept", run=run_id, body={"cwd": cwd, "why": why})
                    return
                self._keep_debug_log(run_id, run.get("own") or f"{cwd}/.one")
                await asyncio.to_thread(self._keep_proof, run)
                if self._going_again(run_id):
                    return
                got = await self.docs.remove(cwd, run.get("branch"), space=run["space"])
                gone = cwd
            else:
                # The run's own folder goes. In a folder added as it is, that
                # is the one beside it: the person's folder itself never goes
                # (D43), and may be gone already, which left the run's own
                # folder behind for good on 15 September (D44).
                own = run.get("own") or f"{cwd}/.one"
                gone = os.path.dirname(own)
                if not os.path.isdir(gone):
                    return
                ended = epoch(run["ended_at"]) if run.get("ended_at") else time.time()
                if run.get("flow") != "in place" and time.time() - ended < self.SCRATCH_KEEP:
                    return
                self._keep_debug_log(run_id, own)
                await asyncio.to_thread(self._keep_proof, run)
                if self._going_again(run_id):
                    return
                got = await self.docs.remove_folder(gone, space=run["space"])
            if got.get("ok"):
                self.list.append("checkout.removed", run=run_id, body={"cwd": gone})
        except Exception:
            log.exception("could not tidy away run %s's checkout", run_id)

    def _proof_since(self, run: dict[str, Any]) -> float:
        from .listfile import epoch

        at = run.get("started_at") or run.get("requested_at")
        try:
            return float(epoch(at)) if at else 0.0
        except Exception:  # noqa: BLE001 - every picture of the checkout, rather than none
            return 0.0

    def _keep_proof(self, run: dict[str, Any]) -> None:
        """What the run saw, its pictures and the screens its design check covered, outlive its
        checkout (`one/proof.py`), for Rouh's run_pictures and run_screens."""
        from . import proof

        cwd = run.get("cwd")
        if cwd:
            proof.keep(cwd, self.p.terminals.folder(run["id"]) / proof.KEPT, self._proof_since(run))

    def proof(self, run_id: str) -> dict[str, Any]:
        """What the run saw: from its checkout while it is there, else from what was kept."""
        from . import proof

        run = self.views.runs.get(run_id)
        if not run:
            raise RunError(f"there is no run {run_id!r}")
        cwd = run.get("cwd") if run.get("checkout") != "removed" else None
        return proof.read(cwd, self.p.terminals.folder(run_id) / proof.KEPT, self._proof_since(run))

    def _keep_debug_log(self, run_id: str, own: str) -> None:
        """Claude Code's own debug log, when there is one, outlives the checkout.

        It is the only record of what Claude Code did with its hooks, and on
        14 September the one that would have explained a missed hook went
        with its checkout.
        """
        source = Path(own) / "claude-debug.log"
        if not source.is_file():
            return
        try:
            shutil.copyfile(source, self.p.terminals.folder(run_id) / "claude-debug.log")
        except OSError as exc:
            log.warning("could not keep run %s's debug log: %s", run_id, exc)

    async def tidy_sweep(self) -> None:
        """Every ended run whose checkout is still there. The scheduler calls this now and then."""
        await self.boxes_sweep()
        try:
            await self.leftovers_sweep()
        except Exception:
            log.exception("clearing the copies beside ended runs failed; carrying on")
        try:
            await self.chat_checkouts_sweep()
        except Exception:
            log.exception("clearing the chats' landed checkouts failed; carrying on")
        try:
            await self.land_stranded()
        except Exception:
            log.exception("landing stranded work again failed; carrying on")
        for run in list(self.views.runs.values()):
            if (run["state"] in ENDED and run.get("left") and run.get("checkout") == "kept"
                    and run.get("cwd")):
                await self._settle(run)
            if (run["state"] in ENDED and run.get("cwd")
                    and run.get("checkout") not in ("removed", "kept")):
                await self._tidy(run["id"])

    async def leftovers_sweep(self) -> dict:
        """The copies runs made beside their checkouts, cleared once their run has ended
        (`one/leftovers.py`): 162 GB of them filled the machine's disk on 5 December 2026."""
        from . import leftovers

        runs = list(self.views.runs.values())
        checkouts = {Path(r["cwd"]).name for r in runs if r.get("cwd")}
        open_ = {str(r["id"])[:8] for r in runs if r.get("state") not in ENDED}
        if not hasattr(self, "_leftovers_skip"):
            self._leftovers_skip: set[str] = set()
        return await asyncio.to_thread(leftovers.sweep, Path(self.s.runs_dir),
                                       self.s.data / "leftovers", checkouts, open_,
                                       self._leftovers_skip)

    async def chat_checkouts_sweep(self) -> dict:
        """Chats' own checkouts of the workspace whose work is all on main, removed (`claude_live`,
        Petar, 9 December 2026); the ones a live chat holds are its own to remove."""
        from . import claude_live

        pool = getattr(self.p, "_claude_live", None)
        in_use = pool.checkouts_in_use() if pool is not None else set()
        return await claude_live.sweep_chat_checkouts(self.s, self.docs, in_use)

    async def _settle(self, run: dict[str, Any]) -> None:
        """A run called unfinished whose work is on its target after all: say so, quietly.

        The record only, never the phone: the person was told once already, and
        what they were told turned out not to be so. Runs 5979a8ce, 9cac1ec6,
        f2f3d5ad and f18345b8 were kept as "never reached main" with every byte
        of their work on main (docs/landing-architecture.md); this is what puts
        them right once the reading of what is left is exact, and what puts
        right any run whose work reaches main some other way later.
        """
        leaves = await self.what_is_left(run)
        if not leaves or leaves.get("dirty") or leaves.get("unsaved"):
            return
        self.list.append("run.settled", run=run["id"], body={
            "why": "everything it committed is on its target", **leaves})
        await self._tidy(run["id"])

    # -- after a restart ----------------------------------------------------------------------

    async def adopt_all(self) -> None:
        """Reconnect to every run that was going when the program stopped."""
        opened = list(self.views.open_runs())
        # The list is read once for all of them. It is read before the program
        # tells systemd it is up, and once for each run it came to over a
        # minute with 35 runs open on 30 September 2026, against systemd's 90
        # seconds to start: one more pass each and the deploy failed.
        wanted = {run["id"] for run in opened}
        entries: dict[str, list[dict[str, Any]]] = {run_id: [] for run_id in wanted}
        went: list[dict[str, Any]] = []
        for entry in self.list.read(kinds=ADOPT_KINDS | PROGRAM_KINDS):
            if entry.get("kind") in PROGRAM_KINDS:
                went = (went + [entry])[-3:]
            elif entry.get("run") in wanted:
                entries[entry["run"]].append(entry)
        cause = why_program_went(went)
        for run in opened:
            run_id = run["id"]
            if run["state"] == "queued":
                continue
            with contextlib.suppress(OSError):
                self.keys[run_id] = (self.p.terminals.folder(run_id) / "hook.key").read_text().strip()
            if run.get("session_id"):
                self._session_seen.add(run_id)
            # What was decided before the restart, so a call that opened then
            # and closes now is not taken for one the program never saw.
            for entry in entries[run_id]:
                if entry.get("kind") in ("tool.opened", "permission.decided"):
                    self._mark_decided(run_id, (entry.get("body") or {}).get("call"))
            terminal = await self.p.terminals.adopt(run_id)
            wanted = run.get("close_wanted")
            if terminal is not None:
                terminal.on_exit = self._on_exit
                self.list.append("run.adopted", run=run_id, body={"holder": terminal.holder_pid})
                if wanted:
                    # Asked to end before the restart, and it had not yet: the
                    # stop the last program did not live to finish, finished.
                    self.stopping[run_id] = wanted
                    self.p.questions.withdraw_run(run_id, "the run is being stopped")
                    self.list.append("run.close-resumed", run=run_id, body={
                        "holder": terminal.holder_pid, "how": wanted,
                        "why": "it was asked to end before the program restarted"})
                    self._close(run_id, terminal)
                    if run["state"] == "saving":
                        self._spawn(self._land_again(run_id))
                    continue
                self._messages_left(run, terminal, entries[run_id])
                if self.unheard_in(entries[run_id]):
                    self._unheard[run_id] = self.unheard_in(entries[run_id])
                if agents.engine_of(run.get("engine")) == "codex":
                    self._watch_codex(run_id)
                if run["state"] == "saving":
                    self._spawn(self._land_again(run_id))
                continue
            asked = self.views.questions.get(run.get("question") or "") or {}
            if asked.get("open") and asked.get("kind") == billing.ASK_FRESH:
                # Paused on whether to start fresh on the key, with no Codex
                # left to adopt: that is how it was left, and still is.
                continue
            info = read_exit(self.p.terminals.folder(run_id))
            unheard = self.unheard_in(entries[run_id]) if not wanted else ""
            if unheard:
                # It was being carried on with a message it was never given: how its last
                # process ended says nothing of this one.
                self._unheard[run_id], info = unheard, None
            if info is not None and (wanted or not still_waiting(run)):
                self.list.append("run.ended", run=run_id, body={
                    "how": wanted or "exited", "code": info.get("code"),
                    "signal": info.get("signal"), "while": "the program was away"})
            elif wanted:
                # Asked to end, and its terminal is gone: ended, as asked. Never
                # started again, which is what a terminal lost by itself gets.
                self.list.append("run.ended", run=run_id, body={
                    "how": wanted, "code": None, "signal": None,
                    "while": "the program was away",
                    "why": "it was asked to end, and its terminal was gone when the program came back"})
            elif (run["kind"] == "agent" and run.get("session_id")
                    and int(run.get("carried") or 0) < self.s.carry_ons):
                # Its terminal's holder went while the program was away and
                # left no exit.json, so it was killed from outside rather than
                # ending by itself: on the server once (14 September), and in
                # the containers every time a deploy restarts the worker
                # container, which takes every holder and run with it. Its
                # conversation and its checkout are still there, so it is
                # carried on from them, and it is not counted against the
                # restarts a crash gets: until 3 November 2026 it was, so three
                # deploys inside four minutes that morning left four runs
                # "lost", with no word anywhere of what had killed them.
                self.list.append("run.restarted", run=run_id, body={
                    "why": f"its process went down with the program ({cause}), and it was carried on",
                    "with_program": True, "cause": cause})
                self._spawn(self.launch(run_id, resume=True,
                                        prompt=unheard or agents.CARRIED_ON.format(why=cause)))
            else:
                # Lost, and said why, through the same end as every other run,
                # so what it left is read and the person is told.
                if run["kind"] != "agent" or not run.get("session_id"):
                    why = (f"it went down with the program before it had a conversation "
                           f"to carry on; {cause}")
                else:
                    times = int(run.get("carried") or 0) + 1
                    why = (f"it went down with the program "
                           f"{'once' if times == 1 else f'{times} times'} and was not started "
                           f"again; the last time, {cause}")
                self._spawn(self._end(run, how="lost", code=None, sig=None, forced=None, why=why))
        # Runs that ended but were asked to stay ended, whose terminal is
        # still there: closed the same way, through their own holder's socket.
        for run in list(self.views.runs.values()):
            if (run["state"] in ENDED and run.get("close_wanted")
                    and session_alive(self.p.terminals.folder(run["id"]))):
                await self._close_left_over(run["id"])
        self.p.questions.withdraw_stale("the program restarted, and the run asked again if it still needed to")

    #: How long the program, going away, waits for the runs it is stopping to
    #: be gone. Inside the 20 seconds systemd gives it (TimeoutStopSec).
    SHUTDOWN_GRACE = 10.0

    async def _finish_closing(self) -> None:
        """Wait for every run being asked to end to be gone, before the program goes.

        A deploy restarts the program, and a stop still asking when it does
        was cancelled with everything else, leaving the run going with nobody
        asking any more. So the program waits for each one to end, for as long
        as it has. One that has not ended by then is handed to its holder with
        SIGTERM, which the holder follows with SIGKILL ten seconds later by
        itself, with or without a program. Either way the stop stands on the
        list, and the program that comes back finishes whatever is left.
        """
        pending = {run_id: t for run_id, t in self.closing.items() if not t.done()}
        if not pending:
            return
        log.info("waiting for %d run(s) being stopped to end", len(pending))
        await asyncio.wait(pending.values(), timeout=self.SHUTDOWN_GRACE)
        for run_id, task in pending.items():
            if task.done():
                continue
            terminal = self.p.terminals.get(run_id)
            if terminal is not None:
                log.warning("run %s had not ended as the program stopped; its holder ends it",
                            run_id)
                self.forced[run_id] = "SIGTERM"
                with contextlib.suppress(Exception):
                    await terminal.signal(signal.SIGTERM)
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    async def close(self) -> None:
        await self._finish_closing()
        for watcher in list(self.watchers.values()):
            await watcher.stop()
        self.watchers.clear()
        for task in list(self._tasks):
            task.cancel()
        for task in list(self._tasks):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
