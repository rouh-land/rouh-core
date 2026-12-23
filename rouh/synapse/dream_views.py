"""How a night of dreaming reads: its summary and diary, its changes for the page, and the notes retrieval reads.

Everything here only reads. A change is shown only to someone who may read every item it names (`_visible`),
and a note only to an asker who may read both of its items (`notes_for`, D92).
"""
from __future__ import annotations

from . import db
from .dream_changes import _counts, _visible, ready
from .dream_rules import KINDS, _day, _items, claims_of


# --- what a night says -----------------------------------------------------------------------------------

def _n(c: dict, kind: str, state: str | None = None) -> int:
    got = c.get(kind) or {}
    return int(got.get(state, 0)) if state else sum(int(v) for v in got.values())


def _money(usd: float) -> str:
    usd = float(usd or 0)
    if usd < 0.01:
        return f"{usd * 100:.2f} cents" if usd else "nothing"
    if usd < 1:
        cents = round(usd * 100)
        return f"{cents} cent{'s' if cents != 1 else ''}"
    return f"${usd:.2f}"


def _took(ms: int) -> str:
    s = int((ms or 0) / 1000)
    if s < 60:
        return f"{s} seconds"
    m = round(s / 60)
    return f"{m} minute{'s' if m != 1 else ''}"


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def summary_text(night: dict) -> str:
    """The plain-language line at the top of a night, read from its changes as they stand now: what it found,
    what it applied, what still waits for Petar, what it cost and how long it took."""
    c = night.get("counts") or {}
    sc = night.get("scope") or {}
    when = "Last night" if night.get("by") == "schedule" else "This run"
    bits = []
    # Petar's words when it applied them, "found" when they wait (the guard, or a kind that waits by setting).
    for kind, done, found in (
            ("superseded", ("marked {n} fact as replaced", "marked {n} facts as replaced"),
             ("found {n} replaced fact", "found {n} replaced facts")),
            ("ask_closed", ("closed {n} ask", "closed {n} asks"), ("found {n} answered ask", "found {n} answered asks")),
            ("promise_kept", ("marked {n} promise as kept", "marked {n} promises as kept"),
             ("found {n} kept promise", "found {n} kept promises")),
            ("duplicate", ("merged {n} duplicate", "merged {n} duplicates"), ("found {n} duplicate", "found {n} duplicates")),
            ("misfiled_rule", ("made {n} rule a fact", "made {n} rules facts"),
             ("found {n} rule that is a fact", "found {n} rules that are facts")),
            ("sensitivity_mismatch", ("raised {n} thread to one sensitivity", "raised {n} threads to one sensitivity"),
             ("found {n} thread with mixed sensitivity", "found {n} threads with mixed sensitivity")),
            ("contradiction", ("{n} contradiction", "{n} contradictions"), ("{n} contradiction", "{n} contradictions")),
            ("link_strength", ("moved {n} link", "moved {n} links"), ("found {n} link to move", "found {n} links to move"))):
        n = _n(c, kind) - _n(c, kind, "rejected")
        if not n:
            continue
        applied = _n(c, kind, "applied") + _n(c, kind, "undone")
        words = done if applied >= n else found
        bits.append(words[0 if n == 1 else 1].format(n=n))
    if len(bits) > 1:
        bits[-1] = "and " + bits[-1]
    found_words = ", ".join(bits) if bits else "found nothing to change"
    waiting = sum(_n(c, k, "waiting") for k in c)
    read = sc.get("changed", 0)
    reads = (f"read {_plural(read, 'changed item')}" + (f" and {sc.get('backfill', 0)} it had not read before"
                                                       if sc.get("backfill") else "") + " and their neighbours"
             ) if (read or sc.get("backfill")) else "had nothing new to read"
    line = f"{when} Synapse {reads}, {found_words}"
    if waiting:
        line += f"; {_plural(waiting, 'change')} {'waits' if waiting == 1 else 'wait'} for you"
    elif bits and night.get("status") in ("done", "stopped"):
        line += "; nothing waits for you"
    line += f"; cost {_money(night.get('cost_usd'))}, took {_took(night.get('ms') or 0)}."
    if night.get("undone_at"):
        line += " You undid it later."
    return line


def _title(ds_id: str, item_id) -> str:
    if not item_id:
        return ""
    return db.value("SELECT title FROM synapse.item WHERE dataset_id = %s AND id = %s", (ds_id, item_id)) or "an item"


def diary(ds: dict, night: dict, dropped: list[dict], guard: dict, stopped: str) -> list[dict]:
    """What the night did, in sentences, a group at a time: why each kind of change was made."""
    rows = db.rows("SELECT * FROM synapse.dream_change WHERE dream_id = %s ORDER BY id", (night["id"],))
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["kind"], []).append(r)
    sc = night.get("scope") or {}
    if not sc.get("changed") and not sc.get("backfill"):
        out = [{"kind": "scope", "text": "Nothing was made or changed since the last night, and no night had left an "
                                         "older item unread, so there was nothing to compare."}]
    else:
        out = [{"kind": "scope", "text": (
            f"It read {_plural(sc.get('changed', 0), 'item')} made or changed since the last night"
            + (f" and {sc.get('backfill', 0)} older ones no night had read" if sc.get("backfill") else "")
            + f", with {_plural(sc.get('neighbours', 0), 'neighbour')} (the same thread, person, task or topic, linked, "
              f"or close by words and meaning), in {_plural(sc.get('groups', 0), 'group')}."
            + (" More had changed than one night reads, so it took the newest changes and left the rest for the "
               "next nights." if sc.get("capped") else ""))}]
    cuts = (night.get("progress") or {}).get("cuts") or []
    if cuts:
        out.append({"kind": "scope", "text": (
            f"It was cut off {'once' if len(cuts) == 1 else _plural(len(cuts), 'time')}: "
            f"{cuts[-1].get('why') or 'Rouh restarted while it was running'}. {'It' if len(cuts) == 1 else 'Each time it'} "
            "carried on from where it had got to, so what it had judged was kept.")})
    texts = {
        "superseded": "A newer item gave a new value, so the old claim is marked replaced and answers prefer the new one",
        "ask_closed": "A later item answered or did what was asked, so the ask is closed and no longer listed as open",
        "promise_kept": "A later item shows the promise was kept, so it is no longer listed as open",
        "duplicate": "The same thing was stored more than once; merging keeps the first and the others as its aliases, and waits for you",
        "misfiled_rule": "A claim read as a standing rule is really a fact or a contract term; the change of kind waits for you",
        "contradiction": "Two current claims disagree and neither clearly replaces the other; shown for you to read, never resolved",
        "sensitivity_mismatch": "Items of one thread were labelled differently; raising the lower ones to the highest waits for you",
        "link_strength": "What answers used moved the strength of the links on their paths, as synapse_learn does",
    }
    for kind in KINDS:
        got = by.get(kind) or []
        if not got:
            continue
        examples = []
        for r in got[:3]:
            p = r.get("payload") or {}
            if kind == "link_strength":
                examples.append(f"{p.get('link_words')} {p.get('from')} to {p.get('to')}")
            elif kind == "sensitivity_mismatch":
                examples.append(f"{len(p.get('raise') or [])} raised to {p.get('to')}")
            elif kind == "duplicate":
                examples.append(f"\"{_title(ds['id'], r['old_item'])}\" is \"{_title(ds['id'], r['new_item'])}\"")
            else:
                examples.append(f"\"{(p.get('old_text') or _title(ds['id'], r['old_item']))[:90]}\"")
        states = {}
        for r in got:
            states[r["state"]] = states.get(r["state"], 0) + 1
        out.append({"kind": kind, "text": f"{texts[kind]}: {_plural(len(got), 'change')} ("
                    + ", ".join(f"{v} {k}" for k, v in states.items()) + "), such as " + "; ".join(examples) + "."})
    if dropped:
        reasons: dict[str, int] = {}
        for d in dropped:
            reasons[d["why"]] = reasons.get(d["why"], 0) + 1
        out.append({"kind": "dropped", "text": f"Code threw away {_plural(len(dropped), 'proposal')} of the model's: "
                    + "; ".join(f"{n} because {w}" for w, n in sorted(reasons.items(), key=lambda kv: -kv[1])[:4]) + "."})
    if guard.get("tripped"):
        out.append({"kind": "guard", "text": guard["why"]})
    if stopped:
        out.append({"kind": "cap", "text": stopped})
    if all(o["kind"] == "scope" for o in out):
        out.append({"kind": "nothing", "text": "Nothing in what it read needed a change."})
    return out


# --- retrieval reads the notes ---------------------------------------------------------------------------

def notes_for(ds_id: str, ids, principals: list[str] | None = None) -> dict[str, list[dict]]:
    """Every note on these items the asker may see (both items readable, D92), by item."""
    ids = [str(i) for i in ids if i]
    if not ids or not ready():
        return {}
    got = db.rows("SELECT n.item_id, n.claim_idx, n.claim_text, n.note, n.by_item, n.by_claim, n.changed_on, n.kind_now, "
                  "(SELECT b.title FROM synapse.item b WHERE b.dataset_id = n.dataset_id AND b.id = n.by_item) AS by_title "
                  "FROM synapse.claim_note n WHERE n.dataset_id = ANY(synapse.scope(%s)) AND n.item_id = ANY(%s::uuid[]) "
                  "AND (%s::text[] IS NULL OR n.readers && %s::text[]) ORDER BY n.id",
                  (ds_id, ids, principals, principals))
    out: dict[str, list[dict]] = {}
    for r in got:
        out.setdefault(r["item_id"], []).append(r)
    return out


def annotate(ds_id: str, facts: dict, principals: list[str] | None = None) -> dict:
    """Each item's live notes, by claim index, on `item["_notes"]`; a note whose claim has since changed
    (the item was edited or read again) is stale and left out."""
    notes = notes_for(ds_id, list(facts), principals)
    for item_id, rows in notes.items():
        it = facts.get(item_id)
        if it is None:
            continue
        claims = claims_of(it)
        live = {}
        for n in rows:
            i = int(n["claim_idx"])
            if 0 <= i < len(claims) and (not n["claim_text"] or claims[i].get("c") == n["claim_text"]):
                live[i] = n
        if live:
            it["_notes"] = live
    return facts


# --- one change, one night, and what waits ---------------------------------------------------------------

def _item_brief(ds_id: str, ids) -> dict[str, dict]:
    got = _items(ds_id, ids)
    return {i: {"id": i, "title": r.get("title") or "(untitled)", "kind": r.get("kind"), "said_at": r.get("said_at"),
                "area": (r.get("meta") or {}).get("area") or "", "sensitivity": r.get("sensitivity"),
                "claims": claims_of(r), "gone": False} for i, r in got.items()}


def change_view(ds_id: str, r: dict, items: dict) -> dict:
    p = r.get("payload") or {}
    old, new = items.get(str(r.get("old_item") or "")), items.get(str(r.get("new_item") or ""))

    def side(it, claim_idx, text, k):
        if it is None:
            return None
        quotes = [e["quote"] for e in r.get("evidence") or [] if e.get("item") == it["id"]]
        return {"id": it["id"], "title": it["title"], "kind": it["kind"], "said_at": it["said_at"], "area": it["area"],
                "claim": claim_idx, "text": text, "claim_kind": k, "quotes": quotes, "sensitivity": it["sensitivity"]}
    return {"id": r["id"], "dream": r["dream_id"], "kind": r["kind"], "state": r["state"], "area": r.get("area") or "",
            "reason": r["reason"], "effect": r.get("effect") or {}, "payload": p, "made_at": r["made_at"],
            "decided_at": r.get("decided_at"), "decided_by": r.get("decided_by") or "",
            "old": side(old, r.get("old_claim"), p.get("old_text") or "", p.get("old_k") or ""),
            "new": side(new, r.get("new_claim"), p.get("new_text") or "", p.get("new_k") or ""),
            "left": p.get("undo_left") or []}


def _views(ds: dict, rows: list[dict]) -> list[dict]:
    ids = {str(i) for r in rows for i in (r.get("items") or [])}
    for r in rows:
        for x in (r.get("payload") or {}).get("levels") or []:
            ids.add(str(x["id"]))
    items = _item_brief(ds["id"], ids)
    return [change_view(ds["id"], r, items) for r in rows]


def _night_brief(r: dict) -> dict:
    return {k: r.get(k) for k in ("id", "number", "trace_id", "by", "status", "stage", "progress", "started_at", "finished_at",
                                   "ms", "cost_usd", "cap_usd", "scope", "counts", "health", "guard", "stopped_why",
                                   "summary", "undone_at")}


def night(ds: dict, number, viewer: list[str]) -> dict | None:
    try:
        row = db.row("SELECT * FROM synapse.dream WHERE dataset_id = %s AND number = %s", (ds["id"], int(number)))
    except (TypeError, ValueError):
        return None
    if row is None:
        return None
    rows = db.rows(f"SELECT c.* FROM synapse.dream_change c WHERE c.dream_id = %s AND {_visible(viewer)} ORDER BY c.id",
                   (row["id"], viewer))
    hidden = int(db.value("SELECT count(*) FROM synapse.dream_change WHERE dream_id = %s", (row["id"],)) or 0) - len(rows)
    out = _night_brief(row)
    if row["status"] in ("done", "stopped"):
        out["summary"] = summary_text(dict(row, counts=_counts(row["id"])))
    out.update({"diary": row.get("diary") or [], "changes": _views(ds, rows), "hidden": max(0, hidden),
                "applied_now": sum(1 for r in rows if r["state"] == "applied"),
                "waiting_now": sum(1 for r in rows if r["state"] == "waiting")})
    return out


def waiting(ds: dict, viewer: list[str]) -> dict:
    rows = db.rows(f"SELECT c.*, d.number AS night FROM synapse.dream_change c JOIN synapse.dream d ON d.id = c.dream_id "
                   f"WHERE c.dataset_id = %s AND c.state = 'waiting' AND {_visible(viewer)} ORDER BY d.number DESC, c.id",
                   (ds["id"], viewer))
    views = _views(ds, rows)
    for v, r in zip(views, rows):
        v["night"] = r["night"]
    return {"changes": views}


def for_item(ds: dict, item_id: str, viewer: list[str]) -> list[dict]:
    """The changes that touch one item, for the Dreams card on its page."""
    if not ready():
        return []
    try:
        rows = db.rows(f"SELECT c.*, d.number AS night FROM synapse.dream_change c JOIN synapse.dream d ON d.id = c.dream_id "
                       f"WHERE c.dataset_id = %s AND %s::uuid = ANY(c.items) AND {_visible(viewer)} "
                       "ORDER BY c.id DESC LIMIT 50", (ds["id"], str(item_id), viewer))
    except Exception:  # noqa: BLE001 - a malformed id has no changes
        return []
    views = _views(ds, rows)
    for v, r in zip(views, rows):
        v["night"] = r["night"]
    return views


def _change_line(v: dict) -> str:
    old, new = v.get("old") or {}, v.get("new") or {}
    what = {"superseded": f"replaced: \"{old.get('text')}\" ({old.get('title')}) by \"{new.get('text') or new.get('title')}\" ({new.get('title')}, {_day(new.get('said_at'))})",
            "ask_closed": f"ask closed: \"{old.get('text')}\" ({old.get('title')}), closed by {new.get('title')}",
            "promise_kept": f"promise kept: \"{old.get('text')}\" ({old.get('title')}), shown by {new.get('title')}",
            "duplicate": f"duplicate: {old.get('title')} is the same as {new.get('title')}",
            "misfiled_rule": f"rule that is a {v['payload'].get('to_kind', 'fact')}: \"{old.get('text')}\" ({old.get('title')})",
            "contradiction": f"contradiction: \"{old.get('text')}\" ({old.get('title')}) against \"{new.get('text')}\" ({new.get('title')})",
            "sensitivity_mismatch": f"thread raised to {v['payload'].get('to')}: " + ", ".join(
                r.get("title") or "" for r in v["payload"].get("raise") or []),
            "link_strength": f"link {v['payload'].get('link_words')}: {v['payload'].get('from')} to {v['payload'].get('to')}",
            }.get(v["kind"], v["kind"])
    night_no = f"night {v['night']}, " if v.get("night") else ""
    return f"- [{night_no}change {v['id']}, {v['state']}] {what}. Why: {v['reason']}"
