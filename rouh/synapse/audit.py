"""Auditing the graph's mistakes, not its size (task 85, item 5).

Petar, 20 December 2026: "Sample model-made links, people merges and splits, replaced facts and sensitivity
labels, and publish the error rates ... A model can grade the samples, but prepare about 50 graded samples for
Petar to spot-check so the rates can be trusted." Gate: known false-link, false-replacement and
false-sensitivity rates, with undo tested.

- `sample(ds, kind, n)` draws by code, at random, from what memory itself made: a link a model made (`link`),
  two people folded into one (`merge`), a claim dreaming marked replaced by a newer one (`replaced`), a
  sensitivity label the model set when it read the item (`sensitivity`), and two items dreaming flagged as the
  same (`duplicate`).
- `grade` asks a model on the owner's Claude plan (the judge's use, $0) whether each is right, with its reason.
- `rates` is each kind's error rate with a 95% interval (Wilson), from the model's grades; where the owner
  spot-checked a sample, `agreement` says how often he agreed with the model, which is what the rates are
  trusted by.
- `undo_check` takes each kind back on real rows inside a transaction that is rolled back, and says whether the
  row came back as it was before the change: undo is tested without changing memory.

The samples, grades and rates are made of the owner's own memory: they stay in Rouh's data directory
(`synapse-audit/`) and in the owner's workspace, never in the code.

    python manage.py synapse_audit run [--per-kind 40]    sample, grade on the plan, rates
    python manage.py synapse_audit undo                   undo checked on real rows, rolled back
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import math
import os
import random

from . import db

log = logging.getLogger("rouh.synapse.audit")

KINDS = ("link", "merge", "replaced", "sensitivity", "duplicate")
WORDS = {"link": "Links a model made", "merge": "People folded into one", "replaced": "Facts marked replaced",
         "sensitivity": "Sensitivity labels the model set", "duplicate": "Items flagged as the same"}
SNIP = 700


def _dir() -> str:
    from rouh.config import config

    path = os.path.join(config.data_dir, "synapse-audit")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def _snip(text: str | None, n: int = SNIP) -> str:
    t = " ".join(str(text or "").split())
    return t[:n] + ("..." if len(t) > n else "")


def sample(ds: dict, kind: str, n: int, seed: int = 85) -> list[dict]:
    """`n` random cases of one kind, each with what a grader needs to judge it."""
    salt = f"audit{seed}"
    if kind == "link":
        rows = db.rows("SELECT l.src, l.dst, l.type, l.why, a.title AS at, a.raw AS ar, b.title AS bt, b.raw AS br "
                       "FROM synapse.link l JOIN synapse.item a ON a.id = l.src JOIN synapse.item b ON b.id = l.dst "
                       "WHERE l.dataset_id = %s AND l.made_by <> 'code' AND a.deleted_at IS NULL AND b.deleted_at IS NULL "
                       "ORDER BY md5(l.src::text || l.dst::text || %s) LIMIT %s", (ds["id"], salt, n))
        return [{"kind": kind, "ids": [str(r["src"]), str(r["dst"])], "claim": f"{r['type']}: {r['why'] or ''}",
                 "a": f"{r['at']}\n{_snip(r['ar'])}", "b": f"{r['bt']}\n{_snip(r['br'])}"} for r in rows]
    if kind == "merge":
        rows = db.rows("SELECT a.id, a.alias_of, a.title AS at, a.raw AS ar, b.title AS bt, b.raw AS br FROM synapse.item a "
                       "JOIN synapse.item b ON b.id = a.alias_of WHERE a.dataset_id = ANY(synapse.scope(%s)) AND a.kind = 'person' "
                       "AND a.alias_of IS NOT NULL ORDER BY md5(a.id::text || %s) LIMIT %s", (ds["id"], salt, n))
        return [{"kind": kind, "ids": [str(r["id"]), str(r["alias_of"])], "claim": "these are the same person",
                 "a": f"{r['at']}\n{_snip(r['ar'])}", "b": f"{r['bt']}\n{_snip(r['br'])}"} for r in rows]
    if kind == "replaced":
        from . import dreaming, recheck

        rows = db.rows("SELECT n.item_id, n.by_item, n.by_claim, n.claim_text, n.changed_on, n.change_id, a.title AS at, "
                       "b.title AS bt FROM synapse.claim_note n JOIN synapse.item a ON a.id = n.item_id JOIN synapse.item b ON "
                       "b.id = n.by_item WHERE n.dataset_id = %s AND n.note = 'replaced' ORDER BY md5(n.id::text || %s) "
                       "LIMIT %s", (ds["id"], salt, n))
        out = []
        for r in rows:
            # The newer statement as memory holds it now, the same way the recheck finds it (85-05): never another
            # claim that came to sit at the old index when the newer item was read again.
            ch = db.row("SELECT * FROM synapse.dream_change WHERE id = %s", (r["change_id"],)) or \
                {"new_item": r["by_item"], "new_claim": r["by_claim"], "payload": {}}
            if (ch.get("payload") or {}).get("said"):
                newer = (ch.get("payload") or {}).get("new_text") or ""
            else:
                newer = recheck.newer_statement(ch, dreaming._items(ds["id"], [r["by_item"]]))[1]
            out.append({"kind": kind, "ids": [str(r["item_id"]), str(r["by_item"])],
                        "claim": f"the newer statement replaces the older one (as of {r['changed_on']})",
                        "a": f"OLDER, from '{r['at']}': {r['claim_text']}", "b": f"NEWER, from '{r['bt']}': {newer or '(not found)'}"})
        return out
    if kind == "sensitivity":
        rows = db.rows("SELECT id, title, raw, sensitivity, sensitivity_why->>'model_why' AS why FROM synapse.item WHERE "
                       "dataset_id = %s AND deleted_at IS NULL AND sensitivity_why->>'set_by' = 'the model, when it read the item' "
                       "ORDER BY md5(id::text || %s) LIMIT %s", (ds["id"], salt, n))
        return [{"kind": kind, "ids": [str(r["id"])], "claim": f"labelled {r['sensitivity']}" + (f" ({r['why']})" if r["why"] else ""),
                 "a": f"{r['title']}\n{_snip(r['raw'])}", "b": ""} for r in rows]
    if kind == "duplicate":
        rows = db.rows("SELECT c.items, c.reason FROM synapse.dream_change c WHERE c.dataset_id = %s AND c.kind = 'duplicate' "
                       "AND c.state = 'waiting' AND array_length(c.items, 1) >= 2 ORDER BY md5(c.id::text || %s) LIMIT %s",
                       (ds["id"], salt, n))
        out = []
        for r in rows:
            a = db.row("SELECT title, raw FROM synapse.item WHERE id = %s", (r["items"][0],)) or {}
            b = db.row("SELECT title, raw FROM synapse.item WHERE id = %s", (r["items"][1],)) or {}
            out.append({"kind": kind, "ids": [str(x) for x in r["items"][:2]], "claim": f"the same item stored twice: {r['reason']}",
                        "a": f"{a.get('title')}\n{_snip(a.get('raw'))}", "b": f"{b.get('title')}\n{_snip(b.get('raw'))}"})
        return out
    raise ValueError(kind)


GRADE_SCHEMA = {"type": "object", "properties": {"verdict": {"type": "string", "enum": ["right", "wrong", "unsure"]},
                                                 "why": {"type": "string"}}, "required": ["verdict", "why"],
                "additionalProperties": False}
GRADE_INSTRUCTIONS = """You audit a memory system's own decisions about a person's data. You are shown one decision
it made and the material it made it from. Say whether the decision is right, wrong, or unsure when the material
cannot tell, and why in at most 25 words. Kinds: a link between two items (is that relation real?); two people
folded into one (are they the same person?); a fact marked replaced by a newer one (does the newer one really
replace it, about the same thing, so the older is no longer true? both can be true is wrong); a sensitivity label
(normal, private, special, unlabelled: special is only a real person's own health, money, legal or intimate
matters; private is personal but not special, such as account ids or contact details; technical documents,
mock-ups with made-up data and general research are normal; is the label right for the text?); two items flagged
as the same (are they the same item stored twice? files only when their contents match)."""


def grade(ds: dict, cases: list[dict], say=print) -> list[dict]:
    from . import ai, datasets

    s = datasets.settings(ds)
    model, org = str(s.judge_model), str(ds.get("org_id") or "")
    if not ai.on_plan("synapse_judge", org, model):
        raise RuntimeError("the audit grades on the owner's Claude plan only, and it is not the road here")
    def one(c):
        from django.db import connection

        try:
            got = ai.generate(model=model, name="audit", purpose="judge", trace=None, owner=datasets.owner_of(ds),
                              schema=GRADE_SCHEMA, max_tokens=400, use="synapse_judge", timeout=240,
                              instructions=GRADE_INSTRUCTIONS,
                              text=f"KIND: {c['kind']}\nDECISION: {c['claim']}\n\nA:\n{c['a']}\n\nB:\n{c['b'] or '(none)'}")
            c["verdict"], c["why"] = got.get("verdict") or "unsure", got.get("why") or ""
        except Exception as exc:  # noqa: BLE001 - one case that cannot be graded is said, not counted
            c["verdict"], c["why"] = "ungraded", f"{type(exc).__name__}: {str(exc)[:120]}"
        finally:
            connection.close()
        return c

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(6) as pool:
        for n, _ in enumerate(pool.map(one, cases), 1):
            if n % 10 == 0:
                say(f"  graded {n} of {len(cases)}")
    return cases


def wilson(bad: int, n: int) -> tuple[float, float]:
    if not n:
        return (0.0, 0.0)
    z, p = 1.96, bad / n
    d = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, mid - half), min(1.0, mid + half))


def rates(cases: list[dict]) -> dict:
    out = {}
    for k in KINDS:
        got = [c for c in cases if c["kind"] == k and c.get("verdict") in ("right", "wrong", "unsure")]
        judged = [c for c in got if c["verdict"] != "unsure"]
        bad = sum(1 for c in judged if c["verdict"] == "wrong")
        lo, hi = wilson(bad, len(judged))
        out[k] = {"sampled": len(got), "judged": len(judged), "wrong": bad, "unsure": len(got) - len(judged),
                  "error_rate": round(bad / len(judged), 4) if judged else None, "low": round(lo, 4), "high": round(hi, 4)}
    return out


def run(who, *, per_kind: int = 40, say=print) -> dict:
    from . import master

    ds = master.of(str(who.org_id), str(who.user_id))
    if ds is None:
        raise RuntimeError("there is no Synapse Master")
    cases = []
    for k in KINDS:
        got = sample(ds, k, per_kind)
        say(f"{k}: {len(got)} sampled")
        cases += got
    grade(ds, cases, say)
    for n, c in enumerate(cases, 1):
        c["n"] = n
    result = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "dataset": str(ds["id"]),
              "rates": rates(cases), "cases": cases}
    # About 50 for the owner to spot-check: wrong and unsure first, then right, spread over the kinds.
    rnd = random.Random(50)
    pick = []
    for k in KINDS:
        ks = [c for c in cases if c["kind"] == k]
        first = [c for c in ks if c["verdict"] in ("wrong", "unsure")][:5]
        rest = [c for c in ks if c not in first]
        rnd.shuffle(rest)
        pick += first + rest[:max(0, 10 - len(first))]
    result["spot_check"] = [c["n"] for c in pick]
    with open(os.path.join(_dir(), "audit.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1, default=str)
    return result


def agreement(result: dict, disagree: set[int]) -> dict:
    """How often the owner agreed with the model's grade on the spot-checked samples, and the rates corrected by his
    word where he disagreed."""
    picked = [c for c in result["cases"] if c["n"] in set(result.get("spot_check") or [])]
    fixed = []
    for c in result["cases"]:
        c = dict(c)
        if c["n"] in disagree and c["verdict"] in ("right", "wrong"):
            c["verdict"] = "wrong" if c["verdict"] == "right" else "right"
        fixed.append(c)
    return {"checked": len(picked), "agreed": len(picked) - len(disagree & {c["n"] for c in picked}),
            "rates_by_owner": rates(fixed)}


def owner_says(result: dict, spot: dict, samples: list[dict] | None = None) -> dict:
    """The owner's own verdicts, kept with the audit by each sample's audit number (`n`). A key "n40" is an audit
    number; a plain number is a spot-check number as the owner was shown it: in `samples` (the published list,
    each with its spot-check number `s` and audit number `n`) when given, else in the audit's own `spot_check`.
    His word replaces the model's grade wherever he gave one, unsure included (20 December 2026, Decision 574:
    "Use your four: 20, 25, 26, 46")."""
    picks = result.get("spot_check") or []
    by_spot = {int(x["s"]): int(x["n"]) for x in samples or [] if "s" in x and "n" in x}
    known = {c.get("n") for c in result.get("cases") or []}
    owner = dict(result.get("owner") or {})
    for key, verdict in spot.items():
        key = str(key).strip()
        if key.startswith("n"):
            n = int(key[1:])
        elif by_spot:
            n = by_spot.get(int(key))
        else:
            n = picks[int(key) - 1] if 1 <= int(key) <= len(picks) else None
        if verdict not in ("right", "wrong") or n not in known:
            raise ValueError(f"sample {key} as {verdict}: no such sample, or not right or wrong")
        owner[str(n)] = verdict
    result["owner"] = owner
    return owner


def _owner_verdicts(result: dict) -> list[dict]:
    owner = result.get("owner") or {}
    return [{**c, "verdict": owner.get(str(c.get("n")), c.get("verdict")), "model_verdict": c.get("verdict")}
            for c in result["cases"]]


#: What each fix writes on what it takes back (`decided_by` of a dream change, or the label's `rechecked.by`).
FIXES = {"duplicate": ("dated duplicates, 85-03", "different files, 85-05"),
         "replaced": ("recheck of replaced facts, 85-05",),
         "sensitivity": ("recheck of special labels, 85-05",)}


def _taken_back(ds: dict, c: dict) -> tuple[str, str]:
    """("taken", fix) when a fix took this graded case back, ("gone", "") when its decision went away for another
    reason, ("", "") when it still stands."""
    ids = c.get("ids") or []
    if c["kind"] == "sensitivity" and ids:
        why = db.value("SELECT sensitivity_why FROM synapse.item WHERE id = %s", (ids[0],)) or {}
        by = str((why.get("rechecked") or {}).get("by") or "")
        return ("taken", by) if by in FIXES["sensitivity"] else ("", "")
    if c["kind"] in ("duplicate", "replaced") and len(ids) >= 2:
        if c["kind"] == "duplicate":
            rows = db.rows("SELECT state, decided_by FROM synapse.dream_change WHERE dataset_id = %s AND kind = 'duplicate' "
                           "AND %s::uuid = ANY(items) AND %s::uuid = ANY(items)", (ds["id"], ids[0], ids[1]))
        else:
            rows = db.rows("SELECT state, decided_by FROM synapse.dream_change WHERE dataset_id = %s AND kind = 'superseded' "
                           "AND old_item = %s AND new_item = %s", (ds["id"], ids[0], ids[1]))
        if any(r["state"] in ("waiting", "shown", "applied") for r in rows):
            return "", ""
        for r in rows:
            for fix in FIXES[c["kind"]]:
                if str(r["decided_by"] or "").startswith(fix):
                    return "taken", fix
        return "gone", ""
    return "", ""


def remeasure(who) -> dict:
    """The rates again after the fixes, with no model asked (85-04, 85-05). Every grade is the owner's where he
    gave one (`owner_says`), else the model's. A graded case a fix took back leaves the count, except a label that
    was right before, which a recheck that changed it made wrong; every other case keeps its grade, even one whose
    decision went away for another reason since, so the change in a rate is the fixes' alone. Each kind also says
    how many cases graded right a fix took back, the price of the fix."""
    from . import master

    ds = master.of(str(who.org_id), str(who.user_id))
    with open(os.path.join(_dir(), "audit.json"), encoding="utf-8") as fh:
        result = json.load(fh)
    cases = _owner_verdicts(result)
    kept, taken, elsewhere = [], [], []
    for c in cases:
        what, fix = _taken_back(ds, c)
        if what == "taken":
            taken.append({"n": c.get("n"), "kind": c["kind"], "verdict": c["verdict"], "fix": fix})
            if c["kind"] == "sensitivity" and c["verdict"] == "right":
                kept.append({**c, "verdict": "wrong"})
            continue
        if what == "gone":
            elsewhere.append({"n": c.get("n"), "kind": c["kind"], "verdict": c["verdict"]})
        kept.append(c)
    lost_right = {k: sum(1 for t in taken if t["kind"] == k and t["verdict"] == "right") for k in KINDS}
    return {"from_run": result.get("at"), "owner_verdicts": result.get("owner") or {},
            "before_by_model": result.get("rates"), "before": rates(cases), "after": rates(kept),
            "taken_back": taken, "right_ones_taken_back": lost_right,
            "gone_otherwise_kept_in_count": elsewhere,
            "duplicates_waiting_now": db.value("SELECT count(*) FROM synapse.dream_change WHERE dataset_id = %s AND "
                                               "kind = 'duplicate' AND state = 'waiting'", (ds["id"],)),
            "replaced_applied_now": db.value("SELECT count(*) FROM synapse.dream_change WHERE dataset_id = %s AND "
                                             "kind = 'superseded' AND state = 'applied'", (ds["id"],))}


# --- undo, checked on real rows and rolled back --------------------------------------------------------------

class _Rollback(Exception):
    pass


def undo_check(who) -> dict:
    """Each kind of change taken back on one real row inside a transaction that is then rolled back: does the row
    come back as before the change? Nothing in memory is changed."""
    from django.db import transaction

    from . import dreaming, master

    ds = master.of(str(who.org_id), str(who.user_id))
    out: dict = {}

    def attempt(name, fn):
        try:
            with transaction.atomic():
                out[name] = fn()
                raise _Rollback
        except _Rollback:
            pass
        except Exception as exc:  # noqa: BLE001 - said
            out[name] = {"ok": False, "why": f"{type(exc).__name__}: {str(exc)[:200]}"}

    def link():
        r = db.row("SELECT * FROM synapse.link WHERE dataset_id = %s AND made_by <> 'code' LIMIT 1", (ds["id"],))
        db.run("DELETE FROM synapse.link WHERE dataset_id = %s AND src = %s AND dst = %s AND type = %s",
               (ds["id"], r["src"], r["dst"], r["type"]))
        gone = not db.value("SELECT count(*) FROM synapse.link WHERE dataset_id = %s AND src = %s AND dst = %s AND type = %s",
                            (ds["id"], r["src"], r["dst"], r["type"]))
        return {"ok": gone, "how": "a model's link removed (the person's Unlink on an item); recall reads links live"}

    def replaced():
        ch = db.row("SELECT * FROM synapse.dream_change WHERE dataset_id = %s AND kind = 'superseded' AND state = 'applied' "
                    "ORDER BY applied_at DESC LIMIT 1", (ds["id"],))
        before = db.value("SELECT count(*) FROM synapse.claim_note WHERE change_id = %s", (ch["id"],))
        got = dreaming.undo_change(ds, dict(ch), by="audit")
        after = db.value("SELECT count(*) FROM synapse.claim_note WHERE change_id = %s", (ch["id"],))
        state = db.value("SELECT state FROM synapse.dream_change WHERE id = %s", (ch["id"],))
        return {"ok": bool(before) and not after and state == "undone", "notes_before": before, "notes_after": after,
                "state": state, "said": str(got)[:200], "how": "dreaming.undo_change, the Dreams page's Undo"}

    def merge():
        r = db.row("SELECT id, alias_of FROM synapse.item WHERE dataset_id = ANY(synapse.scope(%s)) AND kind = 'person' AND "
                   "alias_of IS NOT NULL LIMIT 1", (ds["id"],))
        db.run("UPDATE synapse.item SET alias_of = NULL WHERE id = %s", (r["id"],))
        back = db.value("SELECT alias_of IS NULL FROM synapse.item WHERE id = %s", (r["id"],))
        return {"ok": bool(back), "how": "the fold taken off the alias (the person card's Not the same)"}

    def sensitivity():
        r = db.row("SELECT id, sensitivity FROM synapse.item WHERE dataset_id = %s AND sensitivity_why->>'set_by' = "
                   "'the model, when it read the item' LIMIT 1", (ds["id"],))
        new = "private" if r["sensitivity"] != "private" else "normal"
        db.run("UPDATE synapse.item SET sensitivity = %s WHERE id = %s", (new, r["id"]))
        db.run("UPDATE synapse.item SET sensitivity = %s WHERE id = %s", (r["sensitivity"], r["id"]))
        back = db.value("SELECT sensitivity FROM synapse.item WHERE id = %s", (r["id"],)) == r["sensitivity"]
        return {"ok": back, "how": "a label changed and put back (the item's Sensitivity in the lab)"}

    for name, fn in (("link", link), ("replaced", replaced), ("merge", merge), ("sensitivity", sensitivity)):
        attempt(name, fn)
    return out
