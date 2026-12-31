"""The sweep: the old rows beyond each record's confirmed limit removed or blanked, a batch at a time, and
what went written into What Rouh did.

This is the one part of `lean` that deletes. It reads only the confirmed limit (`applied_value`), never
the value chosen, and picks its rows with `lean_queries`, as the page's count does.

Part of `lean`; callers reach every name they use as `lean.<name>`.
"""
from __future__ import annotations

import logging
import os
import time

from .lean_catalogue import BY_ID, ITEMS, UNDO_FLOOR, Part
from .lean_choices import applied_value
from .lean_counts import _one_logs, _value_said, said_bytes, said_days
from .lean_presets import preset
from .lean_queries import (
    _bounds, _exact_rows, _install_org, _picked, _removes, _rows_estimate, _size, _sql, _where, cut_days)
from .lean_settings import settle
from .lean_shared import _m, _now, _org

log = logging.getLogger("rouh.lean")

#: How often the sweep runs, in seconds.
SWEEP_EVERY = 23 * 3600
#: How many rows one statement of the sweep deletes, so no statement holds a table for long.
BATCH = 5000

#: How many searches one transaction of the sweep removes with what is theirs.
CHILD_BATCH = 500

# --- the sweep -----------------------------------------------------------------------------------------

def _unlink_kept(paths) -> None:
    """The copies on disk of removed file versions, only inside the file store's version folder."""
    from . import filestore

    try:
        inside = os.path.realpath(os.path.join(filestore.root(), filestore.VERSIONS)) + os.sep
    except Exception:  # noqa: BLE001 - no file store here: nothing of it to remove
        return
    for p in paths:
        if not p:
            continue
        real = os.path.realpath(p)
        if not real.startswith(inside):
            log.warning("lean: a removed file version named %s, outside the version folder; left alone", p)
            continue
        try:
            os.unlink(real)
        except FileNotFoundError:
            pass
        except OSError:
            log.exception("lean: the kept copy %s could not be removed", p)


def _sweep_part(part: Part, org: str, cutoff: float | None, since: float, stop_at: float,
                newest: int = UNDO_FLOOR, children: dict | None = None) -> int:
    """One part's old rows removed (or blanked), a batch at a time. The rows touched; the rows removed
    with them from other tables are added to `children`, by table."""
    where, params = _where(part, org, cutoff, since)
    if where == "FALSE":
        return 0
    touched = 0
    if part.blank:
        last = None
        while _now() < stop_at:
            more = f" AND {part.pk} > %s" if last is not None else ""
            got = _sql(f"SELECT {part.pk} FROM {part.table} WHERE {where}{more} ORDER BY {part.pk} LIMIT {BATCH}",
                       params + ([last] if last is not None else []))
            keys = [r[0] for r in got]
            if not keys:
                break
            _sql(f"UPDATE {part.table} SET {part.blank} WHERE {part.pk} = ANY(%s)", (keys,))
            touched += len(keys)
            last = keys[-1]
            time.sleep(0.05)
        return touched
    pick = _picked(part, where, newest)
    if part.children:
        from django.db import transaction

        while _now() < stop_at:
            with transaction.atomic():
                keys = [r[0] for r in _sql(f"{pick} LIMIT {CHILD_BATCH}", params)]
                if not keys:
                    break
                for table, statement in part.children:
                    got = _sql(f"WITH gone AS ({statement} RETURNING 1) SELECT count(*) FROM gone", {"keys": keys})
                    if children is not None:
                        children[table] = children.get(table, 0) + (int(got[0][0] or 0) if got else 0)
                _sql(f"DELETE FROM {part.table} WHERE {part.pk} = ANY(%s)", (keys,))
            touched += len(keys)
            if len(keys) < CHILD_BATCH:
                break
            time.sleep(0.05)
        return touched
    back = part.unlink or "1"
    while _now() < stop_at:
        got = _sql(f"WITH gone AS (DELETE FROM {part.table} WHERE ({part.pk}) IN ({pick} LIMIT {BATCH}) "
                   f"RETURNING {back} AS back) SELECT back FROM gone", params)
        n = len(got)
        if part.unlink:
            _unlink_kept(r[0] for r in got)
        touched += n
        if n < BATCH:
            break
        time.sleep(0.05)
    return touched


def _orphan_pieces(stop_at: float) -> int:
    """Pieces of model calls no row names any more (their rows' words were removed)."""
    touched = 0
    _sql("CREATE TEMP TABLE IF NOT EXISTS lean_keep_pieces (h text PRIMARY KEY)")
    try:
        _sql("TRUNCATE lean_keep_pieces")
        _sql("INSERT INTO lean_keep_pieces SELECT DISTINCT h FROM ("
             "SELECT system_piece AS h FROM llm_requests WHERE system_piece <> '' UNION ALL "
             "SELECT tools_piece FROM llm_requests WHERE tools_piece <> '' UNION ALL "
             "SELECT jsonb_array_elements_text(message_pieces) FROM llm_requests "
             "WHERE jsonb_typeof(message_pieces) = 'array') k ON CONFLICT DO NOTHING")
        while _now() < stop_at:
            got = _sql("WITH gone AS (DELETE FROM llm_pieces WHERE hash IN (SELECT p.hash FROM llm_pieces p "
                       "WHERE NOT EXISTS (SELECT 1 FROM lean_keep_pieces k WHERE k.h = p.hash) "
                       f"AND p.created_at < %s LIMIT {BATCH}) RETURNING 1) SELECT count(*) FROM gone",
                       (_now() - 3600,))
            n = int(got[0][0] or 0) if got else 0
            touched += n
            if n < BATCH:
                break
            time.sleep(0.05)
    finally:
        _sql("DROP TABLE IF EXISTS lean_keep_pieces")
    return touched


def _orphan_makeups(stop_at: float) -> int:
    """What a removed model call was made of (`llm_call_makeup`), kept only for its call's page."""
    touched = 0
    while _now() < stop_at:
        got = _sql("WITH gone AS (DELETE FROM llm_call_makeup WHERE request_id IN (SELECT m.request_id FROM "
                   "llm_call_makeup m WHERE NOT EXISTS (SELECT 1 FROM llm_requests r WHERE r.id = m.request_id) "
                   f"LIMIT {BATCH}) RETURNING 1) SELECT count(*) FROM gone")
        n = int(got[0][0] or 0) if got else 0
        touched += n
        if n < BATCH:
            break
    return touched


def _share(table: str, rows: int) -> int:
    """About how many bytes `rows` rows of `table` hold, from its size and its row count."""
    if not rows:
        return 0
    total = _rows_estimate(table)
    if total < rows:
        total = _exact_rows(table)
    return int(_size(table) * min(1.0, rows / max(total, rows, 1)))


def sweep_item(item_id: str, org_id=None, *, budget: float = 1800.0) -> dict:
    """One record's rows removed beyond its confirmed limit. Never beyond it, never raises. The nightly
    copies are the protected core's copy part's to remove, at its next copy; the run logs are the one
    program's, asked here."""
    item = BY_ID[item_id]
    org = _org(org_id)
    app = applied_value(item_id, org)
    if item.outside == "offsite":
        # The bucket's copies are kept by the three numbers together, at each copy and when a lowering is
        # confirmed here (`rouh/offsite.py`, `prune_now`).
        from . import offsite

        if org != _install_org():
            return {"item": item_id, "touched": 0}
        gone = offsite.prune_now()
        return {"item": item_id, "touched": 0, "copies_gone": len(gone)}
    if not _removes(item) or item.copies:
        return {"item": item_id, "touched": 0}
    if item.outside == "run_logs":
        cut = cut_days(item, app["mode"], app["days"])
        if cut is None or org != _install_org():
            return {"item": item_id, "touched": 0}
        got = _one_logs(cut, dry=False)
        touched = int((got or {}).get("files") or 0)
        if touched:
            log.info("lean: %s removed %s run log files of jobs ended more than %s ago", org, touched, said_days(cut))
        return {"item": item_id, "touched": touched}
    bounds = _bounds(item, app["mode"], app["days"])
    if bounds is None:
        return {"item": item_id, "touched": 0}
    cutoff, newest = bounds
    stop_at = _now() + budget
    touched = 0
    freed = 0
    try:
        for part in item.parts:
            also: dict[str, int] = {}
            n = _sweep_part(part, org, cutoff, app["done_before"], stop_at, newest, also)
            touched += n
            freed += _share(part.table, n) + sum(_share(t, k) for t, k in also.items())
        if item_id in ("model_words", "model_costs") and touched:
            # A removed (or emptied) call's pieces of what was asked, kept once, go when no call names them.
            n = _orphan_pieces(stop_at)
            freed += _share("llm_pieces", n)
            if item_id == "model_costs":
                _orphan_makeups(stop_at)
        if _now() < stop_at and cutoff is not None and any(p.blank for p in item.parts):
            # A day's margin, so a row still running at this sweep is looked at again by the next.
            _m().LeanApplied.objects.filter(org_id=org, item=item_id).update(done_before=cutoff - 86400)
    except Exception:  # noqa: BLE001 - tried again on the next sweep
        log.exception("lean: the sweep of %s failed", item_id)
    if touched:
        log.info("lean: %s removed %s old rows of %s (%s)", org, touched, item_id,
                 _value_said(item, app["mode"], app["days"]))
    return {"item": item_id, "touched": touched, "bytes": freed,
            "days": cut_days(item, app["mode"], app["days"]), "blanked": all(p.blank for p in item.parts)}


#: A record that empties rows, and the record that removes the same rows whole.
WHOLE_OF = {"model_words": "model_costs", "synapse_working": "synapse_searches"}


def _owner_of(org: str):
    """Whose What Rouh did a sweep of this organisation is written into: its first administrator."""
    from types import SimpleNamespace

    from .models import User

    user = User.objects.filter(is_active=True, is_org_admin=True, org_id=org).order_by("id").first()
    return SimpleNamespace(user_id=str(user.pk), org_id=org) if user is not None else None


#: What a sweep removed, said in plain words for What Rouh did: (one, many), with {n} for the count.
PLAIN = {
    "model_costs": ("{n} old AI request", "{n} old AI requests"),
    "model_words": ("the words of {n} old AI request", "the words of {n} old AI requests"),
    "synapse_searches": ("{n} old memory search", "{n} old memory searches"),
    "synapse_working": ("the working notes of {n} old memory search", "the working notes of {n} old memory searches"),
    "synapse_steps": ("{n} step note of old memory searches", "{n} step notes of old memory searches"),
    "run_logs": ("{n} old job log file", "{n} old job log files"),
}


def _plain_gone(d: dict) -> str:
    n = int(d["touched"])
    one, many = PLAIN.get(d["item"], ("{n} old entry of {name}", "{n} old entries of {name}"))
    return (one if n == 1 else many).format(n=f"{n:,}", name=BY_ID[d["item"]].name.lower())


def record_swept(org: str, done: list[dict], *, by: str = "nightly") -> int:
    """What a sweep removed, as one row of What Rouh did (`unrestricted.record`): about how much, then each
    record with its rows and its limit. Nothing when nothing went. Never raises; the row's id, or 0."""
    done = [d for d in done or [] if d.get("touched")]
    if not done:
        return 0
    try:
        from . import unrestricted

        who = _owner_of(org)
        if who is None:
            return 0
        # A record whose rows a later one of the same sweep removed whole is said, and counted, once.
        whole = {d["item"]: d.get("days") for d in done}

        def covered(d) -> bool:
            other = WHOLE_OF.get(d["item"])
            return bool(other in whole and d.get("days") and (whole[other] or 0) <= d["days"])

        lines = [_plain_gone(d) for d in done if not covered(d)]
        freed = sum(int(d.get("bytes") or 0) for d in done if not covered(d))
        ages = {d.get("days") for d in done}
        older = f", older than {said_days(ages.pop())}" if len(ages) == 1 and None not in ages else ""
        head = (f"Cleared about {said_bytes(freed)} of Rouh's own old records" if freed
                else "Cleared Rouh's own old records") + older
        return unrestricted.record(
            who, via=by, where="What Rouh keeps and runs", title=head, tool="lean_sweep",
            args={"items": [d["item"] for d in done]}, what=head,
            why="Your memory, contacts and files were not touched: these are Rouh's own notes of its work, so the "
                "daily clean-up does not ask first. Removed: " + "; ".join(lines) + ". How long each is kept is "
                "set on What Rouh keeps and runs.",
            result="\n".join(lines))
    except Exception:  # noqa: BLE001 - the sweep itself went; only its line is missing
        log.exception("lean: what the sweep removed could not be written into What Rouh did")
        return 0


def sweep(org_id=None, *, force: bool = False) -> dict:
    """The daily sweep: limits settled, then every record's rows beyond its confirmed limit removed.
    Runs at most once in SWEEP_EVERY unless forced."""
    org = _org(org_id)
    M = _m()
    if preset(org) is None:
        return {"skipped": "the preset cannot be told yet"}
    state = M.LeanState.objects.filter(org_id=org).first()
    if state is None:
        return {"skipped": "no preset"}
    if not force and _now() - float(state.swept_at or 0) < SWEEP_EVERY:
        return {"skipped": "swept already"}
    M.LeanState.objects.filter(org_id=org).update(swept_at=_now())
    settled = settle(org)
    done = [sweep_item(i.id, org) for i in ITEMS if _removes(i)]
    swept = [d for d in done if d["touched"]]
    record_swept(org, swept)
    return {"settled": settled, "swept": swept}


def orgs() -> list[str]:
    """Every organisation with a preset row, and the install's own."""
    out = {_install_org()}
    out.update(_m().LeanState.objects.values_list("org_id", flat=True))
    return sorted(out)
