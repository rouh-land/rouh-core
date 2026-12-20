"""Where a reading of Rouh's own server spent its time, said on its answer (`Server-Timing`).

Petar, 29 November 2026, of the notice that a screen was slow: "when I get one of those, I want
to know exactly which page, which call was made". The page knew how long a reading took and
nothing of why. So every answer to ``/api/`` now carries a ``Server-Timing`` header, which the
page can read and the slow screen's notice says (`rouh/slow_reads.py`):

- ``total``: from the moment the request reached Rouh to the moment its answer started.
- ``lane``: how long it waited for the lane of work nobody is waiting on (`X-Rouh-Later`).
- ``start``: how long it took to reach its first database query, which is mostly waiting for a
  thread and for Python's one lock behind other work.
- ``db``: the time spent in database queries, with how many there were.
- ``query``: the slowest single query, with its verb and the tables it read (never its values).

The browser's own time less ``total`` is the time before Rouh had the request at all: the
network, the proxy, or a server too busy to accept it.

The numbers live in a context variable for one request and go with it; what is kept of them is
each request's total, database time and queries, summed by code path and hour
(`rouh/request_times.py`, since 20 December 2026). A query
on a thread the request handed work to is counted, because asgiref and ``asyncio.to_thread`` copy
the context into the thread, and the counter is one object they all add to.
"""
from __future__ import annotations

import contextvars
import re
import time

#: The request being timed, or None outside one.
_NOW: contextvars.ContextVar["Timing | None"] = contextvars.ContextVar("rouh_reqtiming", default=None)

#: The tables a query names, after FROM, JOIN, UPDATE or INTO.
_TABLES = re.compile(r'\b(?:FROM|JOIN|UPDATE|INTO)\s+"?([A-Za-z_][A-Za-z0-9_]*)"?', re.I)


class Timing:
    """One request's clock."""

    __slots__ = ("began", "lane_ms", "first_ms", "db_ms", "queries", "worst_ms", "worst")

    def __init__(self) -> None:
        self.began = time.perf_counter()
        self.lane_ms = 0.0
        self.first_ms = -1.0
        self.db_ms = 0.0
        self.queries = 0
        self.worst_ms = 0.0
        self.worst = ""

    def since(self) -> float:
        return (time.perf_counter() - self.began) * 1000

    def query(self, sql: str, started: float, ms: float) -> None:
        if self.first_ms < 0:
            self.first_ms = (started - self.began) * 1000
        self.queries += 1
        self.db_ms += ms
        if ms > self.worst_ms:
            self.worst_ms = ms
            self.worst = sql

    def header(self) -> bytes:
        """The ``Server-Timing`` value, in ASCII."""
        parts = [f"total;dur={self.since():.0f}"]
        if self.lane_ms >= 1:
            parts.append(f'lane;dur={self.lane_ms:.0f};desc="waiting for the background lane"')
        if self.first_ms >= 0:
            parts.append(f'start;dur={self.first_ms:.0f};desc="before the first query"')
        parts.append(f'db;dur={self.db_ms:.0f};desc="{self.queries} queries"')
        if self.worst:
            parts.append(f'query;dur={self.worst_ms:.0f};desc="{shape(self.worst)}"')
        return ", ".join(parts).encode("ascii", "replace")


def shape(sql: str) -> str:
    """What a query was, without anything it was asked about: its verb and its tables."""
    text = " ".join(str(sql or "").split())
    verb = (text.split(" ", 1)[0] if text else "").upper()
    if verb == "WITH":
        verb = "SELECT"
    tables: list[str] = []
    for name in _TABLES.findall(text):
        if name.lower() not in ("select", "lateral") and name not in tables:
            tables.append(name)
    said = verb + (" " + ", ".join(tables[:4]) if tables else "")
    if len(tables) > 4:
        said += f" and {len(tables) - 4} more"
    return re.sub(r"[^A-Za-z0-9_ ,.-]", "", said)[:90] or "a query"


def begin() -> tuple[Timing, contextvars.Token]:
    t = Timing()
    return t, _NOW.set(t)


def end(token: contextvars.Token) -> None:
    _NOW.reset(token)


def current() -> Timing | None:
    return _NOW.get()


def watch(execute, sql, params, many, context):
    """A Django execute wrapper: the query's time, added to the request it is part of."""
    t = _NOW.get()
    if t is None:
        return execute(sql, params, many, context)
    started = time.perf_counter()
    try:
        return execute(sql, params, many, context)
    finally:
        t.query(sql, started, (time.perf_counter() - started) * 1000)


def wrap(app):
    """The ASGI app, with every ``/api/`` answer saying where its time went, and every request's
    time kept (`rouh/request_times.py`)."""
    from . import request_times

    async def timed(scope, receive, send):
        path = str(scope.get("path") or "")
        if scope.get("type") != "http" or not request_times.timed(path):
            return await app(scope, receive, send)
        api = path.startswith("/api/")
        t, token = begin()
        status = [0, 0.0]

        async def sending(message):
            if message.get("type") == "http.response.start":
                status[0] = int(message.get("status") or 0)
                status[1] = t.since()
                if api:
                    headers = [h for h in (message.get("headers") or []) if h[0].lower() != b"server-timing"]
                    headers.append((b"server-timing", t.header()))
                    message = {**message, "headers": headers}
            await send(message)

        try:
            return await app(scope, receive, sending)
        finally:
            end(token)
            # Timed to the start of its answer, so a stream that goes on is not a slow reading.
            if status[0] and status[0] != 101:
                query = scope.get("query_string") or b""
                where = path + ("?" + query.decode("latin-1") if query else "")
                request_times.record(str(scope.get("method") or "GET"), where, status[1], t.db_ms,
                                     t.queries, status[0])

    return timed


def lane_waited(ms: float) -> None:
    t = _NOW.get()
    if t is not None:
        t.lane_ms += ms
