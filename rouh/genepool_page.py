"""What the Gene Pool's page reads (`public`): this Rouh's place in the Pool in words, its settings, what
it installed, and the Pool's genes beside what is already here.
"""
from __future__ import annotations

from .genepool_bodies import _people_re, people
from .genepool_installing import update_waiting
from .genepool_matching import (INCOMING, INCOMING_NAMES, _here, _installed, from_code, in_pool, incoming,
                                newer_in_pool)
from .genepool_report import USAGE_WORDS, usage_choice, usage_shared
from .genepool_review import MODE_NAMES, MODES, family_state, mode, outgoing
from .genepool_wire import NAME, _m, _when, membership, on


def public(who) -> dict:
    from . import genelog

    org = str(who.org_id)
    mem = membership(org)
    joined = mem is not None and mem.status == "member"
    take = incoming(org)
    G = _m().GeneLogGene
    have = _installed(org) if joined else set()
    # The review list in three numbers, for the Pool's page; the list itself is `review_list`.
    review = {k: 0 for k in ("review", "approved", "sent")}
    names_re = None
    catalogue = (mem.catalogue or {}) if joined else {}
    # bounded: the genes proposed or approved for the Pool, a part of the gene log's few hundred
    for root in G.objects.filter(org_id=org, parent_id__isnull=True, share__in=("proposed", "selected")):
        if root.share == "proposed":
            if in_pool(root, catalogue) is None:
                review["review"] += 1
            continue
        if names_re is None:
            names_re = _people_re(people(org))
        state, _ = family_state(root, outgoing(root, names_re), joined)
        review["review" if state == "changed" else "sent" if state == "sent" else "approved"] += 1
    installed = []
    # bounded: the genes installed from the Pool, each by a person's press or a night's run
    for n in G.objects.filter(org_id=org, origin__in=("pool", "fork"), parent_id__isnull=True).order_by("-made_at"):
        up = update_waiting(n, catalogue) if joined and take != "off" else None
        installed.append({**genelog.node_view(n, who), "pool_origin": n.pool_origin,
                          "update": ({k: up[k] for k in ("name", "sentence", "revisions", "contract_changed")}
                                     if up else None)})
    families, newer = [], []
    here = _here(org) if joined else {}
    for f in (catalogue.get("families") or []) if take != "off" else []:
        local, code = from_code(here, f)
        mine_f = any(nd.get("mine") for nd in f.get("nodes") or [])
        nodes = [{**nd, "here": nd["id"] in have, "in_code": nd["id"] in code and not nd.get("mine")}
                 for nd in f.get("nodes") or []]
        up = newer_in_pool(local, f) if local is not None else None
        families.append({**f, "nodes": nodes, "newer": up,
                         "in_code": ({"gene": local.id, "name": local.name} if local is not None and not mine_f else None)})
        if up is not None:
            newer.append({"family": f.get("id"), "gene": local.id, "name": local.name, **up})
    mine = ((mem.matches or {}).get(str(who.user_id)) if joined and take != "off" else None) or {}
    # A pick kept from before is never a gene this Rouh already has from its code.
    gone = {nd["id"] for f in families for nd in f["nodes"] if nd["in_code"]}
    mine = {**mine, "picks": [p for p in mine.get("picks") or [] if p.get("node") not in gone]}
    return {
        "name": NAME, "on": on(org), "admin": bool(getattr(who, "is_admin", False)),
        "joined": joined,
        "membership": ({"status": mem.status, "name": mem.name, "rouh": mem.rouh_id, "url": mem.url,
                        "key_id": mem.pool_key_id, "joined_words": _when(mem.joined_at, who),
                        "catalogue_words": _when(mem.catalogue_at, who), "error": mem.error,
                        "usage_month": mem.usage_month} if mem else None),
        "born": _born(org), "join": _join_state(org, mem, who),
        "usage": {"chose": usage_choice(who), "shared": usage_shared(org, who), "words": USAGE_WORDS},
        "review": review, "mode": mode(org), "modes": MODES, "mode_names": MODE_NAMES,
        "incoming": take, "incomings": INCOMING, "incoming_names": INCOMING_NAMES,
        "incoming_by": getattr(mem, "incoming_mode_by", "") if mem and take != "manual" else "",
        "incoming_words": _when(getattr(mem, "incoming_mode_at", None), who)
        if mem and take != "manual" and getattr(mem, "incoming_mode_at", None) else "",
        "installed": installed, "families": families,
        "newer": newer, "at_least": (mem.catalogue or {}).get("at_least") if mem else None,
        "matches": {"picks": mine.get("picks") or [], "words": mine.get("words", ""), "model": mine.get("model", ""),
                    "when": _when(mine.get("at"), who)},
    }


def _join_state(org: str, mem, who) -> dict:
    """Where this Rouh stands with the Pool, in words: it joins at its birth, by itself (141-15)."""
    from . import birth

    row = birth.current(org)
    joined = mem is not None and mem.status == "member"
    if joined:
        return {"state": "member", "said": f"In the {NAME} as {mem.name} since {_when(mem.joined_at, who)}."}
    if not on(org):
        return {"state": "off", "said": f"The {NAME} is switched off here (gene_pool, under Other switches in "
                                        "Evolution, Mutations): this Rouh does not join it."}
    if row is None:
        return {"state": "unborn", "said": f"This {birth.INDEPENDENT} is not in the {NAME}. It joins by itself when you connect it "
                                           "to rouh.land, which is its birth."}
    if not row.registry_id:
        return {"state": "independent", "said": f"{row.name} is independent, with no account anywhere. It joins "
                                                f"the {NAME} by itself if you register it on rouh.land."}
    if row.key_dead_at:
        return {"state": "dead", "said": f"rouh.land doesn't recognise {row.name} any more, so it is not in the {NAME}."}
    if mem is not None and mem.status == "left" and mem.public_key == row.daily_public:
        return {"state": "left", "said": f"{row.name} left the {NAME} and does not join it again by itself."}
    err = (mem.error if mem is not None else "") or ""
    return {"state": "joining", "said": f"{row.name} joins the {NAME} by itself"
            + (f", and could not yet: {err} It tries again every hour." if err else ", on its next beat.")}


def _born(org: str) -> dict:
    from . import birth, genes

    row = birth.current(org)
    return {"born": row is not None, "name": row.name if row else "", "registered": bool(row and row.registry_id),
            "route": genes.ANATOMY_ROOT + "/" + genes.SECTIONS["this-rouh"]}
