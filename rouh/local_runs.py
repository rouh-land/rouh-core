"""A background job on a model of your own server: Claude Code asking it through Rouh.

Petar, 5 December 2026: "Chats can use Ollama, LM Studio, vLLM or llama.cpp at $0, but background
jobs still need Claude Code or Codex, so a cloud key is required" - fix that. A chat asks a server
of the organisation's own (`config.LOCAL`, `rouh/compat.py`) through OpenAI's Chat Completions,
which every such server speaks. A job is a Claude Code run of the one program, and Claude Code
speaks only Anthropic's Messages API. So Rouh stands between the two:

- The one program starts a run whose model is one of your own server's ("local/qwen2.5:7b") with
  Claude Code pointed at Rouh (`ANTHROPIC_BASE_URL`, `one/agents.py`, `local_model_env`), showing
  the worker's key and the run's id rather than any login of the person's.
- Rouh answers ``/internal/localmodel/v1/messages`` here (`rouh/web/views.py`): it reads the
  Messages request, asks the organisation's own server the same thing through Chat Completions,
  with the client that writes every request down (`llm._client`, `llmlog`), and answers in
  Anthropic's shape, streamed the way Claude Code reads it (message_start, content blocks of text
  and tool calls, message_delta, message_stop).

Nothing reaches a cloud: no Anthropic or OpenAI key or sign-in is used for such a run, and it costs
nothing per answer. What a model of your own cannot do in a run is said on the Models page beside
the use and in README.md: Anthropic's own web search, which runs on Anthropic's side, and reading a
picture unless the model itself reads pictures. Everything else Claude Code does - its files,
commands, the browser over MCP, Rouh's own tools - is the run's own, on this side.
"""
from __future__ import annotations

import json
import logging
import secrets
import time
from typing import Any, AsyncIterator

from .config import LOCAL, open_model, wire_model

log = logging.getLogger("rouh.local_runs")

#: The use whose calls a local run's requests are written down under on the cost page.
PURPOSE = "code_runs"

#: Chat Completions' reasons for stopping, as Anthropic says them.
STOPS = {"stop": "end_turn", "length": "max_tokens", "tool_calls": "tool_use",
         "function_call": "tool_use", "content_filter": "refusal"}


class Refused(ValueError):
    """A request this bridge will not pass on, with its HTTP status and Anthropic's error type."""

    def __init__(self, message: str, status: int = 400, kind: str = "invalid_request_error") -> None:
        super().__init__(message)
        self.status = status
        self.kind = kind


def error_body(message: str, kind: str = "api_error") -> dict:
    """An error as Anthropic's API says one, which Claude Code shows the run."""
    return {"type": "error", "error": {"type": kind, "message": message}}


def model_of(body: dict) -> str:
    """The model a request asks, as Rouh names it ("local/<id>"), or Refused. A run is told only its
    own server's models (`local_model_env` sets every one of Claude Code's model names to it)."""
    model = str(body.get("model") or "").strip()
    found = open_model(model)
    if found is None or found[0] != LOCAL:
        raise Refused(f"{model or 'No model'} is not a model of your own server; this address only asks "
                      "the server set under Models, Providers.", 404, "not_found_error")
    return model


def _system(body: dict) -> str:
    system = body.get("system")
    if isinstance(system, list):
        return "\n\n".join(str(b.get("text") or "") for b in system
                           if isinstance(b, dict) and b.get("type") == "text")
    return str(system or "")


def _tools(body: dict) -> list[dict]:
    """Anthropic's tools as Chat Completions' functions. A tool run on Anthropic's side (web search,
    which has a type and no schema) has nothing here to run it, so it is left out."""
    from .compat import _schema

    out = []
    for tool in body.get("tools") or []:
        if not isinstance(tool, dict) or not tool.get("name") or "input_schema" not in tool:
            continue
        out.append({"type": "function", "function": {
            "name": str(tool["name"]), "description": str(tool.get("description") or "")[:4000],
            "parameters": _schema(tool.get("input_schema"))}})
    return out


def _tool_choice(body: dict, tools: list[dict]):
    choice = body.get("tool_choice")
    if not tools or not isinstance(choice, dict):
        return None
    kind = choice.get("type")
    if kind == "any":
        return "required"
    if kind == "none":
        return "none"
    if kind == "tool" and choice.get("name"):
        return {"type": "function", "function": {"name": str(choice["name"])}}
    return None


def request(body: dict) -> dict:
    """The Chat Completions request for an Anthropic Messages request (without `stream`)."""
    from .llm import chat_messages, compat_effort, open_limit

    model = model_of(body)
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        raise Refused("messages: at least one message is needed")
    out: dict[str, Any] = {"model": wire_model(model), "messages": chat_messages(_system(body), messages)}
    limit = int(body.get("max_tokens") or 4096)
    out.update(open_limit(LOCAL, max(1, limit)))
    tools = _tools(body)
    if tools:
        out["tools"] = tools
        picked = _tool_choice(body, tools)
        if picked is not None:
            out["tool_choice"] = picked
    for name in ("temperature", "top_p"):
        if isinstance(body.get(name), (int, float)):
            out[name] = body[name]
    stops = body.get("stop_sequences")
    if isinstance(stops, list) and stops:
        out["stop"] = [str(s) for s in stops][:4]
    # Thinking is not asked: Claude Code's thinking blocks need Anthropic's signatures, and a small
    # model left to think spends the answer's budget saying nothing (`llm.compat_effort`).
    out["reasoning_effort"] = compat_effort(LOCAL, model, "")
    return out


def count_tokens(body: dict) -> dict:
    """Claude Code's estimate of a request's size: about four characters a token, as no Chat
    Completions server says it without answering."""
    size = len(_system(body)) + len(json.dumps(body.get("messages") or [], ensure_ascii=False)) \
        + len(json.dumps(body.get("tools") or [], ensure_ascii=False))
    return {"input_tokens": max(1, size // 4)}


def _usage(u) -> dict:
    if u is None:
        return {}
    details = getattr(u, "prompt_tokens_details", None)
    cached = int(getattr(details, "cached_tokens", 0) or 0) if details is not None else 0
    return {"input_tokens": max(0, int(getattr(u, "prompt_tokens", 0) or 0) - cached),
            "output_tokens": int(getattr(u, "completion_tokens", 0) or 0),
            "cache_read_input_tokens": cached, "cache_creation_input_tokens": 0}


class Reply:
    """One answer in Anthropic's shape, built from Chat Completions' chunks: the events Claude Code
    reads as they come (`feed`, `end`), and the whole message at the end (`message`)."""

    def __init__(self, model: str) -> None:
        self.model = model
        self.id = "msg_" + secrets.token_hex(12)
        self.blocks: list[dict] = []
        self.open: int | None = None        # the index of the block being written, or None
        self.open_kind = ""                 # "text", or the tool call's index as a string
        self.args: dict[int, str] = {}      # a tool block's arguments so far, by block index
        self.tools: dict[str, int] = {}     # a server's tool call index -> its block
        self.finish = ""
        self.usage: dict = {}

    def start(self) -> list[dict]:
        return [{"type": "message_start", "message": {
            "id": self.id, "type": "message", "role": "assistant", "model": self.model, "content": [],
            "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 0, "output_tokens": 0}}}]

    def _close(self) -> list[dict]:
        if self.open is None:
            return []
        index, self.open, self.open_kind = self.open, None, ""
        block = self.blocks[index]
        out = []
        if block["type"] == "tool_use":
            raw = self.args.get(index, "")
            try:
                block["input"] = json.loads(raw) if raw.strip() else {}
            except ValueError:
                block["input"] = {}
                log.info("a local run's tool call %s came with arguments that are not JSON", block["name"])
            if not raw.strip():
                out.append({"type": "content_block_delta", "index": index,
                            "delta": {"type": "input_json_delta", "partial_json": "{}"}})
        out.append({"type": "content_block_stop", "index": index})
        return out

    def _open(self, block: dict, kind: str) -> list[dict]:
        out = self._close()
        self.blocks.append(block)
        self.open, self.open_kind = len(self.blocks) - 1, kind
        shown = {**block, "input": {}} if block["type"] == "tool_use" else {**block, "text": ""}
        out.append({"type": "content_block_start", "index": self.open, "content_block": shown})
        return out

    def feed(self, chunk) -> list[dict]:
        out: list[dict] = []
        if getattr(chunk, "usage", None) is not None:
            self.usage = _usage(chunk.usage)
        for choice in getattr(chunk, "choices", None) or []:
            delta = getattr(choice, "delta", None)
            text = getattr(delta, "content", None) if delta is not None else None
            if text:
                if self.open_kind != "text":
                    out += self._open({"type": "text", "text": ""}, "text")
                self.blocks[self.open]["text"] += text
                out.append({"type": "content_block_delta", "index": self.open,
                            "delta": {"type": "text_delta", "text": text}})
            for call in (getattr(delta, "tool_calls", None) or []) if delta is not None else []:
                key = str(getattr(call, "index", None) if getattr(call, "index", None) is not None
                          else getattr(call, "id", "") or len(self.tools))
                fn = getattr(call, "function", None)
                if key not in self.tools:
                    name = str(getattr(fn, "name", "") or "") if fn is not None else ""
                    ident = str(getattr(call, "id", "") or "") or "toolu_" + secrets.token_hex(12)
                    out += self._open({"type": "tool_use", "id": ident, "name": name, "input": {}}, key)
                    self.tools[key] = self.open
                elif self.open_kind != key:
                    continue        # arguments for a call already closed: none of the servers does this
                piece = str(getattr(fn, "arguments", "") or "") if fn is not None else ""
                if piece:
                    self.args[self.open] = self.args.get(self.open, "") + piece
                    out.append({"type": "content_block_delta", "index": self.open,
                                "delta": {"type": "input_json_delta", "partial_json": piece}})
            if getattr(choice, "finish_reason", None):
                self.finish = str(choice.finish_reason)
        return out

    @property
    def stop_reason(self) -> str:
        if any(b["type"] == "tool_use" for b in self.blocks):
            return "tool_use"        # some servers say "stop" after a tool call
        return STOPS.get(self.finish, "end_turn")

    def end(self) -> list[dict]:
        out = self._close()
        out.append({"type": "message_delta", "delta": {"stop_reason": self.stop_reason, "stop_sequence": None},
                    "usage": {"output_tokens": int(self.usage.get("output_tokens") or 0),
                              "input_tokens": int(self.usage.get("input_tokens") or 0)}})
        out.append({"type": "message_stop"})
        return out

    def message(self) -> dict:
        self._close()
        return {"id": self.id, "type": "message", "role": "assistant", "model": self.model,
                "content": self.blocks or [{"type": "text", "text": ""}], "stop_reason": self.stop_reason,
                "stop_sequence": None,
                "usage": {"input_tokens": int(self.usage.get("input_tokens") or 0),
                          "output_tokens": int(self.usage.get("output_tokens") or 0)}}


def whose(job: str):
    """The identity a run's requests are asked for: the job's own, else the installation's owner.
    Sync: it reads the database."""
    from . import job_gateway, telegram
    from .tenancy import Tenancy

    if job:
        scope, _ = job_gateway.scope_of(job)
        if scope is not None:
            return scope.who
    return telegram.phone_owner(Tenancy())


async def open_stream(body: dict, job: str, who) -> tuple[Reply, AsyncIterator]:
    """Ask the organisation's own server, streamed. Raises Refused for a request it cannot ask, and
    whatever the server raised when it would not answer."""
    import asyncio

    from . import llm, llmlog, providerkeys
    from .config import config

    org = str(getattr(who, "org_id", "") or "") or None
    wanted = request(body)
    model = model_of(body)
    if not await asyncio.to_thread(providerkeys.has, LOCAL, org, config):
        raise Refused("No server of your own is set up: add its address under Models, Providers.",
                      401, "authentication_error")
    try:
        client = llm._client(LOCAL, config, org)
    except llm.Cannot as exc:
        raise Refused(str(exc), 401, "authentication_error") from exc
    with llmlog.about(who, purpose=PURPOSE, session_id=job[:80] if job else ""):
        stream = await client.chat.completions.create(**wanted, stream=True,
                                                      stream_options={"include_usage": True})
    return Reply(model), stream


def sse(event: dict) -> bytes:
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n".encode()


async def answer(body: dict, job: str, who) -> tuple[int, Any]:
    """(status, what to send): an async iterator of server-sent events when the request asked to be
    streamed, else the whole message or an error, as a dict."""
    began = time.monotonic()
    try:
        reply, stream = await open_stream(body, job, who)
    except Refused as exc:
        return exc.status, error_body(str(exc), exc.kind)
    except Exception as exc:  # the server would not answer: said to the run as Anthropic would
        log.warning("a local run's model server would not answer (%s: %s)", type(exc).__name__, exc)
        return 529, error_body(f"Your own model server would not answer: {type(exc).__name__}: {exc}"[:500],
                               "overloaded_error")

    async def events() -> AsyncIterator[bytes]:
        for e in reply.start():
            yield sse(e)
        try:
            async for chunk in stream:
                for e in reply.feed(chunk):
                    yield sse(e)
        except Exception as exc:
            log.warning("a local run's answer broke off (%s: %s)", type(exc).__name__, exc)
            yield sse(error_body(f"Your own model server stopped mid-answer: {type(exc).__name__}"[:300],
                                 "overloaded_error"))
            return
        for e in reply.end():
            yield sse(e)
        log.info("a local run's answer from %s: %s blocks, %s, %.1f s", reply.model, len(reply.blocks),
                 reply.stop_reason, time.monotonic() - began)

    if body.get("stream"):
        return 200, events()
    async for _ in events():
        pass
    return 200, reply.message()
