"""Claude Code's stream-json output, read line by line as the events the core draws.

Part of `one/claude_chat.py`: `Reading` pushes every word, tool call and tool's end as it happens and
answers the whole turn at its end, and the few functions beside it put what Claude Code says about usage
limits and its own tries again into words a person reads. A live chat's reading is built on it
(`one/claude_live_process.py`).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import re
import time
from typing import Any, Awaitable, Callable

#: Words in Claude Code's own notices that are about usage or billing, which are always shown.
USAGE_WORDS = re.compile(r"extra usage|usage limit|rate.?limit|\b429\b|third-party apps|overage", re.I)

#: Claude Code's own failure, which it writes as the model's words: "API Error: 529 {...}".
API_ERROR = re.compile(r"\s*API Error\b", re.I)


def retry_words(event: dict) -> str:
    """Claude Code trying a request again by itself, in one plain sentence (`rouh/plain_failure.py`)."""
    from rouh import plain_failure

    raw = " ".join(str(event.get(k) or "") for k in ("error_status", "error", "message"))
    why = plain_failure.reason(raw) or "Anthropic did not answer the first time"
    tries = ""
    with contextlib.suppress(TypeError, ValueError):
        most = int(event.get("max_retries") or 0)
        if most:
            tries = f" (it tries up to {most} times)"
    return f"{why[0].upper()}{why[1:]}, so Claude Code is trying again by itself{tries}. Nothing is wrong on your side."


def limit_words(text: str) -> str:
    """Claude Code's usage-limit words, with a reset time written as one a person reads."""
    def when(m):
        with contextlib.suppress(ValueError, OverflowError, OSError):
            return f"{m.group(1)} (resets {time.strftime('%a %d %b, %H:%M UTC', time.gmtime(int(m.group(2))))})"
        return m.group(0)
    return re.sub(r"(usage limit reached)\|(\d{9,11})", when, text, flags=re.I)


def limit_event(info: dict) -> str:
    """A rate-limit event Claude Code streams, in words, when it says the person is limited."""
    status = str(info.get("status") or "")
    if status in ("", "allowed", "allowed_warning"):
        return ""
    reset = info.get("resetsAt")
    at = ""
    with contextlib.suppress(TypeError, ValueError, OverflowError, OSError):
        at = " It resets " + time.strftime("%a %d %b, %H:%M UTC", time.gmtime(int(reset))) + "."
    window = str(info.get("rateLimitType") or "").replace("_", " ")
    if info.get("isUsingOverage") or str(info.get("overageStatus") or "") == "allowed":
        # The plan's own limit is reached and the answer goes on out of extra usage, which the person's own
        # account is billed for: said as exactly that.
        return (f"The plan's {window + ' ' if window else ''}limit is reached ({status}), so this answer draws from "
                f"extra usage, which Anthropic bills to the account Claude Code is signed in with.{at}")
    return f"Your Claude subscription is rate limited ({status}{', ' + window if window else ''}).{at}"

#: How much of a tool's input and output is pushed with its line.
SHOWN = 400


def _short(value: Any) -> str:
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(value)
    return text if len(text) <= SHOWN else text[:SHOWN - 1] + "…"


def _said(content: Any) -> str:
    """What a tool result said, as words."""
    if isinstance(content, str):
        return content
    parts = []
    for p in content or []:
        if isinstance(p, dict) and p.get("type") == "text":
            parts.append(str(p.get("text") or ""))
        elif isinstance(p, dict) and p.get("type") == "image":
            parts.append("[a picture]")
    return "\n".join(parts)


class Reading:
    """Claude Code's stream-json output, line by line, as the events the core draws."""

    def __init__(self, push: Callable[[dict], Awaitable[None] | None], own: bool = True) -> None:
        self.push = push
        #: On the person's own connection, anything but their subscription stops the turn (`line`).
        self.own = own
        self.session = ""
        self.model = ""
        self.result: dict[str, Any] = {}
        #: Message ids whose words came as deltas, so the whole message does not draw them again.
        self.streamed: set[str] = set()
        self.current = ""
        self.text: list[str] = []
        self.tools = 0
        self.limited = False
        self.overage = False
        #: What Claude Code said it is signed in with, when it is not the person's own subscription.
        self.foreign = ""
        #: Whether Claude Code has said this turn that it is trying a request again (`retry_words`).
        self.retrying = False
        #: Claude Code's own "API Error: ..." line, held back from the answer's words (`line`).
        self.api_error = ""
        #: What Claude Code said it answers with (``apiKeySource`` of its ``init``): "none" for a subscription's
        #: sign-in, anything else an API key paid per use; "" until it has said.
        self.source = ""
        #: The usage of the call being answered now, as its stream says it (`_cost`).
        self.used: dict[str, Any] = {}

    def billing(self) -> str:
        """"plan" on a subscription's sign-in, "api" on an API key, "" until Claude Code has said."""
        return "" if not self.source else "plan" if self.source == "none" else "api"

    async def _cost(self, mid: str, model: str, usage: dict, more: bool) -> None:
        """On an API key, what one call has used so far, for the core to price as the answer goes on
        (`rouh/claude_code_paid.py` `Meter`); ``more`` when another call follows it. On a plan nothing is sent."""
        if self.billing() == "api" and mid and usage:
            await self._send({"k": "cost", "id": mid, "model": model or self.model, "usage": usage, "more": more})

    async def _send(self, event: dict) -> None:
        got = self.push(event)
        if asyncio.iscoroutine(got):
            await got

    async def line(self, raw: str) -> None:
        raw = raw.strip()
        if not raw.startswith("{"):
            return
        try:
            event = json.loads(raw)
        except ValueError:
            return
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            # Claude Code says what it is signed in with. Anything but the person's own subscription
            # ("none": no API key) and the turn stops here, before a word is asked.
            source = str(event.get("apiKeySource") or "none")
            self.source = source
            if self.own and source != "none":
                self.foreign = source
                return
            self.session = str(event.get("session_id") or self.session)
            self.model = str(event.get("model") or self.model)
            await self._send({"k": "session", "session": self.session, "model": self.model})
        elif kind == "stream_event":
            inner = event.get("event") or {}
            if inner.get("type") == "message_start":
                self.current = str((inner.get("message") or {}).get("id") or "")
                self.used = dict((inner.get("message") or {}).get("usage") or {})
                await self._cost(self.current, str((inner.get("message") or {}).get("model") or ""), self.used, False)
                if self.text and not self.text[-1].endswith("\n\n"):
                    # A new message after tools: its words start a paragraph of their own.
                    self.text.append("\n\n")
                    await self._send({"k": "text", "text": "\n\n"})
            elif inner.get("type") == "content_block_delta":
                delta = inner.get("delta") or {}
                if delta.get("type") == "text_delta" and delta.get("text"):
                    self.streamed.add(self.current)
                    self.text.append(str(delta["text"]))
                    await self._send({"k": "text", "text": str(delta["text"])})
            elif inner.get("type") == "message_delta":
                # The call's end: its last usage, and whether it asked for a tool, so another call follows.
                self.used.update({k: v for k, v in (inner.get("usage") or {}).items() if v is not None})
                await self._cost(self.current, "", self.used,
                                 (inner.get("delta") or {}).get("stop_reason") == "tool_use")
        elif kind == "assistant":
            message = event.get("message") or {}
            mid = str(message.get("id") or "")
            if event.get("parent_tool_use_id"):
                # A helper of Claude Code's own, whose calls are not streamed: counted from its messages.
                await self._cost(mid, str(message.get("model") or ""), message.get("usage") or {}, True)
            self.model = str(message.get("model") or self.model)
            for block in message.get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and API_ERROR.match(str(block.get("text") or "")):
                    # Claude Code's own failure, written as if the model had said it ("API Error: 529
                    # {...overloaded_error...}"): never the answer. Kept for `answer`, which says it plainly.
                    self.api_error = str(block["text"])
                    continue
                if block.get("type") == "text" and mid not in self.streamed and block.get("text"):
                    # No deltas came for this message (an older Claude Code): its words whole.
                    words = limit_words(str(block["text"]))
                    if self.text and not self.text[-1].endswith("\n\n"):
                        words = "\n\n" + words
                    self.text.append(words)
                    await self._send({"k": "text", "text": words})
                elif block.get("type") == "tool_use":
                    self.tools += 1
                    await self._send({"k": "tool", "id": str(block.get("id") or ""),
                                      "name": str(block.get("name") or "tool"),
                                      "input": _short(block.get("input") or {})})
        elif kind == "user":
            for block in (event.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    await self._send({"k": "tool_done", "id": str(block.get("tool_use_id") or ""),
                                      "ok": not block.get("is_error"),
                                      "out": _short(_said(block.get("content")))})
        elif kind == "rate_limit_event":
            # The person's subscription says it is limited: said in the chat, once a turn, as it is.
            info = event.get("rate_limit_info") or {}
            said = limit_event(info)
            if not said and info.get("isUsingOverage") and not self.overage:
                # Drawing from extra usage, which the person pays for: said, not hidden.
                self.overage = True
                reset = info.get("resetsAt")
                at = ""
                with contextlib.suppress(TypeError, ValueError, OverflowError, OSError):
                    at = " Your plan's own usage resets " + time.strftime("%a %d %b, %H:%M UTC", time.gmtime(int(reset))) + "."
                await self._send({"k": "limit", "text": "This answer draws from your extra usage, which Anthropic bills "
                                  "to your own account." + at})
            if said and not self.limited:
                self.limited = True
                await self._send({"k": "limit", "text": said})
        elif kind == "system" and USAGE_WORDS.search(json.dumps(event)) and event.get("subtype") != "init":
            # Anything else Claude Code says about usage or billing ("Third-party apps now draw from your extra
            # usage", a limit): shown as it said it.
            words = str(event.get("message") or event.get("text") or event.get("content") or event.get("subtype") or "")
            await self._send({"k": "limit", "text": limit_words(_short(words))})
        elif kind == "system" and "retry" in str(event.get("subtype") or ""):
            # Claude Code trying a request again by itself (a 429, an overloaded API): shown, never hidden,
            # in plain words and once a turn (task 232, R3): its first try again comes within seconds, so
            # a busy model is said within a minute, never as the raw "overloaded_error" once a try.
            if not self.retrying:
                self.retrying = True
                await self._send({"k": "busy", "text": retry_words(event)})
        elif kind == "result":
            self.result = event
            self.session = str(event.get("session_id") or self.session)

    def answer(self) -> dict[str, Any]:
        r = self.result
        used = r.get("modelUsage") or {}
        tokens = {"input_tokens": 0, "output_tokens": 0}
        for name, u in used.items():
            self.model = self.model or name
            tokens["input_tokens"] += int(u.get("inputTokens") or 0) + int(u.get("cacheReadInputTokens") or 0) \
                + int(u.get("cacheCreationInputTokens") or 0)
            tokens["output_tokens"] += int(u.get("outputTokens") or 0)
        said = limit_words("".join(self.text).strip())
        error = bool(r.get("is_error")) or (bool(self.api_error) and not said)
        if self.billing() == "api":
            # Paid by the token: the parts priced apart are said apart.
            for name, key in (("fresh_input", "inputTokens"), ("cache_read", "cacheReadInputTokens"),
                              ("cache_write", "cacheCreationInputTokens")):
                tokens[name] = sum(int(u.get(key) or 0) for u in used.values())
        return {"billing": self.billing(), "session": self.session, "model": self.model, "text": said or ("" if error else str(r.get("result") or "")),
                "error": limit_words(str(r.get("result") or self.api_error or r.get("subtype") or "an error"))[:600]
                if error else "",
                "usage": tokens, "list_usd": float(r.get("total_cost_usd") or 0), "turns": int(r.get("num_turns") or 0),
                "tools": self.tools}
