"""Deleting an item, and taking its words out of everything that kept them (D60).

`delete` tombstones the item at once, then removes its passages, vectors, links, readers and use rows, hides and
rebuilds every layer claim that cited it, redacts it from the stored packs, the logged prompts and the debugger's
records, rebuilds the map, deletes the raw copy last, and searches every table for its phrases (`phrase_check`).
A delete cut off in the middle is found by `unfinished_deletes` and finished by `finish_delete`.

The searches of every record run in a process of their own (`redaction.py`), which calls the `_<name>_here` half
of each redactor by its name on `ingest`.

Everything here is also reached as `ingest.<name>`, which is how the rest of Rouh calls it. `ingest` imports this
module as it loads, so what this needs of `ingest` is imported inside the function that uses it, and either
may be imported first.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time

from . import datasets, db, people
from .db import Json
from .trace import Trace

#: The name these lines have always been logged under.
log = logging.getLogger("rouh.synapse.ingest")


def _phrases(raw: str) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", raw or "") if len(s.strip()) > 25]
    sentences.sort(key=len, reverse=True)
    return [s[:120] for s in sentences[:3]]


def delete(ds: dict, item_id: str, *, by: str = "page", scrub: bool = True) -> dict:
    """D60's deletion. `scrub=False` is for an item whose words are still in Master under another key, such as a
    workspace file that moved to another project: its words are not taken out of the logged prompts and the
    debugger's records, which would only cut them out of the moved copy's records too, and cost a pass over
    every record in the dataset for each such file (on 13 October 2026, 874 files of two moved tasks, about
    30 seconds each, held Rouh's page for hours)."""
    from .ingest import FROZEN_WORDS, get_item, link_rows

    if ds.get("frozen"):
        return {"ok": False, "why": FROZEN_WORDS}
    item = get_item(ds["id"], item_id)
    if item is None or item.get("deleted_at") is not None:
        return {"ok": False, "why": "There is no such item in this dataset."}
    trace = Trace(ds["id"], "delete", f"Delete: {item['title']}", by=by, item_id=item_id)
    # Passages of another part than the item's own text, such as a meeting's transcript (`meetings.py`): their
    # words are not in the raw copy, so they are read now to be looked for and taken out of the logs too.
    other = [r["text"] for r in db.rows("SELECT text FROM synapse.passage WHERE dataset_id = %s AND item_id = %s "
                                        "AND part <> '' ORDER BY part, seq", (ds["id"], item_id))]
    phrases = _phrases(item["raw"]) + (_phrases("\n".join(other)) if other else [])
    with trace.step("tombstone", "Tombstoned: out of every search from this moment (D60, step 1)") as st:
        db.run("UPDATE synapse.item SET deleted_at = now(), status = 'deleted' WHERE id = %s", (item_id,))
        db.run("UPDATE synapse.job SET done_at = now(), error = 'the item was deleted' WHERE dataset_id = %s "
               "AND item_id = %s AND done_at IS NULL", (ds["id"], item_id))
        st.data.update({"source_key": item["source_key"], "kind": item["kind"]})
    if ds.get("master") and item["kind"] == "person" and (item.get("meta") or {}).get("icloud"):
        with trace.step("icloud", "A contact: deleted from iCloud too, and so from the phone") as st:
            from . import contacts

            st.data["job"] = contacts.delete_soon(ds, item, by=by)
    with trace.step("derived", "Everything built from it (D60, step 2)") as st:
        derived = db.rows("SELECT child_table, child_id FROM synapse.derived WHERE dataset_id = %s AND item_id = %s",
                          (ds["id"], item_id))
        layer_rows = db.rows("SELECT DISTINCT l.src AS id, i.title, i.meta FROM synapse.link l JOIN synapse.item i "
                             "ON i.dataset_id = l.dataset_id AND i.id = l.src WHERE l.dataset_id = %s AND l.dst = %s "
                             "AND l.type = 'built_from' AND i.deleted_at IS NULL", (ds["id"], item_id))
        rules_from = db.rows("SELECT id, title FROM synapse.item WHERE dataset_id = %s AND kind = 'rule' AND "
                             "meta->>'made_from' = %s AND deleted_at IS NULL", (ds["id"], item_id))
        st.data.update({"derived_rows": derived, "layers": [r["title"] for r in layer_rows],
                        "rules_made_from_it": [r["title"] for r in rules_from]})
    with trace.step("dreams", "Dreaming's changes and notes that depend on it, put back and removed (D92)") as st:
        from . import dreaming

        st.data.update(dreaming.forget_item(ds["id"], item_id) if dreaming.ready() else {"skipped": True})
    with trace.step("indexes", "Passages, vectors and words deleted (D60, step 2)") as st:
        counts = db.row("SELECT count(*) AS passages, count(vec) AS vectors FROM synapse.passage "
                        "WHERE dataset_id = %s AND item_id = %s", (ds["id"], item_id)) or {}
        db.run("DELETE FROM synapse.passage WHERE dataset_id = %s AND item_id = %s", (ds["id"], item_id))
        st.data.update(counts)
    with trace.step("links", "Links in and out deleted (D60, step 2)") as st:
        links = link_rows(ds["id"], item_id)
        linked_people = [l["dst"] for l in links if l["src"] == item_id and l["dst_kind"] == "person"]
        db.run("DELETE FROM synapse.link WHERE dataset_id = %s AND (src = %s OR dst = %s)", (ds["id"], item_id, item_id))
        st.data.update({"deleted": [{"type": l["type"], "from": l["src_title"], "to": l["dst_title"],
                                     "strength": l["strength"], "origin": l["origin"]} for l in links],
                        "count": len(links)})
        if item["kind"] == "person":
            # A person is linked from every dataset of their owner, and is matched by their identifiers.
            st.data["links_from_other_datasets"] = db.run("DELETE FROM synapse.link WHERE dst = %s", (item_id,))
            st.data["identities"] = db.run("DELETE FROM synapse.identity WHERE item_id = %s", (item_id,))
        if linked_people:
            st.data["people_values"] = people.linked(ds, linked_people).get("values")
    with trace.step("readers_use", "Readers, use rows and versions deleted (D60, step 2)") as st:
        readers = db.run("DELETE FROM synapse.reader WHERE dataset_id = %s AND item_id = %s", (ds["id"], item_id))
        uses = db.run("DELETE FROM synapse.use WHERE dataset_id = %s AND item_id = %s", (ds["id"], item_id))
        versions = db.run("DELETE FROM synapse.item_version WHERE dataset_id = %s AND item_id = %s", (ds["id"], item_id))
        props = db.run("DELETE FROM synapse.topic_proposal WHERE dataset_id = %s AND item_id = %s", (ds["id"], item_id))
        words = db.run("DELETE FROM synapse.word_proposal WHERE dataset_id = %s AND item_id = %s", (ds["id"], item_id))
        db.run("DELETE FROM synapse.derived WHERE dataset_id = %s AND item_id = %s", (ds["id"], item_id))
        st.data.update({"readers": readers, "use_rows": uses, "versions": versions, "topic_proposals": props,
                        "word_proposals": words})
    with trace.step("layers", "Layer claims citing it hidden, layers rebuilt without it (D60, step 3)") as st:
        from . import layers
        hidden = []
        for layer in layer_rows:
            hidden.append(layers.hide_claims_from(ds, layer["id"], item_id))
            layers.queue_rebuild(ds, layer["id"], "an item it was built from was deleted")
        for rule in rules_from:
            hidden.append({"rule": rule["title"], "kept": True,
                           "note": "A rule is the owner's own and stays; its source is gone."})
        st.data["layers"] = hidden
    if scrub:
        with trace.step("queries", "Stored packs and answers that held it, redacted") as st:
            packs = db.rows("SELECT id FROM synapse.query WHERE dataset_id = %s AND pack::text LIKE %s",
                            (ds["id"], f"%{item_id}%"))
            for q in packs:
                redact_query(ds["id"], q["id"], item_id)
            st.data["queries"] = len(packs)
    else:
        # Its words are still in Master, so stored packs keep them like the logs do; the search of every stored
        # pack was 8 seconds an item, most of a take-out (20 December 2026, step 182-35).
        with trace.step("queries", "Stored packs left as they are: its words are still in Master") as st:
            st.data["why"] = "moved or filed again"
    with trace.step("map", "The map rebuilt (D60, step 4)") as st:
        from . import mapping
        st.data.update(mapping.queue(ds, datasets.settings(ds), force=True))
    if scrub:
        with trace.step("logged_prompts", "Logged prompts redacted (D60, step 5)") as st:
            st.data.update(redact_logs(ds, item_id, {**item, "raw": "\n".join([item.get("raw") or ""] + other)}))
        with trace.step("debugger_record", "Its words taken out of the debugger's own earlier record") as st:
            st.data.update(redact_traces(ds, item, trace.id))
            if other:
                st.data["transcript"] = redact_question_traces(ds, item_id, other, trace.id)
    else:
        with trace.step("words_kept", "Its words left in the logs and records: they are still in Master elsewhere") as st:
            st.data["why"] = "moved"
    with trace.step("raw", "The raw copy deleted last; the tombstone keeps id, key and date (D60, step 6)") as st:
        db.run("UPDATE synapse.item SET raw = '', body = '', title = '', xray = NULL, xray_by = NULL, "
               "meta = %s::jsonb WHERE id = %s", (Json({"deleted": True}), item_id))
        st.data.update({"kept": {"id": item_id, "source_key": item["source_key"],
                                 "said_at": str(item.get("said_at") or "")}})
    if not scrub:
        trace.finish("done", left=0)
        return {"ok": True, "item": item_id, "trace": trace.id}
    with trace.step("check", "Every table searched for its phrases (D60, the nightly check)") as st:
        st.data.update(phrase_check(ds, phrases))
    trace.finish("done", left=st.data.get("found_total", 0))
    return {"ok": True, "item": item_id, "trace": trace.id}


def unfinished_deletes(ds_id: str, older_s: int = 3600) -> list[str]:
    """Items forgotten whose forget was cut off before its last step (a restart in the middle of the redaction):
    tombstoned, yet their own words, title or X-ray are still there (task 85, item 6: 308 of 10,031 on
    20 December 2026, the oldest from 5 October)."""
    return [str(r["id"]) for r in db.rows(
        "SELECT id FROM synapse.item WHERE dataset_id = %s AND deleted_at IS NOT NULL AND status = 'deleted' AND "
        "alias_of IS NULL AND "   # a person folded into another keeps its words, so the fold can be undone
        "deleted_at < now() - make_interval(secs => %s) AND (raw <> '' OR body <> '' OR title <> '' OR xray IS NOT NULL) "
        "ORDER BY deleted_at", (ds_id, older_s))]


def finish_delete(ds: dict, item_id: str, *, by: str = "worker") -> dict:
    """A forget that was cut off, finished: every step of `delete` after the tombstone done again (each is safe to
    do twice), then its own words wiped. Its words are taken out of the logs and records unless it was a move
    (its first trace kept them on purpose, `delete(scrub=False)`)."""
    item = db.row("SELECT * FROM synapse.item WHERE dataset_id = %s AND id = %s AND deleted_at IS NOT NULL",
                  (ds["id"], item_id))
    if item is None:
        return {"ok": False, "why": "not a forgotten item"}
    first = db.row("SELECT t.id, bool_or(s.name = 'words_kept') AS moved, bool_or(s.name = 'raw') AS scrubbed FROM "
                   "synapse.trace t LEFT JOIN synapse.trace_step s ON s.trace_id = t.id WHERE t.item_id = %s AND "
                   "t.kind = 'delete' AND t.title NOT LIKE 'Delete finished%%' GROUP BY t.id, t.started_at "
                   "ORDER BY t.started_at LIMIT 1", (item_id,))
    moved = bool(first and first["moved"])
    # The redaction is done again only for a forget cut off before it finished (its first record never reached the
    # raw copy). One that got past it, or an item taken out by code with no forget of its own (a clean-up of
    # Rouh's own rules), only has its words wiped: the redaction is the slow part restarts used to cut off.
    if not first or first["scrubbed"]:
        moved = True
    trace = Trace(ds["id"], "delete", f"Delete finished: {item['title']}", by=by, item_id=item_id)
    with trace.step("rest", "The steps after the tombstone, done again (a forget that was cut off)") as st:
        from . import dreaming

        if dreaming.ready():
            st.data["dreams"] = dreaming.forget_item(ds["id"], item_id)
        st.data["passages"] = db.run("DELETE FROM synapse.passage WHERE dataset_id = %s AND item_id = %s", (ds["id"], item_id))
        st.data["links"] = db.run("DELETE FROM synapse.link WHERE dataset_id = %s AND (src = %s OR dst = %s)",
                                  (ds["id"], item_id, item_id))
        for table in ("reader", "use", "item_version", "topic_proposal", "word_proposal", "derived"):
            st.data[table] = db.run(f"DELETE FROM synapse.{table} WHERE dataset_id = %s AND item_id = %s",
                                    (ds["id"], item_id))
    if not moved:
        with trace.step("scrub", "Stored packs, logged prompts and the debugger's records redacted") as st:
            packs = db.rows("SELECT id FROM synapse.query WHERE dataset_id = %s AND pack::text LIKE %s",
                            (ds["id"], f"%{item_id}%"))
            for q in packs:
                redact_query(ds["id"], q["id"], item_id)
            st.data["queries"] = len(packs)
            st.data["logs"] = redact_logs(ds, item_id, item)
            st.data["records"] = redact_traces(ds, item, trace.id)
    with trace.step("raw", "The raw copy deleted last; the tombstone keeps id, key and date") as st:
        db.run("UPDATE synapse.item SET raw = '', body = '', title = '', xray = NULL, xray_by = NULL, "
               "meta = %s::jsonb WHERE id = %s", (Json({"deleted": True}), item_id))
    trace.finish("done")
    return {"ok": True, "item": item_id, "moved": moved, "trace": trace.id}


def _item_lines(item: dict) -> list[str]:
    lines = [l.strip() for l in re.split(r"\n+", item.get("raw") or "") if len(l.strip()) >= 20]
    lines += [s.strip() for s in re.split(r"(?<=[.!?])\s+", item.get("raw") or "") if len(s.strip()) >= 25]
    if len(item.get("body") or "") >= 20:
        lines.append(item["body"])
    x = item.get("xray") or {}
    for c in x.get("claims") or []:
        for key in ("c", "q"):
            if len(c.get(key) or "") >= 15:
                lines.append(c[key])
    if len(x.get("gist") or "") >= 20:
        lines.append(x["gist"])
    return sorted(set(lines), key=len, reverse=True)


class _Gentle:
    """Rests a background thread for as long as it has just worked. Matching words against every record is
    pure Python and holds the GIL, so without a rest the page's event loop waits behind it for every step
    (13 October 2026: /health took 48 seconds while one file's words were looked for). On the main thread
    it never sleeps, since the event loop would only wait longer."""

    BURST = 0.05

    def __init__(self) -> None:
        self.on = threading.current_thread() is not threading.main_thread()
        self.since = time.monotonic()

    def __call__(self) -> None:
        worked = time.monotonic() - self.since
        if self.on and worked >= self.BURST:
            time.sleep(worked)
            self.since = time.monotonic()


def _redaction_rows(sql: str, params=()):
    """Read a redaction's records a page at a time, never its whole history.

    Four resumed forgets used to each keep every trace's JSON in memory, exhausting the server's
    memory and starving its event loop. Keyset pages also let the caller update records without
    keeping a database cursor or a transaction open while it works. Stop at the last id present
    when the scan starts, as the old single read did, so new records cannot prolong it forever.
    The SQL is supplied only by the redactors below and must select a unique, ordered id.
    """
    params = tuple(params)
    source = f"({sql}) AS redaction"
    end = db.value(f"SELECT id FROM {source} ORDER BY id DESC LIMIT 1", params)
    if end is None:
        return
    after = None
    while True:
        bounds = "id <= %s" + (" AND id > %s" if after is not None else "")
        batch = db.rows(f"SELECT * FROM {source} WHERE {bounds} ORDER BY id LIMIT %s",
                        (*params, end, *((after,) if after is not None else ()), 32))
        if not batch:
            return
        after = batch[-1]["id"]
        yield from batch


def _words_of(item: dict) -> dict:
    """The parts of an item `_item_lines` reads, to be handed to the search's own process."""
    return {"raw": item.get("raw") or "", "body": item.get("body") or "", "xray": item.get("xray") or {}}


def redact_traces(ds: dict, item: dict, keep_trace: str) -> dict:
    """The store, edit and query records showed the item's words; they go too. Every record is read, so it
    runs in a process of its own, one at a time (`redaction.py`, 20 December 2026)."""
    from . import redaction

    return redaction.apart("redact_traces", ds_id=str(ds["id"]), item=_words_of(item), keep_trace=str(keep_trace))


def _redact_traces_here(ds_id: str, item: dict, keep_trace: str) -> dict:
    from .redaction import Matcher

    lines = _item_lines(item)
    variants = Matcher(lines + [json.dumps(l, ensure_ascii=False)[1:-1] for l in lines])
    steps = _redaction_rows("SELECT id, data::text AS data FROM synapse.trace_step WHERE dataset_id = %s AND trace_id <> %s",
                            (ds_id, keep_trace))
    changed = 0
    rest = _Gentle()
    for st in steps:
        rest()
        new, hits = _redact_json(st["data"], variants, STEP_GONE)
        if hits:
            db.run("UPDATE synapse.trace_step SET data = %s::jsonb WHERE id = %s", (new, st["id"]))
            changed += 1
    answers = _redaction_rows("SELECT id, answer::text AS answer FROM synapse.query WHERE dataset_id = %s", (ds_id,))
    answered = 0
    for q in answers:
        rest()
        new, hits = _redact_json(q["answer"] or "", variants, ANSWER_GONE)
        if hits:
            db.run("UPDATE synapse.query SET answer = %s::jsonb WHERE id = %s", (new, q["id"]))
            answered += 1
    return {"steps_redacted": changed, "answers_redacted": answered}


def redact_question_traces(ds: dict, item_id: str, texts: list[str], keep_trace: str) -> dict:
    """The words of an item's other passages (a meeting's transcript) taken out of the records of the
    questions whose pack held the item: the only records that ever show those passages."""
    from . import redaction

    return redaction.apart("redact_question_traces", ds_id=str(ds["id"]), item_id=str(item_id), texts=list(texts),
                           keep_trace=str(keep_trace))


def _redact_question_traces_here(ds_id: str, item_id: str, texts: list[str], keep_trace: str) -> dict:
    from .redaction import Matcher

    lines = _item_lines({"raw": "\n".join(texts)})
    variants = Matcher(lines + [json.dumps(l, ensure_ascii=False)[1:-1] for l in lines])
    steps = _redaction_rows("SELECT s.id, s.data::text AS data FROM synapse.trace_step s JOIN synapse.query q ON "
                            "q.trace_id = s.trace_id WHERE q.dataset_id = %s AND s.trace_id <> %s AND q.pack::text LIKE %s",
                            (ds_id, keep_trace, f"%{item_id}%"))
    changed = 0
    rest = _Gentle()
    for st in steps:
        rest()
        new, hits = _redact_json(st["data"], variants, STEP_GONE)
        if hits:
            db.run("UPDATE synapse.trace_step SET data = %s::jsonb WHERE id = %s", (new, st["id"]))
            changed += 1
    answered = 0
    for q in _redaction_rows("SELECT id, answer::text AS answer FROM synapse.query WHERE dataset_id = %s AND pack::text LIKE %s",
                             (ds_id, f"%{item_id}%")):
        rest()
        new, hits = _redact_json(q["answer"] or "", variants, ANSWER_GONE)
        if hits:
            db.run("UPDATE synapse.query SET answer = %s::jsonb WHERE id = %s", (new, q["id"]))
            answered += 1
    return {"question_steps_redacted": changed, "answers_redacted": answered}


def redact_query(ds_id: str, query_id: str, item_id: str) -> None:
    """A stored pack held the item: its lines go, from the list and from the text."""
    q = db.row("SELECT pack FROM synapse.query WHERE id = %s", (query_id,))
    pack = (q or {}).get("pack") or {}
    for part in (pack, pack.get("more") or {}):
        for entry in part.get("items") or []:
            if entry.get("id") == item_id:
                if part.get("text") and entry.get("lines"):
                    part["text"] = part["text"].replace(entry["lines"], f"[{entry.get('n')}] [deleted]")
                entry["lines"] = "[deleted]"
                entry["title"] = "[deleted]"
    db.run("UPDATE synapse.query SET pack = %s::jsonb WHERE id = %s", (Json(pack), query_id))


def _redact_text(text: str, lines: list[str]) -> tuple[str, int]:
    hits = 0
    for line in lines:
        if line and line in text:
            hits += text.count(line)
            text = text.replace(line, "[deleted]")
    return text, hits


#: What a record is replaced by when the words cannot be taken out of it and leave it whole.
STEP_GONE = {"redacted": "this step held a deleted item's words"}
#: An answer keeps the shape everything that shows one reads.
ANSWER_GONE = {"answer": "[deleted]", "cited": [], "cited_ids": [], "not_in_memory": False,
               "redacted": "this answer held a deleted item's words"}


def _storable(text: str) -> bool:
    """Whether PostgreSQL takes this text as jsonb. It refuses the null character, which Python's reader
    allows; a doubled backslash cut in half can leave one spelled out."""
    try:
        json.dumps(json.loads(text), ensure_ascii=False).encode()
    except ValueError:
        return False
    return "\\u0000" not in text


def _redact_json(text: str, variants, gone: dict) -> tuple[str, int]:
    """`_redact_text` on a record's JSON, always leaving JSON the database takes.

    The words are looked for in the JSON as it is written, so taking them out can cut it in the wrong place: a line
    that ends with a backslash leaves the string it was in open. An answer cut that way was refused by the
    database, and the forget failed on every try, with the item's own words still kept (27 December 2026).
    Then the words are taken out of each text inside the record instead, and a record that still holds them, as
    one whose own structure they match, goes whole for `gone`."""
    new, hits = _redact_text(text, variants.candidates(text))
    if not hits or _storable(new):
        return new, hits

    def clean(value):
        if isinstance(value, str):
            return _redact_text(value, variants.candidates(value))[0]
        if isinstance(value, list):
            return [clean(v) for v in value]
        if isinstance(value, dict):
            return {clean(k): clean(v) for k, v in value.items()}
        return value

    new = json.dumps(clean(json.loads(text)), ensure_ascii=False)
    if _redact_text(new, variants.candidates(new))[1]:
        new = json.dumps(gone)
    return new, hits


def redact_logs(ds: dict, item_id: str, item: dict) -> dict:
    """Find every logged model request that held the item, and take its words out (D60, step 5)."""
    traces = [r["trace_id"] for r in db.rows(
        "SELECT DISTINCT trace_id FROM synapse.call WHERE dataset_id = %s AND %s::uuid = ANY(items) "
        "AND trace_id IS NOT NULL", (ds["id"], item_id))]
    subjects = [f"synapse/{ds['id']}/{t}" for t in traces]
    lines = _item_lines(item)
    if not subjects or not lines:
        return {"requests": 0, "pieces": 0, "note": "no logged request held it"}
    return _redact_requests(subjects, lines)


def _redact_requests(subjects: list[str], lines: list[str]) -> dict:
    """Every logged request of these subjects searched for the lines, in a process of its own (`redaction.py`)."""
    from . import redaction

    return redaction.apart("redact_requests", subjects=list(subjects), lines=list(lines))


def _redact_requests_here(subjects: list[str], lines: list[str]) -> dict:
    from .redaction import Matcher

    plain = Matcher(lines)
    both = Matcher(lines + [json.dumps(l, ensure_ascii=False)[1:-1] for l in lines])
    requests = _redaction_rows("SELECT id, system_piece, message_pieces, text FROM llm_requests WHERE subject = ANY(%s)",
                               (subjects,))
    pieces_done, hits_total, requests_done = set(), 0, 0
    rest = _Gentle()
    for r in requests:
        requests_done += 1
        rest()
        new_text, hits = _redact_text(r.get("text") or "", plain.candidates(r.get("text") or ""))
        if hits:
            db.run("UPDATE llm_requests SET text = %s WHERE id = %s", (new_text, r["id"]))
            hits_total += hits
        for digest in list(r.get("message_pieces") or []) + [r.get("system_piece")]:
            if not digest or digest in pieces_done:
                continue
            pieces_done.add(digest)
            piece = db.row("SELECT body FROM llm_pieces WHERE hash = %s", (digest,))
            if not piece:
                continue
            body = piece["body"] if isinstance(piece["body"], str) else json.dumps(piece["body"], ensure_ascii=False)
            new_body, hits = _redact_text(body, both.candidates(body))
            if hits:
                hits_total += hits
                db.run("UPDATE llm_pieces SET body = %s WHERE hash = %s", (new_body, digest))
    return {"requests": requests_done, "pieces_checked": len(pieces_done), "redacted_places": hits_total}


def redact_logs_for_dataset(ds: dict) -> int:
    try:
        items = db.rows("SELECT id, raw, body, xray FROM synapse.item WHERE dataset_id = %s AND kind NOT IN "
                        "('person', 'topic')", (ds["id"],))
        lines = []
        for it in items:
            lines += [l.strip() for l in re.split(r"\n+", it.get("raw") or "") if len(l.strip()) >= 30]
        lines = sorted(set(lines), key=len, reverse=True)[:3000]
        subjects = [r["subject"] for r in db.rows("SELECT DISTINCT subject FROM llm_requests WHERE subject LIKE %s",
                                                  (f"synapse/{ds['id']}/%",))]
        if not subjects or not lines:
            return 0
        return _redact_requests(subjects, lines).get("requests", 0)
    except Exception:  # noqa: BLE001 - the dataset still goes
        log.exception("the logged prompts of a deleted dataset could not be redacted")
        return 0


def phrase_check(ds: dict, phrases: list[str]) -> dict:
    """Search every table that could hold an item's words, for each of its phrases."""
    found, total = [], 0
    places = [("synapse.item", "raw || ' ' || body || ' ' || title || ' ' || coalesce(xray::text, '')", True),
              ("synapse.passage", "text", True), ("synapse.item_version", "raw || coalesce(xray::text, '')", True),
              ("synapse.query", "pack::text || answer::text", True),
              ("synapse.trace_step", "data::text", True),
              ("llm_requests", "coalesce(text, '')", False), ("llm_pieces", "body::text", False)]
    for phrase in phrases:
        row_counts = {}
        for table, column, scoped in places:
            sql = f"SELECT count(*) FROM {table} WHERE {column} LIKE %s"
            params = [f"%{phrase}%"]
            if scoped:
                sql += " AND dataset_id = %s"
                params.append(ds["id"])
            try:
                n = int(db.value(sql, params) or 0)
            except Exception:  # noqa: BLE001
                n = -1
            if n:
                row_counts[table] = n
        total += sum(v for v in row_counts.values() if v > 0)
        shown = " ".join(phrase.split()[:4]) + " ..."
        found.append({"phrase": shown, "found_in": row_counts})
    return {"phrases": found, "found_total": total,
            "note": "Each phrase is shown by its first words only, so this record does not keep it. "
                    "Every table should say nothing. Backups keep them until they expire (Q9)."}
