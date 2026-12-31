"""A run's messages and its keyboard: what is said to it, typed into it, and dropped on it.

:class:`RunMessages` is one part of :class:`one.runs.Runs`. It gives a run a message (typed at its
prompt, queued for the end of its turn, or carrying on a run that has ended) and sees the agent take
it, lets one device at a time take a run's keyboard over and hand it back, passes the mouse on, puts
right the messages a run held when the program came back, and writes files dropped on a run's
terminal where the run can read them.

``Runs`` creates and owns every piece of state used here (``pending``, ``_typing``, ``takeovers``),
and supplies the other parts' operations (``launch``, ``_start_again``). A client's messages, the
program's beat, the hooks and the end of a run are what call these methods.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import time
from typing import Any

from . import agents, drops
from .documents import DocumentsError
from .run_words import RunError
from .views import ENDED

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


class RunMessages:
    """The messages and the keyboard of a run, on the same instance as the rest of ``Runs``.

    Being on the one instance keeps its queues, delivery events and takeover records the same ones
    across hooks, terminal exits and cancellation.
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
            await self._tidied(run_id)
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
            self._unheard[run_id] = text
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

    def _never_heard(self, run_id: str) -> None:
        """Write down the message a run was carried on with, when it ended before it was given it."""
        text = self._unheard.pop(run_id, None)
        if text:
            self.list.append("message.failed", run=run_id, by="program", body={
                "text": agents.plain(text, 4000), "via": "carried on",
                "why": "The run was started again with it, and ended before it was given it."})

    @staticmethod
    def unheard_in(entries: list[dict[str, Any]]) -> str:
        """The message a run was carried on with and never given, out of its entries in the list,
        for a program that went down in between."""
        text = ""
        for entry in entries:
            kind, body = entry.get("kind"), entry.get("body") or {}
            if kind == "message.sent" and body.get("via") == "carried on":
                text = str(body.get("text") or "")
            elif kind in ("agent.prompted", "tool.opened", "agent.stopped", "message.failed",
                          "run.ended"):
                text = ""
        return text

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
                if body.get("via") in ("end of turn", "handed back", "with its brief"):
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
