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
* **Talking while it answers is steering** (Petar, 4 December 2026, task 216: Hermes and OpenClaw both let
  the person send while it works). A message the core sends with ``steer`` while a turn is being read is
  written into the same process at once (`Pool.steer`), which Claude Code folds into the answer it is
  writing. The process repeats every message it takes (``--replay-user-messages``), so a message written
  just after its answer ended is known by its missing echo, and read as one more answer of the same turn.
* **What a turn cost, and how full the session is.** Claude Code's ``result`` counts tokens and list price
  for its whole process, so each turn is the difference from the last (`Live.per_turn`); the size of the
  conversation is the last request's own count, out of the model's window (``context``). Claude Code
  shortening its conversation (``/compact``, or by itself when it is full) is pushed as ``compacted`` and
  said in the chat, never silent.
* **A side question forks the session** (`Pool.btw`, the chat's ``/btw``): Claude Code is asked once in print
  mode with ``--resume`` and ``--fork-session``, so it knows the whole conversation and the session itself
  is left exactly as it was.
* **Ready before the message** (Petar, 13 December 2026, task 232: "we have to start/resume Claude code
  sessions on chat open, not on first message"). `Pool.warm` starts a chat's process with no message: the
  chat the person has just opened (its session resumed), and the spare, the very chat they make next (its id
  kept for it by the core). It is started exactly as its first message would start it, with the same signature, so the message
  finds it alive and only writes into it; one whose message comes with other options or rules is started
  again as before, so nothing is ever answered by a process told another chat's context. A warm process never
  pushes out one that has answered (`_make_room`), at most `MOST_WARMING` start at once, and one never asked
  anything goes after `IDLE_SECONDS` like any other. The turn says it found one (``warm``).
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
                          MERGES, ReadingView, Reading, _browser_config, _carry_session, _one_try, argv_for, clashed,
                          content_of, folder_for, session_env, status)
from .claude_ask import find_claude

log = logging.getLogger("one.claude_live")

#: How long a chat's process is kept with nothing asked of it, in seconds.
IDLE_SECONDS = 20 * 60
#: How many chats' processes may run at once; the least recently used idle one goes first.
MOST_LIVE = 6
#: How many processes may be started ahead of a message at once (`Pool.warm`).
MOST_WARMING = 2
#: How long an interrupted turn's ``result`` is waited for before its process is killed.
INTERRUPT_WAIT = 10
#: The longest one turn may take.
MOST_SECONDS = 3600
#: A live chat's job id, as the core makes it (`rouh/claude_code_chats.py` `job_of`).
JOB_ID = re.compile(r"^cc-[A-Za-z0-9_.-]{1,78}$")
#: A time zone's name as the core sends it ("Europe/Sofia", "UTC").
TZ_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_+-]{0,30}(?:/[A-Za-z0-9_+-]{1,30}){0,2}$")
#: What Claude Code says when its sign-in has run out or was taken away, in a turn: the turn is refused as
#: "not connected", so the chat says how to connect again rather than an error.
SIGNED_OUT = re.compile(r"invalid api key|please run /login|oauth token has expired|not logged in|"
                        r"authentication_error|invalid bearer token|401 unauthorized|login required", re.I)
#: The longest a side question (``/btw``) may take.
BTW_SECONDS = 300


class LiveReading(Reading):
    """`Reading`, with what only a live process says: the messages it took (their echo), the size of the
    conversation after each request, the model's window, and Claude Code shortening its conversation."""

    def __init__(self, push, own: bool = True) -> None:
        super().__init__(push, own=own)
        #: How many messages written to the process it has taken (``--replay-user-messages``).
        self.echoed = 0
        #: The tokens the last request read: how full the conversation is now.
        self.context = 0
        self.window = 0
        #: Messages Claude Code said it dropped unread since the last line (`Pool.unsteer`), and who is waiting to
        #: hear of each, by the request's id.
        self.withdrawn = 0
        self.asked: dict[str, asyncio.Future] = {}

    async def line(self, raw: str) -> None:
        text = raw.strip()
        event = None
        if text.startswith("{"):
            with contextlib.suppress(ValueError):
                event = json.loads(text)
        if isinstance(event, dict):
            kind, sub = event.get("type"), event.get("subtype")
            if kind == "user" and event.get("isReplay"):
                self.echoed += 1
                # Read by the model now, not only written to the process: the core takes its waiting mark off.
                await self._send({"k": "took", "uuid": str(event.get("uuid") or "")})
                return
            if kind == "control_response":
                said = event.get("response") or {}
                answer = self.asked.pop(str(said.get("request_id") or ""), None)
                if answer is not None:
                    gone = bool((said.get("response") or {}).get("cancelled"))
                    self.withdrawn += int(gone)
                    if not answer.done():
                        answer.set_result(gone)
                    return
            if kind == "assistant":
                u = (event.get("message") or {}).get("usage") or {}
                used = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens",
                                                         "cache_creation_input_tokens"))
                if used:
                    self.context = used
            elif kind == "system" and sub == "status":
                if event.get("status") == "compacting":
                    await self._send({"k": "compacting"})
                return
            elif kind == "system" and sub == "compact_boundary":
                meta = event.get("compact_metadata") or {}
                self.context = int(meta.get("post_tokens") or 0) or self.context
                await self._send({"k": "compacted", "trigger": str(meta.get("trigger") or ""),
                                  "pre": int(meta.get("pre_tokens") or 0), "post": int(meta.get("post_tokens") or 0)})
                return
            elif kind == "result":
                for u in (event.get("modelUsage") or {}).values():
                    if isinstance(u, dict):
                        self.window = max(self.window, int(u.get("contextWindow") or 0))
        await super().line(raw)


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
        #: Held while the chat's own checkout is made, landed or removed (`Pool.checkout_for`), which may be asked
        #: in the middle of a turn, while `lock` is held.
        self.making = asyncio.Lock()
        self.err: list[str] = []
        self._eating: asyncio.Task | None = None
        #: The turn being read now, and how many messages were written to the process for it (its own and
        #: every one steered in): a message is steered only while this is set (`Pool.steer`).
        self.reading: LiveReading | None = None
        self.written = 0
        #: Claude Code's running totals for this process (`per_turn`), and the conversation's size.
        self.totals: dict[str, float] = {}
        self.context = 0
        self.window = 0
        #: What the process said it answers with (`Reading.source`): it says so once, as it starts.
        self.source = ""
        #: Started ahead of a message (`Pool.warm`): why ("open" or "spare"), and when it was ready, in
        #: time.monotonic(); "" once a message has been answered by it.
        self.warm = ""
        self.warmed_at = 0.0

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
        self.totals = {}
        self.source = ""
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
            # Claude Code's ``init``, if it came before the turn: what it answers with is kept all the same.
            if b'"init"' in raw:
                with contextlib.suppress(ValueError):
                    event = json.loads(raw)
                    if isinstance(event, dict) and event.get("subtype") == "init" and event.get("apiKeySource"):
                        self.source = str(event["apiKeySource"])

    async def read_turn(self, reading: Reading) -> bool:
        """Claude Code's lines for one turn, until its ``result``: True, or False when the process ended first.
        A ``result`` that comes before every message written for the turn was taken is not its end: a message
        steered in just after an answer ended is answered next, and is read as part of the same turn. One taken
        back unread (`Pool.unsteer`) is no longer waited for: a ``result`` kept back for it alone is the end."""
        assert self.proc is not None and self.proc.stdout is not None
        kept, kept_at = {}, -1
        while True:
            raw = await self.proc.stdout.readline()
            if not raw:
                return False
            await reading.line(raw.decode("utf-8", "replace"))
            if reading.foreign:
                return True
            if isinstance(reading, LiveReading) and reading.withdrawn:
                self.written -= reading.withdrawn
                reading.withdrawn = 0
                if kept and kept_at == reading.echoed >= self.written:
                    reading.result = kept
                    return True
            if reading.result:
                if isinstance(reading, LiveReading) and reading.echoed < self.written and not reading.result.get(
                        "is_error"):
                    kept, kept_at, reading.result = reading.result, reading.echoed, {}
                    continue
                return True

    def per_turn(self, result: dict) -> dict:
        """This turn's tokens and list price: Claude Code's totals for the process now, less what they were at
        the end of its last turn."""
        now = {"input": 0.0, "output": 0.0, "cache_read": 0.0, "cache_write": 0.0,
               "usd": float(result.get("total_cost_usd") or 0)}
        for u in (result.get("modelUsage") or {}).values():
            if not isinstance(u, dict):
                continue
            now["input"] += int(u.get("inputTokens") or 0)
            now["output"] += int(u.get("outputTokens") or 0)
            now["cache_read"] += int(u.get("cacheReadInputTokens") or 0)
            now["cache_write"] += int(u.get("cacheCreationInputTokens") or 0)
        before = self.totals
        self.totals = now
        return {k: max(0.0, v - float(before.get(k) or 0)) for k, v in now.items()}


class Pool:
    """Every chat's live Claude Code process, in the one program."""

    def __init__(self, settings, docs=None, holders: dict | None = None) -> None:
        self.s, self.docs, self.holders = settings, docs, holders
        self.live: dict[str, Live] = {}
        self._reaper: asyncio.Task | None = None
        #: The processes being started ahead of a message now (`warm`).
        self._warming = 0
        #: The read-only view of main every workspace chat starts in, shared (`claude_chat.ReadingView`).
        self.reading = ReadingView(settings)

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

    async def _make_room(self, keep: str, *, warming: str = "") -> bool:
        """Room for one more process, the least recently used idle one ended for it, a process started ahead
        of a message and never asked anything first. False when there is none to end: a message starts one
        more all the same, rather than be refused. A spare (`warming` "spare") ends only another process
        started ahead and never asked; a chat being opened ends what its first message would."""
        running = [o for k, o in self.live.items() if k != keep and o.alive()]
        while len(running) >= MOST_LIVE:
            idle = [o for o in running if not o.busy]
            if warming == "spare":
                idle = [o for o in idle if o.warm and not o.turns]
            if not idle:
                return False    # every one is answering: one more, for now, rather than a turn refused
            unasked = [o for o in idle if o.warm and not o.turns]
            oldest = min(unasked or idle, key=lambda o: o.used_at)
            running.remove(oldest)
            await oldest.end(self.holders, f"more than {MOST_LIVE} chats were live")
        return True

    def listing(self, user: str = "") -> list[dict]:
        now = time.monotonic()
        return [{"chat": o.chat, "user": o.user, "pid": o.proc.pid if o.proc else 0, "alive": o.alive(),
                 "session": o.session, "turns": o.turns, "busy": o.busy, "idle_s": int(now - o.used_at),
                 "started_at": o.started_at, "context": o.context, "window": o.window, "warm": o.warm}
                for o in self.live.values() if not user or o.user == user]

    async def close(self, *, user: str = "", chats: list[str] | None = None, why: str = "", forget: bool = False,
                    now: bool = False) -> int:
        """End these chats' processes, or every one of this user's: Rouh's switch turned off, the person signed
        out, a fresh session asked for (``/new``), or the chat deleted, which ``forget``s its system prompt's
        file too. ``now`` interrupts a turn being answered rather than waiting for it."""
        gone = 0
        for key, one in list(self.live.items()):
            if (chats and one.chat in chats and (not user or one.user == user)) or (not chats and user and one.user == user):
                if now and one.busy and one.alive():
                    await one.end(self.holders, why or "it was closed")
                async with one.lock:
                    self.live.pop(key, None)
                    if one.alive():
                        gone += 1
                    await one.end(self.holders, why or "Rouh's switch turned it off")
        if forget:
            for chat in chats or []:
                if CHAT_ID.match(chat or ""):
                    with contextlib.suppress(OSError):
                        (Path(self.s.data) / "free-chat" / "prompts" / f"{chat}.txt").unlink()
        return gone

    async def steer(self, *, chat_id: str, user: str, message: Any, uid: str = "") -> bool:
        """A message the person sent while this chat's answer is being written, written into its process at
        once: Claude Code folds it into that answer. False when no answer of the chat is being read now (it
        has ended, or not begun), and the core answers it as the next message. ``uid`` names it, so it can be
        taken back until Claude Code reads it (`unsteer`), and so its echo says which was read."""
        one = self.live.get(f"{user}/{chat_id}")
        if one is None or one.reading is None or not one.alive():
            return False
        content = content_of(message)
        try:
            await one.write({"type": "user", **({"uuid": uid} if uid else {}),
                             "message": {"role": "user", "content": content}})
        except Exception:  # noqa: BLE001 - a process that went away takes nothing
            return False
        one.written += 1
        log.info("chat %s: a message was steered into its answer", one.chat)
        return True

    async def unsteer(self, *, chat_id: str, user: str, uid: str) -> bool:
        """A steered message taken back before Claude Code read it: its own ``cancel_async_message``. True only
        when it says the message was dropped; one already read, or a process that does not answer, is False."""
        one = self.live.get(f"{user}/{chat_id}")
        reading = one.reading if one is not None else None
        if one is None or reading is None or not uid or not one.alive():
            return False
        rid = f"drop-{uid}"
        answer = reading.asked[rid] = asyncio.get_running_loop().create_future()
        try:
            await one.write({"type": "control_request", "request_id": rid,
                             "request": {"subtype": "cancel_async_message", "message_uuid": uid}})
            gone = await asyncio.wait_for(asyncio.shield(answer), 5)
        except Exception:  # noqa: BLE001 - not known to be dropped, so not said to be
            return False
        if gone:
            log.info("chat %s: a message steered in was taken back unread", one.chat)
        return gone

    def status_of(self, *, chat_id: str, user: str) -> dict:
        """What ``/status`` says of a chat's process: whether it is running, answering, and how full it is."""
        one = self.live.get(f"{user}/{chat_id}")
        if one is None:
            return {"alive": False}
        return {"alive": one.alive(), "busy": one.busy, "pid": one.proc.pid if one.proc else 0,
                "session": one.session, "turns": one.turns, "context": one.context, "window": one.window,
                "idle_s": int(time.monotonic() - one.used_at), "started_at": one.started_at}

    async def btw(self, *, chat_id: str, user: str, connection: str, message: Any, session: str = "",
                  options: dict | None = None, push: Callable[[dict], Any]) -> dict[str, Any]:
        """A side question (``/btw``): Claude Code asked once, on a fork of the chat's session, so it knows the
        whole conversation and the session goes on exactly as it was. Only reading tools, and none of Rouh's."""
        options = options or {}
        if not CHAT_ID.match(chat_id or "") or not USER_ID.match(user or ""):
            raise rules.Refused("claude_live needs a chat id and its user")
        if connection not in CONNECTIONS:
            raise rules.Refused("a live chat runs on Rouh's connection or the person's own")
        binary = find_claude(self.s.claude)
        if not binary:
            raise rules.Refused("Claude Code is not on this machine for the worker's user")
        env = session_env(self.s, user, connection)
        tz = str(options.get("tz") or "")
        if TZ_NAME.match(tz):
            env["TZ"] = tz
        if not (await status(binary, env, connection)).get("connected"):
            raise rules.Refused(ROUH_NOT_CONNECTED if connection == "rouh" else NOT_CONNECTED)
        # Where the chat's session lives: its live process's folder (a job's checkout of the workspace) when it
        # has one, so Claude Code finds the session there, else the chat's own folder.
        one = self.live.get(f"{user}/{chat_id}")
        folder = one.folder if one is not None and one.folder is not None and one.folder.is_dir() \
            else folder_for(self.s, chat_id, "own", user)
        session = session if SESSION_ID.match(session or "") else ""
        _carry_session(env, session, folder)
        argv = argv_for(binary, model=str(options.get("model") or ""), effort=str(options.get("effort") or ""),
                        may="read", system="", session=session, browser=None)
        if session:
            argv.append("--fork-session")
        reading, code, said = await _one_try(argv, folder, content_of(message), push, BTW_SECONDS, env,
                                             own=connection == "own")
        if reading.foreign:
            raise rules.Refused(f"{NOT_CONNECTED} Claude Code was signed in with {reading.foreign}.")
        if not reading.result and not reading.text:
            if SIGNED_OUT.search(said or ""):
                raise rules.Refused(ROUH_NOT_CONNECTED if connection == "rouh" else NOT_CONNECTED)
            last = ((said or "").strip().splitlines() or ["it stopped"])[-1]
            raise rules.Refused(f"Claude Code could not answer: {last[:300]}")
        got = reading.answer()
        got["forked"] = bool(session)
        return got

    # -- ready before the message ------------------------------------------------------------

    async def warm(self, *, chat_id: str, user: str, connection: str, session: str = "", options: dict | None = None,
                   job: str = "", system: str = "", why: str = "open") -> dict[str, Any]:
        """A chat's process started now, with no message, so its first message finds it ready: the chat the
        person has just opened, its session resumed (``why`` "open"), or the chat they make next, its id kept for
        it (``why`` "spare"). Everything is what that chat's message would send (`turn`), so the process is the
        one the message would start, signature and all; a message that comes with anything else ends it and
        starts its own, as a changed chat always has. Never waits for a chat that is answering, never ends a
        process that is answering, and never starts more than `MOST_WARMING` at once. Answers what it did:
        ``ready`` (started now), ``already`` (it was running as this message wants it) or ``skipped`` with
        ``why``. A process running for options or rules the chat has since left is started again here, its
        session carried on, as its next message would have it."""
        options = options or {}
        if not CHAT_ID.match(chat_id or "") or not USER_ID.match(user or ""):
            raise rules.Refused("claude_live needs a chat id and its user")
        if connection not in CONNECTIONS:
            raise rules.Refused("a live chat runs on Rouh's connection or the person's own")
        if job and (connection != "rouh" or not JOB_ID.match(job) or job != f"cc-{chat_id}"):
            raise rules.Refused("only a chat on Rouh's own connection runs as a job, under its own id")
        why = "spare" if why == "spare" else "open"
        key = f"{user}/{chat_id}"
        one = self.live.get(key)
        if one is not None and (one.busy or one.lock.locked()):
            return {"skipped": "busy"}
        if one is not None and one.alive() and (one.connection != connection or one.job != job):
            return {"skipped": "another connection"}
        if self._warming >= MOST_WARMING:
            return {"skipped": "too many starting"}
        if one is None:
            one = self.live[key] = Live(chat_id, user, connection, job)
        self._reap_soon()
        self._warming += 1
        began = time.monotonic()
        try:
            async with one.lock:
                one.busy = True
                try:
                    session = session if SESSION_ID.match(session or "") else ""
                    parts, env, signature = await self._ready(one, options, system)
                    if one.alive() and one.signature == signature and (one.session or "") == session:
                        one.used_at = time.monotonic()
                        return {"already": True, "pid": one.proc.pid if one.proc else 0}
                    if one.alive():
                        # Running for options or rules the chat has since left: its next message would end it and
                        # resume the session in a new process, so that is done now instead, while nothing is asked.
                        await one.end(self.holders, "its options or rules changed; started again ahead")
                    if not await self._make_room(key, warming=why):
                        self.live.pop(key, None)
                        return {"skipped": "no room"}
                    await self._start(one, parts, dict(env), signature, system, session, None)
                    one.warm, one.warmed_at = why, time.monotonic()
                    one.used_at = time.monotonic()
                    log.info("chat %s: its Claude Code process %s started ahead of a message (%s, %s)", one.chat,
                             one.proc.pid if one.proc else "?", why, "resuming" if session else "new session")
                    return {"ready": True, "pid": one.proc.pid if one.proc else 0, "resumed": bool(session),
                            "ms": int((time.monotonic() - began) * 1000)}
                finally:
                    one.busy = False
        except BaseException:
            if not one.alive() and self.live.get(key) is one and not one.turns:
                self.live.pop(key, None)
            raise
        finally:
            self._warming -= 1

    # -- a turn ------------------------------------------------------------------------------

    async def turn(self, *, chat_id: str, user: str, connection: str, message: Any, session: str = "",
                   options: dict | None = None, job: str = "", system: str = "",
                   push: Callable[[dict], Any], timeout: float = 1800, history: str = "") -> dict[str, Any]:
        """One message of a chat, answered by its live process. ``history`` is the chat's conversation as
        words, given to a session that has to be started fresh because the one asked for is lost, so it is
        never started knowing nothing."""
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
                                        options, system, push, wait, history=str(history or ""))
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
            # The shared read-only view of main (Petar, 9 December 2026: a chat that only reads needs no copy of
            # its own). The chat's own checkout is made when it first writes (`checkout_for`), and one an earlier
            # program left with work in it is taken up again, so it is landed and then removed.
            folder = self.reading.path
            if one.checkout is None and (Path(self.s.runs_dir) / one.job / ".git").exists():
                one.checkout = Checkout(self.s, self.docs, one.job, "Chat on Claude Code")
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
        if one.job and where == "workspace" and self.docs is not None:
            one.folder = await self.reading.ready()
            if one.checkout is not None:
                await one.checkout.ready()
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
        # Every message it takes is said back, so a turn knows which of its steered messages were answered.
        argv.append("--replay-user-messages")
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
                    wait: float, history: str = "") -> dict[str, Any]:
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
        # Started ahead of this message and never asked anything (`warm`): said with the answer, so the turn's
        # timeline shows it was ready (`rouh/claude_code_chats.py`).
        ahead = {"how": one.warm, "ready_s": round(time.monotonic() - one.warmed_at, 1)} \
            if one.alive() and one.warm and not one.turns else None
        for attempt in (1, 2, 3):
            was_live = one.alive()
            if not was_live:
                await self._make_room(f"{one.user}/{one.chat}")
                carry = session
                await _push(push, {"k": "starting", "resuming": bool(carry), "session": carry})
                await self._start(one, parts, dict(env), signature, system, carry, push)
                resumed = bool(carry)
            elif one.job and str(options.get("where") or "own") == "workspace" and self.docs is not None:
                # Main as it is now under the live process: the view it reads, and its own checkout if it has one.
                await self.reading.ready()
                if one.checkout is not None:
                    await one.checkout.ready()
            await one.drain_stale()
            reading = LiveReading(push, own=one.connection == "own")
            reading.source = one.source         # said once, as the process starts, which may be before this turn
            asked = content
            if one.checkout is not None and one.checkout.unmerged:
                # Work an earlier answer left that main collides with: the session is told, and merges it first.
                asked = content_of(one.checkout.unmerged) + list(content)
            await one.write({"type": "user", "message": {"role": "user", "content": asked}})
            one.written, one.reading = 1, reading
            # The session has the message now: whatever becomes of the answer, the core counts it as seen.
            await _push(push, {"k": "sent", "session": one.session or session})
            try:
                finished = await asyncio.wait_for(one.read_turn(reading), wait)
            except BaseException:
                # Stopped (the core closed its connection) or out of time: the answer is interrupted, the
                # session and its process kept.
                one.reading = None
                await asyncio.shield(self._interrupt(one, reading))
                raise
            finally:
                one.reading = None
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
            if SIGNED_OUT.search(said):
                raise rules.Refused(ROUH_NOT_CONNECTED if one.connection == "rouh" else NOT_CONNECTED)
            if (one.session or session) and "no conversation found" in said.lower() and not lost:
                log.warning("chat %s: session %s could not be carried on; starting a fresh one", one.chat,
                            one.session or session)
                session, one.session, lost = "", "", True
                if history.strip():
                    # The fresh session is told the conversation it lost, never started knowing nothing.
                    content = [{"type": "text", "text": "<rouh_context>\nThis chat's conversation so far, from "
                                "before this session:\n\n" + history.strip() + "\n</rouh_context>"}] + list(content)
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
        result = dict(reading.result)
        got = reading.answer()
        if got.get("error") and SIGNED_OUT.search(str(got["error"])):
            raise rules.Refused(ROUH_NOT_CONNECTED if one.connection == "rouh" else NOT_CONNECTED)
        spent = one.per_turn(result)
        got["usage"] = {"input_tokens": int(spent["input"] + spent["cache_read"] + spent["cache_write"]),
                        "output_tokens": int(spent["output"]), "fresh_input": int(spent["input"]),
                        "cache_read": int(spent["cache_read"]), "cache_write": int(spent["cache_write"])}
        got["list_usd"] = round(spent["usd"], 6)
        # Paid how: "plan" on a subscription's sign-in, which bills nothing per use, "api" on an API key, which
        # pays the list price (Petar, 4 December 2026: the price is shown only when it is really paid).
        one.source = reading.source or one.source
        got["billing"] = reading.billing()
        one.context = reading.context or one.context
        one.window = reading.window or one.window
        got["context"] = {"used": one.context, "window": one.window}
        got["steered"] = max(0, one.written - 1)
        got["warm"] = ahead if ahead and was_live and not resumed else None
        one.warm = ""
        got.update(fresh=not resumed and not was_live, lost=lost, resumed=resumed, live=was_live,
                   pid=one.proc.pid if one.proc else 0, turns_in_process=one.turns,
                   ms=int((time.monotonic() - began) * 1000), folder=str(one.folder or ""))
        if one.checkout is not None:
            words = " ".join(str(b.get("text") or "") for b in content if b.get("type") == "text")
            await self._land(one, words, got, push, wait)
        return got

    async def _land(self, one: Live, words: str, got: dict[str, Any], push, wait: float, *,
                    start=None, commits_only: bool = False) -> None:
        """What the chat's checkout holds, landed, and said in ``got["landed"]``. When it collides with what
        reached main meanwhile, the chat's own session is told so and merges it (`Checkout.merge_words`), and it
        is landed again, at most `MERGES` times; its words, tokens and price go into ``got`` with the answer's.
        ``start`` starts the process when none is running (`land_held`)."""
        for tries in range(MERGES + 1):
            async with one.making:
                if one.checkout is None:
                    return
                landed = await one.checkout.land(words, commits_only=commits_only, merged=tries > 0)
                got["landed"] = landed
                if not clashed(landed):
                    # Landed and nothing left in it: the copy goes, and the next message that writes makes a fresh one.
                    if await one.checkout.tidy():
                        one.checkout = None
                    return
                told = "" if tries == MERGES else await one.checkout.merge_words()
            log.warning("chat %s: its work collides with main (%s)%s", one.chat, str(landed.get("reason"))[:200],
                        "; its session merges it" if told else "; left as it is after %d merges" % MERGES)
            if not told:
                return
            try:
                if not one.alive() and start is not None:
                    await start()
                if not one.alive():
                    return
                await _push(push, {"k": "merging"})
                if not await self._ask_more(one, told, got, push, wait):
                    return
            except Exception as exc:  # noqa: BLE001 - the answer stands; its work is tried again later (`held`)
                log.warning("chat %s: its session could not merge its work: %s", one.chat, exc)
                return

    async def _ask_more(self, one: Live, told: str, got: dict[str, Any], push, wait: float) -> bool:
        """One more message of Rouh's own to the chat's session inside the turn, its answer added to ``got``.
        False when it did not finish."""
        await one.drain_stale()
        reading = LiveReading(push, own=one.connection == "own")
        reading.source = one.source
        await one.write({"type": "user", "message": {"role": "user", "content": content_of(told)}})
        one.written, one.reading = 1, reading
        try:
            finished = await asyncio.wait_for(one.read_turn(reading), wait)
        except BaseException:
            one.reading = None
            await asyncio.shield(self._interrupt(one, reading))
            raise
        finally:
            one.reading = None
        if not finished:
            got["cut"] = True
            await one.end(self.holders, "it ended while it merged its work")
        one.session = reading.session or one.session
        more = reading.answer()
        got["session"] = one.session
        got["text"] = "\n\n".join(t for t in (str(got.get("text") or ""), more["text"]) if t)
        got["tools"] = int(got.get("tools") or 0) + more["tools"]
        spent = one.per_turn(dict(reading.result)) if finished else {}
        if spent:
            usage = got.setdefault("usage", {})
            for key, value in (("input_tokens", spent["input"] + spent["cache_read"] + spent["cache_write"]),
                               ("output_tokens", spent["output"]), ("fresh_input", spent["input"]),
                               ("cache_read", spent["cache_read"]), ("cache_write", spent["cache_write"])):
                usage[key] = int(usage.get(key) or 0) + int(value)
            got["list_usd"] = round(float(got.get("list_usd") or 0) + spent["usd"], 6)
        one.source = reading.source or one.source
        got["billing"], got["model"] = got.get("billing") or reading.billing(), got.get("model") or more["model"]
        one.context = reading.context or one.context
        one.window = reading.window or one.window
        got["context"] = {"used": one.context, "window": one.window}
        return finished and not more["error"]

    # -- work a chat left off main ---------------------------------------------------------------

    async def held(self) -> list[dict[str, Any]]:
        """The chats whose own checkout holds commits main does not have, untouched for `HELD_IDLE_S`, with no
        answer going on: a landing that failed, or an answer cut off before its work was landed. The core lands
        them again (`rouh/chat_landings.py`)."""
        from . import leftovers

        root = Path(self.s.runs_dir)
        out: list[dict[str, Any]] = []
        if self.docs is None or not root.is_dir():
            return out
        busy = await asyncio.to_thread(_busy_folders, root)
        live = {o.job: o for o in self.live.values() if o.job}
        for entry in sorted(os.listdir(root)):
            folder = root / entry
            if not entry.startswith("cc-") or not CHAT_FOLDER.match(entry) or not (folder / ".git").is_file():
                continue
            one = live.get(entry)
            if entry in busy or (one is not None and (one.busy or one.lock.locked())):
                continue
            if time.time() - await asyncio.to_thread(leftovers.last_touched, folder) < HELD_IDLE_S:
                continue
            checkout = Checkout(self.s, self.docs, entry, "Chat on Claude Code")
            commits = await checkout.unlanded()
            if commits:
                out.append({"job": entry, "chat": entry[3:], "head": commits[-1], "commits": len(commits)})
        return out

    async def land_held(self, *, chat_id: str, user: str, session: str = "", options: dict | None = None,
                        job: str = "", system: str = "", push: Callable[[dict], Any],
                        timeout: float = 1800) -> dict[str, Any]:
        """What this chat's checkout holds landed again with no message of the person's, its session started to
        merge it when it collides. What an answer had not committed is left as it is."""
        options = options or {}
        if not CHAT_ID.match(chat_id or "") or not USER_ID.match(user or "") or job != f"cc-{chat_id}":
            raise rules.Refused("claude_live needs a chat id and its user")
        key = f"{user}/{chat_id}"
        one = self.live.get(key)
        if one is not None and (one.busy or one.lock.locked()):
            return {"skipped": "busy"}
        if one is None:
            one = self.live[key] = Live(chat_id, user, "rouh", job)
        self._reap_soon()
        got: dict[str, Any] = {}
        async with one.lock:
            one.busy = True
            try:
                session = session if SESSION_ID.match(session or "") else ""
                parts, env, signature = await self._ready(one, options, system)

                async def start() -> None:
                    await self._make_room(key)
                    await self._start(one, parts, dict(env), signature, system, one.session or session, push)

                wait = min(max(float(timeout or 1800), 30), MOST_SECONDS)
                await self._land(one, "", got, push, wait, start=start, commits_only=True)
            finally:
                one.busy = False
                one.used_at = time.monotonic()
        return got

    async def checkout_for(self, job: str) -> str:
        """The chat's own checkout of the workspace, made now if it has none: asked by ``rouh-checkout`` from
        inside the chat's own Claude Code, the first time it needs to write. Answers its folder."""
        one = next((o for o in self.live.values() if o.job == job and o.job), None)
        if one is None or self.docs is None:
            raise rules.Refused("only a chat on Claude Code working in the workspace has a checkout of its own")
        async with one.making:
            if one.checkout is None:
                one.checkout = Checkout(self.s, self.docs, one.job, "Chat on Claude Code")
            path = await one.checkout.ready()
        log.info("chat %s: its own checkout is %s", one.chat, path)
        return str(path)

    def checkouts_in_use(self) -> set[str]:
        """The jobs whose chat holds its checkout now, so the sweep leaves them to their chat."""
        return {o.job for o in self.live.values() if o.job and o.checkout is not None}

    async def _interrupt(self, one: Live, reading: Reading) -> None:
        """Claude Code's own interrupt, and its stopped turn's ``result`` read and dropped; a process that does
        not answer it is killed, and resumed at the next message."""
        if not one.alive():
            return
        if isinstance(reading, LiveReading) and reading.echoed < one.written:
            # A message steered in and not taken yet would be answered after the interrupt, with nobody reading:
            # the process goes, and the next message resumes the session.
            await one.end(self.holders, "stopped with a message still waiting in it")
            return
        try:
            await one.write({"type": "control_request", "request_id": f"stop-{int(time.time() * 1000)}",
                             "request": {"subtype": "interrupt"}})
            reading.result = {}
            await asyncio.wait_for(one.read_turn(reading), INTERRUPT_WAIT)
            if reading.session:
                one.session = reading.session
            if reading.billing() == "api" and float(reading.result.get("total_cost_usd") or 0) >= float(
                    one.totals.get("usd") or 0):
                # The core has counted the stopped answer from its calls: its price is not the next answer's too.
                one.per_turn(reading.result)
            log.info("chat %s: its turn was interrupted; the process %s goes on", one.chat,
                     one.proc.pid if one.proc else "?")
        except Exception:  # noqa: BLE001 - a process that cannot be interrupted is ended
            log.warning("chat %s: the interrupt was not answered; ending its process", one.chat)
            await one.end(self.holders, "it did not answer the interrupt")


async def _push(push, event: dict) -> None:
    got = push(event)
    if asyncio.iscoroutine(got):
        await got


#: How long a chat's checkout is left alone before what it holds is landed again by itself (`Pool.held`).
HELD_IDLE_S = 5 * 60
#: A chat's own checkout in the runs folder: a live chat's (``cc-``) or a free chat's (``free-``).
CHAT_FOLDER = re.compile(r"^(?:cc|free)-[A-Za-z0-9_.-]{1,78}$")
#: A chat checkout touched more recently than this is left to its chat.
SWEEP_IDLE_S = 10 * 60
#: At most this many removed in one pass, so a pass is never long.
SWEEP_PER_PASS = 20


def _busy_folders(root: Path) -> set[str]:
    """The folders in the runs folder some process is working in now (its working directory), by name."""
    out: set[str] = set()
    prefix = str(root.resolve()) + os.sep
    with contextlib.suppress(OSError):
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            with contextlib.suppress(OSError):
                cwd = os.readlink(f"/proc/{pid}/cwd")
                if cwd.startswith(prefix):
                    out.add(cwd[len(prefix):].split(os.sep, 1)[0])
    return out


#: A chat checkout with commits main may lack, untouched this long, gives up its files and keeps its branch. A
#: week, a day until 21 December 2026: its work is landed again by itself meanwhile (`Pool.held`), and a message
#: in the chat can land it only while the checkout is there.
FILES_ONLY_IDLE_S = 7 * 24 * 3600


async def _files_only(settings, docs, folder: Path, now: float) -> bool:
    """A week-old chat checkout with nothing uncommitted, whose commits main does not hold by patch (a landing
    that merged them changes the patch): the folder goes and its branch stays, so every commit is still in the
    workspace's repository and nothing is lost. True when it was removed."""
    from . import leftovers

    if now - await asyncio.to_thread(leftovers.last_touched, folder) < FILES_ONLY_IDLE_S:
        return False
    try:
        got = await docs.status(str(folder), space="assistant")
        if not got.get("ok") or got.get("dirty") or not got.get("exists"):
            return False
        proc = await asyncio.create_subprocess_exec("git", "-C", str(folder), "status", "--porcelain", "--ignored",
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        out, _ = await proc.communicate()
        # Ignored files are scratch, but a branch keeps none of them: only a folder with none at all goes this way.
        if proc.returncode or any(not line.startswith("!! .one/") for line in out.decode().splitlines()):
            return False
        gone = await docs.remove(str(folder), None, space="assistant")
    except Exception as exc:  # noqa: BLE001 - kept, looked at again on the next pass
        log.warning("chat checkout %s could not be cleared: %s", folder.name, exc)
        return False
    if gone.get("removed"):
        log.info("chat checkout %s removed; its branch keeps its commits", folder.name)
        return True
    return False


async def sweep_chat_checkouts(settings, docs, in_use: set[str] = frozenset()) -> dict[str, Any]:
    """Every chat checkout whose work is all on main, removed: the clean-up the chats never had.

    Petar, 9 December 2026: a chat's copy of the workspace stayed after its work was merged, 43 of them 61 GB on
    7 December. A chat now removes its own after each landing (`Checkout.tidy`); this pass, from the program's tidy
    sweep (`Runs.tidy_sweep`), removes the ones left before that and any whose landing went through later. The
    test is task 195's: no process working in it, untouched for `SWEEP_IDLE_S`, nothing changed or new in it, and
    no commit of it missing from main (`Documents.status`). One with anything unsaved is never touched."""
    from . import leftovers

    root = Path(settings.runs_dir)
    done: dict[str, Any] = {"removed": [], "bytes": 0, "kept": {}}
    if docs is None or not root.is_dir():
        return done
    busy = await asyncio.to_thread(_busy_folders, root)
    now = time.time()
    for entry in sorted(os.listdir(root)):
        if len(done["removed"]) >= SWEEP_PER_PASS:
            break
        folder = root / entry
        if not CHAT_FOLDER.match(entry) or entry in in_use or folder.is_symlink() or not (folder / ".git").is_file():
            continue
        if entry in busy:
            done["kept"][entry] = "a process works in it"
            continue
        if now - await asyncio.to_thread(leftovers.last_touched, folder) < SWEEP_IDLE_S:
            done["kept"][entry] = "touched lately"
            continue
        size = await asyncio.to_thread(leftovers._size, folder)
        if await Checkout(settings, docs, entry, "Chat on Claude Code").tidy():
            done["removed"].append(entry)
            done["bytes"] += size
        elif await _files_only(settings, docs, folder, now):
            # Its commits stay on their branch in the workspace's repository; only the copy of the files goes.
            done["removed"].append(entry)
            done["bytes"] += size
            done["kept"][entry] = "its branch, with commits main may lack"
        else:
            done["kept"][entry] = "holds work not on main"
    repo = settings.space("assistant").repo
    if repo and done["removed"]:
        proc = await asyncio.create_subprocess_exec("git", "-C", repo, "worktree", "prune",
                                                    stdout=asyncio.subprocess.DEVNULL,
                                                    stderr=asyncio.subprocess.DEVNULL)
        await proc.wait()
    if done["removed"]:
        log.warning("removed %d chat checkouts with nothing unsaved in them, %.1f GB: %s", len(done["removed"]),
                    done["bytes"] / 1024 ** 3, ", ".join(done["removed"]))
    return done
