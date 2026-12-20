"""A reading that is costly and rarely changes, kept until a table under it is written to.

Petar, 20 December 2026: every page loads in under a second. Some readings are the same on every
visit and cost a third of a second each: who the owner's delegates decide for works out every
task's access for each of them (`delegation.deciders`), and sat under the Decisions page, Goals and
the list of chats that every screen reads. They change only when one of a few tables is written
to, so they are kept, and read again as soon as one is.

Whether a table was written to is PostgreSQL's own count of the rows put in, changed and taken out
of it (`pg_stat_user_tables`), read for all of a reading's tables in one small query (about a
millisecond), so a write from any process, a job's or another worker's, is seen. PostgreSQL adds a
write to that count within about a second of its transaction ending; and nothing is kept longer
than `MOST_AGE` whatever the count says, for a write the count could miss (a TRUNCATE).
"""
from __future__ import annotations

import threading
import time
from typing import Callable

#: The longest anything is kept, in seconds.
MOST_AGE = 60.0
#: The most readings kept at once; the oldest goes first.
KEEP = 200

_LOCK = threading.Lock()
_KEPT: dict = {}


def writes(tables: tuple[str, ...]) -> tuple:
    """How many rows have been written to each table, as PostgreSQL counts them."""
    from django.db import connection

    with connection.cursor() as cur:
        # Rouh's own tables, in its public schema: Synapse has tables of the same names (its `link`
        # is written to all the time) that have nothing to do with these.
        cur.execute("SELECT relname, n_tup_ins + n_tup_upd + n_tup_del "
                    "FROM pg_stat_user_tables WHERE schemaname = 'public' AND relname = ANY(%s) "
                    "ORDER BY relname", [list(tables)])
        return tuple(cur.fetchall())


def tables_of(*models) -> tuple[str, ...]:
    return tuple(sorted({m._meta.db_table for m in models}))


def kept(key, tables: tuple[str, ...], make: Callable, most_age: float = MOST_AGE):
    """`make()`, or what it gave for `key` before when none of `tables` was written to since and it
    is under `most_age` seconds old. What it gives is shared, so it is never changed in place."""
    try:
        mark = writes(tables)
    except Exception:  # noqa: BLE001 - without the count nothing is kept: read it as it is
        return make()
    now = time.monotonic()
    with _LOCK:
        got = _KEPT.get(key)
    if got is not None and got[0] == mark and now - got[1] < most_age:
        return got[2]
    value = make()
    with _LOCK:
        _KEPT.pop(key, None)
        _KEPT[key] = (mark, now, value)
        while len(_KEPT) > KEEP:
            _KEPT.pop(next(iter(_KEPT)))
    return value


def forget(key=None) -> None:
    """Drop one kept reading, or all of them."""
    with _LOCK:
        if key is None:
            _KEPT.clear()
        else:
            _KEPT.pop(key, None)
