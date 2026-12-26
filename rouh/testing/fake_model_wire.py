"""The events the stand-in for the model streams, as the bytes the real API sends.

One server-sent event, the start and stop of a block, a block of text with or without a citation, a
server tool's input, the ids given to tool calls, and the usage numbers a `message_delta` carries.
Used by `fake_model.build_app` for every reply and by `fake_model_web.py` for a search and a page read.
"""
from __future__ import annotations

import itertools
import json


def _sse(kind: str, payload: dict) -> bytes:
    return f"event: {kind}\ndata: {json.dumps(payload)}\n\n".encode()


#: The usage numbers on a `message_delta`. Both counts are given because the
#: real API gives both. The Messages API's `MessageDeltaUsage` has every field
#: optional, so a delta that sends only `output_tokens` leaves `input_tokens`
#: as None, and a reader that adds it to a running total raises inside the
#: stream and abandons the turn - which looks like the feature being broken and
#: cost an afternoon on 17 September 2026.
DELTA_USAGE = {"input_tokens": 1, "output_tokens": 1}

#: A fresh id for every tool call, the way the real API gives one.
#:
#: It was one fixed string until 19 September 2026, and that was invisible
#: until something kept state per call: the work tree holds a node per
#: tool_use_id, so two calls sharing an id were one node, the second call was
#: dropped as a duplicate of the first, and a test that called the same tool
#: twice saw the second call never appear on the orb.
_call_ids = (f"toolu_fake{n:04d}" for n in itertools.count(1))


def _block_start(index: int, block: dict) -> bytes:
    return _sse("content_block_start", {
        "type": "content_block_start", "index": index, "content_block": block})


def _block_stop(index: int) -> bytes:
    return _sse("content_block_stop", {"type": "content_block_stop", "index": index})


def _input_json(index: int, args: dict) -> bytes:
    """A server tool's input, streamed the way Anthropic streams it.

    It arrives after the block has opened, which is why Rouh first says only
    "Searching the web" and learns the words a moment later. Sending it in one
    piece here still exercises that path.
    """
    return _sse("content_block_delta", {
        "type": "content_block_delta", "index": index,
        "delta": {"type": "input_json_delta", "partial_json": json.dumps(args)}})


def _text(index: int, words: str, citation: dict | None = None):
    """One text block, cited the way the real API cites one when it is.

    The citation arrives as a `citations_delta` before the words, which is
    the order Anthropic streams them in; the SDK puts the two back together
    into a text block with `citations` on it, and that is what Rouh reads.
    """
    yield _block_start(index, {"type": "text", "text": ""})
    if citation is not None:
        yield _sse("content_block_delta", {
            "type": "content_block_delta", "index": index,
            "delta": {"type": "citations_delta", "citation": citation}})
    yield _sse("content_block_delta", {
        "type": "content_block_delta", "index": index,
        "delta": {"type": "text_delta", "text": words}})
    yield _block_stop(index)
