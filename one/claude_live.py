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

This file is the `Pool`: the processes kept, ended and started ahead, and what is asked of one outside a
turn. The rest is in files of its own beside it, by subject: one chat's process and its reading
(`one/claude_live_process.py`), a turn (`one/claude_live_turn.py`), landing what a chat changed
(`one/claude_live_landing.py`), and the sweep of the checkouts left behind (`one/claude_live_sweep.py`).
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from pathlib import Path
from typing import Any, Callable

from . import rules
from .claude_ask import find_claude
from .claude_chat import _one_try, argv_for, content_of
from .claude_chat_account import CONNECTIONS, NOT_CONNECTED, ROUH_NOT_CONNECTED, USER_ID, session_env, status
from .claude_chat_sessions import CHAT_ID, SESSION_ID, _carry_session, folder_for
from .claude_chat_view import ReadingView
from .claude_live_landing import PoolLanding
from .claude_live_process import Live
from .claude_live_sweep import sweep_chat_checkouts  # noqa: F401 - found here
from .claude_live_turn import JOB_ID, SIGNED_OUT, TZ_NAME, PoolTurns

log = logging.getLogger("one.claude_live")

#: How long a chat's process is kept with nothing asked of it, in seconds.
IDLE_SECONDS = 20 * 60
#: How many chats' processes may run at once; the least recently used idle one goes first.
MOST_LIVE = 6
#: How many processes may be started ahead of a message at once (`Pool.warm`).
MOST_WARMING = 2
#: The longest a side question (``/btw``) may take.
BTW_SECONDS = 300


class Pool(PoolTurns, PoolLanding):
    """Every chat's live Claude Code process, in the one program."""

    def __init__(self, settings, docs=None, holders: dict | None = None) -> None:
        self.s, self.docs, self.holders = settings, docs, holders
        self.live: dict[str, Live] = {}
        self._reaper: asyncio.Task | None = None
        #: The processes being started ahead of a message now (`warm`).
        self._warming = 0
        #: The read-only view of main every workspace chat starts in, shared (`claude_chat_view.ReadingView`).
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
