"""One set of messages, for every place that talks to the program.

A terminal on the server, the laptop through ssh, a browser tab, Rouh's
voice: each is a :class:`Client`, and each sends the same JSON messages. Over
the socket they are one per line; over the web they are websocket frames.
That is step 07's Language Server Protocol lesson: a new place to talk from
costs a client, not a change to the program.

Every message is ``{"t": <type>, "id": <any>, ...}``. The answer is
``{"t": "ok", "re": <id>, ...}`` or ``{"t": "err", "re": <id>, "why": ...}``.
What the program pushes without being asked:

``entry``      one entry of the list, for ``tail``
``run``        one run, changed, for ``runs`` with ``watch``
``questions``  the open questions, for ``questions`` with ``watch``
``tree``       the work tree, for ``tree`` with ``watch``
``screen``     a run's whole screen, drawn, when you attach
``tty``        what a run's terminal printed since, while attached
``driving`` / ``watching``  you now hold a run's keyboard, or no longer do
``transcript`` what changed in a run's transcript, for ``transcript`` with
               ``watch``: the items added or changed, by id (one/transcripts.py)

Every run sent out carries ``terminal``: whether its terminal session is open
this instant, asked of the system each time rather than worked out from the
run's state, because "it finished its turn" and "its terminal has gone" both
read as done.

``rules.check`` runs on every message before anything else, with the place
the device was paired as - never the place a message claims to come from.

This file is the connection: who is at the other end, what is queued for it, the
terminals it has open and whose hands are on them, and pairing. The messages that
read are in one/protocol_read.py and the ones that act in one/protocol_actions.py,
each a part of :class:`Client`.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import ipaddress
import logging
import time
from typing import TYPE_CHECKING, Any, Awaitable, Callable

from . import rules, version
from .config import this_machine
from .devices import hash_token, new_device_id, new_token
from .protocol_actions import Actions, _files_of  # noqa: F401 - _files_of is still found here
from .protocol_read import _LIST_SKIP, Reads, public_device, public_run  # noqa: F401 - still found here
from .runs import RunError

if TYPE_CHECKING:  # pragma: no cover
    from .program import Program

log = logging.getLogger("one.protocol")

#: Messages queued for a connection that is not reading, before it is dropped.
QUEUE_LIMIT = 20_000

#: Messages whose answer can take a while, answered in their own time so that
#: the connection's next message is not held up behind them. A browser's
#: messages arrive one after another, and the first read of a long transcript
#: would otherwise hold up the keys typed into a run's terminal on the same page.
IN_ITS_OWN_TIME = frozenset({"transcript", "calls", "run_logs", "disk_cleanup", "proof", "claude_ask", "codex_ask", "codex_draw", "claude_chat", "claude_account", "claude_live", "boxed_job"})

CONSOLE = {"id": "console", "name": "the server's own terminal", "surface": "terminal"}


def is_here(address: str) -> bool:
    """Whether an address nginx forwarded is this machine itself.

    A page open on the server, through a tunnel or a browser on it, is told
    the plain command; a page anywhere else is told how to ssh in.
    """
    address = (address or "").split(",")[0].strip()
    if not address:
        return False
    with contextlib.suppress(ValueError):
        return ipaddress.ip_address(address).is_loopback or address == this_machine()
    return False


def went_wrong(exc: BaseException) -> str:
    """An error nobody planned for, in words that still say what it was.

    Until 5 December 2026 every one of them was "something went wrong inside the program", which is what
    the person read when a full disk stopped a Claude Code chat from starting. The program's own errors
    carry a sentence already; anything else is named by its kind and its first line."""
    words = " ".join(str(exc).split())
    low = words.lower()
    if "no space left on device" in low or "disk quota exceeded" in low:
        return "the disk of the machine Rouh runs on is full (No space left on device)"
    from .documents import DocumentsError

    if isinstance(exc, DocumentsError) and words:
        return words[:300]
    return f"something went wrong inside the program: {type(exc).__name__}" + (f": {words[:240]}" if words else "")


class Client(Reads, Actions):
    def __init__(self, program: "Program", send: Callable[[dict], Awaitable[None]], *,
                 local: bool, device: dict[str, Any] | None = None, at: str = "",
                 peer: str = "") -> None:
        self.p = program
        self._send = send
        self.local = local
        #: Whose process is at the other end, asked of the kernel (one/peers.py): a run's id, or
        #: one of peers.NOT_RUNS. Empty when nobody asked (a page through Rouh).
        self.peer = peer
        #: The address this connection came from, as nginx forwarded it. Empty
        #: for the socket, which is this machine by definition.
        self.at = at
        self.device: dict[str, Any] | None = device
        self.surface: str | None = device["surface"] if device else None
        self.subs: set[str] = set()
        self.tail_run: str | None = None
        #: run id -> when this connection attached
        self.attached: dict[str, float] = {}
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=QUEUE_LIMIT)
        self._sender = asyncio.create_task(self._drain())
        #: Answers still being worked out (IN_ITS_OWN_TIME).
        self._slow: set[asyncio.Task] = set()
        #: The free chats' turns this connection is waiting on (`one/claude_chat.py`): the core
        #: stops one by closing its connection, and they end with it.
        self._chats: set[asyncio.Task] = set()
        self.closed = False

    @property
    def device_id(self) -> str:
        return (self.device or {}).get("id") or "unknown"

    # -- sending ------------------------------------------------------------------

    def push(self, message: dict[str, Any]) -> None:
        if self.closed:
            return
        try:
            self._queue.put_nowait(message)
        except asyncio.QueueFull:
            log.warning("a %s connection fell too far behind and was closed", self.surface)
            asyncio.create_task(self.close())

    async def _drain(self) -> None:
        try:
            while True:
                message = await self._queue.get()
                await self._send(message)
        except asyncio.CancelledError:
            raise
        except Exception:
            asyncio.create_task(self.close())

    def hear(self, entry: dict[str, Any]) -> None:
        """Every entry the list takes, as it takes it."""
        if self.closed or self.device is None:
            return
        run_id = entry.get("run")
        if "tail" in self.subs and (self.tail_run is None or run_id == self.tail_run):
            self.push({"t": "entry", "entry": entry})
        if "runs" in self.subs and run_id and run_id in self.p.views.runs:
            self.push({"t": "run", "run": self._run(self.p.views.runs[run_id])})
        if "questions" in self.subs and entry["kind"].startswith("question."):
            self.push({"t": "questions", "questions": self.p.views.open_questions()})
        if entry["kind"] == "device.revoked" and entry["body"].get("device") == self.device_id:
            self.push({"t": "err", "why": "this device was revoked"})
            asyncio.create_task(self.close())

    # -- receiving ----------------------------------------------------------------

    async def handle(self, message: dict[str, Any]) -> None:
        kind = str(message.get("t") or "")
        if kind in IN_ITS_OWN_TIME:
            task = asyncio.create_task(self._answer(kind, message))
            self._slow.add(task)
            task.add_done_callback(self._slow.discard)
            if kind in ("claude_chat", "claude_live"):
                self._chats.add(task)
                task.add_done_callback(self._chats.discard)
            return
        await self._answer(kind, message)

    async def _answer(self, kind: str, message: dict[str, Any]) -> None:
        rid = message.get("id")
        try:
            if kind == "ping":
                self.push({"t": "pong", "re": rid})
                return
            if kind == "hello":
                self.push({"t": "ok", "re": rid, **self._hello(message)})
                return
            if self.device is None:
                raise rules.Refused("say hello first")
            rules.check(self.surface or "", kind)
            handler = getattr(self, f"_do_{kind}", None)
            if handler is None:
                raise rules.Refused(f"there is no message called {kind!r}")
            result = await handler(message)
            self.push({"t": "ok", "re": rid, **(result or {})})
        except (rules.Refused, RunError, ValueError, KeyError) as exc:
            why = str(exc).strip("'\"") if not isinstance(exc, KeyError) else f"{exc} is missing"
            self.push({"t": "err", "re": rid, "why": why})
        except Exception as exc:
            log.exception("a %s message failed", kind)
            self.push({"t": "err", "re": rid, "why": went_wrong(exc)})

    def _hello(self, message: dict[str, Any]) -> dict[str, Any]:
        from . import peers

        if self.peer and self.peer not in peers.NOT_RUNS:
            # A run's own process: its own token and nothing else, whatever it says hello with.
            if message.get("token"):
                self.p.door.note_attempt("a run said hello with a device token", run=self.peer)
            self.device = {"id": f"run:{self.peer}", "name": "a run", "surface": "run"}
            self.surface = "run"
            return {"device": self.device["id"], "surface": "run", "run": self.peer,
                    "allowed": sorted(rules.ALLOWED["run"])}
        if self.peer == peers.UNKNOWN:
            raise rules.Refused("this process belongs to no run the program started, and the "
                                "program answers only its own runs, Rouh and the machine")
        token = message.get("token")
        if token:
            dev = self.p.views.device_for_token_hash(hash_token(str(token)))
            if dev is None:
                raise rules.Refused("that device is not paired, or it was revoked")
        elif self.device is not None:
            dev = self.device
        elif self.local:
            dev = CONSOLE
        else:
            raise rules.Refused("pair this device first")
        self.device = dev
        self.surface = dev["surface"]
        return {"device": dev["id"], "name": dev.get("name"), "surface": self.surface,
                "allowed": sorted(rules.ALLOWED.get(self.surface, ())),
                # Which version is serving this connection, and which build of
                # it. Rouh asks for no other reason than to put it on its top
                # bar, where a program left behind by a deploy is visible before
                # somebody presses the button it cannot answer.
                **version.describe(),
                # Whether a run of Codex can be billed to the OpenAI API key
                # here, so a page offers it only when it can be done.
                "codex_api": self.p.api_key.available(),
                "n": self.p.list.last_n, "attach": self.attach_command()}

    # -- run identity (one/rundoor.py) ---------------------------------------------

    async def _do_run_token(self, message: dict[str, Any]) -> dict[str, Any]:
        """A run's own token, for the run whose process asked: never another run's."""
        return {"run": self.peer, "token": self.p.door.token(self.peer)}

    async def _do_run_token_check(self, message: dict[str, Any]) -> dict[str, Any]:
        """Rouh asking which run a token was given to, and whether that run is still there."""
        run = self.p.door.check(str(message.get("token") or ""))
        if not run:
            return {"run": "", "live": False}
        return {"run": run, "live": self.p.terminals.alive(run)}

    async def _do_chat_checkout(self, message: dict[str, Any]) -> dict[str, Any]:
        """A Claude Code chat's own checkout of the workspace, for the chat whose process asked and no other
        (``rouh-checkout``): made the first time it needs to write, since 9 December 2026."""
        from .claude_live import JOB_ID

        pool = getattr(self.p, "_claude_live", None)
        if pool is None or not JOB_ID.match(str(self.peer or "")):
            raise rules.Refused("only a chat on Claude Code has a checkout of its own to ask for")
        return {"path": await pool.checkout_for(str(self.peer))}

    async def _do_run_doors(self, message: dict[str, Any]) -> dict[str, Any]:
        """The hashes of the live runs' proxy passwords, for Rouh to tell the key proxy."""
        return {"doors": self.p.door.hashes(), "door": self.p.door.address(),
                "started_at": self.p.door.started_at}

    async def _do_door_hold(self, message: dict[str, Any]) -> dict[str, Any]:
        """Rouh's own jobs, whose plain ssh to the owner's servers the run door refuses before it reaches
        the key proxy (`rundoor.Door.hold`), and the tries it refused since it was last asked."""
        return {"held": self.p.door.hold(message.get("runs"), message.get("servers"),
                                         min(float(message.get("seconds") or 0), 600.0))}

    async def _do_door_attempts(self, message: dict[str, Any]) -> dict[str, Any]:
        return {"attempts": self.p.door.attempts(float(message.get("since") or 0))}

    def attach_command(self) -> dict[str, Any]:
        """How to take a run over in a real terminal, from where this
        connection is (D52).

        ``one take <run>`` is the command: it shows the run's terminal and
        types into it. It works in a shell on the server and on the person's
        laptop, where the ``one`` command reaches the server through ssh. On a
        machine with no ``one`` command of its own, ssh to this machine and
        run it here; the name the page was served under is no use for that,
        because that is usually a proxy's address (Cloudflare's), not this machine's.
        """
        return {"take": "one take", "watch": "one attach",
                "ssh": "ssh -t " + (self.p.settings.ssh_target or f"root@{this_machine()}"),
                "here": bool(self.local or is_here(self.at))}

    def _run(self, run: dict[str, Any], *, full: bool = False) -> dict[str, Any]:
        """One run as anyone outside sees it, with its terminal's state now.

        A run waiting on a question carries the question's words as well as
        its id, so Rouh's list can say what it is waiting on rather than a
        number nobody can read.
        """
        out = public_run(run, full=full, terminal=self.p.terminals.alive(run["id"]))
        asked = self.p.views.questions.get(run.get("question") or "")
        if asked and asked.get("open"):
            out["question_text"] = asked.get("text")
        return out

    def _run_id(self, message: dict[str, Any]) -> str:
        run_id = str(message.get("run") or "")
        if run_id not in self.p.views.runs:
            # A run can be named by the start of its id, as a person types it.
            found = [r for r in self.p.views.runs if run_id and r.startswith(run_id)]
            if len(found) == 1:
                return found[0]
            raise rules.Refused(f"there is no run {run_id!r}")
        return run_id

    # -- terminals ---------------------------------------------------------------------

    async def _do_attach(self, m):
        run_id = self._run_id(m)
        terminal = self.p.terminals.get(run_id)
        if terminal is None or not terminal.connected:
            raise rules.Refused("that run has no terminal right now")
        key = f"client-{id(self)}"
        encode = base64.b64encode

        def watcher(data: bytes) -> None:
            self.push({"t": "tty", "run": run_id, "b64": encode(data).decode()})

        if self.surface == "terminal" and m.get("cols") and m.get("rows"):
            before = (terminal.cols, terminal.rows)
            await terminal.resize(int(m["cols"]), int(m["rows"]))
            if (terminal.cols, terminal.rows) != before:
                self._sized(run_id, terminal)
        terminal.watchers[key] = watcher
        first = run_id not in self.attached
        self.attached[run_id] = time.time()
        # With history, the run's recent output rather than its screen alone, so
        # a page can scroll back through it (D50).
        shown = terminal.history() if m.get("history") else terminal.screen_ansi()
        self.push({"t": "screen", "run": run_id, "b64": encode(shown).decode(),
                   "cols": terminal.cols, "rows": terminal.rows,
                   # Whose size the screen is drawn for: a page that opens a
                   # run a real terminal already has open shows it at that
                   # terminal's size, and never pushes its own box's (D52).
                   "sized_by": self.sizing_terminal(run_id)})
        if first:
            self.p.list.append("run.attached", run=run_id, by=self.device_id,
                               body={"surface": self.surface})
        if self.surface == "terminal":
            await terminal.nudge_redraw()
        return {"cols": terminal.cols, "rows": terminal.rows,
                "driver": self.p.runs.driver(run_id),
                "sized_by": self.sizing_terminal(run_id)}

    async def _do_detach(self, m):
        await self._detach(self._run_id(m))
        return {}

    async def _detach(self, run_id: str) -> None:
        if run_id not in self.attached:
            return
        self.attached.pop(run_id, None)
        terminal = self.p.terminals.get(run_id)
        if terminal is not None:
            terminal.watchers.pop(f"client-{id(self)}", None)
            # The last real terminal has gone: its size is nobody's now, and a
            # page watching may take the run's terminal to its own box (D52).
            if self.surface == "terminal" and self.sizing_terminal(run_id) is None:
                self._sized(run_id, terminal, by=None)
        if self.p.runs.driver(run_id) == self.device_id and not any(
                c is not self and run_id in c.attached and c.device_id == self.device_id
                for c in self.p.clients):
            await self.p.runs.give(run_id, by=self.device_id)
        if run_id in self.p.views.runs:
            self.p.list.append("run.detached", run=run_id, by=self.device_id,
                               body={"surface": self.surface})

    async def _do_take(self, m):
        run_id = self._run_id(m)
        if self.surface == "voice":
            # "Let me drive" said out loud: the keyboard goes to the terminal
            # that has the run open, which is where the person's hands are.
            terminals = sorted((c for c in self.p.clients if c.surface == "terminal"
                                and run_id in c.attached), key=lambda c: c.attached[run_id])
            if not terminals:
                raise rules.Refused("nobody has that run open in a terminal. Open it there first "
                                    "with one attach, then ask again.")
            target = terminals[-1]
        else:
            if run_id not in self.attached:
                raise rules.Refused("attach to the run first")
            target = self
        # Hands in a real terminal beat a page's (D52). A browser holds a
        # run's keyboard for two minutes after the last key, so `one take`
        # from a terminal met "your browser is already driving it" and the
        # person could not type anywhere. The page is told it is watching.
        driver = self.p.runs.driver(run_id)
        held = self.p.runs.takeovers.get(run_id)
        if (driver and driver != target.device_id and target.surface == "terminal"
                and held is not None and held.direct):
            await self.hand_back(run_id, driver)
        self.p.runs.take(run_id, target.device_id, asked_by=self.device_id,
                         direct=target.surface == "browser")
        target.push({"t": "driving", "run": run_id})
        return {"driver": target.device_id}

    async def _do_give(self, m):
        run_id = self._run_id(m)
        driver = self.p.runs.driver(run_id)
        if driver is None:
            return {}
        if self.surface != "voice" and driver != self.device_id:
            raise rules.Refused(f"{self.p.device_name(driver)} is driving it, not you")
        await self.hand_back(run_id, driver)
        return {}

    async def hand_back(self, run_id: str, driver: str) -> None:
        """Hand a run back, and tell whoever was driving that they are watching."""
        await self.p.runs.give(run_id, by=self.device_id)
        for client in list(self.p.clients):
            if client.device_id == driver and run_id in client.attached:
                client.push({"t": "watching", "run": run_id})

    async def _do_input(self, m):
        run_id = self._run_id(m)
        if m.get("b64"):
            data = base64.b64decode(m["b64"])
        else:
            data = str(m.get("text") or "").encode("utf-8")
        # A dropped file's path comes in as a paste, which is the only way
        # Claude Code turns it into an attachment (D52).
        await self.p.runs.type_in(run_id, self.device_id, data,
                                  paste=bool(m.get("paste")))
        return {}

    async def _do_scroll(self, m):
        run_id = self._run_id(m)
        if run_id not in self.attached:
            raise rules.Refused("attach to the run first")
        await self.p.runs.scroll(run_id, self.device_id, int(m.get("lines") or 0),
                                 int(m.get("col") or 1), int(m.get("row") or 1))
        return {}

    async def _do_mouse(self, m):
        run_id = self._run_id(m)
        if run_id not in self.attached:
            raise rules.Refused("attach to the run first")
        await self.p.runs.mouse(run_id, self.device_id, base64.b64decode(m.get("b64") or ""))
        return {}

    async def _do_resize(self, m):
        run_id = self._run_id(m)
        # A browser sizes a run's terminal to its window (D50), unless somebody
        # else has the run's keyboard: then its size is theirs.
        driver = self.p.runs.driver(run_id)
        if self.surface == "browser" and driver and driver != self.device_id:
            raise rules.Refused(f"{self.p.device_name(driver)} has its keyboard, and sets its size")
        # A real terminal is a window of its own, and the person who opened it
        # is looking at it: while it has the run open, the run's terminal is
        # that terminal's size and nothing else may change it (D52). Before
        # this, a page's own box pushed a size back the moment it was clicked,
        # and the terminal the person was typing in shrank under them.
        sizer = self.sizing_terminal(run_id)
        if sizer and self.surface != "terminal":
            raise rules.Refused(f"{self.p.device_name(sizer)} has this run open in a terminal, "
                                "and its size is that terminal's")
        terminal = self.p.terminals.get(run_id)
        if terminal is None:
            return {}
        before = (terminal.cols, terminal.rows)
        await terminal.resize(int(m["cols"]), int(m["rows"]))
        if (terminal.cols, terminal.rows) != before:
            self._sized(run_id, terminal)
        return {"cols": terminal.cols, "rows": terminal.rows}

    def sizing_terminal(self, run_id: str) -> str | None:
        """The real terminal that has this run open, if another connection is
        one (D52). While there is one, the run's terminal is its size."""
        for client in list(self.p.clients):
            if client is not self and client.surface == "terminal" and run_id in client.attached:
                return client.device_id
        return None

    def _sized(self, run_id: str, terminal, by: str | None = "") -> None:
        """Tell everyone else watching a run its terminal's new size (D51).

        What the run draws next is drawn for that size. On 15 September two
        pages had one run open, each at its own size, and one of them showed
        Claude Code's lines drawn for the other's width. ``by`` of None says
        the size is nobody's now: the last real terminal has closed, and a
        page may size the run to its own box again (D52).
        """
        who = self.device_id if by == "" else by
        for client in list(self.p.clients):
            if client is not self and run_id in client.attached:
                client.push({"t": "size", "run": run_id, "cols": terminal.cols,
                             "rows": terminal.rows, "by": who,
                             "terminal": bool(who) and self.surface == "terminal"})

    # -- devices -------------------------------------------------------------------------

    async def _do_pair(self, m):
        surface = str(m.get("surface") or "browser")
        name = str(m.get("name") or "").strip()[:40] or surface
        if surface == "browser" and m.get("direct"):
            # A browser device made at once, for whoever holds this program's socket on the
            # machine itself: the worker's start, pairing Rouh's own page in the containers,
            # where Rouh passes the program's pages on to a person already signed in to Rouh
            # (`rouh/onebridge.py`). Never over the network, the same as a terminal or a voice.
            if not self.local:
                raise rules.Refused("a browser can only be paired directly on the server itself")
            token = new_token()
            device_id = new_device_id(name)
            self.p.list.append("device.paired", by=self.device_id, body={
                "device": device_id, "name": name, "surface": "browser", "token_hash": hash_token(token)})
            return {"device": device_id, "token": token}
        if surface == "browser":
            code = self.p.pairing.issue(surface="browser", name=name, by=self.device_id)
            self.p.list.append("pair.code-issued", by=self.device_id,
                               body={"surface": "browser", "name": name})
            return {"code": code.code, "expires_in": int(code.expires - time.time()),
                    "url": f"{self.p.settings.public_url}/pair"}
        if surface not in ("terminal", "voice"):
            raise rules.Refused(f"there is no surface called {surface!r}")
        if not self.local:
            raise rules.Refused("a terminal or a voice can only be paired on the server itself")
        token = new_token()
        device_id = new_device_id(name)
        self.p.list.append("device.paired", by=self.device_id, body={
            "device": device_id, "name": name, "surface": surface, "token_hash": hash_token(token)})
        return {"device": device_id, "token": token}

    async def _do_revoke(self, m):
        device_id = str(m.get("device") or "")
        if device_id not in self.p.views.devices:
            raise rules.Refused(f"there is no device {device_id!r}")
        self.p.list.append("device.revoked", by=self.device_id, body={"device": device_id})
        return {}

    # -- closing -------------------------------------------------------------------------

    async def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        # A free chat's turn ends with the connection that asked for it: that is how it is stopped.
        for task in list(self._chats):
            task.cancel()
        self.p.transcripts.forget(self)
        for run_id in list(self.attached):
            with contextlib.suppress(Exception):
                await self._detach(run_id)
        self.p.clients.discard(self)
        self._sender.cancel()
