"""The person's answers about a gene, each carried out at once: Keep, Turn off, Turn on again and the rest.

Reject, which also takes the code out, is in `rouh/evolution_rejected.py`."""
from __future__ import annotations

import logging
from datetime import datetime

from .evolution_events import _by_name, _logged, _poke, record
from .evolution_mutations import _replace_parent, mutate
from .evolution_use import _needed_words, _uses, evidence, trial_of
from .evolution_views import card_of
from .evolution_words import FAILED, PASSED, REVIEW, STATE_NAMES, Refused, _gene, _models, _now, _whose, _zone

log = logging.getLogger("rouh.evolution")

#: Reject is not one of them: it starts a run, so it is `rouh/evolution_rejected.py`. Every one is Petar
#: deciding over what the trial would (Petar, 18 October 2026: "I should be able to jump in and
#: look at things and decide and overwrite"): Keep ends it as Passed, Turn off and Reject as
#: Failed, Turn on again brings a failed one back as Passed, and Restart trial starts it again.
#: End trial and Keep anyway are old names of Keep and Turn on again. Leave on trial ("seen") was
#: the morning deck's and went with it on 19 October 2026; its old events are kept as history.
ANSWERS = ("keep", "keep_mutation", "keep_original", "end_trial", "turn_off", "turn_on",
           "keep_anyway", "restart", "keep_trial")
#: What a rejection's reason may be: a few words at least, and no essay.
REASON_MOST = 1000


def _ended(g, said: str, outcome: str, by: str, now: float, uses: int | None = None) -> dict:
    """The trial's record once it has a result: its settings, Passed or Failed, who decided it
    ("you" or "data") and the sentence that says so."""
    t = trial_of(g)
    if uses is None:
        uses = _uses(evidence(g, g.trial_started_at, now), t["counts"]) if g.trial_started_at else 0
    return {"days": t["days"], "needed": t["needed"], "counts": t["counts"], "outcome": outcome,
            "by": by, "said": said, "ended_at": now, "uses": uses}


def answer(who, gene_id, what: str, *, at: float | None = None,
           channel: str = "mutations", reason: str = "") -> dict:
    """One of Petar's answers about a gene, carried out at once and kept with its time. Reject is
    `reject`, which also takes the gene's code out. Keep may carry his reason, which is optional
    (fr_c1aa7f60359d: "I can add positive signal why I decided to keep it"): it is kept on the
    event, shown on the gene's card, and told to every night (`kept_for_night`)."""
    from . import switches

    if what not in ANSWERS:
        raise Refused("That is not an answer a gene takes.")
    what = {"end_trial": "keep", "keep_anyway": "turn_on"}.get(what, what)
    m = _models()
    g = _gene(who, gene_id)
    if g is None:
        raise Refused("There is no such gene in Mutations (Changes).")
    now = _now()
    name = g.name
    flagged = (g.checked or {}).get("status") == "mutated"
    by = "person"
    if g.state in ("removed", "removing", "replaced"):
        raise Refused(f"{name} is {STATE_NAMES[g.state].lower()}, so there is nothing to change.")

    def switch(on: bool, why: str) -> None:
        if g.switch:
            switches.set_on(g.switch, on, by=f"{_by_name(who)}, Mutations: {why}", org_id=str(who.org_id),
                            title=name)

    def move(state: str, kind: str, detail: str, data: dict | None = None, **more) -> None:
        m.MutationsGene.objects.filter(id=g.id, **_whose(who)).update(
            state=state, answered_at=now, updated_at=now, reviewed_at=now, reviewed_as=kind, **more)
        record(g, kind, by=by, detail=detail, data={"channel": channel, **(data or {})})

    if what in ("keep", "keep_mutation"):
        if what == "keep" and flagged:
            raise Refused("This gene mutated from its original: open its card and choose Keep with "
                          "the mutation or Keep the original.")
        if g.state in PASSED:
            raise Refused(f"{name} has already passed.")
        why = " ".join(str(reason or "").split())[:REASON_MOST]
        switch(True, "kept")
        said = "Passed: you kept it"
        move("kept", "kept_mutation" if what == "keep_mutation" else "kept",
             said + (", with the mutation, as it ran in its test." if what == "keep_mutation" else "."),
             data={"reason": why} if why else None,
             trial=_ended(g, said, "passed", "you", now), verdict=said)
        _replace_parent(who, g)
        _answer_night(who, g, "accepted", f"Kept in Mutations: {why}" if why else "Kept in Mutations (Changes).")
        said = f"{name} passed: you kept it. It stays on for good."
    elif what == "keep_original":
        if not flagged:
            raise Refused("Only a gene that mutated from its original has Keep the original.")
        words = ("Do only what the original gene describes. Take out: "
                 + "; ".join(d["item"] for d in (g.checked or {}).get("differences") or []) + ".")
        record(g, "kept_original", by=by, detail="Keep the original: the next run takes out what the "
                                                 "original does not describe.")
        out = mutate(who, g.id, words)
        return {**out, "said": f"A run builds {name} as the original describes; that version "
                               "replaces this one, on trial."}
    elif what == "turn_off":
        if g.state in FAILED:
            raise Refused(f"{name} is already off.")
        switch(False, "turned off")
        said = "Failed: you turned it off"
        move("off", "turned_off", said + ". Its code and history are kept.",
             trial=_ended(g, said, "failed", "you", now), verdict=said)
        _answer_night(who, g, "other", "Turned off in Mutations (Changes); its code stays.")
        said = f"{name} failed: you turned it off. Its code and history are kept."
    elif what == "turn_on":
        if g.state not in ("off", "off_disuse", "rejected"):
            raise Refused(f"{name} is not off.")
        switch(True, "turned on again")
        said = "Passed: you turned it on again"
        move("kept", "turned_on", said + ".", trial=_ended(g, said, "passed", "you", now), verdict=said)
        _answer_night(who, g, "accepted", "Turned on again in Mutations (Changes).")
        said = f"{name} is on again: passed, you turned it on again."
    elif what == "keep_trial":
        # Petar, 19 October 2026: New is what he has not looked at; Keep in trial is his saying it
        # goes on as it is, and it moves to On trial. Nothing about its trial changes.
        if g.state != "trial" and g.state not in REVIEW:
            raise Refused(f"{name} is not on trial; Restart trial starts one.")
        m.MutationsGene.objects.filter(id=g.id, **_whose(who)).update(
            answered_at=now, updated_at=now, reviewed_at=now, reviewed_as="kept_in_trial")
        record(g, "kept_in_trial", by=by, detail="Kept in trial: its trial goes on as it is.",
               data={"channel": channel})
        said = f"{name} stays on trial."
    elif what == "restart":
        switch(True, "trial restarted")
        t = trial_of(g)
        fresh = {"days": t["days"], "needed": t["needed"], "counts": t["counts"]}
        move("trial", "trial_started", f"You restarted its trial: {t['days']} days, "
                                       f"{_needed_words(t)} pass it.",
             trial_started_at=now, extended_at=None, trial=fresh, verdict="")
        said = f"{name} is on, and its trial starts again today: {t['days']} days."
    else:  # pragma: no cover - ANSWERS says what is here
        raise Refused("That is not an answer a gene takes.")
    _poke(who)
    after = m.MutationsGene.objects.get(id=g.id)
    _logged(who, after)
    return {"ok": True, "said": said, "gene": card_of(after, who)}


def _book(who, g, at: float) -> int | None:
    from . import clock, reminders

    try:
        with clock.person(who):
            row = reminders.add(who, kind="remind", title=f"Try {g.name} for ten minutes",
                                what=f"Open it in Mutations: /evolution/mutations/gene/{g.id}",
                                first=datetime.fromtimestamp(at, _zone(who)), about_rouh=True)
        return row.id
    except Exception as exc:  # noqa: BLE001 - said, not hidden
        log.exception("booking %s could not make its reminder", g.id)
        raise Refused(f"Clockwork could not take it: {exc}") from None


def _answer_night(who, g, verdict: str, words: str) -> None:
    """A gene brought in from a night answers that night too, so the next night's run is told,
    as it always was (`nightly_feature.answers_to_carry`)."""
    if g.source != "night" or not g.night_id:
        return
    from . import nightly_feature

    night = _models().NightlyFeatureNight.objects.filter(**_whose(who), id=g.night_id).first()
    if night is None or night.verdict == "rejected":
        return
    nightly_feature.decide(who, night, verdict, words)
    m = _models()
    m.NightlyFeatureNight.objects.filter(id=night.id).update(handed_on=None)
    record(g, "night_answered", by="rouh",
           detail=f"Night {night.number} is answered too, as {verdict}: “{words}” The next night's "
                  "run is told.")
