"""What Rouh itself is doing, for the work tree (`OwnWork`).

`rouh/runtime_feeds.py` gives the names here to `runtime`, and what this needs of the process is imported
from `runtime` inside the function that uses it, as it says.
"""
from __future__ import annotations

import time

from .runtime_feeds_tree import TreeFeed


class OwnWork:
    """What Rouh itself is doing, as tree events.

    The work tree is built from Claude Code hooks, and those only exist inside a
    delegated worker. Rouh's own turn - thinking, searching the web, running
    code, putting something on screen - fires no hooks at all, so none of it
    reached the tree and asking for a search changed nothing on screen.

    Every `tool_start` and `tool_end` the turn already emits to the browser is
    recorded here on the way past, in the shape `tree.build_tree` reads. One
    interception point rather than a second reporting path.
    """

    _events: list[dict] = []
    state: str | None = None
    LIMIT = 400

    @classmethod
    def note(cls, message: dict) -> None:
        kind = message.get("type")
        if message.get("where") != "rouh":
            return
        if kind == "tool_start":
            payload = {"tool_use_id": message.get("id"), "tool_name": message.get("name")}
            # What the call is doing, in words, written where it started. Only
            # these words are kept for the orb, never the call's input.
            for key in ("what", "detail"):
                if message.get(key):
                    payload[key] = message[key]
            # A call made inside one of Rouh's own subagents says which one,
            # and the tree hangs it off that branch rather than off the core.
            if message.get("agent_id"):
                payload["agent_id"] = message["agent_id"]
            cls._events.append({"kind": "PreToolUse", "at": time.time(), "payload": payload})
        elif kind == "tool_update":
            # Anthropic's own tools start before their input has streamed in,
            # so a web search is first only "Searching the web" and learns its
            # query a moment later.
            cls._events.append({
                "kind": "ToolUpdate", "at": time.time(),
                "payload": {"tool_use_id": message.get("id"),
                            "tool_name": message.get("name"),
                            "what": message.get("what"),
                            "detail": message.get("detail")},
            })
        elif kind == "tool_end":
            payload = {"tool_use_id": message.get("id"),
                       "tool_name": message.get("name"),
                       "is_error": not message.get("ok", True)}
            if message.get("agent_id"):
                payload["agent_id"] = message["agent_id"]
            cls._events.append({"kind": "PostToolUse", "at": time.time(), "payload": payload})
        elif kind in ("permission_ask", "permission_done"):
            # A tool call stopped to ask the person something. On the orb that
            # is the same thing a worker asking is: the node goes red and
            # dashed and says NEEDS YOU, which is the one state on the orb
            # that must never be left alone. Drawn on the call's own node
            # rather than as a node of its own, because it is that call that
            # is waiting.
            if not message.get("call_id"):
                return
            cls._events.append({
                "kind": "ToolWaiting", "at": time.time(),
                "payload": {"tool_use_id": message.get("call_id"),
                            "waiting": kind == "permission_ask",
                            "what": message.get("question") or ""},
            })
        elif kind in ("subagent_start", "subagent_end"):
            # Rouh's own subagent (rouh/subagent.py), said in the shape the
            # tree already reads for a worker's sub-agents, so it draws as a
            # branch with its own tool calls on it.
            payload = {"agent_id": message.get("id")}
            if message.get("label"):
                payload["agent_type"] = message["label"]
            cls._events.append({
                "kind": "SubagentStart" if kind == "subagent_start" else "SubagentStop",
                "at": time.time(), "payload": payload,
            })
        else:
            return
        if len(cls._events) > cls.LIMIT:
            del cls._events[: len(cls._events) - cls.LIMIT]
        # The page should see it now, not on the next beat.
        TreeFeed.poke()

    @classmethod
    def events(cls, *, window: float = 300.0) -> list[dict]:
        cutoff = time.time() - window
        return [e for e in cls._events if e["at"] >= cutoff]
