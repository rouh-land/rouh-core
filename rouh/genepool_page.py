"""What the Gene Pool's pages read: this Rouh's place in the Pool in words, its settings and what it
installed (`public`), the Pool's genes beside what is already here, a page at a time (`genes_page`), and
one of them whole (`gene_family`).
"""
from __future__ import annotations

from . import genepool_kept
from .genepool_installing import update_waiting
from .genepool_matching import (INCOMING, INCOMING_NAMES, _contract_key, _here, _installed, _updated, from_code,
                                in_pool, incoming, newer_in_pool)
from .genepool_report import USAGE_WORDS, usage_choice, usage_shared
from .genepool_review import MODE_NAMES, MODES, mode
from .genepool_wire import NAME, _m, _when, lean_membership, on

#: How many of the Pool's genes a list shows at first, and more at each press of Show more.
PAGE = 40


def public(who) -> dict:
    """Where this Rouh stands with the Pool, its two settings, what waits and what is installed. The
    Pool's genes themselves are `genes_page` and `gene_family`."""
    from . import genelog

    org = str(who.org_id)
    mem = lean_membership(org)
    joined = mem is not None and mem.status == "member"
    take = incoming(org)
    G = _m().GeneLogGene
    # The review list in three numbers, for the Pool's page; the list itself is `review_list`.
    review = genepool_kept.review_counts(org, joined)
    # bounded: the genes proposed for the Pool, a part of the gene log's few hundred
    proposed = list(G.objects.filter(org_id=org, parent_id__isnull=True, share="proposed").only("id", "key", "manifest"))
    if review["review"] is not None and proposed:
        others = _others(genepool_kept.shelf(mem)) if joined else {}
        review["review"] += sum(in_pool(root, others) is None for root in proposed)
    installed = []
    # bounded: the genes installed from the Pool, each by a person's press or a night's run
    mine = list(G.objects.filter(org_id=org, origin__in=("pool", "fork"), parent_id__isnull=True).order_by("-made_at"))
    asked = {(n.pool_origin or {}).get("node") for n in mine}
    there = ({nd["id"]: nd for f in genepool_kept.shelf(mem)["families"] for nd in f["nodes"] if nd["id"] in asked}
             if mine and joined and take != "off" else {})
    for n in mine:
        nd = there.get((n.pool_origin or {}).get("node"))
        up = update_waiting(n, {"families": [{"nodes": [nd]}]}) if nd is not None else None
        installed.append({**genelog.node_view(n, who), "pool_origin": n.pool_origin,
                          "update": ({k: up[k] for k in ("name", "sentence", "revisions", "contract_changed")}
                                     if up else None)})
    return {
        "name": NAME, "on": on(org), "admin": bool(getattr(who, "is_admin", False)),
        "joined": joined,
        "membership": ({"status": mem.status, "name": mem.name, "rouh": mem.rouh_id, "url": mem.url,
                        "key_id": mem.pool_key_id, "joined_words": _when(mem.joined_at, who),
                        "catalogue_words": _when(mem.catalogue_at, who), "error": mem.error,
                        "usage_month": mem.usage_month} if mem else None),
        "born": _born(org), "join": _join_state(org, mem, who),
        "usage": {"chose": usage_choice(who), "shared": usage_shared(org, who), "words": USAGE_WORDS},
        # `again` while they are being counted behind this answer: the page asks again.
        "review": review, "mode": mode(org), "modes": MODES, "mode_names": MODE_NAMES,
        "incoming": take, "incomings": INCOMING, "incoming_names": INCOMING_NAMES,
        "incoming_by": getattr(mem, "incoming_mode_by", "") if mem and take != "manual" else "",
        "incoming_words": _when(getattr(mem, "incoming_mode_at", None), who)
        if mem and take != "manual" and getattr(mem, "incoming_mode_at", None) else "",
        "installed": installed,
    }


def _others(short: dict) -> dict:
    """The families only other Rouhs gave: the ones `in_pool` can find a gene of this Rouh's in."""
    return {"families": [f for f in short["families"] if f["identity"] and not any(nd.get("mine") for nd in f["nodes"])]}


def _newer(org: str, short: dict, here: dict) -> dict:
    """The families of which another Rouh gave a newer version than this Rouh's code has, by id:
    (this Rouh's gene, what `newer_in_pool` says). Their contracts are read together."""
    maybe = {}
    for f in short["families"]:
        local, _ = from_code(here, f)
        if local is not None and any(_updated(nd) > (local.changed_at or local.made_at or 0)
                                     for nd in f["nodes"] if not nd.get("mine")):
            maybe[f["id"]] = (local, f)
    if not maybe:
        return {}
    roots = [local.id for local, _ in maybe.values()]
    # Whose contract is the very same is settled by the hash the log keeps; only the rest are read whole.
    theirs = {nd["_sha"]: nd["_key"] for _, f in maybe.values() for nd in f["nodes"]}
    have: dict = {r: set() for r in roots}
    rows = _m().GeneLogGene.objects.filter(org_id=org).filter(root_id__in=roots)
    other = set()
    # bounded: the hashes of the genes the Pool has something newer of
    for root, sha in rows.values_list("root_id", "contract_sha").distinct():
        if sha in theirs:
            have[root].add(theirs[sha])
        elif sha in _KEYS:
            have[root].add(_KEYS[sha])
        else:
            other.add(sha)
    if other:
        # bounded: only the contracts not met before in this process
        for root, sha, contract in rows.filter(contract_sha__in=other).values_list("root_id", "contract_sha", "contract"):
            _KEYS[sha] = _contract_key(contract)
            have[root].add(_KEYS[sha])
    out = {}
    for fid, (local, f) in maybe.items():
        up = newer_in_pool(local, f, have[local.id])
        if up is not None:
            out[fid] = (local, up)
    return out


#: A contract's hash in the gene log against its hash as the Pool keeps it (`_contract_key`).
_KEYS: dict[str, str] = {}


def genes_page(who, words: str = "", start: int = 0) -> dict:
    """The Pool's genes a page at a time, those with `words` in them, and, with the first page, what a
    model picked for this person and what is newer there than here."""
    org = str(who.org_id)
    mem = lean_membership(org)
    joined = mem is not None and mem.status == "member"
    if not joined or incoming(org) == "off":
        return {"rows": [], "found": 0, "total": 0, "next": None, "newer": [], "matches": _picks(who, mem, None, {})}
    short = genepool_kept.shelf(mem)
    here, have = _here(org), _installed(org)
    newer = _newer(org, short, here)
    q = " ".join(str(words or "").lower().split())
    found = [f for f in short["families"] if not q or any(
        q in f"{nd.get('name') or ''} {nd.get('sentence') or ''} {nd.get('giver') or ''}".lower() for nd in f["nodes"])]
    start = max(0, start)
    rows = []
    for f in found[start:start + PAGE]:
        local, _ = from_code(here, f)
        nodes = f["nodes"]
        root = nodes[0] if nodes else {}
        mine = any(nd.get("mine") for nd in nodes)
        rows.append({"id": f["id"], "name": f["name"], "mine": mine, "here": any(nd["id"] in have for nd in nodes),
                     "in_code": local is not None and not mine, "newer": newer[f["id"]][1]["giver"] if f["id"] in newer else "",
                     "nodes": len(nodes), "sentence": root.get("sentence") or "", "giver": root.get("giver") or "",
                     "signals": f["signals"]})
    out = {"rows": rows, "found": len(found), "total": len(short["families"]),
           "next": start + PAGE if start + PAGE < len(found) else None}
    if start == 0:
        out["newer"] = [{"family": fid, "gene": local.id, "name": local.name, **up} for fid, (local, up) in newer.items()]
        out["matches"] = _picks(who, mem, short, here)
    return out


def _picks(who, mem, short: dict | None, here: dict) -> dict:
    """What a model picked for this person, each with the names its line shows. A pick kept from
    before is never a gene this Rouh already has from its code, or one the Pool no longer has."""
    mine = ((mem.matches or {}).get(str(who.user_id)) if short is not None else None) or {}
    picks = []
    families = {f["id"]: f for f in short["families"]} if mine.get("picks") else {}
    for p in mine.get("picks") or []:
        f = families.get(p.get("family"))
        if f is None:
            continue
        nd = next((x for x in f["nodes"] if x["id"] == p.get("node")), None)
        if nd is not None and not nd.get("mine") and nd["id"] in from_code(here, f)[1]:
            continue
        picks.append({**p, "family_name": f["name"], "node_name": (nd or {}).get("name") or "",
                      "sentence": (nd or {}).get("sentence") or "", "relation": (nd or {}).get("relation") or "root"})
    return {"picks": picks, "words": mine.get("words", ""), "model": mine.get("model", ""),
            "when": _when(mine.get("at"), who)}


def gene_family(who, family_id: str) -> dict:
    """One of the Pool's genes: its family whole, beside what this Rouh has of it. `family` is None
    when the Pool no longer has it or its genes are not shown here."""
    org = str(who.org_id)
    mem = lean_membership(org)
    if mem is None or mem.status != "member" or incoming(org) == "off":
        return {"family": None, "at_least": None}
    f = genepool_kept.family_whole(mem, str(family_id or ""))
    at_least = genepool_kept.shelf(mem).get("at_least")
    if f is None:
        return {"family": None, "at_least": at_least}
    here, have = _here(org), _installed(org)
    local, code = from_code(here, f)
    mine = any(nd.get("mine") for nd in f.get("nodes") or [])
    return {"at_least": at_least, "family": {
        **f, "nodes": [{**nd, "here": nd["id"] in have, "in_code": nd["id"] in code and not nd.get("mine")}
                       for nd in f.get("nodes") or []],
        "newer": newer_in_pool(local, f) if local is not None else None,
        "in_code": {"gene": local.id, "name": local.name} if local is not None and not mine else None}}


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
