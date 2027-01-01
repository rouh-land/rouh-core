"""Editing an item (D27, D33): the old version kept, the item written again, and the model's part after it.

`edit` is code's part, done at once; a person's own fields and identifiers are `edit_person`, by code alone; and
`model_part_of_edit` is the job that reads the item again, re-checks its links and rebuilds the layers made from it.

`ingest` gives the names the rest of Rouh and the other parts of storing use, as `ingest.<name>`. It imports this
module as it loads, so what this needs of another part is imported from `ingest` inside the function that uses it,
and either may be imported first.
"""
from __future__ import annotations

import difflib

from . import datasets, db, kinds, people, text as tx
from .db import Json
from .trace import Trace


def edit(ds: dict, item_id: str, changes: dict, *, by: str = "page", hold: bool = False) -> dict:
    from .ingest import FROZEN_WORDS, get_item

    if ds.get("frozen"):
        return {"ok": False, "why": FROZEN_WORDS}
    item = get_item(ds["id"], item_id)
    if item is None or item.get("deleted_at") is not None:
        return {"ok": False, "why": "There is no such item in this dataset."}
    if item["kind"] == "dream":
        return {"ok": False, "why": "A dream is changed, locked or deleted in the dream journal."}
    from . import feeds

    # Every model call of the edit said to be for the item's source (`feeds.py`).
    with feeds.about_item(item.get("source") or "", item.get("source_key") or ""):
        return _edit(ds, item, item_id, changes, by=by, hold=hold)


def _edit(ds: dict, item: dict, item_id: str, changes: dict, *, by: str, hold: bool) -> dict:
    from .ingest import (_area_name, _list, _when, code_links, enqueue, get_item, link_rows, readers_of, set_readers,
                         write_passages)

    if item["kind"] == "person":
        return edit_person(ds, item, changes, by=by)
    s = datasets.settings(ds)
    trace = Trace(ds["id"], "edit", f"Edit: {item['title']}", by=by, item_id=item_id)
    new_raw = str(changes.get("text") if changes.get("text") is not None else changes.get("raw", item["raw"]) or "")
    new_raw = new_raw.replace("\x00", "")  # as in `store`
    new_title = " ".join(str(changes.get("title") or item["title"]).split())[:300]
    meta = dict(item.get("meta") or {})
    for k in ("from", "to", "cc", "thread", "reply_to", "task", "project", "starred", "rule_for", "known",
              # What Synapse Master notices a change by (`master.py`): kept up to date by an edit too.
              "file_name", "file_type", "file_size", "file_mtime", "sha256", "messages", "card_version", "gcal",
              # A meeting's own facts from the library (`meetings.py`).
              "meeting",
              # A Slack conversation's day: where, whose, and what it was when kept (`rouh/slack.py`).
              "slack",
              # A picture or file filed by its name, with no model call (`filed_by_name`).
              "by_name"):
        if k in changes and changes[k] not in (None,):
            meta[k] = _list(changes[k]) if k in ("to", "cc", "rule_for") else changes[k]
    if changes.get("area") is not None:
        # The owner's area always wins: once they change it, the model never sets it again (D16).
        area = _area_name(changes["area"])
        if area != (meta.get("area") or ""):
            meta.pop("area_proposed", None)
            if area:
                meta["area"] = area
            else:
                meta.pop("area", None)
            meta.update({"area_by": "owner", "area_why": f"set by an edit ({by})" if area else
                         f"taken off by an edit ({by}), so the item stays under General"})
    if new_title != item["title"]:
        meta.update({"title_by": "given", "title_why": f"set by an edit ({by})"})
    said_at = _when(changes.get("said_at")) or item.get("said_at")
    for k in ("start", "end", "place", "attendees", "name", "address", "coordinates"):
        if k in changes and changes[k] not in (None,):
            meta[k] = _list(changes[k]) if k == "attendees" else changes[k]
    problems = kinds.check(item["kind"], kinds.fill(item["kind"], meta, title=new_title, said_at=said_at))
    if problems:
        return {"ok": False, "why": " ".join(problems)}
    with trace.step("diff", "What changed") as st:
        diff = list(difflib.unified_diff((item["raw"] or "").splitlines(), new_raw.splitlines(),
                                         "before", "after", lineterm="", n=1))
        meta_changed = {k: {"before": (item.get("meta") or {}).get(k), "after": meta.get(k)}
                        for k in set(meta) | set(item.get("meta") or {})
                        if meta.get(k) != (item.get("meta") or {}).get(k) and k != "pending_rules"}
        st.data.update({"diff": diff[:400], "title": {"before": item["title"], "after": new_title}
                        if new_title != item["title"] else None, "meta": meta_changed,
                        "readers": changes.get("readers")})
        # An item stored before nothing was cut (D25) has a body shorter than its raw text:
        # an edit that changes nothing else still makes its searchable text whole.
        whole_again = (item.get("body") or "") != new_raw
        if whole_again and not diff:
            st.data["note"] = ("The text is unchanged, but its searchable copy was trimmed from it under the old cutting rule, "
                               "so it is made whole again.")
        if not diff and not whole_again and new_title == item["title"] and not meta_changed \
                and not changes.get("readers") and not changes.get("sensitivity"):
            st.data["note"] = "Nothing changed, so nothing is rebuilt."
            trace.finish("done", unchanged=True)
            return {"ok": True, "item": item_id, "trace": trace.id, "unchanged": True}
    with trace.step("version", "The old version kept (D27)") as st:
        keep_days = int(s.version_days)
        db.run("INSERT INTO synapse.item_version (dataset_id, item_id, version, title, raw, meta, xray, xray_by, "
               "keep_until, why) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, "
               "now() + make_interval(days => %s), %s)",
               (ds["id"], item_id, item["version"], item["title"], item["raw"], Json(item.get("meta") or {}),
                Json(item.get("xray")) if item.get("xray") is not None else None,
                Json(item.get("xray_by")) if item.get("xray_by") is not None else None, keep_days,
                f"edited by {by}"))
        st.data.update({"version": item["version"], "kept_days": keep_days,
                        "note": "Kept, not searchable; the X-ray before can be compared with the new one."})
    body = new_raw
    old_links = [l for l in link_rows(ds["id"], item_id) if l["src"] == item_id and l["origin"] in ("model", "decision")]
    with trace.step("rewrite", "The item rewritten, its passages and words made again from the whole text (D24, D25)") as st:
        old_passages = db.value("SELECT count(*) FROM synapse.passage WHERE dataset_id = %s AND item_id = %s",
                                (ds["id"], item_id))
        db.run("UPDATE synapse.item SET raw = %s, body = %s, title = %s, meta = %s::jsonb, said_at = %s, "
               "version = version + 1, updated_at = now(), status = 'words' WHERE id = %s",
               (new_raw, body, new_title, Json(meta), said_at, item_id))
        if changes.get("readers"):
            set_readers(ds["id"], item_id, people.reader_ids(ds, _list(changes["readers"])))
        if changes.get("sensitivity") in ("normal", "private", "special"):
            why = dict(item.get("sensitivity_why") or {})
            why.update({"given": changes["sensitivity"], "code": f"given with the edit, by {by}"})
            db.run("UPDATE synapse.item SET sensitivity = %s, sensitivity_why = %s::jsonb WHERE id = %s",
                   (changes["sensitivity"], Json(why), item_id))
        # Every passage of the item's own text and its X-ray passage; another part's, such as a meeting's
        # transcript, is its own code's to keep (`meetings.py`). The X-ray passage here, the text's own in
        # `write_passages`, which keeps the vectors of those whose words did not change.
        db.run("DELETE FROM synapse.passage WHERE dataset_id = %s AND item_id = %s AND part = '' AND from_xray",
               (ds["id"], item_id))
        made = write_passages(ds["id"], item_id, new_title, body, s, keep_vectors=new_title == item["title"])
        st.data.update({"passages_before": old_passages, "passages_after": made,
                        "readers": readers_of(ds["id"], item_id),
                        "reader_names": [people.name_of(r) for r in readers_of(ds["id"], item_id)]})
    with trace.step("code_links", "Code links recomputed (D33)") as st:
        before = {(l["type"], l["dst"]) for l in link_rows(ds["id"], item_id) if l["src"] == item_id and l["origin"] == "code"}
        was_people = [l["dst"] for l in link_rows(ds["id"], item_id) if l["src"] == item_id and l["dst_kind"] == "person"]
        db.run("DELETE FROM synapse.link WHERE dataset_id = %s AND src = %s AND origin = 'code'", (ds["id"], item_id))
        item2 = get_item(ds["id"], item_id)
        made = code_links(ds, item2, s)
        after = {(l["type"], l["to_id"]) for l in made}
        gone = set(was_people) - {l["to_id"] for l in made}
        if gone:
            st.data["people_values"] = people.linked(ds, gone).get("values")
        st.data.update({"links": made, "added": [f"{t} {d}" for t, d in after - before],
                        "removed": [f"{t} {d}" for t, d in before - after], "kept": len(after & before)})
    with trace.step("layers_touched", "Layers built from this item, to rebuild (D54)") as st:
        layers_from = db.rows("SELECT DISTINCT l.src AS layer_id, i.title FROM synapse.link l JOIN synapse.item i "
                              "ON i.dataset_id = l.dataset_id AND i.id = l.src WHERE l.dataset_id = %s AND l.dst = %s "
                              "AND l.type = 'built_from' AND i.deleted_at IS NULL", (ds["id"], item_id))
        st.data["layers"] = [r["title"] for r in layers_from]
    with trace.step("queued", "The model's part queued: X-ray rebuilt, links re-checked") as st:
        job = enqueue(ds["id"], "reingest", item_id=item_id, trace_id=trace.id, priority=2,
                      delay_s=300 if hold else 0, payload={"links": [{k: l[k] for k in ("id", "type", "dst", "strength", "dst_title", "dst_kind")}
                                         for l in old_links],
                               "old_xray": item.get("xray"), "layers": [r["layer_id"] for r in layers_from]})
        st.data.update({"job": job, "judgement_links_to_recheck": len(old_links)})
    db.run("UPDATE synapse.trace SET status = 'queued' WHERE id = %s", (trace.id,))
    return {"ok": True, "item": item_id, "trace": trace.id, "job": job}


PERSON_FIELDS = ("organisation", "birthday", "note", "relationship", "research")


def edit_person(ds: dict, item: dict, changes: dict, *, by: str = "page") -> dict:
    """A person's own fields, identifiers and readers, by code; their words again, and a vector
    only if something links to them (decision 10). `ds` is the dataset the person lives in."""
    from .ingest import _list, readers_of, set_readers

    pid = item["id"]
    meta = dict(item.get("meta") or {})
    trace = Trace(ds["id"], "edit", f"Edit person: {item['title']}", by=by, item_id=pid)
    name = " ".join(str(changes.get("title") or changes.get("name") or item["title"]).split())[:200]
    meta["name"] = name
    for k in PERSON_FIELDS:
        if changes.get(k) is not None:
            meta[k] = str(changes[k]).strip()
    if changes.get("known") is not None:
        meta["known"] = bool(changes["known"]) and changes["known"] not in ("false", "no", "0")
    new_emails = [e for e in (people.norm_email(x) for x in _list(changes.get("emails"))) if e]
    new_phones = [p for p in (people.norm_phone(x) for x in _list(changes.get("phones"))) if p]
    meta["emails"] = list(dict.fromkeys((meta.get("emails") or []) + new_emails))
    meta["phones"] = list(dict.fromkeys((meta.get("phones") or []) + new_phones))
    problems = kinds.check("person", meta)
    if problems:
        trace.finish("failed", error=" ".join(problems))
        return {"ok": False, "why": " ".join(problems), "trace": trace.id}
    with trace.step("diff", "What changed") as st:
        before = item.get("meta") or {}
        st.data["meta"] = {k: {"before": before.get(k), "after": meta.get(k)} for k in set(meta) | set(before)
                           if meta.get(k) != before.get(k)}
        if name != item["title"]:
            st.data["title"] = {"before": item["title"], "after": name}
    with trace.step("version", "The old version kept (D27)") as st:
        db.run("INSERT INTO synapse.item_version (dataset_id, item_id, version, title, raw, meta, keep_until, why) "
               "VALUES (%s, %s, %s, %s, %s, %s::jsonb, now() + make_interval(days => %s), %s)",
               (ds["id"], pid, item["version"], item["title"], item["raw"], Json(before),
                int(datasets.settings(ds).version_days), f"edited by {by}"))
        st.data["version"] = item["version"]
    with trace.step("identities", "Identifiers added: an address or a phone belongs to one person") as st:
        out = []
        for t, vals in (("email", new_emails), ("phone", new_phones)):
            for v in vals:
                got = people.add_identity(ds["id"], pid, t, v, v, f"added by an edit ({by})")
                out.append({"type": t, "value": v, "result": got if got in ("added", "had") else
                            f"already {people.name_of(got)}'s, so not added"})
                if got not in ("added", "had"):
                    meta[t + "s"] = [x for x in meta[t + "s"] if x != v]
        people.add_identity(ds["id"], pid, "name", people.norm_name(name), name, f"named so by an edit ({by})")
        st.data["identifiers"] = out
    body = people.person_text(meta, ds.get("owner_name") or "the owner")
    db.run("UPDATE synapse.item SET title = %s, raw = %s, body = %s, meta = %s::jsonb, version = version + 1, "
           "updated_at = now() WHERE id = %s", (name, body, body, Json(meta), pid))
    if changes.get("readers"):
        set_readers(ds["id"], pid, people.reader_ids(ds, _list(changes["readers"])))
    with trace.step("words", "Words again; a vector only once something links to them (decision 10)") as st:
        st.data["passages"] = people.write_words(ds["id"], pid, name, body + " " + tx.other_alphabet(name))
        st.data.update(people.linked(ds, [pid]))
        st.data["readers"] = [people.name_of(r) for r in readers_of(ds["id"], pid)]
    if ds.get("master") and before.get("icloud"):
        with trace.step("icloud", "A contact: the change written to iCloud, and so to the phone") as st:
            from . import contacts

            st.data["job"] = contacts.push_soon(ds, pid, before, meta, by=by)
    trace.finish("done")
    return {"ok": True, "item": pid, "trace": trace.id}


def model_part_of_edit(ds: dict, item_id: str, trace_id: str, payload: dict) -> dict:
    from .ingest import get_item, model_part

    db.run("UPDATE synapse.item SET xray = NULL WHERE id = %s", (item_id,))
    got = model_part(ds, item_id, trace_id, editing={"links": payload.get("links") or [],
                                                     "sections": (payload.get("old_xray") or {}).get("sections") or []})
    trace = Trace(ds["id"], "edit", "", trace_id=trace_id)
    with trace.step("xray_diff", "The X-ray before and after") as st:
        new = (get_item(ds["id"], item_id) or {}).get("xray") or {}
        old = payload.get("old_xray") or {}
        before = [c.get("c") for c in old.get("claims") or []]
        after = [c.get("c") for c in new.get("claims") or []]
        st.data.update({"gist_before": old.get("gist"), "gist_after": new.get("gist"),
                        "claims_removed": [c for c in before if c not in after],
                        "claims_added": [c for c in after if c not in before],
                        "claims_kept": [c for c in after if c in before]})
    with trace.step("layers_rebuilt", "Layers built from it, rebuilt (D54)") as st:
        from . import layers
        jobs = [layers.queue_rebuild(ds, lid, "an item it was built from was edited") for lid in payload.get("layers") or []]
        st.data["jobs"] = jobs
    trace.finish("done" if got.get("ok") else "failed", **{k: v for k, v in got.items() if k != "ok"})
    return got
