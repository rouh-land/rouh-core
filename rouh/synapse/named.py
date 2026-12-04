"""Named things beyond people, as linked items, and the third search signal (task 217, step 217-02).

Mem0 extracts the entities a text names and searches by them as a third signal beside words and meaning, but its
extractor is an English-only tool (issue #4884). Synapse already kept people as items; the things items name
besides people (organisations, products, projects, places and events with a name of their own) were nowhere. Now
the item's one reading names them (`ingest.XRAY_SCHEMA`, `named`, each with a quote checked against the item, in
the item's own language), and:

- `write`: each becomes an item of kind `thing`, one per name (`thing:<name>`), made the first time it is named
  and linked from every item that names it with an `about` link. A person's name is never a thing, and neither is
  the owner. Its readers are everyone who can read an item naming it: the name was in front of them already.
- `ranked`: a question that names a thing gets the items that name it as a third list for the search, fused by
  rank like the other two (`search.hybrid`, `named`), newest first. Names are matched by their words, in both
  alphabets, with no model call.

Nothing is read again for this: things come from readings made from now on.
"""
from __future__ import annotations

import threading
import time

from . import db, text as tx
from .db import Json

#: How many things one item's reading may add, and the shortest name kept.
PER_ITEM = 12
SHORTEST = 3
#: How many items a named thing hands the search, newest first.
TAKE = 30
#: How long the names of a dataset are kept in memory before they are read again.
NAMES_SECONDS = 300

_names: dict[str, tuple[float, list[dict]]] = {}
_lock = threading.Lock()


def norm(name: str) -> str:
    return " ".join(tx.norm(str(name or "")).split())


def write(ds: dict, item: dict, xray: dict, s) -> dict:
    """The things this item's reading named, made or found, and linked from it."""
    from . import ingest

    if not s.get("named_things", True):
        return {"off": True}
    raw = item.get("raw") or item.get("body") or ""
    people = {norm(r["title"]) for r in db.rows(
        "SELECT title FROM synapse.item WHERE dataset_id = %s AND kind = 'person' AND deleted_at IS NULL AND title <> ''",
        (ds["id"],))}
    readers = ingest.readers_of(ds["id"], item["id"])
    linked, refused, seen = [], [], set()
    for n in (xray.get("_named") or [])[:PER_ITEM * 2]:
        name = " ".join(str(n.get("name") or "").split())[:120]
        key = norm(name)
        if not key or key in seen:
            continue
        seen.add(key)
        if len(key) < SHORTEST or key.isdigit():
            refused.append({"name": name, "why": "too short to tell apart"})
            continue
        if key in people:
            refused.append({"name": name, "why": "a person, kept as a contact"})
            continue
        if not tx.quote_found(str(n.get("q") or ""), raw) and name.lower() not in raw.lower():
            refused.append({"name": name, "why": "not named in the item's own words"})
            continue
        if len(linked) >= PER_ITEM:
            refused.append({"name": name, "why": f"over {PER_ITEM} an item"})
            continue
        thing = _find_or_make(ds, name, key, str(n.get("type") or "other"), readers, item)
        ingest.add_link(ds["id"], item["id"], thing["id"], "about", float(s.strength("medium")), origin="model",
                        made_by=xray.get("_model") or "", why=f"names {name}")
        linked.append({"name": name, "type": n.get("type"), "thing": thing["id"], "new": thing.get("_new", False)})
    if any(x["new"] for x in linked):
        _names.pop(str(ds["id"]), None)
    return {"linked": linked, "refused": refused}


def _find_or_make(ds: dict, name: str, key: str, kind: str, readers: list[str], item: dict) -> dict:
    from . import datasets, ingest

    got = db.row("SELECT id, title FROM synapse.item WHERE dataset_id = %s AND source = 'synapse' AND source_key = %s "
                 "AND deleted_at IS NULL", (ds["id"], "thing:" + key))
    if got:
        have = set(ingest.readers_of(ds["id"], got["id"]))
        if not set(readers) <= have:
            ingest.set_readers(ds["id"], got["id"], sorted(have | set(readers)))
        return got
    new = db.row("INSERT INTO synapse.item (dataset_id, kind, source, source_key, title, raw, body, tier, tier_why, "
                 "sensitivity, owner, meta, status, said_at) VALUES (%s, 'thing', 'synapse', %s, %s, %s, %s, 1, "
                 "'a thing items name', 'normal', %s, %s::jsonb, 'ready', %s) "
                 "ON CONFLICT DO NOTHING RETURNING *",
                 (ds["id"], "thing:" + key, name, f"{name} ({kind})", f"{name} ({kind})", datasets.me(ds),
                  Json({"name": name, "type": kind, "norm": key, "first_named_by": str(item["id"])}),
                  item.get("said_at")))
    if new is None:  # made a moment ago by another reading
        return _find_or_make(ds, name, key, kind, readers, item)
    ingest.set_readers(ds["id"], new["id"], sorted(set(readers)))
    db.run("INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words) VALUES "
           "(%s, %s, 1, %s, to_tsvector('english', %s) || to_tsvector('simple', %s))",
           (ds["id"], new["id"], name, name, name))
    ingest.enqueue(ds["id"], "embed", item_id=new["id"], priority=6)
    new["_new"] = True
    return new


def names(ds_id: str) -> list[dict]:
    """Every thing of the dataset by its name, kept for `NAMES_SECONDS`."""
    with _lock:
        got = _names.get(str(ds_id))
        if got and time.time() - got[0] < NAMES_SECONDS:
            return got[1]
    rows = db.rows("SELECT id, meta->>'norm' AS norm FROM synapse.item WHERE dataset_id = ANY(synapse.scope(%s)) AND "
                   "kind = 'thing' AND deleted_at IS NULL", (ds_id,))
    rows = [r for r in rows if r.get("norm") and len(r["norm"]) >= SHORTEST]
    with _lock:
        _names[str(ds_id)] = (time.time(), rows)
    return rows


def in_question(ds_id: str, question: str) -> list[dict]:
    """The things a question names: a thing's whole name among the question's words, in either alphabet."""
    q = norm(question)
    if not q:
        return []
    padded = f" {q} {norm(tx.other_alphabet(question))} "
    found = [r for r in names(ds_id) if f" {r['norm']} " in padded]
    # A longer name that holds a shorter one wins ("rouh for mac" over "rouh").
    return [r for r in found if not any(o is not r and f" {r['norm']} " in f" {o['norm']} " for o in found)]


def ranked(ds_id: str, question: str, *, take: int = TAKE) -> tuple[list[str], list[dict]]:
    """The items that name the things a question names, newest first, and the things."""
    things = in_question(ds_id, question)
    if not things:
        return [], []
    rows = db.rows("SELECT i.id FROM synapse.link l JOIN synapse.item i ON i.dataset_id = l.dataset_id AND i.id = l.src "
                   "WHERE l.dataset_id = ANY(synapse.scope(%s)) AND l.dst = ANY(%s::uuid[]) AND l.type = 'about' "
                   "AND i.deleted_at IS NULL ORDER BY i.said_at DESC NULLS LAST LIMIT %s",
                   (ds_id, [t["id"] for t in things], int(take)))
    return [str(r["id"]) for r in rows], things
