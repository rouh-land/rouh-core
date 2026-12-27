"""Synapse's benchmark, inside the throwaway database: fictional data, planted cases, every number.

`python manage.py synapse_bench` makes the database and runs this in a process pointed at it
(`rouh/management/commands/synapse_bench.py`), so it times whatever code is in the checkout.

Petar, 4 October 2026 (card 1125): six scaling changes, one at a time, each measured by the same
benchmark straight after it, adopted only when it helps and breaks nothing. So beside the timings
of 3 October this measures whether the answers are right, on cases planted in the bulk data:

- **Ranking**: a rare name buried under common words; four moderately common words that meet
  only in one old item (the case the words cap of 4 October gives up on: when even the rarest
  question word is commoner than the cap, only its most recent passages are ranked); the same
  with the item recent; how often a word is used against how long the item is; meaning alone,
  for the owner and for a reader who sees a small share; a name in Cyrillic asked in Latin; the
  latest of a subject's items; an old item that is the only one holding both words asked.
- **Permissions**: items of the owner's dataset that only another person reads, special and
  unlabelled items of another owner, deleted items, and another person's dataset holding the very
  same words, each asked by the owner, by a reader who sees little, by the other person in the
  owner's dataset and by the other person in their own. Every result of every search is checked
  again by the rule itself (`search.readable_rule_sql`, `synapse.reaches`, deleted, scope), every
  pack's text and every trace written is read for the forbidden items' secret words.
- **Links**: the partner each link candidate should find: thread, reply, sender, recipient, a
  file on an email, the same file stored twice under its hash, a person the text names, meaning
  alone, rare words alone, a partner outside a thread too big for the structure cap, and an item
  sharing everything with it that its owner may not read, which must never be a candidate.
- **Traversal**: an item found by the question, the item it links to and the one after that,
  and an item linked to it that the asker may not read, which must never be gathered or packed.

Two people's data: the owner's dataset with its people set (Vera reads about 12% of it), and
Mallory's own dataset, a tenth the size, in the same tables. Nothing is sent and nothing paid: the
vectors are made by code near one of 64 made-up subjects, and the question's vector is handed in.

Resources: CPU seconds of the database's processes and of this one per phase, the peak resident
memory of both, the lowest memory the machine had free, and the size on disk of every table and
index. A size is skipped, not tried, when the disk or the memory it would need is not there.

This module is the run itself (`inside`), its limits and the sizes it will not try. Beside it:
`benchmark_meter.py` (CPU, memory and disk), `benchmark_data.py` (the made-up data and the planted
cases), `benchmark_measure.py` (timings, cases, leaks and the write path) and `benchmark_warming.py`
(the indexes, and warming the caches).
"""
from __future__ import annotations

import json
import time

from .benchmark_data import again, load, plant, setup, words
from .benchmark_measure import measure, measure_writes
from .benchmark_meter import Meter, disk, machine, mem_available_kb
from .benchmark_warming import bulk_off, bulk_on, hnsw_rebuild, hot_indexes, pg_search_index, warm

LIMITS = {"link_candidates_p95_ms": 50, "search_p95_ms": 300}

#: Disk the machine keeps free whatever a run needs, and a guess per item before any is measured.
DISK_RESERVE_GB = 80
GUESS_BYTES_PER_ITEM = 30_000


def too_big(db, have: int, size: int, other_share: float, *, max_disk_gb: float, data_dir: str, mwm_mb: int):
    """Why a size is not to be tried here, or None: the disk it would take, measured per item so far,
    against what is free less a reserve and against the run's own cap; and memory for the index build."""
    import shutil

    used = int(db.value("SELECT pg_database_size(current_database())"))
    per_item = used / max(1, have * (1 + other_share)) if have >= 5000 else GUESS_BYTES_PER_ITEM
    # Indexes are built after the load, beside the tables, and sorting them needs room too: half again.
    need = per_item * (size - have) * (1 + other_share) * 1.5
    free = shutil.disk_usage(data_dir).free if data_dir else 1 << 50
    total_after = (used + need) / 1e9
    room = free / 1e9 - DISK_RESERVE_GB
    estimate = {"estimated_db_gb": round((used + per_item * size * (1 + other_share)) / 1e9, 1),
                "bytes_per_item": int(per_item), "disk_free_gb": round(free / 1e9, 1)}
    # A size already loaded needs no more disk, so the reserve cannot stop it being measured (31 October 2026).
    if need > 0 and need / 1e9 > room:
        return {**estimate, "why": f"it would need about {need / 1e9:.0f} GB more on disk while loading and "
                                    f"building indexes, and {room:.0f} GB is free above the {DISK_RESERVE_GB} GB "
                                    "the machine keeps"}
    if total_after > max_disk_gb:
        return {**estimate, "why": f"the database would grow to about {total_after:.0f} GB, over this run's cap "
                                    f"of {max_disk_gb:g} GB (--max-disk-gb)"}
    avail_mb = mem_available_kb() / 1024
    if avail_mb < mwm_mb + 6000:
        return {**estimate, "why": f"{avail_mb:.0f} MB of memory is free, and building the indexes takes "
                                    f"{mwm_mb} MB with 6,000 MB kept for everything else on the machine"}
    return None


def inside(sizes: list[int], samples: int, timeout_s: int, say, *, variants: list[dict], postmaster: int | None,
           other_share: float = 0.1, mwm_mb: int = 4096, max_disk_gb: float = 150, data_dir: str = "",
           writes: bool = False, hot_days: int = 0, hnsw: str = "") -> dict:
    from .. import db, datasets, people

    vocab, topic_words, firsts, lasts = words()
    ids = again(db) or setup(db, vocab, topic_words, firsts, lasts)
    meter = Meter(postmaster)
    out = {"samples": samples, "sizes": [], "machine": machine(db), "variants": [v["label"] for v in variants]}
    me_t, other_t = ids["me_t"], ids["other_t"]
    me_t.update(name="Bench", tag="")
    other_t.update(name="Mallory bench", tag="m:")
    count = lambda t: int(db.value("SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND source = 'bench'",  # noqa: E731
                                   (t["ds"],)))
    have, have_o = count(me_t), count(other_t)
    if have:
        say(f"A database kept with --keep, already holding {have:,} items: only what is missing is loaded.")
    nv = int(db.value("SELECT count(*) FROM bench_vocab"))
    for size in sizes:
        if size < have:
            say(f"  {size:,} is fewer than the {have:,} already there: skipped")
            continue
        refused = too_big(db, have, size, other_share, max_disk_gb=max_disk_gb, data_dir=data_dir, mwm_mb=mwm_mb)
        if refused:
            # Every size it cannot take is said, each with its own estimate; a larger one only needs more.
            say(f"  {size:,} items not tried: {refused['why']}")
            out["sizes"].append({"items": size, "measured": False, **refused})
            continue
        t = time.time()
        db.run("SET statement_timeout = 0")
        loaded = {}
        if size > have or not db.value("SELECT count(*) FROM bench_case"):
            with meter.phase(loaded, "load"):
                bulk_off(db)
                load(db, me_t, have, size, 2000 + size // 20, say, vera=ids["vera"], nv=nv)
                o_size = int(size * other_share)
                if o_size > have_o:
                    load(db, other_t, have_o, o_size, 500 + o_size // 20, say, vera=None, nv=nv)
                    have_o = o_size
                plant(db, ids, vocab, topic_words, say)
                say("  indexes")
                bulk_on(db, say, mwm_mb)
                # People's values (D81's walk prior), as the first question would work them out.
                for d in (me_t, other_t):
                    while people.ensure_values(datasets.by_id(d["ds"])):
                        pass
            have = size
        load_s = round(time.time() - t, 1)
        bm25_index = pg_search_index(db, say, mwm_mb)
        hot = hot_indexes(db, say, hot_days, mwm_mb)
        rebuilt = hnsw_rebuild(db, say, hnsw, mwm_mb)
        passages = int(db.value("SELECT count(*) FROM synapse.passage"))
        items = int(db.value("SELECT count(*) FROM synapse.item"))
        say(f"{size:,} of the owner's items ({items:,} in all, {passages:,} passages), loaded in {load_s} s; measuring.")
        row = {"items": size, "items_all_datasets": items, "passages_all_datasets": passages,
               "people": 2000 + size // 20, "other_dataset_items": have_o, "load_s": load_s, "load": loaded.get("load"),
               "disk": disk(db), "pg_search_index": bm25_index, "hot_window_indexes": hot, "hnsw_rebuilt": rebuilt,
               "variants": {}}
        # Warm the caches first, unmeasured, so the first configuration does not pay for a cold start
        # the later ones do not (found 4 October 2026: the first of three equal settings measured 3x slower).
        with meter.phase(row, "warm_up"):
            warm(db, ids, vocab, topic_words, firsts, say, n=max(50, samples // 2))
        for v in variants:
            say(f"  configuration {v['label']}: {json.dumps(v['override'])}")
            got = measure(db, ids, v["override"], samples=samples, timeout_s=timeout_s, vocab=vocab,
                          topic_words=topic_words, firsts=firsts, meter=meter, say=say, size=size)
            row["variants"][v["label"]] = got
            say(summary_line(size, v["label"], got))
        if writes:
            with meter.phase(row, "writes_cpu"):
                row["writes"] = measure_writes(db, ids, say)
        out["sizes"].append(row)
    return out


def summary_line(size: int, label: str, got: dict) -> str:
    qv = got["quality"]
    return (f"  {size:>9,} {label:<14} link p50/p95 {got['link_candidates']['p50_ms']}/{got['link_candidates']['p95_ms']} ms"
            f" | search {got['search']['p50_ms']}/{got['search']['p95_ms']} ms"
            f" | minority {got['search_minority_reader']['p50_ms']}/{got['search_minority_reader']['p95_ms']} ms"
            f" | ranking {qv['ranking_hit_rate']} links {qv['link_candidate_recall']} walk {qv['walk_recall']}"
            f" | leaks {got['leaks']['total']}")
