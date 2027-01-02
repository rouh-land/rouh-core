"""The words for the states a run goes through, and the judgement of how one ended.

Nothing here keeps or changes anything: each function is given a run as :class:`one.views.Views`
holds it, or the body of an entry, and says what to call it. The handlers of ``run.ended`` and of a
landing use them, and the rest of the program imports them from :mod:`one.views`.
"""
from __future__ import annotations

from typing import Any

from . import agents

#: Every state a run can be in, in the order it usually goes through them.
#: ``saving`` is between Claude finishing a turn and its work being on main:
#: a run is not "finished its turn" to anyone looking while that is going on.
#: ``reaped`` is a run the program shut down because nothing had happened in
#: it for longer than a run may sit still (``Settings.run_lifetime``, six
#: hours, counted from its last activity and not from its start, at Petar's
#: word on 30 October 2026): neither a success nor a crash, and every screen
#: says which it was.
#: ``stopped`` is a run somebody asked to end before it had finished its turn: not a success,
#: not a failure, and never called done (Petar, 2 January 2027, of run 0f87da73, stopped at his
#: word five minutes in: "it says green though, as if it completed").
STATES = ("queued", "starting", "working", "asking", "saving", "idle", "done", "unfinished",
          "failed", "lost", "refused", "reaped", "stopped")
OPEN = frozenset({"queued", "starting", "working", "asking", "saving", "idle"})
ENDED = frozenset({"done", "unfinished", "failed", "lost", "refused", "reaped", "stopped"})

#: The ``how`` of a run a person, or Rouh for them, asked to end: Stop, or putting it away. The
#: program's own tidying has names of its own (``closed-idle``, ``closed-for-room``, ``succeeded``).
#: Ended that way before its turn was over, it ends in the state of the same name.
STOPPED = "stopped"

#: The ``how`` of a stop the program made because nothing had happened in the
#: run for too long. A run stopped that way ends ``reaped``.
REAPED = "reaped"
#: The ``how`` of a run its holder ended for holding more memory than one run
#: may (``holder.Holder._watch``). It ends ``failed``, with the reason on it.
OVER_MEMORY = "over-memory"
#: The ``how`` of a run the program stopped for spending more than one run may
#: (``costcap.CostCap``). It ends ``failed``, with the reason on it.
OVER_COST = "over-cost"
#: The ``how`` of a run the program stopped because its turns kept ending on
#: an API error, or on one that trying again cannot mend (``Runs.api_error``).
#: It ends ``failed``, with the error on it.
API_ERROR = "api-error"

#: **The signals that mean something stopped this run**, as against the run
#: breaking. A hangup is what a machine going down sends to whatever is in a
#: terminal it is tearing down; an interrupt is Ctrl-C; a quit and a terminate
#: are a person, systemd or this program asking it to go; a kill is the same
#: ask with no time left. Not one of them is the run's own doing.
#:
#: What is deliberately **not** here is the faults - SIGSEGV, SIGABRT, SIGBUS,
#: SIGILL, SIGFPE - which are the process coming apart inside itself. Those
#: are a failure however far along the work was, and they are the reason this
#: is a list rather than "any signal at all".
#:
#: Claude Code does not die on any of these: it answers them by closing its
#: session properly and exiting 128 plus the number, so SIGTERM leaves 143 and
#: a hangup leaves 129. `signalled` below reads both shapes.
STOPPING = frozenset({1, 2, 3, 9, 15})


def signalled(signal: int | None, code: int | None) -> int | None:
    """Which signal ended this process, however it reached us.

    Two shapes mean the same thing and both turn up. A process that dies on a
    signal is reported with `signal` set and no code. One that **answers** the
    signal and leaves tidily - which is what Claude Code does - is reported as
    having exited with 128 plus the signal's number and no signal at all. Run
    76a0d438 ended `exited` with code 129 and signal None on 22 September 2026,
    hung up by a reboot, and was read as a plain non-zero exit because only the
    first shape was being looked for.
    """
    if signal is not None:
        return signal
    return code - 128 if code is not None and 128 < code < 160 else None


def stopped(signal: int | None, code: int | None) -> bool:
    """Whether what ended this process was something stopping it, not a fault."""
    return signalled(signal, code) in STOPPING


#: The ways a run can end that nobody asked for. Every other ``how`` comes
#: from :meth:`one.runs.Runs.stop`, which only ever runs because the program
#: or a person asked the run to end.
BY_ITSELF = frozenset({"exited", "lost", "failed-to-start"})


def delivered(run: dict[str, Any]) -> bool:
    """The run finished a turn and was not in the middle of another one."""
    return int(run.get("turns") or 0) > 0 and run.get("state") in ("idle", "saving")


def between_turns(run: dict[str, Any]) -> bool:
    """The run's last turn ended: at rest (`delivered`), or paused on what it started.

    A paused turn (``agent.stopped`` with ``paused``) has written its report and is waiting
    only on a background command, a helper or a wake-up to prompt it again. A run in that
    state that is stopped has finished a turn as surely as one at its prompt: what it
    committed is its work.
    """
    return delivered(run) or (int(run.get("turns") or 0) > 0 and run.get("state") == "working"
                              and bool(run.get("paused_at")))


def still_waiting(run: dict[str, Any]) -> bool:
    """Whether a run is waiting for something and has more to do when it comes: its turn ended
    paused, and its closing words were not its finished report (``agents.is_report``).

    Such a run is never a success, however its process goes: run bb93d824, 25 December 2026, said
    "I'll wait for that release" and was put away two hours later as done.
    """
    return (run.get("state") == "working" and bool(run.get("waiting_on"))
            and not run.get("paused_report") and not run.get("interactive"))


def cut_off(run: dict[str, Any], how: str) -> bool:
    """Whether a run of Claude Code went away by itself in the middle of a turn.

    Claude Code can leave with exit code 0 while it is still working: its session ends
    (``agent.ended``, reason "other") and the process goes, tidily, with nothing having
    asked it to and nothing on its prompt. The exit code says nothing went wrong; the run
    says its turn never ended. On 5 December 2026 run 3fd049d1 went that way 90 seconds
    into a fix to the native app, was called done with nothing saved, archived, and its
    checkout removed, and the chat that asked for it never heard a word.

    So a run nobody asked to end, that nobody had taken over, that had not finished its
    turn (`between_turns`), is cut off: never done, and started again in its own
    conversation like any other process that stopped by itself (``Runs._on_exit``).
    A run of Codex is left out: its turn's end is read from its session file after the
    process, so the order of the two says nothing.
    """
    return (how == "exited" and run.get("kind") == "agent" and not run.get("driver")
            and agents.engine_of(run.get("engine")) != "codex"
            and (not between_turns(run) or still_waiting(run)))


def stopped_short(run: dict[str, Any], how: str, left: str = "") -> bool:
    """Whether somebody stopped this agent before it had done what it was asked.

    Stopped at its prompt, its turn over and its work saved, it had finished, and closing it
    takes nothing from that. Stopped in the middle of a turn, before it ever started, or while
    what it made was being saved and was not (``left``), it had not.
    """
    if how != STOPPED or run.get("kind") != "agent":
        return False
    return (not between_turns(run) or still_waiting(run)
            or (run.get("state") == "saving" and bool(left)))


def _files_said(body) -> str:
    """The files a run left uncommitted, by name: "rouh/x.py and README.md", or "" when not known."""
    names = [str(n) for n in (body.get("left_files") or []) if str(n).strip()]
    if not names:
        return ""
    count = max(int(body.get("left_count") or 0), len(names))
    shown = names[:4]
    more = count - len(shown)
    if more > 0:
        return ", ".join(shown) + f" and {more} more"
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]


def work_left(body: dict[str, Any]) -> str:
    """What a run left behind that never reached its target branch, in words.

    ``dirty`` and ``unsaved`` are read off the run's own checkout as it ends
    (``one.runs.Runs.what_is_left``), and are in the ``run.ended`` entry. An
    entry written before 17 September 2026 has neither, so it says nothing and
    the run is judged the way it was judged then.

    On 17 September run 8109f4b5 wrote the whole of a fix to Rouh, ended its
    turn saying "Waiting on the rouh/ suite" without having committed any of
    it, was closed three minutes later to make room, and was called **Done**
    with exit code 0. Nothing about the way it ended said otherwise, because
    nothing about the way it ended looked at the work.
    """
    if body.get("dirty"):
        named = _files_said(body)
        if not named:
            return "it left changes that were never committed"
        count = max(int(body.get("left_count") or 0), len(body.get("left_files") or []))
        return (f"it left {'a file' if count == 1 else f'{count} files'} it changed and never "
                f"committed ({named})")
    unsaved = int(body.get("unsaved") or 0)
    if unsaved:
        where = str(body.get("target") or "main")
        return (f"it left {unsaved} commit{'s' if unsaved != 1 else ''} "
                f"that never reached {where}")
    return ""


def ended_state(run: dict[str, Any], how: str, code: int | None, signal: int | None,
                left: str = "") -> str:
    """What to call a run that has ended: ``done``, ``stopped``, ``unfinished``, ``failed`` or ``lost``.

    A run of an agent that somebody stopped in the middle of its turn, or while its work was
    still being saved and did not get there, is **stopped**, whatever it left (`stopped_short`).

    Any other run somebody asked to end is done, whatever number its process gave on
    the way out. The program ends a run of Claude Code by pressing Ctrl-C
    twice and, if it will not go, with SIGTERM; Claude Code answers SIGTERM by
    closing its session and exiting 143. That 143 is the stop showing through,
    not a failure. Until 16 September 2026 six runs that had delivered their
    work and saved it to main were called failed for exactly that reason, and
    the person was told they had "stopped with an error".

    A run nobody asked to end is judged by how it went: exit 0, or no exit
    code at all, is done. **So is being stopped by any of the signals that
    mean stopping** (`STOPPING`) once its last turn was delivered, which is
    the same deliberate stop arriving through another door. A fault - SIGSEGV,
    SIGABRT, a non-zero exit with no signal behind it and no work delivered -
    is a failure, and the code and the signal stay in the list either way.

    That "any of them" was "SIGTERM, and only SIGTERM" until 22 September 2026,
    and it named a number where it meant a kind. At 15:23 that day run 582125d8
    rebooted this machine on purpose, to measure the boot. Seven runs went down
    with it and not one of them had a line of uncommitted work. Five were sent
    SIGTERM, exited 143 and were called done. Two were sent SIGHUP, exited 129
    and were called **failed** - 76a0d438, whose feature was on main and
    deployed an hour earlier, and 4b715c5e, in the same position. One event,
    one state, two colours, decided by which signal happened to reach which
    process first as the machine went down.

    `delivered` is what keeps this honest, and it is doing more work than the
    signal list is. A run that was **working** when the machine stopped it has
    not delivered, so it is still a failure and the program still resumes it;
    only a run that had finished its turn and was sitting there is forgiven.

    ``left`` is what the run's checkout still held as it ended, in words
    (:func:`work_left`), and it is the last word over all of that. A run that
    would otherwise be called done, but whose work never reached its target
    branch, is **unfinished**: the exit code says the process ended tidily, and
    only the checkout says the work did not. Done here means committed and on
    main, and nothing weaker is allowed to say it.
    """
    if how == "lost":
        return "lost"
    if how == REAPED:
        # Shut down by the program's own clock, which is neither the run
        # finishing nor the run breaking. What it left behind is still on the
        # run (``left``), and every screen says it beside the word.
        return "reaped"
    if how in ("failed-to-start", OVER_MEMORY, OVER_COST, API_ERROR):
        return "failed"
    if stopped_short(run, how, left):
        return STOPPED
    state = "failed"
    if how not in BY_ITSELF:
        state = "done"
    elif signal is None and code in (0, None) and not cut_off(run, how):
        state = "done"
    elif stopped(signal, code) and delivered(run):
        state = "done"
    return "unfinished" if state == "done" and left else state


#: What the person's own session is called until its first prompt names it.
SESSION_TITLE = "Your own session"
