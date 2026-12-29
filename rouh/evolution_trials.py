"""Trials as the page shows them, changed by the person, and ended: `settle`, `bring_back`, and the month.

What counts as a use, and a trial's length, are in `rouh/evolution_use.py`."""
from __future__ import annotations

import logging
from datetime import timedelta

from .evolution_events import _logged, record, reviewed
from .evolution_mutations import _landed, _mutation_status
from .evolution_parameters import _clean_trial
from .evolution_use import (
    _needed_words, _times, _trial_base, _trial_days_in, _unprompted, _uses, evidence, has_use_signal,
    moment_came, trial_of, use_items)
from .evolution_views import card_of, result_line
from .evolution_words import (
    BROUGHT_BACK_SAID, DISUSE_BY, EXTENDED_SAID, IN_ROUH, KIND_NAMES, NO_MOMENT_SAID, STATE_NAMES,
    TIMED_OUT_SAID, UNSEEN_SAID, Refused, _day_of, _gene, _models, _now, _whose, is_rejected, when_words)

log = logging.getLogger("rouh.evolution")


def trial_view(g, who, ev: list[dict] | None = None) -> dict:
    """The trial as the gene's Trial Status shows it: its settings, where it stands, how it ended."""
    on_trial = g.state == "trial" and bool(g.trial_started_at)
    t = trial_of(g)
    out = {"on_trial": on_trial, "days": t["days"], "needed": t["needed"], "counts": t["counts"],
           "items": use_items(g), "editable": on_trial,
           "extended": bool(g.extended_at) and on_trial,
           "outcome": (g.trial or {}).get("outcome", ""), "ended_words": ""}
    if on_trial:
        ev = ev if ev is not None else evidence(g, g.trial_started_at)
        out["day"], out["of"] = _trial_days_in(g)
        out["least_days"] = int((_now() - _trial_base(g)) // 86400) + 1
        out["uses"] = _uses(ev, t["counts"])
        out["ends_words"] = when_words(_trial_base(g) + t["days"] * 86400, who)
    elif out["outcome"]:
        out["uses"] = (g.trial or {}).get("uses", 0)
        out["ended_words"] = when_words((g.trial or {}).get("ended_at"), who)
    out["outcome_said"] = EXTENDED_SAID if out["extended"] else result_line(g)
    out["decided_by"] = (g.trial or {}).get("by", "")
    return out


def put_trial(who, gene_id, sent: dict) -> dict:
    """His change to a gene's trial, saved on the gene at once and applied to the trial running."""
    g = _gene(who, gene_id)
    if g is None:
        raise Refused("There is no such gene in Mutations (Changes).")
    if g.state != "trial":
        raise Refused(f"{g.name} is not on trial, so it has no trial to change. Restart trial "
                      "starts one.")
    before = trial_of(g)
    least = int((_now() - _trial_base(g)) // 86400) + 1
    kept = _clean_trial(sent, before, [i["key"] for i in use_items(g)], least_days=least)
    if {k: kept[k] for k in kept} == {k: before[k] for k in kept}:
        return {"ok": True, "said": "", "gene": card_of(g, who), "trial": trial_view(g, who)}
    now = _now()
    _models().MutationsGene.objects.filter(id=g.id, **_whose(who)).update(
        trial={**(g.trial or {}), **kept}, updated_at=now)
    words = {i["key"]: i["said"] for i in use_items(g)}
    record(g, "trial_changed", by="person",
           detail=f"{kept['days']} days; {_needed_words(kept)} pass it; counting: "
                  + "; ".join(words[k] for k in kept["counts"]) + ".",
           data={"before": before, "after": kept})
    reviewed(who, g, "trial_changed", now)
    after = _gene(who, g.id)
    return {"ok": True, "said": "Saved.", "gene": card_of(after, who), "trial": trial_view(after, who)}


def bring_back(who, now: float | None = None) -> list[str]:
    """Every gene its trial failed for disuse (`off_disuse`, Not used), back on as Passed, its switch
    on again (Petar, 19 December 2026: "nothing should be switched off if I didn't reject it
    purposefully"). Since 16 December 2026 nothing fails by disuse (`settle`); this brings back the
    ones that failed before, on every Rouh, and any that comes back from an old copy. A switch a person
    turned off since is left as they chose, and the gene is then theirs, Turned off. Safe to run any
    number of times. Returns what it said."""
    from . import switches

    m = _models()
    now = now or _now()
    said: list[str] = []
    # bounded: one person's genes off for disuse, a state nothing gives a gene since 16 December 2026
    for g in m.MutationsGene.objects.filter(**_whose(who), state="off_disuse"):
        row = None
        if g.switch:
            row = next((r for r in switches.listing(str(who.org_id)) if r["name"] == g.switch), None)
        theirs = row is not None and not row["on"] and row["changed_by"] and row["changed_by"] != DISUSE_BY
        if theirs:
            # Turned off by a person after its trial failed it: their choice, kept, in Rejected.
            verdict = "Failed: you turned it off"
            m.MutationsGene.objects.filter(id=g.id).update(
                state="off", verdict=verdict, updated_at=now,
                trial={**(g.trial or {}), "outcome": "failed", "by": "you", "said": verdict, "was": g.verdict or ""})
            record(g, "verdict", detail=f"Not used in its trial, then switched off by {row['changed_by']}; "
                                        "left off, as chosen.", data={"line": "off_kept"})
            said.append(f"{g.name}: left off, switched off by {row['changed_by']}.")
        else:
            if g.switch:
                switches.set_on(g.switch, True, by="on again: nothing goes off unless you turn it off",
                                org_id=str(who.org_id), title=g.name)
            t = trial_of(g)
            uses = int((g.trial or {}).get("uses") or 0)
            m.MutationsGene.objects.filter(id=g.id).update(
                state="kept", verdict=BROUGHT_BACK_SAID, updated_at=now,
                trial={**t, **(g.trial or {}), "outcome": "passed", "by": "rule", "said": BROUGHT_BACK_SAID,
                       "ended_at": (g.trial or {}).get("ended_at") or now, "uses": uses,
                       "brought_back_at": now, "was": g.verdict or ""})
            record(g, "turned_on", detail=f"{BROUGHT_BACK_SAID}. It was off as \"{g.verdict or 'Not used'}\"; "
                                          "it was not used, it came back by that rule.",
                   data={"line": "brought_back", "was": g.verdict or ""})
            said.append(f"{g.name}: back on.")
        _logged(who, _gene(who, g.id))
    if said:
        log.info("evolution: %d gene(s) off for disuse brought back for %s", len(said), who.user_id)
    return said


def settle(who, now: float | None = None) -> list[str]:
    """Genes whose trial is over, each given its one result, Passed or Failed, by its use; and
    the mutation requests and removals that finished. Returns what it said."""
    m = _models()
    now = now or _now()
    said: list[str] = []
    # bounded: one person's genes on trial: Tuning asks for at most 20 a night, each for its trial's days
    for g in m.MutationsGene.objects.filter(**_whose(who), state="trial"):
        if not g.trial_started_at:
            continue
        t = trial_of(g)
        end = _trial_base(g) + t["days"] * 86400
        if now < end:
            continue
        ev = evidence(g, g.trial_started_at, now)
        uses = _uses(ev, t["counts"])
        came = moment_came(g, ev)
        # Petar, 16 December 2026 (task 232, W4): "wait for trials to time out, which should make them
        # automatically accepted." So a trial that reaches its end is Passed whatever its use: by its use
        # when it was used, else because it timed out with no word from him. Not liking a gene is his
        # Reject, at any time, before or after. Until then a trial not used failed and went off
        # ("Failed: not used ..."), and one whose moment never came ran once more as long.
        if uses >= t["needed"]:
            outcome, state, verdict = "passed", "kept", f"Passed: used {_times(uses)}"
        elif came is False:
            outcome, state, verdict = "passed", "kept", NO_MOMENT_SAID
        elif came is None:
            outcome, state, verdict = "passed", "kept", UNSEEN_SAID
        else:
            outcome, state, verdict = "passed", "kept", TIMED_OUT_SAID
        m.MutationsGene.objects.filter(id=g.id).update(
            state=state, verdict=verdict, updated_at=now,
            trial={**t, "outcome": outcome, "by": "data", "said": verdict, "ended_at": now, "uses": uses})
        record(g, "trial_ended", detail=f"{verdict}. Uses that counted: {uses} of {t['needed']} needed.",
               data={"line": outcome, "uses": uses})
        _logged(who, _gene(who, g.id))
        said.append(f"{g.name}: {verdict}.")
    # bounded: one person's own requests, built and not live yet
    for r in m.GeneMutation.objects.filter(**_whose(who), status="built"):
        got = _landed(r.commits)
        if got:
            _mutation_status(r, "landed", "Its commits are in the code Rouh runs now.")
            parent = m.MutationsGene.objects.filter(**_whose(who), id=r.gene_id).first()
            if parent is not None:
                record(parent, "mutation_landed", data={"mutation": r.id})
    from . import nightly_feature

    # bounded: one person's own requests a run is building now
    for r in m.GeneMutation.objects.filter(**_whose(who), status="building", night__isnull=True).exclude(run_id=""):
        # Its own run ended without registering what it built: it waits again, to be started
        # again or built by the next night, and says so rather than looking busy for ever.
        if nightly_feature.run_state(r.run_id) in nightly_feature.ENDED:
            _mutation_status(r, "requested", f"Run {r.run_id} ended without building it; press Start "
                                             "now to try again, or the next night takes it.")
            said.append(f"Mutation request {r.id}: its run ended without building it.")
    # bounded: one person's genes being taken out now, each rejected by hand
    for g in m.MutationsGene.objects.filter(**_whose(who), state="removing"):
        if g.removal_run and nightly_feature.run_state(g.removal_run) in nightly_feature.ENDED:
            # A rejected gene keeps "Rejected: <why>", so it stays in Rejected with its reason.
            m.MutationsGene.objects.filter(id=g.id).update(
                state="removed", updated_at=now,
                verdict=g.verdict if is_rejected(g) else "Its code was taken out")
            record(g, "removed", detail=f"Run {g.removal_run} ended; its code was taken out.")
    return said


#: The month view's days: the last thirty, today the last of them.
MONTH_DAYS = 30


def month(who, now: float | None = None) -> dict:
    """The month view: every gene answered or in use in the last thirty days, each day marked
    with what happened, and what its verdict is or will be. It was the week view, of seven days,
    until 19 October 2026 (Petar, fr_650809f11685: "week should be month")."""
    m = _models()
    now = now or _now()
    end = _day_of(now, who).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    days = [end - timedelta(days=MONTH_DAYS - i) for i in range(MONTH_DAYS)]
    since = days[0].timestamp()
    rows = []
    # bounded: one row a version of one person's genes, Tuning asking for at most 20 a night: 407 on 20 December 2026
    for g in m.MutationsGene.objects.filter(**_whose(who)).exclude(state__in=("removed", "replaced")):
        touched = (g.state in IN_ROUH or (g.answered_at or 0) >= since or g.state == "off_disuse")
        if not touched:
            continue
        ev = evidence(g, since, end.timestamp())
        marks = []
        for d in days:
            lo, hi = d.timestamp(), (d + timedelta(days=1)).timestamp()
            here = [e for e in ev if lo <= e["at"] < hi]
            kinds = {e["kind"] for e in here}
            mine = _unprompted([e for e in ev if e["at"] < hi])
            mark = ("used" if any(lo <= e["at"] < hi for e in mine) else "taken" if "taken" in kinds
                    else "declined" if "declined" in kinds else "offered" if "offered" in kinds
                    else "ran" if "ran" in kinds else "used" if "used" in kinds else "")
            marks.append(mark)
        if g.state == "trial" and g.trial_started_at:
            t = trial_of(g)
            day, of = _trial_days_in(g, now)
            verdict = (f"On trial, day {min(day, of)} of {of}: "
                       f"{_uses(evidence(g, g.trial_started_at, now), t['counts'])} of {t['needed']} uses"
                       + (". Extended: its moment did not come" if g.extended_at else ""))
        else:
            verdict = g.verdict or STATE_NAMES.get(g.state, g.state)
        rows.append({"id": g.id, "name": g.name, "kind": g.kind,
                     "kind_name": KIND_NAMES.get(g.kind, "Not sorted"), "state": g.state,
                     "marks": marks, "verdict": verdict, "signal": has_use_signal(g)})
    rows.sort(key=lambda r: (r["state"] != "off_disuse", r["state"] != "trial", r["name"]))
    return {"days": [{"day": d.strftime("%a"), "date": d.day, "monday": d.weekday() == 0} for d in days],
            "from": f"{days[0].day} {days[0].strftime('%B')}", "genes": rows}
