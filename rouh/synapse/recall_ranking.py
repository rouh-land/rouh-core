"""Which of what a search found the walk starts from (`recall.run`): the fused list put in a silo's or a
decision model's order, the people a question names, diversity, and the seeds themselves.

Moved whole out of `recall.py`, which calls it and keeps every one of these names. Nothing here writes
to the database: a step's own record (`st`) is filled in, and the trace is handed on to the model's calls."""
from __future__ import annotations

import math
import operator
import time

from . import ai, datasets, db, people, personrefs, search, taskrefs, text as tx
from .walk import facts_of


def _mmr(cands: list[dict], vectors: dict, take: int, lam: float) -> tuple[list[dict], list[dict]]:
    """Maximal marginal relevance over the fused list (D47).

    Each vector is made unit length once, and each candidate keeps its highest similarity to what is
    chosen so far, so a round compares the pool with the one item just chosen and nothing else: pool
    times seeds products, where comparing with every chosen item each round took 1.5 seconds of every
    pack (measured on Rouh inbox, 4 October 2026)."""
    chosen, log = [], []
    pool = list(cands)
    best = max((c["rrf"] for c in pool), default=1.0) or 1.0
    unit = {}
    for c in pool:
        v = vectors.get(c["item_id"])
        if v:
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            unit[c["item_id"]] = [x / n for x in v]
    red: dict = {c["item_id"]: None for c in pool}
    while pool and len(chosen) < take:
        scored = []
        for c in pool:
            rel = c["rrf"] / best
            r = red[c["item_id"]] or 0.0
            scored.append((lam * rel - (1 - lam) * r, rel, r, c))
        scored.sort(key=lambda t: -t[0])
        m, rel, r, c = scored[0]
        chosen.append(c)
        log.append({"id": c["item_id"], "relevance": round(rel, 4), "redundancy": round(r, 4), "mmr": round(m, 4)})
        pool.remove(c)
        just = unit.get(c["item_id"])
        for o in pool:
            u = unit.get(o["item_id"])
            # An item with no vector is as unlike everything as can be counted: 0.
            sim = sum(map(operator.mul, u, just)) if (u and just) else 0.0
            if red[o["item_id"]] is None or sim > red[o["item_id"]]:
                red[o["item_id"]] = sim
    return chosen, log


def _by_rank(cands: list[dict], take: int) -> tuple[list[dict], list[dict]]:
    """The fused list's first `take`, as `_mmr` gives them at a weight of 1.0, with the same log."""
    chosen = cands[:take]
    best = max((c["rrf"] for c in chosen), default=1.0) or 1.0
    return chosen, [{"id": c["item_id"], "relevance": round(c["rrf"] / best, 4), "redundancy": 0.0,
                     "mmr": round(c["rrf"] / best, 4)} for c in chosen]


def _context_seeds(ds: dict, ctx: dict, asker: str) -> list[dict]:
    """D56's fixed order for a background pack about an incoming item."""
    meta = ctx.get("meta") or {}
    sender = tx.address_of(meta.get("from") or "")
    # Claims name people as the X-ray writes them, by first name (`who`, `to`).
    me = datasets.me_word(ds)
    them = datasets.principal(sender[0]) if sender[0] else ""
    who = people.find_address(ds, meta.get("from") or "") if meta.get("from") else None
    out = []
    # 1. Open asks and promises between the sender and the owner.
    if them:
        for r in db.rows("SELECT id, title, xray FROM synapse.item WHERE dataset_id = %s AND deleted_at IS NULL "
                         "AND xray IS NOT NULL AND kind NOT IN ('layer', 'dream') AND id <> %s ORDER BY said_at DESC LIMIT 300",
                         (ds["id"], ctx["id"])):
            for c in (r.get("xray") or {}).get("claims") or []:
                named = set(c.get("who") or []) | set(c.get("to") or [])
                if c.get("k") in ("ask", "promise") and c.get("open") and them in named and me in named:
                    out.append({"id": r["id"], "R": 1.0, "why": "an open ask or promise between them (D56, 1)"})
                    break
    # 2. Recent threads on the same subjects: thread layers about the same topics.
    topics = [r["dst"] for r in db.rows("SELECT dst FROM synapse.link WHERE dataset_id = %s AND src = %s AND type = 'about'",
                                        (ds["id"], ctx["id"]))]
    if topics:
        for r in db.rows("SELECT DISTINCT i.id FROM synapse.item i JOIN synapse.link l ON l.dataset_id = i.dataset_id "
                         "AND l.src = i.id WHERE i.dataset_id = %s AND i.kind = 'layer' AND i.meta->>'layer' = 'thread' "
                         "AND i.deleted_at IS NULL AND l.type = 'built_from' AND l.dst IN (SELECT src FROM synapse.link "
                         "WHERE dataset_id = %s AND type = 'about' AND dst = ANY(%s::uuid[])) LIMIT 6",
                         (ds["id"], ds["id"], topics)):
            out.append({"id": r["id"], "R": 0.9, "why": "a recent thread on the same subject (D56, 2)"})
        # 3. What we know about the subject: topic layers.
        for r in db.rows("SELECT DISTINCT i.id FROM synapse.item i JOIN synapse.link l ON l.dataset_id = i.dataset_id "
                         "AND l.src = i.id WHERE i.dataset_id = %s AND i.kind = 'layer' AND i.deleted_at IS NULL "
                         "AND l.type = 'about' AND l.dst = ANY(%s::uuid[]) LIMIT 6", (ds["id"], topics)):
            out.append({"id": r["id"], "R": 0.85, "why": "a topic layer for the same subject (D56, 3)"})
    # 4. Their profile.
    if who:
        for r in db.rows("SELECT i.id FROM synapse.item i JOIN synapse.link l ON l.dataset_id = i.dataset_id AND l.src = i.id "
                         "WHERE i.dataset_id = %s AND i.kind = 'layer' AND i.meta->>'layer' = 'profile' AND l.dst = %s "
                         "AND i.deleted_at IS NULL", (ds["id"], who["id"])):
            out.append({"id": r["id"], "R": 0.8, "why": "the sender's profile (D56, 4)"})
    seen, uniq = set(), []
    for x in out:
        if x["id"] not in seen:
            seen.add(x["id"])
            uniq.append(x)
    readable = {r["id"] for r in db.rows(
        f"SELECT i.id FROM synapse.item i WHERE i.dataset_id = ANY(synapse.scope(%s)) AND i.id = ANY(%s::uuid[]) "
        f"AND {search.readable_rule_sql('i')}",
        (ds["id"], list(seen) or ["00000000-0000-0000-0000-000000000000"], search.readers_for(asker),
         search.readers_for(asker)))}
    return [x for x in uniq if x["id"] in readable]


def _asked_about(ds: dict, ctx: dict, asker: str) -> dict | None:
    """The item a live question is asked about, when the asker may read it: its id and title."""
    row = db.row(
        f"SELECT i.id, i.title FROM synapse.item i WHERE i.dataset_id = ANY(synapse.scope(%s)) AND i.id = %s::uuid "
        f"AND i.deleted_at IS NULL AND i.kind <> 'rule' AND {search.readable_sql('i')}",
        (ds["id"], str(ctx["id"]), search.readers_for(asker)))
    return {"id": str(row["id"]), "title": " ".join(str(row.get("title") or "").split())[:200]} if row else None


def _silo_first(ds: dict, fused: list[dict], prefer: str) -> tuple[list[dict], dict]:
    """The fused list with the items of one silo first, then those in no silo, then the rest, each group in
    its own order: nothing is dropped, so the rest is still there when it helps (`rouh/silos.py`)."""
    have = {r["id"]: list(r["silos"] or []) for r in db.rows(
        "SELECT id, silos FROM synapse.item WHERE dataset_id = ANY(synapse.scope(%s)) AND id = ANY(%s::uuid[])",
        (ds["id"], [f["item_id"] for f in fused]))}

    def rank(f) -> int:
        got = have.get(f["item_id"], [])
        return 0 if prefer in got else 1 if not got else 2

    ordered = sorted(fused, key=rank)
    counts = {"first": 0, "not_known": 0, "other_silos": 0}
    for f in fused:
        counts[("first", "not_known", "other_silos")[rank(f)]] += 1
    return ordered, {"silo": prefer, **counts,
                     "note": "Items of that silo come first, then the ones in no silo, then the rest; none is dropped."}


def _boost_ids(ds: dict, ctx: dict | None) -> set:
    """Items in the context's task, or from its sender (D48)."""
    if not ctx:
        return set()
    ids = set()
    targets = [r["dst"] for r in db.rows("SELECT dst FROM synapse.link WHERE dataset_id = %s AND src = %s AND "
                                         "type IN ('in', 'from', 'in_thread')", (ds["id"], ctx["id"]))]
    if targets:
        for r in db.rows("SELECT src FROM synapse.link WHERE dataset_id = %s AND dst = ANY(%s::uuid[]) AND "
                         "type IN ('in', 'from', 'in_thread')", (ds["id"], targets)):
            ids.add(r["src"])
        ids |= set(targets)
    return ids


def _seed_rerank(ds, question, fused, s, trace, owner) -> tuple[list[dict], dict]:
    cands = fused[:int(s.rerank_candidates)]
    facts = facts_of(ds["id"], [c["item_id"] for c in cands])
    hosted_ok = [c for c in cands if (facts.get(c["item_id"]) or {}).get("sensitivity") == "normal"]
    rest = [c for c in cands if c not in hosted_ok]
    info = {"candidates": len(cands), "normal": len(hosted_ok), "shape": s.rerank_shape}
    ranking = []
    lists = []
    for group, ceiling in ((hosted_ok, "normal"), (rest, "private")):
        if not group:
            continue
        state = f"QUESTION: {question}\n\nCANDIDATES:\n" + "\n".join(
            tx.compact(i + 1, facts[c["item_id"]], raw_chars=200) for i, c in enumerate(group) if c["item_id"] in facts)
        if s.rerank_shape == "choice":
            got = ai.decide("seed_rerank", state, [ai.Choice("best", "Which candidate helps most to answer the question?",
                                                             [f"[{i + 1}]" for i in range(len(group))])],
                            ceiling=ceiling, settings=s, trace=trace, live=True, items=[c["item_id"] for c in group],
                            owner=owner)
            probs = ((got.get("answers") or {}).get("best") or {}).get("probabilities") or {}
            scores = [(probs.get(f"[{i + 1}]", 0.0), c) for i, c in enumerate(group)]
        else:
            got = ai.decide_many("seed_rerank", state, [ai.Noul(f"c{i + 1}", f"Does [{i + 1}] help answer the question?")
                                                        for i in range(len(group))],
                                 per_call=int(s.rerank_per_call), ceiling=ceiling, settings=s, trace=trace, live=True,
                                 items=[c["item_id"] for c in group], owner=owner)
            scores = [(((got.get("answers") or {}).get(f"c{i + 1}") or {}).get("p_yes"), c) for i, c in enumerate(group)]
        lists.append({k: v for k, v in got.items() if k not in ("questions", "answers")})
        for p, c in scores:
            if p is not None:
                c["p_rerank"] = round(p, 4)
                ranking.append((p, c["item_id"]))
    ranking.sort(key=lambda t: -t[0])
    info["calls"] = lists
    info["ranked"] = len(ranking)
    if not ranking:
        info["fallback"] = "no decision scores came back, so the seeds are fused from words and meaning alone (D69)"
        return fused, info
    fused = search.add_list(fused, [r[1] for r in ranking], "decision", float(s.rrf_k))
    return fused, info


def _named_people(ds, question, fused, details, s, qvec, qmodel, asker) -> dict:
    """The people the question names, and their own mails, to be seeds besides the search's (attempt 30)."""
    began = time.time()
    who = personrefs.named(ds, question, fused, details, me=people.me(ds))
    readers = search.readers_for(asker)
    mails = personrefs.their_mails(ds, who["people"], qvec, readers=readers,
                                   take=int(s.person_mails), model=qmodel) if who["people"] else []
    # Mails that name them, written by and to others: an introduction, a hand-over (attempt 37).
    naming = personrefs.naming_mails(ds, who["people"], qvec, readers=readers, take=int(s.person_named_mails),
                                     model=qmodel, skip=[m["item_id"] for m in mails]) if who["people"] else []
    for m in naming:
        m["named"] = True
    return {"people": who["people"], "mails": mails + naming, "ms": int((time.time() - began) * 1000)}


def choose_seeds(ds: dict, ctx: dict | None, *, mode: str, s, fused: list[dict], their: list[dict], named: list[dict],
                 asked_about: dict | None, qvec, qmodel: str | None, asker: str, st) -> list[dict]:
    """The walk's seeds, best first: the search's (`_by_rank`, or `_mmr` with diversity on), then the named
    people's mails (`their`) and the named tasks' own items besides them; before them all the item a live
    question is asked about, or a background pack's fixed order. What was chosen goes on the step, `st`."""
    take = int(s.seeds)
    if float(s.diversity) >= 1.0:
        # No diversity: the search's best, in its order, with no vectors to read (attempt 35).
        chosen, mmr_log = _by_rank(fused, take)
    else:
        item_vecs = search.item_vectors(ds["id"], [f["item_id"] for f in fused[:max(60, take * 3)]])
        chosen, mmr_log = _mmr(fused[:max(60, take * 3)], item_vecs, take, float(s.diversity))
    best = max((c["rrf"] for c in chosen), default=1.0) or 1.0
    seeds = [{"id": c["item_id"], "R": c["rrf"] / best, "why": "search", "ranks": c["ranks"]} for c in chosen]
    # A named person's own mails are seeds besides the search's, never in place of them (attempt 30).
    have, k = {x["id"] for x in seeds}, float(s.rrf_k)
    by_id = {f["item_id"]: f for f in fused}
    for rank, m in enumerate(their, start=1):
        if m["item_id"] in have:
            continue
        rrf = (by_id.get(m["item_id"]) or {}).get("rrf", 0.0) + 1.0 / (k + rank)
        seeds.append({"id": m["item_id"], "R": min(1.0, rrf / best),
                      "why": "names a named person" if m.get("named") else "named person",
                      "ranks": {**(by_id.get(m["item_id"]) or {}).get("ranks", {}), "person": rank}})
    # A named task's own items the search did not make seeds, the same way (attempt 51).
    have = {x["id"] for x in seeds}
    task_own = []
    if named and int(s.task_items) > 0:
        task_own = taskrefs.their_items(ds, named, qvec, readers=search.readers_for(asker),
                                        take=int(s.task_items), model=qmodel, besides=have)
        st.data["named_tasks"] = {"tasks": [x["id"] for x in named], "items": task_own}
    for rank, m in enumerate(task_own, start=1):
        if m["item_id"] in have:
            continue
        rrf = (by_id.get(m["item_id"]) or {}).get("rrf", 0.0) + 1.0 / (k + rank)
        seeds.append({"id": m["item_id"], "R": min(1.0, rrf / best), "why": "named task's own",
                      "ranks": {**(by_id.get(m["item_id"]) or {}).get("ranks", {}), "task": rank}})
    fixed = []
    if asked_about:
        fixed = [{"id": asked_about["id"], "R": 1.0, "why": "the item the question is asked about"}]
        seeds = fixed + [x for x in seeds if x["id"] != asked_about["id"]]
    if ctx and mode == "background":
        fixed = _context_seeds(ds, ctx, asker)
        seen = {f["id"] for f in fixed}
        seeds = fixed + [x for x in seeds if x["id"] not in seen]
    st.data.update({"seeds": len(seeds), "diversity": s.diversity, "mmr": mmr_log, "fixed_order": [
        {"id": f["id"], "why": f["why"]} for f in fixed]})
    return seeds
