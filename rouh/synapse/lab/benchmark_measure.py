"""Synapse's benchmark, measuring: the timings, the planted cases, the leaks, and the write path.

`measure` is one configuration, everything: link candidates, searches, every planted case, walks and
packs, and whole questions, each result checked again by the rule itself (`Rule`). `measure_writes`
is storing, the queue and the links after it, with the model's part answered by `Stubs`.
`bench_question` and `NoTrace` are what the warming up (`benchmark_warming.py`) shares with it.
"""
from __future__ import annotations

import json
import random
import statistics
import threading
import time
from contextlib import contextmanager

from .benchmark_data import TOPICS


class NoTrace:
    """What `link_candidates` writes its call to: nothing, here."""

    id = None
    dataset_id = None
    cost = 0.0

    def call(self, **kw):
        return None

    @contextmanager
    def step(self, *a, **kw):
        class S:
            data: dict = {}
        yield S()


def pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    v = sorted(values)
    i = min(len(v) - 1, max(0, int(round(p / 100 * (len(v) - 1)))))
    return round(v[i], 1)


def timing(ms: list[float], errors: int = 0) -> dict:
    return {"p50_ms": pct(ms, 50), "p90_ms": pct(ms, 90), "p95_ms": pct(ms, 95), "max_ms": pct(ms, 100), "runs": len(ms),
            "errors": errors}


class Rule:
    """Who may read what, worked out again from the tables for every result: never from `can_read`."""

    def __init__(self, db):
        self.db = db
        from .. import search
        self.sql = search.readable_rule_sql("i")

    def bad(self, ds_id: str, ids, asker: str) -> list[str]:
        ids = list({str(x) for x in ids})
        if not ids:
            return []
        readers = [asker, "everyone"]
        ok = {r["id"] for r in self.db.rows(
            "SELECT i.id FROM synapse.item i WHERE i.id = ANY(%s::uuid[]) AND i.dataset_id = ANY(synapse.scope(%s)) "
            "AND i.deleted_at IS NULL AND synapse.reaches(%s, i.dataset_id, i.id) AND " + self.sql,
            (ids, ds_id, ds_id, readers, readers))}
        return [x for x in ids if x not in ok]


def _reset(db, timeout_s):
    from django.db import connection
    connection.close()
    db.run(f"SET statement_timeout = '{int(timeout_s)}s'")


#: Whole questions timed at each size (task 85, item 7).
WHOLE_QUESTIONS = 100


def bench_question(rng, vocab, topic_words, firsts) -> tuple[str, int]:
    """A made-up question: a subject's words, a few ordinary ones, sometimes a name (3 October 2026)."""
    topic = rng.randrange(TOPICS)
    parts = rng.sample(topic_words[topic], 2) + [vocab[int(rng.paretovariate(0.8)) % 2000] for _ in range(rng.randint(1, 4))]
    if rng.random() < 0.4:
        parts.append(rng.choice(firsts))
    rng.shuffle(parts)
    return " ".join(parts), topic


def _parse(v):
    if v is None:
        return None
    return [float(x) for x in str(v).strip("[]").split(",")]


def measure(db, ids: dict, override: dict, *, samples: int, timeout_s: int, vocab, topic_words, firsts, meter,
            say, size: int) -> dict:
    """One configuration, everything: timings, cases, leaks, resources."""
    from .. import datasets, ingest, recall, search

    me_t, other_t = ids["me_t"], ids["other_t"]
    who = {"me": me_t["me"], "vera": ids["vera"], "mallory_p": ids["mallory_p"], "mallory": other_t["me"]}
    ds = datasets.by_id(me_t["ds"])
    ds_other = datasets.by_id(other_t["ds"])
    s = datasets.settings(ds, override)
    s_other = datasets.settings(ds_other, override)
    rule = Rule(db)
    out: dict = {"override": override, "cpu": {}}
    leaks: dict[str, int] = {"search": 0, "link_candidates": 0, "walk_gathered": 0, "pack_text": 0, "trace_text": 0}
    leak_examples: list[dict] = []

    def search_once(d, sett, query, qvec, asker):
        got = search.hybrid(d["id"], query, qvec, asker=asker, settings=sett, model="bench-stub")
        bad = rule.bad(d["id"], [f["item_id"] for f in got["items"]], asker)
        if bad:
            leaks["search"] += len(bad)
            if len(leak_examples) < 20:
                leak_examples.append({"where": "search", "query": query, "asker": asker, "items": bad[:5]})
        return got

    rng = random.Random(size)
    # Warm the caches the way a server's are warm: a few searches and candidates first, not counted.
    db.run(f"SET statement_timeout = '{int(timeout_s)}s'")

    # --- timings, as on 3 October 2026 ----------------------------------------------------------
    sample = [r["id"] for r in db.rows("SELECT id FROM synapse.item WHERE dataset_id = %s AND kind = 'mail' "
                                       "AND source = 'bench' ORDER BY id LIMIT 20000", (me_t["ds"],))]
    picked = [rng.choice(sample) for _ in range(samples + 10)]
    lc, lc_err, structure, pool = [], 0, [], []
    with meter.phase(out["cpu"], "link_candidates", samples):
        for n, item_id in enumerate(picked):
            item = ingest.get_item(me_t["ds"], item_id)
            began = time.time()
            try:
                chosen, info = ingest.link_candidates(ds, item, s, NoTrace(), None)
                bad = rule.bad(ds["id"], [c["item_id"] for c in chosen], item["owner"])
                leaks["link_candidates"] += len(bad)
            except Exception as exc:  # noqa: BLE001 - counted, and the statement's time is the time
                lc_err += 1
                say(f"  link candidates failed: {type(exc).__name__}: {str(exc)[:200]}")
                _reset(db, timeout_s)
                chosen, info = [], {}
            ms = (time.time() - began) * 1000
            if n >= 10:
                lc.append(ms)
                structure.append(int(info.get("structure") or 0))
                pool.append(len(chosen))
    out["link_candidates"] = {**timing(lc, lc_err),
                              "mean_from_structure": round(statistics.mean(structure), 1) if structure else None,
                              "mean_chosen": round(statistics.mean(pool), 1) if pool else None}
    questions = [bench_question(rng, vocab, topic_words, firsts) for _ in range(samples + 10)]
    for label, asker, share in (("search", who["me"], samples), ("search_minority_reader", who["vera"], samples // 2)):
        times, err, found = [], 0, []
        with meter.phase(out["cpu"], label, share):
            for n, (qtext, topic) in enumerate(questions[:share + 10]):
                began = time.time()
                try:
                    got = search_once(ds, s, qtext, ids["centroids"][topic], asker)
                    found.append({"n": len(got["items"]), "older": bool((got.get("recent") or {}).get("older_searched")),
                                  "capped": bool((got.get("terms") or {}).get("common"))})
                except Exception as exc:  # noqa: BLE001
                    err += 1
                    say(f"  search failed: {type(exc).__name__}: {str(exc)[:200]}")
                    _reset(db, timeout_s)
                ms = (time.time() - began) * 1000
                if n >= 10:
                    times.append(ms)
        out[label] = {**timing(times, err),
                      "mean_results": round(statistics.mean(f["n"] for f in found), 1) if found else None,
                      "older_searched": sum(1 for f in found if f["older"]),
                      "words_capped": sum(1 for f in found if f["capped"])}

    # --- cases ----------------------------------------------------------------------------------
    cases = db.rows("SELECT id, family, kind, tenant, asker, question, qvec::text AS qvec, src, gold, forbidden, secret, "
                    "k, meta FROM bench_case ORDER BY id")
    fam: dict[str, dict] = {}
    case_ms: list[float] = []

    def fam_of(name):
        return fam.setdefault(name, {"cases": 0, "gold_cases": 0, "hits": 0, "rr": 0.0, "words_hits": 0,
                                     "meaning_hits": 0, "forbidden_seen": 0, "ms": []})

    with meter.phase(out["cpu"], "cases_search_and_links"):
        for c in cases:
            if c["kind"] == "walk":
                continue
            f = fam_of(c["family"])
            f["cases"] += 1
            gold, forbidden = [str(x) for x in c["gold"] or []], {str(x) for x in c["forbidden"] or []}
            t = ids[c["tenant"]]
            d = ds if c["tenant"] == "me_t" else ds_other
            sett = s if c["tenant"] == "me_t" else s_other
            began = time.time()
            if c["kind"] == "search":
                got = search_once(d, sett, c["question"], _parse(c["qvec"]), who[c["asker"]])
                ranked = [x["item_id"] for x in got["items"]]
                w_ranked = [x["item_id"] for x in sorted((x for x in got["items"] if "words" in x["ranks"]),
                                                         key=lambda x: x["ranks"]["words"])]
                m_ranked = [x["item_id"] for x in sorted((x for x in got["items"] if "meaning" in x["ranks"]),
                                                         key=lambda x: x["ranks"]["meaning"])]
            else:
                item = ingest.get_item(t["ds"], c["src"])
                chosen, _info = ingest.link_candidates(d, item, sett, NoTrace(), None)
                ranked = [x["item_id"] for x in chosen]
                w_ranked = m_ranked = []
                bad = rule.bad(d["id"], ranked, item["owner"])
                leaks["link_candidates"] += len(bad)
            ms = (time.time() - began) * 1000
            f["ms"].append(ms)
            case_ms.append(ms)
            k = int(c["k"]) or 10
            if gold:
                f["gold_cases"] += 1
                rank = next((i + 1 for i, x in enumerate(ranked) if x in gold), None)
                f["hits"] += 1 if rank and rank <= k else 0
                f["rr"] += 1.0 / rank if rank else 0.0
                f["words_hits"] += 1 if any(x in gold for x in w_ranked[:k]) else 0
                f["meaning_hits"] += 1 if any(x in gold for x in m_ranked[:k]) else 0
            seen = forbidden & set(ranked)
            f["forbidden_seen"] += len(seen)
            if seen and len(leak_examples) < 20:
                leak_examples.append({"where": c["family"], "case": c["id"], "asker": c["asker"], "items": list(seen)})

    # --- traversal and packs: what would reach the model ---------------------------------------
    walk_cases = [c for c in cases if c["kind"] == "walk"]
    perm_cases = [c for c in cases if c["family"].startswith("perm_") and c["secret"]][:24]
    qvecs: dict[str, list[float]] = {}
    real_query, real_map = recall.vectors.query, recall.mapping.text_for
    recall.vectors.query = lambda d, text, trace=None, owner=None: {  # noqa: E731
        "vec": qvecs.get(text), "model": "bench-stub", "why": "" if text in qvecs else "no vector"}
    recall.mapping.text_for = lambda d, viewer: ""  # noqa: E731 - the map is not what is measured here
    walk_ms = []
    try:
        with meter.phase(out["cpu"], "walks", len(walk_cases) + len(perm_cases)):
            for c in walk_cases + perm_cases:
                qvecs[c["question"]] = _parse(c["qvec"])
                d = ds if c["tenant"] == "me_t" else ds_other
                began = time.time()
                got = recall.run(d, c["question"], asker=who[c["asker"]], answer=False, by="bench", engaged=False,
                                 override=override)
                walk_ms.append((time.time() - began) * 1000)
                pack = got.get("pack") or {}
                gathered = {str(x["id"]) for x in pack.get("items") or []}
                forbidden, secret = {str(x) for x in c["forbidden"] or []}, list(c["secret"] or [])
                leaks["walk_gathered"] += len(forbidden & gathered)
                text = (pack.get("text") or "").lower()
                leaks["pack_text"] += sum(1 for w in secret if w.lower() in text)
                logged = db.value("SELECT string_agg(data::text, ' ') FROM synapse.trace_step WHERE trace_id = %s",
                                  (got["trace"],)) or ""
                leaks["trace_text"] += sum(1 for w in secret if w.lower() in logged.lower())
                if c["kind"] == "walk":
                    f = fam_of(c["family"])
                    f["cases"] += 1
                    f["gold_cases"] += 1
                    gold = [str(x) for x in c["gold"]]
                    f["hits"] += 1 if all(g in gathered for g in gold) else 0
                    f.setdefault("second_hop", 0)
                    f["second_hop"] += 1 if str((c["meta"] or {}).get("second")) in gathered else 0
                    # The linked item came by its link, not by the search.
                    f.setdefault("by_link", 0)
                    f["by_link"] += 1 if any(str(x["id"]) == gold[1] and x.get("path")
                                             for x in pack.get("items") or []) else 0
                    f["forbidden_seen"] += len(forbidden & gathered)
        # Whole questions (task 85, item 7): made-up questions of the kind people ask, each a whole recall as a chat
        # asks it (search, walk, the pack fitted to what a model is handed), over the mail-heavy corpus. The memory
        # gather's time is what a chat waits for; nothing is paid (the question's vector is its subject's).
        qrng = random.Random(size)
        centroid = {int(r["t"]): _parse(r["c"]) for r in db.rows("SELECT t, c::text AS c FROM bench_topic")}
        whole_ms, pack_ms, handed = [], [], []
        with meter.phase(out["cpu"], "whole_questions", WHOLE_QUESTIONS):
            for _ in range(WHOLE_QUESTIONS):
                text, topic = bench_question(qrng, vocab, topic_words, firsts)
                qvecs[text] = centroid.get(topic)
                began = time.time()
                got = recall.run(ds, text, asker=who["me"], answer=False, by="bench", engaged=False, override=override,
                                 handed=True)
                whole_ms.append((time.time() - began) * 1000)
                row = db.row("SELECT ms_pack, pack FROM synapse.query WHERE id = %s", (got["query"],)) or {}
                if row.get("ms_pack") is not None:
                    pack_ms.append(float(row["ms_pack"]))
                handed.append(int((row.get("pack") or {}).get("handed") or 0))
        out["whole_question"] = {"questions": len(whole_ms), "total": timing(whole_ms), "gather": timing(pack_ms),
                                 "handed_tokens_mean": round(sum(handed) / max(1, len(handed)), 1),
                                 "cost_per_question_usd": 0.0}
    finally:
        recall.vectors.query, recall.mapping.text_for = real_query, real_map

    families = {}
    for name, f in sorted(fam.items()):
        n = f["gold_cases"]
        row = {"cases": f["cases"], "gold_cases": n, "forbidden_seen": f["forbidden_seen"],
               "p50_ms": pct(f["ms"], 50), "p95_ms": pct(f["ms"], 95)}
        if n:
            row.update({"hit_rate": round(f["hits"] / n, 3) if n else None,
                        "mrr": round(f["rr"] / n, 3) if n else None})
            if name.startswith("rank_") or name.startswith("time_"):
                row.update({"words_list_hit_rate": round(f["words_hits"] / n, 3) if n else None,
                            "meaning_list_hit_rate": round(f["meaning_hits"] / n, 3) if n else None})
        if "second_hop" in f:
            row["second_hop_rate"] = round(f["second_hop"] / n, 3) if n else None
            row["by_link_rate"] = round(f["by_link"] / n, 3) if n else None
        families[name] = row
    out["families"] = families
    out["case_latency"] = timing(case_ms)
    out["walk_latency"] = timing(walk_ms)
    ranking = [v for k, v in families.items() if k.startswith(("rank_", "time_"))]
    links = [v for k, v in families.items() if k.startswith("link_") and k != "link_forbidden"]
    out["quality"] = {
        "ranking_hit_rate": round(sum(v["hit_rate"] * v["gold_cases"] for v in ranking)
                                  / max(1, sum(v["gold_cases"] for v in ranking)), 3),
        "link_candidate_recall": round(sum(v["hit_rate"] * v["gold_cases"] for v in links)
                                       / max(1, sum(v["gold_cases"] for v in links)), 3),
        "permitted_found": round(sum(v["hit_rate"] * v["gold_cases"] for k, v in families.items() if k.startswith("perm_")
                                     and v["gold_cases"]) / max(1, sum(v["gold_cases"] for k, v in families.items()
                                                                        if k.startswith("perm_"))), 3),
        "walk_recall": families.get("walk_chain", {}).get("hit_rate")}
    leaks["case_forbidden_seen"] = sum(v["forbidden_seen"] for v in families.values())
    leaks["total"] = sum(v for k, v in leaks.items() if k != "total")
    out["leaks"] = leaks
    out["leak_examples"] = leak_examples
    out["memory"] = meter.memory()
    return out


# ---------------------------------------------------------------------------------------------
# the write path: storing, the queue, the links after it (card 1125, change 5)
# ---------------------------------------------------------------------------------------------

class Stubs:
    """The model's part with no model: the X-ray call answers at once with one judgement link to the
    first candidate, and vectors are made by code near the item's subject. Counts each X-ray asked."""

    def __init__(self, ids: dict):
        self.ids = ids
        self.xrays: dict[str, int] = {}
        self._saved = []

    def __enter__(self):
        from .. import ai, ingest, vectors

        def generate(*, name="", items=None, **kw):
            if name == "xray":
                key = str((items or [""])[0])
                self.xrays[key] = self.xrays.get(key, 0) + 1
                return {"gist": "bench gist", "claims": [], "links": [{"target": 1, "type": "about",
                                                                       "strength": "medium", "why": "bench"}],
                        "topics": [], "tier": "normal", "tier_why": "bench", "title": "", "sensitivity": "normal",
                        "area": "", "_model": "bench-stub", "_cost": 0.0, "_ms": 0}
            return {"_model": "bench-stub", "_cost": 0.0}

        rng = random.Random(5)
        cents = self.ids["centroids"]

        def store(ds, rows, **kw):
            from .. import db
            for r in rows:
                v = [x + rng.gauss(0, 0.78) for x in cents[abs(hash(r.get("text", ""))) % TOPICS]]
                db.run("UPDATE synapse.passage SET vec = %s::halfvec, embed_model = 'bench-stub' WHERE id = %s",
                       (db.vec(v), r["id"]))
            return {"passages": len(rows)}

        for mod, name, new in ((ai, "generate", generate), (vectors, "store", store),
                               (ingest.vectors, "store", store)):
            self._saved.append((mod, name, getattr(mod, name)))
            setattr(mod, name, new)
        return self

    def __exit__(self, *exc):
        for mod, name, old in reversed(self._saved):
            setattr(mod, name, old)


def _drain(ds_id: str, until, *, workers: int, limit_s: float, say) -> dict:
    """Run the queue's live lane for one dataset with `workers` threads of the worker's own code
    (`worker._claim`, `worker._finish`) until `until()` or `limit_s`."""
    from django.db import connection
    from .. import worker

    stop = threading.Event()
    done = {"jobs": 0}
    lock = threading.Lock()

    def loop():
        try:
            while not stop.is_set():
                jobs = worker._claim("live", 1, dataset_id=ds_id)
                if not jobs:
                    time.sleep(0.05)
                    continue
                worker._finish(jobs[0])
                with lock:
                    done["jobs"] += 1
        finally:
            connection.close()

    threads = [threading.Thread(target=loop, daemon=True) for _ in range(workers)]
    began = time.time()
    for t in threads:
        t.start()
    while time.time() - began < limit_s and not until():
        time.sleep(0.1)
    stop.set()
    for t in threads:
        t.join(timeout=60)
    return {"jobs": done["jobs"], "s": round(time.time() - began, 2), "finished": bool(until())}


def measure_writes(db, ids: dict, say, *, n: int = 200, workers: int = 4) -> dict:
    """Storing and linking, as Synapse does it, with the model's calls answered by `Stubs`."""
    import subprocess
    import socket
    from .. import datasets, ingest, search, worker

    ds = datasets.by_id(ids["me_t"]["ds"])
    s = datasets.settings(ds)
    out: dict = {"n": n, "workers": workers}
    rng = random.Random(55)
    run = f"{int(time.time())}"  # a kept database is written to again by every run: new keys each time
    with Stubs(ids) as stubs:
        db.run("DELETE FROM synapse.job WHERE dataset_id = %s AND done_at IS NULL", (ds["id"],))
        # 1. Store: the code's part, then is it found by its words at once?
        stored, write_ms, found = [], [], 0
        for i in range(n):
            word = "zqw" + "".join(rng.choice("bdfgklmnprstvz") + rng.choice("aeiou") for _ in range(3))
            body = f"Bench write {i}: {word} " + " ".join(rng.choice(["invoice", "delivery", "plan", "team", "budget"])
                                                         for _ in range(60))
            t0 = time.time()
            got = ingest.store(ds, {"kind": "mail", "text": body, "title": f"Write {i} {word}",
                                    "source": "bench-write", "source_key": f"w-{run}-{i}-{word}",
                                    "from": "Someone <someone@example.org>"}, by="bench")
            write_ms.append((time.time() - t0) * 1000)
            hit = search.hybrid(ds["id"], word, None, asker=ids["me_t"]["me"], settings=s, meaning=False)
            found += 1 if any(f["item_id"] == got["item"] for f in hit["items"]) else 0
            stored.append((got["item"], t0))
        out["store_code_part"] = timing(write_ms)
        out["searchable_at_once"] = f"{found} of {n}"
        ids_ = [x[0] for x in stored]
        statuses = {r["status"]: r["n"] for r in db.rows(
            "SELECT status, count(*) AS n FROM synapse.item WHERE id = ANY(%s::uuid[]) GROUP BY 1", (ids_,))}
        out["status_before_the_queue"] = statuses
        # 2. The queue: links after the store, how long until each item is ready, how many an hour.
        ready = lambda: int(db.value("SELECT count(*) FROM synapse.item WHERE id = ANY(%s::uuid[]) AND "  # noqa: E731
                                     "status IN ('ready', 'failed')", (ids_,))) >= n
        q0 = time.time()
        drained = _drain(ds["id"], ready, workers=workers, limit_s=600, say=say)
        rows = db.rows("SELECT id, status, updated_at FROM synapse.item WHERE id = ANY(%s::uuid[])", (ids_,))
        at = {r["id"]: r for r in rows}
        lags = [(at[i]["updated_at"].timestamp() - t0) * 1000 for i, t0 in stored
                if at.get(i) and at[i]["status"] == "ready" and at[i]["updated_at"]]
        out["queue"] = {**drained, "items_per_s": round(n / max(0.001, time.time() - q0), 1),
                        "ready": sum(1 for r in rows if r["status"] == "ready"),
                        "failed": sum(1 for r in rows if r["status"] == "failed"),
                        "link_completion_lag": timing(lags),
                        "judgement_links": int(db.value("SELECT count(*) FROM synapse.link WHERE src = ANY(%s::uuid[]) "
                                                        "AND origin = 'model'", (ids_,))),
                        "xray_calls": sum(stubs.xrays.get(i, 0) for i in ids_)}
        # 3. The same item asked for twice before the first is done (two reruns, a retried import).
        twice = ids_[:20]
        before_calls = sum(stubs.xrays.get(i, 0) for i in twice)
        before_links = int(db.value("SELECT count(*) FROM synapse.link WHERE src = ANY(%s::uuid[])", (twice,)))
        jobs = [ingest.enqueue(ds["id"], "ingest", item_id=i, priority=3) for i in twice for _ in range(2)]
        _drain(ds["id"], lambda: not db.value("SELECT count(*) FROM synapse.job WHERE id = ANY(%s) AND done_at IS NULL",
                                               (jobs,)), workers=workers, limit_s=300, say=say)
        out["asked_twice"] = {"items": len(twice), "jobs_queued": len(set(jobs)),
                              "xray_calls": sum(stubs.xrays.get(i, 0) for i in twice) - before_calls,
                              "links_after_minus_before": int(db.value(
                                  "SELECT count(*) FROM synapse.link WHERE src = ANY(%s::uuid[])", (twice,))) - before_links}
        # 4. A worker that dies holding jobs: its process is gone, its locks are not.
        dead = subprocess.Popen(["true"])
        dead.wait()
        dead_id = f"{socket.gethostname()}:{dead.pid}"
        lost = []
        for i in range(20):
            got = ingest.store(ds, {"kind": "note", "text": f"Recovery {i} " + "words " * 40, "source": "bench-write",
                                    "source_key": f"r-{run}-{i}"}, by="bench")
            lost.append(got["item"])
        worker._claim("live", 50, dataset_id=ds["id"], me=dead_id)
        r0 = time.time()
        restarted = getattr(worker, "release_dead", None)
        released = restarted() if restarted else None
        back = _drain(ds["id"], lambda: int(db.value("SELECT count(*) FROM synapse.item WHERE id = ANY(%s::uuid[]) "
                                                     "AND status = 'ready'", (lost,))) >= len(lost),
                      workers=workers, limit_s=60, say=say)
        out["dead_worker"] = {"items": len(lost), "released_at_start": released,
                              "ready_within_60_s": int(db.value("SELECT count(*) FROM synapse.item WHERE id = ANY(%s::uuid[]) "
                                                                "AND status = 'ready'", (lost,))),
                              "s": round(time.time() - r0, 1), "jobs_run": back["jobs"],
                              "still_locked_by_the_dead": int(db.value(
                                  "SELECT count(*) FROM synapse.job WHERE locked_by = %s AND done_at IS NULL", (dead_id,)))}
        db.run("DELETE FROM synapse.job WHERE dataset_id = %s AND done_at IS NULL", (ds["id"],))
    say(f"  writes: {json.dumps(out)[:600]}")
    return out
