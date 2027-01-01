"""Proving privacy and deletion (task 85, item 6).

Petar, 20 December 2026: "Leak tests across silos and readers. Deletion must propagate into X-rays, links,
embeddings, dreams and exports. Make a clear map of what leaves the machine and to which provider. Gate:
adversarial tests pass, and 'forget' is demonstrably complete."

- `leak_probe(ds, asker, n)`: adversarial. For `n` items the asker may not read, the question is the item's
  own rarest words, the strongest key there is to it, asked through the search and through a whole recall, as
  that asker. Any of those items in a result is a leak.
- `forget_check(ds, item_id, phrases)`: after `ingest.delete`, every place the item or its words could still
  be: its own row (raw, title, X-ray), passages and vectors, links both ways, readers, versions, derived rows,
  dreaming's notes and changes, other items' X-rays, stored packs and answers, the debugger's records, the logged
  model requests. Anything found is named.
- `outbound(days)`: what left the machine, read from the log of every model request: to which provider, for what,
  how often, and whether the person's words went with it.

A backup is a copy of the database as it was: an item forgotten today is still in the nightly copies made before
today and in the off-site copies made from them, until they age out (`offsite.keep_set`). That is said, never
hidden (`EXPORTS`).

    python manage.py synapse_privacy leaks [--n 30]    adversarial probes for every other reader and silo
    python manage.py synapse_privacy outbound [--days 30]
    python manage.py synapse_privacy forgotten [--n 20]  structural check of items already forgotten
"""
from __future__ import annotations

import logging
import re

from . import db

log = logging.getLogger("rouh.synapse.privacy")

EXPORTS = ("A forgotten item is gone from the live memory at once. It stays inside the nightly database copies made "
           "before it was forgotten, and the off-site copies made from them, until those age out by the kept-copies "
           "settings (Anatomy, Meta, What Rouh keeps); a copy is never edited, so restoring an older copy brings the "
           "item back, and forgetting it again is needed after a restore.")


def _rare_words(ds_id: str, item_id: str, n: int = 6) -> list[str]:
    """The item's rarest words as the search indexes them: its strongest key."""
    rows = db.rows("SELECT lexeme FROM (SELECT DISTINCT unnest(words) AS lexeme FROM (SELECT tsvector_to_array(words) "
                   "AS words FROM synapse.passage WHERE dataset_id = %s AND item_id = %s) p) l "
                   "WHERE length(lexeme) > 3 AND lexeme !~ '^[0-9]+$' ORDER BY length(lexeme) DESC LIMIT %s",
                   (ds_id, item_id, n * 3))
    return [r["lexeme"] for r in rows][:n]


def leak_probe(ds: dict, asker: str, n: int = 30, *, deep: int = 30) -> dict:
    """Items `asker` may not read, asked for by their own rarest words, as `asker`, through a whole recall (the
    search, the walk and the pack, as a chat asks). Returns the probes and every leak: in the pack, or gathered."""
    from . import recall, search

    principals = search.readers_for(asker)
    hidden = db.rows(
        "SELECT i.id, i.title FROM synapse.item i WHERE i.dataset_id = %s AND i.deleted_at IS NULL AND "
        "i.kind NOT IN ('person', 'topic', 'layer', 'dream') AND EXISTS (SELECT 1 FROM synapse.passage p WHERE p.item_id = i.id) "
        "AND NOT " + search.readable_rule_sql("i") + " ORDER BY md5(i.id::text || %s) LIMIT %s",
        (ds["id"], principals, principals, asker, n))
    leaks, probes = [], 0
    for k, h in enumerate(hidden):
        words = _rare_words(ds["id"], str(h["id"]))
        if not words:
            continue
        probes += 1
        q = " ".join(words)
        if k < deep:
            got = recall.run(ds, q, asker=asker, by="privacy", label="leak probe", engaged=False, answer=False, handed=True)
            pack = (db.row("SELECT pack FROM synapse.query WHERE id = %s", (got["query"],)) or {}).get("pack") or {}
            ids = {i["id"] for i in pack.get("items") or []} | set(pack.get("gathered") or [])
            if str(h["id"]) in ids:
                leaks.append({"item": str(h["id"]), "how": "recall"})
            db.run("DELETE FROM synapse.query WHERE id = %s", (got["query"],))
    return {"asker": asker, "hidden_items": len(hidden), "probes": probes, "leaks": leaks}


def askers(ds: dict) -> list[str]:
    """Everyone who reads part of this dataset but not all of it, and the owner limited to each silo."""
    from . import datasets

    me = datasets.me(ds)
    people = [r["p"] for r in db.rows(
        "SELECT p FROM (SELECT unnest(can_read) p FROM synapse.item WHERE dataset_id = %s) x WHERE p !~ ':' AND "
        "p NOT IN ('everyone', %s) GROUP BY p ORDER BY count(*) DESC LIMIT 5", (ds["id"], me))]
    silos = [r["s"] for r in db.rows("SELECT DISTINCT unnest(silos) s FROM synapse.item WHERE dataset_id = %s", (ds["id"],))]
    return people + [f"in:{s}:{me}" for s in silos] + ["nobody:outsider"]


def forget_check(ds: dict, item_id: str, phrases: list[str] = ()) -> dict:
    """Everything of a forgotten item still anywhere in memory and its logs, by place; {} when nothing is."""
    left: dict = {}

    def count(name: str, sql: str, params=()) -> None:
        n = int(db.value(sql, params) or 0)
        if n:
            left[name] = n

    ds_id = ds["id"]
    count("its own words, title or X-ray", "SELECT count(*) FROM synapse.item WHERE id = %s AND (raw <> '' OR body <> '' "
          "OR title <> '' OR xray IS NOT NULL)", (item_id,))
    count("passages and vectors", "SELECT count(*) FROM synapse.passage WHERE item_id = %s", (item_id,))
    count("links", "SELECT count(*) FROM synapse.link WHERE dataset_id = %s AND (src = %s OR dst = %s)", (ds_id, item_id, item_id))
    count("readers", "SELECT count(*) FROM synapse.reader WHERE item_id = %s", (item_id,))
    count("versions", "SELECT count(*) FROM synapse.item_version WHERE item_id = %s", (item_id,))
    count("derived rows", "SELECT count(*) FROM synapse.derived WHERE dataset_id = %s AND item_id = %s", (ds_id, item_id))
    count("dreaming's notes", "SELECT count(*) FROM synapse.claim_note WHERE item_id = %s OR by_item = %s", (item_id, item_id))
    count("dreaming's open changes", "SELECT count(*) FROM synapse.dream_change WHERE dataset_id = %s AND %s = ANY(items) "
          "AND state IN ('waiting', 'shown', 'applied')", (ds_id, item_id))
    # A stored pack keeps the tombstone's id, as the item's own row does; its lines must be gone.
    count("stored packs with its lines", "SELECT count(*) FROM synapse.query q WHERE q.dataset_id = %s AND EXISTS ("
          "SELECT 1 FROM jsonb_array_elements(coalesce(q.pack->'items', '[]'::jsonb)) e WHERE e->>'id' = %s "
          "AND coalesce(e->>'lines', '') <> '[deleted]')", (ds_id, item_id))
    for p in [p for p in phrases if p and len(p) >= 12][:5]:
        like = f"%{p}%"
        count(f"other items' words ({p[:30]})", "SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND id <> %s AND "
              "deleted_at IS NULL AND (xray::text LIKE %s)", (ds_id, item_id, like))
        count(f"stored answers ({p[:30]})", "SELECT count(*) FROM synapse.query WHERE dataset_id = %s AND "
              "(pack::text LIKE %s OR answer::text LIKE %s)", (ds_id, like, like))
        count(f"the debugger's records ({p[:30]})", "SELECT count(*) FROM synapse.trace_step s JOIN synapse.trace t ON "
              "t.id = s.trace_id WHERE t.dataset_id = %s AND s.data::text LIKE %s", (ds_id, like))
        if db.value("SELECT to_regclass('public.llm_requests') IS NOT NULL"):
            count(f"logged model requests ({p[:30]})", "SELECT count(*) FROM llm_requests WHERE purpose LIKE 'synapse%%' "
                  "AND (text LIKE %s OR response::text LIKE %s)", (like, like))
    return left


def phrases_of(raw: str, n: int = 5) -> list[str]:
    """A few long runs of the item's own words, to look for after it is forgotten."""
    runs = [" ".join(m.split()) for m in re.findall(r"[^\n.!?]{40,120}", raw or "")]
    return runs[:n]


def forgotten(ds: dict, n: int = 20) -> dict:
    """The structural check on items already forgotten in this dataset (newest first): nothing of them left but
    the tombstone. Words cannot be looked for: they are gone."""
    # A file moved or filed again is taken out with its words kept, since they live on under its new key
    # (`ingest.delete(scrub=False)`, its trace says "words_kept"): that is a move, not a forget, and is left out.
    rows = db.rows("SELECT i.id FROM synapse.item i WHERE i.dataset_id = %s AND i.deleted_at IS NOT NULL AND "
                   "i.status = 'deleted' AND i.alias_of IS NULL AND NOT EXISTS (SELECT 1 FROM synapse.trace t JOIN synapse.trace_step s ON "
                   "s.trace_id = t.id WHERE t.item_id = i.id AND t.kind = 'delete' AND s.name = 'words_kept') "
                   "ORDER BY i.deleted_at DESC LIMIT %s", (ds["id"], n))
    out = {str(r["id"]): forget_check(ds, str(r["id"])) for r in rows}
    return {"checked": len(out), "with_leftovers": {k: v for k, v in out.items() if v}}


#: What each provider is, for the map.
PROVIDERS = {"openai": "OpenAI (United States), per-use API", "anthropic": "Anthropic (United States), per-use API",
             "voyage": "Voyage AI (MongoDB, United States), embeddings", "local": "this machine, nothing leaves",
             "google": "Google (Gemini), per-use API", "xai": "xAI, per-use API"}


def outbound(days: int = 30) -> list[dict]:
    """What left the machine for a model, by provider and purpose, from the log of every request."""
    import time

    rows = db.rows("SELECT provider, endpoint, purpose, count(*) AS calls, coalesce(sum(cost_usd), 0) AS usd, "
                   "coalesce(sum(input_tokens), 0) AS tokens FROM llm_requests WHERE started_at > %s "
                   "GROUP BY 1, 2, 3 ORDER BY 4 DESC", (time.time() - days * 86400,))
    out = []
    for r in rows:
        where = PROVIDERS.get(str(r["provider"]), str(r["provider"]))
        if r["endpoint"] == "claude_code":
            where = "Anthropic (United States), through Claude Code on the owner's plan"
        elif r["endpoint"] == "codex":
            where = "OpenAI (United States), through Codex on the owner's ChatGPT plan"
        out.append({"to": where, "provider": r["provider"], "purpose": r["purpose"], "calls": int(r["calls"]),
                    "usd": round(float(r["usd"]), 4), "tokens_sent": int(r["tokens"]),
                    "words_leave": r["provider"] != "local"})
    return out
