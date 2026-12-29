"""Kept genes offered at their moment, inside limits kept here and not by the model."""
from __future__ import annotations

import logging

from .evolution_events import events_of, record
from .evolution_words import IN_ROUH, OFFERS_A_DAY, TRIES, _day_of, _gene, _models, _now, _whose

log = logging.getLogger("rouh.evolution")


def _offers_today(who, now: float) -> int:
    start = _day_of(now, who).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    return _models().MutationsGeneEvent.objects.filter(**_whose(who), kind="offered", at__gte=start).count()


def offerable(who, now: float | None = None) -> list:
    """Kept ask-for-it genes Rouh may offer when their moment comes, inside the limits."""
    m = _models()
    now = now or _now()
    out = []
    # bounded: one person's genes on now, that are asked for and have a moment; Tuning asks for at most 20 a night of every kind
    for g in m.MutationsGene.objects.filter(**_whose(who), state__in=IN_ROUH, kind="ask_for").exclude(moment=""):
        evs = events_of(g, ("offered", "taken", "never_offer", "used"))
        if any(e.kind == "never_offer" for e in evs):
            continue
        since_take = [e for e in evs if e.at > max([x.at for x in evs if x.kind == "taken"] or [0])]
        if sum(1 for e in since_take if e.kind == "offered") >= TRIES:
            continue
        if g.state == "kept" and g.verdict.startswith("Learned"):
            continue  # learned: Rouh stops offering it
        out.append(g)
    return out


def offers_block(who) -> str:
    """The lines Rouh's instructions get about offering kept genes, or "" when there is none or
    today's offers are used up."""
    try:
        now = _now()
        made = _offers_today(who, now)
        if made >= OFFERS_A_DAY:
            return ""
        genes = offerable(who, now)
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("the genes on offer could not be read")
        return ""
    if not genes:
        return ""
    lines = [f"Genes on offer (Mutations): genes the person kept and may not remember yet. "
             f"When a moment named below comes up in what they are doing, offer that gene in one "
             f"line at the very end of your answer, never in the middle of a task or while they are "
             f"dictating; then call gene_offer with what happened (offered, taken, declined, never). "
             f"At most {OFFERS_A_DAY} offers a day, {made} made today. Offer a gene only at its "
             f"moment; when nothing below fits, say nothing about genes."]
    for g in genes:
        lines.append(f"- “{g.name}” (gene {g.id}): {g.moment}" + (f" How: {g.words}" if g.words else ""))
    return "\n".join(lines)


def offer(who, gene_id, what: str) -> str:
    """gene_offer: an offer made, taken, turned down or never to be made again, inside the
    limits, which are kept here and not by the model."""
    if what not in ("offered", "taken", "declined", "never"):
        return "what is offered, taken, declined or never."
    g = _gene(who, gene_id)
    if g is None:
        return "There is no such gene in Mutations (Changes)."
    now = _now()
    if what == "offered":
        if g.id not in {x.id for x in offerable(who, now)}:
            return (f"{g.name} is not to be offered now: it is not kept, was offered {TRIES} times "
                    "without being taken, or ‹he› asked never to be offered it. Do not offer it.")
        if _offers_today(who, now) >= OFFERS_A_DAY:
            return f"That would be more than {OFFERS_A_DAY} offers today. Do not offer it."
        record(g, "offered", by="chat")
        return f"Noted: {g.name} was offered."
    kind = {"taken": "taken", "declined": "declined", "never": "never_offer"}[what]
    record(g, kind, by="chat")
    if kind == "taken":
        return f"Noted: {g.name} was taken, which counts as using it. Now do what it does."
    if kind == "never_offer":
        return f"Noted: {g.name} is never offered again. Say so in a few words."
    return f"Noted: {g.name} was turned down."
