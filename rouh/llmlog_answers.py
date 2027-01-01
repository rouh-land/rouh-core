"""What came back, as one message and its error, whichever company answered in words or numbers.

Anthropic's Messages, OpenAI's Responses, the Chat Completions of Google, xAI and the others, and the
embeddings and decisions. The pictures and clips are in `rouh/llmlog_images.py`.
"""
from __future__ import annotations

import json

from .llmlog_events import _assemble, _events, _number


def read_answer(raw: bytes) -> tuple[dict, dict | None]:
    """The answer as one message, and the error if there was one.

    A streamed answer is put back together from its events the way the SDK
    does it; one that was not streamed, or an error the API sent as a status,
    is one JSON body.
    """
    text = raw.decode("utf-8", errors="replace")
    stripped = text.lstrip()
    if stripped.startswith("{"):
        try:
            body = json.loads(stripped)
        except ValueError:
            return {}, {"type": "unreadable", "message": stripped[:500]}
        if isinstance(body, dict) and body.get("type") == "error":
            return {}, body.get("error") if isinstance(body.get("error"), dict) else body
        return (body if isinstance(body, dict) else {}), None
    return _assemble(_events(text))


def read_openai_answer(raw: bytes) -> tuple[dict, dict | None]:
    """An OpenAI Responses answer as the same one message, and its error.

    The finished response out of the stream's last `response.*` event, with
    what the columns want beside it: its usage in the names `costs` reads (an
    uncached count, cache reads, cache writes, output), its words, what it
    said of its reasoning, and how many searches it ran. A stream stopped
    before it finished keeps the words that had arrived.
    """
    text = raw.decode("utf-8", errors="replace")
    stripped = text.lstrip()
    if stripped.startswith("{"):
        try:
            body = json.loads(stripped)
        except ValueError:
            return {}, {"type": "unreadable", "message": stripped[:500]}
        if isinstance(body, dict) and isinstance(body.get("error"), dict):
            return {}, body["error"]
        return _openai_message(body if isinstance(body, dict) else {}, ""), None
    response: dict = {}
    said: list[str] = []
    error = None
    for event in _events(text):
        kind = str(event.get("type") or "")
        if kind == "response.output_text.delta":
            said.append(str(event.get("delta") or ""))
        elif kind.startswith("response.") and isinstance(event.get("response"), dict):
            response = event["response"]
            if kind == "response.failed" and isinstance(response.get("error"), dict):
                error = dict(response["error"], type=response["error"].get("code") or "failed")
        elif kind == "error":
            error = {"type": str(event.get("code") or "error"),
                     "message": str(event.get("message") or "")}
    return _openai_message(response, "".join(said)), error


def read_chat_answer(raw: bytes) -> tuple[dict, dict | None]:
    """A Chat Completions answer from Google's or xAI's endpoint, streamed or whole, as the same
    one message: its words, its reasoning where the provider sends it, its tool calls, and its
    usage in the names `costs` reads (the uncached prompt, the cached part, the output)."""
    text = raw.decode("utf-8", errors="replace")
    stripped = text.lstrip()
    chunks = []
    if stripped.startswith(("{", "[")):
        try:
            body = json.loads(stripped)
        except ValueError:
            return {}, {"type": "unreadable", "message": stripped[:500]}
        if isinstance(body, list):              # Google sends an error as a list of one
            body = body[0] if body and isinstance(body[0], dict) else {}
        if isinstance(body, dict) and isinstance(body.get("error"), dict):
            return {}, {"type": str(body["error"].get("status") or body["error"].get("code") or "error"),
                        "message": str(body["error"].get("message") or "")}
        chunks = [body] if isinstance(body, dict) else []
    else:
        chunks = list(_events(text))
    words, thought, calls = [], [], {}
    usage, model, rid, finish, error = {}, "", "", "", None
    for chunk in chunks:
        if isinstance(chunk.get("error"), dict):
            error = {"type": str(chunk["error"].get("code") or "error"),
                     "message": str(chunk["error"].get("message") or "")}
        model = str(chunk.get("model") or model)
        rid = str(chunk.get("id") or rid)
        if isinstance(chunk.get("usage"), dict):
            usage = chunk["usage"]
        for choice in chunk.get("choices") or []:
            if not isinstance(choice, dict):
                continue
            part = choice.get("delta") if isinstance(choice.get("delta"), dict) else (
                choice.get("message") if isinstance(choice.get("message"), dict) else {})
            if part.get("content"):
                words.append(str(part["content"]))
            if part.get("reasoning_content"):
                thought.append(str(part["reasoning_content"]))
            for call in part.get("tool_calls") or []:
                if not isinstance(call, dict):
                    continue
                held = calls.setdefault(call.get("index", len(calls)), {"id": "", "name": "", "arguments": ""})
                held["id"] = call.get("id") or held["id"]
                fn = call.get("function") if isinstance(call.get("function"), dict) else {}
                held["name"] = fn.get("name") or held["name"]
                held["arguments"] += str(fn.get("arguments") or "")
            finish = str(choice.get("finish_reason") or finish)
    out = {"id": rid, "model": model, "stop_reason": finish, "text": "".join(words),
           "reasoning": "".join(thought), "web_searches": 0,
           "content": ([{"type": "text", "text": "".join(words)}] if words else [])
           + [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["arguments"]}
              for _, c in sorted(calls.items())]}
    if usage:
        details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
        sent = _number(usage.get("prompt_tokens"), 0)
        read = _number(details.get("cached_tokens"), 0)
        out["usage"] = {"input_tokens": max(0, sent - read),
                        "output_tokens": _number(usage.get("completion_tokens"), 0),
                        "cache_read_input_tokens": read, "cache_creation_input_tokens": 0}
        if isinstance(usage.get("cost"), (int, float)):      # OpenRouter's own price of the call
            out["usage"]["reported_cost"] = float(usage["cost"])
    return out, error


def read_openai_other(raw: bytes) -> tuple[dict, dict | None]:
    """An answer from OpenAI's embeddings or Decisions endpoint, or Voyage AI's
    embeddings, as one message.

    The vectors themselves are not kept: a thousand numbers per passage say
    nothing to anybody reading the log, and the passage they were made from is
    already in the request. How many came back, the model and the tokens are.
    """
    text = raw.decode("utf-8", errors="replace").strip()
    try:
        body = json.loads(text) if text else {}
    except ValueError:
        return {}, {"type": "unreadable", "message": text[:500]}
    if not isinstance(body, dict):
        return {}, {"type": "unreadable", "message": text[:500]}
    if isinstance(body.get("error"), dict):
        return {}, body["error"]
    if "detail" in body and "data" not in body:
        # Voyage's way of saying no: `{"detail": "..."}` with a 4xx status.
        return {}, {"type": "error", "message": str(body["detail"])[:500]}
    usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
    kept = {k: v for k, v in body.items() if k != "data"}
    if isinstance(body.get("data"), list):
        kept["data"] = f"{len(body['data'])} vectors"
    sent = _number(usage.get("input_tokens", usage.get("prompt_tokens", usage.get("total_tokens"))), 0)
    out = {"id": body.get("id") or "", "model": body.get("model") or "",
           "stop_reason": "", "content": [], "response": kept,
           "text": kept.get("data") if isinstance(kept.get("data"), str)
           else json.dumps(kept.get("answers", kept.get("output", "")), ensure_ascii=False)[:4000],
           "reasoning": "", "web_searches": 0}
    if usage and isinstance(body.get("answers"), list):
        # A decision's `input_tokens` holds its cache reads and writes, which are priced
        # apart; its output is kept and never charged (`costs.decision_cost`).
        from .llm import decision_usage

        out["usage"] = decision_usage(usage)
    elif usage:
        out["usage"] = {"input_tokens": sent,
                        "output_tokens": _number(usage.get("output_tokens"), 0),
                        "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    return out, None


def _openai_message(response: dict, streamed: str) -> dict:
    output = [i for i in response.get("output") or [] if isinstance(i, dict)]
    words = "".join(str(p.get("text") or "") for i in output if i.get("type") == "message"
                    for p in i.get("content") or [] if isinstance(p, dict)
                    and p.get("type") == "output_text")
    thought = "\n\n".join(str(s.get("text") or "") for i in output if i.get("type") == "reasoning"
                           for s in i.get("summary") or [] if isinstance(s, dict))
    usage = response.get("usage") if isinstance(response.get("usage"), dict) else {}
    details = usage.get("input_tokens_details") if isinstance(
        usage.get("input_tokens_details"), dict) else {}
    sent = _number(usage.get("input_tokens"), 0)
    read = _number(details.get("cached_tokens"), 0)
    wrote = _number(details.get("cache_write_tokens"), 0)
    reason = (response.get("incomplete_details") or {}).get("reason") if isinstance(
        response.get("incomplete_details"), dict) else None
    # "in_progress" and "queued" are how a response begins, never how it ends: a stream with nothing
    # later was stopped before its last part, and has no ending to say.
    status = str(response.get("status") or "")
    unfinished = status in ("in_progress", "queued")
    out = {"id": response.get("id") or "", "model": response.get("model") or "",
           "stop_reason": reason or ("" if unfinished else status),
           "unfinished": unfinished,
           "content": output, "text": words or streamed, "reasoning": thought,
           "web_searches": sum(1 for i in output if i.get("type") == "web_search_call")}
    if usage:
        out["usage"] = {"input_tokens": max(0, sent - read - wrote),
                        "output_tokens": _number(usage.get("output_tokens"), 0),
                        "cache_read_input_tokens": read,
                        "cache_creation_input_tokens": wrote}
    return out
