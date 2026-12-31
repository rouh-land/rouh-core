"""The model choices, changed: every change a person, Rouh itself or `manage.py model_defaults` makes to them.

`put` is the one way in, a change by name; under it each kind of change has a function of its own: a tier, a
use, a lock, the mode, the router's bar, Auto, Sync and its Undo, Reset, and the two sharing choices. Every
one refuses in words a person can read (`Refused`) and writes one row (`_write`). One part of
`modeldefaults.py`.
"""
from __future__ import annotations

import logging
import time

from . import modelstandard as standard
from .config import MODEL_CHOICES, PROVIDER_NAMES, PROVIDERS, current_model, is_choice, model_name
from .modeldefaults_kinds import BOX_NAMES, CUSTOM, Refused, _boxes, _is_model_id, _same, box_of, company, is_custom
from .modeldefaults_now import Now
from .modeldefaults_reading import _choice_ok, _layer, _row
from .modeldefaults_service import publish_merge_pick
from .modeldefaults_uses import BY_ID, ITEMS
from .modelstandard import MODES, OFF, TIER_NAMES, TIERS

#: One log for the model choices, whichever of their files a line is written from.
log = logging.getLogger("rouh.modeldefaults")

# --- changing them ---------------------------------------------------------------------------
#
# Every change to a tier or a use is to the manual set, which once written names
# everything, so no later standard moves it.

def may_change(who) -> bool:
    """Whether this person may move their organisation's models: its
    administrators may, the way they manage its Google app. The model decides
    what everybody in it is answered with, and what it costs."""
    return bool(who is not None and getattr(who, "is_admin", False))


def _write(org_id: str, by: str, **fields) -> None:
    from .models import ModelDefaults

    # What Sync replaced is kept only until the next change: Undo is for that one press.
    fields.setdefault("undo", {})
    ModelDefaults.objects.update_or_create(
        org_id=str(org_id),
        defaults={**fields, "changed_by": str(by or "")[:120], "changed_at": time.time()})


def _kept(value):
    """A value as the row keeps it: a tier as its ordered list (`{"models": [...]}`), a
    Custom use as its list."""
    if isinstance(value, (list, tuple)):
        return list(value)
    return value


def _manual_set(now: Now) -> tuple[dict, dict]:
    """The whole manual set as it stands: what it names, and the standard's value for
    anything it does not, so that once written no later standard moves it."""
    return ({t: now.manual_value(t) for t in TIERS}, {u: now.manual_value(u) for u in BY_ID})


#: Not given: the bar set by hand stays as it is (`_write_manual`).
_KEEP = object()


def _write_manual(org_id: str, by: str, tiers: dict, uses: dict, *, bar=_KEEP, **more) -> None:
    if bar is _KEEP:
        bar = Now(org_id).manual_bar
    manual = {"tiers": {t: {"models": _kept(v)} for t, v in tiers.items()},
              "uses": {u: _kept(v) for u, v in uses.items()}}
    if bar is not None:
        manual["bar"] = bar
    # The media roles (`rouh/media.py`) are kept in the same row and never moved by Auto, Sync
    # or Reset of the text models, so whatever writes the rest keeps them as they are.
    row = _row(org_id)
    held = (getattr(row, "manual", None) or {}) if row is not None else {}
    if isinstance(held, dict) and isinstance(held.get("media"), dict):
        manual["media"] = held["media"]
    _write(org_id, by, manual=manual, **more)


def _not_while_auto(now: Now, item: str, what: str) -> None:
    box = box_of(item)
    if now.auto_in(box):
        raise Refused(f"Auto is on in {BOX_NAMES[box]}, so {what} follows the Rouh model service "
                      f"and cannot be changed. Turn Auto off in {BOX_NAMES[box]} first, and your "
                      "own settings apply.")


def _models_given(models, what: str) -> list:
    """A list of models as somebody gave it, every one checked: refused with the first that
    is not a model to choose."""
    if isinstance(models, str):
        models = [m for m in models.replace(",", " ").split() if m]
    got = []
    for m in models or []:
        wanted = current_model(str(m).strip())
        if not is_choice(wanted):
            raise Refused(f"{model_name(wanted) or 'That'} is not a model to choose. It can be "
                          + ", ".join(n for _, n in MODEL_CHOICES)
                          + ", or a model you added for OpenRouter or your own server (openrouter/<its id>, "
                          "local/<its id>).")
        if wanted not in got:
            got.append(wanted)
    if not got:
        raise Refused(f"Name at least one model for {what}.")
    return got


def put_tier(org_id: str, tier: str, model: str | None = None, *, main: str | None = None,
             models=None, by: str = "", cfg=None) -> None:
    """A tier's ordered list of models (`models`), or one model moved to the front of it,
    added if it was not on it ("put Sonnet in Cheaper"), or a provider's first model on it
    moved to the front (`main`, "make Google's model Smart's first"). Only with the tiers'
    Auto off: with it on, every tier is the service's."""
    tier = standard.tier_id(tier)
    if tier not in TIERS:
        raise Refused(f"There is no tier called {tier!r}: it is {', '.join(TIERS)}.")
    now = Now(org_id, cfg)
    _not_while_auto(now, tier, TIER_NAMES[tier])
    got = list(now.tier(tier))
    if models is not None:
        got = _models_given(models, TIER_NAMES[tier])
    elif model:
        wanted = _models_given([model], TIER_NAMES[tier])[0]
        got = [wanted] + [m for m in got if m != wanted]
    elif main is not None:
        main = str(main).strip().lower()
        if main not in PROVIDERS:
            raise Refused("A provider is " + ", ".join(PROVIDER_NAMES.values()) + ".")
        first = next((m for m in got if company(m) == main), None)
        if first is None:
            raise Refused(f"{TIER_NAMES[tier]} has no {PROVIDER_NAMES[main]} model: add one first.")
        got = [first] + [m for m in got if m != first]
    else:
        raise Refused(f"Name the model to put in {TIER_NAMES[tier]}.")
    tiers, uses = _manual_set(now)
    tiers[tier] = got
    _write_manual(org_id, by, tiers, uses)
    log.info("models for %s changed by %s: %s is now %s", org_id, by or "somebody", tier, ", ".join(got))


def put_use(org_id: str, use_id: str, tier, *, models=None, by: str = "", cfg=None) -> None:
    """Put a use on a tier, off, or models of its own (Custom: `models` an ordered list, or
    `tier` one model's id). Only with Each use's Auto off: with it on, every use is the
    service's."""
    use = BY_ID.get(str(use_id or "").strip())
    if use is None:
        raise Refused(f"There is no use called {use_id!r}.")
    raw = str(tier or "").strip()
    if models is not None:
        choice = _models_given(models, use.name)
    elif _is_model_id(raw):
        choice = _models_given([raw], use.name)
    else:
        choice = standard.tier_id(raw)
    if choice == CUSTOM:
        raise Refused(f"Name the model for {use.name}.")
    if not _choice_ok(use, choice):
        if is_custom(choice):
            bad = next(m for m in choice if company(m) not in use.providers)
            raise Refused(f"{use.name} can only ask "
                          + " or ".join(PROVIDER_NAMES[p] for p in use.providers)
                          + f", so it cannot be {model_name(bad)}.")
        can = list(TIERS) + ([OFF] if use.can_be_off else [])
        raise Refused(f"{use.name} can be {', '.join(can)} or a model of its own, not {raw!r}.")
    now = Now(org_id, cfg)
    _not_while_auto(now, use.id, use.name)
    tiers, uses = _manual_set(now)
    uses[use.id] = choice
    _write_manual(org_id, by, tiers, uses)
    log.info("models for %s changed by %s: %s is now on %s", org_id, by or "somebody", use.id,
             ", ".join(choice) if is_custom(choice) else choice)


def put_lock(org_id: str, item: str, on: bool, *, by: str = "", cfg=None) -> None:
    """Lock an item, a tier or a use, or unlock it. A locked item keeps its own value:
    Auto, Sync, Reset to defaults and a new standard leave it as it is. Locked while
    Auto is on, it keeps what it is now."""
    item = standard.tier_id(item) if standard.tier_id(item) in TIERS else str(item or "").strip()
    if item not in TIERS and item not in BY_ID:
        raise Refused(f"There is no tier or use called {item!r}.")
    now = Now(org_id, cfg)
    locked = set(now.locked)
    tiers, uses = _manual_set(now)
    if on:
        locked.add(item)
        # What it shows now is what it keeps, the mode's move included.
        (tiers if item in TIERS else uses)[item] = now.value(item) if item in TIERS else now.choice(item)
    else:
        locked.discard(item)
    _write_manual(org_id, by, tiers, uses, locked=sorted(locked))
    log.info("models for %s changed by %s: %s %s", org_id, by or "somebody", item,
             "locked" if on else "unlocked")


def put_mode(org_id: str, mode: str, *, by: str = "", cfg=None) -> None:
    """The mode: Best, Balanced or Saver (Petar, 23 October 2026). It is the one choice
    most people make, and it changes nothing anybody set by hand."""
    mode = str(mode or "").strip().lower()
    if mode not in MODES:
        raise Refused(f"There is no mode called {mode!r}: it is " + ", ".join(MODES) + ".")
    now = Now(org_id, cfg)
    tiers, uses = _manual_set(now)
    _write_manual(org_id, by, tiers, uses, mode=mode, bar=now.manual_bar)
    log.info("models for %s changed by %s: the mode is now %s", org_id, by or "somebody", mode)


def put_bar(org_id: str, bar, *, by: str = "", cfg=None) -> None:
    """The router's bar, set by hand (a number from 0.5 to 1, or a percentage), or None to
    follow the service's again. Set by hand, no standard moves it, the way a lock holds."""
    now = Now(org_id, cfg)
    value = None
    if bar not in (None, "", "service", "standard"):
        try:
            value = float(str(bar).strip().rstrip("%"))
        except ValueError:
            raise Refused(f"{bar!r} is not a number: the bar is how sure the router must be, "
                          "from 50% to 100%.")
        if value > 1:
            value /= 100
        if not 0.5 <= value <= 1.0:
            raise Refused("The bar is from 50% to 100%: below 50% Cheaper would answer messages "
                          "the router thinks are hard.")
        value = round(value, 3)
    tiers, uses = _manual_set(now)
    _write_manual(org_id, by, tiers, uses, bar=value)
    log.info("models for %s changed by %s: the router's bar is now %s", org_id, by or "somebody",
             "the service's" if value is None else value)


def put_auto(org_id: str, on: bool, box: str | None = None, *, by: str = "", cfg=None) -> None:
    """Auto on in a box (or both): it follows the Rouh model service. Off: its manual
    settings apply. While either box is on, the day's counts are sent and double calls
    run. The manual set is kept as it is either way, so turning Auto on and off again
    brings it back exactly; turned off the first time it is what everything showed."""
    boxes = _boxes(box)
    now = Now(org_id, cfg)
    tiers, uses = _manual_set(now)
    _write_manual(org_id, by, tiers, uses, **{f"auto_{b}": bool(on) for b in boxes})
    log.info("models for %s changed by %s: Auto %s for %s", org_id, by or "somebody",
             "on" if on else "off", ", ".join(boxes))


def _set_from(org_id: str, box: str | None, doc: dict, by: str, cfg, what: str) -> int:
    """The manual settings not locked, in a box with Auto off (or every such box),
    made what `doc` says. What it replaced is kept for Undo. The number changed."""
    now = Now(org_id, cfg)
    boxes = [b for b in _boxes(box) if not now.auto_in(b)]
    if not boxes:
        raise Refused((f"Auto is on in {BOX_NAMES[box]}" if box else "Auto is on in both boxes")
                      + f", so it already follows the Rouh model service: {what} is for your own "
                      "settings, with Auto off.")
    tiers, uses = _manual_set(now)
    before: dict = {"tiers": {}, "uses": {}}
    for item in ITEMS:
        if box_of(item) not in boxes or item in now.locked:
            continue
        held = tiers if item in TIERS else uses
        new = now.standard_value(item, doc)
        if _same(held[item], new) is False:
            before[box_of(item)][item] = _kept(held[item])
            held[item] = new
    changed = len(before["tiers"]) + len(before["uses"])
    _write_manual(org_id, by, tiers, uses, undo=before if changed else {})
    return changed


def sync(org_id: str, box: str | None = None, *, by: str = "", cfg=None) -> int:
    """Sync, a one-time press: a box's manual settings (or those of every box with
    Auto off) made what the Rouh model service says now, except the locked items.
    The number of settings it changed; Undo puts them back (`undo_sync`)."""
    changed = _set_from(org_id, box, standard.current(), by, cfg, "Sync")
    log.info("models for %s: %s synced with the service by %s, %d changed", org_id,
             box or "the manual settings", by or "somebody", changed)
    return changed


def undo_sync(org_id: str, *, by: str = "", cfg=None) -> int:
    """What the last Sync or Reset changed, put back, except what was locked since.
    Only until the next change. The number put back."""
    now = Now(org_id, cfg)
    if not now.undo:
        raise Refused("There is nothing to undo: the last change was not a Sync or a Reset.")
    tiers, uses = _manual_set(now)
    kept_t, kept_u = _layer(now.undo.get("tiers"), now.undo.get("uses"), now.doc)
    back = 0
    for held, kept in ((tiers, kept_t), (uses, kept_u)):
        for item, value in kept.items():
            if item not in now.locked:
                held[item] = value
                back += 1
    _write_manual(org_id, by, tiers, uses)
    log.info("models for %s: the last Sync undone by %s, %d put back", org_id, by or "somebody", back)
    return back


def reset(org_id: str, box: str | None = None, *, by: str = "", cfg=None) -> int:
    """A box's manual settings (or those of every box with Auto off) back to the
    standard built into this Rouh, except the locked items. With Auto on there is
    nothing of the person's to reset. Undo puts them back, like Sync's."""
    now = Now(org_id, cfg)
    if not any(not now.auto_in(b) for b in _boxes(box)):
        return 0
    changed = _set_from(org_id, box, standard.merged(None), by, cfg, "Reset to defaults")
    log.info("models for %s reset to the defaults by %s", org_id, by or "somebody")
    return changed


def put_share(org_id: str, which: str, on: bool, *, per_day=None, by: str = "", cfg=None) -> None:
    """The totals toggle (`which` "share") or the blind comparisons' (`which` "compare"), and
    how many comparisons a person a day (`per_day`, 0 to 10)."""
    from .models import ModelDefaults

    now = Now(org_id, cfg)
    tiers, uses = _manual_set(now)
    more = {}
    if which == "share":
        more["share_totals"] = bool(on)
    else:
        if on is not None:
            more["compare"] = bool(on)
        if per_day is not None:
            try:
                n = int(per_day)
            except (TypeError, ValueError):
                raise Refused("How many comparisons a day is a whole number, 0 to 10.")
            if not 0 <= n <= 10:
                raise Refused("How many comparisons a day is a whole number, 0 to 10.")
            more["compare_per_day"] = n
    if not ModelDefaults.objects.filter(org_id=str(org_id)).exists():
        _write_manual(org_id, by, tiers, uses, **more)
    else:
        ModelDefaults.objects.filter(org_id=str(org_id)).update(
            **more, changed_by=str(by or "")[:120], changed_at=time.time())
    log.info("models for %s changed by %s: %s", org_id, by or "somebody", more)


def put(org_id: str, which: str, *, model: str | None = None, tier: str | None = None,
        main: str | None = None, lock: bool | None = None, on: bool | None = None,
        box: str | None = None, mode: str | None = None, bar=_KEEP, models=None,
        per_day=None, by: str = "", cfg=None) -> int | None:
    """One change, by name:

    - `which` "mode" with `mode`: Best, Balanced or Saver;
    - `which` "bar" with `bar`: the router's bar set by hand, or None for the service's;
    - a tier (`which` a tier): `models`, its whole ordered list; or `model` moved to the
      front of it; or `main`, a provider, whose first model on it is moved to the front;
    - a use (`which` a use): `tier` a tier or "off", or `models` (or `model`) models of its
      own (Custom), first asked first;
    - either, with `lock` true or false: locked or not;
    - `which` "auto" with `on`, and `box` "tiers" or "uses" or neither for both:
      Auto on or off in that box;
    - `which` "memory" with `on` and/or `per_day`: memory's reading on the owner's paid key
      instead of their plan, and the most it may cost there in dollars a day;
    - `which` "share" with `on`: the anonymous daily totals shared with rouh.land or not;
    - `which` "compare" with `on` and/or `per_day`: the blind comparisons on or off, and how
      many a person a day;
    - `which` "sync", with `box` or not: the manual settings of that box (or of every
      box with Auto off) made what the service says now, except what is locked (a
      one-time press), giving back how many changed;
    - `which` "undo_sync": what the last Sync or Reset changed, put back;
    - `which` "reset", with `box` or not: the manual settings not locked back to the
      defaults.

    And the merge pass's model written again for `land.sh` (`publish_merge_pick`)."""
    which = str(which or "").strip()
    low = standard.tier_id(which)
    got = None
    if low == "mode":
        put_mode(org_id, mode or "", by=by, cfg=cfg)
    elif low == "bar":
        put_bar(org_id, None if bar is _KEEP else bar, by=by, cfg=cfg)
    elif low == "reset":
        got = reset(org_id, box, by=by, cfg=cfg)
    elif low == "auto":
        if on is None:
            raise Refused("Say whether Auto is on or off.")
        put_auto(org_id, bool(on), box, by=by, cfg=cfg)
    elif low == "codex":
        # The owner's consent to Codex on their own ChatGPT plan answering the plan features (`codex_plan`).
        if on is None:
            raise Refused("Say whether it is on or off.")
        from . import codex_plan

        codex_plan.put_consent(org_id, bool(on), by=by)
    elif low == "memory":
        # Memory's reading on the owner's paid key instead of their plan, and its limit a day (`synapse/reads_road.py`).
        from .synapse import reads_road

        try:
            reads_road.put(org_id, None if on is None else reads_road.KEY if on else reads_road.PLAN, per_day, by=by)
        except reads_road.Refused as exc:
            raise Refused(str(exc)) from exc
    elif low in ("share", "compare"):
        if on is None and (low == "share" or per_day is None):
            raise Refused("Say whether it is on or off.")
        put_share(org_id, low, on, per_day=per_day, by=by, cfg=cfg)
    elif low == "sync":
        got = sync(org_id, box, by=by, cfg=cfg)
    elif low in ("undo_sync", "undo"):
        got = undo_sync(org_id, by=by, cfg=cfg)
    elif lock is not None and (low in TIERS or which in BY_ID):
        put_lock(org_id, low if low in TIERS else which, bool(lock), by=by, cfg=cfg)
    elif low in TIERS:
        put_tier(org_id, low, model, main=main, models=models, by=by, cfg=cfg)
    elif which in BY_ID:
        if not tier and not model and models is None:
            u = BY_ID[which]
            raise Refused(f"Name the tier for {u.name}: " + ", ".join(TIERS)
                          + (", off" if u.can_be_off else "") + ", or a model of its own.")
        if models is not None or (model and (not tier or tier == CUSTOM)):
            put_use(org_id, which, None, models=models if models is not None else [model], by=by, cfg=cfg)
        else:
            put_use(org_id, which, tier, by=by, cfg=cfg)
    else:
        raise Refused(f"There is no tier or use called {which!r}: a tier is "
                      f"{', '.join(TIERS)}, and a use is one of {', '.join(BY_ID)}.")
    publish_merge_pick(org_id, cfg)
    return got
