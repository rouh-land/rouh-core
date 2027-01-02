"""Which runs the program ends, puts away and forgets by itself: idle, still, paused, done.

:class:`RunRetirement` is one part of :class:`one.scheduler.Scheduler`, whose
loop calls each of these on its tick, in its own order, and which keeps what
they remember between ticks. What ends here ends the same way as anything a
person ends (``runs.Runs``), and an idle run that still holds work is never
closed (``Runs.holds_work``). Closing a run because memory is short is not
here: it reads the same figure as the gate on starting one, and stays beside it.
"""
from __future__ import annotations

import logging
import time

from rouh import browser_handoff

from .listfile import epoch
from .runs import hours
from .views import ENDED, REAPED

#: The scheduler's own log: these lines are its decisions, and are read under its name.
log = logging.getLogger("one.scheduler")


class RunRetirement:
    """The scheduler's sweeps over runs that are over, still or paused."""

    async def close_idle(self) -> None:
        """Close runs of Claude Code that finished and have sat unwatched for a while.

        Off by default since D49: every run stays open until the person closes
        it. ``ONE_IDLE_CLOSE`` still sets a time, for a machine with less memory.
        """
        if self.s.idle_close <= 0:
            return
        now = time.time()
        for run in list(self.p.views.runs.values()):
            if run["kind"] != "agent" or run["state"] != "idle":
                continue
            if run.get("watchers") or run.get("driver") or self.p.runs.pending.get(run["id"]):
                continue
            if now - epoch(run["last_at"]) < self.s.idle_close:
                continue
            holding = await self.p.runs.holds_work(run)
            if holding:
                # Closing it would throw that work away. Said out loud, so that
                # a run which is never closed is as easy to explain as one that is.
                log.info("not closing idle run %s: %s", run["id"], holding)
                continue
            log.info("closing run %s: idle and unwatched, and it holds nothing "
                     "that is not on %s", run["id"], run.get("target") or "main")
            try:
                await self.p.runs.stop(run["id"], by="program", how="closed-idle",
                                       source="the scheduler's idle sweep")
            except Exception:
                log.exception("could not close idle run %s", run["id"])

    # -- garbage collection (fr_61710d502d1c) -----------------------------------------
    #
    # Petar, 5 October 2026: "Every run that was successful should have a green
    # status and be archived. The Claude code and all its sub-processes and
    # browsers should be closed after 6 hours." Two sweeps, on this loop
    # because it is the one already running when nothing else is.
    #
    # Stopping a run is what closes everything it started: its holder empties
    # the run's own cgroup (``holder.py``), which no process in it can escape,
    # however it detached, so a Playwright MCP and every Chromium behind it go
    # with the Claude Code that started them. What escaped the box altogether
    # is the reaper's (``reaper.py``).

    #: The most runs archived in one pass, so the first pass after this landed,
    #: with every run that ever ended done to put away, is a trickle of list
    #: entries rather than a flood to every screen at once.
    ARCHIVE_BATCH = 20

    async def close_overdue(self) -> None:
        """Stop every run that nothing has happened in for longer than a run may sit.

        Petar, 30 October 2026: "the 6h limit should be after the run has
        completed and has not been moving ... not 6h after the run has
        started". So the limit is counted from the run's last activity
        (``last_at``): every tool call opened or closed, a sub-agent's as much
        as its own, a turn ended or woken, a background command or monitor
        reporting back, a message said to it. A run that is working is never
        stopped by this, however long it has been going; only one that has
        been still for the whole of ``run_lifetime`` is. It ends ``reaped``
        (``views.ended_state``), which every screen calls Cleaned up: not a
        success and not a crash. Its checkout is kept if it holds anything,
        and the run is not archived, so it stays in view to be looked at.

        Two waits, both short. A run saving its work is landing it on main this
        instant, and a run a person has taken over is in their hands; either is
        stopped the moment that is over.
        """
        limit = self.s.run_lifetime
        if limit <= 0:
            return
        now = time.time()
        runs = self.p.runs
        for run in list(self.p.views.runs.values()):
            if run["kind"] != "agent" or run["state"] in ENDED or run["state"] in ("queued", "saving"):
                continue
            if self.p.terminals.get(run["id"]) is None or runs.launching(run["id"]):
                continue  # no process to be alive, or one being started this instant
            if run["id"] in runs.stopping or run["id"] in runs.takeovers:
                continue
            if self.s.archive_after >= 0 and self.succeeded(run, now, batch=False):
                # A success past the limit is put away as a success, green,
                # by ``archive_succeeded``, never cleaned up as if it were
                # stuck. On the day this shipped every run that had finished
                # well and sat at its prompt for more than six hours was both.
                continue
            since = (run.get("last_at") or run.get("launched_at") or run.get("started_at")
                     or run["requested_at"])
            if now - epoch(since) < limit:
                continue
            log.info("cleaning up run %s: nothing has happened in it for %s",
                     run["id"], hours(now - epoch(since)))
            try:
                await runs.stop(run["id"], by="program", how=REAPED,
                                source="the scheduler's run lifetime")
            except Exception:
                log.exception("could not clean up run %s", run["id"])

    async def end_stale_pauses(self) -> None:
        """See to every paused run nothing is waking: finished, waiting, or to be woken.

        A run that ended a turn on what it started is working, and is left alone while anything at
        all happens in it. Once it is quiet:

        - its closing words are its finished report and only its own commands still run: it is over
          after ``pause_silence_commands``, saved and reported as done (``Runs.end_stale_pause``);
        - nothing is half written and it waits on its own commands: it is waiting for something
          outside, and its chat is told once (``Runs.say_waiting``); with all it made on main it is
          also no longer counted as at work;
        - nothing has woken it for ``pause_silence``: it is woken to look for itself
          (``Runs.wake_waiting``), and only after ``pause_wakes`` of those in a row is its turn
          called over.

        The person's own session is never written to: its turn is only called over.
        """
        limit = self.s.pause_silence
        if limit <= 0:
            return
        now = time.time()
        runs = self.p.views.runs
        self._looked_left = {k: v for k, v in self._looked_left.items() if (runs.get(k) or {}).get("waiting_on")}
        for run in list(runs.values()):
            run_id = run["id"]
            if run["kind"] != "agent" or run["state"] in ENDED or not run.get("waiting_on"):
                continue
            if run_id in self.p.runs.stopping or run_id in self.p.runs.takeovers:
                continue
            silent = now - epoch(run["last_at"])
            short = self.s.pause_silence_commands
            finished = bool(run.get("commands_only") and run.get("paused_report") and 0 < short <= silent)
            try:
                if finished or (silent >= limit and (
                        run.get("interactive") or int(run.get("wakes") or 0) >= self.s.pause_wakes)):
                    log.info("run %s has waited %s on %s; ending its turn (%s)", run_id, hours(silent),
                             ", ".join(run["waiting_on"]), "its report is written" if finished else "nothing came")
                    await self.p.runs.end_stale_pause(run_id, silent_for=silent, finished=finished)
                elif run.get("interactive") or run.get("question"):
                    continue
                elif silent >= limit:
                    log.info("run %s has waited %s on %s; waking it", run_id, hours(silent),
                             ", ".join(run["waiting_on"]))
                    self.p.runs.wake_waiting(run_id, silent_for=silent)
                elif (run.get("commands_only") and not run.get("quiet")
                        and 0 < self.s.waiting_said_after <= silent
                        and now - self._looked_left.get(run_id, 0.0) >= 60):
                    # Asked of git at most once a minute for each run, not on every tick.
                    self._looked_left[run_id] = now
                    left = await self.p.runs.what_is_left(run)
                    if left and not left.get("dirty"):
                        self.p.runs.say_waiting(run_id, saved=not left.get("unsaved"))
            except Exception:
                log.exception("could not see to the pause of run %s", run_id)

    def succeeded(self, run: dict, now: float, *, batch: bool = True) -> bool:
        """Whether this run is a success the program should put away now.

        A run that ended **done** is one: its work is on main, or it had none,
        and nothing of it was left behind (``views.ended_state``). So is a run
        of Claude Code at its prompt whose last turn ended well
        (``succeeded_at``: landed and live, or nothing to save and nothing
        left) once ``archive_after`` has passed with nothing happening, nobody
        at its terminal and nothing waiting for it. The person's own session is
        theirs to close and is never put away open.

        ``batch`` False asks only whether it is a success at all, whatever the
        wait: ``close_overdue`` leaves those to this rather than reaping them.
        """
        if run.get("archived") or run.get("archive_settled"):
            return False
        if run["state"] == "done" or (run["state"] == "stopped" and not run.get("left")):
            # One somebody stopped is out of the way too, saying stopped; with work left it stays.
            return True
        if (run["state"] != "idle" or run["kind"] != "agent" or run.get("interactive")
                or not run.get("succeeded_at") or run.get("api_error") or run.get("stalled")):
            # A turn an API error cut off is never a success to put away, nor one that was called over
            # while it still waited for something.
            return False
        if batch and now - epoch(run["succeeded_at"]) < self.s.archive_after:
            return False
        if run.get("commands_left_at") and now - epoch(run["commands_left_at"]) < self.s.commands_left_wait:
            # Its turn ended on its own commands still running, and putting it away would end them.
            return False
        if batch and run.get("commands_left_at") and not run.get("left_asked"):
            # They still run: it is asked whether its work needs them (`archive_succeeded`), never closed
            # over them unasked. Run bb93d824, 25 December 2026, was, and nothing was left to wake it.
            return False
        if (run.get("question") or run.get("conflict") or run.get("watchers")
                or run.get("driver") or self.p.runs.pending.get(run["id"])
                or run["id"] in self.p.runs.takeovers):
            return False
        # Finished its turn by handing a step to the live browser: it is
        # waiting on the person, not done (rouh/browser_handoff.py).
        return browser_handoff.find(run.get("last_message")) is None

    def left_unasked(self, run: dict, now: float) -> bool:
        """Whether a finished run would be put away now but for a command it left running that it
        has not been asked about."""
        return (bool(run.get("commands_left_at")) and not run.get("left_asked")
                and self.p.terminals.get(run["id"]) is not None
                and self.succeeded({**run, "left_asked": True}, now))

    async def archive_succeeded(self) -> None:
        """Put away every run that succeeded: closed, green, and archived.

        A run open at its prompt is closed down the archive's own path, so it
        ends done, which is the green on every screen, and its checkout goes
        once nothing in it is unsaved. Archived is out of the way and not gone:
        "Archived too" in the program's list and "Show archived" in Rouh's
        bring it back, and a message to it carries it on and brings it back by
        itself (``Runs._unarchive``). A run somebody brought back is never put
        away again until it is started again (``archive_settled``).
        """
        if self.s.archive_after < 0:
            return
        now = time.time()
        done = 0
        for run in sorted(self.p.views.runs.values(), key=lambda r: r["requested_at"]):
            if done >= self.ARCHIVE_BATCH:
                return
            if self.left_unasked(run, now):
                self.p.runs.ask_left(run["id"])
                continue
            if not self.succeeded(run, now):
                continue
            done += 1
            if run["state"] not in ENDED:
                log.info("archiving run %s: its last turn ended well", run["id"])
            try:
                await self.p.runs.archive(run["id"], by="program", how="succeeded")
            except Exception:
                log.exception("could not archive run %s", run["id"])

    async def forget_due(self) -> None:
        """Forget every ended run whose person asked for it once it ended (`one forget
        --when-ended`), as soon as its wait after the end is over."""
        now = time.time()
        for run in list(self.p.views.runs.values()):
            after = run.get("forget_after")
            if after is None or run["state"] not in ENDED or not run.get("ended_at"):
                continue
            if now - epoch(run["ended_at"]) < after:
                continue
            try:
                await self.p.runs.forget(run["id"], by="program")
            except Exception:
                log.exception("could not forget run %s", run["id"])
