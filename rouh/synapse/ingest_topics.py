"""The topics an item is about (D34): shown to the X-ray call, matched, proposed, and made once enough items agree.

`topic_choices` is the topics and open proposals every reader of an item can see; `write_topics` takes the names
the X-ray call gave and links the item to a topic, counts it towards a proposal, or makes the topic.

`ingest` gives the names the rest of Rouh and the other parts of storing use, as `ingest.<name>`. It imports this
module as it loads, so what this needs of another part is imported from `ingest` inside the function that uses it,
and either may be imported first.
"""
from __future__ import annotations

from . import ai, datasets, db, text as tx, vectors
from .db import Json


def _norm_topic(name: str) -> str:
    return " ".join(tx.norm(name).split())


#: How many existing topics, and how many open proposals, the X-ray is shown by name (D34).
TOPICS_SHOWN = 50
#: At most this many topics are taken from one item's X-ray (D34).
TOPICS_PER_ITEM = 2

# A topic or a proposing item is shown to the model, and matched, only when every reader
# of this item can read it: no name leaks to an item's readers from an item they cannot see.
_SEEN_BY_ALL = ("NOT EXISTS (SELECT 1 FROM synapse.reader r WHERE r.dataset_id = %s AND r.item_id = %s "
                "AND NOT EXISTS (SELECT 1 FROM synapse.reader r2 WHERE r2.dataset_id = r.dataset_id "
                "AND r2.item_id = {other} AND r2.principal IN (r.principal, 'everyone')))")


def topic_choices(ds_id: str, item_id: str, s) -> dict:
    """D34: the topics and the open proposals this item's readers can all see, busiest and newest first."""
    topics = db.rows(
        "SELECT t.id, t.title AS name, t.meta->>'norm' AS norm, count(l.src) AS items, "
        "greatest(t.stored_at, max(l.made_at)) AS last FROM synapse.item t "
        "LEFT JOIN synapse.link l ON l.dataset_id = t.dataset_id AND l.dst = t.id AND l.type = 'about' "
        "WHERE t.dataset_id = %s AND t.kind = 'topic' AND t.deleted_at IS NULL AND "
        + _SEEN_BY_ALL.format(other="t.id") +
        " GROUP BY t.id ORDER BY count(l.src) DESC, last DESC LIMIT %s",
        (ds_id, ds_id, item_id, TOPICS_SHOWN))
    proposals = db.rows(
        "SELECT min(p.name) AS name, p.norm, count(DISTINCT p.item_id) AS items, max(p.at) AS last "
        "FROM synapse.topic_proposal p JOIN synapse.item i ON i.dataset_id = p.dataset_id AND i.id = p.item_id "
        "WHERE p.dataset_id = %s AND i.deleted_at IS NULL AND p.item_id <> %s "
        "AND p.at > now() - make_interval(days => %s) "
        "AND NOT EXISTS (SELECT 1 FROM synapse.item t WHERE t.dataset_id = p.dataset_id AND t.kind = 'topic' "
        "AND t.deleted_at IS NULL AND t.meta->>'norm' = p.norm) AND "
        + _SEEN_BY_ALL.format(other="p.item_id") +
        " GROUP BY p.norm ORDER BY count(DISTINCT p.item_id) DESC, max(p.at) DESC LIMIT %s",
        (ds_id, item_id, int(s.topic_bar_days), ds_id, item_id, TOPICS_SHOWN))
    return {"topics": [{"id": t["id"], "name": t["name"], "norm": t["norm"] or _norm_topic(t["name"])} for t in topics],
            "proposals": [{"name": p["name"], "norm": p["norm"]} for p in proposals]}


def _topic_cosines(ds: dict, names: list[str], targets: list[str], s) -> tuple[list[list[float]], str]:
    """Each proposed name's cosine to each target name, in the dataset's own embedding space, or why not."""
    model = vectors.maker(ds["id"], "document")[1]
    if not names or not targets:
        return [], ""
    if ai.free_only() and not ai.is_local(model):
        return [], "nothing is paid for here: names are matched exactly only"
    if not ai.can_embed(model):
        return [], f"no key for {model} on this machine: names are matched exactly only"
    try:
        vecs = ai.embed(names + targets, model=model, purpose="topic_match", input_type="document")
    except Exception as exc:  # noqa: BLE001 - exact names still match
        return [], f"{type(exc).__name__}: {exc}"[:200] + " - names are matched exactly only"

    def unit(v):
        n = sum(x * x for x in v) ** 0.5 or 1.0
        return [x / n for x in v]
    vecs = [unit(v) for v in vecs]
    mine, theirs = vecs[:len(names)], vecs[len(names):]
    return [[sum(a * b for a, b in zip(m, t)) for t in theirs] for m in mine], ""


def write_topics(ds: dict, item: dict, xray: dict, s) -> dict:
    """D34, revised 4 October 2026: at most 2 broad topics an item; a name links to an existing
    topic, or counts towards an open proposal, when it is spelt the same or means the same;
    a new topic is made only once enough items propose it."""
    from .ingest import add_link, derive, enqueue, readers_of, set_readers

    linked, proposed, created, decisions = [], [], [], []
    readers = readers_of(ds["id"], item["id"])
    refused = [{"name": str(r.get("name") or ""), "by": "model", "why": str(r.get("why") or "")}
               for r in xray.get("_topics_refused") or [] if r.get("name")]
    # A re-read replaces what this item proposed; it never adds to it.
    db.run("DELETE FROM synapse.topic_proposal WHERE dataset_id = %s AND item_id = %s", (ds["id"], item["id"]))
    shown = xray.get("_topics_shown") or topic_choices(ds["id"], item["id"], s)
    contacts = {_norm_topic(r["title"]) for r in db.rows(
        "SELECT title FROM synapse.item WHERE dataset_id = %s AND kind = 'person' AND deleted_at IS NULL "
        "AND title <> ''", (ds["id"],))}
    wanted = []
    for t in xray.get("_topics") or []:
        name = " ".join(str(t.get("name") or "").split())[:80]
        if not name:
            continue
        norm = _norm_topic(name)
        if norm in contacts:
            refused.append({"name": name, "by": "code", "why": "the name of a contact: people and organisations are "
                                                               "linked as contacts, never as topics"})
        elif len(wanted) >= TOPICS_PER_ITEM:
            refused.append({"name": name, "by": "code", "why": f"over the limit of {TOPICS_PER_ITEM} topics an item"})
        elif norm not in {w["norm"] for w in wanted}:
            wanted.append({"name": name, "norm": norm, "strength": s.strength(t.get("strength", "medium"))})
    targets = [("topic", x) for x in shown["topics"]] + [("proposal", x) for x in shown["proposals"]]
    # A name spelt like a topic or an open proposal joins it as it always did, seen or not;
    # only a name spelt like none of them is matched by meaning, among those all readers can see.
    spelt = {}
    for w in wanted:
        topic = db.row("SELECT id, title AS name FROM synapse.item WHERE dataset_id = %s AND kind = 'topic' AND "
                       "deleted_at IS NULL AND meta->>'norm' = %s", (ds["id"], w["norm"]))
        if topic:
            spelt[w["norm"]] = ("topic", topic)
        elif db.value("SELECT 1 FROM synapse.topic_proposal WHERE dataset_id = %s AND norm = %s AND item_id <> %s "
                      "AND at > now() - make_interval(days => %s) LIMIT 1",
                      (ds["id"], w["norm"], item["id"], int(s.topic_bar_days))):
            spelt[w["norm"]] = ("proposal", {"name": w["name"], "norm": w["norm"]})
    loose = [w for w in wanted if w["norm"] not in spelt]
    sims, why_not = _topic_cosines(ds, [w["name"] for w in loose], [x["name"] for _, x in targets], s)
    bar = float(s.topic_match_cosine)
    for w in wanted:
        name, norm, strength = w["name"], w["norm"], w["strength"]
        how, similarity, closest = "new", None, ""
        if norm in spelt:
            kind, target = spelt[norm]
            how = "reused"
        else:
            kind, target = None, None
            row = sims[loose.index(w)] if sims else []
            if row:
                best = max(range(len(row)), key=lambda j: row[j])
                similarity, closest = round(row[best], 3), targets[best][1]["name"]
                if row[best] >= bar:
                    kind, target = targets[best]
                    how = "matched by meaning"
        if kind == "topic":
            topic = db.row("SELECT id, title FROM synapse.item WHERE dataset_id = %s AND id = %s AND deleted_at IS NULL",
                           (ds["id"], target["id"]))
            if topic:
                add_link(ds["id"], item["id"], topic["id"], "about", strength, origin="model",
                         made_by=xray.get("_model") or "", why=f"about the topic {topic['title']}")
                linked.append({"topic": topic["title"], "strength": strength})
                decisions.append({"proposed": name, "outcome": how + ", linked to the topic", "became": topic["title"],
                                  "similarity": similarity, "closest": closest})
                continue
        if kind == "proposal" and how == "matched by meaning":
            name, norm = target["name"], target["norm"]
        db.run("INSERT INTO synapse.topic_proposal (dataset_id, name, norm, item_id, strength) VALUES (%s, %s, %s, %s, %s)",
               (ds["id"], name, norm, item["id"], strength))
        props = db.rows("SELECT DISTINCT ON (item_id) item_id, strength, name FROM synapse.topic_proposal "
                        "WHERE dataset_id = %s AND norm = %s AND at > now() - make_interval(days => %s)",
                        (ds["id"], norm, int(s.topic_bar_days)))
        if len(props) >= int(s.topic_bar_items):
            topic_readers = None
            for p in props:
                r = set(readers_of(ds["id"], p["item_id"]))
                topic_readers = r if topic_readers is None else (topic_readers & r)
            topic_readers = sorted(topic_readers or set(readers))
            new = db.row("INSERT INTO synapse.item (dataset_id, kind, source, source_key, title, raw, body, tier, "
                         "tier_why, sensitivity, owner, meta, status) VALUES (%s, 'topic', 'synapse', %s, %s, %s, %s, 1, "
                         "'a topic', 'normal', %s, %s::jsonb, 'ready') RETURNING *",
                         (ds["id"], "topic:" + norm, name, name, name, datasets.me(ds),
                          Json({"norm": norm, "made_from": [p["item_id"] for p in props]})))
            set_readers(ds["id"], new["id"], topic_readers)
            db.run("INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words) VALUES "
                   "(%s, %s, 1, %s, to_tsvector('english', %s) || to_tsvector('simple', %s))",
                   (ds["id"], new["id"], name, name, name))
            enqueue(ds["id"], "embed", item_id=new["id"], priority=6)
            for p in props:
                add_link(ds["id"], p["item_id"], new["id"], "about", float(p["strength"]), origin="model",
                         made_by=xray.get("_model") or "", why=f"about the topic {name}")
            derive(ds["id"], "item", new["id"], [p["item_id"] for p in props])
            created.append({"topic": name, "from_items": len(props), "readers": topic_readers})
            outcome = "made a topic"
        else:
            proposed.append({"topic": name, "proposals": len(props), "needs": int(s.topic_bar_items)})
            outcome = f"proposed, {len(props)} of the {int(s.topic_bar_items)} items it needs"
        lead = {"reused": "reused a proposal, ", "matched by meaning": "matched a proposal by meaning, "}.get(how, "new, ")
        decisions.append({"proposed": w["name"], "outcome": lead + outcome, "became": name, "similarity": similarity,
                          "closest": closest})
    return {"decisions": decisions, "refused": refused, "linked": linked, "proposed": proposed, "created": created,
            "shown": {"topics": len(shown["topics"]), "proposals": len(shown["proposals"])},
            "meaning": {"threshold": bar, "model": vectors.live_model(ds["id"]), "note": why_not},
            "rule": f"at most {TOPICS_PER_ITEM} topics an item; a name links when it is spelt or means the same "
                    f"(cosine {bar:.2f} or more); a new topic needs {int(s.topic_bar_items)} items within "
                    f"{int(s.topic_bar_days)} days"}
