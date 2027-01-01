"""What a night of dreaming may read and propose, held in code (D87 to D92, `dreaming.py`).

The kinds of change and which apply by themselves, the judge's words and the shape of its answer, how an
item is shown to it, which items a night reads and which may sit in one call, what code finds without a
model, and the check every proposal passes: its quotes against the items' own stored text, and the rules of
its kind. Nothing here asks a model or changes what an item says; `fingerprint` keeps a file's hash with it.
"""
from __future__ import annotations

import difflib
from datetime import datetime, timezone

from . import db, text as tx
from .db import Json

#: Every kind of change a night makes, in the order the page shows them.
KINDS = ("superseded", "ask_closed", "promise_kept", "duplicate", "misfiled_rule", "contradiction",
         "sensitivity_mismatch", "link_strength")
#: The kinds the model proposes; sensitivity is found by code, link moves come from usage feedback.
MODEL_KINDS = ("superseded", "ask_closed", "promise_kept", "duplicate", "misfiled_rule", "contradiction")
KIND_WORDS = {"superseded": "replaced", "ask_closed": "asks closed", "promise_kept": "promises kept",
              "duplicate": "duplicates", "misfiled_rule": "rule fixes", "contradiction": "contradictions",
              "sensitivity_mismatch": "sensitivity", "link_strength": "links"}
#: Which setting lets a kind apply by itself (D91); a kind with none is only ever shown.
AUTO_SETTING = {"superseded": "dream_auto_replaced", "ask_closed": "dream_auto_closed",
                "promise_kept": "dream_auto_closed", "link_strength": "dream_auto_links",
                "duplicate": "dream_auto_duplicates", "misfiled_rule": "dream_auto_kinds",
                "sensitivity_mismatch": "dream_auto_sensitivity"}
STATES = ("applied", "waiting", "rejected", "undone", "shown")
#: Never the subject of a night: people, topics and layers are made from items, rules are the owner's own, and a
#: dream of the owner's sleep says nothing of what is so (`sleepdreams.py`).
NOT_DREAMED = ("person", "topic", "layer", "rule", "thing", "dream")
LEVEL = {"normal": 0, "private": 1, "special": 2}
NEW_KINDS = ("fact", "decision", "caveat", "open")


def auto(s, kind: str) -> bool:
    key = AUTO_SETTING.get(kind)
    return bool(key and s.get(key, False))


# --- the judge's words and its answer --------------------------------------------------------------------

INSTRUCTIONS = """You compare the items of one person's memory, Synapse, written at different times, and propose corrections to how they are read. You never change anything yourself: code checks every quote you give against the items' stored text and applies only what passes.

Propose only what the items' own words show. The kinds:
- superseded: a claim (old_item, old_claim) is replaced by a later item's claim (new_item, new_claim) that gives a new value for the very same thing, so the older claim is no longer true: a newer code, a changed date or time, a changed price or amount, a cancelled or deleted event, a decision changed, something that was broken now fixed. new_item must be later than old_item, and new_claim must be one of its numbered claims, never -1. changed_on is the date the change was made, YYYY-MM-DD (the later item's date when nothing else says). same_thing says what both claims are about, old_value and new_value what each says it is, and both_true is true when both claims can be true at once: then it is not superseded. Not superseded: a newer claim on the same topic that adds a detail, counts something, tells a later event, says who did something, or describes another screen, step or part ("the runs are live, leave them alone" and "eleven runs are open" are both true; "Rouh put the email back in the inbox" and "Rouh archived it at 17:37" are two events).
- ask_closed: an ASK claim marked open (old_item, old_claim) was answered or done, as a later item shows (new_item, and new_claim or -1).
- promise_kept: a PROMISE claim marked open was kept, as a later item shows.
- duplicate: old_item and new_item are the same thing stored twice: the same receipt, the same message, a forwarded copy of it. Two items with the same title and the same text are a duplicate. Never two different things about the same subject, and never two events or meetings on different dates (the same holiday in two years is two events).
- misfiled_rule: a RULE claim (old_item, old_claim) is not a standing instruction from the owner but a fact, a contract term or a description; new_kind says what it is.
- contradiction: two current claims in different items disagree (old_item and old_claim, new_item and new_claim) and neither clearly replaces the other, such as two people giving different dates.

Never propose: anything joining two different things, a later item that only repeats the old value, an ask closed only by being asked again, a value replaced by a guess or an opinion, a decision replaced by a question or a "maybe" ("do you think we can use X?" decides nothing), or anything about a claim that is already closed. Most groups need nothing: then return no proposals.

For each proposal:
- quotes: at least one short quote from every item it names, copied word for word from that item's TEXT or a claim's q, exactly as written. A proposal whose quotes are not in its items is thrown away.
- reason: one plain sentence of at most 30 words saying what changed and how the items show it. No em dashes.
- question, answer_before, answer_after: a question this change affects and its answer before and after the change, a few words each; all three empty when no question fits.
- same_thing, old_value, new_value, both_true: for superseded and contradiction, as above; for other kinds empty and false.
Unused numbers are -1 and unused text is empty."""
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["proposals"],
    "properties": {"proposals": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["kind", "old_item", "old_claim", "new_item", "new_claim", "changed_on", "new_kind", "reason",
                     "quotes", "question", "answer_before", "answer_after", "same_thing", "old_value", "new_value",
                     "both_true"],
        "properties": {
            "kind": {"type": "string", "enum": list(MODEL_KINDS)},
            "old_item": {"type": "integer"}, "old_claim": {"type": "integer"},
            "new_item": {"type": "integer"}, "new_claim": {"type": "integer"},
            "changed_on": {"type": "string"},
            "new_kind": {"type": "string", "enum": [""] + list(NEW_KINDS)},
            "reason": {"type": "string"},
            "quotes": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["item", "quote"],
                "properties": {"item": {"type": "integer"}, "quote": {"type": "string"}}}},
            "question": {"type": "string"}, "answer_before": {"type": "string"}, "answer_after": {"type": "string"},
            "same_thing": {"type": "string"}, "old_value": {"type": "string"}, "new_value": {"type": "string"},
            "both_true": {"type": "boolean"},
        }}}},
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _when(item: dict):
    return item.get("said_at") or item.get("stored_at")


def _ts(value) -> float:
    if not value:
        return 0.0
    if isinstance(value, datetime):
        return value.timestamp()
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _day(value) -> str:
    if not value:
        return ""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return value[:10]
    return value.strftime("%Y-%m-%d")


def claims_of(item: dict) -> list[dict]:
    return list(((item.get("xray") or {}).get("claims")) or [])


def render(n: int, item: dict, *, text_chars: int = 700) -> str:
    """One item as the judge reads it: never a dream note (D92), every claim numbered with its quote."""
    meta = item.get("meta") or {}
    when = item.get("said_at")
    head = [str(item.get("kind") or "item")]
    if when:
        head.append(when.strftime("%-d %b %Y %H:%M") if isinstance(when, datetime) else str(when)[:16])
    who = tx._people(meta)
    if who:
        head.append(who)
    if item.get("title"):
        head.append(f'"{item["title"]}"')
    if meta.get("area"):
        head.append(f"area {meta['area']}")
    lines = [f"[{n}] " + " · ".join(head)]
    x = item.get("xray") or {}
    if x.get("gist"):
        lines.append(f"    GIST: {x['gist']}")
    for i, c in enumerate(claims_of(item)):
        line = f"    c{i} " + tx.claim_line(c)
        if c.get("q"):
            line += f' q: "{c["q"]}"'
        lines.append(line)
    body = " ".join((item.get("raw") or item.get("body") or "").split())
    if body:
        most = text_chars if claims_of(item) else text_chars * 2
        lines.append("    TEXT: " + body[:most] + ("..." if len(body) > most else ""))
    return "\n".join(lines)


def _group_text(group: dict) -> str:
    return "ITEMS:\n" + "\n".join(render(n + 1, m) for n, m in enumerate(group["members"]))


# --- the items a night may read, and which may meet ------------------------------------------------------

ELIGIBLE = ("i.deleted_at IS NULL AND i.alias_of IS NULL AND i.status <> 'deleted' "
            f"AND i.kind NOT IN {tuple(NOT_DREAMED)!r} "
            # An item the owner locked is never read by a night (217-02).
            "AND NOT coalesce(i.meta @> '{\"locked\": true}'::jsonb, false)")
ITEM_COLS = ("i.id, i.kind, i.title, i.raw, i.body, i.said_at, i.stored_at, i.updated_at, i.sensitivity, i.owner, "
             "i.meta, i.xray, i.can_read, i.source, i.source_key, i.dreamed_at")


def _items(ds_id: str, ids) -> dict[str, dict]:
    ids = [str(i) for i in ids if i]
    if not ids:
        return {}
    return {r["id"]: r for r in db.rows(f"SELECT {ITEM_COLS} FROM synapse.item i WHERE i.dataset_id = %s "
                                        "AND i.id = ANY(%s::uuid[])", (ds_id, ids))}


def _may_meet(a: dict, b: dict) -> bool:
    """Whether two items may sit in one judge call: a special item only with items of its own owner that
    nobody but its own readers may read."""
    for x, y in ((a, b), (b, a)):
        if x.get("sensitivity") == "special":
            if y.get("owner") != x.get("owner") or not set(y.get("can_read") or []) <= set(x.get("can_read") or []):
                return False
    return True


def keep_apart(members: list[dict]) -> list[dict]:
    """A special item never meets, in one judge call, another owner's item or one read by anybody it is not
    read by (D92): the seed stays, and each neighbour joins only if it may meet everything already in."""
    kept: list[dict] = []
    for m in members:
        if all(_may_meet(m, k) for k in kept):
            kept.append(m)
    return kept


# --- what code finds by itself: mixed sensitivity, and the same thing stored twice -----------------------

def sensitivity_groups(ds: dict, ids: list[str]) -> list[dict]:
    """Code's own finding: threads whose items disagree on sensitivity, raised to the highest, never lowered."""
    threads = [r["t"] for r in db.rows("SELECT DISTINCT i.meta->>'thread' AS t FROM synapse.item i WHERE i.dataset_id = %s "
                                       "AND i.id = ANY(%s::uuid[]) AND coalesce(i.meta->>'thread', '') <> ''",
                                       (ds["id"], ids or ["00000000-0000-0000-0000-000000000000"]))]
    out = []
    for t in threads:
        members = db.rows(f"SELECT {ITEM_COLS} FROM synapse.item i WHERE i.dataset_id = %s AND i.meta->>'thread' = %s "
                          f"AND {ELIGIBLE} AND i.sensitivity IN ('normal', 'private', 'special') "
                          "ORDER BY coalesce(i.said_at, i.stored_at)", (ds["id"], t))
        levels = {m["sensitivity"] for m in members}
        if len(levels) < 2:
            continue
        top = max(levels, key=lambda v: LEVEL[v])
        out.append({"thread": t, "members": members, "to": top,
                    "raise": [m for m in members if LEVEL[m["sensitivity"]] < LEVEL[top]]})
    return out


#: Kinds of item that happen at a time of their own: two of them at different times are two things, however
#: alike their words (task 85, step 85-03: "Christmas Day" of 2021 and of 2027 on a holiday calendar were
#: flagged as one event stored twice, and the later one became an alias, losing its date).
DATED_KINDS = ("event", "meeting")


def _happens_at(it: dict):
    """When a dated item happens, as something to compare: a day for an all-day event, else the minute in UTC;
    None when it says no time of its own."""
    if it.get("kind") not in DATED_KINDS:
        return None
    raw = str((it.get("meta") or {}).get("start") or "").strip() or it.get("said_at")
    if not raw:
        return None
    if isinstance(raw, datetime):
        moment = raw
    else:
        text = str(raw).strip()
        if len(text) == 10:
            return text
        try:
            moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return text[:16]
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M")


def apart_in_time(a: dict, b: dict) -> str:
    """Why two items can never be one thing stored twice because they happen at different times, else ""."""
    x, y = _happens_at(a), _happens_at(b)
    if x is None or y is None:
        return ""
    if len(x) == 10 or len(y) == 10:  # an all-day event against a timed one: the day decides
        x, y = x[:10], y[:10]
    if x == y:
        return ""
    return f"they happen at different times ({x.replace('T', ' ')} and {y.replace('T', ' ')})"


def file_hash(path: str) -> str:
    """The sha256 of a file's contents, read in pieces; "" when it cannot be read."""
    import hashlib

    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for piece in iter(lambda: fh.read(1 << 20), b""):
                h.update(piece)
    except OSError:
        return ""
    return h.hexdigest()


def fingerprint(it: dict) -> str:
    """What a stored file's contents are, as a sha256: kept with the item (`meta.sha256`, since 85-05 for the
    workspace's files and always for a mail's attachments), else read from the workspace file it came from and
    kept from then on. "" when nobody can know."""
    import os

    meta = it.get("meta") or {}
    if meta.get("sha256"):
        return str(meta["sha256"])
    key = str(it.get("source_key") or "")
    if not key.startswith("file:") or not it.get("id"):
        return ""
    from . import master

    root = master._workspace()
    rel = key[len("file:"):]
    if not root or not rel or rel.startswith("/") or ".." in rel.split("/"):
        return ""
    path = os.path.join(root, rel)
    try:
        st = os.stat(path)
    except OSError:
        return ""
    if str(meta.get("file_size") or "") not in ("", str(st.st_size)):
        return ""  # the file changed since it was stored: its contents now are not the item's
    digest = file_hash(path)
    if digest:
        db.run("UPDATE synapse.item SET meta = meta || %s::jsonb WHERE id = %s", (Json({"sha256": digest}), it["id"]))
        it.setdefault("meta", {})["sha256"] = digest
    return digest


def contents_apart(a: dict, b: dict) -> str:
    """Why two stored files can never be one thing stored twice because their contents differ, else "" (85-05,
    from item 5's audit: files with the same name in different folders, such as before-and-after evidence, were
    flagged as one by their name, size and path). Where memory does not read a file's words (`kind` file), or
    the two have the same file name, they are the same only when their contents match; two empty files match.
    Files of different names with their words read (a page and its print copy) are judged by their words."""
    ma, mb = a.get("meta") or {}, b.get("meta") or {}
    unread = "file" in (a.get("kind"), b.get("kind"))
    same_name = bool(ma.get("file_name")) and str(ma.get("file_name")).lower() == str(mb.get("file_name") or "").lower()
    if not unread and not same_name:
        return ""
    fa, fb = fingerprint(a), fingerprint(b)
    if not fa or not fb:
        return "their contents could not be compared, and a file is the same only when its contents match"
    if fa != fb:
        return "their contents differ, though the files share a name"
    return ""


def apart(a: dict, b: dict) -> str:
    """Why two items are two things and never one stored twice, else "": a different time or different contents."""
    return apart_in_time(a, b) or contents_apart(a, b)


def duplicate_pairs(ds: dict, ids: list[str]) -> list[dict]:
    """Code's own finding, besides the model's: an item stored again with the same kind and title and the same
    words (a receipt imported twice). Each later copy is proposed as an alias of the first; it waits for Petar."""
    ids = ids or ["00000000-0000-0000-0000-000000000000"]
    rows = db.rows(f"SELECT {ITEM_COLS} FROM synapse.item i WHERE i.dataset_id = %s AND {ELIGIBLE} AND i.title <> '' "
                   "AND (i.kind, lower(i.title)) IN (SELECT kind, lower(title) FROM synapse.item WHERE dataset_id = %s "
                   "AND id = ANY(%s::uuid[])) ORDER BY i.stored_at, i.id", (ds["id"], ds["id"], ids))
    by: dict[tuple, list[dict]] = {}
    for r in rows:
        by.setdefault((r["kind"], (r["title"] or "").lower()), []).append(r)
    out = []
    for same in by.values():
        if len(same) < 2:
            continue
        first = same[0]
        a = tx.norm(first.get("raw") or "")
        for other in same[1:]:
            b = tx.norm(other.get("raw") or "")
            if apart(first, other):
                continue
            if not a or not b or difflib.SequenceMatcher(None, a[:3000], b[:3000], autojunk=False).ratio() < 0.97:
                continue
            line = next((ln.strip() for ln in (first.get("raw") or "").splitlines()
                         if len(ln.strip()) >= 8 and _quote_ok(ln.strip(), first) and _quote_ok(ln.strip(), other)), "")
            if not line:
                continue
            out.append({"kind": "duplicate", "old_item": other["id"], "new_item": first["id"], "old_claim": None,
                        "new_claim": None, "reason": f"The same {first['kind']} was stored twice, "
                                                     f"{'word for word' if a == b else 'in nearly the same words'}: "
                                                     f"\"{first['title']}\". The first is kept, the copy becomes its alias.",
                        "evidence": [{"item": first["id"], "quote": line[:200]}, {"item": other["id"], "quote": line[:200]}],
                        "payload": {"alike": 1.0, "found_by": "code", "exact": a == b}, "effect": {}})
    return out


def exact_duplicate(ch: dict, s) -> bool:
    """A copy code found stored again with the very same words, which applies by itself (217-02): nothing is
    lost, the first stays and the copy becomes its alias, with Undo."""
    p = ch.get("payload") or {}
    return (ch.get("kind") == "duplicate" and p.get("found_by") == "code" and bool(p.get("exact"))
            and bool(s.get("dream_auto_exact_duplicates", True)))


# --- the check every proposal passes ---------------------------------------------------------------------

def _quote_ok(quote: str, item: dict) -> bool:
    """D10's check, word for word after normalising, against the item's own stored text: never a note."""
    return len(tx.norm(quote)) >= 3 and tx.quote_found(quote, item.get("raw") or item.get("body") or "")


def check(p: dict, members: list[dict]) -> tuple[dict | None, str]:
    """One proposal held to its kind's rules and its quotes; the change it makes, or None and why not."""
    kind = p.get("kind")
    if kind not in MODEL_KINDS:
        return None, "an unknown kind"

    def at(n):
        return members[n - 1] if isinstance(n, int) and 1 <= n <= len(members) else None
    old, new = at(p.get("old_item")), at(p.get("new_item"))
    if old is None:
        return None, "no such item"
    if kind != "misfiled_rule" and (new is None or new["id"] == old["id"]):
        return None, "it names one item where it needs two"
    quotes = [q for q in p.get("quotes") or [] if isinstance(q, dict)]
    named = {old["id"]} | ({new["id"]} if new is not None and kind != "misfiled_rule" else set())
    good, bad = [], []
    for q in quotes:
        it = at(q.get("item"))
        if it is None or it["id"] not in named:
            bad.append(q)
            continue
        (good if _quote_ok(str(q.get("quote") or ""), it) else bad).append({"item": it["id"], "quote": q.get("quote")})
    if bad:
        return None, f"{len(bad)} of its quotes {'is' if len(bad) == 1 else 'are'} not in the items"
    if {g["item"] for g in good} != named:
        return None, "it has no quote from every item it names"
    oc = claims_of(old)
    oi = p.get("old_claim")
    old_claim = oc[oi] if isinstance(oi, int) and 0 <= oi < len(oc) else None
    nc = claims_of(new) if new is not None else []
    ni = p.get("new_claim")
    new_claim = nc[ni] if isinstance(ni, int) and 0 <= ni < len(nc) else None
    later = new is not None and _ts(_when(new)) >= _ts(_when(old)) - 60
    change = {"kind": kind, "old_item": old["id"], "new_item": new["id"] if new is not None else None,
              "old_claim": oi if old_claim is not None else None,
              "new_claim": ni if new_claim is not None else None,
              "reason": " ".join(str(p.get("reason") or "").split())[:400], "evidence": good,
              "payload": {"old_text": (old_claim or {}).get("c", ""), "old_k": (old_claim or {}).get("k", ""),
                          "new_text": (new_claim or {}).get("c", ""), "new_k": (new_claim or {}).get("k", "")},
              "effect": {k: " ".join(str(p.get(k2) or "").split())[:300] for k, k2 in
                         (("question", "question"), ("before", "answer_before"), ("after", "answer_after"))}}
    if kind == "superseded":
        if old_claim is None:
            return None, "the replaced claim is not one of the item's claims"
        if not later:
            return None, "the replacing item is older than the one it replaces"
        why = not_a_replacement(p, old_claim, new_claim)
        if why:
            return None, why
        change["payload"]["changed_on"] = _valid_day(p.get("changed_on")) or _day(_when(new))
        change["payload"].update({"same_thing": " ".join(str(p.get("same_thing") or "").split())[:200],
                                  "old_value": " ".join(str(p.get("old_value") or "").split())[:200],
                                  "new_value": " ".join(str(p.get("new_value") or "").split())[:200]})
    elif kind in ("ask_closed", "promise_kept"):
        if old_claim is None or old_claim.get("k") not in ("ask", "promise"):
            return None, "the claim closed is not an ask or a promise"
        if not old_claim.get("open"):
            return None, "the ask or promise was already closed"
        if not later:
            return None, "the item that closes it is older than the ask"
        change["kind"] = "ask_closed" if old_claim["k"] == "ask" else "promise_kept"
        change["payload"]["changed_on"] = _day(_when(new))
    elif kind == "duplicate":
        if old.get("kind") != new.get("kind"):
            return None, "the two items are of different kinds"
        two = apart(old, new)
        if two:
            return None, two
        a, b =tx.norm(old.get("raw") or "")[:3000], tx.norm(new.get("raw") or "")[:3000]
        same = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0
        if same < 0.6 and not (a and b and (a in b or b in a)):
            return None, f"their texts are only {same:.0%} alike"
        # The canonical item is the one stored first; the other is kept as its alias.
        first, second = sorted([old, new], key=lambda m: (_ts(m.get("stored_at")), str(m["id"])))
        change.update({"old_item": second["id"], "new_item": first["id"], "old_claim": None, "new_claim": None})
        change["payload"].update({"alike": round(same, 3)})
    elif kind == "misfiled_rule":
        if old_claim is None or old_claim.get("k") != "rule":
            return None, "the claim is not a rule"
        to = p.get("new_kind") if p.get("new_kind") in NEW_KINDS else "fact"
        change.update({"new_item": None, "new_claim": None})
        change["payload"]["to_kind"] = to
    elif kind == "contradiction":
        if old_claim is None or new_claim is None:
            return None, "a contradiction names one claim in each item"
    return change, ""


def not_a_replacement(p: dict, old_claim: dict | None, new_claim: dict | None) -> str:
    """Why a proposed replacement is not one, else "" (85-05, from item 5's audit: 36% of the facts marked
    replaced were wrong). A replacement needs the newer statement itself, one of the newer item's claims, never
    a replacement with none (samples 20 and 26); and the same thing said with a new value that leaves the older
    claim untrue, never a newer claim on the same topic that can be true beside it (samples 15, 17, 19, 21).
    The model says which in the same answer, so this costs no call of its own."""
    if new_claim is None or not str(new_claim.get("c") or "").strip():
        return "it names no newer statement that replaces the older one"
    if tx.norm(str(new_claim.get("c") or "")) == tx.norm(str((old_claim or {}).get("c") or "")):
        return "the newer statement only repeats the older one"
    if p.get("both_true") is not False:
        return ("both statements can be true at once, so nothing is replaced" if p.get("both_true")
                else "it does not say that the two statements cannot both be true")
    old_v, new_v = tx.norm(str(p.get("old_value") or "")), tx.norm(str(p.get("new_value") or ""))
    if not str(p.get("same_thing") or "").strip() or not old_v or not new_v:
        return "it does not say what the same thing is and its old and new value"
    if old_v == new_v:
        return "the old and the new value are the same"
    return ""


def _valid_day(value) -> str:
    try:
        return datetime.strptime(str(value or "").strip()[:10], "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        return ""


def _checked(got: dict, members: list[dict], ok: bool, error: str, cost: float) -> dict:
    """A group's answer with every proposal checked (`check`): what passed, what was dropped and why."""
    kept, dropped = [], []
    for p in got.get("proposals") or []:
        change, why = check(p, members)
        if change is None:
            dropped.append({"kind": p.get("kind"), "reason": p.get("reason"), "why": why})
        else:
            kept.append(change)
    return {"kept": kept, "dropped": dropped, "ok": ok, "error": error, "cost": cost}
