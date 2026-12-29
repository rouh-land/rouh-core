"""A gene's history, and who hears that it moved.

One event of a gene kept (`record`) and read back, his deciding marked on the version (`reviewed`), and
everything told when a gene changes: the gene log (`_logged`), the person (`_tell`) and Decisions (`_poke`)."""
from __future__ import annotations

import logging

from . import owner
from .evolution_words import EVENTS, TEXT_MOST, _cut, _models, _now, _whose, when_words

log = logging.getLogger("rouh.evolution")


def record(g, kind: str, *, by: str = "rouh", detail: str = "", data: dict | None = None,
           at: float | None = None):
    """One event of a gene's history."""
    if kind not in EVENTS:
        raise ValueError(f"{kind!r} is not a gene event")
    return _models().MutationsGeneEvent.objects.create(
        org_id=g.org_id, user_id=g.user_id, gene_id=g.id, kind=kind, by=_cut(by, 40),
        detail=str(detail or "").strip()[:TEXT_MOST].replace("\u2014", "-"), data=data or {},
        at=at or _now())


def events_of(g, kinds=None) -> list:
    rows = _models().MutationsGeneEvent.objects.filter(org_id=g.org_id, user_id=g.user_id, gene_id=g.id)
    if kinds:
        rows = rows.filter(kind__in=list(kinds))
    return list(rows.order_by("at", "id"))


EVENT_WORDS = {
    "built": "Built", "brought_in": "Brought into Mutations", "released": "Into the morning deck",
    "kept": "Kept", "kept_mutation": "Kept with the mutation", "kept_original": "Keep the original",
    "turned_off": "Turned off", "rejected": "Rejected", "turned_on": "Turned on again",
    "later": "Decide later",
    "mutation_requested": "You asked for a change", "mutation_started": "Mutation started",
    "mutation_changed": "Mutation request changed",
    "mutation_withdrawn": "Mutation request withdrawn", "mutation_built": "Mutation built",
    "mutation_landed": "Mutation landed", "mutation_failed": "Mutation could not be built",
    "booked": "Booked to try", "keep_anyway": "Keep anyway", "removal_queued": "Waiting to be taken out",
    "removal_started": "Taking its code out",
    "removed": "Removed", "replaced": "Replaced by a newer version", "verdict": "Verdict",
    "night_answered": "Night answered", "trial_started": "Trial started",
    "trial_ended": "Trial ended", "trial_changed": "Trial settings changed",
    "seen": "Looked at, left on trial", "offered": "Offered", "taken": "Offer taken",
    "declined": "Offer turned down", "never_offer": "Don't offer this again", "used": "Used",
    "ran": "Ran by itself", "tried": "Tried", "day_question": "Question asked",
    "day_answer": "Question answered"}


def event_view(e, who) -> dict:
    return {"id": e.id, "kind": e.kind, "kind_words": EVENT_WORDS.get(e.kind, e.kind), "by": e.by,
            "detail": e.detail, "at": e.at, "when": when_words(e.at, who), "data": e.data or {}}


def reviewed(who, g, kind: str, at: float | None = None) -> None:
    """Petar decided about this version: it leaves New, and keeps when and which decision."""
    _models().MutationsGene.objects.filter(id=g.id, **_whose(who)).update(
        reviewed_at=at or _now(), reviewed_as=kind)


def _logged(who, g) -> None:
    """The gene log follows Mutations at once (task 98, step 98-16): a gene kept here is kept in
    Rouh's gene log, one turned off is off there, one taken out is taken out. Never raises."""
    from . import genelog

    genelog.mutations_changed(who, g)


def _by_name(who) -> str:
    """Who a switch was turned by, as the switch's history keeps it: the owner's name."""
    found = owner.resolve(who)
    return (found.name if found is not None else "") or "The owner"


def _tell(who, *, title: str, body: str, link: str, key: str) -> None:
    try:
        from . import notices

        notices.post(who, title=title, body=body, link=link, link_label="Open it", kind="rouh",
                     key=key)
    except Exception:  # noqa: BLE001
        log.exception("a gene notice could not be posted")


def _poke(who=None) -> None:
    """Tell Decisions a gene moved. Given whose, its line is brought level at once, so a gene
    answered on its page is off the Decisions page by the time he goes back to it."""
    if who is not None:
        try:
            from . import decisions

            decisions.sync(who, kinds=("genes",))
        except Exception:  # noqa: BLE001
            log.exception("the genes' decisions could not be brought level")
    try:
        from . import decision_desk

        if decision_desk.LIVE is not None:
            decision_desk.LIVE.poke()
    except Exception:  # noqa: BLE001
        log.exception("the decisions desk could not be woken")
