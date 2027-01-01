"""Every run, from being asked for to ending: the part of the program that acts.

What it does, in the order a run meets it:

* :meth:`Runs.request` writes ``run.requested`` and wakes the scheduler.
* :meth:`Runs.launch`, called by the scheduler, makes the run's checkout,
  writes its hook settings and brief into it, and starts its terminal.
* :meth:`Runs.on_hook` takes every hook Claude Code sends. A tool call is
  decided (``rules.decide``), asked about if it must be, and answered. The end
  of a turn lands the run's work on main, and can hand Claude a follow-up.
* :meth:`Runs.take`, :meth:`Runs.type_in` and :meth:`Runs.give` are taking over
  a run and handing it back, step 07's six steps.
* :meth:`Runs.stop` ends a run; :meth:`Runs._on_exit` hears it end, by itself
  or not, and decides whether it is started again.
* :meth:`Runs.adopt_all` reconnects to every run after the program restarts.

:class:`Runs` is made of parts, each in a file of its own and all on the one instance: starting
(one/run_launching.py), landing (one/run_landing.py), ending, tidying and coming back after a
restart (one/run_ending.py), messages, the keyboard and dropped files (one/run_messages.py), the
hooks (one/run_hooks.py), API errors, a run that waits and a landing the program's own restart cut
short (one/run_recovery.py), and who pays for a run of Codex (one/run_billing.py). This file keeps
the state every part shares, and the few small operations all of them use.

Nothing here keeps the truth. What happened goes into the list, and what a
run's state is comes back from the views.

**Every tool call is decided, three ways over.** On the server on 14
September, twice, a run's first tool call never reached the program through
the PreToolUse hook, and the cause was not found. So a call is decided by the
program on its first chance, PreToolUse; if that never arrives, on its second,
PermissionRequest, which Claude Code sends whenever it is about to ask on its
own screen; and the deny rules in the run's settings bind even when neither is
heard. A call that still finishes without the program having decided it is
written down as ``hook.missed``, so it is never silent.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import pwd
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import agents, billing, subscriptions
from .run_billing import RunBilling
from .run_ending import (ADOPT_KINDS, CUT_OFF_WHY, PROGRAM_KINDS,  # noqa: F401 - still found here
                         RunEnding, why_program_went)
from .run_hooks import RunHooks
from .run_landing import RunLanding
from .run_launching import RunLaunching, _codex_signed_in  # noqa: F401 - still found here
from .run_messages import RunMessages, Takeover
from .run_recovery import RunRecovery
from .run_words import RunError, hours  # noqa: F401 - hours is still found here

if TYPE_CHECKING:  # pragma: no cover
    from .program import Program

log = logging.getLogger("one.runs")


class Runs(RunLaunching, RunLanding, RunEnding, RunMessages, RunHooks, RunRecovery, RunBilling):
    """Every run of the program: the state its parts share, and what all of them use."""

    def __init__(self, program: "Program") -> None:
        self.p = program
        self.s = program.settings
        self.docs = program.documents
        #: Each run's hook key. A hook that does not carry its run's key is not
        #: that run's, and is ignored.
        self.keys: dict[str, str] = {}
        #: Messages for a run of Claude Code, handed over at the end of its turn.
        self.pending: dict[str, list[str]] = {}
        #: Runs a message is being typed into, each with what is set when
        #: Claude Code says it took it (its UserPromptSubmit hook).
        self._typing: dict[str, asyncio.Event] = {}
        self.fix_tries: dict[str, int] = {}
        # Finished work a check refused (``check_refused``): per run, how many times it was sent
        # back to the run to fix, and the runs the program carried on for it after they ended,
        # whose end is then not a notice to the person.
        self.check_tries: dict[str, int] = {}
        self.carried_to_fix: set[str] = set()
        # Landing again what a technical failure left (``land_stranded``): per checkout, how
        # many times it was tried and when it may be tried next.
        self.stranded_tries: dict[str, tuple[int, float]] = {}
        # The head of each code checkout beside a run already landed, so it is not asked twice.
        self.beside_done: dict[str, str] = {}
        #: What each run's last landing answered, for the program's own climb up the ladder
        #: (``_climb``), which has to know whether it landed.
        self.last_land: dict[str, dict[str, Any]] = {}
        #: Runs the program is taking up the ladder itself right now (``_climb``, ``_wake_silent``).
        self.unsticking: set[str] = set()
        #: When ``unstick`` last looked.
        self._unstuck_at = 0.0
        #: Runs already asked once to finish what they left uncommitted, so a
        #: run that means it when it says the tests will not pass is asked once
        #: and then believed.
        self.finish_asks: dict[str, int] = {}
        #: Runs being stopped on purpose, and how.
        self.stopping: dict[str, str] = {}
        #: Why the program stopped a run, said on it when it ends (`costcap.CostCap`).
        self.stopped_why: dict[str, str] = {}
        #: The one task asking each run to leave, while it is still asking.
        #: Not one of ``_tasks``: the program waits for these as it stops, so
        #: a deploy does not cut a stop short (``_finish_closing``).
        self.closing: dict[str, asyncio.Task] = {}
        #: Runs that would not leave when asked, and what it took in the end.
        #: Kept until the run ends, so the list says so.
        self.forced: dict[str, str] = {}
        self.takeovers: dict[str, Takeover] = {}
        #: The tool calls the program decided, by run, so one that finishes
        #: without having been decided can be told apart.
        self._decided: dict[str, set[str]] = {}
        #: Calls decided at the second chance, which carries no call id: known
        #: by their tool and input until they finish, each with the id the
        #: program gave it so its opening and closing entries pair up.
        self._caught: dict[str, list[tuple[int, str]]] = {}
        self._session_seen: set[str] = set()
        #: Runs of Codex started as ``codex resume``, until their SessionStart
        #: hook says the conversation was found: one that exits before that
        #: could not be carried on, and is not started again in a loop.
        self._codex_resuming: set[str] = set()
        #: Runs whose checkout is being tidied this instant (``_tidy``), each with what is set
        #: once that is over, which a run carried on meanwhile waits for (``_tidied``).
        self._tidying: dict[str, asyncio.Event] = {}
        #: The message an ended run is being carried on with, until the run says it was given
        #: it: a start that dies first is started again with it (``launch``).
        self._unheard: dict[str, str] = {}
        #: What a Codex run is told about how it works, until its SessionStart
        #: hook arrives to carry it: Codex has no way to be given it up front.
        self._context: dict[str, str] = {}
        #: The agent instructions the last run was given, for a run that starts
        #: while Rouh is not answering (`_instructions`). In memory only.
        self._last_instructions = ""
        self._tasks: set[asyncio.Task] = set()
        self._launching: set[str] = set()
        #: The runs being started that have reached their terminal, and the checkout each was given
        #: (`run_launching.py`, ``_start_one``): what a new try must not do again.
        self._given_terminal: set[str] = set()
        self._set_up: dict[str, dict[str, Any]] = {}
        #: Each open run of Codex's session file, read for turns that failed
        #: (billing.Watcher): Codex sends no hook when one does.
        self.watchers: dict[str, billing.Watcher] = {}
        #: Runs being asked to leave so they can start again on the API key,
        #: and how they start again once they have gone.
        self.switching: dict[str, dict[str, Any]] = {}
        #: The one-time key each run that was handed boxes collects them with, until it starts.
        #: In memory only, never in the list: a program started again before the run starts
        #: has none, and the run fails to start saying so (``_hand_boxes``).
        self._box_keys: dict[str, str] = {}
        program.questions.handle(billing.ASK_API, self._answered_api)
        program.questions.handle(billing.ASK_FRESH, self._answered_fresh)

    def _credential_stamp(self, run: dict[str, Any]) -> str:
        import hashlib
        stamp = subscriptions.credential_stamp(agents.engine_of(run.get("engine")), self._home(run))
        return hashlib.sha256(repr(stamp).encode()).hexdigest()

    def _home(self, run: dict[str, Any]) -> str:
        """The home folder of the user the run works as."""
        return _home_of(self.s.space(run.get("space")).user)

    @property
    def list(self):
        return self.p.list

    @property
    def views(self):
        return self.p.views

    def _spawn(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._finished)
        return task

    def _finished(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            log.error("a run task failed", exc_info=task.exception())

    def _run(self, run_id: str) -> dict[str, Any]:
        run = self.views.runs.get(run_id or "")
        if run is None:
            raise RunError(f"there is no run {run_id!r}")
        return run

    def retitle(self, run_id: str, title: str, *, by: str, brief: str | None = None) -> None:
        """Give a run another title, and another brief when one is given (`run.retitled`)."""
        self._run(run_id)
        body: dict[str, Any] = {"title": str(title or "").strip()[:120]}
        if brief is not None:
            body["brief"] = str(brief)
        self.list.append("run.retitled", run=run_id, by=by, body=body)


def _home_of(user: str | None) -> str:
    if user:
        with contextlib.suppress(KeyError):
            return pwd.getpwnam(user).pw_dir
    return str(Path.home())
