"""A chat answered by a live Claude Code session: one process per chat, kept running between its messages.

Petar, 3 December 2026, trying Rouh's ordinary chats on Claude Code behind a switch of his own
(`rouh/claude_code_chats.py`): "every message shouldn't start a new process, those messages should be
attached to the claude code run already there. only if the session is off, then it needs time to resume".

So where a free chat's turn (`one/claude_chat.py` `chat`) starts Claude Code in print mode, hands it one
message and closes its input, this keeps the process: Claude Code is started with stream-json input, and
every message of the chat is written to the same process as one more line on its input, its answer read
until Claude Code's ``result`` for it. The process is the session; its id comes back with every answer, and
the core keeps it with the chat.

* **Live, then resumed.** A chat's process is kept while the chat is used (`Pool`). One left alone for
  `IDLE_SECONDS` is ended, and so is the least recently used when more than `MOST_LIVE` would be running;
  the next message starts it again with ``--resume`` and the session id the core keeps, which takes Claude
  Code a few seconds and is said in the chat while it happens (the event ``starting``, with ``resuming``).
  A session Claude Code cannot carry on any more is started fresh once, and the answer says so (``lost``).
  A process that died between two messages (a crash, the program restarting) is found dead at the next and
  resumed the same way.
* **Stop is an interrupt.** The core stops a turn by closing its connection, which cancels the turn here:
  Claude Code is sent its own ``interrupt`` control request, which ends the answer it is writing and keeps
  the session and the process; its ``result`` for the stopped turn is read and dropped, so the next message
  starts clean. Only a process that does not answer the interrupt in `INTERRUPT_WAIT` seconds is killed,
  and the next message resumes it.
* **A changed chat is a new process.** The options and the system prompt a process was started with are
  its `signature`; a message whose differ (another model, Rouh's rules changed, a switch of the chat's Chat
  Options, which the core sends as ``tools`` and ``stamp``) ends the old process and resumes the same session
  in a new one, so nothing is forgotten.
* **The same rules as a free chat.** Who may use which Claude Code connection, its environment, its
  folder or checkout of the workspace, the job it runs as and the events it pushes are `claude_chat`'s
  own (`session_env`, `status`, `Checkout`, `Reading`, `argv_for`), unchanged.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Callable

from . import rules
from .claude_chat import (CONNECTIONS, NOT_CONNECTED, ROUH_NOT_CONNECTED, SESSION_ID, USER_ID, CHAT_ID, Checkout,
                          Reading, _browser_config, _carry_session, argv_for, content_of, folder_for, session_env,
                          status)
from .claude_ask import find_claude

log = logging.getLogger("one.claude_live")

#: How long a chat's process is kept with nothing asked of it, in seconds.
IDLE_SECONDS = 20 * 60
#: How many chats' processes may run at once; the least recently used idle one goes first.
MOST_LIVE = 6
#: How long an interrupted turn's ``result`` is waited for before its process is killed.
INTERRUPT_WAIT = 10
#: The longest one turn may take.
MOST_SECONDS = 3600
#: A live chat's job id, as the core makes it (`rouh/claude_code_chats.py` `job_of`).
JOB_ID = re.compile(r"^cc-[A-Za-z0-9_.-]{1,78}$")
#: A time zone's name as the core sends it ("Europe/Sofia", "UTC").
TZ_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_+-]{0,30}(?:/[A-Za-z0-9_+-]{1,30}){0,2}$")


class Live:
    """One chat's Claude Code process."""

    def __init__(self, chat: str, user: str, connection: str, job: str) -> None:
        self.chat, self.user, self.connection, self.job = chat, user, connection, job
        self.proc: asyncio.subprocess.Process | None = None
        self.session = ""
        self.signature = ""
        self.folder: Path | None = None
        self.checkout: Checkout | None = None
        self.started_at = 0.0
        self.used_at = time.monotonic()
        self.turns = 0
        self.busy = False
        self.lock = asyncio.Lock()
        self.err: list[str] = []
        self._eating: asyncio.Task | None = None

    def alive(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    def said(self) -> str:
        return "\n".join(self.err)

    async def start(self, argv: list[str], env: dict[str, str], holders: dict | None) -> None:
        self.err = []
        self.proc = await asyncio.create_subprocess_exec(
            *argv, cwd=str(self.folder), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, env=env, limit=32 << 20, start_new_session=True)
        self.started_at = time.time()
        self.turns = 0
        if self.job and holders is not None:
            # The process is its job's for as long as it lives, as a run's holder is its run's
            # (`claude_chat._one_try`): the run door and the control socket know it by its pid.
            from . import peers

            holders[self.proc.pid] = (self.job, peers.started(self.proc.pid))
        proc = self.proc

        async def eat() -> None:
            assert proc.stderr is not None
            async for raw in proc.stderr:
                self.err.append(raw.decode("utf-8", "replace").rstrip())
                del self.err[:-20]

        self._eating = asyncio.ensure_future(eat())

    async def end(self, holders: dict | None, why: str = "") -> None:
        """The process ended: its input closed, which Claude Code ends on, then terminated, then killed."""
        proc, self.proc = self.proc, None
        if proc is None:
            return
        if holders is not None:
            holders.pop(proc.pid, None)
        if proc.returncode is None:
            with contextlib.suppress(Exception):
                if proc.stdin is not None:
                    proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except asyncio.TimeoutError:
                with contextlib.suppress(ProcessLookupError):
                    proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), 5)
                except asyncio.TimeoutError:
                    with contextlib.suppress(ProcessLookupError):
                        proc.kill()
                    with contextlib.suppress(Exception):
                        await asyncio.wait_for(proc.wait(), 5)
        if self._eating is not None:
            self._eating.cancel()
        log.info("chat %s: its Claude Code process %s ended%s", self.chat, proc.pid, f" ({why})" if why else "")

    async def write(self, message: dict) -> None:
        assert self.proc is not None and self.proc.stdin is not None
        self.proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        await self.proc.stdin.drain()

    async def drain_stale(self) -> None:
        """Anything the process printed between two turns, read and dropped, so an old ``result`` never ends
        the next turn."""
        if self.proc is None or self.proc.stdout is None:
            return
        while True:
            try:
                raw = await asyncio.wait_for(self.proc.stdout.readline(), 0.05)
            except asyncio.TimeoutError:
                return
            if not raw:
                return

    async def read_turn(self, reading: Reading) -> bool:
        """Claude Code's lines for one turn, until its ``result``: True, or False when the process ended first."""
        assert self.proc is not None and self.proc.stdout is not None
        while True:
            raw = await self.proc.stdout.readline()
            if not raw:
                return False
            await reading.line(raw.decode("utf-8", "replace"))
            if reading.foreign or reading.result:
                return True


class Pool:
    """Every chat's live Claude Code process, in the one program."""

    def __init__(self, settings, docs=None, holders: dict | None = None) -> None:
        self.s, self.docs, self.holders = settings, docs, holders
        self.live: dict[str, Live] = {}
        self._reaper: asyncio.Task | None = None

    # -- keeping the pool small --------------------------------------------------------------

    def _reap_soon(self) -> None:
        if self._reaper is None or self._reaper.done():
            self._reaper = asyncio.ensure_future(self._reap())

    async def _reap(self) -> None:
        while self.live:
            await asyncio.sleep(30)
            now = time.monotonic()
            for key, one in list(self.live.items()):
                if not one.busy and (not one.alive() or now - one.used_at > IDLE_SECONDS):
                    self.live.pop(key, None)
                    await one.end(self.holders, "left alone" if one.alive() else "it had stopped")

    async def _make_room(self, keep: str) -> None:
        running = [o for k, o in self.live.items() if k != keep and o.alive()]
        while len(running) >= MOST_LIVE:
            idle = [o for o in running if not o.busy]
            if not idle:
                return      # every one is answering: one more, for now, rather than a turn refused
            oldest = min(idle, key=lambda o: o.used_at)
            running.remove(oldest)
            await oldest.end(self.holders, f"more than {MOST_LIVE} chats were live")

    def listing(self, user: str = "") -> list[dict]:
        now = time.monotonic()
        return [{"chat": o.chat, "user": o.user, "pid": o.proc.pid if o.proc else 0, "alive": o.alive(),
                 "session": o.session, "turns": o.turns, "busy": o.busy, "idle_s": int(now - o.used_at),
                 "started_at": o.started_at}
                for o in self.live.values() if not user or o.user == user]

    async def close(self, *, user: str = "", chats: list[str] | None = None) -> int:
        """End these chats' processes, or every one of this user's: Rouh's switch turned off."""
        gone = 0
        for key, one in list(self.live.items()):
            if (chats and one.chat in chats) or (not chats and user and one.user == user):
                async with one.lock:
                    self.live.pop(key, None)
                    if one.alive():
                        gone += 1
                    await one.end(self.holders, "Rouh's switch turned it off")
        return gone

    # -- a turn ------------------------------------------------------------------------------

    async def turn(self, *, chat_id: str, user: str, connection: str, message: Any, session: str = "",
                   options: dict | None = None, job: str = "", system: str = "",
                   push: Callable[[dict], Any], timeout: float = 1800) -> dict[str, Any]:
        options = options or {}
        if not CHAT_ID.match(chat_id or "") or not USER_ID.match(user or ""):
            raise rules.Refused("claude_live needs a chat id and its user")
        if connection not in CONNECTIONS:
            raise rules.Refused("a live chat runs on Rouh's connection or the person's own")
        if job and (connection != "rouh" or not JOB_ID.match(job) or job != f"cc-{chat_id}"):
            raise rules.Refused("only a chat on Rouh's own connection runs as a job, under its own id")
        content = content_of(message)
        key = f"{user}/{chat_id}"
        one = self.live.get(key)
        if one is None or one.connection != connection or one.job != job:
            if one is not None:
                await one.end(self.holders, "its connection changed")
            one = self.live[key] = Live(chat_id, user, connection, job)
        self._reap_soon()
        wait = min(max(float(timeout or 1800), 30), MOST_SECONDS)
        async with one.lock:
            one.busy = True
            try:
                return await self._turn(one, content, session if SESSION_ID.match(session or "") else "",
                                        options, system, push, wait)
            finally:
                one.busy = False
                one.used_at = time.monotonic()

    async def _ready(self, one: Live, options: dict, system: str) -> tuple[list[str], dict[str, str], str]:
        """The command line, environment and signature a process for this chat starts with."""
        binary = find_claude(self.s.claude)
        if not binary:
            raise rules.Refused("Claude Code is not on this machine for the worker's user")
        env = session_env(self.s, one.user, one.connection)
        # The person's own clock (`rouh/claude_code_chats.py` `_zone_name`): Claude Code's environment says
        # "Today's date" in the process's time zone, which is the machine's UTC unless told, a day off for part
        # of every night east of it (Petar, 4 December 2026).
        tz = str(options.get("tz") or "")
        if TZ_NAME.match(tz):
            env["TZ"] = tz
        where = str(options.get("where") or "own")
        browser = bool(options.get("browser"))
        if one.job and where == "workspace" and self.docs is not None:
            if one.checkout is None:
                one.checkout = Checkout(self.s, self.docs, one.job, "Chat on Claude Code")
            folder = one.checkout.path
        else:
            one.checkout = None
            folder = folder_for(self.s, one.chat, "own" if one.job else where, one.user)
        may = str(options.get("may") or "edit")
        if may not in ("read", "edit", "all"):
            may = "edit"
        model, effort = str(options.get("model") or ""), str(options.get("effort") or "")
        # What the chat's Chat Options leave Claude Code (`claude_chat.tools_denied`), and the stamp of every
        # option the core applies (`rouh/claude_code_chats.py` `applied`): a change to either is a new process
        # carrying the same session on, as a changed system prompt is.
        tools = options.get("tools") if isinstance(options.get("tools"), dict) else {}
        tools = {k: tools[k] is not False for k in ("rouh", "llm") if k in tools}
        stamp = str(options.get("stamp") or "")[:64]
        signature = hashlib.sha256(json.dumps([one.connection, one.job, str(folder), where, may, browser, model,
                                               effort, system, tools, stamp, env.get("TZ", "")], sort_keys=True).encode()).hexdigest()[:16]
        return [binary, may, model, effort, str(int(browser)), where, json.dumps(tools)], env, signature

    async def _start(self, one: Live, parts: list[str], env: dict[str, str], signature: str, system: str,
                     session: str, push) -> None:
        binary, may, model, effort, browser, where, tools = parts
        browser_on = browser == "1"
        if not (await status(binary, env, one.connection)).get("connected"):
            raise rules.Refused(ROUH_NOT_CONNECTED if one.connection == "rouh" else NOT_CONNECTED)
        if one.checkout is not None:
            one.folder = await one.checkout.ready()
        else:
            one.folder = folder_for(self.s, one.chat, "own" if one.job else where, one.user)
        if one.job:
            env["ONE_RUN"] = one.job
            env["ONE_SOCKET"] = str(self.s.socket)
            from . import agent_environment as ae

            path = [p for p in env.get("PATH", ae.SAFE_PATH).split(":") if p]
            if os.path.isdir(ae.OWN_BIN) and ae.OWN_BIN not in path:
                path.insert(0, ae.OWN_BIN)
            if os.path.isdir(ae.GUARD_BIN) and ae.GUARD_BIN not in path:
                path.append(ae.GUARD_BIN)
            env["PATH"] = ":".join(path)
            _carry_session(env, session, one.folder)
            mcp_file = await self.docs.seed_trust(str(one.folder), space="assistant",
                                                  bypass=self.s.access == "full") if self.docs is not None else ""
        else:
            mcp_file = _browser_config(folder_for(self.s, one.chat, "own", one.user)) if browser_on else ""
        argv = argv_for(binary, model=model, effort=effort, may=may, system="", session=session,
                        browser={"on": True} if browser_on else None, mcp_file=mcp_file, as_job=bool(one.job),
                        tools=json.loads(tools))
        if system.strip():
            # In a file of its own, never on the command line: Rouh's whole system prompt is long, and a
            # file kept beside the chat's own Claude Code folder, never in the workspace it may commit.
            prompts = Path(self.s.data) / "free-chat" / "prompts"
            prompts.mkdir(parents=True, exist_ok=True)
            with contextlib.suppress(OSError):
                os.chmod(prompts, 0o700)
            file = prompts / f"{one.chat}.txt"
            file.write_text(system, encoding="utf-8")
            argv += ["--append-system-prompt-file", str(file)]
        await one.start(argv, env, self.holders)
        one.session, one.signature = session, signature
        log.info("chat %s: Claude Code process %s %s", one.chat, one.proc.pid if one.proc else "?",
                 f"resuming session {session}" if session else "starting a new session")

    async def _turn(self, one: Live, content: list[dict], session: str, options: dict, system: str, push,
                    wait: float) -> dict[str, Any]:
        began = time.monotonic()
        parts, env, signature = await self._ready(one, options, system)
        # The session the core keeps wins over the one this process has, only when the process has none or
        # the core started a fresh one (its Start again): then the old process goes.
        if one.alive() and (one.signature != signature or (session and one.session and session != one.session)
                            or (not session and one.session)):
            await one.end(self.holders, "its options or rules changed" if one.signature != signature
                          else "the chat asked for another session")
        lost = False
        resumed = False
        was_live = False
        for attempt in (1, 2, 3):
            was_live = one.alive()
            if not was_live:
                await self._make_room(f"{one.user}/{one.chat}")
                carry = session
                await _push(push, {"k": "starting", "resuming": bool(carry), "session": carry})
                await self._start(one, parts, dict(env), signature, system, carry, push)
                resumed = bool(carry)
            elif one.checkout is not None:
                # Main as it is now under the live process, as a free chat's checkout before every message.
                await one.checkout.sync()
            await one.drain_stale()
            reading = Reading(push, own=one.connection == "own")
            await one.write({"type": "user", "message": {"role": "user", "content": content}})
            try:
                finished = await asyncio.wait_for(one.read_turn(reading), wait)
            except BaseException:
                # Stopped (the core closed its connection) or out of time: the answer is interrupted, the
                # session and its process kept.
                await asyncio.shield(self._interrupt(one, reading))
                raise
            if reading.foreign:
                await one.end(self.holders, "not the person's own subscription")
                raise rules.Refused(f"{NOT_CONNECTED} Claude Code was signed in with {reading.foreign}, not your "
                                    "own subscription, so nothing was asked.")
            if finished:
                break
            # The process ended before its answer.
            said = one.said()
            await one.end(self.holders, "it ended in the middle of a turn")
            if reading.text:
                break
            if (one.session or session) and "no conversation found" in said.lower() and not lost:
                log.warning("chat %s: session %s could not be carried on; starting a fresh one", one.chat,
                            one.session or session)
                session, one.session, lost = "", "", True
                await _push(push, {"k": "lost"})
                continue
            if was_live and attempt == 1:
                # Found dead at this message (it ended since the last one): resumed once.
                log.warning("chat %s: its process had stopped (%s); resuming it", one.chat,
                            (said.splitlines() or ["no words"])[-1][:200])
                continue
            last = (said.strip().splitlines() or ["it stopped"])[-1]
            raise rules.Refused(f"Claude Code could not answer: {last[:300]}")
        one.turns += 1
        if reading.session:
            one.session = reading.session
        got = reading.answer()
        got.update(fresh=not resumed and not was_live, lost=lost, resumed=resumed, live=was_live,
                   pid=one.proc.pid if one.proc else 0, turns_in_process=one.turns,
                   ms=int((time.monotonic() - began) * 1000), folder=str(one.folder or ""))
        if one.checkout is not None:
            words = " ".join(str(b.get("text") or "") for b in content if b.get("type") == "text")
            got["landed"] = await one.checkout.land(words)
        return got

    async def _interrupt(self, one: Live, reading: Reading) -> None:
        """Claude Code's own interrupt, and its stopped turn's ``result`` read and dropped; a process that does
        not answer it is killed, and resumed at the next message."""
        if not one.alive():
            return
        try:
            await one.write({"type": "control_request", "request_id": f"stop-{int(time.time() * 1000)}",
                             "request": {"subtype": "interrupt"}})
            reading.result = {}
            await asyncio.wait_for(one.read_turn(reading), INTERRUPT_WAIT)
            if reading.session:
                one.session = reading.session
            log.info("chat %s: its turn was interrupted; the process %s goes on", one.chat,
                     one.proc.pid if one.proc else "?")
        except Exception:  # noqa: BLE001 - a process that cannot be interrupted is ended
            log.warning("chat %s: the interrupt was not answered; ending its process", one.chat)
            await one.end(self.holders, "it did not answer the interrupt")


async def _push(push, event: dict) -> None:
    got = push(event)
    if asyncio.iscoroutine(got):
        await got
