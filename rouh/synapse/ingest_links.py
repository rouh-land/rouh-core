"""An item's links to other items: the ones code writes from the data, and the ones a model judges.

- By code (D30): who an item is from, to and copied to, its thread, what it answers, its task, what it is attached
  to and what a rule governs (`code_links`), and the emails a stored file arrives on again (`attach`).
- To choose from (D31, D74): the candidates a model is shown (`link_candidates`: structure, the item's own vector,
  its rarest words) and the older claims it may contradict (`contradiction_screen`).
- By a model (D32, D33): the links the X-ray call named (`write_judgement_links`), an edit's verdicts on the old
  ones (`apply_recheck`), and a short item's `about` links (`short_item_links`).

`ingest` gives the names the rest of Rouh and the other parts of storing use, as `ingest.<name>`. It imports this
module as it loads, so what this needs of another part is imported from `ingest` inside the function that uses it,
and either may be imported first.
"""
from __future__ import annotations

import logging
import time

from . import ai, datasets, db, numbers, people, search, text as tx
from .db import Json
from .trace import Trace

#: The name these lines have always been logged under.
log = logging.getLogger("rouh.synapse.ingest")


def add_link(ds_id: str, src: str, dst: str, link_type: str, strength: float, *, origin: str,
             made_by: str = "", claim_idx: int | None = None, why: str = "", evidence: dict | None = None) -> dict:
    """One typed, weighted link, or the same link brought up to date."""
    if not src or not dst or src == dst:
        return {}
    got = db.row(
        "INSERT INTO synapse.link (dataset_id, src, dst, type, strength, base_strength, origin, made_by, "
        "claim_idx, why, evidence) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb) "
        "ON CONFLICT (dataset_id, src, dst, type) DO UPDATE SET strength = excluded.strength, "
        "base_strength = excluded.base_strength, origin = excluded.origin, made_by = excluded.made_by, "
        "claim_idx = excluded.claim_idx, why = excluded.why, evidence = excluded.evidence, checked_at = now() "
        "RETURNING id, (xmax = 0) AS made",
        (ds_id, src, dst, link_type, float(strength), float(strength), origin, made_by, claim_idx,
         why[:500], Json(evidence or {})))
    return got or {}


def link_rows(ds_id: str, item_id: str) -> list[dict]:
    return db.rows(
        "SELECT l.*, s.title AS src_title, s.kind AS src_kind, d.title AS dst_title, d.kind AS dst_kind "
        "FROM synapse.link l JOIN synapse.item s ON s.dataset_id = l.dataset_id AND s.id = l.src "
        "JOIN synapse.item d ON d.id = l.dst "
        "WHERE l.dataset_id = %s AND (l.src = %s OR l.dst = %s) ORDER BY l.type, l.strength DESC",
        (ds_id, item_id, item_id))


def person_for(ds: dict, who: str, item: dict | None = None, *, readers=None,
               made_by: str = "") -> tuple[dict | None, str]:
    """The person an address in an item is (decision 8): looked up by identifier first, made with
    origin 'synapse' when it matches nobody. Replaced `contact_for` on 3 October 2026."""
    return people.resolve(ds, who, made_from=str((item or {}).get("id") or ""), readers=readers, made_by=made_by)


def _parents_say(ds_id: str, parents: list[dict]) -> dict:
    """The readers and sensitivity a file takes from the emails it came on: every reader of
    any of them, and the highest level any of them has been given or read at."""
    from .ingest import _ceiling, readers_of, SENSITIVITY_RANK

    readers = sorted({r for p in parents for r in readers_of(ds_id, p["id"])})
    levels = [p.get("sensitivity") for p in parents if p.get("sensitivity") in SENSITIVITY_RANK
              and p.get("sensitivity") != "unlabelled"]
    out = {"readers": readers} if readers else {}
    if levels:
        out["sensitivity"] = _ceiling(levels)
    return out


def attach(ds: dict, item_id: str, keys: list[str], *, by: str = "page") -> dict:
    """A file already stored, arriving on more emails: those emails are added to what it is
    attached to and linked, and their readers and sensitivity added to its own. Nothing is
    read again: the same bytes are the same words."""
    from .ingest import _list, find_by_key, get_item, readers_of, SENSITIVITY_RANK, set_readers

    item = get_item(ds["id"], item_id)
    meta = dict(item.get("meta") or {})
    had = _list(meta.get("attached_to"))
    meta["attached_to"] = list(dict.fromkeys(had + keys))
    parents = [p for p in (find_by_key(ds["id"], k) for k in meta["attached_to"]) if p]
    said = _parents_say(ds["id"], parents)
    db.run("UPDATE synapse.item SET meta = %s::jsonb, updated_at = now() WHERE id = %s", (Json(meta), item_id))
    readers = sorted(set(readers_of(ds["id"], item_id)) | set(said.get("readers") or []))
    set_readers(ds["id"], item_id, readers)
    now, raised = item.get("sensitivity") or "unlabelled", ""
    if said.get("sensitivity") and (now == "unlabelled" or SENSITIVITY_RANK[said["sensitivity"]] > SENSITIVITY_RANK.get(now, 0)):
        raised = said["sensitivity"]
        why = dict(item.get("sensitivity_why") or {})
        why.update({"given": raised, "code": "the level of an email it is attached to"})
        db.run("UPDATE synapse.item SET sensitivity = %s, sensitivity_why = %s::jsonb WHERE id = %s",
               (raised, Json(why), item_id))
    s = datasets.settings(ds)
    made = []
    for parent in parents:
        got = add_link(ds["id"], item_id, parent["id"], "attached", s.code_strength("attached"), origin="code",
                       made_by="code", why="attached to that message")
        made.append({"to": parent.get("title"), "to_id": parent["id"], "new": bool(got.get("made"))})
    trace = Trace(ds["id"], "edit", f"Attached again: {item['title']}", by=by, item_id=item_id)
    with trace.step("attached", "The same file on another email: one item, linked to each email (attached)") as st:
        st.data.update({"attached_to": meta["attached_to"], "new_keys": [k for k in keys if k not in had],
                        "links": made, "readers": readers, "sensitivity_raised_to": raised or None})
    trace.finish("done", attached=True)
    return {"ok": True, "item": item_id, "trace": trace.id, "attached": True}


def relink_senders(ds: dict, item: dict) -> list[dict]:
    """An item's sender links made again by code, as `code_links` makes them now: its links to people as
    sender, recipient or copy taken off first. For `people.repair_list_people`."""
    db.run("DELETE FROM synapse.link WHERE dataset_id = %s AND src = %s AND type IN ('from', 'to', 'cc') "
           "AND origin = 'code'", (ds["id"], item["id"]))
    return code_links(ds, item, datasets.settings(ds))


def code_links(ds: dict, item: dict, s) -> list[dict]:
    """Sender, recipients, copies, thread, reply, attachment, task, identity and rule links (D30)."""
    from .ingest import _list, find_by_key

    ds_id, meta, made = ds["id"], item.get("meta") or {}, []
    persons = []

    def link(dst, link_type, why):
        if not dst:
            return
        got = add_link(ds_id, item["id"], dst["id"], link_type, s.code_strength(link_type), origin="code",
                       made_by="code", why=why)
        made.append({"type": link_type, "to": dst.get("title") or dst.get("source_key"), "to_id": dst["id"],
                     "strength": s.code_strength(link_type), "why": why, "new": bool(got.get("made"))})
        if dst.get("kind") == "person":
            made[-1]["person"] = {"origin": (dst.get("meta") or {}).get("origin"), "how": dst.get("_how", "")}
            persons.append(dst["id"])

    def person(who):
        got, how = person_for(ds, who, item)
        if got:
            got["_how"] = {"email": "matched by address", "phone": "matched by phone",
                           "name seen before": "the same bare name as before", "made": "new, origin synapse"}.get(how, how)
        return got

    # One sender, or several: a Slack day is everybody who wrote in it that day (`slack.master_items`), each
    # with their Slack address where Slack gives one. A list was taken for one sender, called by the list
    # itself, until 22 October 2026 (`people.repair_list_people`).
    for who in (_list(meta["from"]) if isinstance(meta.get("from"), list) else [meta.get("from")]):
        if who:
            link(person(who), "from", "the sender's address" if "@" in str(who) else "the sender, by name")
    for who in _list(meta.get("to")):
        link(person(who), "to", "a recipient's address")
    for who in _list(meta.get("cc")):
        link(person(who), "cc", "copied")
    if meta.get("thread"):
        root = db.row("SELECT id, title, source_key FROM synapse.item WHERE dataset_id = %s AND meta->>'thread' = %s "
                      "AND id <> %s AND deleted_at IS NULL AND kind <> 'layer' ORDER BY said_at, stored_at LIMIT 1",
                      (ds_id, meta["thread"], item["id"]))
        if root and (item.get("said_at") is None or True):
            link(root, "in_thread", f"thread {meta['thread']}")
    if meta.get("reply_to"):
        link(find_by_key(ds_id, meta["reply_to"]), "reply_to", "answers that message")
    for field in ("task", "project"):
        if meta.get(field):
            link(find_by_key(ds_id, meta[field]), "in", f"belongs to {meta[field]}")
    for parent in _list(meta.get("attached_to")):
        link(find_by_key(ds_id, parent), "attached", "attached to that message")
    if item["kind"] == "rule":
        targets = _list(meta.get("rule_for"))
        for target in targets:
            found = find_by_key(ds_id, target)
            if found is None and not target.startswith("task:"):
                # Synapse Master keeps a task under the key task:<its id>, and a rule names the task by its id.
                found = find_by_key(ds_id, f"task:{target}")
            if found is None and "@" in target:
                found = person(target)
            if found is None:
                found = db.row("SELECT * FROM synapse.item WHERE dataset_id = %s AND kind IN ('topic','task',"
                               "'project') AND lower(title) = lower(%s) AND deleted_at IS NULL LIMIT 1", (ds_id, target))
            if found is None:
                pid = people.reader_id(ds, target, create_new=False)
                found = people.get(people.home_id(ds), pid) if pid and pid != people.EVERYONE else None
            link(found, "rule_for", f"governs {target}")
    if item["kind"] == "meeting":
        # Its calendar event, who took part or was invited, and its confirmed speakers (`meetings.py`).
        from . import meetings

        for dst, link_type, why in meetings.links_for(ds, item):
            link(dst, link_type, why)
    if persons:
        people.linked(ds, persons)
    return made


def older_claims_wanted(s) -> bool:
    return ai.backend_for("contradiction_screen", s) != "off" and int(s.contradiction_max) > 0


def _candidate_line(n: int, it: dict) -> str:
    return tx.compact(n, it, raw_chars=200)


def _identifiers(addresses) -> list[tuple[str, str]]:
    """Addresses, phones and bare names as identity keys, the way `people.resolve` reads them."""
    out = []
    for who in addresses:
        raw = str(who or "").strip()
        if not raw:
            continue
        if people.looks_like_phone(raw):
            out.append(("phone", people.norm_phone(raw)))
        else:
            name, addr = tx.address_of(raw)
            out.append(("email", people.norm_email(addr)) if addr else ("name", people.norm_name(name)))
    return [w for w in out if w[1]]


def _people_by_identifier(ds: dict, wanted: list[tuple[str, str]]) -> dict:
    """Who each identifier is, by exact lookups in `synapse.identity`, all in one query; nobody is made."""
    if not wanted:
        return {}
    got = db.rows(
        "SELECT DISTINCT ON (x.type, x.value) x.type, x.value, x.item_id FROM synapse.identity x "
        "JOIN synapse.item i ON i.dataset_id = x.scope_id AND i.id = x.item_id "
        "WHERE x.scope_id = %s AND (x.type, x.value) IN (SELECT * FROM unnest(%s::text[], %s::text[])) "
        "AND i.deleted_at IS NULL ORDER BY x.type, x.value, i.stored_at",
        (str(people.home_id(ds)), [w[0] for w in wanted], [w[1] for w in wanted]))
    return {(r["type"], r["value"]): str(r["item_id"]) for r in got}


def structure_candidates(ds: dict, item: dict, s) -> tuple[list[str], dict]:
    """What the data itself ties an item to, before any search (D30, D31): the items of its thread and
    the one it replies to, its files or the emails it came on and the other emails with the same file,
    any other item that is the same file by its hash, then the people it is from, to and copied to,
    and the people its text names when a model has read them. Every one an index lookup; at most `link_structure_max`, in that order. (The same file on
    several emails is one item, keyed by its hash, so its emails are the ones it came on.)"""
    from .ingest import _list, find_by_key

    ds_id, meta, me = ds["id"], item.get("meta") or {}, item["id"]
    found: list[str] = []
    why: dict[str, str] = {}

    def add(ids, reason):
        for x in ids:
            x = str(x)
            if x != str(me) and x not in why:
                found.append(x)
                why[x] = reason

    if meta.get("thread"):
        add([r["id"] for r in db.rows(
            "SELECT id FROM synapse.item WHERE dataset_id = %s AND meta->>'thread' = %s AND id <> %s "
            "AND deleted_at IS NULL AND kind <> 'layer' ORDER BY said_at DESC NULLS LAST LIMIT 10",
            (ds_id, meta["thread"], me))], "same thread")
    if meta.get("reply_to"):
        got = find_by_key(ds_id, str(meta["reply_to"]))
        add([got["id"]] if got else [], "the item it replies to")
    if item.get("source_key"):
        add([r["id"] for r in db.rows(
            "SELECT id FROM synapse.item WHERE dataset_id = %s AND meta->'attached_to' ? %s AND deleted_at IS NULL "
            "ORDER BY stored_at LIMIT 10", (ds_id, item["source_key"]))], "a file attached to it")
    parents = _list(meta.get("attached_to"))
    if parents:
        # A file is one item however many emails it came on (keyed by its hash), so these are every
        # email with the same file.
        add([r["id"] for r in db.rows(
            "SELECT id FROM synapse.item WHERE dataset_id = %s AND source_key = ANY(%s) AND deleted_at IS NULL "
            "LIMIT 10", (ds_id, parents))], "an email it came on")
    digest = str(meta.get("sha256") or "") or (str(item.get("source_key") or "")[7:]
                                               if str(item.get("source_key") or "").startswith("sha256:") else "")
    if digest:
        # The same file stored again as an item of its own: an upload, or a file off an email
        # (card 1125, change 2). Both indexed (migration 0073).
        add([r["id"] for r in db.rows(
            "SELECT id FROM synapse.item WHERE dataset_id = %s AND deleted_at IS NULL AND id <> %s AND "
            "((meta ? 'sha256' AND meta->>'sha256' = %s) OR source_key = %s) LIMIT 10",
            (ds_id, me, digest, "sha256:" + digest))], "the same file")
    named = []
    for p in ((item.get("mentions") or {}).get("people_mentioned") or [])[:10]:
        named += list(p.get("emails") or []) + list(p.get("phones") or [])
        if not (p.get("emails") or p.get("phones")) and p.get("full_name_as_written"):
            named.append(p["full_name_as_written"])
    groups = [("its sender", _identifiers([meta.get("from")])),
              ("a recipient", _identifiers(_list(meta.get("to")) + _list(meta.get("cc")))),
              ("named in its text", _identifiers(named))]
    who = _people_by_identifier(ds, [w for _, ws in groups for w in ws])
    for reason, ws in groups:
        add([who[w] for w in ws if w in who], reason)
    cap = int(s.link_structure_max)
    return found[:cap], {x: why[x] for x in found[:cap]}


def link_candidates(ds: dict, item: dict, s, trace, owner) -> tuple[list[dict], dict]:
    """Top 20 for the helper call (D31), each step costing what its answer costs, never the dataset's size:
    structure first (`structure_candidates`), then one nearest-neighbour search on the item's own vector,
    then the words of only its rarest terms (by how many passages hold each, `search.rare_terms`), fused
    by rank. With screening on, the top 100 go to a decision model first (D74)."""
    from .ingest import _ceiling, _item_head

    began = time.time()
    s_ids, s_why = structure_candidates(ds, item, s)
    asker = item.get("owner") or datasets.me(ds)
    pool_size = int(s.screen_from) if ai.backend_for("link_screen", s) != "off" else int(s.link_candidates)
    depth = max(pool_size, 20)
    scope_ids = search.scope(ds["id"])
    rare = search.rare_terms(ds["id"], item["id"], scope_ids, int(s.link_rare_terms))
    qvec = search.item_vectors(ds["id"], [item["id"]]).get(item["id"])
    found = search.hybrid(ds["id"], "", qvec, asker=asker, settings=s, exclude_ids=[item["id"]],
                          exclude_kinds=["layer"], depth=depth, terms=rare, cap=int(s.link_words_cap))
    trace.call(kind="db", purpose="link_candidates_search", backend="postgresql", ms=found["ms"])
    readable = search.check_results(ds["id"], s_ids, search.readers_for(asker))
    structure = [{"item_id": x, "score": 1.0} for x in s_ids if x in readable]
    k = float(s.rrf_k)
    lists = {"structure": structure,
             "meaning": [{"item_id": f["item_id"], "score": f["scores"]["meaning"]}
                         for f in sorted((f for f in found["items"] if "meaning" in f["ranks"]),
                                         key=lambda f: f["ranks"]["meaning"])],
             "words": [{"item_id": f["item_id"], "score": f["scores"]["words"]}
                       for f in sorted((f for f in found["items"] if "words" in f["ranks"]),
                                       key=lambda f: f["ranks"]["words"])]}
    fused = search.fuse(lists, k)
    pool = fused[:pool_size]
    details = search.items_by_id(ds["id"], [p["item_id"] for p in pool])
    pool = [dict(p, item=details[p["item_id"]], why=s_why.get(p["item_id"], "")) for p in pool
            if p["item_id"] in details]
    info = {"searched_with": "structure, the item's own vector, and its rarest words: "
                             + ", ".join(t["lexeme"] for t in rare),
            "rare_terms": rare, "structure": len(structure), "pool": len(pool),
            "words_list": found["words"], "meaning_list": found["meaning"], "db_ms": found["ms"],
            "had_vector": qvec is not None}
    take = int(s.link_candidates)
    if len(pool) > take and ai.backend_for("link_screen", s) != "off":
        state = ("NEW ITEM:\n" + _item_head(item) + "\n" + " ".join((item.get("body") or "").split())[:2500] +
                 "\n\nCANDIDATES:\n" + "\n".join(_candidate_line(i + 1, p["item"]) for i, p in enumerate(pool)))
        questions = [ai.Noul(f"c{i + 1}", f"Is the new item about the same thing as [{i + 1}], or does it continue it?")
                     for i in range(len(pool))]
        ceiling = _ceiling([item["sensitivity"]] + [p["item"]["sensitivity"] for p in pool])
        got = ai.decide_many("link_screen", state, questions, per_call=int(s.rerank_per_call), ceiling=ceiling,
                             settings=s, trace=trace, items=[item["id"]] + [p["item_id"] for p in pool], owner=owner)
        info["screen"] = {k: v for k, v in got.items() if k != "questions"}
        if got.get("answers"):
            for i, p in enumerate(pool):
                a = got["answers"].get(f"c{i + 1}")
                p["p_screen"] = round(a["p_yes"], 4) if a else None
            ranked = sorted(pool, key=lambda p: -(p.get("p_screen") if p.get("p_screen") is not None else -1))
            chosen = ranked[:take]
            info["screened"] = f"{len(pool)} screened to {len(chosen)} by the decision model"
        else:
            chosen = pool[:take]
            info["screened"] = "fallback: search's top " + str(take)
    else:
        chosen = pool[:take]
        info["screened"] = f"search's top {take} (screening off or nothing to screen)"
    info["chosen"] = [{"n": i + 1, "id": p["item_id"], "title": p["item"]["title"], "kind": p["item"]["kind"],
                       "rrf": round(p["rrf"], 4), "ranks": p["ranks"], "p_screen": p.get("p_screen"),
                       "structure": p.get("why") or ""}
                      for i, p in enumerate(chosen)]
    info["ms"] = int((time.time() - began) * 1000)
    return chosen, info


def contradiction_screen(ds: dict, item: dict, candidates: list[dict], s, trace, owner) -> tuple[list[dict], dict]:
    """Older facts, decisions and promises near this item, screened for contradiction (D74)."""
    from .ingest import _ceiling, _item_head

    chosen_ids = {c["item_id"] for c in candidates}
    neighbours = db.rows(
        "SELECT DISTINCT o.id, o.title, o.xray, o.sensitivity, o.said_at FROM synapse.item o "
        "JOIN synapse.link l ON l.dataset_id = o.dataset_id AND l.src = o.id "
        "WHERE o.dataset_id = %s AND o.deleted_at IS NULL AND o.id <> %s AND o.xray IS NOT NULL "
        "AND l.dst IN (SELECT dst FROM synapse.link WHERE dataset_id = %s AND src = %s "
        "  AND type IN ('about', 'in', 'from', 'to', 'in_thread')) "
        "ORDER BY o.said_at DESC NULLS LAST LIMIT 200", (ds["id"], item["id"], ds["id"], item["id"]))
    for c in candidates:
        if c["item"].get("xray") and c["item_id"] not in {n["id"] for n in neighbours}:
            neighbours.append({"id": c["item_id"], "title": c["item"]["title"], "xray": c["item"]["xray"],
                               "sensitivity": c["item"]["sensitivity"], "said_at": c["item"].get("said_at")})
    claims = []
    for n in neighbours:
        for idx, c in enumerate((n.get("xray") or {}).get("claims") or []):
            if c.get("k") in ("fact", "decision", "promise"):
                claims.append({"item_id": n["id"], "title": n["title"], "idx": idx, "claim": c,
                               "sensitivity": n["sensitivity"], "in_top": n["id"] in chosen_ids})
    claims = claims[:int(s.contradiction_pool)]
    info = {"older_claims": len(claims)}
    if not claims:
        info["note"] = "no older facts, decisions or promises near this item"
        return [], info
    state = ("NEW ITEM:\n" + _item_head(item) + "\n" + " ".join((item.get("body") or "").split())[:2500] +
             "\n\nOLDER CLAIMS:\n" + "\n".join(f"[{i + 1}] {tx.claim_line(c['claim'])}" for i, c in enumerate(claims)))
    questions = [ai.Noul(f"k{i + 1}", f"Does the new item contradict or replace [{i + 1}]?") for i in range(len(claims))]
    got = ai.decide_many("contradiction_screen", state, questions, per_call=30,
                         ceiling=_ceiling([item["sensitivity"]] + [c["sensitivity"] for c in claims]),
                         settings=s, trace=trace, items=[item["id"]] + [c["item_id"] for c in claims], owner=owner)
    info["decision"] = {k: v for k, v in got.items() if k not in ("questions",)}
    picked = []
    for i, c in enumerate(claims):
        a = (got.get("answers") or {}).get(f"k{i + 1}")
        c["p"] = round(a["p_yes"], 4) if a else None
        if a and a["p_yes"] >= s.contradiction_noul:
            picked.append(c)
    picked = sorted(picked, key=lambda c: -c["p"])[:int(s.contradiction_max)]
    info["picked"] = [{"item": c["title"], "claim": c["claim"].get("c"), "p": c["p"]} for c in picked]
    info["threshold"] = s.contradiction_noul
    return picked, info


def write_judgement_links(ds: dict, item: dict, xray: dict, candidates: list[dict], older: list[dict], s,
                          *, editing: dict | None = None) -> dict:
    made, refused = [], []
    base = len(candidates)
    claim_map = xray.get("_claim_map") or {}
    for link in (xray.get("_links") or [])[:int(s.judgement_links_max)]:
        n = int(link.get("target") or 0)
        if 1 <= n <= base:
            target = candidates[n - 1]
            dst, title = target["item_id"], target["item"]["title"]
        elif base < n <= base + len(older):
            target = older[n - base - 1]
            dst, title = target["item_id"], target["title"]
        else:
            refused.append({"target": n, "why": "not one of the numbered candidates"})
            continue
        ltype = link.get("type")
        if ltype not in numbers.JUDGEMENT_TYPES:
            refused.append({"target": n, "why": f"{ltype} is not a judgement link type"})
            continue
        if ltype == "contradicts" and link.get("strength") == "weak":
            link["strength"] = "medium"     # D29: contradicts is 0.6 or 0.9
        if ltype == "updates":
            link["strength"] = "strong"     # D29: updates is 0.9
        if ltype == "continues" and link.get("strength") == "weak":
            link["strength"] = "medium"     # the same conversation is never a weak tie: 0.6 or 0.9
        strength = s.strength(link.get("strength", "medium"))
        claim = link.get("claim")
        claim = claim_map.get(int(claim)) if isinstance(claim, int) and claim >= 0 else None
        got = add_link(ds["id"], item["id"], dst, ltype, strength, origin="model",
                       made_by=xray.get("_model") or s.helper_model, claim_idx=claim, why=link.get("why", ""),
                       evidence={"bucket": link.get("strength"), "candidate": n})
        made.append({"type": ltype, "to": title, "to_id": dst, "strength": strength, "bucket": link.get("strength"),
                     "why": link.get("why", ""), "claim": claim, "new": bool(got.get("made"))})
        if ltype == "updates":
            # Which fact is current, known the moment the newer item is read (217-02), not a night later.
            try:
                from . import dreaming

                notes = dreaming.note_from_reading(ds, item, xray.get("claims") or [], dst, claim, s)
            except Exception as exc:  # noqa: BLE001 - a note missed is caught by the night; the reading goes on
                log.exception("the replaced note from %s to %s was not written", item.get("id"), dst)
                notes = [{"error": f"{type(exc).__name__}: {exc}"[:200]}]
            if notes:
                made[-1]["replaced_claims"] = notes
    out = {"made": made, "refused": refused, "max": int(s.judgement_links_max)}
    if editing:
        out["recheck"] = apply_recheck(ds, item, xray, editing, s)
    return out


def apply_recheck(ds: dict, item: dict, xray: dict, editing: dict, s) -> list[dict]:
    """An edit's verdicts on the item's existing judgement links (D33)."""
    done = []
    old = editing.get("links") or []
    verdicts = {int(v.get("link", 0)): v for v in xray.get("_recheck") or []}
    for i, link in enumerate(old, start=1):
        v = verdicts.get(i) or {"verdict": "keep", "why": "not mentioned, so kept"}
        if v["verdict"] == "drop":
            db.run("DELETE FROM synapse.link WHERE id = %s", (link["id"],))
            done.append({"link": f"{link['type']} {link['dst_title']}", "verdict": "removed", "why": v.get("why")})
        elif v["verdict"] == "change":
            strength = s.strength(v.get("strength", "medium"))
            if v.get("type") != link["type"]:
                db.run("DELETE FROM synapse.link WHERE id = %s", (link["id"],))
                add_link(ds["id"], item["id"], link["dst"], v.get("type"), strength, origin="model",
                         made_by=xray.get("_model") or "", why=v.get("why", ""))
            else:
                db.run("UPDATE synapse.link SET strength = %s, base_strength = %s, checked_at = now(), why = %s "
                       "WHERE id = %s", (strength, strength, v.get("why", "")[:500], link["id"]))
            word = "weakened" if strength < link["strength"] else "strengthened" if strength > link["strength"] else "changed"
            done.append({"link": f"{link['type']} {link['dst_title']}", "verdict": word,
                         "from": link["strength"], "to": strength, "type": v.get("type"), "why": v.get("why")})
        else:
            db.run("UPDATE synapse.link SET checked_at = now() WHERE id = %s", (link["id"],))
            done.append({"link": f"{link['type']} {link['dst_title']}", "verdict": "kept", "why": v.get("why")})
    return done


def recheck_without_model(ds: dict, item: dict, editing: dict) -> dict:
    """A short item after an edit: no helper reads it, so its old judgement links stay as they were."""
    return {"kept": [f"{l['type']} {l['dst_title']}" for l in editing.get("links") or []],
            "note": "Under the X-ray threshold, so no helper call re-checks them; they are kept."}


def short_item_links(ds: dict, item: dict, candidates: list[dict], s, trace, owner) -> dict:
    """Up to 3 `about` links to existing topics or tasks for an item with no X-ray (D74)."""
    from .ingest import _ceiling, _item_head

    pool = [c for c in candidates if c["item"]["kind"] in ("topic", "task", "project")][:int(s.short_link_pool)]
    if not pool:
        return {"skipped": True, "note": "no topics or tasks among the candidates"}
    if ai.backend_for("short_links", s) == "off":
        return {"skipped": True, "note": "the decision model is off for short items, so it gets code links only"}
    state = ("NEW ITEM:\n" + _item_head(item) + "\n" + (item.get("body") or "")[:2000] + "\n\nCANDIDATES:\n" +
             "\n".join(_candidate_line(i + 1, c["item"]) for i, c in enumerate(pool)))
    got = ai.decide_many("short_links", state,
                         [ai.Noul(f"c{i + 1}", f"Is the new item about [{i + 1}]?") for i in range(len(pool))],
                         per_call=30, ceiling=_ceiling([item["sensitivity"]] + [c["item"]["sensitivity"] for c in pool]),
                         settings=s, trace=trace, items=[item["id"]] + [c["item_id"] for c in pool], owner=owner)
    scored = []
    for i, c in enumerate(pool):
        a = (got.get("answers") or {}).get(f"c{i + 1}")
        scored.append((a["p_yes"] if a else 0.0, c))
    made = []
    for p, c in sorted(scored, key=lambda x: -x[0]):
        if p >= s.short_link_noul and len(made) < int(s.short_links_max):
            add_link(ds["id"], item["id"], c["item_id"], "about", float(s.strength_medium), origin="decision",
                     made_by=f"{got.get('backend')}:{got.get('model', '')}", why="a short item's about link",
                     evidence={"p_yes": round(p, 4)})
            made.append({"to": c["item"]["title"], "p_yes": round(p, 4)})
    return {"decision": {k: v for k, v in got.items() if k != "questions"},
            "scored": [{"to": c["item"]["title"], "p_yes": round(p, 4)} for p, c in scored],
            "made": made, "threshold": s.short_link_noul}
