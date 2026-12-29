"""One gene as the page draws it: its row, its card, where it stands in words, and its answers' lines.

Every switch of a list is read once (`switches_read_once`). A mutation request is drawn here too
(`mutation_view`). The lists and the gene's own page are in `rouh/evolution_page.py`."""
from __future__ import annotations

import contextlib
import contextvars

from .evolution_removals import removal_words
from .evolution_use import _needed_words, _trial_days_in, trial_of
from .evolution_words import (
    FAILED, KIND_NAMES, PASSED, REJECTED_SAID, REVIEW, STATE_NAMES, UNUSED, _models, _whose, is_rejected,
    when_words)

#: Inside `switches_read_once`, every switch of the organisations read so far, by (org, name).
_SWITCHES_NOW: contextvars.ContextVar[dict | None] = contextvars.ContextVar("rouh_evolution_switches", default=None)


@contextlib.contextmanager
def switches_read_once():
    """Inside this, a gene's switch comes from one read of its organisation's switches, not a query
    a gene: Mutations drew 407 genes with 407 queries, half its 0.75 s (20 December 2026)."""
    if _SWITCHES_NOW.get() is not None:
        yield
        return
    token = _SWITCHES_NOW.set({})
    try:
        yield
    finally:
        _SWITCHES_NOW.reset(token)


def _switch_on(g) -> bool | None:
    """The gene's switch as it is now, None when it has none."""
    if not g.switch:
        return None
    seen = _SWITCHES_NOW.get()
    if seen is not None:
        org = str(g.org_id or "")
        if ("org", org) not in seen:
            seen[("org", org)] = True
            # bounded: one organisation's switches, one row a feature (a few hundred)
            for name, on in _models().FeatureSwitch.objects.filter(org_id=g.org_id).values_list("name", "on"):
                seen[(org, name)] = bool(on)
        got = seen.get((org, g.switch))
        return got
    row = _models().FeatureSwitch.objects.filter(org_id=g.org_id, name=g.switch).first()
    return None if row is None else bool(row.on)


def view_of(g, who=None, *, with_switch: bool = True) -> dict:
    """One gene as the page draws it in a list."""
    check = g.checked or {}
    out = {
        "id": g.id, "key": g.key, "version": g.version, "name": g.name, "night": g.night,
        "kind": g.kind, "kind_name": KIND_NAMES.get(g.kind, "Not sorted"),
        "kind_by": g.kind_by, "sentence": g.sentence, "place": g.place,
        "builds_on": g.builds_on, "changed": g.changed, "sensitive": g.sensitive,
        "state": g.state, "state_name": state_name(g),
        "verdict": g.verdict, "rejected": is_rejected(g), "flagged": check.get("status") == "mutated",
        "check_status": check.get("status") or "unchecked",
        "switch": g.switch, "source": g.source, "parent_id": g.parent_id,
        "made_at": g.made_at, "answered_at": g.answered_at,
        "trial_started_at": g.trial_started_at, "booked_at": g.booked_at,
        "result": result_line(g),
        "reviewed": g.reviewed_at is not None, "reviewed_as": g.reviewed_as,
        "group": group_of(g),
    }
    if with_switch:
        out["on"] = _switch_on(g)
    if who is not None:
        out["made_words"] = when_words(g.made_at, who)
        out["answered_words"] = when_words(g.answered_at, who)
        if g.state == "trial" and g.trial_started_at:
            out["trial_day"], out["trial_of"] = _trial_days_in(g)
        if g.booked_at:
            out["booked_words"] = when_words(g.booked_at, who)
    return out


def group_of(g) -> str:
    """The list a gene is in. On trial and never decided about by Petar is New; on trial after a
    decision of his, such as Keep in trial, a mutation or a restart, is On trial (Petar, 19 October
    2026: "Essentially I want a list that I haven't reviewed yet, different than things in trial")."""
    if g.state == "trial" or g.state in REVIEW:
        return "trial" if g.reviewed_at is not None else "new"
    if g.state in PASSED:
        return "passed"
    return "unused" if g.state in UNUSED else "rejected" if g.state in FAILED else "older"


def result_line(g) -> str:
    """How its trial ended, one sentence that says Passed or Failed and who decided, or "" while
    it is on trial. A gene that ended before results had words is said from where it stands."""
    if g.state == "trial" or g.state in REVIEW or g.state == "replaced":
        return ""
    said = (g.trial or {}).get("said")
    if said:
        return said
    if is_rejected(g):
        return f"Failed: you rejected it: {(g.verdict or '').removeprefix(REJECTED_SAID)}"
    if g.state in PASSED:
        return ("Passed: you used it without being asked" if (g.verdict or "").startswith("Learned")
                else "Passed: you kept it")
    if g.state == "off_disuse":
        return "Failed: not used in its trial"
    return "Failed: you turned it off"


def state_name(g) -> str:
    """Where a gene stands, in words. A gene Petar asked to change says how far the change has
    got, and whether it now waits on him (fr_fe599883251f: "I don't know what mutation requested
    is. Is it created? Am I approving it? Is it requested for later?")."""
    if g.state != "mutation":
        return STATE_NAMES.get(g.state, g.state)
    m = _models()
    r = (m.GeneMutation.objects.filter(org_id=g.org_id, user_id=g.user_id, gene_id=g.id)
         .exclude(status__in=("withdrawn", "failed")).order_by("-id").first())
    if r is None:
        return STATE_NAMES["mutation"]
    if r.status == "requested":
        return "Your change has not started"
    if r.status == "building":
        return "Your change is being built"
    new = built_version(g)
    return f"Version {new['version']} is built and waits for your review" if new else STATE_NAMES["mutation"]


def card_of(g, who) -> dict:
    """Everything the gene's card shows."""
    out = view_of(g, who)
    out.update({
        "moment": g.moment, "words": g.words, "rhythm": g.rhythm,
        "original": g.original or {}, "observed": g.observed or {}, "check": g.checked or {},
        "screenshots": list(g.screenshots or []),
        "steps": list(g.steps or []), "report": g.report, "commits": list(g.commits or []),
        "saves": g.saves, "answers": answer_lines(g),
        "request": pending_request(g, who),
        "built_version": built_version(g) if g.state == "mutation" else None,
        "kept_reason": kept_reason(g, who),
        "removal_said": removal_words(g, who),
    })
    return out


#: The events in which he kept a gene himself.
KEPT_KINDS = ("kept", "kept_mutation")


def kept_reason(g, who) -> dict | None:
    """Why he kept this gene, in his words, and when, while it is still kept; None when he gave
    no reason or did not keep it himself."""
    if g.state not in PASSED:
        return None
    e = (_models().MutationsGeneEvent.objects.filter(org_id=g.org_id, user_id=g.user_id, gene_id=g.id,
                                                     kind__in=KEPT_KINDS, by="person")
         .order_by("-at", "-id").first())
    why = ((e.data or {}).get("reason") or "") if e is not None else ""
    return {"reason": why, "words": when_words(e.at, who)} if why else None


def built_version(g) -> dict | None:
    """The version Petar's change of this gene built, while it still waits for his review."""
    m = _models()
    r = (m.GeneMutation.objects.filter(org_id=g.org_id, user_id=g.user_id, gene_id=g.id,
                                       status__in=("built", "landed")).order_by("-id").first())
    new = (m.MutationsGene.objects.filter(org_id=g.org_id, user_id=g.user_id, id=r.result_gene_id).first()
           if r is not None and r.result_gene_id else None)
    return {"id": new.id, "version": new.version} if new is not None and new.state in REVIEW else None


def pending_request(g, who) -> dict | None:
    """The gene's mutation request still to be built, waiting or being built, else None."""
    r = (_models().GeneMutation.objects.filter(**_whose(who), gene_id=g.id,
                                               status__in=("requested", "building"))
         .order_by("-id").first())
    return mutation_view(r, who) if r is not None else None


def answer_lines(g) -> dict:
    """One line for each answer saying what it does for this gene (Petar: "I have no idea
    what keep without extra is"). Every answer is his deciding, and the result says so."""
    name = g.name
    t = trial_of(g)
    check = g.checked or {}
    out = {
        "keep": (f"The trial ends now: Passed, you kept it. {name} stays on for good."
                 if g.state == "trial" or g.state in REVIEW else
                 f"{name} is switched on again: Passed, you kept it."),
        "turn_on": f"{name} is switched on again: Passed, you turned it on again.",
        "restart": (f"A new trial of {t['days']} days starts today, with its settings as they are; "
                    f"{name} is on while it runs."),
        "turn_off": f"{name} is switched off now: Failed, you turned it off. Its code and history are kept.",
        "reject": (f"{name} is switched off at once, and you say why: Failed, you rejected it. A run "
                   "then takes its code out of Rouh and deploys, cancelling any outside service it "
                   "brought in, and every night weighs your reason before choosing what to build."),
        "keep_trial": (f"{name} stays on, on trial, and moves to On trial; its trial goes on as it is "
                       f"({t['days']} days, {_needed_words(t)} pass it)."),
        "mutate": (f"You say how {name} should change for you, and a run starts building that "
                   "version at once. It is checked against the original, and when it is built it "
                   "replaces this one, on trial."),
    }
    if check.get("status") == "mutated":
        differences = "; ".join(d["said"] for d in check.get("differences") or [])
        out["keep"] = (f"{name} stays on as it ran in its test, including what the original does "
                       f"not describe ({differences}): Passed, you kept it.")
        out["keep_original"] = (f"The next run takes out what the original does not describe "
                                f"({differences}); that version replaces this one, on trial.")
    return out


def mutation_view(r, who) -> dict:
    new = (_models().MutationsGene.objects.filter(org_id=r.org_id, user_id=r.user_id, id=r.result_gene_id)
           .first() if r.result_gene_id else None)
    return {"id": r.id, "gene": r.gene_id, "from_version": r.from_version, "words": r.words,
            "status": r.status, "outcome": r.outcome, "night": r.night, "run": r.run_id or "",
            "result_gene": r.result_gene_id, "commits": list(r.commits or []),
            # The version it built, and whether that version now waits for Petar's review.
            "result_version": new.version if new is not None else None,
            "result_waiting": new is not None and new.state in REVIEW,
            "made_words": when_words(r.made_at, who), "updated_words": when_words(r.updated_at, who),
            "history": [{**h, "when": when_words(h.get("at"), who)} for h in r.history or []]}
