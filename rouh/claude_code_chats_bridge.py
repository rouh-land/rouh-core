"""The chat's own tools, as its Claude Code session reaches them while its turn runs (`Bridge`).

The session's ``rouh`` tools are listed and run inside the turn, a picture is handed over as a picture (`pictures_of`),
and the run a call started is named (`run_of_call`). Which bridge a chat's job reaches is
`claude_code_chats_warm.bridge_for_job`.
"""
from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import re
import time

log = logging.getLogger("rouh.claude_code_chats")

#: Rouh's tools a chat's session has loaded from the start, never behind its tool search (Petar, 4 December 2026:
#: every first use cost a search first). Each is listed with ``_meta`` "anthropic/alwaysLoad" (`Bridge.tools`).
#: improve_myself and one_say since 16 December 2026 (task 232, S4): with assistant_job, the three tools searched
#: for most (`config.TOOLS_ALWAYS_LOADED`); improve_myself was 129 of the 344 searches these chats made in 30 days.
ALWAYS_LOADED = ("show_on_screen", "check_tasks", "look_at_task", "read_workspace", "assistant_job", "decisions",
                 "synapse_query", "read_rouh_link", "list_calendar_events", "mail_find", "improve_myself", "one_say")
#: What the rouh MCP server's tools are called in a Claude Code session.
MCP_PREFIX = "mcp__rouh__"
#: The longest one bridged call is given, in seconds: one that waits on the person's yes waits as in any chat.
CALL_SECONDS = 840.0

# ---------------------------------------------------------------------------------------------
# The chat's own tools, inside its turn
# ---------------------------------------------------------------------------------------------

#: The chats whose turn is answered by Claude Code now, by chat id: what their session's tools reach.
_BRIDGES: dict[str, "Bridge"] = {}


class Bridge:
    """One running turn of a chat on Claude Code, as its session's ``rouh`` tools reach it.

    The turn's own context (the speaker, the chat being answered, the reply mode, the turn's words, the log of
    its requests) is taken when it starts, and every list and call runs in a copy of it, so a tool cannot tell a
    call of Claude Code's from one the API's model made in the same chat: the same registry, the same emit, the
    same confirmations."""

    def __init__(self, brain, chat: str, emit, stop) -> None:
        self.brain, self.chat, self.emit, self.stop = brain, chat, emit, stop
        self.context = contextvars.copy_context()
        self.loop = asyncio.get_running_loop()
        #: Claude Code's ids of the calls it made of each tool, oldest first, for the call that comes for it.
        self.ids: dict[str, list[str]] = {}
        self.calls = 0
        #: The run each call of this turn started, by Claude Code's id of the call, read off the tool's own answer
        #: before it was made words for Claude Code, so the chat draws the run's progress card under the call.
        self.runs: dict[str, str] = {}

    def saw_call(self, name: str, call_id: str) -> None:
        if name.startswith(MCP_PREFIX) and call_id:
            self.ids.setdefault(name[len(MCP_PREFIX):], []).append(call_id)

    async def _in_turn(self, coro):
        """`coro` run on the turn's own loop, in a copy of its context."""
        async def there():
            return await asyncio.get_running_loop().create_task(coro, context=self.context.copy())

        if asyncio.get_running_loop() is self.loop:
            return await there()
        return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(there(), self.loop))

    async def tools(self) -> list[dict]:
        """The chat's tools, as MCP lists them: what a turn of this chat on the API declares."""
        from . import toolsearch

        async def listed():
            entries = await asyncio.to_thread(self.brain.tool_entries, "claude")
            out = []
            handlers = getattr(self.brain.tools, "_handlers", {})
            for tool in entries:
                d = tool.definition
                if not tool.portable or tool.name == toolsearch.CLIENT_SEARCH or tool.name not in handlers:
                    continue
                schema = json.loads(json.dumps(d.get("input_schema") or {"type": "object"}))
                schema.setdefault("type", "object")
                listed_tool = {"name": tool.name, "description": str(d.get("description") or tool.brief),
                               "inputSchema": schema}
                if tool.name in ALWAYS_LOADED:
                    # Claude Code loads it with the session, rather than behind its tool search.
                    listed_tool["_meta"] = {"anthropic/alwaysLoad": True}
                out.append(listed_tool)
            return out

        return await self._in_turn(listed())

    async def call(self, name: str, args) -> dict:
        """One of the chat's tools, run in its turn as the API's model would have it run."""
        from . import job_gateway, start_check, toolresults

        if self.stop is not None and self.stop.is_set():
            return {"ok": False, "text": "The person pressed Stop, so nothing more is done in this turn."}
        ids = self.ids.get(name) or []
        call_id = ids.pop(0) if ids else f"cc-call-{int(time.time() * 1000)}"
        self.calls += 1
        args = dict(args) if isinstance(args, dict) else {}

        outcome = {"ok": True}

        async def run():
            toolresults.CALL_OUTCOME.set(outcome)  # a tool that ran but did not do it says so, as on the API
            return await self.brain.tools.call(name, args, self.emit, call_id=call_id)

        try:
            out = await asyncio.wait_for(self._in_turn(run()), CALL_SECONDS)
        except asyncio.TimeoutError:
            return {"ok": False, "text": start_check.with_unknown(
                name, f"{name} did not finish within {CALL_SECONDS:.0f} seconds.")}
        except Exception as exc:  # noqa: BLE001 - a failing tool must not end the turn, as on the API
            log.exception("a Claude Code chat's call of %s failed", name)
            return {"ok": False, "text": start_check.with_unknown(name, f"{type(exc).__name__}: {exc}")}
        from .brain import _run_started

        run = _run_started(name, out, outcome["ok"])
        if run:
            self.runs[call_id] = run
        images, rest = pictures_of(out)
        answer = {"ok": outcome["ok"], "text": toolresults.compact(name, job_gateway._text(rest))}
        if images:
            # A picture a tool gives (a screenshot of the browser, a picture in a mail) reaches Claude Code as a
            # picture, as the API's model sees it (gap 11 of task 216), never as words saying it was left out.
            answer["images"] = images
        return answer


#: The most pictures one bridged call hands Claude Code, and their size together (base64 characters).
PICTURES_MOST, PICTURE_CHARS_MOST = 4, 6_000_000


def pictures_of(out) -> tuple[list[dict], object]:
    """A tool's answer split into its pictures, as MCP image content (``{"data", "mimeType"}``), and the rest;
    pictures past `PICTURES_MOST` or the size stay in the rest, said as words."""
    if not isinstance(out, list):
        return [], out
    images: list[dict] = []
    rest = []
    size = 0
    for block in out:
        source = block.get("source") if isinstance(block, dict) and block.get("type") == "image" else None
        data = source.get("data") if isinstance(source, dict) and source.get("type") == "base64" else None
        if isinstance(data, str) and len(images) < PICTURES_MOST and size + len(data) <= PICTURE_CHARS_MOST:
            images.append({"data": data, "mimeType": str(source.get("media_type") or "image/png")})
            size += len(data)
            rest.append({"type": "text", "text": "[a picture, handed to you beside this answer]"})
        else:
            rest.append(block)
    return images, rest


_RUN_ID = re.compile(r'\{\s*"id"\s*:\s*"([A-Za-z0-9_.:-]{1,80})"')


def run_of_call(name: str, out: str, ok: bool, seen: str = "") -> str:
    """The run a call of one of Rouh's tools started or gave more work to, or "": the one the bridge saw in the tool's own answer
    (`seen`), else read off what Claude Code was handed back, whole or wrapped or cut short."""
    from .brain import RUN_TOOLS, SAY_TOOLS, _run_started, run_named

    if not ok or name not in RUN_TOOLS | SAY_TOOLS:
        return ""
    if seen:
        return seen
    text = str(out or "").strip()
    run = _run_started(name, text, True) or run_named(name, text)
    if run:
        return run
    # Wrapped in words, or cut short where Claude Code's answer is shortened for the screen: the run's id is the
    # first field of `starting.as_json`, so it is read from the start of the first JSON object in the answer.
    found = _RUN_ID.match(text, max(text.find("{"), 0))
    return found.group(1) if found else ""
