"""The events the stand-in for OpenAI streams, as the bytes the real API sends.

One server-sent event, the numbers its ids are made of, and the usage every response carries, with what a
real cache would have read and written. Used by `fake_openai.build_app` for every reply and by
`fake_openai_pictures.py` for a picture arriving.
"""
from __future__ import annotations

import itertools
import json

_ids = itertools.count(1)

_last_prefix = {"text": ""}


def _sse(payload: dict) -> bytes:
    return f"event: {payload['type']}\ndata: {json.dumps(payload)}\n\n".encode()


def usage_of(raw: bytes, body: dict) -> dict:
    """What a real cache would report: the prefix shared with the last request read."""
    text = json.dumps([body.get("instructions"), body.get("tools"), body.get("input")])
    before = _last_prefix["text"]
    common = 0
    for a, b in zip(before, text):
        if a != b:
            break
        common += 1
    _last_prefix["text"] = text
    sent = max(1, len(text) // 4)
    read = min(sent, common // 4)
    wrote = max(0, sent - read) if sent >= 1024 else 0
    return {"input_tokens": sent,
            "input_tokens_details": {"cached_tokens": read, "cache_write_tokens": wrote},
            "output_tokens": 40, "output_tokens_details": {"reasoning_tokens": 12},
            "total_tokens": sent + 40}
