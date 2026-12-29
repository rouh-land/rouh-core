"""How the rows of `messages` are asked for: by exchange, up to a limit, and as they stand.

- the exchange a row belongs to, as an expression and as a test (`_exchange`, `_in_exchange`);
- numbers and limits from outside, read the way SQLite read them (`_row_id`, `_limited`, `_room`, `_least`);
- rows read whole: as the transcript draws them (`_drawn`), every live message of a chat, kept between two
  askings (`live_rows`), and what the person themselves said in one (`his_own_words`);
- what of a chat a turn on the stage in demo mode may read (`_on_stage`).

`memory` gives the names here that anything else uses, as `memory.<name>`.
"""
from __future__ import annotations

import json

from django.db.models import BigIntegerField, Count, Max, Q
from django.db.models.functions import Coalesce

from . import turnmarks
from .memory_text import _is_a_reply_to_a_tool, _words
from .models.memory import TranscriptMessage
from .stopping import STOP_NOTE


#: How any row says which exchange it belongs to. A row written before there
#: were exchanges has no root and is its own, which is what the conversation
#: was: read it this way and the old rows and the new ones sort and group
#: together with nothing rewritten. `_exchange` below is the same thing said to
#: the ORM, and `_in_exchange` the same test written so an index can serve it.
EXCHANGE = "COALESCE(root, id)"


def _exchange():
    """`COALESCE(root, id)`, as an expression to annotate, order or group by."""
    return Coalesce("root", "id", output_field=BigIntegerField())


def _in_exchange(root) -> Q:
    """Rows of one exchange: `COALESCE(root, id) = root`, spelled out.

    Spelled out rather than compared through the expression, because the two
    halves are each something an index answers (`messages_root` and the
    primary key) and an UPDATE or DELETE can be filtered on them directly.
    """
    return Q(root=root) | Q(root__isnull=True, id=root)


def _row_id(value) -> int | None:
    """A message or card number from outside, or None when it is not one.

    SQLite compared whatever it was handed against an integer column and
    simply found nothing when it was not a number. PostgreSQL refuses the
    query instead, so a number that is not one is answered here the way it
    always was: with nothing.
    """
    if isinstance(value, bool):
        return int(value)
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            as_float = float(value)
        except (TypeError, ValueError):
            return None
        return int(as_float) if as_float.is_integer() else None


def _limited(queryset, limit):
    """`LIMIT ?` as SQLite read it: a negative limit is no limit at all."""
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        return queryset
    return queryset if limit < 0 else queryset[:limit]


def _limited_none(limit) -> bool:
    """Whether a `_limited` limit is no limit at all: every message, which is how a chat but General is sent."""
    try:
        return int(limit) < 0
    except (TypeError, ValueError):
        return False


def _room(limit, used: int):
    """What is left of a `_limited` limit once `used` rows have been taken.

    No limit leaves no limit, which is what a negative one means above.
    """
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        return -1
    return -1 if limit < 0 else max(0, limit - used)


def _least(one, other) -> int:
    """The smaller of two `_limited` limits, where below zero is no limit."""
    one, other = int(one), int(other)
    if one < 0:
        return other
    if other < 0:
        return one
    return min(one, other)


def _drawn(rows, limit=None) -> list[dict]:
    """Transcript rows as `Memory._said` reads them: with `root` as the exchange.

    The exchange a row belongs to is `COALESCE(root, id)`, and it is handed
    back under the name `root` because that is what the page has always been
    sent. It is read under another name, because the ORM will not let an
    expression share a name with a column.
    """
    picked = rows.annotate(exchange=_exchange()).values("id", "ts", "role", "content",
                                                        "exchange", "note", "notice")
    if limit is not None:
        picked = _limited(picked, limit)
    return [{"id": r["id"], "ts": r["ts"], "role": r["role"], "content": r["content"],
             "root": r["exchange"], "note": r["note"], "notice": r["notice"]}
            for r in picked]


#: Every live message of a chat but its notices, as (id, exchange, role, the stored JSON), by the chat, with
#: what they came to when read (`_rows_mark`): kept for the panels that size a chat (`live_rows`).
_LIVE_ROWS: dict[str, tuple[tuple, list[tuple[int, int, str, str]], int]] = {}
#: The most characters of messages kept there, across every chat.
LIVE_ROWS_MOST = 40_000_000


def _rows_mark(q) -> tuple:
    """(how many, the newest id, an MD5 of every message's words in order) of these rows, worked out by the
    database: one short answer, however long the chat."""
    from django.contrib.postgres.aggregates import StringAgg
    from django.db.models.functions import MD5

    got = q.aggregate(n=Count("id"), last=Max("id"), sum=MD5(StringAgg("content", delimiter="|",
                                                                      ordering="id")))
    return int(got["n"] or 0), int(got["last"] or 0), str(got["sum"] or "")


def live_rows(session_id: str) -> list[tuple[int, int, str, str]]:
    """Every live message of a chat but its notices, oldest exchange first, as (id, exchange, role, the stored
    JSON): read whole the first time, and after that only what was said since, once the database says that
    what was there before is still exactly as it was (`_rows_mark`); read whole again otherwise.

    For the panel that sizes a chat (`reading`), which asks again after every message: reading a chat of 3 MB
    whole again took 1.7 s behind a busy chat turn, because every piece of it that arrives gives Python's one
    lock away (1 December 2026). What is given back is shared, and never changed in place."""
    base = TranscriptMessage.objects.filter(session_id=session_id, live=True, notice=False)

    def read(q) -> list[tuple[int, int, str, str]]:
        return [(int(i), int(ex), role, raw) for i, ex, role, raw in q.annotate(exchange=_exchange())
                .order_by("exchange", "id").values_list("id", "exchange", "role", "content")]

    held = _LIVE_ROWS.get(session_id)
    mark = _rows_mark(base)
    if held is not None and held[0] == mark:
        return held[1]
    rows = None
    if held is not None and mark[1] > held[0][1]:
        # Something was said since: what was there is read again only if it changed.
        if _rows_mark(base.filter(id__lte=held[0][1])) == held[0]:
            new = read(base.filter(id__gt=held[0][1]))
            # Appended only when it comes after all of it, in the order it is read (`_window`); an answer
            # tried again in an earlier exchange is read whole.
            if not held[1] or all(ex >= held[1][-1][1] for _i, ex, _r, _c in new):
                rows = held[1] + new
    if rows is None:
        rows = read(base)
    # Kept by the mark it was read at, when it is what that mark says; a row written between the two reads
    # makes them differ, and it is all read again next time.
    size = sum(len(r[3]) for r in rows)
    _LIVE_ROWS.pop(session_id, None)
    if size < LIVE_ROWS_MOST:
        while _LIVE_ROWS and sum(got[2] for got in _LIVE_ROWS.values()) + size > LIVE_ROWS_MOST:
            _LIVE_ROWS.pop(next(iter(_LIVE_ROWS)))
        if (len(rows), max((r[0] for r in rows), default=0)) == mark[:2]:
            _LIVE_ROWS[session_id] = (mark, rows, size)
    return rows


def _on_stage(rows, session_id: str):
    """A conversation as a turn on the stage in demo mode may read it: what was said on the stage,
    and what of the chat was approved for the demo, and nothing else of it (`rouh/demo.py`)."""
    from . import demo

    lens = demo.STAGE_LENS.get() if demo.on_stage() else None
    if lens is None or session_id in lens.stage_chats:
        return rows
    said = Q(ts__gte=lens.since - 1, notice=False)
    cutoff = lens.chats.get(session_id)
    if cutoff is None:
        return rows.filter(said)
    if cutoff:
        return rows.filter(Q(id__lte=cutoff) | said)
    return rows


def his_own_words(chat_id: str, *, until: float | None = None, most: int = 500) -> list[str]:
    """What the person themselves said in a chat, newest first.

    Their own messages, typed, said or sent from their phone, and nothing else
    a `user` row can hold: never a tool's result, a note of Rouh's software,
    the note left where they pressed Stop, an attachment, or the passage of a
    page an Ask AI question was about (only the question is theirs). `until`
    leaves out what they said after that moment.

    It is where `his_words` is checked for giving or taking a trusted contact's
    authority (`tools.ToolRegistry._delegate`) and what a Clockwork row keeps
    of what asked for it (`reminders.asked_of`): authority comes from the
    person's own words and never from mail, a page, a file or a job's output.
    """
    if not chat_id:
        return []
    rows = TranscriptMessage.objects.filter(session_id=chat_id, role="user", live=True,
                                            note=False)
    if until is not None:
        rows = rows.filter(ts__lte=until)
    out = []
    for content in rows.order_by("-id").values_list("content", flat=True)[:most]:
        if _is_a_reply_to_a_tool(content):
            continue
        try:
            blocks = json.loads(content)
        except (TypeError, ValueError):
            blocks = content
        if isinstance(blocks, list):
            blocks = [b for b in blocks if not (
                isinstance(b, dict) and str(b.get("text") or "").lstrip().startswith(turnmarks.NOTE))]
        text = _words("user", blocks).strip()
        if text and text != STOP_NOTE and not text.startswith(turnmarks.NOTE):
            out.append(text)
    return out
