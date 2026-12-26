"""An email case's own model requests, read back from the request log (`llm_requests`).

`turns_of` puts them together into turns, each with its calls, its transcript and its brief;
`request_for` rebuilds one request whole. A request is only ever read under the case's own chat,
its person and their organisation. Used by `rouh/case_trace_collect.py`, and `request_for` by the
case page and `manage.py case_trace`, through `rouh/case_trace.py`.
"""
from __future__ import annotations

import json

from .case_trace_words import _clock


def _requests(case) -> list:
    """Every model request the case's own chat made, oldest first, for its own person."""
    from .models import LLMRequest

    if not case.chat_id:
        return []
    # bounded: the requests of one case's own chat, no other's
    return list(LLMRequest.objects.filter(user_id=case.user_id, org_id=case.org_id,
                                          session_id=case.chat_id).order_by("id"))


def _bodies(hashes) -> dict:
    from .models import LLMPiece

    wanted = [h for h in dict.fromkeys(hashes) if h]
    if not wanted:
        return {}
    out = {}
    # bounded: the pieces named by their hashes, at most three for each of one case's requests
    for digest, body in LLMPiece.objects.filter(hash__in=wanted).values_list("hash", "body"):
        try:
            out[digest] = json.loads(body)
        except ValueError:
            out[digest] = body
    return out


def _text_of(message) -> str:
    """The words of one message as the model got it."""
    if isinstance(message, str):
        return message
    content = (message or {}).get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(str(block.get("text") or ""))
    return "\n".join(parts)


def _result_text(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, str):
        return content
    return "\n".join(str(b.get("text") or "") for b in content or []
                     if isinstance(b, dict) and b.get("type") == "text")


def _money(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def turns_of(case) -> list[dict]:
    """The case's model turns from the request log, each with its calls and transcript."""
    rows = _requests(case)
    groups: dict[str, list] = {}
    for row in rows:
        groups.setdefault(row.turn_id or f"request-{row.id}", []).append(row)
    lasts = [h for row in rows for h in (row.message_pieces or [])[-3:]]
    bodies = _bodies(lasts)
    out = []
    for turn_id, reqs in groups.items():
        calls, transcript, tools_called = [], [], []
        report_call = None
        for i, row in enumerate(reqs):
            calls.append({
                "id": row.id, "model": row.served_model or row.model, "status": row.status,
                "attempt": row.attempt, "effort": row.effort, "thinking": row.thinking,
                "input_tokens": row.input_tokens, "output_tokens": row.output_tokens,
                "cache_read_tokens": row.cache_read_tokens,
                "cache_write_tokens": row.cache_write_tokens,
                "cost": _money(row.cost_usd), "ms": row.duration_ms or 0,
                "stop_reason": row.stop_reason, "error": row.error,
                "at": row.started_at, "when": _clock(row.started_at),
            })
            content = ((row.response or {}).get("content") or []) if row.response else []
            for block in content:
                kind = block.get("type") if isinstance(block, dict) else ""
                if kind == "thinking" and block.get("thinking"):
                    transcript.append({"kind": "thinking", "text": block["thinking"],
                                       "request": row.id})
                elif kind == "text" and block.get("text"):
                    transcript.append({"kind": "said", "text": block["text"],
                                       "request": row.id})
                elif kind in ("tool_use", "server_tool_use"):
                    entry = {"kind": "call", "name": block.get("name") or "",
                             "input": block.get("input") or {}, "request": row.id,
                             "id": block.get("id") or ""}
                    entry["input_json"] = json.dumps(entry["input"], indent=2,
                                                     ensure_ascii=False)
                    transcript.append(entry)
                    tools_called.append(entry["name"])
                    if entry["name"] == "case_report" and isinstance(entry["input"], dict):
                        report_call = entry["input"]
                elif kind.endswith("_tool_result"):
                    # A server tool's answer (web_fetch, web_search) comes back
                    # inside the same response as its call.
                    inner = block.get("content")
                    said = json.dumps(inner, ensure_ascii=False)[:6000] \
                        if not isinstance(inner, str) else inner[:6000]
                    if isinstance(inner, dict) and inner.get("type", "").endswith("_error"):
                        said = f"Error: {inner.get('error_code') or inner}"
                    for entry in reversed(transcript):
                        if entry.get("kind") == "call" and \
                                entry.get("id") == block.get("tool_use_id"):
                            entry["result"] = said
                            entry["error"] = "error" in str(inner)[:200].lower()
                            break
            if row.status != "ok" and not content:
                transcript.append({"kind": "error", "request": row.id,
                                   "text": f"Request {row.id} ended {row.status}"
                                           + (f": {row.error}" if row.error else ".")})
            nxt = reqs[i + 1] if i + 1 < len(reqs) else None
            if nxt is not None:
                last = bodies.get((nxt.message_pieces or [None])[-1])
                blocks = (last or {}).get("content") if isinstance(last, dict) else None
                for block in blocks if isinstance(blocks, list) else []:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        for entry in reversed(transcript):
                            if entry.get("kind") == "call" and \
                                    entry.get("id") == block.get("tool_use_id"):
                                entry["result"] = _result_text(block)[:6000]
                                entry["error"] = bool(block.get("is_error"))
                                break
        first = reqs[0]
        # The brief is the turn's own note, the last user message of a request
        # that is not a tool's result. A first request can be cut short and
        # sent again with a pause note in its place, so the longest wins.
        brief = max((_text_of(bodies.get(h)) for r in reqs
                     for h in (r.message_pieces or [])[-3:]
                     if isinstance(bodies.get(h), dict) and bodies[h].get("role") == "user"),
                    key=len, default="")
        out.append({
            "turn_id": turn_id, "started": first.started_at,
            "ended": max((r.finished_at or r.started_at) for r in reqs),
            "calls": calls, "transcript": transcript, "tools_called": tools_called,
            "report_call": report_call, "brief": brief,
            "cost": round(sum(c["cost"] for c in calls), 6),
            "ms": sum(c["ms"] for c in calls),
            "model": calls[-1]["model"] if calls else "",
            "first_request": first.id, "tools_piece": first.tools_piece,
            "system_piece": first.system_piece, "purpose": first.purpose or "",
        })
    out.sort(key=lambda t: t["started"])
    return out


def tool_names(tools_piece: str) -> list[str]:
    """The names of the tools a request offered, from its tools piece."""
    if not tools_piece:
        return []
    tools = _bodies([tools_piece]).get(tools_piece)
    names = []
    for tool in tools if isinstance(tools, list) else []:
        if isinstance(tool, dict):
            names.append(str(tool.get("name") or tool.get("type") or ""))
    return [n for n in names if n]


def request_for(case, request_id: int) -> dict | None:
    """One request of this case's chat, rebuilt whole as it was sent, with its answer."""
    from . import llmlog
    from .models import LLMRequest

    row = LLMRequest.objects.filter(id=request_id, user_id=case.user_id, org_id=case.org_id,
                                    session_id=case.chat_id).first() if case.chat_id else None
    if row is None:
        return None
    asked = llmlog.request_of(row)
    return {"id": row.id, "model": row.served_model or row.model, "status": row.status,
            "when": _clock(row.started_at), "request": asked,
            "response": row.response or {}, "reasoning": row.reasoning or "",
            "text": row.text or "", "cost": _money(row.cost_usd),
            "input_tokens": row.input_tokens, "output_tokens": row.output_tokens,
            "cache_read_tokens": row.cache_read_tokens, "ms": row.duration_ms or 0}
