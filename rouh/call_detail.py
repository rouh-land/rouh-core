"""One tool call, whole, for its own view on the page (`app/steps.js`).

Petar, 30 December 2026: "the single tool call can be clickable to open full-screen modal to display everything
about it - request, data, response, thinking, time, cost". Nothing is kept for it that was not kept before:

- the request, the response and the thinking are read from the answer as stored (`models.memory.TranscriptMessage`),
  or, in a chat answered by Claude Code, from Claude Code's own record of the session, which the one program reads
  (`one/claude_chat.py`, `call_kept`);
- when neither holds them (a helper's call, a session since cleared), what its line in the chat was drawn from
  (`ToolLine`), and `whole` is False so the page says it is only the beginning;
- the time and the cost are its bar in the turn's timeline (`TurnRecord.trace`). Most calls have no price of their
  own: then the page is told what the request that chose it cost, and how many calls that one chose.

Only what was recorded is said: nothing here is worked out by a model or guessed. Everything goes through
`worklabel.redact` on its way out.
"""
from __future__ import annotations

import contextlib
import json
import re

from . import recall, worklabel

#: The most of a request or a response one view is sent, in characters.
MOST = 200_000
CALL_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,160}$")
#: The name of a value that is a secret whatever it looks like.
SECRET_NAME = re.compile(r"(pass(word|wd|phrase)?|secret|token|api_?key|credentials?|private_?key)$", re.I)
#: How long the one program may take to find a call in a session's record.
ONE_SECONDS = 15


def request_said(name: str, given) -> str:
    """What a call was given, as words: a command as itself, anything else a line for each thing given."""
    if isinstance(given, str):
        try:
            given = json.loads(given)
        except ValueError:
            return worklabel.redact(given)[:MOST]
    if not isinstance(given, dict):
        return "" if given is None else json.dumps(_safe("", given), ensure_ascii=False, indent=1)[:MOST]
    key = {**worklabel.COMMANDS, "Bash": "command"}.get(str(name or ""))
    if key and given.get(key):
        return worklabel.redact(str(given[key]))[:MOST]
    safe = {str(k): _safe(k, v) for k, v in given.items() if k != "__plan"}
    return "\n".join(f"{k}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=1)}"
                     for k, v in safe.items())[:MOST]


def _safe(key, value, rules=worklabel._REDACTIONS):
    """A value with every secret in it hidden: one named by its key whole, and any other by its shape."""
    if isinstance(value, dict):
        return {k: _safe(k, v, rules) for k, v in value.items()}
    if isinstance(value, list):
        return [_safe(key, v, rules) for v in value]
    if isinstance(value, str):
        return "[hidden]" if value and SECRET_NAME.search(str(key)) else worklabel.redact(value, rules)
    return value


def response_said(content) -> str:
    """What came back, as words: text as it is, JSON laid out, a picture or a file by its name."""
    if isinstance(content, list):
        parts = []
        for b in content:
            if isinstance(b, dict) and b.get("type") == "text":
                parts.append(str(b.get("text") or ""))
            elif isinstance(b, dict):
                parts.append(f"[{str(b.get('type') or 'something').replace('_', ' ')}]")
        content = "\n".join(parts)
    elif not isinstance(content, str):
        content = "" if content is None else json.dumps(content, ensure_ascii=False)
    if content[:1] in "{[" and len(content) < MOST:
        with contextlib.suppress(ValueError):
            content = json.dumps(_safe("", json.loads(content), worklabel._IN_OUTPUT), ensure_ascii=False, indent=2)
    return worklabel.redact(content, worklabel._IN_OUTPUT)[:MOST]


def _from_answer(chat: str, upto, call: str) -> dict:
    """The call as the stored conversation holds it: `{}` when it does not."""
    got: dict = {}
    for raw in recall._rows(chat, upto, call):
        blocks = recall._blocks(raw)
        for b in blocks:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_result" and b.get("tool_use_id") == call and "output" not in got:
                got.update(output=b.get("content"), ok=not b.get("is_error"))
            elif b.get("type") in ("tool_use", "server_tool_use") and b.get("id") == call and "name" not in got:
                thoughts = [t for t in blocks if isinstance(t, dict) and "thinking" in str(t.get("type") or "")]
                got.update(name=str(b.get("name") or ""), input=b.get("input"), thought=bool(thoughts),
                           thinking="\n\n".join(str(t["thinking"]) for t in thoughts if t.get("thinking")))
    return got if "name" in got else {}


def _bar(who, chat: str, at: float, call: str) -> dict:
    """The call's time and cost from its turn's timeline, the person's own turns only."""
    from .models import TurnRecord

    # The turn it ran in began before it; a second one may have begun since in the same chat.
    rows = TurnRecord.objects.filter(session_id=chat, org_id=str(who.org_id or ""), user_id=str(who.user_id),
                                     started_at__lte=at + 1).order_by("-started_at")
    for started, trace in rows.values_list("started_at", "trace")[:3]:
        lanes = (trace or {}).get("lanes") or []
        mine = next((lane for lane in lanes if lane.get("id") == "tool-" + call), None)
        if mine is None:
            continue
        out: dict = {"at": started + (mine.get("start_ms") or 0) / 1000}
        if mine.get("end_ms") is not None:
            out["ms"] = max(0, mine["end_ms"] - (mine.get("start_ms") or 0))
        if mine.get("cost") is not None:
            out["cost"] = mine["cost"]
        models = sorted((lane for lane in lanes if lane.get("kind") == "model"), key=lambda b: b["start_ms"])
        before = [lane for lane in models if lane["start_ms"] <= mine["start_ms"]]
        if before and before[-1].get("cost") is not None:
            until = next((lane["start_ms"] for lane in models if lane["start_ms"] > mine["start_ms"]), None)
            others = sum(1 for lane in lanes if lane.get("kind") == "tool" and lane is not mine
                         and lane["start_ms"] >= before[-1]["start_ms"]
                         and (until is None or lane["start_ms"] < until))
            out["request_cost"] = {"cost": before[-1]["cost"], "others": others}
        return out
    return {}


def kept(who, chat: str, call: str) -> dict | None:
    """What the database holds of a call, or None when no chat in reach has it. Sync."""
    from .models import ToolLine

    for held_by, upto in recall.chain(chat):
        line = ToolLine.objects.filter(session_id=held_by, call_id=call).order_by("-id").first()
        whole = _from_answer(held_by, upto, call)
        if line is None and not whole:
            continue
        name = whole.get("name") or line.name
        out = {"chat": held_by, "call": call, "name": name, "whole": bool(whole) and "output" in whole,
               "done": "output" in whole or bool(line and line.done),
               "ok": whole["ok"] if "ok" in whole else bool(line.ok) if line else True,
               "request": request_said(name, whole["input"] if whole else line.input),
               "response": response_said(whole["output"]) if "output" in whole
               else response_said(line.summary) if line else "",
               "said": worklabel.redact(line.summary) if line else "",
               "thought": bool(whole.get("thought")), "thinking": worklabel.redact(whole.get("thinking") or "")}
        if line is not None:
            out.update(_bar(who, held_by, line.ts, call))
        return out
    return None


async def full(who, chat: str, call: str) -> dict | None:
    """Everything recorded of one call, for the person whose chat it is."""
    import asyncio

    got = await asyncio.to_thread(kept, who, chat, call)
    if got is None or got["whole"]:
        return got
    found = await _from_session(who, got["chat"], call)
    if found.get("name"):
        got.update(request=request_said(found["name"], found.get("input")),
                   thought=bool(found.get("thought")), thinking=worklabel.redact(found.get("thinking") or ""))
        if "output" in found:
            got.update(response=response_said(found["output"]), ok=bool(found.get("ok")), done=True, whole=True,
                       cut=bool(found.get("cut")))
    return got


async def _from_session(who, chat: str, call: str) -> dict:
    """The call as Claude Code's own record of the chat's session holds it, or `{}`."""
    import asyncio

    from . import claude_code_chats, freechat
    from .one_client import OneClient

    def sessions():
        held = claude_code_chats.record_of(who, chat).get("session") or ""
        free = freechat.view(str(who.org_id or ""), str(who.user_id), chat) if freechat.is_free(chat) else None
        return held or (free or {}).get("session") or "", freechat.connection_for(str(who.user_id))

    session, connection = await asyncio.to_thread(sessions)
    if not session:
        return {}
    # The one program may be starting again, or gone: then what the line kept is shown, and says so.
    with contextlib.suppress(Exception):
        return await OneClient(timeout=ONE_SECONDS).ask(
            "claude_live", do="call", chat=chat, user=str(who.user_id), connection=connection, session=session,
            call=call) or {}
    return {}
