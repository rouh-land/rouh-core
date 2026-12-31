"""What a value would remove, counted and said before anything goes (`preview`): rows of Rouh's database, the
nightly copies here, the copies in the bucket and the one program's run logs.

`_one_logs` asks the one program, to count its run logs or, for the sweep, to remove them. The words for
bytes, days, copies and a whole value are here too.

Part of `lean`; callers reach every name they use as `lean.<name>`.
"""
from __future__ import annotations

import logging
import os
import time

from .lean_catalogue import BY_ID, MODE_SAID, UNDO_FLOOR, Item
from .lean_choices import applied_value, choice
from .lean_queries import (
    _bounds, _count, _exact_rows, _looser_or_same, _n, _removes, _rows_estimate, _size, _where, cut_days)
from .lean_shared import _lock, _org, _seen

log = logging.getLogger("rouh.lean")

# --- outside the database: the nightly copies and the run logs ---------------------------------------

def copies_here() -> list[dict] | None:
    """The nightly copies there are, oldest first, with their bytes; None when this Rouh has none of
    its own here (no backups volume: a server's own backups are the server's)."""
    from . import offsite

    root = offsite.backup_dir()
    if not root:
        return None
    daily = os.path.join(root, "daily")
    try:
        names = sorted(n for n in os.listdir(daily) if offsite.NIGHTLY.fullmatch(n))
    except OSError:
        return []
    out = []
    for n in names:
        try:
            out.append({"name": n, "bytes": os.path.getsize(os.path.join(daily, n))})
        except OSError:
            continue
    return out


#: How long an answer of the one program about its run logs is kept, in seconds.
ONE_FRESH = 60.0


def _one_logs(days: float, *, dry: bool) -> dict | None:
    """The one program's answer about the logs of runs ended more than `days` ago (`one/runs.py`
    `trim_logs`), or None when it does not answer. A count is kept a minute; a removal never is."""
    key = ("one_logs", float(days))
    if dry:
        now = time.monotonic()
        with _lock:
            got = _seen.get(key)
            if got is not None and now - got[0] < ONE_FRESH:
                return got[1]
    import asyncio

    from .one_client import OneClient

    async def ask():
        return await OneClient(timeout=120).ask("run_logs", days=float(days), dry=bool(dry))

    try:
        got = asyncio.run(ask())
    except Exception as exc:  # noqa: BLE001 - not there, not paired, or it said no: cannot be counted
        log.info("lean: the one program did not answer about its run logs: %s", exc)
        return None
    if not dry:
        with _lock:
            for k in [k for k in _seen if k[0] == "one_logs"]:
                _seen.pop(k, None)
    else:
        with _lock:
            _seen[key] = (time.monotonic(), got)
    return got


def offsite_numbers(org_id=None, *, applied: bool = True, override: dict | None = None) -> dict | None:
    """The bucket's daily, weekly and monthly numbers: the confirmed ones (`applied`), or the values chosen
    now, with `override` ({item: copies}) over them. None when one of the three was never confirmed, which
    `rouh/offsite.py` reads as keep as before (the newest KEEP)."""
    org = _org(org_id)
    out = {}
    for tier in ("daily", "weekly", "monthly"):
        item = f"offsite_{tier}"
        got = applied_value(item, org) if applied else choice(item, org)
        if override and item in override:
            got = {"mode": "keep", "days": override[item]}
        if got["mode"] != "keep" or got["days"] is None:
            return None
        out[tier] = int(got["days"])
    return out


def _preview_outside(item: Item, mode_: str, days: int | None, org: str = "") -> dict:
    if item.outside == "offsite":
        from . import offsite

        new = offsite_numbers(org, applied=False, override={item.id: days})
        if new is None:
            new = offsite_numbers(org, applied=False)
        try:
            got = offsite.would_go(new) if new else None
        except Exception:  # noqa: BLE001 - said as cannot be counted; the page still draws
            log.exception("lean: what the bucket's numbers would remove could not be counted")
            got = None
        if got is None:
            return {"rows": 0, "bytes": 0, "exact": False, "unknown": True, "cut_days": None,
                    "said": "The bucket could not be listed just now, so what would go cannot be counted; nothing is removed."}
        n, b = len(got), sum(g["bytes"] for g in got)
        said = ("Nothing would go." if not n else
                f"{n} of the copies in your bucket, about {said_bytes(b)}, would go at the next copy.")
        return {"rows": n, "bytes": b, "exact": True, "said": said, "cut_days": float(days or 0)}
    if item.outside == "copies":
        have = copies_here()
        if have is None:
            return {"rows": 0, "bytes": 0, "exact": True, "cut_days": None,
                    "said": "This Rouh keeps no nightly copies of its own here, so nothing would go."}
        keep = max(1, int(days or 1))
        gone = have[:-keep] if len(have) > keep else []
        n, b = len(gone), sum(g["bytes"] for g in gone)
        said = ("Nothing would go." if not n else
                f"The oldest {n} of the {len(have)} nightly copies, about {said_bytes(b)}, would go at the next night's copy.")
        return {"rows": n, "bytes": b, "exact": True, "said": said, "cut_days": float(keep)}
    cut = cut_days(item, mode_, days)
    if cut is None:
        return {"rows": 0, "bytes": 0, "exact": True, "said": "Nothing would go.", "cut_days": None}
    got = _one_logs(cut, dry=True)
    if got is None:
        return {"rows": 0, "bytes": 0, "exact": False, "unknown": True, "cut_days": cut,
                "said": "The one program did not answer, so what would go cannot be counted; nothing is removed."}
    n, b, jobs = int(got.get("files") or 0), int(got.get("bytes") or 0), int(got.get("runs") or 0)
    said = ("Nothing would go." if not n else
            f"{n:,} log {'file' if n == 1 else 'files'} of {jobs:,} {'job' if jobs == 1 else 'jobs'}, about {said_bytes(b)}, "
            f"of jobs that ended more than {said_days(cut)} ago would go.")
    return {"rows": n, "bytes": b, "exact": True, "said": said, "cut_days": cut}


def preview(item_id: str, mode_: str, days: int | None, org_id=None) -> dict:
    """What a value would remove that the confirmed limit keeps: rows (or copies, or log files), about
    how many bytes, and the words to say it. `unknown` when it cannot be counted now."""
    item = BY_ID[item_id]
    org = _org(org_id)
    applied = applied_value(item_id, org)
    nothing = {"rows": 0, "bytes": 0, "exact": True, "said": "Nothing would go.", "cut_days": None}
    if not _removes(item) or _bounds(item, mode_, days) is None and not item.copies:
        return nothing
    if _looser_or_same(item, mode_, days, applied["mode"], applied["days"]):
        return {**nothing, "said": "Nothing more would go.", "cut_days": cut_days(item, mode_, days)}
    if item.outside:
        return _preview_outside(item, mode_, days, org)
    cutoff, newest = _bounds(item, mode_, days)
    rows, nbytes, exact = 0, 0, True
    for part in item.parts:
        where, params = _where(part, org, cutoff, applied["done_before"])
        n, sure = _count(part, where, params, newest)
        exact = exact and sure
        rows += n
        total = _rows_estimate(part.table)
        if n and total <= n:
            total = _exact_rows(part.table)  # a table never analysed has no estimate yet
        size = _size(part.table)
        if n and size:
            nbytes += int(size * min(1.0, n / max(total, n)))
    cut = cut_days(item, mode_, days)
    if rows == 0:
        said = "Nothing would go."
    else:
        which = (f"beyond the newest {newest} of each" if mode_ == "versions" else f"everything older than {said_days(cut)}"
                 + (f" beyond the newest {UNDO_FLOOR} of each" if all(p.floor for p in item.parts) else ""))
        said = (f"{'About ' if not exact else ''}{rows:,} {'row' if rows == 1 else 'rows'}, about {said_bytes(nbytes)}, "
                f"{which}" + (" (blanked, the rows kept)" if all(p.blank for p in item.parts) else "") + " would go.")
    return {"rows": rows, "bytes": nbytes, "exact": exact, "said": said, "cut_days": cut}


def said_bytes(n: float) -> str:
    n = float(n or 0)
    if n >= 1e9:
        return f"{n / 1e9:.1f} GB"
    if n >= 1e6:
        return f"{n / 1e6:.0f} MB"
    if n >= 1e3:
        return f"{n / 1e3:.0f} KB"
    return f"{int(n)} bytes"


def said_days(d: float) -> str:
    d = int(round(d))
    return "1 day" if d == 1 else f"{d} days"


def _copies_said(item: Item, n: int | None) -> str:
    """"3 copies", "1 copy", or for the bucket's copies "14 daily copies", "no monthly copies"."""
    n = _n(n)
    kind = {"offsite_daily": "daily ", "offsite_weekly": "weekly ", "offsite_monthly": "monthly "}.get(item.id, "")
    if n == 0:
        return f"no {kind}copies"
    return f"{n} {kind}{'copy' if n == 1 else 'copies'}"


def _value_said(item: Item, mode_: str, days: int | None) -> str:
    if mode_ == "keep":
        if item.copies:
            return f"Keep {_copies_said(item, days)}"
        return f"Keep {said_days(days or 0)}"
    if mode_ == "versions":
        return f"Keep the newest {days} of each"
    return MODE_SAID.get(mode_, mode_)
