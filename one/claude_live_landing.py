"""What a live chat changed, put on main: after its answer, and again later when it stayed off it.

:class:`PoolLanding` is one part of :class:`one.claude_live.Pool`. It lands a chat's own checkout after an
answer and has the chat's session merge what collides (``_land``, ``_ask_more``), finds the chats whose work
is not on main and lands it again (``held``, ``land_held``), and makes a chat its checkout when it first
writes (``checkout_for``).

``Pool`` creates and owns every piece of state used here, and supplies the other parts' operations
(``_reap_soon``, ``_make_room``, ``_ready``, ``_start``, ``_interrupt``).
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path
from typing import Any, Callable

from . import rules
from .claude_chat import content_of
from .claude_chat_account import USER_ID
from .claude_chat_checkout import MERGES, Checkout, clashed
from .claude_chat_sessions import CHAT_ID, SESSION_ID
from .claude_live_process import Live, LiveReading, _push
from .claude_live_sweep import CHAT_FOLDER, _busy_folders
from .claude_live_turn import MOST_SECONDS

#: The live chats' own log, whichever of their files a line is written from.
log = logging.getLogger("one.claude_live")

#: How long a chat's checkout is left alone before what it holds is landed again by itself (`Pool.held`).
HELD_IDLE_S = 5 * 60


class PoolLanding:
    """The landing of the live chats' work, on the same instance as the rest of ``Pool``."""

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
