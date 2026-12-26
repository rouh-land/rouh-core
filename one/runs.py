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
(one/run_launching.py), landing (one/run_landing.py) and ending, tidying and coming back after a
restart (one/run_ending.py). This file keeps the state every part shares, a run's messages and
keyboard, the hooks, API errors, a run that waits, who pays for a run of Codex, and finishing
a landing the program's own restart cut short.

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
import fcntl
import json
import logging
import os
import pwd
import secrets
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import agents, billing, codex_signin, drops, rules, subscriptions
from .documents import DocumentsError
from .hookbodies import CLOSING_TEXT
from .run_ending import (ADOPT_KINDS, CUT_OFF_WHY, PROGRAM_KINDS,  # noqa: F401 - still found here
                         RunEnding, why_program_went)
from .run_landing import RunLanding
from .run_launching import RunLaunching, _codex_signed_in  # noqa: F401 - still found here
from .run_words import RunError, hours  # noqa: F401 - hours is still found here
from .views import API_ERROR, ENDED

if TYPE_CHECKING:  # pragma: no cover
    from .program import Program

log = logging.getLogger("one.runs")

#: Claude Code's own questions on its screen that only a terminal can answer.
TERMINAL_QUESTIONS = frozenset({"permission_prompt", "elicitation_dialog", "agent_needs_input"})

#: The pause between clearing Claude Code's box and pasting a message into it.
#: Sent in the same burst, Claude Code reads the two keys that clear the box as
#: part of the paste: it takes them out again as "2 invisible characters",
#: leaves the message in its box to be reviewed, and ignores the Enter. Measured
#: against Claude Code 2.1.280 on 30 September 2026 (fr_8ced13df88e4): every
#: message between about 100 and 1,000 characters was left unsent that way, and
#: with this pause every one of them was sent.
CLEAR_PAUSE = 0.3


#: How long Claude Code is given to say it took a typed message, through its
#: UserPromptSubmit hook, before Enter is pressed once more, and then again
#: before the message is called not delivered. Twice this and the pauses around
#: the paste stay inside the ten seconds Rouh waits for an answer.
TAKE_WAIT = 4.0


class Takeover:
    """A person holding a run's keyboard.

    ``direct`` is typing onto the run's own screen, from a browser page (D46):
    Claude saw every key as it came, so no note about them follows.
    """

    def __init__(self, device: str, asked_by: str, *, direct: bool = False) -> None:
        self.device = device
        self.asked_by = asked_by
        self.direct = direct
        self.started = time.time()
        self.last_key = self.started
        self.keys = bytearray()
        self.unrecorded = bytearray()
        self.prompts: list[str] = []


class _RunInteraction:
    """Messages and keyboard ownership for a run, including restart recovery.

    Runs supplies the program, mutable state and lifecycle operations. Keeping
    these methods on the same instance preserves its queues, delivery events
    and takeover records across hooks, terminal exits and cancellation.
    """

    # -- messages ------------------------------------------------------------------------

    async def say(self, run_id: str, text: str, *, by: str,
                  files: list[tuple[str, str, bytes]] | None = None) -> str:
        """Give a run of Claude Code a message. Returns sent, queued or carried on.

        ``files`` go with it, as (name, type, bytes): a picture the person
        dropped into a chat with Rouh and asked to be handed to this run.
        Rouh's own copy is in a folder no run can read, so a path to it was a
        picture that never arrived (fr_40ca307722f1, 29 September 2026). They
        are put where a file dropped on the run's terminal goes, its own
        ``drops`` folder (``keep_drops``), and their paths end the message.
        """
        run = self._run(run_id)
        text = (text or "").strip()
        if run["kind"] != "agent":
            raise RunError("only a run of Claude Code takes messages")
        if not text:
            raise RunError("the message is empty")
        if files:
            kept = await self._keep_files(run, files, by=by)
            text = f"{text}\n\n{drops.typed([k['path'] for k in kept]).strip()}"
        if run["state"] in ENDED:
            if not run.get("session_id") or not run.get("cwd"):
                raise RunError("that run cannot be carried on: it never got as far as a conversation")
            self._can_resume(run)
            self._unarchive(run_id, by=by, why="it was carried on with a message")
            self.list.append("run.restarted", run=run_id, by=by, body={"why": "carried on"})
            self.list.append("message.sent", run=run_id, by=by, body={
                "text": agents.plain(text, 4000), "via": "carried on"})
            self._spawn(self.launch(run_id, resume=True, prompt=text))
            return "carried on"
        # A paused run sits at its prompt: what it waits for may be hours away, so a message is typed
        # there now rather than queued for a turn's end that is not coming.
        at_prompt = run["state"] == "idle" or (run["state"] == "working" and bool(run.get("waiting_on")))
        if run_id in self.takeovers or not at_prompt or run_id in self._typing or run_id in self.switching:
            self.pending.setdefault(run_id, []).append(text)
            self.list.append("message.queued", run=run_id, by=by, body={"text": agents.plain(text, 4000)})
            self._unarchive(run_id, by=by, why="it was given a message to work on")
            return "queued"
        terminal = self.p.terminals.get(run_id)
        if terminal is None:
            raise RunError("that run has no terminal right now")
        why = await self._type_message(run_id, terminal, text, by=by, via="typed")
        if why:
            raise RunError(f"{why} Nothing was sent to it: send it again.")
        self._unarchive(run_id, by=by, why="it was given a message to work on")
        return "sent"

    def _unarchive(self, run_id: str, *, by: str, why: str) -> None:
        """Bring a run back into the list, because it is about to work again.

        Archiving is the person saying they are done with a run, and it stops
        the run. A message afterwards says the opposite, so the run comes back
        rather than working where nobody looks. On 27 September 2026 Jarvis
        carried on run 5567e3f6, archived the evening before, with a follow-up;
        it did the work, finished its turn and then sat at its prompt, hidden,
        for a week: the list left it out because it was archived, and nothing
        archived it again because it already was, so nothing ever stopped it.
        Back in the list it is an ordinary open run, closed the ordinary way.
        """
        if self.views.runs.get(run_id, {}).get("archived"):
            self.list.append("run.archived", run=run_id, by=by, body={"on": False, "why": why})

    async def carry_on(self, run_id: str, *, by: str) -> None:
        """Start the person's own session again after it ended, in the same conversation."""
        run = self._run(run_id)
        if not run.get("interactive"):
            raise RunError("a run is carried on by sending it a message: one say")
        if run["state"] not in ENDED:
            return
        if not run.get("cwd"):
            raise RunError("that session never got as far as its checkout, so there is nothing "
                           "to carry on")
        self._can_resume(run)
        self._unarchive(run_id, by=by, why="it was carried on")
        self.list.append("run.restarted", run=run_id, by=by, body={"why": "carried on"})
        self._spawn(self.launch(run_id, resume=True))

    @staticmethod
    def _codex_conversation(run: dict[str, Any]) -> str | None:
        """The Codex conversation a run had, which ``codex resume`` carries on.

        Only the one Codex itself named in its SessionStart hook: the id a run
        of Codex is started with is the program's own and Codex never sees it,
        so until that hook arrives (and gives the run its transcript) there is
        no conversation of Codex's to go back to.
        """
        if agents.engine_of(run.get("engine")) != "codex" or not run.get("transcript"):
            return None
        return str(run.get("session_id") or "") or None

    def _can_resume(self, run: dict[str, Any]) -> None:
        """Refuse, saying why, to carry on a run of Codex that has no conversation to go back to.

        Never a fresh Codex in its place: it would know nothing of what the
        run had done, and answer a question about it as if it were new
        (fr_21b395a23dcf, 27 October 2026).
        """
        if agents.engine_of(run.get("engine")) == "codex" and not self._codex_conversation(run):
            raise RunError("that run of Codex cannot be carried on: Codex never said which "
                           "conversation it was, so there is none to go back to. Start a new run "
                           "instead.")

    async def _paste(self, terminal, text: str) -> None:
        # Whatever half-typed line is in Claude Code's box goes first, or the
        # message would be glued onto the end of it. On its own, and a moment
        # before the paste, or it is read as part of the paste (CLEAR_PAUSE).
        await terminal.type(b"\x05\x15")
        await asyncio.sleep(CLEAR_PAUSE)
        await terminal.paste(text)

    async def _type_message(self, run_id: str, terminal, text: str, *, by: str, via: str,
                            sent: bool = True) -> str | None:
        """Type a message at a run's prompt, and see Claude Code take it.

        None when it did, and then ``message.sent`` says so (unless ``sent`` is
        False, for a follow-up whose entry was written already). Otherwise the
        reason, written down as ``message.failed``, and the message is not left
        in its box. A message typed and never taken used to be written down as
        sent all the same: the run was shown as working on it for good, it sat
        unsent in Claude Code's box, and whatever was queued behind it waited
        for a turn that never ended (fr_8ced13df88e4, 30 September 2026).

        Taken means Claude Code's UserPromptSubmit hook arrived. When it has
        not, Enter is pressed once more, which is also what sends a message
        Claude Code is holding for review.
        """
        run = self._run(run_id)
        engine = agents.engine_of(run.get("engine"))
        stamp = self._credential_stamp(run)
        if run.get("credential_stamp") != stamp:
            # Never interrupt working code: this path is a message at an idle prompt.
            # Resume the saved conversation in a new CLI process, which rereads auth.
            session = self._codex_conversation(run) if engine == "codex" else None
            if not run.get("session_id") or (engine == "codex" and not session):
                return "The sign-in changed, but this job has no saved conversation to resume. Start a new job."
            self.list.append("message.sent", run=run_id, by=by, body={
                "text": agents.plain(text, 4000), "via": "reloaded sign-in"})
            self._start_again(run_id, by=by, codex_session=session, prompt=text,
                              why="reloaded the changed subscription sign-in", credentials=True)
            return None
        taken = self._typing[run_id] = asyncio.Event()
        try:
            await self._paste(terminal, text)
            for again in (True, False):
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(taken.wait(), TAKE_WAIT)
                if taken.is_set() or not again or self.p.terminals.get(run_id) is not terminal:
                    break
                await terminal.type(b"\r")
        finally:
            if self._typing.get(run_id) is taken:
                del self._typing[run_id]
        if taken.is_set():
            if sent:
                self.list.append("message.sent", run=run_id, by=by, body={
                    "text": agents.plain(text, 4000), "via": via, "taken": True})
            return None
        if self.p.terminals.get(run_id) is not terminal:
            why = "The run's terminal went away before it took the message."
        else:
            why = "It did not take the message: it never started a turn on it."
            if await self._clear_box(terminal, text):
                why += " It was taken out of its box again."
        self.list.append("message.failed", run=run_id, by=by, body={
            "text": agents.plain(text, 4000), "via": via, "why": why})
        return why

    @staticmethod
    def in_box(screen: str, text: str) -> bool:
        """Whether Claude Code's box on ``screen`` holds some of ``text``.

        The box is the lines after the last one that starts with its prompt
        mark, up to the rule under it. A long message is scrolled inside it, so
        what shows can be any stretch of the message, wrapped anywhere.
        """
        lines = screen.splitlines()
        starts = [i for i, line in enumerate(lines) if line.startswith("\u276f")]
        if not starts:
            return False
        box: list[str] = []
        for line in lines[starts[-1]:]:
            if box and line.lstrip().startswith("\u2500"):
                break
            box.append(line.lstrip("\u276f").strip())
        shown = " ".join(" ".join(box).split())
        whole = " ".join(text.split())
        if len(shown) < 12:
            return False
        # A wrapped word may be cut at the edge, so a stretch from the middle.
        middle = shown[len(shown) // 4: len(shown) // 4 + 40] if len(shown) > 60 else shown[:40]
        return middle in whole

    async def _clear_box(self, terminal, text: str) -> bool:
        """Take a message that was never sent out of Claude Code's box.

        Only when the box can be seen to hold it: Escape twice clears the whole
        box, where the keys that clear a line leave every line but the last of
        a message with several, but on an empty box it opens the list of
        earlier prompts instead. Whether it worked is read back off the screen.
        """
        if not self.in_box(terminal.screen_text(), text):
            return False
        for _ in range(2):
            await terminal.type(b"\x1b")
            await asyncio.sleep(CLEAR_PAUSE)
        await asyncio.sleep(0.5)
        return not self.in_box(terminal.screen_text(), text)

    # -- taking over and handing back --------------------------------------------------------

    def take(self, run_id: str, device: str, *, asked_by: str, direct: bool = False) -> None:
        run = self._run(run_id)
        if run["state"] in ENDED or run["state"] == "queued":
            raise RunError("only a run that is going can be taken over")
        current = self.takeovers.get(run_id)
        if current is not None:
            if current.device == device:
                return
            raise RunError(f"{self.p.device_name(current.device)} is already driving it")
        self.takeovers[run_id] = Takeover(device, asked_by, direct=direct)
        self.list.append("run.taken-over", run=run_id, by=asked_by, body={"device": device})

    def driver(self, run_id: str) -> str | None:
        current = self.takeovers.get(run_id)
        return current.device if current else None

    async def type_in(self, run_id: str, device: str, data: bytes, *,
                      paste: bool = False) -> None:
        """Keys into a run's terminal. ``paste`` puts them in as one paste.

        The difference is not cosmetic. Claude Code only turns a file's path
        into an attachment when the path arrives as a paste: measured against
        Claude Code 2.1.263 on 16 September, the same path sent key by key
        stays a path on its screen and the picture never reaches the model,
        while pasted it becomes [Image #1] (D52). Nothing is submitted either
        way: the person presses Enter.
        """
        current = self.takeovers.get(run_id)
        if current is None or current.device != device:
            raise RunError("you are not driving this run: take it first")
        terminal = self.p.terminals.get(run_id)
        if terminal is None:
            raise RunError("that run has no terminal right now")
        current.last_key = time.time()
        # What is written down is what was put in, never the markers around it.
        current.keys += data
        current.unrecorded += data
        if paste:
            await terminal.paste(data.decode("utf-8", "replace"), submit=False)
        else:
            await terminal.type(data)
        if len(current.unrecorded) >= 200 or b"\r" in data:
            self._record_keys(run_id, current)

    async def scroll(self, run_id: str, device: str, lines: int, col: int, row: int) -> None:
        """The mouse wheel over a run's terminal (D51)."""
        terminal = self._under_the_mouse(run_id, device)
        data = terminal.wheel(lines, col, row)
        if data is None:
            raise RunError("what runs in this terminal does not scroll with the mouse")
        if data:
            await terminal.type(data)

    async def mouse(self, run_id: str, device: str, data: bytes) -> None:
        """What the mouse did over a run's terminal, as a page's terminal
        reported it (D51): in Claude Code's fullscreen renderer a click moves
        the cursor or opens a result, and a drag selects and copies."""
        terminal = self._under_the_mouse(run_id, device)
        if len(data) > 8192 or not terminal.is_mouse(data):
            raise RunError("only what the mouse did is sent this way")
        if not terminal.wants_mouse:
            raise RunError("what runs in this terminal does not use the mouse")
        await terminal.type(data)

    def _under_the_mouse(self, run_id: str, device: str):
        """The run's terminal, for the mouse. The mouse is not typing: it needs
        nobody's keyboard and nothing of it is written down. While somebody
        else has the keyboard the screen is theirs, and it is refused."""
        current = self.takeovers.get(run_id)
        if current is not None and current.device != device:
            raise RunError(f"{self.p.device_name(current.device)} has its keyboard")
        terminal = self.p.terminals.get(run_id)
        if terminal is None:
            raise RunError("that run has no terminal right now")
        return terminal

    def flush_keys(self) -> None:
        """Write down keys typed but not yet recorded. Called on a beat by the program."""
        for run_id, current in list(self.takeovers.items()):
            self._record_keys(run_id, current)

    #: A browser holding a run's keyboard with no key for this long gives it
    #: back (D46): messages for the run and a terminal's take wait while it is
    #: held, and a browser tab can sleep. The next key takes it again.
    QUIET = 120.0

    async def hand_back_quiet(self) -> None:
        """Give back every run a browser has held with no key for QUIET seconds."""
        now = time.time()
        for run_id, current in list(self.takeovers.items()):
            if current.direct and now - current.last_key > self.QUIET:
                await self.give(run_id, by="program")

    def _record_keys(self, run_id: str, current: Takeover) -> None:
        if current.unrecorded:
            text = agents.typed_text(bytes(current.unrecorded), 2000)
            current.unrecorded.clear()
            # Only what a person can read: keys that were all mouse reports or
            # a terminal's answers about itself leave nothing to write down.
            if text:
                self.list.append("input.typed", run=run_id, by=current.device, body={"text": text})

    async def give(self, run_id: str, *, by: str) -> None:
        current = self.takeovers.pop(run_id, None)
        if current is None:
            return
        self._record_keys(run_id, current)
        terminal = self.p.terminals.get(run_id)
        screen = terminal.screen_text(last=40) if terminal else ""
        typed = agents.typed_text(bytes(current.keys))
        minutes = (time.time() - current.started) / 60
        self.list.append("run.handed-back", run=run_id, by=by, body={
            "device": current.device, "typed": typed[-3000:], "prompts": current.prompts[-10:],
            "screen": agents.plain(screen, 6000), "minutes": round(minutes, 2)})
        run = self.views.runs.get(run_id)
        if not run or run["kind"] != "agent" or run["state"] in ENDED:
            return
        messages = list(self.pending.pop(run_id, []))
        # In the person's own session the typing was the session itself, and
        # typed onto the run's own screen from a browser Claude saw every key
        # (D46), so there is nothing to tell Claude about it.
        if (typed or current.prompts) and not run.get("interactive") and not current.direct:
            messages.insert(0, agents.hand_back_message(
                device=self.p.device_name(current.device), minutes=minutes, typed=typed,
                prompts=current.prompts, screen=screen))
        if not messages:
            return
        text = "\n\n".join(messages)
        if run["state"] == "idle" and terminal is not None:
            await self._type_message(run_id, terminal, text, by="program", via="handed back")
        else:
            self.pending.setdefault(run_id, []).append(text)

    def _not_handed_over(self, run_id: str, why: str) -> None:
        """Write down the messages queued for a run that will now never get them."""
        left = self.pending.pop(run_id, None)
        if left:
            self.list.append("message.failed", run=run_id, by="program", body={
                "text": agents.plain("\n\n".join(left), 4000), "via": "queued",
                "why": f"It was queued for the end of the run's turn, and {why}."})

    @staticmethod
    def messages_left(entries: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[str]]:
        """What a run's messages were left as, out of its entries in the list.

        The message typed at its prompt that Claude Code never took, if the
        last one was, and the messages still queued for the end of its turn.
        The queue is held in memory only, so a restart of the program lost it
        without a word, and a message typed and never taken was written down as
        sent until 30 September 2026 (fr_8ced13df88e4).
        """
        untaken: dict[str, Any] | None = None
        queued: list[str] = []
        for entry in entries:
            kind, body = entry.get("kind"), entry.get("body") or {}
            if kind == "message.sent":
                if body.get("via") in ("typed", "handed back") and not body.get("taken"):
                    untaken = entry
                if body.get("via") in ("end of turn", "handed back"):
                    queued = []
            elif kind == "message.queued":
                queued.append(str(body.get("text") or ""))
            elif kind == "message.failed":
                if body.get("via") == "queued":
                    queued = []
                if body.get("left"):
                    untaken = None
            elif kind in ("agent.prompted", "tool.opened", "agent.stopped", "run.restarted",
                          "run.ended"):
                untaken = None
                if kind == "run.ended":
                    queued = []
        return untaken, [q for q in queued if q]

    def _messages_left(self, run: dict[str, Any], terminal,
                       entries: list[dict[str, Any]]) -> None:
        """Put right the messages a run held when the program came back.

        A message it never took is taken out of its box and written down as
        not delivered, and the run, shown as working on it, is at its prompt
        again. Messages queued for the end of a turn still going are queued
        again; queued behind a message it never took, or for a run already at
        its prompt, no turn is coming to hand them over, and they are written
        down as not delivered rather than sent hours late.
        """
        if run["kind"] != "agent":
            return
        untaken, queued = self.messages_left(entries)
        stuck = untaken is not None and run["state"] == "working"
        if queued and run["state"] != "idle" and not stuck:
            self.pending[run["id"]] = queued
        elif queued:
            self.pending[run["id"]] = queued
            self._not_handed_over(run["id"], "no turn was coming to end, so it never was")
        if stuck:
            self._spawn(self._left_in_box(run["id"], terminal, str(untaken["body"].get("text") or "")))

    async def _left_in_box(self, run_id: str, terminal, text: str) -> None:
        # The screen is drawn again from the end of its log as it is adopted.
        await asyncio.sleep(1.0)
        why = "It never took this message: it was left unsent in its box"
        why += (", and has been taken out of it now." if await self._clear_box(terminal, text)
                else ".")
        self.list.append("message.failed", run=run_id, by="program", body={
            "text": agents.plain(text, 4000), "via": "typed", "why": why, "left": True})


class Runs(RunLaunching, RunLanding, RunEnding, _RunInteraction):
    """Every run of the program: the state its parts share, and what a run's hooks set off."""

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
        #: Runs whose checkout is being tidied this instant (``_tidy``).
        self._tidying: set[str] = set()
        #: What a Codex run is told about how it works, until its SessionStart
        #: hook arrives to carry it: Codex has no way to be given it up front.
        self._context: dict[str, str] = {}
        #: The agent instructions the last run was given, for a run that starts
        #: while Rouh is not answering (`_instructions`). In memory only.
        self._last_instructions = ""
        self._tasks: set[asyncio.Task] = set()
        self._launching: set[str] = set()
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

    # -- the hooks -----------------------------------------------------------------------

    async def on_hook(self, run_id: str, key: str, kind: str, payload: dict[str, Any]) -> dict:
        """Take one hook from a run and give Claude Code its answer."""
        expected = self.keys.get(run_id or "", "")
        if not expected or not secrets.compare_digest(expected, key or ""):
            log.warning("a hook for run %r without its key was ignored", run_id)
            return {}
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED:
            return {}
        if run_id not in self._session_seen and payload.get("transcript_path"):
            self._session_seen.add(run_id)
            self._codex_resuming.discard(run_id)
            self.list.append("agent.session", run=run_id, by="run", body={
                "session_id": payload.get("session_id"),
                "transcript": payload.get("transcript_path")})
            if agents.engine_of(run.get("engine")) == "codex":
                self._watch_codex(run_id)
        if kind == "session_start":
            # A Codex run is told how it works here, because there is nowhere
            # earlier to tell it. A Claude Code run was told on its command
            # line and has nothing waiting.
            context = self._context.pop(run_id, "")
            if context:
                return agents.session_context(context)
            return {}
        if kind == "pre_tool_use":
            return await self._pre_tool(run, payload)
        if kind == "permission_request":
            return await self._permission_request(run, payload)
        if kind == "stop":
            return await self._turn_ended(run, payload)
        if kind == "stop_failure":
            # Claude Code's turn ended on an API error instead of a Stop.
            await self.api_error(run, payload)
            return {}
        if kind == "post_tool_use":
            given = self._note_if_missed(run_id, payload)
            if given:
                payload = {**payload, "tool_use_id": given}
        if (kind == "notification" and payload.get("notification_type") == "idle_prompt"
                and run["kind"] == "agent" and run["state"] in ("working", "saving")
                and not run.get("waiting_on")):
            # (A paused run sits at its prompt on purpose, waiting on what it
            # started, and its Stop hook was heard: that is not a lost one.)
            # Claude Code says it is waiting at its prompt, but the program never
            # heard its turn end: the Stop hook was lost, as one was on 14
            # September to a connection being closed. The turn is ended here
            # instead, a minute late, so its work still lands.
            #
            # Unless the turn did not end at all, but was cut off by an API
            # error, whose StopFailure hook was lost too (or came from a
            # Claude Code that does not send it): the transcript says so, and
            # then the turn is carried on rather than saved as finished. Run
            # 67bb6fe8, 28 November 2026, was caught here as a finished turn
            # and archived as succeeded with its work not done.
            cut = await self._cut_off(run)
            if cut is not None:
                self.list.append("hook.missed", run=run_id, body={
                    "hook": "StopFailure", "tool": "", "what": "an API error that ended a turn",
                    "caught": "Notification"})
                await self.api_error(run, {"error": cut["error"],
                                           "last_assistant_message": cut["message"]})
                return {}
            self.list.append("hook.missed", run=run_id, body={
                "hook": "Stop", "tool": "", "what": "the end of a turn", "caught": "Notification"})
            follow_up = await self._turn_ended(run, {"last_assistant_message": "",
                                                     "stop_hook_active": False})
            terminal = self.p.terminals.get(run_id)
            if (follow_up or {}).get("reason") and terminal is not None:
                # Not waited for here: Claude Code is waiting on this hook, and
                # takes nothing typed until it has its answer.
                self._spawn(self._type_message(run_id, terminal, follow_up["reason"],
                                               by="program", via="end of turn", sent=False))
            return {}
        found = agents.simple_entry(kind, payload)
        if found is None:
            return {}
        entry_kind, body = found
        self.list.append(entry_kind, run=run_id, by="run", body=body)
        if kind == "prompt" and run_id in self._typing:
            self._typing[run_id].set()
        if kind == "prompt" and run_id in self.takeovers:
            self.takeovers[run_id].prompts.append(body["text"][:500])
        if kind == "notification" and body.get("type") in TERMINAL_QUESTIONS:
            self.p.tell(run_id, f"{run['title']} is waiting for you in its terminal: "
                                f"{body.get('message') or 'it has a question'}",
                        reason="terminal-question")
        return {}

    async def _pre_tool(self, run: dict[str, Any], payload: dict[str, Any]) -> dict:
        run_id = run["id"]
        tool = str(payload.get("tool_name") or "tool")
        tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
        decision = rules.decide(tool, tool_input, cwd=run.get("cwd") or payload.get("cwd") or "/",
                                scratch=payload.get("scratchpad_dir"), home=self._home(run))
        body = agents.tool_body(payload)
        if self.s.access == "full":
            # Full access, the person's decision (D8): nothing is refused and
            # nobody is asked. The call is still written down, marked with
            # what the guarded rules would have done, so those stand out.
            if decision.rule != "ordinary":
                body["rule"] = decision.rule
            if decision.decision != "allow":
                body["guarded"] = decision.decision
            self._mark_decided(run_id, body.get("call"))
            self.list.append("tool.opened", run=run_id, by="run", body=body)
            return _pre_tool_answer("allow", "Allowed: this run has full access.")
        if decision.decision == "ask":
            # The reason is the question; the call itself goes beside it,
            # whole, so it can be read before it is allowed.
            answer = await self.p.questions.ask(
                run_id, text=f"{decision.why} Allow it?", tool=tool, what=body["what"],
                detail=_call_in_full(tool, tool_input), why=decision.why)
            if answer == "yes":
                decision = rules.Decision("allow", "person-said-yes", "The person allowed it.")
            elif answer == "no":
                decision = rules.Decision("deny", "person-said-no", (
                    "The person said no to this. Do not try it another way: carry on without it, "
                    "or stop and say what you needed."))
            else:
                decision = rules.Decision("deny", "nobody-answered", (
                    "Nobody answered in time, so it was not allowed. Carry on without it, or stop "
                    "and say what you needed."))
        self._mark_decided(run_id, body.get("call"))
        if decision.decision == "deny":
            self.list.append("permission.decided", run=run_id, body={
                "call": body.get("call"), "tool": tool, "decision": "deny", "rule": decision.rule,
                "why": decision.why, "what": body["what"]})
            return _pre_tool_answer("deny", decision.why)
        if decision.rule != "ordinary":
            body["rule"] = decision.rule
        self.list.append("tool.opened", run=run_id, by="run", body=body)
        return _pre_tool_answer("allow", "Allowed by the one program's rules.")

    async def _permission_request(self, run: dict[str, Any], payload: dict[str, Any]) -> dict:
        """The second chance: Claude Code is about to ask on its own screen.

        That only happens when the program did not decide the call first, so
        it is written down as missed, then decided exactly as PreToolUse
        would have been. Watched on the server on 14 September: this hook
        carries the tool's name and its whole input but no call id, and an
        "allow" answer skips the dialog.

        With no input to judge the call by, the program does not guess: it
        steps aside, Claude Code asks on its own screen, and its notification
        tells the person.
        """
        run_id = run["id"]
        tool = str(payload.get("tool_name") or "tool")
        tool_input = payload.get("tool_input")
        if not isinstance(tool_input, dict) or not tool_input:
            self.list.append("hook.missed", run=run_id, body={
                "hook": "PreToolUse", "tool": tool, "what": tool, "caught": None,
                "why": "the second chance did not say what the call would do"})
            return {}
        given = "caught-" + secrets.token_hex(6)
        payload = {**payload, "tool_use_id": given}
        self.list.append("hook.missed", run=run_id, body={
            "hook": "PreToolUse", "tool": tool, "call": given,
            "what": agents.tool_body(payload)["what"], "caught": "PermissionRequest"})
        answer = (await self._pre_tool(run, payload)).get("hookSpecificOutput") or {}
        if answer.get("permissionDecision") == "allow":
            self._caught.setdefault(run_id, []).append((_fingerprint(tool, tool_input), given))
            return {"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                                           "decision": {"behavior": "allow"}}}
        return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {
            "behavior": "deny",
            "message": answer.get("permissionDecisionReason") or "Refused by the one program's rules."}}}

    def _mark_decided(self, run_id: str, call: Any) -> None:
        if call:
            self._decided.setdefault(run_id, set()).add(str(call))

    def _note_if_missed(self, run_id: str, payload: dict[str, Any]) -> str | None:
        """A call finished that the program never decided: say so in the list.

        A call decided at the second chance is recognised by its tool and
        input, because that hook carries no call id; the id the program gave
        it then is returned, so the call closes under the id it opened with.
        Anything else ran without the program being asked, which Claude Code
        does by itself with a read-only command such as ``ls``; it is written
        down, never silent.
        """
        call = str(payload.get("tool_use_id") or "")
        if not call or call in self._decided.get(run_id, set()):
            return None
        tool = str(payload.get("tool_name") or "tool")
        tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
        mark = _fingerprint(tool, tool_input)
        caught = self._caught.get(run_id) or []
        for i, (seen, given) in enumerate(caught):
            if seen == mark:
                del caught[i]
                self._mark_decided(run_id, call)
                return given
        self._mark_decided(run_id, call)
        self.list.append("hook.missed", run=run_id, body={
            "hook": "PreToolUse", "tool": tool, "call": call,
            "what": agents.tool_body(payload)["what"], "caught": None})
        return None

    async def _turn_ended(self, run: dict[str, Any], payload: dict[str, Any]) -> dict:
        run_id = run["id"]
        closing = str(payload.get("last_assistant_message") or "").strip()
        if closing.startswith("API Error:") and not agents.paused_on(payload):
            # A Claude Code that ends an errored turn with Stop rather than
            # StopFailure: its last words are the error, not an answer.
            await self.api_error(run, {"error": "unknown", "last_assistant_message": closing})
            return {}
        # A run in a repository, the workspace or Rouh's own code, saves its
        # work to main at the end of every turn.
        saving = bool(self.s.space(run["space"]).repo and run.get("repo") and run.get("cwd"))
        # What the run started that will wake it again: a sub-agent, a
        # background command, a monitor, a scheduled wake-up. Claude Code names
        # them in the Stop hook (`agents.paused_on`), and while any is live the
        # turn's end is a pause, not the end of the work: the session is
        # prompted again by itself the moment one of them reports.
        #
        # So nothing is landed, nobody is told and the run is not sent back:
        # it stays working, waiting on what it named, until its next turn ends
        # with nothing left in flight, or until it has been silent for
        # ``pause_silence`` (`end_stale_pauses`), or its process goes. Until
        # 18 October 2026 a turn like that was landed and reported like any
        # other, so run 9854c2fa, whose helper was still converting files, was
        # sent back once, stopped again, and was announced to the person as a
        # change that had stopped unsaved while it carried on working.
        waiting = agents.paused_on(payload)
        # In the person's own session they always hold the keyboard, and a
        # clash still goes back to Claude, with them watching it being fixed.
        driving = run_id in self.takeovers and not run.get("interactive")
        if waiting:
            self.list.append("agent.stopped", run=run_id, by="run", body={
                "message": agents.plain(payload.get("last_assistant_message"), CLOSING_TEXT),
                "again": bool(payload.get("stop_hook_active")), "saving": False,
                "paused": True, "background": waiting,
                "commands_only": agents.only_commands(payload),
                "report": agents.is_report(closing)}, whole=("message",))
            follow_up = None
            if self.pending.get(run_id) and not driving:
                follow_up = "\n\n".join(self.pending.pop(run_id))
                self.list.append("message.sent", run=run_id, body={
                    "text": agents.plain(follow_up, 4000), "via": "end of turn"})
            self.p.scheduler.wake()
            return {"decision": "block", "reason": follow_up} if follow_up else {}
        self.list.append("agent.stopped", run=run_id, by="run", body={
            "message": agents.plain(payload.get("last_assistant_message"), CLOSING_TEXT),
            "again": bool(payload.get("stop_hook_active")), "saving": saving},
            whole=("message",))
        follow_up = await self._end_turn(run, driving=driving)
        if follow_up is None and self.pending.get(run_id) and not driving:
            follow_up = "\n\n".join(self.pending.pop(run_id))
            self.list.append("message.sent", run=run_id, body={
                "text": agents.plain(follow_up, 4000), "via": "end of turn"})
        self.p.scheduler.wake()
        if follow_up:
            if run.get("credential_stamp") != self._credential_stamp(run):
                engine = agents.engine_of(run.get("engine"))
                session = self._codex_conversation(run) if engine == "codex" else None
                if run.get("session_id") and (engine != "codex" or session):
                    self._start_again(run_id, by="program", codex_session=session, prompt=follow_up,
                                      why="reloaded the changed subscription sign-in", credentials=True)
                    return {}
            return {"decision": "block", "reason": follow_up}
        return {}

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

    async def _end_turn(self, run: dict[str, Any], *, driving: bool,
                        at_turn_end: bool = True) -> str | None:
        """Save a turn that is really over: land its work, or say what it left."""
        if not (self.s.space(run["space"]).repo and run.get("repo") and run.get("cwd")):
            return None
        follow_up = await self._land(run, driving=driving, at_turn_end=at_turn_end)
        beside = await self._land_beside(run, at_turn_end=at_turn_end and not driving)
        return follow_up or beside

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

    def retitle(self, run_id: str, title: str, *, by: str, brief: str | None = None) -> None:
        """Give a run another title, and another brief when one is given (`run.retitled`)."""
        self._run(run_id)
        body: dict[str, Any] = {"title": str(title or "").strip()[:120]}
        if brief is not None:
            body["brief"] = str(brief)
        self.list.append("run.retitled", run=run_id, by=by, body=body)

    # -- who pays for a run of Codex (billing.py) ------------------------------------------

    def _watch_codex(self, run_id: str) -> None:
        """Read this run of Codex's session file for turns that failed, from now on.

        Once per file: a run carried on in the same conversation has the same
        file, and its watcher simply goes on reading it.
        """
        run = self.views.runs.get(run_id)
        path = str((run or {}).get("transcript") or "")
        if run is None or not path or run["state"] in ENDED:
            return
        watcher = self.watchers.get(run_id)
        if watcher is not None and watcher.path == path and not watcher.task.done():
            return
        if watcher is not None:
            self._spawn(watcher.stop())
        self.watchers[run_id] = billing.Watcher(
            self.docs, run_id, path, self.s.space(run.get("space")).user, self._codex_turn_failed,
            on_model=self._codex_model)

    async def _codex_model(self, run_id: str, model: str) -> None:
        run = self.views.runs.get(run_id)
        if run is not None and run.get("actual_model") != model:
            self.list.append("codex.model", run=run_id, body={"model": model})

    def _unwatch_codex(self, run_id: str) -> None:
        watcher = self.watchers.pop(run_id, None)
        if watcher is not None:
            self._spawn(watcher.stop())

    async def _codex_turn_failed(self, run_id: str, failed: dict[str, Any]) -> None:
        """Codex ended a turn with an error. Say so, and ask when only a person can decide.

        A subscription that ran out, or whose login stopped working, pauses the
        run with the choice of carrying it on on the API key; nothing is
        switched and nothing is billed until somebody answers yes. A turn that
        fails on the first go of a conversation carried over to the key is
        that conversation not being taken, and the person is asked about a
        fresh one. Anything else is only written down, so the run is seen to
        have stopped rather than looking busy for ever.
        """
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED:
            return
        turn = failed.get("turn") or ""
        if turn and turn in (run.get("failed_turns") or []):
            return  # already seen, before a restart or a resume
        pays = billing.billing_of(run.get("engine"), run.get("billing"))
        resuming = bool(run.get("billing_resuming"))
        self.list.append("codex.turn-failed", run=run_id, body={
            "turn": turn, "info": failed.get("info") or "",
            "message": str(failed.get("message") or ""), "billing": pays})
        if pays == billing.SUBSCRIPTION and failed.get("info") == "unauthorized":
            # A lost sign-in is the same for every run, so it is one line, said once
            # (codex_signin.tell_lost), never a question for each run: the run stops, its checkout
            # kept, and it can be started again once Codex is signed in.
            self.list.append("codex.needs-signin", run=run_id, body={
                "said": codex_signin.needs_line(self.s.public_url)})
            self.p.codex_signin.tell_lost()
            with contextlib.suppress(RunError):
                await self.stop(run_id, by="codex-signin")
        elif pays == billing.SUBSCRIPTION and failed.get("info") in billing.STOPS:
            self._offer_api(run_id, failed)
        elif pays == billing.API and resuming:
            self._offer_fresh(run_id, failed.get("message") or failed.get("info") or "an error")
        else:
            self.p.tell(run_id, f"{run['title']}: Codex stopped: {failed.get('message')}",
                        reason="codex-stopped")
            if billing.model_refused(failed):
                await self.stop(run_id, by="codex-error", how="codex-error")

    def _offer_api(self, run_id: str, failed: dict[str, Any]) -> None:
        run = self._run(run_id)
        why = billing.STOPS.get(str(failed.get("info") or ""), "stopped it")
        if billing.saver(self.s.land_dir):
            # Saver never offers per-token billing: the run waits for its subscription.
            self.p.tell(run_id, billing.SAVER_WAITS.format(title=run["title"], why=why),
                        reason="codex-subscription")
            return
        if not self.p.api_key.available():
            self.p.tell(run_id, f"{run['title']} is paused: the ChatGPT plan it runs on "
                                f"{why}, and there is no OpenAI key here to carry it on with.",
                        reason="codex-subscription")
            return
        self.p.questions.pose(
            run_id, kind=billing.ASK_API, choices=billing.CHOICES[billing.ASK_API],
            text=(f"Codex paused this run: the ChatGPT plan it runs on {why}. "
                  "Continue it on your OpenAI key? The key is paid per use, and nothing goes on "
                  "it unless you say yes. It carries on in the same conversation and the same "
                  "checkout."),
            detail=agents.plain(failed.get("message"), 600) or None,
            why=f"subscription: {failed.get('info')}")

    def _offer_fresh(self, run_id: str, failure: str) -> None:
        run = self._run(run_id)
        self.p.questions.pose(
            run_id, kind=billing.ASK_FRESH, choices=billing.CHOICES[billing.ASK_FRESH],
            text=("Codex could not carry this run's conversation over to the OpenAI API key. "
                  "Start a fresh Codex session on the key, in the same checkout? Every file is "
                  "kept, and it is told where the old conversation is so it can read it. The key "
                  "is paid per use."),
            detail=agents.plain(failure, 600) or None,
            why="the conversation was not carried over")
        self.p.tell(run_id, f"{run['title']}: its conversation did not carry over to the API "
                            "key. It is waiting for you to say whether to start it fresh.",
                    reason="codex-resume-failed")

    async def _answered_api(self, question: dict[str, Any], answer: str, by: str) -> None:
        """The person's answer to carrying a run on on the key. Only a yes does anything."""
        run_id = str(question.get("run") or "")
        run = self.views.runs.get(run_id)
        if answer != "yes" or run is None or run["state"] in ENDED:
            return
        why = billing.STOPS.get(str(question.get("why") or "").rpartition(" ")[2], "stopped it")
        session = str(run.get("session_id") or "")
        if not self.p.api_key.available() or not session:
            what = ("no OpenAI API key has reached the program" if session
                    else "the program never learned which conversation it was")
            self.list.append("codex.not-switched", run=run_id, body={"why": what})
            self.p.tell(run_id, f"{run['title']} was not moved onto the API key: {what}. "
                                "It is still paused, and nothing was billed.",
                        reason="codex-subscription")
            return
        self.list.append("run.billing", run=run_id, by=by, body={
            "billing": billing.API, "was": billing.SUBSCRIPTION, "resume": session,
            "stop": why, "why": f"the ChatGPT subscription {why}, and the person said to "
                                "carry on on the OpenAI API key"})
        self._start_again(run_id, by=by, codex_session=session,
                          prompt=billing.CONTINUED.format(why=why),
                          why="carried on in the same conversation on the OpenAI API key")

    async def _answered_fresh(self, question: dict[str, Any], answer: str, by: str) -> None:
        """A fresh session on the key, or the run left as it is."""
        run_id = str(question.get("run") or "")
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED:
            return
        if answer != "yes":
            if self.p.terminals.get(run_id) is None:
                # Its Codex had already gone: nothing is left to pause, so it
                # ends here, and its checkout is kept or saved the way any
                # run's is.
                await self._end(run, how="stopped", code=None, sig=None, forced=None)
            return
        failure = str(question.get("detail") or "the API refused it")
        brief = str(run.get("brief") or run.get("last_prompt") or "(the task is in the old "
                                                                  "conversation)")
        self.list.append("run.billing", run=run_id, by=by, body={
            "billing": billing.API, "was": run.get("billing_was") or billing.SUBSCRIPTION,
            "fresh": True, "why": "the conversation did not carry over, and the person said "
                                  "to start a fresh one on the key"})
        why = run.get("billing_stop") or "stopped it"
        self._start_again(run_id, by=by, codex_session=None,
                          prompt=billing.FRESH.format(
                              why=why, failure=failure, brief=brief,
                              transcript=run.get("transcript") or "its session file"),
                          why="a fresh Codex session on the OpenAI API key, in the same checkout")

    # -- files dropped on its terminal (D52) --------------------------------------------------

    async def keep_drops(self, run_id: str, files: list[tuple[str, str, bytes]],
                         *, by: str) -> dict[str, Any]:
        """Files dropped on a run's terminal, put where the run can read them.

        Claude Code turns a pasted path into an attachment, so the file
        itself never travels down the terminal: it is written into the run's
        own folder (``drops.py``) and what comes back is the line to put at
        its prompt, which the page sends as one paste after taking the run's
        keyboard (D46). A paste and not keystrokes, because only a paste is
        attached. No Enter: the person adds their words and sends it.
        """
        run = self._run(run_id)
        if run["state"] in ENDED:
            raise RunError("that run has ended, so there is nothing to attach a file to")
        kept = await self._keep_files(run, files, by=by)
        return {"files": kept, "typed": drops.typed([k["path"] for k in kept])}

    async def _keep_files(self, run: dict[str, Any], files: list[tuple[str, str, bytes]],
                          *, by: str) -> list[dict[str, Any]]:
        """Files written into the run's own ``drops`` folder, each checked first."""
        drops.too_many(len(files))
        folder = drops.folder_for(run)
        checked = [(drops.safe_name(name, drops.check(name, content_type, len(data))), data)
                   for name, content_type, data in files]
        kept: list[dict[str, Any]] = []
        for name, data in checked:
            try:
                path = await self.docs.drop(folder, name, data, space=run["space"])
            except DocumentsError as exc:
                raise RunError(str(exc)) from None
            kept.append({"name": os.path.basename(path), "path": path, "bytes": len(data)})
            self.list.append("file.dropped", run=run["id"], by=by, body=kept[-1])
        return kept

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


def _fingerprint(tool: str, tool_input: dict[str, Any]) -> int:
    """A call known by its tool and input, within this process only."""
    return hash((tool, json.dumps(tool_input or {}, sort_keys=True, default=str)))


def _call_in_full(tool: str, tool_input: dict[str, Any]) -> str:
    """A tool call as a person would want to read it before allowing it, secrets hidden."""
    if tool == "Bash":
        text = "$ " + str(tool_input.get("command") or "")
    else:
        shown = {k: v for k, v in tool_input.items()
                 if isinstance(v, (str, int, float, bool)) and k not in ("content", "new_string",
                                                                          "old_string")}
        text = f"{tool} " + json.dumps(shown, ensure_ascii=False)
    return agents.plain(text, 1200)


def _pre_tool_answer(decision: str, why: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                   "permissionDecisionReason": why}}


def _home_of(user: str | None) -> str:
    if user:
        with contextlib.suppress(KeyError):
            return pwd.getpwnam(user).pw_dir
    return str(Path.home())
