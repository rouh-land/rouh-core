"""How long every reading of Rouh took, kept, so slow pages are found from what really happened.

Petar, 20 December 2026: "You should have logs with time for loading, no? ... hopefully there are logs
for time logging?" There were not. `rouh/reqtiming.py` said on each answer where its time went
(`Server-Timing`) and forgot it, and the page said a reading only once it took 8 seconds
(`request_slow`). So two records are kept now, and `slowest` reads them together:

- **The server's side, here.** Every request Rouh answers (its readings under ``/api/``, the
  workspace's pages under ``/workspace/``, the page itself), but not its files (``/static/``, ``/a/``)
  or the health page, is added to one row per hour per code path in ``analytics.request_hourly``:
  how many, the total and the slowest time, how many took under 100 ms, 300 ms, 1 s, 3 s and longer,
  the time in the database and the number of queries. The code path is the address with the thing
  it names taken out (`slow_reads.endpoint_of`: ``/api/transcript?chat={chat}``), so every chat is
  one row and a slow one shows up as a slow path, not as one of thousands.
- **The browser's side**, `ui.ready` in the event log (`rouh/static/track.js`): from the press that
  opened something to the moment the last reading it started had come back, with what was opened,
  how many readings, and the slowest of them. That is the time the person waited.

The numbers are added up in memory and written once a minute by one thread, so timing a request
costs a dictionary update and never a query. They are Rouh's own code paths and times, never what
was asked for or answered: no id, no words, no person. So they are the installation's, like the
size of its tables, and carry no ``org_id``.

``python manage.py slow_pages`` says the slowest, and so does Rouh's ``core_command`` ``slow_pages``
for a job.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from datetime import datetime, timedelta, timezone

log = logging.getLogger("rouh.request_times")

#: The bucket edges, in ms: a count is kept of the requests under each, and of those over the last.
EDGES = (100, 300, 1000, 3000)

#: How often the sums go to the database, in seconds.
FLUSH_EVERY = 60.0

#: The most code paths kept in one hour; past it, a new one is counted as ``(other)``.
MOST_PATHS = 600

#: Addresses that are files or checks, not readings anybody waits on as a page.
SKIP = ("/static/", "/a/", "/sw.js", "/favicon.ico", "/healthz", "/.well-known/", "/api/events",
        "/api/build-quick/")

#: A part of an address that names one thing rather than a kind of reading.
_THING = re.compile(r"^(?:\d+|[0-9a-f]{8,}(?:-[0-9a-f]+)*|chat-[0-9a-z]+|[^/]*\d[^/]*[-.][^/]*|.{33,})$", re.I)


def key_of(method: str, path: str) -> str:
    """The code path a request went down: ``GET /api/transcript?chat={chat}``, never what it was for."""
    from .slow_reads import endpoint_of

    raw = str(path or "/")
    if raw.startswith("/workspace/"):
        bare = raw.split("?", 1)[0]
        ext = bare.rsplit(".", 1)[-1].lower() if "." in bare.rsplit("/", 1)[-1] else ""
        return f"{method} /workspace/{{file}}" + (f".{ext}" if ext and len(ext) <= 5 else "")
    if not raw.startswith("/api/"):
        head = raw.split("?", 1)[0].strip("/").split("/", 1)[0]
        return f"{method} page /{head}" if head else f"{method} page /"
    try:
        shaped = endpoint_of(raw)
    except Exception:  # noqa: BLE001 - an address it cannot read is still a reading
        shaped = raw.split("?", 1)[0]
    bare, _, query = shaped.partition("?")
    parts = [p if p.startswith("{") or not _THING.match(p) else "{x}" for p in bare.split("/")]
    shaped = "/".join(parts[:6]) + ("/…" if len(parts) > 6 else "") + (f"?{query}" if query else "")
    return f"{method} {shaped}"[:200]


class _Sums:
    """The sums of the current hour, added to by every request and written by one thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rows: dict[tuple[str, str], list] = {}
        self._thread: threading.Thread | None = None
        self._said_at = 0.0
        self.written = 0
        self.last_error = ""

    def add(self, key: str, ms: float, db_ms: float, queries: int, failed: bool) -> None:
        hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()
        with self._lock:
            row = self._rows.get((hour, key))
            if row is None:
                if sum(1 for h, _ in self._rows if h == hour) >= MOST_PATHS:
                    key = key.split(" ", 1)[0] + " (other)"
                    row = self._rows.get((hour, key))
                if row is None:
                    # n, ms_sum, ms_max, db_ms_sum, queries_sum, failed, buckets...
                    row = self._rows[(hour, key)] = [0, 0.0, 0.0, 0.0, 0, 0] + [0] * (len(EDGES) + 1)
            row[0] += 1
            row[1] += ms
            row[2] = max(row[2], ms)
            row[3] += db_ms
            row[4] += queries
            row[5] += 1 if failed else 0
            for i, edge in enumerate(EDGES):
                if ms < edge:
                    row[6 + i] += 1
                    break
            else:
                row[6 + len(EDGES)] += 1
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="rouh-request-times", daemon=True)
                self._thread.start()

    def take(self) -> dict:
        with self._lock:
            rows, self._rows = self._rows, {}
        return rows

    def _run(self) -> None:
        while True:
            time.sleep(FLUSH_EVERY)
            self.flush()

    def flush(self) -> None:
        rows = self.take()
        if not rows:
            return
        try:
            _write(rows)
            self.written += len(rows)
        except Exception as exc:  # noqa: BLE001 - never anybody's problem but the log's
            self.last_error = f"{type(exc).__name__}: {str(exc)[:200]}"
            if time.monotonic() - self._said_at > 600:
                self._said_at = time.monotonic()
                log.warning("%d request times could not be written: %s", len(rows), self.last_error)
            try:
                from django.db import connection

                connection.close()
            except Exception:  # noqa: BLE001
                pass


SUMS = _Sums()

_COLUMNS = ("hour", "path", "n", "ms_sum", "ms_max", "db_ms_sum", "queries_sum", "failed",
            "under_100", "under_300", "under_1000", "under_3000", "over_3000")


def _write(rows: dict) -> None:
    from django.db import connection

    cells = "(" + ",".join(["%s"] * len(_COLUMNS)) + ")"
    adds = ", ".join(f"{c} = analytics.request_hourly.{c} + EXCLUDED.{c}"
                     for c in _COLUMNS[2:] if c != "ms_max")
    sql = (f"INSERT INTO analytics.request_hourly ({','.join(_COLUMNS)}) VALUES "
           + ",".join([cells] * len(rows))
           + f" ON CONFLICT (hour, path) DO UPDATE SET {adds}, "
             "ms_max = GREATEST(analytics.request_hourly.ms_max, EXCLUDED.ms_max)")
    params: list = []
    for (hour, key), r in rows.items():
        params += [hour, key, r[0], round(r[1]), round(r[2]), round(r[3]), r[4], r[5], *r[6:]]
    with connection.cursor() as cur:
        cur.execute(sql, params)


def timed(path: str) -> bool:
    return not any(path.startswith(s) for s in SKIP)


def record(method: str, path: str, ms: float, db_ms: float, queries: int, status: int) -> None:
    """One request answered: added to its hour's row. Never raises, never waits on the database."""
    try:
        SUMS.add(key_of(method, path), ms, db_ms, queries, status >= 500)
    except Exception:  # noqa: BLE001 - timing is never worth a failed request
        pass


# --- reading it back -------------------------------------------------------------------------------

def _p(buckets: list[int], n: int, share: float) -> str:
    """The bucket the given share of requests fell within: "<300 ms", "1-3 s", ">3 s"."""
    if not n:
        return "-"
    need, seen = share * n, 0
    words = ["<100 ms", "<300 ms", "<1 s", "<3 s", ">3 s"]
    for i, b in enumerate(buckets):
        seen += b
        if seen >= need:
            return words[i]
    return words[-1]


def server_slowest(days: float = 7, most: int = 25) -> list[dict]:
    """The code paths that kept people waiting longest, worst first: by the time spent over a second."""
    from django.db import connection

    since = datetime.now(timezone.utc) - timedelta(days=days)
    with connection.cursor() as cur:
        cur.execute(
            "SELECT path, sum(n), sum(ms_sum), max(ms_max), sum(db_ms_sum), sum(queries_sum), sum(failed), "
            "sum(under_100), sum(under_300), sum(under_1000), sum(under_3000), sum(over_3000) "
            "FROM analytics.request_hourly WHERE hour >= %s GROUP BY path "
            "HAVING sum(under_3000) + sum(over_3000) > 0 "
            "ORDER BY sum(over_3000) * 3 + sum(under_3000) DESC, sum(ms_sum) DESC LIMIT %s",
            [since, most])
        found = cur.fetchall()
    out = []
    for path, n, ms, top, db, q, failed, *b in found:
        n = int(n or 0)
        out.append({"path": path, "n": n, "avg_ms": round((ms or 0) / max(n, 1)), "max_ms": int(top or 0),
                    "db_ms": round((db or 0) / max(n, 1)), "queries": round((q or 0) / max(n, 1), 1),
                    "over_1s": int(b[3] or 0) + int(b[4] or 0), "over_3s": int(b[4] or 0),
                    "p90": _p([int(x or 0) for x in b], n, 0.9), "failed": int(failed or 0)})
    return out


def browser_slowest(days: float = 7, most: int = 25) -> list[dict]:
    """What the person opened and waited longest for, from `ui.ready`, worst first."""
    from django.db import connection

    since = datetime.now(timezone.utc) - timedelta(days=days)
    with connection.cursor() as cur:
        cur.execute(
            "SELECT coalesce(nullif(props->>'screen', ''), object_type), count(*), "
            "percentile_cont(0.5) WITHIN GROUP (ORDER BY duration_ms), "
            "percentile_cont(0.9) WITHIN GROUP (ORDER BY duration_ms), max(duration_ms), "
            "count(*) FILTER (WHERE duration_ms >= 1000), "
            "mode() WITHIN GROUP (ORDER BY props->>'slowest') "
            "FROM analytics.event WHERE name = 'ui.ready' AND occurred_at >= %s "
            "GROUP BY 1 HAVING count(*) FILTER (WHERE duration_ms >= 1000) > 0 "
            "ORDER BY count(*) FILTER (WHERE duration_ms >= 1000) DESC LIMIT %s",
            [since, most])
        found = cur.fetchall()
    return [{"screen": s, "opens": int(n), "median_ms": round(m or 0), "p90_ms": round(p or 0),
             "max_ms": int(top or 0), "over_1s": int(over or 0), "slowest_reading": slow or ""}
            for s, n, m, p, top, over, slow in found]


def search_waits(days: float = 7) -> dict | None:
    """How long Search kept the person waiting, from `ui.search`: to the first rows, and to the whole answer."""
    from django.db import connection

    since = datetime.now(timezone.utc) - timedelta(days=days)
    with connection.cursor() as cur:
        cur.execute(
            "SELECT count(*), percentile_cont(0.5) WITHIN GROUP (ORDER BY (props->>'first')::float), "
            "percentile_cont(0.9) WITHIN GROUP (ORDER BY (props->>'first')::float), "
            "percentile_cont(0.5) WITHIN GROUP (ORDER BY duration_ms), "
            "percentile_cont(0.9) WITHIN GROUP (ORDER BY duration_ms) "
            "FROM analytics.event WHERE name = 'ui.search' AND occurred_at >= %s", [since])
        n, *waits = cur.fetchone()
    return dict(zip(("first", "first_p90", "whole", "whole_p90"), (round(w or 0) for w in waits)), n=int(n)) if n else None


def said(days: float = 7, most: int = 20) -> str:
    """Both, as plain text, for a shell or a job."""
    lines = [f"The slowest of the last {days:g} days, from what really happened (rouh/request_times.py).", ""]
    seen = browser_slowest(days, most)
    lines.append("What was opened and waited for, in the browser (ui.ready), by how often it took a second or more:")
    if not seen:
        lines.append("  nothing took a second or more, or nothing has been recorded yet")
    for r in seen:
        lines.append(f"  {r['screen'][:60]:60}  {r['over_1s']:>5} of {r['opens']:<5} over 1 s, median {r['median_ms']} ms, "
                     f"p90 {r['p90_ms']} ms, slowest reading {r['slowest_reading'] or '-'}")
    found = search_waits(days)
    if found:
        lines += ["", f"Search, {found['n']} times: first rows after {found['first']} ms (p90 {found['first_p90']}), "
                      f"the whole answer after {found['whole']} ms (p90 {found['whole_p90']})."]
    lines += ["", "The server's code paths, by how often they took a second or more:"]
    rows = server_slowest(days, most)
    if not rows:
        lines.append("  nothing took a second or more, or nothing has been recorded yet")
    for r in rows:
        lines.append(f"  {r['path'][:70]:70}  {r['over_1s']:>5} of {r['n']:<6} over 1 s ({r['over_3s']} over 3 s), "
                     f"avg {r['avg_ms']} ms, max {r['max_ms']} ms, p90 {r['p90']}, db {r['db_ms']} ms in {r['queries']} queries")
    return "\n".join(lines)
