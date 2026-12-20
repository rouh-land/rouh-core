"""Memory's own decisions checked again against a stricter rule, and the ones that break it taken back (task 85,
step 85-05, from item 5's audit).

Petar, 20 December 2026, after the audit: "So what about the other mistakes?" Of the facts dreaming marked
replaced, 36% were wrong: a newer claim on the same topic that can be true beside the older one, or a
replacement whose newer statement cannot be found. Of the sensitivity labels the model set, 17% were wrong, all
of them "special" for things that are not a real person's own health, money, legal or intimate matters.
The rules are fixed where the decisions are made (`dreaming.not_a_replacement`, the reading's instructions);
this takes back what was made before them:

- `replacements(ds)`: every replacement still standing is held to the rule. One whose newer statement is not
  one of the newer item's claims as memory holds it now is taken back by code. Every other is judged on the
  owner's Claude plan ($0, the judge's use, as the audit grades), fifteen to a call, and one judged "both can be
  true" is taken back. Taken back is the Dreams page's own Undo for an applied one and Reject for a waiting one,
  with `decided_by` starting `BY_REPLACED`. The person's own words ("X, not Y", `said.py`) are never judged here.
- `labels(ds)`: every item the model labelled special is judged by the same definition on the plan, and one
  judged lower is set to that level, never below a level given with the item, with what it was kept in
  `sensitivity_why.rechecked` so `labels_back` puts it back. A thread dreaming raised to special only because of
  an item now lowered is undone with its own Undo, or the next night would raise the item again.

Each verdict is kept in Rouh's data directory (`synapse-audit/recheck-*.json`) as it comes, so a run cut off by a
restart picks up where it was and asks nothing twice. Without `apply` nothing in memory changes.

    python manage.py synapse_audit recheck replaced|labels [--apply]
    python manage.py synapse_audit recheck labels-back [--apply]
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import threading

from . import db, dreaming
from . import text as tx
from .db import Json

log = logging.getLogger("rouh.synapse.recheck")

BY_REPLACED = "recheck of replaced facts, 85-05"
BY_LABELS = "recheck of special labels, 85-05"
PER_CALL = 15
SNIP = 900
LEVEL = {"normal": 0, "private": 1, "special": 2}


# --- the judge on the owner's plan ----------------------------------------------------------------------

REPLACED_INSTRUCTIONS = """You check facts a memory system marked replaced. Each numbered case has an OLDER claim from an
older item and a NEWER claim from a later item that the system says replaces it. For each case answer:
- replaced: the newer claim gives a new value for the very same thing, so the older claim is no longer true now
  (a changed date, time, price, amount, code, commit or state, a decision changed, a problem now fixed, a task now
  done, something now there that was missing).
- both_true: both claims can be true at once: the newer adds a detail, counts something, tells a later or a
  different event, says who did something, or is about another screen, step, part or thing on the same topic.
- unsure: the words cannot tell.
why: at most 20 words. Answer every case by its number."""

LABEL_INSTRUCTIONS = """You check the sensitivity label of items in one person's memory. Each numbered item was labelled
special. Give the label it should have:
- special: only a real person's own health, money (their own accounts, pay, debts, bank or card details, their
  own purchases and bills), legal matters (their own case, contract dispute, fine, police or court matter) or
  intimate life.
- private: personal but not special: private contact details, account or workspace ids, sign-ins and keys,
  another person's ordinary life, family plans.
- normal: everything else, including technical, build and design documents, mock-ups and examples with made-up
  data (an invoice in a demo is not anyone's money), business pricing, contracts and work between companies, and
  general research about law, health or money that is not about a real person's own case.
When the text does not let you tell, keep special. why: at most 20 words. Answer every item by its number."""


def _schema(field: str, values: list[str]) -> dict:
    return {"type": "object", "additionalProperties": False, "required": ["answers"],
            "properties": {"answers": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["case", field, "why"],
                "properties": {"case": {"type": "integer"}, field: {"type": "string", "enum": values},
                               "why": {"type": "string"}}}}}}


REPLACED_SCHEMA = _schema("verdict", ["replaced", "both_true", "unsure"])
LABEL_SCHEMA = _schema("label", ["normal", "private", "special"])


def _cache(name: str) -> tuple[dict, str]:
    from . import audit

    path = os.path.join(audit._dir(), f"recheck-{name}.json")
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh), path
    except (OSError, ValueError):
        return {}, path


def _judge(ds: dict, name: str, instructions: str, schema: dict, field: str, cases: list[dict], say=print) -> dict:
    """{case key: {field, why}} for every case, asked on the owner's Claude plan, fifteen to a call, each answer
    kept as it comes. Never the per-use API: a use that is not on the plan here stops before asking anything."""
    from concurrent.futures import ThreadPoolExecutor

    from . import ai, datasets

    got, path = _cache(name)
    todo = [c for c in cases if c["key"] not in got]
    if not todo:
        return got
    s = datasets.settings(ds)
    model, org = str(s.judge_model), str(ds.get("org_id") or "")
    if not ai.on_plan("synapse_judge", org, model):
        raise RuntimeError("the recheck judges on the owner's Claude plan only, and it is not the road here")
    lock = threading.Lock()
    chunks = [todo[i:i + PER_CALL] for i in range(0, len(todo), PER_CALL)]
    say(f"  {len(todo)} to judge in {len(chunks)} calls on the plan ({len(cases) - len(todo)} judged before)")

    def one(chunk):
        from django.db import connection

        text = "\n\n".join(f"[{n}]\n{c['text']}" for n, c in enumerate(chunk, 1))
        try:
            answer = ai.generate(model=model, name=f"recheck_{name}", purpose="judge", trace=None,
                                 owner=datasets.owner_of(ds), schema=schema, max_tokens=4000, use="synapse_judge",
                                 timeout=600, instructions=instructions, text=text)
        except Exception as exc:  # noqa: BLE001 - a call that fails leaves its cases for the next run
            log.warning("a recheck call failed: %s", exc)
            return 0
        finally:
            connection.close()
        n = 0
        with lock:
            for a in answer.get("answers") or []:
                i = a.get("case")
                if isinstance(i, int) and 1 <= i <= len(chunk) and a.get(field):
                    got[chunk[i - 1]["key"]] = {field: a[field], "why": " ".join(str(a.get("why") or "").split())[:200]}
                    n += 1
            with open(path + ".part", "w", encoding="utf-8") as fh:
                json.dump(got, fh)
            os.replace(path + ".part", path)
        return n

    done = 0
    with ThreadPoolExecutor(4) as pool:
        for k, n in enumerate(pool.map(one, chunks), 1):
            done += n
            if k % 5 == 0 or k == len(chunks):
                say(f"  {k} of {len(chunks)} calls back, {done} answers")
    return got


def _snip(text, n: int = SNIP) -> str:
    t = " ".join(str(text or "").split())
    return t[:n] + ("..." if len(t) > n else "")


def _day(value) -> str:
    return value.strftime("%-d %b %Y") if isinstance(value, (dt.datetime, dt.date)) else str(value or "")[:10]


# --- replaced facts -------------------------------------------------------------------------------------

def newer_statement(change: dict, items: dict) -> tuple[int | None, str]:
    """(where, text) of the newer statement a replacement rests on, as memory holds the newer item now: its claim
    at `new_claim` when that is still the statement the change was made from, else the claim holding those words
    if the item was read again since, else (None, "")."""
    new = items.get(str(change.get("new_item")))
    if new is None:
        return None, ""
    claims = dreaming.claims_of(new)
    was = tx.norm(str((change.get("payload") or {}).get("new_text") or ""))
    i = change.get("new_claim")
    if isinstance(i, int) and 0 <= i < len(claims):
        now = str(claims[i].get("c") or "")
        if now.strip() and (not was or tx.norm(now) == was):
            return i, now
    if was:
        for k, c in enumerate(claims):
            if tx.norm(str(c.get("c") or "")) == was:
                return k, str(c.get("c") or "")
    return None, ""


def replacements(ds: dict, *, apply: bool = False, judge: bool = True, say=print) -> dict:
    rows = db.rows("SELECT * FROM synapse.dream_change WHERE dataset_id = %s AND kind = 'superseded' "
                   "AND state IN ('applied', 'waiting', 'shown') ORDER BY id", (ds["id"],))
    out = {"standing": len(rows), "said_by_owner": 0, "no_newer_statement": 0, "repointed": 0, "judged": 0,
           "replaced": 0, "both_true": 0, "unsure": 0, "not_judged": 0, "undone": 0, "rejected": 0, "failed": 0,
           "applied_left": 0, "examples": []}
    take: list[tuple[dict, str]] = []
    cases: list[dict] = []
    for c in rows:
        p = c.get("payload") or {}
        if p.get("said"):
            out["said_by_owner"] += 1  # the person's own words: theirs, not a judge's
            continue
        items = dreaming._items(ds["id"], [c.get("old_item"), c.get("new_item")])
        where, newer = newer_statement(c, items)
        if where is None:
            out["no_newer_statement"] += 1
            take.append((c, "the newer statement it rests on is not in the newer item"))
            continue
        if where != c.get("new_claim"):
            out["repointed"] += 1
            if apply:
                db.run("UPDATE synapse.dream_change SET new_claim = %s WHERE id = %s", (where, c["id"]))
                db.run("UPDATE synapse.claim_note SET by_claim = %s WHERE change_id = %s", (where, c["id"]))
        old, new = items.get(str(c["old_item"])) or {}, items.get(str(c["new_item"])) or {}
        cases.append({"key": str(c["id"]), "change": c,
                      "text": f"OLDER ({_day(old.get('said_at') or old.get('stored_at'))}, from \"{old.get('title')}\"): "
                              f"{p.get('old_text') or ''}\nNEWER ({_day(new.get('said_at') or new.get('stored_at'))}, "
                              f"from \"{new.get('title')}\"): {newer}"})
    verdicts = _judge(ds, "replaced", REPLACED_INSTRUCTIONS, REPLACED_SCHEMA, "verdict", cases, say) if judge and cases \
        else _cache("replaced")[0]
    for case in cases:
        v = verdicts.get(case["key"])
        if v is None:
            out["not_judged"] += 1
            continue
        out["judged"] += 1
        out[v["verdict"]] += 1
        if v["verdict"] == "both_true":
            take.append((case["change"], f"both can be true: {v['why']}"))
    for c, why in take:
        if len(out["examples"]) < 8:
            out["examples"].append({"change": c["id"], "state": c["state"], "why": why[:160]})
        if not apply:
            continue
        if c["state"] == "applied":
            got = dreaming.undo_change(ds, c, by=f"{BY_REPLACED}: {why}"[:400])
            out["undone" if got.get("ok") else "failed"] += 1
        else:
            out["rejected"] += db.run("UPDATE synapse.dream_change SET state = 'rejected', decided_at = now(), "
                                      "decided_by = %s WHERE id = %s AND state IN ('waiting', 'shown')",
                                      (f"{BY_REPLACED}: {why}"[:400], c["id"]))
    if apply:
        for d in {c["dream_id"] for c, _ in take if c.get("dream_id")}:
            dreaming._refresh_counts(ds, d)
    out["applied_left"] = db.value("SELECT count(*) FROM synapse.dream_change WHERE dataset_id = %s AND "
                                   "kind = 'superseded' AND state = 'applied'", (ds["id"],))
    return out


# --- special labels -------------------------------------------------------------------------------------

def labels(ds: dict, *, apply: bool = False, judge: bool = True, say=print) -> dict:
    rows = db.rows("SELECT id, title, raw, body, sensitivity_why, meta->>'thread' AS thread FROM synapse.item "
                   "WHERE dataset_id = %s AND deleted_at IS NULL AND sensitivity = 'special' AND "
                   "sensitivity_why->>'set_by' = 'the model, when it read the item' ORDER BY id", (ds["id"],))
    out = {"model_special": len(rows), "judged": 0, "special": 0, "private": 0, "normal": 0, "not_judged": 0,
           "kept_by_given_level": 0, "lowered": 0, "thread_raises_undone": 0, "examples": []}
    cases = [{"key": str(r["id"]), "row": r,
              "text": f"TITLE: {r['title']}\n{_snip(r['raw'] or r['body'])}"} for r in rows]
    verdicts = _judge(ds, "labels", LABEL_INSTRUCTIONS, LABEL_SCHEMA, "label", cases, say) if judge and cases \
        else _cache("labels")[0]
    lowered_threads: set[str] = set()
    lowered_ids: list[str] = []
    at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for case in cases:
        v = verdicts.get(case["key"])
        if v is None:
            out["not_judged"] += 1
            continue
        out["judged"] += 1
        out[v["label"]] += 1
        r = case["row"]
        why = dict(r["sensitivity_why"] or {})
        given = why.get("given") if why.get("given") in LEVEL else "normal"
        to = max(v["label"], given, key=lambda x: LEVEL[x])
        if to == "special":
            if v["label"] != "special":
                out["kept_by_given_level"] += 1
            continue
        if len(out["examples"]) < 8:
            out["examples"].append({"item": case["key"], "title": (r["title"] or "")[:80], "to": to, "why": v["why"]})
        out["lowered"] += 1
        lowered_ids.append(case["key"])
        if r.get("thread"):
            lowered_threads.add(r["thread"])
        if not apply:
            continue
        why["rechecked"] = {"from": "special", "to": to, "why": v["why"], "by": BY_LABELS, "at": at,
                            "set_by_before": why.get("set_by")}
        why["set_by"] = f"rechecked against what special means ({BY_LABELS})"
        db.run("UPDATE synapse.item SET sensitivity = %s, sensitivity_why = %s::jsonb WHERE dataset_id = %s AND id = %s "
               "AND sensitivity = 'special'", (to, Json(why), ds["id"], r["id"]))
    out["thread_raises_undone"] = _thread_raises(ds, lowered_threads, lowered_ids, apply=apply)
    return out


def _thread_raises(ds: dict, threads: set[str], lowered: list[str], *, apply: bool) -> int:
    """Raises to special dreaming made to match a thread whose own special items are all lowered now: undone with
    their own Undo, so the next night does not raise the lowered items back."""
    n = 0
    for t in threads:
        own = db.value("SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND meta->>'thread' = %s AND "
                       "deleted_at IS NULL AND sensitivity = 'special' AND coalesce(sensitivity_why->>'set_by', '') "
                       "<> 'dreaming, to match its thread' AND NOT (id::text = ANY(%s))", (ds["id"], t, lowered or [""]))
        if own:
            continue  # something of the thread is still special on its own: the night's raise stands
        for c in db.rows("SELECT * FROM synapse.dream_change WHERE dataset_id = %s AND kind = 'sensitivity_mismatch' "
                         "AND state = 'applied' AND payload->>'to' = 'special' AND payload->>'thread' = %s",
                         (ds["id"], t)):
            n += 1
            if apply:
                dreaming.undo_change(ds, c, by=f"{BY_LABELS}: the thread's special item was lowered")
    return n


def labels_back(ds: dict, *, apply: bool = False) -> dict:
    """Every label this recheck lowered, put back to special (its Undo)."""
    rows = db.rows("SELECT id, sensitivity, sensitivity_why FROM synapse.item WHERE dataset_id = %s AND "
                   "sensitivity_why->'rechecked'->>'by' = %s", (ds["id"], BY_LABELS))
    n = 0
    for r in rows:
        why = dict(r["sensitivity_why"] or {})
        was = why.pop("rechecked", {}) or {}
        if r["sensitivity"] != was.get("to"):
            continue  # changed since by something else: left as it is
        why["set_by"] = was.get("set_by_before") or "the model, when it read the item"
        n += 1
        if apply:
            db.run("UPDATE synapse.item SET sensitivity = %s, sensitivity_why = %s::jsonb WHERE id = %s",
                   (was.get("from") or "special", Json(why), r["id"]))
    return {"lowered_by_recheck": len(rows), "put_back": n if apply else 0, "would_put_back": n}
