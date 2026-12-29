"""Mutations as the page reads it: the lists, one gene's own page, and the search."""
from __future__ import annotations

import logging

from .evolution_events import event_view, events_of
from .evolution_night import mutated_for_night
from .evolution_offers import offerable
from .evolution_registering import _norm
from .evolution_services import other_switches, services_of
from .evolution_trials import trial_view
from .evolution_use import evidence, has_use_signal
from .evolution_views import answer_lines, card_of, mutation_view, state_name, switches_read_once, view_of
from .evolution_words import DECIDING, KINDS, KIND_NAMES, KIND_SAID, _gene, _models, _now, _whose, when_words

log = logging.getLogger("rouh.evolution")


def waiting(who) -> list:
    """Genes waiting on the person's answer, for Decisions: none since 18 October 2026, when every
    gene became on by default and its trial decides by itself ("run automatically without my
    inputs"). Kept so Decisions' lines from before are settled (`decision_sources.GeneSource`)."""
    return []


def mutations(who) -> dict:
    """Mutations: every gene's newest version in one of five lists, New, On trial, Passed,
    Rejected and Not used (Failed until 27 October 2026, fr_c1aa7f60359d) (Petar, 18 October 2026: "there are genes in trial and genes out of trial. That should
    be clear division and screens"; 19 October 2026: "I need things to land in a new section that
    will be the default tab"). A row in New carries its answers' lines, as it is answered there."""
    with switches_read_once():
        return _mutations(who)


def _mutations(who) -> dict:
    m = _models()
    # bounded: one row a version of one person's genes, Tuning asking for at most 20 a night: 407 on 20 December 2026
    genes = list(m.MutationsGene.objects.filter(**_whose(who)).order_by("-night", "-version", "id"))
    # One row a gene: its newest version, with the versions before it inside that row, newest
    # first, opened only when asked for (fr_722cb872802b). Each list and count is of those rows.
    family: dict = {}
    for g in genes:
        family.setdefault(g.key, []).append(g)
    views = {"new": [], "trial": [], "passed": [], "rejected": [], "unused": []}
    for g in genes:
        kin = sorted(family[g.key], key=lambda x: (x.version, x.id), reverse=True)
        if kin[0].id != g.id:
            continue
        v = view_of(g, who)
        v["older"] = [view_of(x, who) for x in kin[1:]]
        if v["group"] == "new":
            v["answers"] = answer_lines(g)
        if v["group"] in views:
            views[v["group"]].append(v)
    back = {g.id for g in genes if g.state == "kept" and (g.trial or {}).get("by") == "rule"}
    # Every change Petar asked for that is not finished with: waiting to start or being built.
    # bounded: one person's own requests not finished yet, each typed by hand
    pending = [v for v in (mutation_view(r, who) for r in m.GeneMutation.objects.filter(
        **_whose(who), status__in=("requested", "building")).order_by("id"))]
    return {"views": views, "requests": pending, "mutated": mutated_for_night(who),
            "counts": {"new": len(views["new"]), "trial": len(views["trial"]),
                       "out": len(views["passed"]) + len(views["rejected"]) + len(views["unused"]),
                       "passed": len(views["passed"]), "rejected": len(views["rejected"]),
                       "unused": len(views["unused"]),
                       # Brought back on by his rule of 19 December 2026 (`bring_back`), said over the lists.
                       "brought_back": sum(1 for v in views["passed"] if v["id"] in back)},
            "switches": other_switches(who), "unasked": _unasked(who),
            "kinds": [{"id": k, "name": KIND_NAMES[k], "said": KIND_SAID[k]} for k in KINDS]}


def _unasked(who) -> list[dict]:
    """A brand-new gene nobody asked for, that Mutations holds no card of: one line each (GENES.md,
    "Every file belongs to a gene"). Petar, 19 October 2026: no yes or no for it, only what it is."""
    from . import genelog

    try:
        return genelog.unasked(str(who.org_id))
    except Exception:  # noqa: BLE001 - the list draws without them
        log.exception("the genes nobody asked for could not be read")
        return []


def gene_page(who, gene_id) -> dict | None:
    """One gene, for its own page: its card, mutations and lineage, decisions, questions, learning."""
    m = _models()
    g = _gene(who, gene_id)
    if g is None:
        return None
    # bounded: one gene's versions
    family = list(m.MutationsGene.objects.filter(**_whose(who), key=g.key).order_by("version"))
    events = [event_view(e, who) for e in events_of(g)]
    # bounded: one gene's questions, each typed by hand
    asked = list(m.GeneQuestion.objects.filter(**_whose(who), gene_id=g.id).order_by("at", "id"))
    topics: dict[int, list] = {}
    for q in asked:
        topics.setdefault(q.topic, []).append({"id": q.id, "question": q.question, "answer": q.answer,
                                               "when": when_words(q.at, who)})
    since = g.trial_started_at or (_now() - 7 * 86400)
    ev = evidence(g, since)
    learning = {
        "moment": g.moment, "words": g.words, "rhythm": g.rhythm,
        "signal": has_use_signal(g),
        "trial": trial_view(g, who, ev if g.trial_started_at else None),
        "uses": [{**e, "when": when_words(e["at"], who)} for e in ev][-40:],
        "learned": (g.trial or {}).get("outcome") == "learned" or (g.verdict or "").startswith("Learned"),
        "offerable": g.kind == "ask_for" and any(x.id == g.id for x in offerable(who)),
    }
    try:
        brought = services_of(who, g)
    except Exception:  # noqa: BLE001 - the card is drawn without them, and the log says why
        log.exception("the services gene %s brought in could not be read", g.id)
        brought = []
    # bounded: one gene's own requests, each typed by hand
    return {
        "card": card_of(g, who),
        "services": brought,
        "versions": [{"id": x.id, "version": x.version, "state": x.state,
                      "state_name": state_name(x), "night": x.night,
                      "sentence": x.sentence, "check": (x.checked or {}).get("status", "unchecked"),
                      "current": x.id == g.id} for x in family],
        "mutations": [mutation_view(r, who) for r in m.GeneMutation.objects.filter(
            **_whose(who), gene_id__in=[x.id for x in family]).order_by("id")],
        "decisions": [e for e in events if e["kind"] in DECIDING],
        "events": events,
        "topics": [{"topic": t, "turns": turns} for t, turns in topics.items()],
        "learning": learning,
        "decision": _decision_of(who, g),
    }


def _decision_of(who, g) -> dict | None:
    """The line in Decisions this gene waits in, for its card to open (fr_fa2525969751), or
    None when it waits in none. Never raises: the card is drawn without it."""
    from . import decisions

    if not any(x.id == g.id for x in waiting(who)):
        return None
    try:
        d = decisions.for_source(who, "genes", f"g{g.id}")
    except Exception:  # noqa: BLE001 - the card is drawn without its link, and the log says why
        log.exception("the decision gene %s waits in could not be read", g.id)
        return None
    if not d or d.get("status") in decisions.DONE:
        return None
    return {"id": d["id"], "number": d.get("number"), "title": d.get("title") or ""}


def find_gene(who, words: str) -> list:
    """Genes whose name, sentence or key carry every word: for Mutations' search."""
    asked = _norm(words)
    out = []
    # bounded: one row a version of one person's genes, Tuning asking for at most 20 a night: 407 on 20 December 2026
    for g in _models().MutationsGene.objects.filter(**_whose(who)):
        hay = " ".join(_norm(f"{g.name} {g.sentence} {g.key} {g.place} {KIND_NAMES.get(g.kind, '')}"))
        if all(w in hay for w in asked):
            out.append(g)
    return out
