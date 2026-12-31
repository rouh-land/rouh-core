"""Changing what Rouh keeps and runs: one item, back to its default, another preset, and the limit confirmed
for deleting.

A value that would remove something is saved only once it is confirmed. A raise is applied at once; a
lowering that came with an update or a preset waits for the owner's press (`waiting`, `settle`).

Part of `lean`; callers reach every name they use as `lean.<name>`.
"""
from __future__ import annotations

from .lean_catalogue import BY_ID, ITEMS, MODE_SAID, UNDO_FLOOR, Item
from .lean_choices import _lab_jobs, _lab_roles, applied_value, choice, preset_value
from .lean_counts import _copies_said, copies_here, preview
from .lean_presets import PRESET_NAMES, offered_presets, preset, surely_not_creator
from .lean_queries import _looser_or_same, _removes
from .lean_shared import _m, _now, _org, forget


class Refused(ValueError):
    """A choice that cannot be made, with the reason."""


# --- the confirmed limit -----------------------------------------------------------------------------


def _apply(item_id: str, org: str, mode_: str, days: int | None, by: str) -> None:
    """The confirmed limit set. Raising it forgets how far the sweep had got, so that whatever is kept
    meanwhile, however old it says it is, is counted again before any later lowering removes it."""
    M = _m()
    row = M.LeanApplied.objects.filter(org_id=org, item=item_id).first()
    if row is None:
        M.LeanApplied.objects.create(org_id=org, item=item_id, mode=mode_, days=days, by=by[:120],
                                     updated_at=_now())
        return
    item = BY_ID[item_id]
    raised = ((mode_, days) != (row.mode, row.days)
              and _looser_or_same(item, mode_, days, row.mode, row.days))
    fields = {"mode": mode_, "days": days, "by": by[:120], "updated_at": _now()}
    if raised:
        fields["done_before"] = 0
    M.LeanApplied.objects.filter(org_id=org, item=item_id).update(**fields)


def _instead(item: Item, now: dict) -> dict:
    """What the page offers in place of removing: as many copies as there are, or keep forever."""
    if item.outside == "offsite":
        app = applied_value(item.id)
        n = int(app["days"]) if app["mode"] == "keep" and app["days"] is not None else item.most
        return {"mode": "keep", "days": n, "label": f"Keep {_copies_said(item, n)} instead"}
    if item.copies:
        n = max(int(now["days"] or 1), len(copies_here() or []))
        return {"mode": "keep", "days": n, "label": f"Keep {n} {'copy' if n == 1 else 'copies'} instead"}
    return {"mode": "forever", "days": None, "label": "Keep forever instead"}


def waiting(item_id: str, org_id=None, *, look: bool = True) -> dict | None:
    """A lowering that waits for the owner's press: the value now is stricter than the confirmed limit
    and would remove something. None when nothing waits, or when what would go cannot be counted now."""
    item = BY_ID[item_id]
    if not _removes(item):
        return None
    org = _org(org_id)
    now = choice(item_id, org)
    app = applied_value(item_id, org)
    if _looser_or_same(item, now["mode"], now["days"], app["mode"], app["days"]):
        return None
    if not look:
        return {"mode": now["mode"], "days": now["days"]}
    got = preview(item_id, now["mode"], now["days"], org)
    if got.get("unknown") or not got["rows"]:
        return None
    return {"mode": now["mode"], "days": now["days"], **got, "instead": _instead(item, now)}


def settle(org_id=None, by: str = "the sweep", only: tuple[str, ...] = ()) -> dict:
    """Every record's confirmed limit brought to its value where that removes nothing more: a raise at
    once, a lowering that would remove nothing (a fresh install). A lowering that would remove
    something, or whose removal cannot be counted now, waits."""
    org = _org(org_id)
    if preset(org) is None:
        return {"waiting": [], "moved": []}
    moved, held = [], []
    for item in ITEMS:
        if not _removes(item) or (only and item.id not in only):
            continue
        now = choice(item.id, org)
        app = applied_value(item.id, org)
        if (now["mode"], now["days"]) == (app["mode"], app["days"]):
            continue
        if _looser_or_same(item, now["mode"], now["days"], app["mode"], app["days"]):
            _apply(item.id, org, now["mode"], now["days"], by)
            moved.append(item.id)
            continue
        got = preview(item.id, now["mode"], now["days"], org)
        if got["rows"] == 0 and not got.get("unknown"):
            _apply(item.id, org, now["mode"], now["days"], by + ", nothing to remove")
            moved.append(item.id)
        else:
            held.append(item.id)
    return {"waiting": held, "moved": moved}


# --- changing it -------------------------------------------------------------------------------------

def _clean_value(item: Item, mode_: str, days) -> tuple[str, int | None]:
    mode_ = str(mode_ or "").strip().lower()
    if mode_ == "on" and item.kind == "record":
        mode_ = "forever"
    if mode_ == "off" and item.versions:
        raise Refused(f"{item.name} cannot be off: Undo reads them. Keep the newest {UNDO_FLOOR} of each instead.")
    if mode_ not in item.modes:
        raise Refused(f"{item.name} cannot be {MODE_SAID.get(mode_, mode_)!r} here.")
    if mode_ not in ("keep", "versions"):
        return mode_, None
    try:
        n = int(days)
    except (TypeError, ValueError):
        raise Refused("Say how many " + ("copies" if item.copies else "versions" if mode_ == "versions" else "days")
                      + " to keep.") from None
    if item.copies:
        if n < item.least:
            raise Refused("At least one nightly copy is always kept: without one a lost database cannot be brought back."
                          if item.outside == "copies" else
                          f"Keep at least {item.least} {'copy' if item.least == 1 else 'copies'} of this kind.")
        return mode_, min(n, item.most)
    if mode_ == "versions":
        if n < UNDO_FLOOR:
            raise Refused(f"At least the newest {UNDO_FLOOR} versions of each are always kept, so Undo always works.")
        return mode_, min(n, 10000)
    if n < 1 or n > 3650:
        raise Refused("Keep between 1 and 3,650 days, or choose Keep forever.")
    return mode_, n


def set_choice(item_id: str, mode_: str, days=None, *, by: str, org_id=None, confirm: bool = False) -> dict:
    """The owner's own value for one item. A value that would remove old rows is not saved until it is
    confirmed: the answer then says what would go (`needs_confirm`). A raise, keep forever or on is
    saved and applied at once. A lowering whose removal cannot be counted now (the one program did not
    answer) is saved and waits, removing nothing, until it can be counted and the owner presses."""
    if item_id not in BY_ID:
        raise Refused("There is no such item.")
    item = BY_ID[item_id]
    org = _org(org_id)
    if preset(org) is None:
        raise Refused("Rouh cannot tell yet which kind of Rouh this is, so nothing can be changed. Try again in a minute.")
    if item_id in _lab_jobs() and preset(org) not in _lab_roles():
        from . import memory_lab

        raise Refused(memory_lab.SAID)
    mode_, days = _clean_value(item, mode_, days)
    held = ""
    if _removes(item):
        would = preview(item_id, mode_, days, org)
        if would["rows"] and not confirm:
            return {"needs_confirm": True, "item": item_id, "mode": mode_, "days": days, "preview": would}
        if would.get("unknown"):
            held = would["said"]
    _write_choice(item, org, mode_, days, by)
    if _removes(item) and not held:
        _apply(item_id, org, mode_, days, by + (", confirmed on the page" if confirm else ""))
        if confirm:
            _apply_siblings(item, org, by)
    out = {"saved": True, "item": item_id, "mode": mode_, "days": days, "swept": bool(confirm) and not held}
    if held:
        out["held"] = held
    return out


def _write_choice(item: Item, org: str, mode_: str, days: int | None, by: str) -> None:
    M = _m()
    base = preset_value(item.id, preset(org))
    if (mode_, days) == base:
        M.LeanChoice.objects.filter(org_id=org, item=item.id).delete()
    else:
        row = M.LeanChoice.objects.filter(org_id=org, item=item.id)
        if row.exists():
            row.update(mode=mode_, days=days, by=by[:120], updated_at=_now())
        else:
            M.LeanChoice.objects.create(org_id=org, item=item.id, mode=mode_, days=days, by=by[:120],
                                        updated_at=_now())
    forget()


def back_to_default(item_id: str, *, by: str, org_id=None, confirm: bool = False) -> dict:
    """The owner's own value taken away: the item follows its preset again (with the same confirm)."""
    org = _org(org_id)
    mode_, days = preset_value(item_id, preset(org))
    return set_choice(item_id, mode_, days, by=by, org_id=org, confirm=confirm)


def confirm_waiting(item_id: str, *, by: str, org_id=None) -> dict:
    """The owner pressed to remove what a lowered value (an update's or the preset's) removes."""
    org = _org(org_id)
    now = choice(item_id, org)
    _apply(item_id, org, now["mode"], now["days"], by + ", confirmed on the page")
    _apply_siblings(BY_ID[item_id], org, by)
    return {"saved": True, "item": item_id, "swept": True}


#: The bucket's three numbers are one rule (`offsite.tiers_of`): what one would remove was counted with all three.
OFFSITE_ITEMS = ("offsite_daily", "offsite_weekly", "offsite_monthly")


def _apply_siblings(item: Item, org: str, by: str) -> None:
    """A removal confirmed for one of the bucket's numbers confirms the other two as chosen now: its count of
    what would go was made with all three, so the press was for all three."""
    if item.id not in OFFSITE_ITEMS:
        return
    for other in OFFSITE_ITEMS:
        if other != item.id:
            now = choice(other, org)
            _apply(other, org, now["mode"], now["days"], by + ", confirmed on the page with " + item.name.lower())


def set_preset(name: str, *, by: str, org_id=None, confirm: bool = False) -> dict:
    """Another preset. The owner's own choices stay theirs. Records the new preset keeps for less
    are listed first, with what would go, and wait for the press like a single row. One whose removal
    cannot be counted now waits on its own, with nothing removed."""
    name = str(name or "").strip().lower()
    if name not in PRESET_NAMES:
        raise Refused("There is no such preset.")
    org = _org(org_id)
    old = preset(org)
    if old is None and not surely_not_creator(org):
        raise Refused("Rouh cannot tell yet which kind of Rouh this is, so nothing can be changed. Try again in a minute.")
    if name not in offered_presets(old):
        raise Refused("The Creator Rouh preset is only for the Rouh that makes Rouh's releases. "
                      "Developer is the one for someone who builds Rouh.")
    M = _m()
    # bounded: one row at most for each item of `ITEMS`, a few dozen (organisation and item are the key)
    mine = set(M.LeanChoice.objects.filter(org_id=org).values_list("item", flat=True))
    would, counted = [], {}
    for item in ITEMS:
        if not _removes(item) or item.id in mine:
            continue
        mode_, days = preset_value(item.id, name)
        got = preview(item.id, mode_, days, org)
        counted[item.id] = got
        if got["rows"]:
            would.append({"item": item.id, "name": item.name, **got})
    if would and not confirm:
        return {"needs_confirm": True, "preset": name, "would": would}
    M.LeanState.objects.update_or_create(
        org_id=org, defaults={"preset": name, "changed_by": by[:120], "updated_at": _now()})
    forget()
    for item in ITEMS:
        if _removes(item) and item.id not in mine:
            mode_, days = preset_value(item.id, name)
            got = counted.get(item.id) or preview(item.id, mode_, days, org)
            if got.get("unknown"):
                continue
            if confirm or not got["rows"]:
                _apply(item.id, org, mode_, days, by + (", confirmed on the page" if confirm else ""))
    return {"saved": True, "preset": name, "swept": bool(would)}
