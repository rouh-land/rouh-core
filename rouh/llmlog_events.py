"""The parts an answer comes in, put back together: each event of a stream, and Anthropic's events as
the one message the SDK makes of them."""
from __future__ import annotations

import json


def _number(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _events(text: str):
    """Each server-sent event's data, parsed."""
    for chunk in text.replace("\r\n", "\n").split("\n\n"):
        data = [line[5:].lstrip() for line in chunk.split("\n") if line.startswith("data:")]
        if not data:
            continue
        try:
            event = json.loads("\n".join(data))
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def _assemble(events) -> tuple[dict, dict | None]:
    message: dict = {}
    blocks: dict[int, dict] = {}
    partial: dict[int, str] = {}
    error = None
    for event in events:
        kind = event.get("type")
        if kind == "message_start":
            message = dict(event.get("message") or {})
            message["usage"] = dict(message.get("usage") or {})
        elif kind == "content_block_start":
            at = _number(event.get("index"), len(blocks))
            blocks[at] = dict(event.get("content_block") or {})
        elif kind == "content_block_delta":
            at = _number(event.get("index"), 0)
            block = blocks.setdefault(at, {})
            delta = event.get("delta") or {}
            what = delta.get("type")
            if what == "input_json_delta":
                partial[at] = partial.get(at, "") + str(delta.get("partial_json") or "")
            elif what == "citations_delta":
                if not isinstance(block.get("citations"), list):
                    block["citations"] = []
                block["citations"].append(delta.get("citation"))
            elif what == "signature_delta":
                block["signature"] = delta.get("signature")
            else:
                # text_delta, thinking_delta, and whatever comes next: a
                # string is added to, anything else is replaced.
                for key, value in delta.items():
                    if key == "type":
                        continue
                    if isinstance(value, str):
                        block[key] = str(block.get(key) or "") + value
                    else:
                        block[key] = value
        elif kind == "content_block_stop":
            at = _number(event.get("index"), 0)
            if at in partial:
                blocks.setdefault(at, {})["input"] = _parsed(partial.pop(at))
        elif kind == "message_delta":
            for key, value in (event.get("delta") or {}).items():
                message[key] = value
            usage = message.setdefault("usage", {})
            for key, value in (event.get("usage") or {}).items():
                if value is not None:
                    usage[key] = value
        elif kind == "error":
            error = event.get("error") if isinstance(event.get("error"), dict) else event
    # A block cut off before it closed keeps what had arrived of its input.
    for at, pieces in partial.items():
        blocks.setdefault(at, {})["input"] = _parsed(pieces)
    if message or blocks:
        message["content"] = [blocks[at] for at in sorted(blocks)]
    return message, error


def _parsed(text: str):
    try:
        return json.loads(text) if text else {}
    except ValueError:
        return {"unfinished": text}
