"""Storing, editing and deleting an item, every step written down.

**Storing** (D52: nothing in the hot path waits for a model). The part done at
once, by code, in under a second: the raw item, kept whole with nothing cut from
it (D25), the signals for its tier (D80), its readers (D60), its passages and
their words (D24), and the links that come straight from the data (D30). The
item is searchable by words from that moment. The rest is a job on the queue
(`worker`): the embeddings (D37), the link candidates and their screening (D31,
D74), and one helper call that reads the signals with the whole item and returns
its X-ray, judgement links, tier with a one-line reason, sensitivity and area
(D9, D82), then the quote check (D10),
topics (D34), standing rules (D59), the words for the map (D16), and the layer
and map jobs that follow (D54, D17). Both halves are one trace. Every item but a
person or a topic gets an X-ray (`xray_min_words` is 0, D8). No decision call is
made unless Tune turns decision models on (off since 4 October 2026): an item with
no X-ray gets the helper model's tier call (D80) and keeps its sensitivity as it
came, and the sensitivity suggestions (D75) and short-item links (D74) are decision
calls, so they run only with decision models on, to compare.

**Editing** (D27, D33) keeps the old version, re-cuts and re-embeds, rebuilds
the X-ray, re-checks the item's own judgement links (keep, change or drop),
recomputes its code links, and rebuilds the layers built from it.

**Deleting** (D60) tombstones the item at once, then removes its passages,
vectors, links, readers and use rows, hides and rebuilds every layer claim that
cited it, redacts it from the logged prompts, rebuilds the map, deletes the raw
copy last, and searches every table for its phrases to prove nothing is left.

Storing and the job that finishes it (`model_part`) are here. Each other part is a module
of its own, and the names of it that anything uses are reached here as `ingest.<name>`:
the signals, the tier call and sensitivity (`ingest_signals.py`), links and their
candidates (`ingest_links.py`), the X-ray (`ingest_xray.py`), an item's title, silos and
area (`ingest_areas.py`), topics (`ingest_topics.py`), standing rules and the map's words
(`ingest_rules.py`), editing (`ingest_edits.py`) and deleting (`ingest_removal.py`).
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone

from . import ai, datasets, db, kinds, numbers, people, search, text as tx, vectors  # noqa: F401 (`batch` reads `ingest.search`)
from .db import Json
from .ingest_areas import (area_by, area_guard, AREA_KINDS, area_line, area_list,  # noqa: F401
                           _area_name, area_step, code_title, _counted, _media_words, _model_title, _own_area,
                           proposals, _raise_for_area, _set_area, silos_line, silos_step, title_by,
                           write_title)
from .ingest_edits import edit, edit_person, model_part_of_edit  # noqa: F401
from .ingest_links import (add_link, attach, _candidate_line, code_links, contradiction_screen,  # noqa: F401
                           link_candidates, link_rows, older_claims_wanted, _parents_say, person_for,
                           recheck_without_model, relink_senders, short_item_links,
                           write_judgement_links)
from .ingest_removal import (delete, finish_delete, finish_soon, _Gentle, _item_lines, phrase_check,  # noqa: F401
                             _phrases, redact_logs, redact_logs_for_dataset, redact_query,
                             redact_question_traces, _redact_question_traces_here, _redact_requests,
                             _redact_requests_here, _redact_text, redact_traces, _redact_traces_here,
                             _redaction_rows, unfinished_deletes, _words_of)
from .ingest_rules import (CHAT_SOURCES, CONTENT_SOURCES, make_rule, RULE_WORDS, write_rules,  # noqa: F401
                           write_terms)
from .ingest_signals import (_ceiling, code_sensitivity, code_signals, _given_why, _item_head, _list,  # noqa: F401
                             model_sensitivity, SENSITIVITY_RANK, signal_lines, SPECIAL_AREAS, tier_call)
from .ingest_topics import _norm_topic, topic_choices, write_topics  # noqa: F401
from .ingest_xray import (CLAIM_KINDS, one_call, quote_check, STRENGTHS, write_xray, xray_call,  # noqa: F401
                          XRAY_INSTRUCTIONS, XRAY_SCHEMA, xray_tier, XRAY_TIER)
from .trace import Trace

log = logging.getLogger("rouh.synapse.ingest")
TIER_PENDING = "pending: the tier call has not answered yet (D80)"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _when(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        got = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return got if got.tzinfo else got.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


# ---------------------------------------------------------------------------------------
# small helpers over the tables
# ---------------------------------------------------------------------------------------

def get_item(ds_id: str, item_id: str) -> dict | None:
    try:
        return db.row("SELECT * FROM synapse.item WHERE dataset_id = %s AND id = %s::uuid", (ds_id, str(item_id)))
    except Exception:  # noqa: BLE001
        return None


def find_by_key(ds_id: str, key: str) -> dict | None:
    if not key:
        return None
    return db.row("SELECT * FROM synapse.item WHERE dataset_id = %s AND source_key = %s "
                  "AND deleted_at IS NULL ORDER BY stored_at LIMIT 1", (ds_id, key))


def readers_of(ds_id: str, item_id: str) -> list[str]:
    return [r["principal"] for r in db.rows(
        "SELECT principal FROM synapse.reader WHERE dataset_id = %s AND item_id = %s ORDER BY principal",
        (ds_id, item_id))]


def set_readers(ds_id: str, item_id: str, readers: list[str]) -> None:
    db.run("DELETE FROM synapse.reader WHERE dataset_id = %s AND item_id = %s", (ds_id, item_id))
    for p in sorted(set(readers)):
        db.run("INSERT INTO synapse.reader (dataset_id, item_id, principal) VALUES (%s, %s, %s) "
               "ON CONFLICT DO NOTHING", (ds_id, item_id, p))


def get_in_scope(ds: dict, item_id: str) -> dict | None:
    """An item of this dataset, or a person of its owner's people set (decision 7)."""
    try:
        return db.row("SELECT * FROM synapse.item WHERE dataset_id = ANY(synapse.scope(%s)) AND id = %s::uuid",
                      (ds["id"], str(item_id)))
    except Exception:  # noqa: BLE001
        return None


def derive(ds_id: str, child_table: str, child_id: str, item_ids) -> None:
    for item_id in set(str(i) for i in item_ids if i):
        db.run("INSERT INTO synapse.derived (dataset_id, child_table, child_id, item_id) VALUES (%s, %s, %s, %s)",
               (ds_id, child_table, str(child_id), item_id))


def enqueue(ds_id: str, kind: str, *, item_id: str | None = None, trace_id: str | None = None,
            payload: dict | None = None, priority: int = 5, delay_s: float = 0, lane: str = "live") -> int:
    """A job on the queue; `lane` 'backfill' for an import's work, which never takes a live slot.

    An item's ingest or embed asked for again while the same job still waits, not started, is that
    job (card 1125, change 5): it runs once, at the sooner of the two priorities, and its trace is
    the first one's (a job with a trace of its own, as a new item's is, or a payload, is always new).
    A job already running is not waited for: the new one runs after it, because
    the item may have changed since it started (`worker._claim` keeps one job of an item at a time)."""
    from . import worker

    lane = "backfill" if lane == "backfill" else "live"

    def insert() -> int:
        return db.value(
            "INSERT INTO synapse.job (dataset_id, kind, item_id, trace_id, payload, priority, not_before, lane) "
            "VALUES (%s, %s, %s, %s, %s::jsonb, %s, now() + make_interval(secs => %s), %s) RETURNING id",
            (ds_id, kind, item_id, trace_id, Json(payload or {}), priority, float(delay_s), lane))

    if not (item_id and kind in SAME_JOB_KINDS and not payload and not trace_id):
        # Nothing it could be the same as (a new item's job carries its trace): one statement, as before.
        job = insert()
    else:
        with db.atomic():
            db.run("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"synapse.job:{ds_id}:{item_id}:{kind}",))
            waiting = db.row(
                "SELECT id FROM synapse.job WHERE dataset_id = %s AND item_id = %s AND kind = %s "
                "AND done_at IS NULL AND locked_by IS NULL AND payload = '{}'::jsonb ORDER BY id LIMIT 1",
                (ds_id, item_id, kind))
            if waiting:
                db.run("UPDATE synapse.job SET priority = least(priority, %s), lane = CASE WHEN %s = 'live' "
                       "THEN 'live' ELSE lane END, not_before = least(not_before, now() + make_interval(secs => %s)) "
                       "WHERE id = %s", (priority, lane, float(delay_s), waiting["id"]))
                job = waiting["id"]
            else:
                job = insert()
    worker.poke()
    return job


#: Jobs that mean the same thing however often they are asked for: an item's model part, its vectors.
SAME_JOB_KINDS = ("ingest", "embed")


def release(job_id: int | None) -> None:
    """A job `store` or `edit` held (`hold`), let go now: its caller has added what it had to."""
    from . import worker

    if job_id:
        db.run("UPDATE synapse.job SET not_before = least(not_before, now()) WHERE id = %s AND done_at IS NULL",
               (job_id,))
        worker.poke()


# ---------------------------------------------------------------------------------------
# storing: the part code does at once
# ---------------------------------------------------------------------------------------

FROZEN_WORDS = ("This dataset is a frozen benchmark snapshot (rouh/synapse/snapshot.py): nothing is stored into it, "
                "edited or deleted, so its numbers stay comparable night after night.")


KEPT_KEY = ("That item was deleted, and its source key is kept so it is not stored again. Give it a new key to store "
            "it as new.")


def store(ds: dict, payload: dict, *, by: str = "page", wait: bool = False, lane: str = "live",
          hold: bool = False) -> dict:
    """Store one item: code's part now, the model's part as a job. Returns the item and trace ids.

    The item is found by its words the moment this returns. `lane` 'backfill' puts the model's part
    (embedding, link candidates, the X-ray and its judgement links) on the queue's backfill lane, as an
    import does, so it never delays live mail (`worker`). `hold` keeps the model's part from starting
    until the caller has added what is its own and lets it go (`release`), as the meeting sync does
    with a transcript's passages (`meetings.py`); if it never does, the job runs five minutes later."""
    if ds.get("frozen"):
        return {"ok": False, "why": FROZEN_WORDS}
    s = datasets.settings(ds)
    kind = str(payload.get("kind") or "note").strip().lower()
    if kind == "contact":
        kind = "person"
    if kind not in numbers.KINDS or kind in ("layer", "dream"):   # a dream comes from the journal alone (`sleepdreams`)
        kind = "note"
    if kind == "person":
        return store_person(ds, payload, by=by)
    # A NUL is refused in any PostgreSQL text or JSON value, and a file can hold one (a minified script
    # did): taken out, so it never stops the item from being stored.
    raw = str(payload.get("text") or payload.get("raw") or "").replace("\x00", "")
    title = " ".join(str(payload.get("title") or "").replace("\x00", "").split())[:300]
    given = bool(title)
    if not given:
        title = code_title(raw, kind)
    source = str(payload.get("source") or "lab")[:80]
    key = str(payload.get("source_key") or payload.get("key") or "").strip()[:300]
    if not key:
        import uuid
        key = f"{kind}-{uuid.uuid4().hex[:10]}"
    from .. import private_moving

    if private_moving.kept_out(ds, source, key):
        # Moved into a private section, or a message of a chat that was (`private_moving.py`): said as any deleted one.
        return {"ok": False, "why": KEPT_KEY}
    existing = db.row("SELECT id, deleted_at FROM synapse.item WHERE dataset_id = %s AND source = %s "
                      "AND source_key = %s", (ds["id"], source, key))
    if existing and existing.get("deleted_at") is None and _list(payload.get("attached_to")):
        # The same file on another email: one item, linked to each email it came on.
        return attach(ds, existing["id"], _list(payload.get("attached_to")), by=by)
    if existing and existing.get("deleted_at") is None:
        # The same thing arriving twice is an update, not a duplicate (D22).
        # Only a given title replaces the one it has; otherwise the model's part writes it again.
        return edit(ds, existing["id"], {"text": raw, **({"title": title} if given else {}), **{
            k: v for k, v in payload.items() if k not in ("text", "raw", "title")}}, by=by, hold=hold)
    if existing:
        # A tombstone keeps the key so a re-sync does not bring it back (D60, step 6).
        return {"ok": False, "why": KEPT_KEY}
    said_at = _when(payload.get("said_at")) or _now()
    meta = {k: payload[k] for k in ("from", "to", "cc", "thread", "reply_to", "task", "project", "area",
                                    "headers", "starred", "rule_for", "scope", "attached_to", "email",
                                    "file_name", "language", "status", "known", "start", "end", "place", "attendees",
                                    "name", "address", "coordinates", "file_type", "file_size", "sha256",
                                    "file_read", "file_mtime", "messages", "card_version", "gmail", "gcal",
                                    "meeting", "slack", "by_name")
            if payload.get(k) not in (None, "", [])}
    for field in ("to", "cc", "rule_for", "attached_to"):
        if field in meta:
            meta[field] = _list(meta[field])
    if kind == "topic":
        meta["norm"] = _norm_topic(title)
    if meta.get("area"):
        meta["area"] = _area_name(meta["area"])
        meta["area_by"] = "owner"
    meta["title_by"], meta["title_why"] = ("given", "it came with the item") if given else (
        "code", "none came with the item, so code took the first words of the text until the model writes one")
    meta = kinds.fill(kind, meta, title=title, said_at=said_at)
    problems = kinds.check(kind, meta)
    if problems:
        return {"ok": False, "why": " ".join(problems)}
    owner = people.reader_id(ds, payload.get("owner")) if payload.get("owner") else None
    if not owner or owner == people.EVERYONE:
        owner = datasets.me(ds)
    trace = Trace(ds["id"], "store", f"Store: {title}", by=by)
    from . import feeds

    try:
        # Every model call of storing it, here or waited for, said to be for its source (`feeds.py`).
        with feeds.about_item(source, key):
            return _store_code_part(ds, s, trace, payload, kind=kind, raw=raw, title=title, source=source, key=key,
                                    said_at=said_at, meta=meta, owner=owner, by=by, wait=wait, lane=lane, hold=hold)
    except Exception as exc:
        # Said on the run, not left running: an import tries the item again (`batch`).
        trace.finish("failed", error=f"{type(exc).__name__}: {exc}"[:500])
        raise


def _store_code_part(ds: dict, s, trace, payload: dict, *, kind: str, raw: str, title: str, source: str, key: str,
                     said_at, meta: dict, owner: str, by: str, wait: bool, lane: str, hold: bool = False) -> dict:
    started = time.time()

    with trace.step("raw", "The raw item, kept unchanged") as st:
        # Nothing is cut (D25, revised 4 October 2026): quoted replies and
        # signatures are context, so the whole text is what is searched.
        body = raw
        st.data.update({"kind": kind, "title": title, "title_by": meta["title_by"], "title_why": meta["title_why"],
                        "area": meta.get("area") or "", "area_by": meta.get("area_by") or "",
                        "source": source, "source_key": key,
                        "said_at": said_at.isoformat(), "meta": meta, "raw": raw[:20000],
                        "words": tx.words(raw), "chars": len(raw)})
    with trace.step("clean", "Nothing cut: the whole text is kept (D25)") as st:
        st.data.update({"words": tx.words(body), "chars": len(body),
                        "note": "Code cuts nothing from the text. Quoted replies, signatures and everything "
                                "else stay in, and the whole text becomes the passages, the words searched, "
                                "the embeddings and what the X-ray reads, the same for every kind of item."})

    parents = [p for p in (find_by_key(ds["id"], k) for k in _list(meta.get("attached_to"))) if p]
    if parents and not _list(payload.get("readers")) and not payload.get("sensitivity"):
        # A file is read by whoever reads the email it came on, at that email's sensitivity.
        payload = {**payload, **_parents_say(ds["id"], parents)}
    with trace.step("readers", "Readers by code, and sensitivity only if it was given with the item (D60)") as st:
        readers = people.reader_ids(ds, _list(payload.get("readers"))) or [owner]
        sens, sens_why = code_sensitivity(payload, meta)
        st.data.update({"readers": readers, "reader_names": [people.name_of(r) for r in readers],
                        "sensitivity": sens, "why": sens_why,
                        "note": "Readers decide who may see it, in every query (D38). Sensitivity "
                                "only adds restrictions; it is never the permission check. Code does not "
                                "guess it from words: the model sets it when it reads the item (X-ray)."})

    item = db.row(
        "INSERT INTO synapse.item (dataset_id, kind, source, source_key, title, raw, body, said_at, tier, "
        "tier_why, tier_by, tier_signals, sensitivity, sensitivity_why, owner, meta, status) VALUES (%s, %s, %s, "
        "%s, %s, %s, %s, %s, 1, %s, 'pending', NULL, %s, %s::jsonb, %s, %s::jsonb, 'stored') RETURNING *",
        (ds["id"], kind, source, key, title, raw, body, said_at, TIER_PENDING, sens,
         Json(_given_why(payload, sens_why)), owner, Json(meta)))
    trace.set_item(item["id"])
    set_readers(ds["id"], item["id"], readers)
    if payload.get("gold_people"):
        set_mentions_gold(ds["id"], item["id"], payload["gold_people"])

    with trace.step("words", "Passages and their words, searchable at once (D24, D52)") as st:
        made = write_passages(ds["id"], item["id"], title, body, s)
        st.data.update({"passages": made, "size_tokens": s.passage_tokens, "overlap": s.passage_overlap,
                        "configs": ["english", "synapse.bg (Bulgarian word forms)", "simple"]})

    with trace.step("code_links", "Links from the data, written by code (D30)") as st:
        made = code_links(ds, item, s)
        st.data.update({"links": made, "count": len(made)})

    if kind == "rule":
        with trace.step("rule", "A standing rule, attached, never searched (D59)") as st:
            st.data.update({"rule_for": meta.get("rule_for") or [], "scope": meta.get("scope") or "",
                            "note": "Rules load whenever what they govern is in play, and are never "
                                    "ranked, decayed or cut by a budget."})

    db.run("UPDATE synapse.item SET status = 'words' WHERE id = %s", (item["id"],))
    trace.summary.update({"code_ms": int((time.time() - started) * 1000)})
    with trace.step("queued", "The model's part, queued (D52)") as st:
        # A caller that waits runs the job itself; the delay keeps the queue's
        # own worker from taking it first.
        job = enqueue(ds["id"], "ingest", item_id=item["id"], trace_id=trace.id, priority=4,
                      delay_s=300 if (wait or hold) else 0, lane=lane)
        st.data.update({"job": job, "lane": "backfill" if lane == "backfill" else "live",
                        "note": "The tier call, embedding, link candidates, X-ray and judgement links run on the "
                                "queue" + (" (backfill lane: an import's work, which never takes a slot live "
                                           "items need)" if lane == "backfill" else "")
                                + "; the item is already found by its words."})
    db.run("UPDATE synapse.trace SET status = 'queued' WHERE id = %s", (trace.id,))
    if wait:
        from . import worker
        worker.run_job_now(job)
    return {"ok": True, "item": item["id"], "trace": trace.id, "job": job}


def set_mentions_gold(ds_id: str, item_id: str, gold) -> dict | None:
    """An item's gold people for Evaluate: the people_mentioned its X-ray should find (Q21).

    `{"people": [{"name", "emails", "phones", "handles"}], "unattributed": [{"kind", "value"}]}`;
    anything else, or nothing at all, clears it. Never read by the X-ray call itself."""
    clean = None
    if isinstance(gold, dict) and (gold.get("people") or gold.get("unattributed")):
        def strings(v):
            return [str(x).strip() for x in (v or []) if str(x).strip()]
        clean = {"people": [{"name": " ".join(str(p.get("name") or "").split()),
                             **{k: strings(p.get(k)) for k in ("emails", "phones", "handles")}}
                            for p in gold.get("people") or [] if isinstance(p, dict) and str(p.get("name") or "").strip()],
                 "unattributed": [{"kind": u.get("kind") if u.get("kind") in ("email", "phone", "handle") else "email",
                                   "value": str(u.get("value") or "").strip()}
                                  for u in gold.get("unattributed") or [] if isinstance(u, dict) and u.get("value")]}
    db.run("UPDATE synapse.item SET mentions_gold = %s::jsonb WHERE dataset_id = %s AND id = %s",
           (Json(clean) if clean else None, ds_id, item_id))
    return clean


def store_person(ds: dict, payload: dict, *, by: str = "page") -> dict:
    """A person typed or pasted into the lab: looked up by their address or phone first, made in the
    dataset's people home otherwise. Code only; no model call (decision 10)."""
    title = " ".join(str(payload.get("title") or payload.get("name") or "").split())[:200]
    raw = str(payload.get("text") or payload.get("raw") or "")
    emails = [e for e in [people.norm_email(x) for x in _list(payload.get("email")) + _list(payload.get("emails"))] if e]
    phones = [p for p in [people.norm_phone(x) for x in _list(payload.get("phone")) + _list(payload.get("phones"))] if p]
    found = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", raw)
    emails += [e for e in (people.norm_email(x) for x in found) if e and e not in emails]
    title = title or (tx.first_sentence(raw, 6) if raw and not found else "") or (emails[0] if emails else "")
    if not title and not phones:
        return {"ok": False, "why": "A person needs a name, an address or a phone number."}
    scope = people.home(ds)
    trace = Trace(scope["id"], "store", f"Person: {title or phones[0]}", by=by)
    with trace.step("match", "Matched by their identifiers first, never by name alone (decision 3)") as st:
        pid, how = None, ""
        for t, vals in (("email", emails), ("phone", phones)):
            for v in vals:
                pid = pid or people.find(scope["id"], t, v)
                how = how or (f"{t} {v}" if pid else "")
        st.data.update({"emails": emails, "phones": phones, "matched": bool(pid), "by": how or "nothing matched"})
    if pid:
        trace.set_item(pid)
        for e in emails:
            people.add_identity(scope["id"], pid, "email", e, e, f"typed into the lab ({by})")
        for p in phones:
            people.add_identity(scope["id"], pid, "phone", p, p, f"typed into the lab ({by})")
        if title:
            people.add_identity(scope["id"], pid, "name", people.norm_name(title), title, f"typed into the lab ({by})")
        trace.finish("done", matched=how)
        return {"ok": True, "item": pid, "trace": trace.id, "matched": how}
    with trace.step("made", "A new person, origin synapse (decision 5)") as st:
        readers = people.reader_ids(ds, _list(payload.get("readers"))) or [people.EVERYONE]
        try:
            person = people.create(scope, name=title or phones[0], origin="synapse", emails=emails, phones=phones,
                                   readers=readers, why=f"typed into the lab ({by})",
                                   extra={"known": True} if payload.get("known") else None,
                                   owner=datasets.me(ds) if scope["id"] == ds["id"] else None)
        except ValueError as exc:
            st.data["refused"] = str(exc)
            trace.finish("failed", error=str(exc))
            return {"ok": False, "why": str(exc), "trace": trace.id}
        trace.set_item(person["id"])
        st.data.update({"person": person["id"], "name": person["title"], "readers": readers,
                        "likely_same": people.flag_same_name(scope["id"], person["id"]),
                        "note": "Words only: no vector until something links to them (decision 10)."})
    trace.finish("done")
    return {"ok": True, "item": person["id"], "trace": trace.id}


def write_passages(ds_id: str, item_id: str, title: str, body: str, s, *, keep_vectors: bool = False) -> int:
    """The item's text pieces, numbered 1, 2, 3 in order (seq), with no ceiling.

    The X-ray passage is not one of them: it is marked by `from_xray`, has no
    seq, and is left alone here (migration 0067). Neither are passages of another
    part, such as a meeting's transcript (`meetings.py`, migration 0110), which
    their own code keeps.

    `keep_vectors` (an edit that kept the item's title): a passage whose words are exactly a passage's before
    keeps that passage's vectors, so only the passages the edit changed are embedded again (`embed_item` takes
    those with none). Task 182, step 182-36: every passage of a changed file was embedded again."""
    parts = tx.passages(body, int(s.passage_tokens), int(s.passage_overlap)) or [title or " "]
    # One statement for all of them, so the word counts (`term_delta`, migration 0071) get one
    # row per word for the whole item.
    words = [f"{title} {part}" if seq == 1 else part for seq, part in enumerate(parts, start=1)]
    made = ("to_tsvector('english', w) || to_tsvector('synapse.bg', w) || to_tsvector('simple', w || ' ' || %s)")
    with db.atomic():
        if keep_vectors:
            db.run("WITH old AS (DELETE FROM synapse.passage WHERE dataset_id = %s AND item_id = %s AND NOT from_xray "
                   "AND part = '' RETURNING text, vec, embed_model, vec_next, next_model, vec_prev, prev_model) "
                   "INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words, vec, embed_model, vec_next, "
                   "next_model, vec_prev, prev_model) "
                   f"SELECT %s, %s, n, t, {made}, o.vec, coalesce(o.embed_model, ''), o.vec_next, coalesce(o.next_model, ''), "
                   "o.vec_prev, coalesce(o.prev_model, '') FROM unnest(%s::text[], %s::text[]) WITH ORDINALITY AS x(t, w, n) "
                   "LEFT JOIN LATERAL (SELECT * FROM old WHERE old.text = x.t AND old.vec IS NOT NULL LIMIT 1) o ON true",
                   (ds_id, item_id, ds_id, item_id, tx.other_alphabet(title), parts, words))
        else:
            db.run("DELETE FROM synapse.passage WHERE dataset_id = %s AND item_id = %s AND NOT from_xray "
                   "AND part = ''", (ds_id, item_id))
            db.run(f"INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words) SELECT %s, %s, n, t, {made} "
                   "FROM unnest(%s::text[], %s::text[]) WITH ORDINALITY AS x(t, w, n)",
                   (ds_id, item_id, tx.other_alphabet(title), parts, words))
    return len(parts)


# ---------------------------------------------------------------------------------------
# storing: the model's part, on the queue
# ---------------------------------------------------------------------------------------

def model_part(ds: dict, item_id: str, trace_id: str | None, *, editing: dict | None = None) -> dict:
    """The job: everything after code's part. `editing` carries an edit's old links to re-check."""
    s = datasets.settings(ds)
    owner = datasets.owner_of(ds)
    item = get_item(ds["id"], item_id)
    if item is None or item.get("deleted_at") is not None:
        return {"ok": False, "why": "the item is gone"}
    trace = Trace(ds["id"], "store", "", trace_id=trace_id) if trace_id else Trace(
        ds["id"], "store", ("Read again: " if (editing or {}).get("reread") else "Store: ") + item["title"],
        item_id=item_id, by="worker")
    if (item.get("meta") or {}).get("by_name"):
        from . import vision

        # A picture is read into words by Synapse's eyes and goes on like any other item (217-02); a picture
        # that cannot be read, and any other file no model reads, is filed by its name as before.
        read = vision.into_item(ds, item, trace, s) if vision.can_read(item) and s.get("read_pictures", True) else {}
        if not read.get("ok"):
            return filed_by_name(ds, item, trace)
        if not s.get("picture_reading", False):
            # Its description is embedded so the picture is found by what it shows, and no one reading (claims,
            # links, named things) is made of it (Petar, 20 December 2026, task 182, step 182-35: "keep picture
            # descriptions"; that reading cost about four times the description).
            return described_picture(ds, get_item(ds["id"], item_id), trace, s)
        item = get_item(ds["id"], item_id)
    me = datasets.me(ds)
    body = item.get("body") or ""
    n_words = tx.words(body)
    tier = int(item["tier"])
    summary = {"tier_before": tier}
    # One call (D82): an item that gets an X-ray has its tier, sensitivity and area decided in that
    # call, so the separate tier call (D80) and sensitivity suggestions (D75) run only for items with
    # no X-ray, or when Tune switches them back on to compare.
    plan = one_call(item, s)
    summary["one_call"] = plan["tier"] and plan["sensitivity"]
    before_by, before_why = item.get("tier_by") or "", item.get("tier_why") or ""
    try:
        # Gathered when the call is made, so a star, a task or a reply since is in them.
        sig = code_signals(ds, item["kind"], item.get("meta") or {}, body, s, source=item.get("source") or "",
                           source_key=item.get("source_key") or "", item_id=item_id)
        if plan["tier"]:
            # Read by the X-ray call below, which decides the tier; until it answers the tier is pending.
            db.run("UPDATE synapse.item SET tier_signals = %s::jsonb WHERE id = %s", (Json(sig), item_id))
        else:
            # --- the tier call (D80): code gathers the signals, a model decides --------------
            with trace.step("tier", "Tier: signals gathered by code, decided by a model (D80)") as st:
                st.data.update({"signals": sig, "before": tier, "before_by": before_by, "before_why": before_why})
                if plan["gets_xray"]:
                    st.data["note"] = ("Tune has the separate tier call on for items that get an X-ray, so it runs "
                                       "before the X-ray, as before 4 October 2026 (D82 keeps it to compare).")
                call = tier_call(ds, item, sig, s, trace, owner)
                if call["tier"] < 1 and item["kind"] == "meeting":
                    # A meeting is never junk: its transcript passages keep their vectors (`meetings.py`).
                    call.update({"tier": 1, "why": f"a meeting from the library is never junk (the call said: "
                                                   f"{call['why']})"})
                st.data.update({**call, "prior": [s.prior_junk, s.prior_normal, s.prior_important][call["tier"]]})
                tier = call["tier"]
                db.run("UPDATE synapse.item SET tier = %s, tier_why = %s, tier_by = %s, tier_signals = %s::jsonb "
                       "WHERE id = %s", (tier, call["why"], call["by"], Json(sig), item_id))
                item.update({"tier": tier, "tier_why": call["why"], "tier_by": call["by"]})
            summary.update({"tier_call": tier, "tier_by": call["by"]})

        # --- sensitivity suggestions (D75), for items with no X-ray -----------------------
        # A decision call, so only when Tune has decision models on: since 4 October 2026 none is made
        # by default, and an item's sensitivity is the model's read in its X-ray (D82).
        if not plan["sensitivity"] and ai.backend_for("sensitivity", s) != "off":
            with trace.step("sensitivity", "Sensitivity suggestions, which can only raise (D75)") as st:
                state = _item_head(item) + "\n\n" + " ".join(body.split())[:4000]
                questions = [ai.Noul("health", "Is this about someone's health?"),
                             ai.Noul("money", "Is this about someone's personal money: their bank, salary, debt or payments?"),
                             ai.Noul("legal", "Is this about a legal matter?"),
                             ai.Noul("contact", "Does it contain private contact details: a home address, a "
                                                "personal phone, an identity number?"),
                             ai.Noul("personal", "Is it about another person's personal life rather than work?")]
                got = ai.decide("sensitivity", state, questions, ceiling="special", settings=s, trace=trace,
                                items=[item_id], owner=owner)
                st.data["decision"] = got
                flagged = [q for q, a in (got.get("answers") or {}).items() if a.get("p_yes", 0) >= s.sensitivity_noul]
                suggestion = "special" if flagged else "normal"
                current = item["sensitivity"]
                final = _ceiling([current, suggestion])
                st.data.update({"flagged": flagged, "suggestion": suggestion, "before": current, "after": final,
                                "threshold": s.sensitivity_noul,
                                "note": "It can only make an item stricter, never settle or lower it; the "
                                        "model's read in the X-ray sets the level. Readers stay the permission check."
                                        + (" Tune has these suggestions on for items that get an X-ray too, to "
                                           "compare (D82)." if plan["gets_xray"] else "")})
                why = dict(item.get("sensitivity_why") or {})
                why["decision"] = {"flagged": flagged, "backend": got.get("backend")}
                db.run("UPDATE synapse.item SET sensitivity = %s, sensitivity_why = %s::jsonb WHERE id = %s",
                       (final, Json(why), item_id))
                item["sensitivity"] = final

        # A pending tier reads as normal until the X-ray call decides it (D82).
        reading = plan["tier"] or tier >= 1

        # --- embeddings (D37); tier 0 gets none (D58) ----------------------------------
        if reading:
            with trace.step("embedding", "Embeddings of the passages (D37)") as st:
                st.data.update(embed_item(ds, item_id, s, trace, owner))
        else:
            with trace.step("embedding", "No embedding: tier 0 is found by its words only (D58)") as st:
                st.data["skipped"] = True

        # --- candidates and screening (D31, D74) ----------------------------------------
        candidates, older_claims = [], []
        if reading and item["kind"] not in ("person",):
            with trace.step("candidates", "Link candidates: structure, the item's own vector, its rarest words (D31)") as st:
                candidates, info = link_candidates(ds, item, s, trace, owner)
                st.data.update(info)
            if n_words >= int(s.xray_min_words) and older_claims_wanted(s):
                with trace.step("contradiction_screen", "Older claims screened for contradictions (D74)") as st:
                    older_claims, info = contradiction_screen(ds, item, candidates, s, trace, owner)
                    st.data.update(info)

        # --- X-ray and judgement links (D9) or a short item's links (D74) -------------
        xray = None
        if reading and plan["gets_xray"]:
            title = ("X-ray, tier, sensitivity, area, judgement links and rules in one helper call (D9, D82)"
                     if plan["tier"] else "X-ray, judgement links, sensitivity and rules in one helper call (D9)")
            with trace.step("xray", title) as st:
                xray, out = xray_call(ds, item, candidates, older_claims, s, trace, owner, editing=editing,
                                      signals=signal_lines(sig, item.get("title") or "", item.get("said_at"))
                                      if plan["tier"] else "")
                st.data.update(out)
                # Stored as data on the item and nothing else (Q21): not a passage, not searched, not
                # resolved against the people set; no identity, person item or link is made from it.
                db.run("UPDATE synapse.item SET mentions = %s::jsonb WHERE id = %s", (Json(xray["_mentions"]), item_id))
            if plan["tier"]:
                with trace.step("tier", "Tier: signals gathered by code, decided in the X-ray call (D82)") as st:
                    call = xray_tier(xray, s)
                    st.data.update({"signals": sig, "before": tier, "before_by": before_by, "before_why": before_why,
                                    **call, "prior": [s.prior_junk, s.prior_normal, s.prior_important][call["tier"]],
                                    "note": "The X-ray call read code's signals with the whole item and decided the "
                                            "tier with its reason, in the same answer as the X-ray; no separate tier "
                                            "call was made (D82). Its cost and time are the X-ray step's."})
                    tier = call["tier"]
                    if tier < 1 and item["kind"] == "meeting":
                        # A meeting is never junk: its transcript passages keep their vectors (`meetings.py`).
                        call.update({"tier": 1, "why": f"a meeting from the library is never junk (the X-ray "
                                                       f"said: {call['why']})"})
                        tier = 1
                    db.run("UPDATE synapse.item SET tier = %s, tier_why = %s, tier_by = %s WHERE id = %s",
                           (tier, call["why"], call["by"], item_id))
                    item.update({"tier": tier, "tier_why": call["why"], "tier_by": call["by"]})
                summary.update({"tier_call": tier, "tier_by": call["by"]})
            if plan["sensitivity"]:
                with trace.step("sensitivity", "Sensitivity: read in the X-ray call, which only raises what came "
                                               "with the item (D60, D82)") as st:
                    st.data.update({**out["sensitivity"],
                                    "note": "The X-ray call set the level as it read the item. A level given with "
                                            "the item, or an owner-set area of health, money, legal or finance, "
                                            "can only raise it; a model-set area in those raises it too (area step). "
                                            "No separate sensitivity suggestions were asked (D82). Readers stay "
                                            "the permission check."})
            title_step, info = write_title(ds, item, xray, trace, editing=bool(editing))
            with trace.step("title", title_step) as st:
                st.data.update(info)
            summary["title_by"] = info["by"]
            area_step(ds, item, xray, s, trace)
            silos_step(ds, item, xray, trace)
            with trace.step("quote_check", "Every claim's quote checked by code (D10)") as st:
                xray, checked = quote_check(item, xray, s)
                st.data.update(checked)
            if tier < 1:
                # Junk, as the X-ray call read it (D82): found by its words only, never embedded or linked (D58).
                with trace.step("junk", "Tier 0: its vectors removed, no links, topics or rules (D58, D82)") as st:
                    dropped = db.run("UPDATE synapse.passage SET vec = NULL, embed_model = '' WHERE dataset_id = %s "
                                     "AND item_id = %s AND vec IS NOT NULL", (ds["id"], item_id))
                    stored = {k: v for k, v in xray.items() if not k.startswith("_")}
                    db.run("UPDATE synapse.item SET xray = %s::jsonb, xray_by = %s::jsonb, xray_dropped = %s "
                           "WHERE id = %s", (Json(stored), Json({"by": "model", "model": xray.get("_model"),
                                                                 "at": _now().isoformat(), "purpose": "xray"}),
                                             int(xray.get("dropped") or 0), item_id))
                    db.run("DELETE FROM synapse.passage WHERE dataset_id = %s AND item_id = %s AND from_xray",
                           (ds["id"], item_id))
                    st.data.update({"vectors_removed": dropped, "links_proposed_not_written": len(xray.get("_links") or []),
                                    "topics_not_written": [t.get("name") for t in xray.get("_topics") or []],
                                    "note": "The X-ray call called this item junk, so it is kept and found by its "
                                            "exact words only: the vectors made before the call are removed, and "
                                            "its judgement links, topics, rules and map words are not written. Its "
                                            "gist and claims stay on the item for anyone who opens it."})
            else:
                with trace.step("xray_passage", "The X-ray as a passage of its own (D24)") as st:
                    st.data.update(write_xray(ds, item, xray, s, trace, owner))
                with trace.step("judgement_links", "Judgement links written, with type and strength (D31, D32)") as st:
                    st.data.update(write_judgement_links(ds, item, xray, candidates, older_claims, s, editing=editing))
                with trace.step("topics", "Topics: reused, matched by meaning, proposed, made or refused (D34)") as st:
                    st.data.update(write_topics(ds, item, xray, s))
                with trace.step("named", "Named things besides people, kept as linked items (217-02)") as st:
                    from . import named as named_

                    st.data.update(named_.write(ds, item, xray, s))
                with trace.step("rules", "Standing rules in the claims (D59)") as st:
                    st.data.update(write_rules(ds, item, xray, me, s))
                with trace.step("terms", "Words for the map (D16)") as st:
                    st.data.update(write_terms(ds, item, xray))
            if not plan["tier"] and XRAY_TIER.get(xray.get("_model_tier")) in (1, 2) and tier in (1, 2):
                # The separate tier call ran (Tune), so the X-ray only moves between 1 and 2, as before (D58).
                new_tier = XRAY_TIER[xray["_model_tier"]]
                if new_tier != tier:
                    # Both lines are kept: the X-ray's reading, and the tier call it moved (D58).
                    db.run("UPDATE synapse.item SET tier = %s, tier_why = %s, tier_by = 'xray' WHERE id = %s",
                           (new_tier, f"the helper model read it: {xray['_model_tier']} (the tier call had said "
                                      f"tier {tier}: {item.get('tier_why') or ''})", item_id))
                    tier = new_tier
        else:
            with trace.step("xray", "No X-ray: the raw text is short enough to be its own (D8)") as st:
                gist = (item["title"] + ": " if item.get("title") else "") + tx.first_sentence(body, int(s.claim_words))
                xray = {"x": 1, "gist": gist.strip(": "), "claims": [], "by": "code"}
                st.data.update({"skipped": tier < 1 or item["kind"] in ("person", "topic"),
                                "title": f"kept: {title_by(item)} (only the X-ray writes a title)", "words": n_words, "threshold": s.xray_min_words, "gist": xray["gist"],
                                "why": "tier 0" if tier < 1 else f"a {item['kind']}, which has no X-ray"
                                if item["kind"] in ("person", "topic") else
                                f"{n_words} words, under {s.xray_min_words}"})
                # No model read it, so it has no people mentioned (an older reading's are dropped).
                db.run("UPDATE synapse.item SET xray = %s::jsonb, xray_by = %s::jsonb, mentions = NULL WHERE id = %s",
                       (Json(xray), Json({"by": "code", "at": _now().isoformat()}), item_id))
            if item["kind"] == "note" and RULE_WORDS.match(body or "") and (item.get("owner") or me) == me:
                with trace.step("rules", "A short note worded as a standing instruction becomes a rule (D59)") as st:
                    st.data["made"] = [make_rule(ds, body.strip(), item, why="the owner's note, worded as a rule")]
            if tier >= 1 and candidates and item["kind"] not in ("person", "topic") \
                    and ai.backend_for("short_links", s) != "off":
                with trace.step("short_links", "A short item's about links, by a decision model (D74)") as st:
                    st.data.update(short_item_links(ds, item, candidates, s, trace, owner))
            if editing:
                with trace.step("recheck", "The item's judgement links re-checked (D33)") as st:
                    st.data.update(recheck_without_model(ds, item, editing))


        # --- layers and map (D53, D54, D17) -------------------------------------------
        with trace.step("layers", "Layers this item touches (D53, D54)") as st:
            from . import layers, reread
            again = bool((editing or {}).get("reread"))
            st.data.update(reread.thread_layer(ds, item_id, s) if again else layers.queue_for(ds, item_id, s, trace))
        if not again:
            with trace.step("map", "The map marked for a rebuild (D17)") as st:
                from . import mapping
                st.data.update(mapping.queue(ds, s))
        db.run("UPDATE synapse.item SET status = 'ready', updated_at = now() WHERE id = %s", (item_id,))
        summary.update({"tier": tier, "claims": len((xray or {}).get("claims") or []),
                        "links": db.value("SELECT count(*) FROM synapse.link WHERE dataset_id = %s AND "
                                          "(src = %s OR dst = %s)", (ds["id"], item_id, item_id))})
        trace.finish("done", **summary)
        return {"ok": True, **summary}
    except Exception as exc:
        if isinstance(exc, ai.PlanBusy):
            # The plan cannot answer now: the item waits, its job is tried again later (`worker._finish`).
            trace.finish("failed", error=f"waiting for the Claude plan: {exc}")
            raise
        log.exception("Synapse could not finish storing %s", item_id)
        db.run("UPDATE synapse.item SET status = 'failed' WHERE id = %s", (item_id,))
        trace.finish("failed", error=f"{type(exc).__name__}: {exc}")
        # Its job is tried again, up to `worker.MAX_TRIES` times (`worker._run_job`).
        return {"ok": False, "why": f"{type(exc).__name__}: {exc}"[:500], "failed": True,
                "unanswered": isinstance(exc, ai.Unanswered)}


def filed_by_name(ds: dict, item: dict, trace) -> dict:
    """A picture or a file no model can read, filed by its name and path, with no model call (Petar, 23 November
    2026, task 182, step 182-15: "file them by name and path without a model call"). Its words, which are its
    path, name, type and size, were made searchable by code's part, and its link to its task by code's links;
    here it is given tier 1 and a gist by code, and is ready. No vectors are made, no X-ray, no layer or map is
    touched: until then each such file cost a tier call, its vectors, link candidates and its thread's summary
    again, for a line that says what the file is called."""
    item_id = item["id"]
    with trace.step("by_name", "Filed by its name and path, with no model call (step 182-15)") as st:
        gist = (item.get("title") or "").strip() or tx.first_sentence(item.get("body") or "", 40)
        xray = {"x": 1, "gist": gist, "claims": [], "by": "code"}
        db.run("UPDATE synapse.passage SET vec = NULL, embed_model = '' WHERE dataset_id = %s AND item_id = %s "
               "AND vec IS NOT NULL", (ds["id"], item_id))
        db.run("UPDATE synapse.item SET tier = 1, tier_by = 'code', tier_why = %s, xray = %s::jsonb, "
               "xray_by = %s::jsonb, mentions = NULL, status = 'ready', updated_at = now() WHERE id = %s",
               ("a picture or a file no model can read, filed by its name and path", Json(xray),
                Json({"by": "code", "at": _now().isoformat()}), item_id))
        st.data.update({"tier": 1, "gist": gist, "model_calls": 0,
                        "note": "Found by its name, path and type in a word search, and linked to its task by code."})
    trace.finish("done", tier=1, by_name=True)
    return {"ok": True, "tier": 1, "by_name": True}


def described_picture(ds: dict, item: dict, trace, s) -> dict:
    """A picture Synapse's eyes described (`vision.into_item`), its description cut into passages, embedded and
    filed, with no further model call (Petar, 20 December 2026, task 182, step 182-35: "Build cut A, but keep
    picture descriptions"). Found by what it shows in a word or meaning search, and linked to its task by code;
    no X-ray, judgement links, topics, named things or layers are made from it. Tune's `picture_reading` puts
    the one reading back."""
    item_id = item["id"]
    owner = datasets.owner_of(ds)
    with trace.step("embedding", "Embeddings of the picture's description (D37)") as st:
        st.data.update(embed_item(ds, item_id, s, trace, owner))
    with trace.step("by_description", "Filed by its description, with no one reading (step 182-35)") as st:
        gist = (item.get("title") or "").strip() or tx.first_sentence(item.get("body") or "", 40)
        xray = {"x": 1, "gist": gist, "claims": [], "by": "code"}
        db.run("UPDATE synapse.item SET tier = 1, tier_by = 'code', tier_why = %s, xray = %s::jsonb, "
               "xray_by = %s::jsonb, mentions = NULL, status = 'ready', updated_at = now() WHERE id = %s",
               ("a picture, described by Synapse's eyes and found by that description", Json(xray),
                Json({"by": "code", "at": _now().isoformat()}), item_id))
        st.data.update({"tier": 1, "gist": gist, "model_calls_after_description": 0,
                        "note": "Its description's passages carry vectors; no claims, links or named things."})
    trace.finish("done", tier=1, described=True)
    return {"ok": True, "tier": 1, "described": True}


def embed_item(ds: dict, item_id: str, s, trace, owner) -> dict:
    rows = db.rows("SELECT id, text, from_xray FROM synapse.passage WHERE dataset_id = %s AND item_id = %s "
                   "AND vec IS NULL ORDER BY from_xray, seq", (ds["id"], item_id))
    if not rows:
        return {"passages": 0, "note": "nothing new to embed"}
    item = get_item(ds["id"], item_id) or {}
    texts = [((item.get("title") or "") + "\n" + r["text"]) if not r["from_xray"] else r["text"] for r in rows]
    return vectors.store(ds, [{"id": r["id"], "text": t} for r, t in zip(rows, texts)], trace=trace,
                         purpose="embed_passages", items=[item_id], owner=owner)
