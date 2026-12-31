"""What Anatomy, Meta, What Rouh keeps and runs draws: every item with its value, its options, roughly the
disk each option holds, and what waits for a press.

Part of `lean`; callers reach every name they use as `lean.<name>`.
"""
from __future__ import annotations

import logging
import time

from .lean_catalogue import COPIES, DAYS, ITEMS, MODE_SAID, VERSIONS, Item
from .lean_choices import _lab_jobs, _lab_roles, choice, preset_value, runs
from .lean_counts import (
    _copies_said, _one_logs, _value_said, copies_here, offsite_numbers, said_bytes, said_days)
from .lean_presets import PRESET_ABOUT, PRESET_SAID, offered_presets, preset
from .lean_queries import _bounds, _count, _exact_rows, _install_org, _n, _size, _where, cut_days
from .lean_settings import waiting
from .lean_shared import _MISS, _cached, _lock, _m, _org, _seen

log = logging.getLogger("rouh.lean")

# --- the page ------------------------------------------------------------------------------------------

def _money(item: Item, org: str) -> str:
    """The money line of a job. The nightly feature run's is worked out from its real limit, the
    night's cap and the vault's card with its own caps, or says it cannot spend without a card
    (task 98, gap G4); its run is the install owner's, so it is theirs that is read."""
    if item.id != "nightly_feature":
        return item.money
    try:
        from . import nightly_feature, telegram
        from .tenancy import Tenancy

        owner = telegram.phone_owner(Tenancy())
        if owner is not None and str(owner.org_id) == str(org):
            return nightly_feature.spending_said(owner)
    except Exception:  # noqa: BLE001 - the page still draws, with the plain line
        log.warning("the nightly feature run's money line could not be worked out", exc_info=True)
    return item.money


def _option_list(item: Item, value: dict, base: tuple[str, int | None]) -> list[dict]:
    out = []
    if item.kind == "job":
        for m in item.modes:
            out.append({"mode": m, "days": None, "label": MODE_SAID[m]})
        return out
    if item.copies:
        counts = set(item.counts or COPIES) | ({base[1]} if base[1] is not None else set())
        if value["mode"] == "keep" and value["days"] is not None:
            counts.add(value["days"])
        return [{"mode": "keep", "days": n, "label": f"Keep {_copies_said(item, n)}"} for n in sorted(counts)]
    if "off" in item.modes:
        out.append({"mode": "off", "days": None, "label": "Off"})
    if "keep" in item.modes:
        days = set(DAYS)
        if base[0] == "keep" and base[1]:
            days.add(base[1])
        if value["mode"] == "keep" and value["days"]:
            days.add(value["days"])
        for d in sorted(days):
            out.append({"mode": "keep", "days": d, "label": f"Keep {said_days(d)}"})
    if "versions" in item.modes:
        counts = set(VERSIONS)
        for m, n in ((base[0], base[1]), (value["mode"], value["days"])):
            if m == "versions" and n:
                counts.add(n)
        for n in sorted(counts):
            out.append({"mode": "versions", "days": n, "label": f"Keep the newest {n}"})
    out.append({"mode": "forever", "days": None, "label": "Keep forever"})
    return out


def _kept_bytes(item: Item, org: str, mode_: str, days: int | None) -> int | None:
    """Roughly the bytes a version record would hold at this value, counted on this Rouh's own rows
    (they are small tables); None when it could not be counted."""
    key = ("kept", org, item.id, mode_, days)
    got = _cached(key)
    if got is not _MISS:
        return got
    total = 0
    try:
        bounds = _bounds(item, mode_, days)
        for part in item.parts:
            size = _size(part.table)
            if bounds is None or not size:
                total += size
                continue
            rows = _exact_rows(part.table)
            where, params = _where(part, org, bounds[0], 0)
            n, _ = _count(part, where, params, bounds[1])
            total += int(size * max(0.0, 1 - n / max(rows, n, 1)))
    except Exception:  # noqa: BLE001 - said as not measured
        log.exception("lean: could not size %s", item.id)
        total = None
    with _lock:
        _seen[key] = (time.monotonic() + 55, total)  # kept a minute: a page draws every option
    return total


def _disk_for(item: Item, mode_: str, days: int | None, org: str = "") -> str:
    """Roughly the disk a value holds: measured on this Rouh where it can be, else at the Creator
    Rouh's measured growth."""
    if item.outside == "offsite":
        from . import offsite

        listed = offsite.bucket_listing()
        if not listed:
            return ""
        return f"about {said_bytes(listed[-1]['bytes'] * _n(days))}" if _n(days) else "nothing"
    if item.copies:
        have = copies_here()
        if have is None:
            return ""
        one = (have[-1]["bytes"] if have else 0)
        if one:
            return f"about {said_bytes(one * (days or 0))}"
        return f"about {10.9 * (days or 0):.0f} GB, as on the Creator Rouh" if days else ""
    if item.outside == "run_logs":
        if mode_ == "off":
            return "about a day's worth"
        got = _one_logs(cut_days(item, mode_, days) or 36500, dry=True)
        if got is None:
            return "not measured"
        total = int(got.get("total_bytes") or 0)
        if mode_ == "forever":
            return f"about {said_bytes(total)} now, growing"
        return f"about {said_bytes(max(0, total - int(got.get('bytes') or 0)))}"
    if item.versions:
        got = _kept_bytes(item, org or _install_org(), mode_, days)
        if got is None:
            return "not measured"
        return f"about {said_bytes(got)}" + (", growing" if mode_ == "forever" else "")
    if item.rate is None:
        return "small" if item.id == "model_costs" else "not measured"
    if mode_ == "off":
        return "about a day's worth" if item.off_means else "nothing"
    if mode_ == "forever":
        return f"+{said_bytes(item.rate * 30e9)} a month"
    return f"about {said_bytes(item.rate * (days or 0) * 1e9)}"


def _size_of(item: Item, sizes: dict[str, int]) -> tuple[int | None, str, str]:
    """What a record holds now: (bytes counted in the page's total, the words to say it, or the words
    for a table it shares with a row above)."""
    if item.outside == "offsite":
        from . import offsite

        held = offsite.held_by_tier(offsite_numbers() or offsite_numbers(applied=False))
        if held is None:
            return None, "", ""
        mine = held.get(item.id.split("_", 1)[1]) or []
        if not mine:
            return None, "none in the bucket", ""
        b = sum(h["bytes"] for h in mine)
        return None, f"{said_bytes(b)} in the bucket, {len(mine)} {'copy' if len(mine) == 1 else 'copies'}", ""
    if item.copies:
        have = copies_here()
        if not have:
            return None, "", ""
        b = sum(h["bytes"] for h in have)
        return None, f"{said_bytes(b)} in {len(have)} {'copy' if len(have) == 1 else 'copies'}", ""
    if item.outside == "run_logs":
        got = _one_logs(36500, dry=True)
        if got is None:
            return None, "", ""
        b = int(got.get("total_bytes") or 0)
        return b, said_bytes(b), ""
    tables = tuple(t for t in (item.sized or tuple(dict.fromkeys(p.table for p in item.parts))) if t != "-")
    if not tables:
        return None, "", ""
    size = 0
    for t in tables:
        if t not in sizes:
            sizes[t] = _size(t)
        size += sizes[t]
    # Two rows on one table (memory items and contacts) would count it twice: said, counted once.
    shared = [i for i in ITEMS if i is not item and i.kind == "record" and set(p.table for p in i.parts) == set(tables)]
    if shared and ITEMS.index(shared[0]) < ITEMS.index(item):
        return None, "", f"Shares its table, {said_bytes(size)} now, with {shared[0].name.lower()}"
    return size, said_bytes(size), ""


def page(org_id=None, *, look: bool = True) -> dict:
    """Everything Anatomy, Meta, What Rouh keeps and runs draws."""
    org = _org(org_id)
    name = preset(org)
    rows = []
    sizes: dict[str, int] = {}
    for item in ITEMS:
        if item.id in _lab_jobs() and name not in _lab_roles():
            continue  # the memory lab's, shown only where it can run (`rouh/memory_lab.py`)
        value = choice(item.id, org)
        base = preset_value(item.id, name)
        size, size_said, shares = _size_of(item, sizes) if item.kind == "record" else (None, "", "")
        options = []
        for o in _option_list(item, value, base):
            o = dict(o)
            if item.kind == "record":
                o["disk"] = _disk_for(item, o["mode"], o["days"], org)
            o["chosen"] = (o["mode"], o["days"]) == (value["mode"], value["days"])
            o["preset"] = (o["mode"], o["days"]) == base
            options.append(o)
        wait = waiting(item.id, org, look=look) if (name is not None and look) else None
        rows.append({
            "id": item.id, "kind": item.kind, "name": item.name, "what": item.what, "wave": item.wave,
            "mode": value["mode"], "days": value["days"], "from": value["from"], "by": value["by"],
            "changed": value["from"] == "yours", "preset_mode": base[0], "preset_days": base[1],
            "said": _value_said(item, value["mode"], value["days"]),
            "preset_said": _value_said(item, base[0], base[1]),
            "money": _money(item, org) if item.kind == "job" else "", "size_bytes": size,
            "size_said": size_said, "off_means": item.off_means, "not_yet": item.not_yet,
            "note": item.note, "copies": item.copies, "versions": item.versions,
            "link": item.link, "link_said": item.link_said,
            "shares": "Shares the model calls' table with the row above" if item.id == "model_costs" else shares,
            "options": options, "runs": runs(item.id, org)
            if item.kind == "job" else None, "waiting": wait,
        })
    state = _m().LeanState.objects.filter(org_id=org).first()
    return {"preset": name, "preset_said": PRESET_SAID.get(name or "", "Not set yet"),
            "presets": [{"id": p, "name": PRESET_SAID[p], "about": PRESET_ABOUT[p]} for p in offered_presets(name)],
            "changed": sum(1 for r in rows if r["changed"]),
            "waiting": sum(1 for r in rows if r["waiting"]),
            "swept_at": float(state.swept_at or 0) if state else 0,
            "items": rows}
