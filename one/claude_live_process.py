"""One live chat's Claude Code process, and the reading of what it prints.

Part of `one/claude_live.py`: `LiveReading`, which hears what only a process kept running says, and `Live`,
the process with its session, its turn's end, and what each turn cost. The pool that keeps them is
`one/claude_live.py`.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from pathlib import Path

from .claude_chat_checkout import Checkout
from .claude_chat_reading import Reading

#: The live chats' own log, whichever of their files a line is written from.
log = logging.getLogger("one.claude_live")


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


async def _push(push, event: dict) -> None:
    got = push(event)
    if asyncio.iscoroutine(got):
        await got
