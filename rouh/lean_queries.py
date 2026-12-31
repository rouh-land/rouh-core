"""Which rows a limit removes: limits compared, turned into an age or a number of versions, and into the
SQL that picks the rows, with the counts and the sizes of the tables.

What the page says would go and what the sweep removes are picked by the same functions (`_bounds`,
`_where`, `_picked`), so the two cannot differ. Nothing here removes anything.

Part of `lean`; callers reach every name they use as `lean.<name>`.
"""
from __future__ import annotations

import logging

from .lean_catalogue import UNDO_FLOOR, Item, Part
from .lean_shared import _now

log = logging.getLogger("rouh.lean")

# --- ordering limits ---------------------------------------------------------------------------------

def _span(mode_: str, days: int | None) -> float:
    """How much a record's value keeps, to compare two: off keeps a day at most, forever everything."""
    if mode_ == "forever" or mode_ == "on":
        return float("inf")
    if mode_ == "keep":
        return float(days or 0)
    return 0.0


def _removes(item: Item) -> bool:
    """Whether a record's value can remove anything: rows of Rouh's database, or what is outside it."""
    return item.kind == "record" and bool(item.parts or item.outside)


def cut_days(item: Item, mode_: str, days: int | None) -> float | None:
    """The age in days beyond which a record's rows go, or None for never (or, for "versions", not by
    age). For the nightly copies, the number of copies kept."""
    if item.copies:
        return float(days if days is not None else 1) if mode_ == "keep" else None
    if not _removes(item) or mode_ == "versions":
        return None
    span = _span(mode_, days)
    if span == float("inf"):
        return None
    if mode_ == "off":
        return 1.0
    return max(1.0, span)


def _looser_or_same(item: Item, new_mode: str, new_days, old_mode: str, old_days) -> bool:
    """Whether `new` never removes anything `old` keeps. Keeping by days and keeping the newest number
    of versions cannot be compared, so between those two it is False and what would go is counted."""
    if new_mode in ("forever", "on"):
        return True
    if old_mode in ("forever", "on"):
        return False
    if item.copies:
        return _n(new_days) >= _n(old_days)
    if new_mode == "versions" or old_mode == "versions":
        return new_mode == old_mode and int(new_days or 0) >= int(old_days or 0)
    new, old = cut_days(item, new_mode, new_days), cut_days(item, old_mode, old_days)
    return new is None or (old is not None and new >= old)


def _n(copies) -> int:
    """A number of copies; none given is one (the nightly copies' floor), and 0 is none of that kind."""
    return int(copies) if copies is not None else 1


# --- sizes and previews ------------------------------------------------------------------------------

def _sql(query: str, params=(), *, timeout_ms: int = 0):
    from django.db import connection

    with connection.cursor() as cur:
        if timeout_ms:
            cur.execute(f"SET LOCAL statement_timeout = {int(timeout_ms)}")
        cur.execute(query, params)
        try:
            return cur.fetchall()
        except Exception:  # noqa: BLE001 - a statement that returns no rows
            return []


def _size(table: str) -> int:
    """A table's bytes on disk with its indexes, and its partitions' for a partitioned one."""
    try:
        got = _sql("SELECT coalesce(pg_total_relation_size(%s::regclass), 0) + coalesce(("
                   "SELECT sum(pg_total_relation_size(inhrelid)) FROM pg_inherits WHERE inhparent = %s::regclass), 0)",
                   (table, table))
        return int(got[0][0] or 0)
    except Exception:  # noqa: BLE001 - a table this Rouh does not have yet
        return 0


def _rows_estimate(table: str) -> int:
    try:
        got = _sql("SELECT coalesce(sum(reltuples), 0) FROM pg_class WHERE oid = %s::regclass "
                   "OR oid IN (SELECT inhrelid FROM pg_inherits WHERE inhparent = %s::regclass)", (table, table))
        return max(0, int(got[0][0] or 0))
    except Exception:  # noqa: BLE001
        return 0


def _install_org() -> str:
    from .modeldefaults import org_now

    return str(org_now())


def _bounds(item: Item, mode_: str, days: int | None) -> tuple[float | None, int] | None:
    """What a value removes, as (rows older than this time or None for any age, beyond the newest this
    many of each); None when it removes nothing."""
    if mode_ == "versions":
        return None, max(UNDO_FLOOR, int(days or UNDO_FLOOR))
    cut = cut_days(item, mode_, days)
    if cut is None:
        return None
    return _now() - cut * 86400, UNDO_FLOOR


def _where(part: Part, org: str, cut: float | None, since: float) -> tuple[str, list]:
    """The rows of `part` this organisation's sweep removes: older than `cut` (any age when None), not
    older than `since` (already swept) when the part blanks columns rather than deleting rows."""
    clauses, params = [], []
    if cut is not None:
        if not part.when:
            return "FALSE", []
        if part.kind == "ts":
            clauses.append(f"{part.when} < to_timestamp(%s)")
            params.append(cut)
            if part.blank and since:
                clauses.append(f"{part.when} >= to_timestamp(%s)")
                params.append(since)
        else:
            clauses.append(f"{part.when} < %s")
            params.append(cut)
            if part.blank and since:
                clauses.append(f"{part.when} >= %s")
                params.append(since)
    elif not part.floor:
        return "FALSE", []
    if part.scope == "org":
        if org == _install_org():
            clauses.append(f"({part.org_col} = %s OR {part.org_col} = '')")
        else:
            clauses.append(f"{part.org_col} = %s")
        params.append(org)
    elif part.scope == "dataset":
        clauses.append("dataset_id IN (SELECT id FROM synapse.dataset WHERE org_id = %s)")
        params.append(org)
    elif part.scope == "file":
        clauses.append("file_id IN (SELECT id FROM file WHERE org_id = %s" +
                       (" OR org_id = ''" if org == _install_org() else "") + ")")
        params.append(org)
    elif part.scope == "install" and org != _install_org():
        return "FALSE", []
    if part.extra:
        clauses.append(part.extra)
    if part.full:
        clauses.append(part.full)
    return " AND ".join(clauses) or "TRUE", params


def _floored(part: Part, where: str, newest: int = UNDO_FLOOR) -> str:
    """The rows of `where` that are past the newest `newest` of each group (Undo's floor at least), as
    a sub-select of their keys."""
    group, order = part.floor
    newest = max(UNDO_FLOOR, int(newest))
    return (f"SELECT {part.pk} FROM (SELECT *, row_number() OVER (PARTITION BY {group} ORDER BY {order} DESC) "
            f"AS lean_rank FROM {part.table}) v WHERE lean_rank > {newest} AND {where}")


def _picked(part: Part, where: str, newest: int) -> str:
    return _floored(part, where, newest) if part.floor else f"SELECT {part.pk} FROM {part.table} WHERE {where}"


def _count(part: Part, where: str, params: list, newest: int = UNDO_FLOOR) -> tuple[int, bool]:
    """How many rows, and whether that is exact (a count that takes too long is the planner's estimate)."""
    inner = _picked(part, where, newest)
    try:
        from django.db import transaction

        with transaction.atomic():
            got = _sql(f"SELECT count(*) FROM ({inner}) c", params, timeout_ms=8000)
        return int(got[0][0] or 0), True
    except Exception:  # noqa: BLE001 - too slow on a big table: the planner's estimate
        try:
            got = _sql(f"EXPLAIN (FORMAT JSON) {inner}", params)
            plan = got[0][0]
            plan = plan[0] if isinstance(plan, list) else plan
            if isinstance(plan, str):
                import json

                plan = json.loads(plan)[0]
            return int(plan["Plan"].get("Plan Rows") or 0), False
        except Exception:  # noqa: BLE001
            log.exception("lean: could not count %s", part.table)
            return 0, False


def _exact_rows(table: str) -> int:
    """A table's rows counted, for the small version tables; the planner's estimate when that is slow."""
    try:
        from django.db import transaction

        with transaction.atomic():
            got = _sql(f"SELECT count(*) FROM {table}", timeout_ms=4000)
        return int(got[0][0] or 0)
    except Exception:  # noqa: BLE001
        return _rows_estimate(table)
