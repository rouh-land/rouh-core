"""The outside services the nightly run signed up for, each with its gene, and the switches no gene has.

The nightly run keeps its own sign-ups in its task's services.md; what is here tells which gene
each was for, so a gene's Card names the services it brought in and its removal cancels them.
(Anatomy, Money, Services is something else: what is paid for, kept by hand, `rouh/services.py`.)
The switches no gene has are Mutations' Other switches."""
from __future__ import annotations

import re

from .evolution_words import Refused, _models, _whose


def _newest(who) -> dict:
    """The newest version of every gene, by its key."""
    newest: dict = {}
    # bounded: one row a version of one person's genes, Tuning asking for at most 20 a night: 407 on 20 December 2026
    for g in _models().MutationsGene.objects.filter(**_whose(who)).order_by("-version", "-id"):
        newest.setdefault(g.key, g)
    return newest


def _words(text: str) -> str:
    return " " + " ".join(re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).split()) + " "


def gene_of_service(row: dict, genes: list, signed: dict) -> object | None:
    """The gene a row of services.md was for: its For column naming the gene's switch, key or
    name, else the night it names when that night built one gene, else the night that counted
    the service with nightly_signup when that night built one gene. None when nothing says."""
    said = _words(row.get("feature", ""))
    if said.strip():
        for g in genes:
            for name in (g.switch, g.switch.replace("_", " ") if g.switch else "", g.key, g.name):
                if name and _words(name) in said:
                    return g
        night = re.search(r"\bnight (\d+)\b", said)
        if night:
            built = [g for g in genes if g.night == int(night.group(1))]
            if len(built) == 1:
                return built[0]
    night_id = signed.get(_words(row.get("service", "")).strip())
    if night_id:
        built = [g for g in genes if g.night_id == night_id]
        if len(built) == 1:
            return built[0]
    return None


def _signed_up(who) -> dict:
    """Every service a night counted with nightly_signup, by its name, to the night's id."""
    # bounded: one row a sign-up, at most two a night
    return {_words(name).strip(): night for name, night in _models().NightlyFeatureService.objects
            .filter(**_whose(who)).order_by("at").values_list("service", "night_id")}


def with_genes(who, rows: list[dict]) -> list[dict]:
    """Rows of services.md, each with the gene it was for when that can be told (`gene`,
    `gene_name`, `gene_key`)."""
    genes = list(_newest(who).values())
    signed = _signed_up(who) if rows else {}
    out = []
    for row in rows:
        g = gene_of_service(row, genes, signed)
        out.append({**row, "gene": g.id if g else None, "gene_name": g.name if g else "",
                    "gene_key": g.key if g else ""})
    return out


def services_of(who, g) -> list[dict]:
    """The outside services a gene brought in, as services.md has them."""
    from . import nightly_feature

    return [r for r in with_genes(who, nightly_feature.service_rows()[1]) if r["gene_key"] == g.key]


def _gene_switches(who) -> set:
    """Every switch a gene has: a gene in Mutations, or a gene of the gene log - a manifest's, or one
    the gene map gives it (`rouh/genes/owners.json`) - which is turned on its own page there."""
    m = _models()
    # bounded: the switch names alone, one short column, one for each gene that has one
    out = set(m.MutationsGene.objects.filter(**_whose(who)).exclude(switch="").values_list("switch", flat=True))
    # bounded: the switch names alone, one short column, one for each gene that has one
    out |= set(m.GeneLogGene.objects.filter(org_id=str(who.org_id)).exclude(switch="")
               .exclude(status__in=("removed", "rejected")).values_list("switch", flat=True))
    return out


def other_switches(who) -> list[dict]:
    """Every feature switch no gene has: Rouh's own and any shared gene's, listed under Other
    switches. A gene's own switch is on its row in Mutations, or on its page in the gene log."""
    from . import switches

    theirs = _gene_switches(who)
    # bounded: two short columns, one row a night, one person's
    numbers = dict(_models().NightlyFeatureNight.objects.filter(**_whose(who)).values_list("id", "number"))
    return [{**w, "night": numbers.get(w["night"])} for w in switches.listing(str(who.org_id))
            if w["name"] not in theirs]


def set_switch(who, name, on: bool) -> dict:
    """One switch no gene has, on or off. A gene's switch is refused: it is turned on and off
    on the gene, where Keep and Turn off also start and end its trial."""
    from . import switches

    try:
        key = switches.clean(name)
    except switches.Refused as exc:
        raise Refused(str(exc)) from None
    g = (_models().MutationsGene.objects.filter(**_whose(who), switch=key)
         .order_by("-version", "-id").first())
    if g is not None:
        raise Refused(f"{key} is the switch of {g.name}, a gene in Mutations: turn it on or off on "
                      "its row or its card.")
    if not _models().FeatureSwitch.objects.filter(org_id=str(who.org_id), name=key).exists():
        raise Refused(f"There is no switch called {key}.")
    by = (getattr(who, "name", "") or getattr(who, "email", "") or "a person") + ", in Mutations (Changes)"
    got = switches.set_on(key, bool(on), by=by[:80], org_id=str(who.org_id))
    return {"ok": True, "said": f"{got['title'] or got['name']} is {'on' if got['on'] else 'off'}.",
            "switches": other_switches(who)}
