"""One message of a live chat answered: its process found or started, asked, read, and interrupted.

:class:`PoolTurns` is one part of :class:`one.claude_live.Pool`. It works out what a chat's process is
started with (``_ready``) and starts it (``_start``), which ``Pool.warm`` and ``land_held`` use too, answers
a message (``turn``), and stops an answer without ending its process (``_interrupt``).

``Pool`` creates and owns every piece of state used here, and supplies the other parts' operations
(``_reap_soon``, ``_make_room``, ``_land``).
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
from .claude_ask import find_claude
from .claude_chat import _browser_config, argv_for, content_of
from .claude_chat_account import CONNECTIONS, NOT_CONNECTED, ROUH_NOT_CONNECTED, USER_ID, session_env, status
from .claude_chat_checkout import Checkout
from .claude_chat_reading import Reading
from .claude_chat_sessions import CHAT_ID, SESSION_ID, _carry_session, folder_for
from .claude_live_process import Live, LiveReading, _push

#: The live chats' own log, whichever of their files a line is written from.
log = logging.getLogger("one.claude_live")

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


class PoolTurns:
    """A live chat's turns, on the same instance as the rest of ``Pool``."""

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
