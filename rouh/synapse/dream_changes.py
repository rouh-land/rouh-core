"""The changes dreaming makes: applied, undone, decided, and which of a night's finds are made (D88 to D92).

Every change saves exactly what it touches before it is made (`apply_change`), so one change, or a whole
night, is put back exactly (`undo_change`, `undo_night`). The same row and Undo serve a night's changes, a
claim replaced as an item is read (`note_from_reading`) and a chat's own (`said.py`). The night itself, and
which process holds it, is `dreaming.py`.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from . import datasets, db, text as tx
from .db import Json
from .dream_rules import (ELIGIBLE, LEVEL, NOT_DREAMED, _day, _items, _now, _ts, _when, apart, apart_in_time, claims_of,
                          contents_apart, exact_duplicate)

#: Dreaming's one log, whichever of its modules writes to it.
log = logging.getLogger("rouh.synapse.dreaming")


# --- a night's row and its counts ------------------------------------------------------------------------

def ready() -> bool:
    try:
        return bool(db.value("SELECT to_regclass('synapse.dream') IS NOT NULL"))
    except Exception:  # noqa: BLE001
        return False


def _save(dream_id: str, **fields) -> None:
    sets, params = [], []
    for k, v in fields.items():
        sets.append(f"{k} = %s" + ("::jsonb" if isinstance(v, (dict, list)) else ""))
        params.append(Json(v) if isinstance(v, (dict, list)) else v)
    params.append(dream_id)
    db.run(f"UPDATE synapse.dream SET {', '.join(sets)} WHERE id = %s", params)


def health(ds: dict) -> dict:
    """The memory's health, after a night: what is still open, stored twice, flagged or replaced."""
    open_asks = int(db.value(
        "SELECT count(*) FROM synapse.item i, jsonb_array_elements(coalesce(i.xray->'claims', '[]'::jsonb)) "
        "WITH ORDINALITY AS c(claim, n) WHERE i.dataset_id = %s AND i.deleted_at IS NULL AND i.alias_of IS NULL "
        "AND c.claim->>'k' IN ('ask', 'promise') AND (c.claim->>'open')::boolean IS TRUE AND NOT EXISTS ("
        " SELECT 1 FROM synapse.claim_note n WHERE n.dataset_id = i.dataset_id AND n.item_id = i.id "
        " AND n.claim_idx = c.n - 1 AND n.note IN ('closed', 'replaced'))", (ds["id"],)) or 0)
    row = db.row(
        "SELECT (SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND alias_of IS NOT NULL AND deleted_at IS NULL) AS aliases, "
        "(SELECT count(*) FROM synapse.dream_change WHERE dataset_id = %s AND kind = 'duplicate' AND state = 'waiting') AS dup_waiting, "
        "(SELECT count(*) FROM synapse.dream_change WHERE dataset_id = %s AND kind = 'contradiction' AND state = 'shown') AS contradictions, "
        "(SELECT count(*) FROM synapse.claim_note WHERE dataset_id = %s AND note = 'replaced') AS replaced, "
        "(SELECT count(*) FROM synapse.claim_note WHERE dataset_id = %s AND note = 'closed') AS closed",
        (ds["id"],) * 5) or {}
    return {"open_asks": open_asks, "duplicates": int(row.get("dup_waiting") or 0) + int(row.get("aliases") or 0),
            "aliases": int(row.get("aliases") or 0), "contradictions": int(row.get("contradictions") or 0),
            "replaced": int(row.get("replaced") or 0), "closed": int(row.get("closed") or 0)}


def _counts(dream_id: str) -> dict:
    out: dict = {}
    for r in db.rows("SELECT kind, state, count(*) AS n FROM synapse.dream_change WHERE dream_id = %s GROUP BY 1, 2",
                     (dream_id,)):
        out.setdefault(r["kind"], {})[r["state"]] = int(r["n"])
    return out


def _refresh_counts(ds: dict, dream_id: str | None) -> None:
    if not dream_id:
        return  # a change a reading made belongs to no night
    _save(dream_id, counts=_counts(dream_id), health=health(ds))


# --- apply, and undo -------------------------------------------------------------------------------------

def readers_of(ds_id: str, ids) -> list[str]:
    """Who may see a change: the readers every one of its items has (D92, as derived things take)."""
    got = _items(ds_id, ids)
    common = None
    for i in ids:
        r = set((got.get(str(i)) or {}).get("can_read") or [])
        common = r if common is None else common & r
    return sorted(common or [])


def _area(ds_id: str, ids) -> str:
    for it in _items(ds_id, ids).values():
        a = (it.get("meta") or {}).get("area")
        if a:
            return str(a)
    return ""


def _insert(ds: dict, dream_id: str, ch: dict, state: str) -> dict:
    ids = [i for i in (ch.get("items") or [ch.get("old_item"), ch.get("new_item")]) if i]
    return db.row(
        "INSERT INTO synapse.dream_change (dataset_id, dream_id, kind, state, items, readers, area, old_item, old_claim, "
        "new_item, new_claim, reason, evidence, payload, effect) VALUES (%s, %s, %s, %s, %s::uuid[], %s, %s, %s, %s, %s, "
        "%s, %s, %s::jsonb, %s::jsonb, %s::jsonb) RETURNING *",
        (ds["id"], dream_id, ch["kind"], state, ids, readers_of(ds["id"], ids), _area(ds["id"], ids),
         ch.get("old_item"), ch.get("old_claim"), ch.get("new_item"), ch.get("new_claim"), ch.get("reason") or "",
         Json(ch.get("evidence") or []), Json(ch.get("payload") or {}), Json(ch.get("effect") or {})))


def _locked(item: dict) -> bool:
    """An item the owner locked against the tidy-up (`meta.locked`, 217-02): no night and no reading changes it."""
    return bool((item.get("meta") or {}).get("locked"))


def apply_change(ds: dict, change: dict, *, by: str = "dream") -> dict:
    """Make one change, saving first exactly what it touches (D90). Only this and `undo_change` write."""
    kind, p = change["kind"], change.get("payload") or {}
    before: dict = {}
    if any(_locked(it) for it in _items(ds["id"], [change.get("old_item")]).values()):
        return {"ok": False, "why": "its item is locked against the tidy-up"}
    with db.atomic():
        if kind in ("superseded", "ask_closed", "promise_kept", "misfiled_rule"):
            item = _items(ds["id"], [change["old_item"]]).get(str(change["old_item"]))
            if item is None:
                return {"ok": False, "why": "its item is gone"}
            note = {"superseded": "replaced", "ask_closed": "closed", "promise_kept": "closed",
                    "misfiled_rule": "kind"}[kind]
            before["notes"] = "added"
            db.run("INSERT INTO synapse.claim_note (dataset_id, item_id, claim_idx, claim_text, note, by_item, by_claim, "
                   "changed_on, kind_now, readers, change_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                   (ds["id"], change["old_item"], int(change["old_claim"]), p.get("old_text") or "", note,
                    change.get("new_item"), change.get("new_claim"), p.get("changed_on") or None,
                    p.get("to_kind") or "", change.get("readers") or [], change["id"]))
            if kind == "misfiled_rule":
                # A rule item made from that very claim (`ingest.write_rules`) stops being a rule with it.
                made = db.rows("SELECT id, kind FROM synapse.item WHERE dataset_id = %s AND kind = 'rule' AND "
                               "deleted_at IS NULL AND meta->>'made_from' = %s AND (raw = %s OR body = %s)",
                               (ds["id"], str(change["old_item"]), p.get("old_text") or "", p.get("old_text") or ""))
                before["rule_items"] = [{"id": r["id"], "kind": r["kind"]} for r in made]
                for r in made:
                    db.run("UPDATE synapse.item SET kind = 'note' WHERE id = %s", (r["id"],))
        elif kind == "duplicate":
            pair = _items(ds["id"], [change.get("old_item"), change.get("new_item")])
            two = apart(pair.get(str(change.get("old_item"))) or {}, pair.get(str(change.get("new_item"))) or {})
            if two:
                return {"ok": False, "why": f"they are two things, not one stored twice: {two}"}
            got = db.row("SELECT alias_of FROM synapse.item WHERE dataset_id = %s AND id = %s",
                         (ds["id"], change["old_item"]))
            if got is None:
                return {"ok": False, "why": "its item is gone"}
            before["alias_of"] = {str(change["old_item"]): got["alias_of"]}
            db.run("UPDATE synapse.item SET alias_of = %s WHERE dataset_id = %s AND id = %s",
                   (change["new_item"], ds["id"], change["old_item"]))
        elif kind == "sensitivity_mismatch":
            to = p.get("to")
            before["sensitivity"] = {}
            for r in p.get("raise") or []:
                it = db.row("SELECT sensitivity, sensitivity_why FROM synapse.item WHERE dataset_id = %s AND id = %s",
                            (ds["id"], r["id"]))
                if it is None or LEVEL.get(it["sensitivity"], 0) >= LEVEL.get(to, 0):
                    continue  # never lowered, and never raised past where it already is
                before["sensitivity"][r["id"]] = {"level": it["sensitivity"], "why": it["sensitivity_why"]}
                why = dict(it["sensitivity_why"] or {})
                why["dream"] = f"raised to {to} by a night of dreaming: another item of its thread is {to}"
                why["set_by"] = "dreaming, to match its thread"
                db.run("UPDATE synapse.item SET sensitivity = %s, sensitivity_why = %s::jsonb WHERE dataset_id = %s "
                       "AND id = %s", (to, Json(why), ds["id"], r["id"]))
        elif kind == "link_strength":
            got = db.row("SELECT strength FROM synapse.link WHERE dataset_id = %s AND id = %s", (ds["id"], p.get("link")))
            if got is None:
                return {"ok": False, "why": "the link is gone"}
            before["strength"] = {str(p["link"]): float(got["strength"])}
            db.run("UPDATE synapse.link SET strength = %s, checked_at = now() WHERE dataset_id = %s AND id = %s",
                   (float(p["to"]), ds["id"], p["link"]))
        elif kind == "contradiction":
            return {"ok": False, "why": "a contradiction is only shown, never resolved"}
        if kind in ("superseded", "ask_closed", "promise_kept"):
            _rebuild_layers_of(ds, change["old_item"], f"a claim of a source was {'replaced' if kind == 'superseded' else 'closed'}")
        db.run("UPDATE synapse.dream_change SET state = 'applied', before = %s::jsonb, applied_at = now(), "
               "decided_at = CASE WHEN %s = 'dream' THEN decided_at ELSE now() END, "
               "decided_by = CASE WHEN %s = 'dream' THEN decided_by ELSE %s END WHERE id = %s",
               (Json(before), by, by, by, change["id"]))
    return {"ok": True}


def _rebuild_layers_of(ds: dict, item_id, why: str) -> None:
    """Every layer built from this item is rebuilt, so it reads the note too (217-02): until then a thread's
    summary could still give a replaced fact or a closed ask as current, the gap the October gate found."""
    if not ds.get("id") or not item_id:
        return
    try:
        from . import layers

        for r in db.rows("SELECT src FROM synapse.link WHERE dataset_id = %s AND dst = %s AND type = 'built_from'",
                         (ds["id"], item_id)):
            layers.queue_rebuild(ds, r["src"], why)
    except Exception:  # noqa: BLE001 - a layer rebuilt later is no reason to leave the note out
        log.exception("the layers of %s could not be queued to read a new note", item_id)


def undo_change(ds: dict, change: dict, *, by: str = "page", state: str = "undone") -> dict:
    """Put back exactly what one applied change touched; a field changed since by something else is left."""
    if change["state"] != "applied":
        return {"ok": False, "why": f"It is {change['state']}, not applied."}
    b = change.get("before") or {}
    left = []
    with db.atomic():
        db.run("DELETE FROM synapse.claim_note WHERE change_id = %s", (change["id"],))
        for r in b.get("rule_items") or []:
            db.run("UPDATE synapse.item SET kind = %s WHERE dataset_id = %s AND id = %s AND kind = 'note'",
                   (r["kind"], ds["id"], r["id"]))
        for item_id, was in (b.get("alias_of") or {}).items():
            n = db.run("UPDATE synapse.item SET alias_of = %s WHERE dataset_id = %s AND id = %s AND alias_of = %s",
                       (was, ds["id"], item_id, change.get("new_item")))
            if not n:
                left.append(item_id)
        to = (change.get("payload") or {}).get("to")
        for item_id, was in (b.get("sensitivity") or {}).items():
            n = db.run("UPDATE synapse.item SET sensitivity = %s, sensitivity_why = %s::jsonb WHERE dataset_id = %s "
                       "AND id = %s AND sensitivity = %s", (was["level"], Json(was["why"] or {}), ds["id"], item_id, to))
            if not n:
                left.append(item_id)
        p = change.get("payload") or {}
        for link_id, was in (b.get("strength") or {}).items():
            n = db.run("UPDATE synapse.link SET strength = %s WHERE dataset_id = %s AND id = %s AND abs(strength - %s) < 1e-6",
                       (was, ds["id"], link_id, float(p.get("to") or 0)))
            if not n:
                left.append(link_id)
        db.run("UPDATE synapse.dream_change SET state = %s, decided_at = now(), decided_by = %s, "
               "payload = payload || %s::jsonb WHERE id = %s",
               (state, by, Json({"undo_left": left} if left else {}), change["id"]))
    return {"ok": True, "left": left}


# --- a note written as an item is read (217-02) ----------------------------------------------------------

#: Claim kinds a newer item can replace (an ask or promise is closed by a night, not replaced).
REPLACEABLE = ("fact", "decision", "caveat", "open", "disagreement")
#: How alike two claims must be, in the words that say something, to be the same fact with a new value.
ALIKE_SHARED = 2
ALIKE_SHARE = 0.34


def kinds_may_replace(old_kind: str, new_kind: str) -> bool:
    """Whether a claim of `new_kind` may replace one of `old_kind` (217-02, from the chat on task 214's server):
    a fact only by a fact, a decision only by a decision (an open question by a decision too). A new choice
    never hides a fact about the old option: the AX102's price is still its price when the AX42 is chosen."""
    if old_kind not in REPLACEABLE or new_kind not in REPLACEABLE:
        return False
    return old_kind == new_kind or (old_kind == "open" and new_kind == "decision")


def _reading_row(ds: dict) -> dict:
    """Today's row the reading-time replacements hang on, beside the nights and the chats' "said" row: never a
    night (its status is the said rows', which no night's window reads), listed on the Dreams page with Undo."""
    from . import said

    day = datetime.now(timezone.utc).date()
    find = ("SELECT * FROM synapse.dream WHERE dataset_id = %s AND status = %s AND by = 'reading' "
            "AND started_at::date = %s ORDER BY number DESC LIMIT 1")
    got = db.row(find, (ds["id"], said.SAID_STATUS, day))
    if got is not None:
        return got
    with db.atomic():
        db.run("SELECT pg_advisory_xact_lock(hashtext(%s))", ("dream:" + str(ds["id"]),))
        got = db.row(find, (ds["id"], said.SAID_STATUS, day))
        if got is not None:
            return got
        number = int(db.value("SELECT coalesce(max(number), 0) + 1 FROM synapse.dream WHERE dataset_id = %s",
                              (ds["id"],)) or 1)
        return db.row(
            "INSERT INTO synapse.dream (dataset_id, number, by, status, stage, finished_at, summary) "
            "VALUES (%s, %s, 'reading', %s, 'said', now(), %s) RETURNING *",
            (ds["id"], number, said.SAID_STATUS,
             "Not a night: older claims marked replaced the moment a newer item was read and said it updates them "
             "(a fact by a fact, a choice by a choice). Each has its Undo.")) or {}


def _alike(a: str, b: str) -> float:
    sa, sb = tx.question_stems(a), tx.question_stems(b)
    shared = sa & sb
    if len(shared) < ALIKE_SHARED or not sa or not sb:
        return 0.0
    return len(shared) / min(len(sa), len(sb))


def replaced_pairs(new_claims: list[dict], old_claims: list[dict], only: int | None = None) -> list[tuple[int, int, float]]:
    """Which claim of the older item each claim of the newer one replaces, by code alone: the older fact most
    alike in the words that say something, at least `ALIKE_SHARE` of the shorter one's and never one already
    taken. Returns (old index, new index, how alike), best first."""
    pairs = []
    for ni, nc in enumerate(new_claims):
        if only is not None and ni != only:
            continue
        if str(nc.get("k") or "fact") not in REPLACEABLE:
            continue
        for oi, oc in enumerate(old_claims):
            if not kinds_may_replace(str(oc.get("k") or "fact"), str(nc.get("k") or "fact")):
                continue
            if tx.norm(str(oc.get("c") or "")) == tx.norm(str(nc.get("c") or "")):
                continue  # the same words are no new value
            a = _alike(str(oc.get("c") or ""), str(nc.get("c") or ""))
            if a >= ALIKE_SHARE:
                pairs.append((oi, ni, a))
    pairs.sort(key=lambda p: -p[2])
    out, olds, news = [], set(), set()
    for oi, ni, a in pairs:
        if oi in olds or ni in news:
            continue
        out.append((oi, ni, round(a, 3)))
        olds.add(oi)
        news.add(ni)
    return out


def note_from_reading(ds: dict, new_item: dict, new_claims: list[dict], old_id: str, claim: int | None, s) -> list[dict]:
    """The reading of `new_item` said it updates `old_id`: mark the older claims it replaces now, as a night of
    dreaming would, instead of only marking the older item down. Each is a change of its own with no night,
    applied with its before-state, so Undo works on it like on any other. Never on an item whose claims are
    locked against the tidy-up, never twice on one claim, never from an item that is not newer, and only a fact by
    a fact and a choice by a choice (`kinds_may_replace`)."""
    if not s.get("reading_replaced_notes", True) or not ready() or ds.get("frozen"):
        return []
    from . import said

    if said.SAID in str(new_item.get("source_key") or ""):
        # The person's own message: only what they say outright replaces anything ("X, not Y",
        # `said.replace_outright`); a question or a "maybe" read as "updates" must never.
        return []
    if claim is None:
        # The reading said "updates" without naming the claim of its own that does it: code would have to guess
        # the pair from shared words, which cannot tell a new value from a newer detail on the same topic (85-05,
        # samples 19 and 59). The "updates" link stays, and a night can still propose the replacement.
        return []
    old = _items(ds["id"], [old_id]).get(str(old_id))
    if not old or old.get("kind") in NOT_DREAMED or _locked(old):
        return []
    if _ts(_when(new_item)) and _ts(_when(old)) and _ts(_when(new_item)) < _ts(_when(old)):
        return []  # an older item never replaces a newer one
    made = []
    old_claims = claims_of(old)
    for oi, ni, alike in replaced_pairs(new_claims, old_claims, claim):
        if db.value("SELECT 1 FROM synapse.claim_note WHERE dataset_id = %s AND item_id = %s AND claim_idx = %s LIMIT 1",
                    (ds["id"], old_id, oi)):
            continue
        ch = {"kind": "superseded", "items": [old_id, new_item["id"]], "old_item": old_id, "old_claim": oi,
              "new_item": new_item["id"], "new_claim": ni,
              "reason": f"Its reading says \"{(new_item.get('title') or '')[:80]}\" updates it, and this claim is the "
                        "one the newer claim gives a new value for.",
              "evidence": [], "effect": {},
              "payload": {"old_text": old_claims[oi].get("c") or "", "new_text": new_claims[ni].get("c") or "",
                          "changed_on": _day(_when(new_item)) or None, "found_by": "reading", "alike": alike}}
        row = _insert(ds, (_reading_row(ds) or {}).get("id"), ch, "waiting")
        if apply_change(ds, row, by="reading").get("ok"):
            made.append({"old_claim": oi, "new_claim": ni, "alike": alike})
    return made


# --- what the person decides -----------------------------------------------------------------------------

def _visible(viewer: list[str]) -> str:
    return "c.readers && %s::text[]"


def change_row(ds: dict, change_id, viewer: list[str]) -> dict | None:
    try:
        return db.row(f"SELECT c.* FROM synapse.dream_change c WHERE c.dataset_id = %s AND c.id = %s AND {_visible(viewer)}",
                      (ds["id"], int(change_id), viewer))
    except (TypeError, ValueError):
        return None


def decide(ds: dict, change_id, verdict: str, viewer: list[str], *, by: str = "page") -> dict:
    """Approve, Reject or Undo one change, as the person who can see it."""
    ch = change_row(ds, change_id, viewer)
    if ch is None:
        return {"ok": False, "why": "There is no such change."}
    if verdict == "undo":
        got = undo_change(ds, ch, by=by)
    elif verdict == "approve":
        if ch["state"] != "waiting":
            return {"ok": False, "why": f"It is {ch['state']}, not waiting."}
        got = apply_change(ds, ch, by=by)
    elif verdict == "reject":
        if ch["state"] not in ("waiting", "shown"):
            return {"ok": False, "why": f"It is {ch['state']}, not waiting."}
        db.run("UPDATE synapse.dream_change SET state = 'rejected', decided_at = now(), decided_by = %s WHERE id = %s",
               (by, ch["id"]))
        got = {"ok": True}
    else:
        return {"ok": False, "why": "Approve, reject or undo."}
    _refresh_counts(ds, ch["dream_id"])
    return got


def decide_group(ds: dict, dream_id: str | None, kind: str, verdict: str, viewer: list[str], *, by: str = "page") -> dict:
    """Approve all or Reject all of one kind's waiting changes, on one night or (no night) across every night."""
    rows = db.rows(f"SELECT c.id FROM synapse.dream_change c WHERE c.dataset_id = %s AND c.state = 'waiting' AND c.kind = %s "
                   f"AND (%s::uuid IS NULL OR c.dream_id = %s::uuid) AND {_visible(viewer)} ORDER BY c.id",
                   (ds["id"], kind, dream_id, dream_id, viewer))
    done = sum(1 for r in rows if decide(ds, r["id"], verdict, viewer, by=by).get("ok"))
    return {"ok": True, "done": done}


def undo_night(ds: dict, number, viewer: list[str], *, by: str = "page") -> dict:
    """Every change a night applied, put back newest first; what still waits is withdrawn with it."""
    night = db.row("SELECT * FROM synapse.dream WHERE dataset_id = %s AND number = %s", (ds["id"], int(number)))
    if night is None:
        return {"ok": False, "why": "There is no such night."}
    applied = db.rows(f"SELECT c.* FROM synapse.dream_change c WHERE c.dream_id = %s AND c.state = 'applied' "
                      f"AND {_visible(viewer)} ORDER BY c.id DESC", (night["id"], viewer))
    undone = sum(1 for c in applied if undo_change(ds, c, by=by).get("ok"))
    withdrawn = db.run(f"UPDATE synapse.dream_change c SET state = 'undone', decided_at = now(), decided_by = %s "
                       f"WHERE c.dream_id = %s AND c.state IN ('waiting', 'shown') AND {_visible(viewer)}", (by, night["id"], viewer))
    # The night is as if it never ran: what it read is unread again, so the next night reads it afresh (what
    # Petar rejected stays rejected and is never proposed again).
    reread = db.run("UPDATE synapse.item SET dreamed_at = NULL WHERE dataset_id = %s AND dreamed_at >= %s "
                    "AND dreamed_at <= coalesce(%s, now())", (ds["id"], night["started_at"], night["finished_at"]))
    _save(night["id"], undone_at=_now())
    _refresh_counts(ds, night["id"])
    return {"ok": True, "undone": undone, "withdrawn": withdrawn, "unread_again": reread}


def forget_item(ds_id: str, item_id: str) -> dict:
    """An item deleted (D60): every change that depends on it is put back and removed, with its notes and
    quotes, and every change that pointed at it as the newer or canonical item too (D92)."""
    rows = db.rows("SELECT * FROM synapse.dream_change WHERE dataset_id = %s AND %s::uuid = ANY(items) ORDER BY id DESC",
                   (ds_id, item_id))
    ds = {"id": ds_id}
    undone = 0
    for c in rows:
        if c["state"] == "applied":
            undone += 1 if undo_change(ds, c, by="deletion").get("ok") else 0
    removed = db.run("DELETE FROM synapse.dream_change WHERE dataset_id = %s AND %s::uuid = ANY(items)", (ds_id, item_id))
    for d in {c["dream_id"] for c in rows}:
        _refresh_counts(ds, d)
    return {"changes_removed": removed, "undone_first": undone}


# --- clearing the backlog (217-02) -----------------------------------------------------------------------

#: Waiting kinds the backlog applies when they still hold: the ones that apply by themselves on a night the
#: guard did not stop, a copy stored twice word for word, and a sensitivity only ever raised.
BACKLOG_APPLY = ("superseded", "ask_closed", "promise_kept", "link_strength", "sensitivity_mismatch")
BY_BACKLOG = "backlog, 217-02"


def _still_holds(ds: dict, c: dict) -> str:
    """"" when a waiting change still says something true of the items as they are now, else why not."""
    ids = [i for i in (c.get("items") or [c.get("old_item"), c.get("new_item")]) if i]
    have = _items(ds["id"], ids)
    if any(str(i) not in have for i in ids):
        return "an item it names is gone"
    if any(_locked(it) for it in have.values()):
        return "an item it names is locked"
    if c["kind"] in ("superseded", "ask_closed", "promise_kept", "misfiled_rule") and c.get("old_claim") is not None:
        claims = claims_of(have[str(c["old_item"])])
        i = int(c["old_claim"])
        was = str((c.get("payload") or {}).get("old_text") or "")
        if not (0 <= i < len(claims)) or (was and claims[i].get("c") != was):
            return "the item was read again since, so the claim it was about changed"
        if db.value("SELECT 1 FROM synapse.claim_note WHERE dataset_id = %s AND item_id = %s AND claim_idx = %s "
                    "LIMIT 1", (ds["id"], c["old_item"], i)):
            return "the claim already carries a note"
    if c["kind"] == "duplicate" and have.get(str(c["old_item"]), {}).get("alias_of"):
        return "it is already a copy of another item"
    if c["kind"] == "duplicate":
        two = apart(have.get(str(c.get("old_item"))) or {}, have.get(str(c.get("new_item"))) or {})
        if two:
            return two
    return ""


BY_DATES = "dated duplicates, 85-03"
BY_FILES = "different files, 85-05"


def separate_dated_duplicates(ds: dict, *, apply: bool = False) -> dict:
    """Every duplicate that joined two events or meetings happening at different times, taken back (85-03): one
    applied is undone with its own Undo, so the copy is an item of its own again with its date; one still
    waiting is rejected, so it is never proposed again. `apply` False only counts."""
    return _separate_duplicates(ds, apart_in_time, BY_DATES, apply=apply)


def separate_file_duplicates(ds: dict, *, apply: bool = False) -> dict:
    """Every duplicate that joined two files whose contents differ or cannot be compared, taken back as the dated
    ones are (85-05): files are the same only when their contents match."""
    return _separate_duplicates(ds, contents_apart, BY_FILES, apply=apply)


def _separate_duplicates(ds: dict, test, label: str, *, apply: bool = False) -> dict:
    rows = db.rows("SELECT * FROM synapse.dream_change WHERE dataset_id = %s AND kind = 'duplicate' "
                   "AND state IN ('applied', 'waiting', 'shown') ORDER BY id DESC", (ds["id"],))
    out = {"duplicates": len(rows), "applied": 0, "waiting": 0, "undone": 0, "rejected": 0, "undo_left": 0,
           "failed": 0, "examples": []}
    for c in rows:
        pair = _items(ds["id"], [c.get("old_item"), c.get("new_item")])
        two = test(pair.get(str(c.get("old_item"))) or {}, pair.get(str(c.get("new_item"))) or {})
        if not two:
            continue
        out["applied" if c["state"] == "applied" else "waiting"] += 1
        if len(out["examples"]) < 5:
            out["examples"].append({"change": c["id"], "state": c["state"], "why": two})
        if not apply:
            continue
        if c["state"] == "applied":
            got = undo_change(ds, c, by=f"{label}: {two}")
            if got.get("ok"):
                out["undone"] += 1
                out["undo_left"] += len(got.get("left") or [])
            else:
                out["failed"] += 1
        else:
            out["rejected"] += db.run("UPDATE synapse.dream_change SET state = 'rejected', decided_at = now(), "
                                      "decided_by = %s WHERE id = %s AND state IN ('waiting', 'shown')",
                                      (f"{label}: {two}", c["id"]))
    if apply:
        for d in {c["dream_id"] for c in rows if c.get("dream_id")}:
            _refresh_counts(ds, d)
    return out


def _same_words(ds: dict, c: dict) -> bool:
    """A duplicate whose two items hold the very same words now, whoever found it."""
    if c["kind"] != "duplicate" or not c.get("old_item") or not c.get("new_item"):
        return False
    have = _items(ds["id"], [c["old_item"], c["new_item"]])
    a, b = have.get(str(c["old_item"])), have.get(str(c["new_item"]))
    return bool(a and b and a.get("kind") == b.get("kind") and tx.norm(a.get("raw") or "")
                and tx.norm(a.get("raw") or "") == tx.norm(b.get("raw") or ""))


def clear_backlog(ds: dict, *, apply: bool = False) -> dict:
    """Every change waiting for the owner, sorted (217-02): what still holds and is safe is applied (each with
    Undo), what no longer holds is closed as stale, and what is the owner's to judge waits: a rule the night
    thinks is a fact (their rules change how Rouh behaves) and a duplicate only the model saw. `apply` False
    only counts."""
    s = datasets.settings(ds)
    rows = db.rows("SELECT * FROM synapse.dream_change WHERE dataset_id = %s AND state = 'waiting' ORDER BY id",
                   (ds["id"],))
    out = {"waiting": len(rows), "applied": {}, "stale": {}, "left": {}, "failed": {}, "stale_why": {}}

    def bump(part: str, kind: str) -> None:
        out[part][kind] = out[part].get(kind, 0) + 1
    for c in rows:
        kind = c["kind"]
        why = _still_holds(ds, c)
        if why:
            bump("stale", kind)
            out["stale_why"][why] = out["stale_why"].get(why, 0) + 1
            if apply:
                db.run("UPDATE synapse.dream_change SET state = 'rejected', decided_at = now(), decided_by = %s "
                       "WHERE id = %s AND state = 'waiting'", (f"{BY_BACKLOG}: stale, {why}", c["id"]))
            continue
        if kind in BACKLOG_APPLY or exact_duplicate(c, s) or _same_words(ds, c):
            if not apply:
                bump("applied", kind)
                continue
            got = apply_change(ds, c, by=BY_BACKLOG)
            bump("applied" if got.get("ok") else "failed", kind)
            continue
        bump("left", kind)
    if apply:
        for d in {c["dream_id"] for c in rows if c.get("dream_id")}:
            _refresh_counts(ds, d)
    return out


# --- which of a night's finds are new, and the guard (D89) -----------------------------------------------

def _dedupe(ds: dict, changes: list[dict], viewer: list[str]) -> list[dict]:
    """One change per claim and kind, and one per pair of duplicates, the first found kept."""
    out, seen = [], set()
    for c in changes:
        key = (c["kind"], c.get("old_item"), c.get("old_claim")) if c["kind"] != "duplicate" else \
            ("duplicate", c.get("old_item"))
        if c["kind"] == "contradiction":
            key = ("contradiction",) + tuple(sorted([f"{c['old_item']}:{c['old_claim']}", f"{c['new_item']}:{c['new_claim']}"]))
        if key in seen:
            continue
        # A claim closed or replaced counts once, whichever kind found it first.
        if c["kind"] in ("superseded", "ask_closed", "promise_kept") and ("claim", c["old_item"], c["old_claim"]) in seen:
            continue
        seen.add(key)
        if c["kind"] in ("superseded", "ask_closed", "promise_kept"):
            seen.add(("claim", c["old_item"], c["old_claim"]))
        out.append(c)
    return out


def _settled_before(ds: dict, c: dict) -> bool:
    """Already done or decided on an earlier night: an applied or waiting change of the same claim, or one
    Petar rejected (never proposed to him again)."""
    if c["kind"] == "duplicate":
        return bool(db.value("SELECT 1 FROM synapse.dream_change WHERE dataset_id = %s AND kind = 'duplicate' AND "
                             "state IN ('applied', 'waiting', 'rejected') AND old_item = %s AND new_item = %s LIMIT 1",
                             (ds["id"], c["old_item"], c["new_item"])))
    if c["kind"] == "sensitivity_mismatch":
        return bool(db.value("SELECT 1 FROM synapse.dream_change WHERE dataset_id = %s AND kind = 'sensitivity_mismatch' "
                             "AND state IN ('waiting', 'rejected') AND payload->>'thread' = %s AND payload->>'to' = %s "
                             "LIMIT 1", (ds["id"], c["payload"]["thread"], c["payload"]["to"])))
    if c["kind"] == "contradiction":
        return bool(db.value("SELECT 1 FROM synapse.dream_change WHERE dataset_id = %s AND kind = 'contradiction' AND "
                             "state IN ('shown', 'rejected') AND ((old_item = %s AND old_claim = %s AND new_item = %s AND "
                             "new_claim = %s) OR (old_item = %s AND old_claim = %s AND new_item = %s AND new_claim = %s)) LIMIT 1",
                             (ds["id"], c["old_item"], c["old_claim"], c["new_item"], c["new_claim"],
                              c["new_item"], c["new_claim"], c["old_item"], c["old_claim"])))
    return bool(db.value("SELECT 1 FROM synapse.dream_change WHERE dataset_id = %s AND old_item = %s AND old_claim = %s AND "
                         "((kind = %s AND state = 'rejected') OR (kind IN ('superseded', 'ask_closed', 'promise_kept', "
                         "'misfiled_rule') AND state IN ('applied', 'waiting') AND (kind = 'misfiled_rule') = %s)) LIMIT 1",
                         (ds["id"], c["old_item"], c.get("old_claim"), c["kind"], c["kind"] == "misfiled_rule")))


def touched(c: dict, claims: dict) -> tuple[list[str], int]:
    """The items a change alters (the old side only) and how many claims that is."""
    if c["kind"] == "link_strength":
        return [], 0
    if c["kind"] == "sensitivity_mismatch":
        # A level raised changes no claim, only who may read it: it counts against the night's scope.
        return [r["id"] for r in c["payload"].get("raise") or []], 0
    if c["kind"] == "duplicate":
        return [c["old_item"]], max(1, claims.get(c["old_item"], 0))
    if c["kind"] == "contradiction":
        return [], 0
    return [c["old_item"]], 1


def guard_check(ds: dict, changes: list[dict], scope_ids: list[str], s) -> dict:
    """D89: no night changes more than the share of any area's claims, or of its own scope. Tripped, it
    applies nothing and everything waits."""
    share = float(s.dream_guard_share)
    least = int(s.dream_guard_min_claims)
    ids = list({i for c in changes for i in (c.get("items") or [c.get("old_item")]) if i})
    info = {r["id"]: r for r in db.rows(
        "SELECT id, coalesce(meta->>'area', '') AS area, coalesce(jsonb_array_length(xray->'claims'), 0) AS claims "
        "FROM synapse.item WHERE dataset_id = %s AND id = ANY(%s::uuid[])",
        (ds["id"], ids or ["00000000-0000-0000-0000-000000000000"]))}
    claims = {i: int(r["claims"]) for i, r in info.items()}
    by_area: dict[str, int] = {}
    items_touched: set = set()
    for c in changes:
        its, n = touched(c, claims)
        items_touched |= set(its)
        if its and n:
            area = (info.get(its[0]) or {}).get("area") or ""
            by_area[area] = by_area.get(area, 0) + n
    totals = {r["area"]: int(r["claims"]) for r in db.rows(
        "SELECT coalesce(meta->>'area', '') AS area, sum(coalesce(jsonb_array_length(xray->'claims'), 0)) AS claims "
        f"FROM synapse.item i WHERE i.dataset_id = %s AND {ELIGIBLE} GROUP BY 1", (ds["id"],))}
    areas = []
    tripped_why = ""
    for area, n in sorted(by_area.items(), key=lambda kv: -kv[1]):
        total = totals.get(area, 0)
        frac = n / total if total else 1.0
        areas.append({"area": area or "(no area)", "changed": n, "claims": total, "share": round(frac, 3),
                      "checked": total >= least})
        if total >= least and frac > share and not tripped_why:
            tripped_why = (f"It would have changed {n} of the {total} claims in the area {area or '(no area)'} "
                           f"({frac:.0%}, more than {share:.0%}), so it applied none of it and everything waits for you.")
    in_scope = len(scope_ids)
    scope_frac = len(items_touched) / in_scope if in_scope else 0.0
    if not tripped_why and in_scope and scope_frac > share:
        tripped_why = (f"It would have changed {len(items_touched)} of the {in_scope} items it read ({scope_frac:.0%}, "
                       f"more than {share:.0%}), so it applied none of it and everything waits for you.")
    return {"tripped": bool(tripped_why), "why": tripped_why, "share": share, "areas": areas[:20],
            "scope": {"items": in_scope, "touched": len(items_touched), "share": round(scope_frac, 3)},
            "area_minimum_claims": least}
