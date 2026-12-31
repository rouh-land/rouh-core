"""What every part of `lean` shares: whose Rouh it is, the models, the clock, and the values kept for a few seconds.

One store of values read (`_seen`), one of every mode last read (`_last`) and one lock for both, so a
choice just written is read again everywhere (`forget`).

Part of `lean`; callers reach every name they use as `lean.<name>`.
"""
from __future__ import annotations

import threading
import time
from typing import Any

#: How long a value read is kept before it is read again, in seconds.
FRESH = 5.0

_seen: dict[tuple, tuple[float, Any]] = {}
#: Every mode last read, by organisation and item, never expired: what a caller that may not touch the
#: database (the event loop's thread) reads (`peek`), kept fresh by `refresh` once a minute.
_last: dict[tuple[str, str], str] = {}
_lock = threading.Lock()


def _org(org_id=None) -> str:
    if org_id:
        return str(org_id)
    from .modeldefaults import org_now

    return str(org_now())


def _m():
    from . import models

    return models


def _now() -> float:
    return time.time()


def forget() -> None:
    """Every value read is read again."""
    with _lock:
        _seen.clear()


_MISS = object()


def _cached(key):
    now = time.monotonic()
    with _lock:
        got = _seen.get(key)
        if got is not None and now - got[0] < FRESH:
            return got[1]
    return _MISS


def _keep(key, value) -> None:
    with _lock:
        _seen[key] = (time.monotonic(), value)
