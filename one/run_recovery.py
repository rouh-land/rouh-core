"""A run that stopped short of its end, and how it is got going again or ended for what it is.

:class:`RunRecovery` is one part of :class:`one.runs.Runs`. It carries on a turn an API error cut
off, or stops the run as failed when trying again does not mend it; it keeps a run waiting for
something outside, wakes it, and ends its turn when what it waited for never came; and it finishes a
landing the program's own restart cut short, once no deploy is going (``deploy_settled``).

``Runs`` creates and owns every piece of state used here, and supplies the other parts' operations
(``_type_message``, ``_hand_to_prompt``, ``_end_turn``, ``_land``, ``what_is_left``, ``stop``). The
hooks, the scheduler and the program coming back are what call these methods.
"""
from __future__ import annotations

import asyncio
import contextlib
import fcntl
import json
import logging
import os
import time
from typing import Any

from . import agents
from .run_words import RunError
from .views import API_ERROR, ENDED

#: The runs' own log, whichever of their files a line is written from.
log = logging.getLogger("one.runs")


class RunRecovery:
    """The recovering of a run, on the same instance as the rest of ``Runs``."""

    # -- a turn an API error cut off ----------------------------------------------------

    async def _cut_off(self, run: dict[str, Any]) -> dict[str, str] | None:
        """The API error the run's transcript says its last turn ended on, or None."""
        if not run.get("transcript") or agents.engine_of(run.get("engine")) != "claude":
            return None
        try:
            records, why = await self.p.transcripts.whole_records(run)
        except Exception:  # noqa: BLE001 - a transcript that cannot be read is no error found
            log.exception("could not read run %s's transcript", run["id"])
            return None
        return agents.api_error_of(records) if not why else None

    async def api_error(self, run: dict[str, Any], payload: dict[str, Any]) -> None:
        """A turn ended on an API error rather than on the run being done with it.

        Claude Code sends StopFailure in place of Stop when the model call
        failed: a connection lost mid-response, an overloaded or failing
        server, a rate limit. The turn did not finish; what the run meant to
        do next was never done. So nothing is landed or reported as finished
        here. The run is written down as cut off (``agent.api-error``) and,
        when trying again can mend it, told to carry on after a wait that
        grows with each failure in a row (``Settings.api_retry_after``,
        ``carry_on_api_errors``). When the waits are used up, or the error is
        one a second try only repeats (a sign-in, billing, an unknown model),
        what it committed is landed and it is stopped as **failed**, with the
        error on it, so neither the person nor Rouh ever reads it as a success.

        Until 28 November 2026 this hook was not asked for at all. Run
        67bb6fe8 lost its connection at 08:00:16 in the middle of writing a
        page, nothing heard it, and half an hour later it was archived as
        succeeded with only its plan written.
        """
        run_id = run["id"]
        run = self.views.runs.get(run_id) or run
        if run["state"] in ENDED:
            return
        error = str(payload.get("error") or "unknown")
        words = agents.api_error_words(error, str(payload.get("last_assistant_message") or ""))
        details = payload.get("error_details")
        before = run.get("api_error") or {}
        tries = int(before.get("tries") or 0) + 1
        waits = tuple(self.s.api_retry_after)
        body: dict[str, Any] = {"error": error, "words": words[:400], "tries": tries,
                                "of": len(waits)}
        if details:
            body["details"] = agents.plain(json.dumps(details) if not isinstance(details, str)
                                           else details, 600)
        retryable = error in agents.API_ERRORS_RETRIED
        if run.get("interactive"):
            # The person's own session: they are at it, and decide.
            body["retry_in"] = None
        elif retryable and tries <= len(waits):
            wait = float(waits[tries - 1])
            if error == "rate_limit":
                wait *= max(1.0, float(self.s.api_rate_factor))
            body["retry_in"] = wait
        else:
            body["retry_in"] = None
            body["gave_up"] = True
            body["why"] = (f"its turns were cut off by an API error {tries} times in a row "
                           f"({words})" if retryable
                           else f"its turn was cut off by an API error that trying again "
                                f"would not mend ({words})")[:400]
        self.list.append("agent.api-error", run=run_id, by="run", body=body)
        if body.get("gave_up"):
            self._spawn(self._api_give_up(run_id, body["why"]))
        self.p.scheduler.wake()

    async def carry_on_api_errors(self) -> None:
        """Tell every run an API error cut off, whose wait is over, to carry on.

        Driven by the scheduler, so a wait outlives a restart of the program:
        the wait is on the run (``api_error.retry_at``), not in a timer here.
        """
        now = time.time()
        for run in list(self.views.runs.values()):
            api = run.get("api_error")
            if (not api or api.get("gave_up") or api.get("retry_at") is None
                    or run["state"] in ENDED or now < float(api["retry_at"])):
                continue
            run_id = run["id"]
            if (run_id in self.stopping or run_id in self.takeovers or run.get("question")
                    or run_id in self._typing or self.launching(run_id)):
                continue
            terminal = self.p.terminals.get(run_id)
            if terminal is None:
                continue
            if run["state"] not in ("idle",):
                # Something else moved it on already - a message the person
                # typed, a helper reporting: no carry-on is needed on top.
                self.list.append("agent.api-retry", run=run_id, body={
                    "tries": api.get("tries"), "skipped": f"it was {run['state']} already"})
                continue
            of = len(tuple(self.s.api_retry_after))
            text = agents.api_carry_on(api.get("words") or api.get("error") or "unknown",
                                       int(api.get("tries") or 1), of)
            self.list.append("agent.api-retry", run=run_id, body={"tries": api.get("tries")})
            self._spawn(self._type_message(run_id, terminal, text, by="program",
                                           via="after an API error"))

    async def _api_give_up(self, run_id: str, why: str) -> None:
        """Stop a run whose turns an API error keeps cutting off, as failed, saying why.

        What it committed is landed first, as a run's commits always are; what
        it left uncommitted stays in its checkout, which is kept, and its end
        says so. Half a turn is never committed for it.
        """
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED:
            return
        if self.s.space(run["space"]).repo and run.get("repo") and run.get("cwd"):
            with contextlib.suppress(Exception):
                leaves = await self.what_is_left(run)
                if leaves.get("unsaved"):
                    await self._land(run, driving=False)
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED:
            return
        self.stopped_why[run_id] = f"stopped: {why}"
        try:
            await self.stop(run_id, by="program", how=API_ERROR,
                            source="the program, after API errors", why=why)
        except RunError:
            pass

    # -- a run waiting for something outside ----------------------------------------------------
    #
    # Petar, 25 December 2026: "what are those messages?" Run bb93d824 was waiting for a release
    # behind an hour of GitHub's tests. Three minutes into each wait its turn was called over, which
    # put a "Stopped ... It did not finish" card with a shell command in it into his chat, three
    # times; and two hours after the last one the run was put away as a success, which ended the
    # command it waited on, so nothing ever woke it. A run whose closing words are not its finished
    # report is waiting, not over: it stays open, its chat is told once, and it is woken.

    def say_waiting(self, run_id: str, *, saved: bool) -> None:
        """A paused run has gone quiet with nothing half written: its chat hears so once, and it is
        at rest when all it made is on main."""
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED or not run.get("waiting_on") or run.get("quiet"):
            return
        self.list.append("agent.waiting", run=run_id, body={
            "for": agents.waited_for(run["waiting_on"]), "say": not run.get("waiting_said"),
            "saved": saved})
        self.p.scheduler.wake()

    def wake_waiting(self, run_id: str, *, silent_for: float) -> None:
        """Ask a run nothing has woken for too long to look for itself, and carry on."""
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED or not run.get("waiting_on"):
            return
        minutes = max(1, int(silent_for // 60))
        text = agents.still_waiting(run["waiting_on"], minutes)
        # Written before it is typed, so one that is not taken is tried again a whole wait later.
        self.list.append("agent.woken", run=run_id, body={
            "for": agents.waited_for(run["waiting_on"]), "minutes": minutes})
        if self.pending.get(run_id):
            text = "\n\n".join([text, *self.pending.pop(run_id)])
        self._spawn(self._hand_to_prompt(run_id, text, why="a look at what it waits for"))

    def ask_left(self, run_id: str) -> None:
        """Ask a finished run whether the command it left running matters, before it is put away."""
        run = self.views.runs.get(run_id)
        if run is None or run["state"] != "idle":
            return
        names = run.get("commands_left_for") or []
        self.list.append("agent.woken", run=run_id, body={
            "for": agents.waited_for(names), "minutes": int(self.s.commands_left_wait // 60), "left": True})
        self._spawn(self._hand_to_prompt(run_id, agents.left_running(names), why="a command it left running"))

    async def end_stale_pause(self, run_id: str, *, silent_for: float, finished: bool = False) -> None:
        """A paused run whose turn is over after all.

        ``finished``: its closing words are its finished report and only a command of its own is
        still running, so it is saved and reported as the finish it is.

        Otherwise it was woken ``pause_wakes`` times to look for itself, and
        what it was waiting on never came: a sub-agent that died without a word, a command whose
        notice was lost, a wake-up scheduled too far off to be this run's
        work. Left alone, the run would read as working until the six-hour
        limit cleaned it up, and its work would sit unreported.

        So the turn is ended the ordinary way, without it: its commits are
        landed and reported, or what it left uncommitted is said, and the
        reason goes in the list first. Nothing is sent back to it, because
        there is no turn to send back into; if what it waited on does report
        later, the run simply carries on, and its next turn reports again.
        """
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED or not run.get("waiting_on"):
            return
        waited = agents.waited_for(run.get("waiting_on"))
        minutes = max(1, int(silent_for // 60))
        wakes = int(run.get("wakes") or 0)
        why = ("its report was written and only a command it left running was still going" if finished else
               f"what it was waiting on never came ({waited}), though it looked again {wakes} "
               f"time{'s' if wakes != 1 else ''}" if wakes else
               f"nothing came back from {waited} in {minutes} minute{'s' if minutes != 1 else ''}")
        self.list.append("agent.pause-ended", run=run_id, body={
            "why": why[:400],
            "background": [agents.plain_name(n) for n in (run.get("waiting_on") or [])],
            # Its own commands are still running: the run is not put away, which would end them, until
            # they report or ``commands_left_wait`` has passed (`Scheduler.succeeded`).
            "commands_left": bool(finished), "finished": bool(finished),
            "saving": bool(self.s.space(run["space"]).repo and run.get("repo")
                           and run.get("cwd"))})
        run = self.views.runs.get(run_id) or run
        if run.get("state") == "saving":
            follow = await self._end_turn(run, driving=False, at_turn_end=False)
            # What the landing gave back for the run - a clash to reconcile, work it left
            # uncommitted - and anything queued for it while it was paused, typed at its prompt now.
            # Until 18 December 2026 that answer was thrown away here: the clash was written down as
            # sent back, the run was shown working on it, and nothing was ever typed, so run bd48db66
            # sat at its prompt for five hours with its finished work off main and every message to
            # it queued for a turn that never came.
            if self.pending.get(run_id):
                follow = "\n\n".join([*([follow] if follow else []), *self.pending.pop(run_id)])
            if follow:
                self._spawn(self._hand_to_prompt(run_id, follow, why="its paused turn was called over"))
        self.p.scheduler.wake()

    # -- after a restart ----------------------------------------------------------------------

    async def _land_again(self, run_id: str) -> None:
        """Finish a landing the program's own restart cut short.

        A run is "saving" from the end of its turn until ``_land`` writes what
        became of its work, and ``_land`` runs inside this program. Landing a
        change to this repository deploys it, and the deploy restarts this
        program, so the landing that pushed the change is the one thing sure
        to be killed before it can say so. Every such run then sat in "saving
        its work" for good: a finished run shown as working, counted as busy
        by the scheduler, and never reported. On 29 September 2026 six of them
        had sat there for up to twelve hours with their work live on main.

        Landing again is safe because land.sh is: work already on the target
        and live is recognised by patch, reported as landed and not deployed a
        second time, and work that never got there lands the ordinary way.
        """
        # Not while that deploy is still going. It restarts this program first
        # and Rouh after, so until it lets go of its lock Rouh is not serving
        # the commit yet, and land.sh would take work that is on its way to
        # being live for work to deploy, and deploy it a second time.
        await deploy_settled()
        run = self.views.runs.get(run_id)
        if not run or run["state"] != "saving" or not run.get("cwd"):
            return
        log.info("run %s was saving when the program stopped; landing it again", run_id)
        follow_up = await self._land(run, driving=False)
        terminal = self.p.terminals.get(run_id)
        if follow_up and terminal is not None:
            # A clash handed back to the run to reconcile, as at a turn's end.
            await self._paste(terminal, follow_up)


#: The lock ``update-all.sh`` holds for the whole of a deploy, named the way it
#: names it. Readable by every user that lands work, which is all flock needs.
DEPLOY_LOCK = os.environ.get("ROUH_DEPLOY_LOCK") or os.path.join(
    os.environ.get("ROUH_LAND_DIR") or "/srv/rouh-land", "deploy.lock")


async def deploy_settled(*, most: float = 900.0, every: float = 2.0,
                         lock: str | None = None) -> bool:
    """Wait until no deploy holds the deploy lock, for at most ``most`` seconds.

    True once it is free, or when there is no lock here to wait on at all, which
    is a machine with nothing to deploy; False when it was still held at the end.
    """
    path = lock or DEPLOY_LOCK
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return True
    try:
        until = time.monotonic() + most
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                if time.monotonic() >= until:
                    log.warning("a deploy still held %s after %ss", path, int(most))
                    return False
                await asyncio.sleep(every)
                continue
            except OSError:
                return True
            fcntl.flock(fd, fcntl.LOCK_UN)
            return True
    finally:
        os.close(fd)
