"""Synapse's benchmark's database made ready to be measured: its indexes, then its caches warmed.

A bulk load drops the big indexes and builds them again after (`bulk_off`, `bulk_on`). The others are
choices a run may ask for: ParadeDB's BM25 index (`pg_search_index`), a hot window's own indexes
(`hot_indexes`) and the vector index with other settings (`hnsw_rebuild`). `warm` runs searches and
link candidates that are not counted, so the first configuration does not pay for a cold start.
"""
from __future__ import annotations

import json
import random
import time

from .benchmark_measure import NoTrace, bench_question

#: The indexes a bulk load drops and builds again after; what any bulk load does, only in this database.
BULK_INDEXES = {
    "passage_words": "CREATE INDEX IF NOT EXISTS passage_words ON synapse.passage USING gin (words)",
    "passage_trgm": "CREATE INDEX IF NOT EXISTS passage_trgm ON synapse.passage USING gin (text gin_trgm_ops)",
    # As migration 0076 builds it: m 32, ef_construction 128.
    "passage_vec": "CREATE INDEX IF NOT EXISTS passage_vec ON synapse.passage USING hnsw (vec halfvec_cosine_ops) "
                   "WITH (m = 32, ef_construction = 128)",
}


def bulk_off(db) -> None:
    db.run("SET synchronous_commit = off")
    pg_search_column(db)
    for name in [*BULK_INDEXES, "passage_bm25"]:  # pg_search's is built again after, by pg_search_index
        db.run(f"DROP INDEX IF EXISTS synapse.{name}")


def bulk_on(db, say, mwm_mb: int) -> None:
    db.run(f"SET maintenance_work_mem = '{int(mwm_mb)}MB'")
    db.run("SET max_parallel_maintenance_workers = 6")
    for name, sql in BULK_INDEXES.items():
        t = time.time()
        db.run(sql)
        say(f"  index {name} in {time.time() - t:.0f} s")
    for table in ("item", "passage", "link", "identity", "reader"):
        db.run(f"VACUUM ANALYZE synapse.{table}")
    if db.value("SELECT to_regclass('synapse.term_delta') IS NOT NULL"):
        db.run("SELECT synapse.term_fold()")  # as Rouh's worker does every ten seconds
        db.run("VACUUM ANALYZE synapse.term_df")
        db.run("VACUUM ANALYZE synapse.term_delta")


def pg_search_column(db) -> bool:
    """The extension and the column of word forms, as migration 0078 makes them where pg_search is
    loaded; made before a load, so each passage's forms are written with it rather than the table
    rewritten after (over 28 minutes at 1,000,000 items)."""
    if "pg_search" not in str(db.value("SHOW shared_preload_libraries") or ""):
        return False
    db.run("CREATE EXTENSION IF NOT EXISTS pg_search CASCADE")
    db.run("CREATE OR REPLACE FUNCTION synapse.lexeme_text(v tsvector) RETURNS text LANGUAGE sql IMMUTABLE "
           "PARALLEL SAFE AS $$ SELECT coalesce(string_agg(repeat(u.lexeme || ' ', "
           "coalesce(array_length(u.positions, 1), 1)), ''), '') FROM unnest(v) u $$")
    db.run("ALTER TABLE synapse.passage ADD COLUMN IF NOT EXISTS lexemes text "
           "GENERATED ALWAYS AS (synapse.lexeme_text(words)) STORED")
    return True


def pg_search_index(db, say, mwm_mb: int) -> dict | None:
    """ParadeDB's BM25 index over the passages, when this database loads pg_search (--pg-search):
    over the same word forms the GIN index holds, so the two rank the same words. Built once, timed."""
    if "pg_search" not in str(db.value("SHOW shared_preload_libraries") or ""):
        return None
    if db.value("SELECT to_regclass('synapse.passage_bm25') IS NOT NULL") and not db.value(
            "SELECT pg_get_indexdef('synapse.passage_bm25'::regclass) LIKE '%%pdb.literal%%'"):
        db.run("DROP INDEX synapse.passage_bm25")
    if db.value("SELECT to_regclass('synapse.passage_bm25') IS NOT NULL"):
        return {"built_before": True, "mb": round(int(db.value(
            "SELECT pg_relation_size('synapse.passage_bm25')")) / 1048576, 1)}
    t = time.time()
    pg_search_column(db)
    column_s = time.time() - t
    db.run(f"SET maintenance_work_mem = '{int(mwm_mb)}MB'")
    db.run("SET max_parallel_maintenance_workers = 6")
    # Readers and kinds as whole values (the default tokenizer splits an id at its hyphens), so the
    # reader filter is answered in the index: checked against the table instead, it took ten times longer.
    db.run("CREATE INDEX passage_bm25 ON synapse.passage USING bm25 (id, (lexemes::pdb.whitespace), dataset_id, "
           "(can_read::pdb.literal), (kind::pdb.literal), said_at, item_id)")
    db.run("VACUUM ANALYZE synapse.passage")
    got = {"column_s": round(column_s, 1), "index_s": round(time.time() - t - column_s, 1),
           "mb": round(int(db.value("SELECT pg_relation_size('synapse.passage_bm25')")) / 1048576, 1)}
    say(f"  pg_search index: {json.dumps(got)}")
    return got


def hot_indexes(db, say, days: int, mwm_mb: int) -> dict | None:
    """A hot window as the planner would see a hot partition: the words and vector indexes again,
    over the passages of the last `days` days only (card 1125, change 4). Their edge is fixed when
    they are built, so they hold for a run, not for ever; built again when asked for another edge."""
    if not days:
        for name in ("passage_vec_hot", "passage_words_hot"):
            db.run(f"DROP INDEX IF EXISTS synapse.{name}")
        return None
    edge = db.value("SELECT date_trunc('day', now() - make_interval(days => %s))", (int(days) + 1,))
    have = db.value("SELECT pg_get_indexdef('synapse.passage_vec_hot'::regclass)") \
        if db.value("SELECT to_regclass('synapse.passage_vec_hot') IS NOT NULL") else ""
    t = time.time()
    if str(edge.date()) not in (have or ""):
        for name in ("passage_vec_hot", "passage_words_hot"):
            db.run(f"DROP INDEX IF EXISTS synapse.{name}")
        db.run(f"SET maintenance_work_mem = '{int(mwm_mb)}MB'")
        lit = edge.isoformat()
        db.run(f"CREATE INDEX passage_vec_hot ON synapse.passage USING hnsw (vec halfvec_cosine_ops) "
               f"WHERE said_at >= '{lit}'")
        db.run(f"CREATE INDEX passage_words_hot ON synapse.passage USING gin (words) WHERE said_at >= '{lit}'")
        db.run("ANALYZE synapse.passage")
    got = {"days": int(days), "edge": str(edge), "build_s": round(time.time() - t, 1),
           "passages": int(db.value("SELECT count(*) FROM synapse.passage WHERE said_at >= %s", (edge,))),
           "mb": round(int(db.value("SELECT pg_relation_size('synapse.passage_vec_hot') + "
                                    "pg_relation_size('synapse.passage_words_hot')")) / 1048576, 1)}
    say(f"  hot window indexes: {json.dumps(got)}")
    return got


def hnsw_rebuild(db, say, params: str, mwm_mb: int) -> dict | None:
    """The vector index built again with other HNSW settings ('m=32,ef_construction=128'), timed, for
    an experiment: what a better-connected graph does to recall and time. Nothing in Synapse sets these."""
    if not params:
        return None
    want = dict(p.split("=") for p in params.split(","))
    now = (db.value("SELECT pg_get_indexdef('synapse.passage_vec'::regclass)")
           if db.value("SELECT to_regclass('synapse.passage_vec') IS NOT NULL") else "") or ""
    if all(f"{k}='{v}'" in now or f"{k}={v}" in now for k, v in want.items()):
        return {"params": want, "built_before": True}
    db.run("DROP INDEX IF EXISTS synapse.passage_vec")
    db.run(f"SET maintenance_work_mem = '{int(mwm_mb)}MB'")
    db.run("SET max_parallel_maintenance_workers = 6")
    t = time.time()
    db.run("CREATE INDEX passage_vec ON synapse.passage USING hnsw (vec halfvec_cosine_ops) WITH ("
           + ", ".join(f"{k} = {int(v)}" for k, v in want.items()) + ")")
    got = {"params": want, "build_s": round(time.time() - t, 1),
           "mb": round(int(db.value("SELECT pg_relation_size('synapse.passage_vec')")) / 1048576, 1)}
    say(f"  vector index rebuilt: {json.dumps(got)}")
    return got


def warm(db, ids: dict, vocab, topic_words, firsts, say, *, n: int) -> None:
    """Searches and link candidates as the measured runs make them, as tuned, results thrown away."""
    from .. import datasets, ingest, search

    ds = datasets.by_id(ids["me_t"]["ds"])
    s = datasets.settings(ds)
    rng = random.Random(-1)
    sample = [r["id"] for r in db.rows("SELECT id FROM synapse.item WHERE dataset_id = %s AND kind = 'mail' "
                                       "AND source = 'bench' ORDER BY id DESC LIMIT 5000", (ids["me_t"]["ds"],))]
    began = time.time()
    for _ in range(n):
        q, topic = bench_question(rng, vocab, topic_words, firsts)
        search.hybrid(ds["id"], q, ids["centroids"][topic], asker=ids["me_t"]["me"], settings=s, model="bench-stub")
        ingest.link_candidates(ds, ingest.get_item(ds["id"], rng.choice(sample)), s, NoTrace(), None)
    say(f"  warmed up: {n} searches and link candidates in {time.time() - began:.0f} s, not counted")
