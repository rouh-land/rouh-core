"""A gene's use, and what its trial makes of it: the signs of use, the trial's settings and its counting.

`used` is the one way a gene's own code says it was used (`rouh/genes/signals.py`). The rest reads those
signs back (`evidence`), says what counts, how long the trial runs and whether the gene's moment came.
What a trial's end does is in `rouh/evolution_trials.py`."""
from __future__ import annotations

import contextvars
import logging

from .evolution_events import record
from .evolution_parameters import trial_defaults
from .evolution_words import TRIAL_DAYS, TRIAL_DEFAULTS, _cut, _models, _now, _whose

log = logging.getLogger("rouh.evolution")

#: Set while something is made ready before anybody looks at it (the morning brief's parts, read as it
#: is made, `rouh/brief_live.py`): nothing was used, so nothing is noted.
UNSEEN: contextvars.ContextVar[bool] = contextvars.ContextVar("rouh_unseen", default=False)


def _owner():
    from . import runtime, telegram

    try:
        return telegram.phone_owner(runtime.tenancy)
    except Exception:  # noqa: BLE001
        return None


def used(switch: str, event: str, *, who=None, detail: str = "") -> None:
    """A gene's own code saying it was used, at one of its named points: the one way it says so
    (`rouh/genes/signals.py`). `event` is one the gene declares, under `signals.events` (the person
    used it there) or `signals.runs` (it acted by itself). One it does not declare is logged as a
    fault and counts for nothing. Never raises; a switch with no gene in Mutations is nothing to
    note."""
    if UNSEEN.get():
        return
    from .genes import signals

    kind = signals.code_kind(switch, event)
    if not kind:
        log.error("fault: %s reported the use %r, which its gene does not declare under signals "
                  "(rouh/genes/signals.py); it was not counted", switch, event)
        return
    try:
        from .tenancy import speaker

        who = who or speaker() or _owner()
        if who is None or not switch:
            return
        m = _models()
        g = (m.MutationsGene.objects.filter(**_whose(who), switch=str(switch))
             .exclude(state__in=("removed", "replaced")).order_by("-version").first())
        if g is None:
            return
        last = (m.MutationsGeneEvent.objects.filter(org_id=g.org_id, user_id=g.user_id, gene_id=g.id,
                                                  kind=kind, data__event=event)
                .order_by("-at").values_list("at", flat=True).first())
        if last and _now() - last < 600:
            return  # once in ten minutes is the same use
        record(g, kind, by="evidence", detail=_cut(detail, 300), data={"event": event})
    except Exception:  # noqa: BLE001 - noting a use is never worth breaking the gene
        log.exception("a use of %s could not be noted", switch)


def signals_of(g) -> dict:
    """The use signals this gene declares in its code (`rouh/genes/signals.py`)."""
    from .genes import signals

    return signals.of_switch(g.switch)


def has_use_signal(g) -> bool:
    return bool(signals_of(g).get("events"))


def evidence(g, since: float, until: float | None = None) -> list[dict]:
    """Every sign of use of a gene since `since`: what its own code reported (`used`) and its
    offers. Only an event it declares under `signals.events` is a use that counts (`item`); a run
    it declares is shown and says its moment came; one reported before its points had names, or
    since taken out of its declaration, is shown and counts for nothing. Opening its page, pressing
    its link or Rouh calling its tool is not a use (Petar, 19 October 2026)."""
    sig = signals_of(g)
    uses, runs = sig.get("events", {}), sig.get("runs", {})
    out = []
    # bounded: one gene's signs of use since a day, a use being kept once in ten minutes at most
    for e in _models().MutationsGeneEvent.objects.filter(
            org_id=g.org_id, user_id=g.user_id, gene_id=g.id, at__gte=since,
            kind__in=("used", "ran", "offered", "taken", "declined", "tried")).order_by("at"):
        name = str((e.data or {}).get("event") or "")
        one = {"at": e.at, "kind": e.kind, "by": e.by, "item": ""}
        if e.kind == "used" and name in uses:
            one.update(item=f"event:{name}", how=uses[name])
        elif e.kind == "ran" and name in runs:
            one["how"] = runs[name]
        out.append(one)
    if until:
        out = [e for e in out if e["at"] < until]
    return out


def _unprompted(ev: list[dict]) -> list[dict]:
    """Uses not straight after an offer of it: what "learned" counts."""
    out, last_offer = [], 0.0
    for e in ev:
        if e["kind"] in ("offered", "taken"):
            last_offer = e["at"]
        elif e["kind"] == "used" and e["at"] - last_offer > 3600:
            out.append(e)
    return out


def use_items(g) -> list[dict]:
    """Everything that can count as using this gene in its trial: the events its code declares,
    each in plain words of what the person did, and nothing else."""
    return [{"key": f"event:{k}", "said": v} for k, v in signals_of(g).get("events", {}).items()]


def trial_of(g) -> dict:
    """This gene's trial settings: its own, or for a trial started before they were his, its
    rhythm's length with every use counting, as it was started."""
    t = dict(g.trial or {})
    keys = [i["key"] for i in use_items(g)]
    if not t.get("days"):
        t = {"days": TRIAL_DAYS.get(g.rhythm or "weekly") or TRIAL_DEFAULTS["days"], "needed": 1,
             **{k: v for k, v in t.items() if k in ("outcome", "by", "said", "ended_at", "uses")}}
    # A trial with no list of what counts (one put on trial by migration 0189) counts everything.
    t["counts"] = [k for k in keys if k in t["counts"]] if "counts" in t else keys
    t["needed"] = int(t.get("needed") or 1)
    return t


def _next_trial(g) -> dict:
    """The trial a gene starts with: Parameters' New trials, with every use signal it has ticked."""
    d = trial_defaults(_Whose(g.org_id, g.user_id))
    return {"days": d["days"], "needed": d["needed"], "counts": [i["key"] for i in use_items(g)]}


class _Whose:
    def __init__(self, org_id, user_id):
        self.org_id, self.user_id = org_id, user_id


def _needed_words(t: dict) -> str:
    return "one use will" if t["needed"] == 1 else f"{t['needed']} uses will"


def _trial_base(g) -> float:
    """When the running length of the trial is counted from: its start, or its extension."""
    return g.extended_at or g.trial_started_at or _now()


def _trial_days_in(g, now: float | None = None) -> tuple[int, int]:
    """(day X, of Y days): an extended trial is its first length and the same again."""
    now = now or _now()
    t = trial_of(g)
    start = g.trial_started_at or now
    first = round(((g.extended_at - start) / 86400)) if g.extended_at else 0
    return int((now - start) // 86400) + 1, first + t["days"]


def _uses(ev: list[dict], counts: list[str]) -> int:
    """The uses that count, a burst within ten minutes being one use."""
    n, last = 0, None
    for e in ev:
        if e.get("item") not in counts:
            continue
        if last is None or e["at"] - last > 600:
            n += 1
        last = e["at"]
    return n


def _times(n: int) -> str:
    return "once" if n == 1 else "twice" if n == 2 else f"{n} times"


def _moments(ev: list[dict], counts: list[str]) -> int:
    """How many times its moment came and it was not used: each offer, turned-down offer, and use
    or run that does not count, a burst within ten minutes being one."""
    n, last = 0, None
    for e in ev:
        if e["kind"] not in ("offered", "declined", "used", "ran", "taken") or e.get("item") in counts:
            continue
        if last is None or e["at"] - last > 600:
            n += 1
        last = e["at"]
    return n


def moment_came(g, ev: list[dict]) -> bool | None:
    """Whether the gene had its moment in the trial: an occasion when it could have been used.
    Any offer, any use or any run says it came. With none, a gene that runs or is offered at its
    moment did not have it; one there to use any day, with a use its code reports, did; and for
    one whose use Rouh cannot see at all, None."""
    if any(e["kind"] in ("offered", "taken", "declined", "used", "ran") for e in ev):
        return True
    if g.kind in ("invisible", "shows_up") or (g.kind == "ask_for" and g.moment):
        return False
    return True if has_use_signal(g) else None
