"""Dreaming: a nightly pass that compares Synapse's items over time (Petar, 5 October 2026; D86 to D92).

Synapse keeps every item and works out what matters when a question is asked, so OpenClaw's dreaming, which
promotes memories from a short-term tier to a long-term one, has nothing to do here, and nothing rewrites the
memory every night either. What Synapse lacked was a pass that compares items written at different times:
old facts won over new ones (the oldest code given as the latest, a landing time read from a deleted event),
open asks never closed, import mistakes piled up (a receipt stored four times, facts X-rayed as rules,
sensitivity inconsistent inside a thread), and usage feedback had to be run by hand.

**A night** (`run`), on Synapse Master at 01:00 (Clockwork) on the backfill lane, or any dataset from the lab's Dream now:

1. **Gather** (code): the items made or changed since the last night, the oldest items no night has read yet
   (`dream_backfill_items`), and each one's neighbours: the same thread, the same person, the same task, the
   same topic, links one hop out, and the closest by words and meaning. Each item with its neighbours is a
   group; a group is never a subset of one already taken. Code also finds a thread whose items disagree on
   sensitivity, which needs no model.
2. **Judge** (the model, Dreaming's on the Models page, structured output): each group returns proposals only, each with
   its kind, the item and claim numbers, a one-sentence reason and quotes. Code checks every quote against
   the stored text, exactly as an X-ray's quotes are checked, and drops a proposal whose quotes fail, and
   one that breaks a rule of its kind (an older "new" item, a closed ask closed again).
3. **Learn**: the usage feedback (`learning.plan`, D57), each move a change of its own.
4. **Guard** (D89): a night that would change more than `dream_guard_share` of any area's claims or of its
   scope applies none of it and keeps every change waiting, and says so.
5. **Apply** (code): the only stage that writes. Replaced claims, closed asks, kept promises and link moves
   apply by themselves (`dream_auto_*`); merges, kind changes and sensitivity wait for Petar's Approve or
   Reject; contradictions are only shown. Before anything is applied, the previous state of every touched
   claim, link and item field is saved on the change (`before`), so one change or a whole night is undone
   exactly. Nothing edits or deletes an item's text: a replaced or closed claim is a `claim_note` beside it.

**A night survives a restart** (15 November 2026). Its gather is saved as its `plan` (the seeds and groups),
each judged group's seed is marked read and its finds kept as it goes, a thread beats on its job's lock and its
own row the whole night, and a night picked up again while marked running carries on from its plan (`run`),
the same night, unless a live process still holds it; only after `TRIES` starts is it called failed, with the
reason, and what it found is kept waiting. "Changed" is capped at `dream_changed_items` a night, newest first,
so a backlog drains over nights (`scope_of`, `_since`).

**The rules, in code (D88 to D92).** The model decides and code applies; the model never writes. Only Apply
writes. A night's spend stops at `dream_cap_usd`, cleanly. Dreaming never learns from its own output: the
judge reads items without any dream note, a quote must be in an item's own stored text, and nothing a night
asked counts as usage. A change is visible only to someone who can read every item it names (`readers`, the
intersection); a special item never meets an item its readers cannot all read in one judge call; deleting an
item removes every change and note that depends on it (`forget_item`).

**Retrieval** reads the notes (`notes_for`, `annotate`): a replaced claim is left to a marker when the claim
that replaced it is in the pack ("FACT (replaced 3 Oct by [n])"), and the newer item is brought into the pack
when the asker may read it; a closed ask is never under OPEN ASKS AND PROMISES; an item whose claims were
replaced ranks lower, and a duplicate kept as an alias gives way to its canonical item. Answers still cite
the items, never a note.

**Where it is written.** This module is the night: gathering, judging, its stages, its schedule and tool, and
the one place that knows which nights this process holds (`_here`) and the orb's hook (`orb`). The rules a
proposal is held to are `dream_rules.py`, the changes with their Undo `dream_changes.py`, and what is read
from them `dream_views.py`; every name of theirs that others use is here too.
"""
from __future__ import annotations

import concurrent.futures
import logging
import threading
import time

from . import datasets, db, learning, search
from .db import Json
# Dreaming's own names, wherever they are written: everything outside asks `dreaming` for them.
from .dream_changes import (  # noqa: F401
    ALIKE_SHARE, ALIKE_SHARED, BACKLOG_APPLY, BY_BACKLOG, BY_DATES, BY_FILES, REPLACEABLE, _counts, _dedupe,
    _insert, _refresh_counts, _save, _settled_before, _visible, apply_change, change_row, clear_backlog, decide,
    decide_group, forget_item, guard_check, health, kinds_may_replace, note_from_reading, readers_of, ready,
    replaced_pairs, separate_dated_duplicates, separate_file_duplicates, touched, undo_change, undo_night,
)
from .dream_rules import (  # noqa: F401
    AUTO_SETTING, DATED_KINDS, ELIGIBLE, INSTRUCTIONS, ITEM_COLS, KINDS, KIND_WORDS, LEVEL, MODEL_KINDS,
    NEW_KINDS, NOT_DREAMED, SCHEMA, STATES, _checked, _day, _group_text, _items, _now, _ts, _when, apart,
    apart_in_time, auto, check, claims_of, contents_apart, duplicate_pairs, exact_duplicate, file_hash,
    fingerprint, keep_apart, not_a_replacement, render, sensitivity_groups,
)
from .dream_views import (  # noqa: F401
    _change_line, _n, _night_brief, _plural, _took, annotate, change_view, diary, for_item, night, notes_for,
    summary_text, waiting,
)
from .trace import Trace

log = logging.getLogger("rouh.synapse.dreaming")

#: A night that has said nothing this long (no beat) and that nothing carried on is called failed.
STALE_HOURS = 6
#: The benchmark's frozen copy of Master (`snapshot.py`) is never dreamed over: nothing may change it.
FROZEN = ("This dataset is the benchmark's frozen copy of Synapse Master: nothing changes it, so it is never "
          "dreamed over.")
#: Draws a night on the orb (`runtime.OwnWork.note`), set by Rouh at start-up; None in a script.
orb = None


# --- settings and rows -------------------------------------------------------------------------

def running(ds_id: str) -> dict | None:
    """The night of this dataset still running or queued, or None.

    A night marked running whose beat has stopped and that no job will pick up again (it was started by the
    command or a job that ran out of tries, and Rouh stopped under it) is handed to the worker, which carries
    it on (`run`). One that has said nothing for `STALE_HOURS` all the same is called failed, saying so."""
    from . import ingest, worker

    for n in db.rows("SELECT d.id FROM synapse.dream d WHERE d.dataset_id = %s AND d.status = 'running' AND "
                     "coalesce((d.progress->>'beat')::timestamptz, d.started_at) < now() - make_interval(secs => %s) "
                     "AND NOT EXISTS (SELECT 1 FROM synapse.job j WHERE j.dataset_id = d.dataset_id AND j.kind = 'dream' "
                     "AND j.done_at IS NULL AND j.payload->>'dream' = d.id::text)", (ds_id, BEAT_LOST_SECONDS)):
        with _here_lock:
            if n["id"] in _here:
                continue
        ingest.enqueue(ds_id, "dream", payload={"dream": n["id"], "by": "carry-on"}, priority=1, lane="backfill")
        worker.poke()
        log.info("night %s of dreaming had stopped with nothing to carry it on; handed to the worker", n["id"])
    db.run("UPDATE synapse.dream SET status = 'failed', finished_at = now(), plan = '{}'::jsonb, "
           "stopped_why = 'It stopped saying it was alive for ' || %s || ' hours and nothing carried it on, so it "
           "never finished.' WHERE dataset_id = %s AND status IN ('running', 'queued') AND "
           "coalesce((progress->>'beat')::timestamptz, started_at) < now() - make_interval(hours => %s)",
           (str(STALE_HOURS), ds_id, STALE_HOURS))
    return db.row("SELECT * FROM synapse.dream WHERE dataset_id = %s AND status IN ('running', 'queued') "
                  "ORDER BY number DESC LIMIT 1", (ds_id,))


def queue(ds: dict, *, by: str = "page") -> dict:
    """A night, asked for now: its row at once (so the page can show it waiting) and its job on the
    backfill lane, ahead of the backfill's own items. One at a time per dataset."""
    from . import ingest, worker

    if ds.get("frozen"):
        return {"ok": False, "why": FROZEN}
    busy = running(ds["id"])
    if busy:
        return {"ok": False, "dream": busy["id"], "number": busy["number"],
                "why": f"Night {busy['number']} is still {'waiting to start' if busy['status'] == 'queued' else 'running'}."}
    s = datasets.settings(ds)
    row = _new_row(ds, by, s, status="queued")
    ingest.enqueue(ds["id"], "dream", payload={"dream": row["id"], "by": by}, priority=1, lane="backfill")
    worker.poke()
    return {"ok": True, "dream": row["id"], "number": row["number"]}


def _new_row(ds: dict, by: str, s, status: str = "running") -> dict:
    with db.atomic():
        db.run("SELECT pg_advisory_xact_lock(hashtext(%s))", ("dream:" + str(ds["id"]),))
        number = int(db.value("SELECT coalesce(max(number), 0) + 1 FROM synapse.dream WHERE dataset_id = %s",
                              (ds["id"],)) or 1)
        return db.row("INSERT INTO synapse.dream (dataset_id, number, by, status, cap_usd) VALUES (%s, %s, %s, %s, %s) "
                      "RETURNING *", (ds["id"], number, by, status, float(s.dream_cap_usd)))


def _orb(kind: str, dream: dict, ds: dict, what: str = "") -> None:
    if orb is None:
        return
    try:
        orb({"type": kind, "where": "rouh", "id": f"dream-{dream['id']}", "name": "synapse_dream", "ok": True,
             "what": f"Dreaming over {ds['name']}", "detail": what})
    except Exception:  # noqa: BLE001 - the orb is never a reason a night fails
        log.debug("could not draw the night on the orb", exc_info=True)


# --- 1. gather ---------------------------------------------------------------------------------

#: When an item last changed in a way a night reads: stored, edited, or X-rayed again.
CHANGED_AT = "greatest(i.stored_at, i.updated_at, coalesce((i.xray_by->>'at')::timestamptz, i.stored_at))"


def scope_of(ds: dict, s, since) -> dict:
    """What a night reads: what changed since the last one and since a night last read it, and the oldest items
    no night has read.

    The changed are capped at `dream_changed_items`, newest change first (about as many change on Master in a
    day as a night reads, so oldest first would only ever read old news); `capped` says the night left some,
    and then the next night keeps the same `since` (`_since`), so a backlog drains over several nights rather
    than making one night too long to finish."""
    changed, capped = [], False
    if since is not None:
        most = int(s.get("dream_changed_items", 300))
        changed = [r["id"] for r in db.rows(
            f"SELECT i.id FROM synapse.item i WHERE i.dataset_id = %s AND {ELIGIBLE} AND {CHANGED_AT} > %s "
            f"AND (i.dreamed_at IS NULL OR i.dreamed_at < {CHANGED_AT}) "
            f"ORDER BY {CHANGED_AT} DESC, i.id LIMIT %s", (ds["id"], since, most + 1))]
        capped = len(changed) > most
        changed = changed[:most]
    taken = set(changed)
    backfill = [r["id"] for r in db.rows(
        f"SELECT i.id FROM synapse.item i WHERE i.dataset_id = %s AND {ELIGIBLE} AND i.dreamed_at IS NULL "
        "AND (i.xray IS NOT NULL OR i.status = 'ready') ORDER BY coalesce(i.said_at, i.stored_at), i.id LIMIT %s",
        (ds["id"], int(s.dream_backfill_items) + len(taken)))]
    backfill = [i for i in backfill if i not in taken][:int(s.dream_backfill_items)]
    return {"changed": changed, "backfill": backfill, "capped": capped}


def _since(ds_id: str, number: int):
    """Where tonight's "changed" starts: the newest earlier night that got past judging (its seeds are read).

    A night that finished and took everything changed moves it on to when it started; one that left some (it
    was capped, or the spend cap stopped it, or it failed after judging) keeps its own `since`, so what it
    left is still tonight's. None when no night has got past judging: the first night reads the backfill only."""
    last = db.row("SELECT started_at, since, status, scope FROM synapse.dream WHERE dataset_id = %s AND number < %s "
                  "AND (status IN ('done', 'stopped') OR stage IN ('learn', 'guard', 'apply')) "
                  "ORDER BY number DESC LIMIT 1", (ds_id, number))
    if last is None:
        return None
    if last["status"] == "done" and not (last.get("scope") or {}).get("capped"):
        return last["started_at"]
    return last["since"] if last["since"] is not None else (last["started_at"] if last["status"] == "done" else None)


def _near(ds_id: str, ids: list[str], seed: dict, most: int) -> list[str]:
    """Of `ids`, the `most` nearest in time to the seed."""
    if not ids:
        return []
    got = _items(ds_id, ids)
    at = _ts(_when(seed))
    ranked = sorted((i for i in ids if i in got), key=lambda i: abs(_ts(_when(got[i])) - at))
    return ranked[:most]


def neighbours(ds: dict, seed: dict, s, me: str) -> list[tuple[str, str]]:
    """The items worth comparing with one item, each with why, best first (D87)."""
    ds_id = ds["id"]
    out: dict[str, str] = {}
    meta = seed.get("meta") or {}

    def take(ids, why, most=None):
        for i in ids[:most] if most else ids:
            if i and i != seed["id"] and i not in out:
                out[i] = why
    eligible = f"SELECT i.id FROM synapse.item i WHERE i.dataset_id = %s AND {ELIGIBLE} AND i.id <> %s "
    # Stored twice: the same title, the same kind (a receipt four times).
    if seed.get("title"):
        take([r["id"] for r in db.rows(eligible + "AND i.kind = %s AND lower(i.title) = lower(%s) LIMIT 6",
                                       (ds_id, seed["id"], seed["kind"], seed["title"]))], "the same title")
    if meta.get("thread"):
        take(_near(ds_id, [r["id"] for r in db.rows(eligible + "AND i.meta->>'thread' = %s LIMIT 60",
                                                      (ds_id, seed["id"], str(meta["thread"])))], seed, 6),
             "the same thread")
    hop = db.rows("SELECT CASE WHEN l.src = %s THEN l.dst ELSE l.src END AS other, l.type FROM synapse.link l "
                  "JOIN synapse.item i ON i.dataset_id = l.dataset_id AND i.id = CASE WHEN l.src = %s THEN l.dst ELSE l.src END "
                  f"WHERE l.dataset_id = %s AND (l.src = %s OR l.dst = %s) AND {ELIGIBLE} "
                  "ORDER BY l.strength DESC LIMIT 12", (seed["id"], seed["id"], ds_id, seed["id"], seed["id"]))
    take([h["other"] for h in hop if h["type"] in ("updates", "contradicts", "follows_up", "continues", "reply_to",
                                                    "in_thread", "attached")], "linked to it")
    # The same task, the same topic: items linked the same way to the same thing.
    for link_type, why, most in (("in", "the same task", 3), ("about", "the same topic", 2)):
        targets = [r["dst"] for r in db.rows(
            "SELECT l.dst FROM synapse.link l WHERE l.dataset_id = %s AND l.src = %s AND l.type = %s LIMIT 4",
            (ds_id, seed["id"], link_type))]
        for t in targets:
            # A topic or task with thousands of items is a hub: only the few nearest in time to this item.
            take(_linked_near(ds_id, t, (link_type,), seed, most), why)
        if link_type == "in":
            take([t for t in targets if t in _eligible_ids(ds_id, targets)], "its task")
    # The same person, in any role: an ask from Sam and the owner's answer to him are the same person's.
    people_of = [r["dst"] for r in db.rows(
        "SELECT DISTINCT l.dst FROM synapse.link l WHERE l.dataset_id = ANY(synapse.scope(%s)) AND l.src = %s "
        "AND l.type IN ('from', 'to', 'cc') AND l.dst::text <> %s LIMIT 6", (ds_id, seed["id"], me))]
    for person in people_of:
        take(_linked_near(ds_id, person, ("from", "to", "cc"), seed, 3), "the same person")
    if int(s.dream_matches) > 0:
        words = " ".join([seed.get("title") or "", (seed.get("xray") or {}).get("gist") or ""]).strip() \
            or " ".join((seed.get("raw") or "").split()[:40])
        vec = search.item_vectors(ds_id, [seed["id"]]).get(seed["id"])
        try:
            found = search.hybrid(ds_id, words, vec, asker=me, settings=s, depth=int(s.dream_matches) + 6,
                                  exclude_ids=[seed["id"]], exclude_kinds=NOT_DREAMED)
            ids = [f["item_id"] for f in found["items"]]
            take([i for i in ids if i in _eligible_ids(ds_id, ids)], "close by words and meaning",
                 int(s.dream_matches))
        except Exception:  # noqa: BLE001 - the search is one source of neighbours among six
            log.debug("the closest-matches search failed for %s", seed["id"], exc_info=True)
    return list(out.items())[:int(s.dream_neighbours)]


def _linked_near(ds_id: str, target: str, types: tuple, seed: dict, most: int) -> list[str]:
    """Items linked to `target` by one of `types`, the `most` nearest in time to the seed."""
    return [r["src"] for r in db.rows(
        "SELECT x.src FROM (SELECT DISTINCT ON (l.src) l.src, abs(extract(epoch FROM coalesce(i.said_at, i.stored_at) "
        "- %s::timestamptz)) AS gap FROM synapse.link l JOIN synapse.item i ON i.dataset_id = l.dataset_id AND i.id = l.src "
        f"WHERE l.dataset_id = %s AND l.dst = %s AND l.type = ANY(%s) AND l.src <> %s AND {ELIGIBLE} ORDER BY l.src) x "
        "ORDER BY x.gap NULLS LAST LIMIT %s", (_when(seed), ds_id, target, list(types), seed["id"], int(most)))]


def _eligible_ids(ds_id: str, ids) -> set[str]:
    ids = [str(i) for i in ids if i]
    if not ids:
        return set()
    return {r["id"] for r in db.rows(f"SELECT i.id FROM synapse.item i WHERE i.dataset_id = %s AND i.id = ANY(%s::uuid[]) "
                                     f"AND {ELIGIBLE}", (ds_id, ids))}


def groups_of(ds: dict, seeds: list[str], s, me: str, *, stop=None) -> list[dict]:
    """Each seed with its neighbours; a group that only repeats one already taken is left out."""
    out, seen = [], []
    items = _items(ds["id"], seeds)
    for sid in seeds:
        if stop is not None and stop():
            break
        seed = items.get(sid)
        if seed is None:
            continue
        near = neighbours(ds, seed, s, me)
        got = _items(ds["id"], [n for n, _ in near])
        members = [seed] + [got[n] for n, _ in near if n in got]
        members = keep_apart(members)
        ids = frozenset(m["id"] for m in members)
        if len(ids) < 2 or any(ids <= old for old in seen):
            continue
        seen.append(ids)
        why = dict(near)
        out.append({"seed": sid, "members": members, "why": [why.get(m["id"], "the item itself") for m in members]})
    return out


# --- 2. judge ----------------------------------------------------------------------------------

class _Shared:
    """The night's trace as each judge thread sees it: one call written at a time, and the spend counted, so
    the cap holds while calls run side by side. Its ids make the logged prompt findable by a deletion (D60)."""

    def __init__(self, trace, lock, spent):
        self.trace, self.lock, self.spent = trace, lock, spent
        self.dataset_id, self.id = trace.dataset_id, trace.id

    def call(self, **kw) -> dict:
        with self.lock:
            self.spent["usd"] += float(kw.get("cost") or 0)
            self.spent["calls"] += 1
            return self.trace.call(**kw)


def judge(ds: dict, group: dict, s, trace, lock, spent) -> dict:
    """One group asked of the model; its proposals checked. Never writes."""
    from . import ai

    members = group["members"]
    try:
        got = ai.generate(model=s.dream_model, instructions=INSTRUCTIONS, text=_group_text(group),
                          schema=SCHEMA, name="dream_proposals", purpose="dream", trace=_Shared(trace, lock, spent),
                          items=[m["id"] for m in members], owner=datasets.owner_of(ds), max_tokens=3000)
        ok, error, cost = True, "", float(got.get("_cost") or 0)
    except Exception as exc:  # noqa: BLE001 - one group failing never stops the night
        got, ok, error, cost = {"proposals": []}, False, f"{type(exc).__name__}: {exc}", 0.0
    return _checked(got, members, ok, error, cost)


#: At most this many old versions are deleted in one night, oldest first.
PRUNE_MOST = 5000


def prune_versions(ds: dict, s) -> dict:
    """Delete the old versions older than `version_days` (D27), oldest first and at most `PRUNE_MOST` a night.
    Until 4 December 2026 nothing did, though the number said 90; it is ten years now, since as-of answers read
    the versions (`recall.as_of_pack`), so this deletes nothing until someone shortens it."""
    days = int(s.get("version_days", 3650) or 0)
    if days < 1:
        return {"days": days, "deleted": 0, "note": "kept for good"}
    n = db.run("DELETE FROM synapse.item_version WHERE id IN (SELECT id FROM synapse.item_version WHERE dataset_id = %s "
               "AND made_at < now() - make_interval(days => %s) ORDER BY made_at LIMIT %s)", (ds["id"], days, PRUNE_MOST))
    return {"days": days, "deleted": int(n or 0)}


# --- the night ------------------------------------------------------------------------------------

#: A night run with `hold`: nothing applies by itself, every change waits for Petar (`manage.py synapse_dream run
#: --hold`), for a night to look at before anything of it reaches an answer.
HOLD = {key: False for key in set(AUTO_SETTING.values())}


#: How many times one night is started, counting the first, before a night Rouh keeps stopping under is called
#: failed. A deploy restarts Rouh; a night carries on from its plan after one rather than dying with it.
TRIES = 3
#: How often a running night says it is alive, on its job's lock and on its own row, whatever stage it is in.
BEAT_SECONDS = 60
#: A night whose beat is older than this is no longer held by anybody (three beats missed).
BEAT_LOST_SECONDS = 3 * BEAT_SECONDS
#: How often, at most, the judge stage writes down what it has judged so far.
SAVE_EVERY = 5
#: The nights this process is running now, so a night it holds is never taken for one a dead process left.
_here: set = set()
_here_lock = threading.Lock()


def _progress(dream_id: str, **fields) -> None:
    """Merge into a night's progress (who holds it and how far it got), never replacing what is there."""
    db.run("UPDATE synapse.dream SET progress = progress || %s::jsonb WHERE id = %s", (Json(fields), dream_id))


class _Beat:
    """A night's heartbeat, on a thread of its own for the night's whole length: the job's lock (so no other
    worker takes a live night after ten minutes) and the night's own `progress.beat` (so a night picked up
    again can tell a holder that is gone from one that is busy). It stops when the process does."""

    def __init__(self, ds_id: str, dream_id: str):
        self.ds_id, self.dream_id = ds_id, dream_id
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="synapse-dream-beat", daemon=True)

    def beat(self) -> None:
        from . import worker

        worker.heartbeat(self.ds_id, "dream")
        db.run("UPDATE synapse.dream SET progress = progress || jsonb_build_object('beat', now()) "
               "WHERE id = %s AND status = 'running'", (self.dream_id,))

    def _loop(self) -> None:
        from django.db import connection

        try:
            while not self._stop.wait(BEAT_SECONDS):
                try:
                    self.beat()
                except Exception:  # noqa: BLE001 - the next beat tries again
                    log.debug("a night's heartbeat failed", exc_info=True)
        finally:
            connection.close()

    def __enter__(self):
        self.beat()
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join(timeout=5)
        return False


def _held_elsewhere(night: dict) -> bool:
    """Whether a night marked running is still being run by a live process: its beat is fresh, and its holder
    is not a process of this machine that is gone, nor this process's own earlier self."""
    import os
    import socket

    from . import worker

    with _here_lock:
        if night["id"] in _here:
            return True
    pr = night.get("progress") or {}
    fresh = db.value("SELECT (%s::timestamptz > now() - make_interval(secs => %s))",
                     (pr.get("beat") or "epoch", BEAT_LOST_SECONDS))
    if not fresh:
        return False
    holder = str(pr.get("holder") or "")
    if holder == worker._me:
        return False  # this process's own pid and host, and not in `_here`: a container restart reused the pid
    host, _, pid = holder.partition(":")
    if host == socket.gethostname():
        try:
            os.kill(int(pid.split(":")[0]), 0)
        except (ValueError, ProcessLookupError):
            return False
        except PermissionError:
            return True
    return True


def _cut_why(again: str) -> str:
    if again.startswith("given back"):
        return "Rouh restarted while it was running"
    return "it stopped saying it was alive, most likely because Rouh restarted under it"


def _plan_groups(ds_id: str, plan: dict) -> list[dict]:
    """The groups a night's gather made, read back from its plan with their items as they are now (an item
    deleted since is left out, and a group left with one item is no group)."""
    got = _items(ds_id, {i for g in plan.get("groups") or [] for i in g["ids"]})
    out = []
    for g in plan.get("groups") or []:
        members = [got[i] for i in g["ids"] if i in got]
        why = [w for i, w in zip(g["ids"], g["why"]) if i in got]
        if len(members) >= 2:
            out.append({"seed": g["seed"], "members": members, "why": why})
    return out


def _key(c: dict) -> tuple:
    """One change, as the same change a night already wrote down would be (so a resumed apply never writes
    it twice)."""
    p = c.get("payload") or {}
    return (c["kind"], str(c.get("old_item") or ""), c.get("old_claim"), str(c.get("new_item") or ""),
            c.get("new_claim"), str(p.get("link") or ""), str(p.get("thread") or ""))


def _written(dream_id: str) -> set:
    return {_key(r) for r in db.rows("SELECT kind, old_item, old_claim, new_item, new_claim, payload FROM "
                                     "synapse.dream_change WHERE dream_id = %s", (dream_id,))}


def _give_up(ds: dict, night: dict, cuts: list[dict]) -> dict:
    """A night Rouh stopped under every time it was tried: failed, with the real reason, and what it had found
    kept waiting for the owner (nothing of it applies), so its judging is not thrown away."""
    plan = night.get("plan") or {}
    written = _written(night["id"])
    kept = 0
    for ch in plan.get("kept") or []:
        if _key(ch) not in written:
            _insert(ds, night["id"], ch, "shown" if ch["kind"] == "contradiction" else "waiting")
            kept += 1
    last = cuts[-1] if cuts else {}
    why = (f"It was started {len(cuts)} times and stopped every time before it finished, the last time in its "
           f"{last.get('stage') or 'first'} stage because {last.get('why') or 'Rouh stopped'}.")
    if kept:
        why += f" The {_plural(kept, 'change')} it had found wait for you; none was applied."
    _progress(night["id"], cuts=cuts)
    _save(night["id"], status="failed", finished_at=_now(), stopped_why=why[:500], plan={},
          ms=int((_now() - night["started_at"]).total_seconds() * 1000), counts=_counts(night["id"]))
    if night.get("trace_id"):
        try:
            Trace(ds["id"], "dream", "", trace_id=night["trace_id"]).finish("failed", error=why[:300])
        except Exception:  # noqa: BLE001
            log.debug("could not close the trace of a night given up", exc_info=True)
    log.warning("the night of dreaming %s was given up: %s", night["id"], why)
    return db.row("SELECT * FROM synapse.dream WHERE id = %s", (night["id"],)) or {}


def run(ds: dict, *, by: str = "page", dream_id: str | None = None, hold: bool = False, again: str = "") -> dict:
    """One night, start to end. Returns its row. Never raises for a model's failure: the row says it.

    A night picked up again while it is marked running (Rouh restarted under it, or its job's lock went stale)
    carries on from its plan, the same night, unless a live process still holds it; after `TRIES` starts it
    is called failed with the reason. `again` is the job's last error, which says how it came back."""
    from . import worker

    if ds.get("frozen"):
        log.warning("refused to dream over the frozen dataset %s", ds["id"])
        return {}
    s = datasets.settings(ds, HOLD if hold else None)
    resumed = False
    if dream_id:
        night = db.row("SELECT * FROM synapse.dream WHERE dataset_id = %s AND id = %s", (ds["id"], dream_id))
        if night is None:
            return {}
        if night["status"] == "running":
            if _held_elsewhere(night):
                log.info("night %s of dreaming is still held by %s; left to it", night["number"],
                         (night.get("progress") or {}).get("holder"))
                return night
            pr = night.get("progress") or {}
            cuts = list(pr.get("cuts") or []) + [{"at": _now().isoformat(), "stage": night.get("stage") or "",
                                                  "why": _cut_why(again)}]
            if int(pr.get("tries") or 1) >= TRIES:
                return _give_up(ds, night, cuts)
            _progress(night["id"], tries=int(pr.get("tries") or 1) + 1, cuts=cuts)
            log.info("night %s of dreaming carries on from %s (%s)", night["number"], night.get("stage"), cuts[-1]["why"])
            resumed = True
        elif night["status"] != "queued":
            return night
        else:
            _save(night["id"], status="running", started_at=_now(), cap_usd=float(s.dream_cap_usd))
            _progress(night["id"], tries=1)
        night = db.row("SELECT * FROM synapse.dream WHERE id = %s", (night["id"],))
    else:
        busy = running(ds["id"])
        if busy:
            return busy
        night = _new_row(ds, by, s)
        _progress(night["id"], tries=1)
    with _here_lock:
        _here.add(night["id"])
    try:
        _progress(night["id"], holder=worker._me)
        with _Beat(ds["id"], night["id"]):
            return _night(ds, night, s, by=by, resumed=resumed)
    finally:
        with _here_lock:
            _here.discard(night["id"])


def _night(ds: dict, night: dict, s, *, by: str, resumed: bool) -> dict:
    me = datasets.me(ds)
    viewer = search.readers_for(me)
    plan = dict(night.get("plan") or {}) if resumed else {}
    if resumed and night.get("trace_id"):
        trace = Trace(ds["id"], "dream", f"Dream {night['number']}", by=by, trace_id=night["trace_id"])
    else:
        trace = Trace(ds["id"], "dream", f"Dream {night['number']}", by=by)
        _save(night["id"], trace_id=trace.id)
    began = night["started_at"].timestamp() if night.get("started_at") else time.time()
    _orb("tool_start", night, ds, "carrying on where it was cut off" if resumed else "gathering what changed")
    spent = {"usd": float(night.get("cost_usd") or 0) if resumed else 0.0,
             "calls": int((night.get("progress") or {}).get("calls") or 0) if resumed else 0}
    lock = threading.Lock()
    stopped = str(plan.get("stopped") or "")
    try:
        # --- 1. gather, or the groups the night already gathered
        if plan.get("groups") is not None:
            seeds = list(plan.get("seeds") or [])
            since = night.get("since")
            groups = _plan_groups(ds["id"], plan)
            scope_ids = sorted({m["id"] for g in groups for m in g["members"]} | set(seeds))
            sens = sensitivity_groups(ds, scope_ids)
        else:
            since = _since(ds["id"], night["number"])
            with trace.step("gather", "Gather: what changed since the last night, the oldest unread, and their neighbours") as st:
                sc = scope_of(ds, s, since)
                seeds = sc["changed"] + sc["backfill"]
                _save(night["id"], stage="gather", since=since)
                _progress(night["id"], stage="gather", seeds=len(seeds))
                groups = groups_of(ds, seeds, s, me)
                scope_ids = sorted({m["id"] for g in groups for m in g["members"]} | set(seeds))
                sens = sensitivity_groups(ds, scope_ids)
                scope = {"changed": len(sc["changed"]), "backfill": len(sc["backfill"]), "capped": sc["capped"],
                         "neighbours": len(set(scope_ids) - set(seeds)), "items": len(scope_ids), "groups": len(groups),
                         "since": since.isoformat() if since else None}
                st.data.update({**scope, "first_night": since is None, "example_groups": [
                    {"seed": g["members"][0]["title"], "with": [f"{m['title']} ({w})" for m, w in zip(g["members"][1:], g["why"][1:])]}
                    for g in groups[:12]],
                    "threads_with_mixed_sensitivity": [{"thread": g["thread"], "to": g["to"],
                                                        "items": [m["title"] for m in g["members"]]} for g in sens]})
                plan = {"seeds": seeds, "groups": [{"seed": g["seed"], "ids": [m["id"] for m in g["members"]],
                                                    "why": g["why"]} for g in groups],
                        "judged": [], "kept": [], "dropped": [], "dropped_n": 0, "failed": 0}
                _save(night["id"], scope=scope, plan=plan)
        # --- 2. judge: the groups not judged yet, each one's seed read and its finds kept as soon as it is
        judged_seeds: list = list(plan.get("judged") or [])
        changes: list[dict] = list(plan.get("kept") or [])
        dropped: list[dict] = list(plan.get("dropped") or [])
        dropped_n = int(plan.get("dropped_n") or 0)
        failed = int(plan.get("failed") or 0)
        cap = float(s.dream_cap_usd)
        if night.get("stage") in (None, "", "gather", "judge"):
            already = set(judged_seeds)
            with trace.step("judge", f"Judge: {s.dream_model} proposes for each group, code checks every quote") as st:
                todo = [g for g in groups if g["seed"] not in already]
                _orb("tool_update", night, ds, f"comparing {len(todo)} groups")
                _save(night["id"], stage="judge")
                _progress(night["id"], stage="judge", groups=len(groups), done=len(judged_seeds), found=len(changes))
                pool = concurrent.futures.ThreadPoolExecutor(max_workers=max(1, int(s.dream_concurrency)),
                                                             thread_name_prefix="synapse-dream")
                fresh: list = []   # seeds judged since the last save, their dreamed_at not written yet
                saved_at = time.time()

                def save_judged(force: bool = False):
                    nonlocal fresh, saved_at
                    if not fresh or (not force and time.time() - saved_at < SAVE_EVERY):
                        return
                    db.run("UPDATE synapse.item SET dreamed_at = now() WHERE dataset_id = %s AND id = ANY(%s::uuid[])",
                           (ds["id"], sorted(set(fresh))))
                    db.run("UPDATE synapse.dream SET plan = plan || %s::jsonb, cost_usd = %s WHERE id = %s",
                           (Json({"judged": judged_seeds, "kept": changes, "dropped": dropped[:60],
                                  "dropped_n": dropped_n, "failed": failed, "stopped": stopped}),
                            round(spent["usd"], 6), night["id"]))
                    fresh, saved_at = [], time.time()

                def took(g: dict, got: dict) -> None:
                    nonlocal failed, changes, dropped, dropped_n
                    failed += 0 if got["ok"] else 1
                    changes += got["kept"]
                    dropped += got["dropped"]
                    dropped_n += len(got["dropped"])
                    if got["ok"]:
                        # A group whose call failed is not read: the next night asks it again.
                        judged_seeds.append(g["seed"])
                        fresh.append(g["seed"])

                try:
                    if batched(s):
                        # Through OpenAI's Batch API at half the price (task 182, cut D); what it does not
                        # answer is asked at once below, and what the cap leaves is left for the next night.
                        todo, batch_stopped, st.data["batch"] = _judge_batch(ds, night, s, todo, plan, trace, lock,
                                                                             spent, cap, took, save_judged)
                        stopped = stopped or batch_stopped
                    pending = list(todo)
                    running_now: dict = {}
                    while pending or running_now:
                        while pending and len(running_now) < max(1, int(s.dream_concurrency)):
                            avg = spent["usd"] / spent["calls"] if spent["calls"] else 0.002
                            if spent["usd"] + avg * (len(running_now) + 1) > cap:
                                stopped = (f"The night's spend cap of ${cap:g} was reached after {len(judged_seeds) + len(running_now)} "
                                           f"of {len(groups)} groups, so it stopped there and kept what it had judged.")
                                pending = []
                                break
                            g = pending.pop(0)
                            running_now[pool.submit(_judge_in_thread, ds, g, s, trace, lock, spent)] = g
                        if not running_now:
                            break
                        finished, _ = concurrent.futures.wait(set(running_now), timeout=30,
                                                              return_when=concurrent.futures.FIRST_COMPLETED)
                        for f in finished:
                            g = running_now.pop(f)
                            took(g, f.result())
                        save_judged()
                        _progress(night["id"], stage="judge", groups=len(groups), done=len(judged_seeds),
                                  found=len(changes), calls=spent["calls"])
                        _save(night["id"], cost_usd=round(spent["usd"], 6))
                        if len(judged_seeds) % 10 == 0:
                            _orb("tool_update", night, ds, f"{len(judged_seeds)} of {len(groups)} groups compared")
                finally:
                    pool.shutdown(wait=True)
                    save_judged(force=True)
                st.data.update({"groups": len(groups), "judged": len(judged_seeds), "calls_failed": failed,
                                "proposed": len(changes) + dropped_n, "passed": len(changes), "dropped": dropped[:60],
                                "spent": round(spent["usd"], 6), "cap": cap, "stopped": stopped, "resumed": resumed})
            _save(night["id"], stage="learn", cost_usd=round(spent["usd"], 6))
            _progress(night["id"], stage="learn")
        changes = _dedupe(ds, changes, viewer)
        for g in sens:
            changes.append({"kind": "sensitivity_mismatch", "items": [m["id"] for m in g["members"]],
                            "old_item": g["raise"][0]["id"], "new_item": max(g["members"], key=lambda m: LEVEL[m["sensitivity"]])["id"],
                            "reason": f"The items of one thread are {', '.join(sorted({m['sensitivity'] for m in g['members']}, key=LEVEL.get))}; "
                                      f"the lower ones are raised to {g['to']}, never lowered.",
                            "evidence": [], "effect": {},
                            "payload": {"thread": g["thread"], "to": g["to"],
                                        "raise": [{"id": m["id"], "from": m["sensitivity"], "title": m["title"]} for m in g["raise"]],
                                        "levels": [{"id": m["id"], "level": m["sensitivity"], "title": m["title"]} for m in g["members"]]}})
        changes = _dedupe(ds, changes + duplicate_pairs(ds, scope_ids), viewer)
        written = _written(night["id"])
        # What this night wrote down before it was cut off is its own, not "settled before".
        changes = [c for c in changes if _key(c) in written or not _settled_before(ds, c)]
        # --- 3. usage feedback (D57) as a stage of the night
        with trace.step("learn", "Usage feedback: link strengths from what answers used (D57)") as st:
            got = learning.plan(ds, s)
            for m in got["moves"]:
                if m["moved"]:
                    changes.append({"kind": "link_strength", "items": [m["src"], m["dst"]], "old_item": m["src"],
                                    "new_item": m["dst"], "reason": f"{m['link']}: {m['why']}.", "evidence": [],
                                    "effect": {}, "payload": {"link": m["id"], "type": m["type"], "from": m["from"],
                                                              "to": m["to"], "link_words": m["link"]}})
            st.data.update({"questions": got["questions"], "moves": [m for m in got["moves"] if m["moved"]][:40]})
        # --- 4. the guard (D89)
        _save(night["id"], stage="guard")
        with trace.step("guard", f"Guard: at most {float(s.dream_guard_share):.0%} of an area's claims or of the night's scope") as st:
            guard = guard_check(ds, changes, scope_ids, s)
            st.data.update(guard)
        # --- 5. apply: the only stage that writes; a change this night already wrote down is not written again
        _save(night["id"], stage="apply")
        _progress(night["id"], stage="apply", changes=len(changes))
        _orb("tool_update", night, ds, f"applying {len(changes)} changes")
        with trace.step("apply", "Apply: the only stage that writes; what waits for the owner waits") as st:
            applied, waiting, shown, before = 0, 0, 0, 0
            for ch in changes:
                if _key(ch) in written:
                    before += 1
                    continue
                if ch["kind"] == "contradiction":
                    _insert(ds, night["id"], ch, "shown")
                    shown += 1
                    continue
                row = _insert(ds, night["id"], ch, "waiting")
                if not guard["tripped"] and (auto(s, ch["kind"]) or exact_duplicate(ch, s)):
                    if apply_change(ds, row).get("ok"):
                        applied += 1
                        continue
                waiting += 1
            if any(c["kind"] == "link_strength" for c in changes):
                # The moves are changes now, waiting or applied: the next night does not plan them again.
                learning.mark_learned(ds["id"])
            st.data.update({"applied": applied, "waiting": waiting, "shown": shown, "written_before_the_cut": before,
                            "rule": "superseded, closed asks and promises and link moves apply by themselves; merges, "
                                    "kind changes and sensitivity wait; contradictions are only shown (D91)"})
        # Read: every seed a judged group started from, and every seed that made no group of its own (it was
        # alone, or all in a group already taken). A night the cap stopped leaves the rest for the next. Written
        # again after apply, so an item a change touched is not counted as changed since it was read.
        judged = set(judged_seeds) | (set(seeds) - {g["seed"] for g in groups})
        db.run("UPDATE synapse.item SET dreamed_at = now() WHERE dataset_id = %s AND id = ANY(%s::uuid[])",
               (ds["id"], sorted(judged)))
        with trace.step("versions", "Old versions past the days they are kept, deleted (D27, 217-02)") as st:
            st.data.update(prune_versions(ds, s))
        if s.get("owner_profile", True):
            with trace.step("owner_profile", "The owner's profile brought up to date from their own words (217-02)") as st:
                from . import layers

                st.data.update(layers.queue_owner(ds))
        if s.get("read_pictures", True):
            with trace.step("pictures", "Pictures kept before Synapse could see, queued to be read (217-02)") as st:
                from . import vision

                st.data.update(vision.backfill(ds, most=int(s.get("picture_backfill", 500))))
        status = "stopped" if stopped else "done"
        _finish(ds, night, trace, began, spent, status=status, stopped=stopped, guard=guard, dropped=dropped)
    except Exception as exc:  # noqa: BLE001 - the row says what stopped it
        log.exception("the night of dreaming %s failed", night["id"])
        _save(night["id"], status="failed", finished_at=_now(), ms=int((time.time() - began) * 1000),
              cost_usd=round(spent["usd"], 6), stopped_why=f"It failed: {type(exc).__name__}: {exc}"[:500])
        trace.finish("failed", error=str(exc)[:300])
    finally:
        _orb("tool_end", night, ds)
    return db.row("SELECT * FROM synapse.dream WHERE id = %s", (night["id"],)) or {}


def _judge_in_thread(ds, group, s, trace, lock, spent) -> dict:
    from django.db import connection

    try:
        return judge(ds, group, s, trace, lock, spent)
    finally:
        connection.close()


#: How long a night waits for its batch before it asks what the batch has not answered at once, in seconds.
BATCH_WAIT = 6 * 3600


def batched(s) -> bool:
    """Whether a night's judging goes through OpenAI's Batch API at half the price: Tune's `dream_batch` (on),
    and Dreaming's model an OpenAI one with a key here (`openai_batch.usable`). Petar, 20 December 2026 (task
    182, step 182-34, cut D)."""
    from . import openai_batch

    return bool(s.get("dream_batch", True)) and openai_batch.usable(str(s.dream_model))


def batch_why(s) -> str:
    """Why a night is not batched, in a few words for the Dreams tab ("" when it is): the switch, the model or the
    key. Trial 2001: the switch was on and the tab said full price, with nothing to say why."""
    from . import ai

    if not s.get("dream_batch", True):
        return "off in Tune"
    if not ai.have_key():
        return "Rouh has no OpenAI key"
    m = str(s.dream_model or "")
    if not m:
        return "Dreaming has no model"
    if ai.backend_of(m) != "openai" or ai.is_claude(m) or m.startswith(("gemini-", "grok-")):
        return f"Dreaming's model, {m}, is not an OpenAI one"
    return ""


def _judge_batch(ds: dict, night: dict, s, todo: list[dict], plan: dict, trace, lock, spent: dict, cap: float,
                 took, save_judged) -> tuple[list[dict], str, dict]:
    """The night's groups asked in one batch (`openai_batch.ask_many`), each answer checked as `judge` checks
    one and handed to `took`. The batch's id is kept in the night's plan the moment it is sent, so a night
    picked up after a restart waits for the same batch rather than paying for it again.

    Returns `(the groups to ask at once, why the cap stopped the night or "", what the batch did)`: the groups
    the batch did not answer (a failed line, or a batch that failed, expired or took over `BATCH_WAIT`) are
    asked at once by the caller; the groups past the spend cap are left for the next night."""
    from .. import modelstandard
    from . import ai, feeds, openai_batch

    owner = datasets.owner_of(ds)
    model = str(s.dream_model)
    effort = modelstandard.effort(model)
    effort = "" if effort == "none" and ai.is_claude(model) else (effort or "")
    by_seed = {g["seed"]: g for g in todo}
    was = dict(plan.get("batch") or {})
    stopped = ""
    if was.get("id"):
        # Picked up again with a batch already out: the groups it holds that are not judged yet.
        take = [by_seed[x] for x in was.get("seeds") or [] if x in by_seed]
        if len(take) < len(todo):
            stopped = (f"The night's spend cap of ${cap:g} was reached after {len(take)} of {len(todo)} groups left, "
                       "so it stopped there and kept what it had judged.")
    else:
        # The cap, at the batch's price: the night's average so far, or about $0.002 a group at list price.
        each = (spent["usd"] / spent["calls"]) if spent["calls"] else 0.002 * openai_batch.DISCOUNT
        room = max(0.0, cap - spent["usd"])
        n = len(todo) if each <= 0 else min(len(todo), int(room / each))
        take = todo[:n]
        if n < len(todo):
            stopped = (f"The night's spend cap of ${cap:g} was reached after {n} of {len(todo)} groups, so it stopped "
                       "there and kept what it had judged.")
    if not take:
        return [], stopped, {"lines": 0}
    said = {"purpose": "synapse_dream", "subject": f"synapse/{trace.dataset_id}/{trace.id}",
            "user_id": str(owner.get("user_id") or ""), "org_id": str(owner.get("org_id") or ""),
            "source": feeds.of_purpose("dream") or ""}
    reqs = [openai_batch.Request(key=g["seed"], model=model, instructions=INSTRUCTIONS, text=_group_text(g),
                                 schema=SCHEMA, name="dream_proposals", effort=effort, max_tokens=3000, said=said)
            for g in take]

    def submitted(batch_id: str, began: float) -> None:
        db.run("UPDATE synapse.dream SET plan = plan || %s::jsonb WHERE id = %s",
               (Json({"batch": {"id": batch_id, "began": began, "seeds": [g["seed"] for g in take]}}), night["id"]))
        _progress(night["id"], stage="judge", batch=batch_id, batch_lines=len(take))
        _orb("tool_update", night, ds, f"{len(take)} groups sent to be compared in one batch")

    def beat(b: dict) -> None:
        counts = b.get("request_counts") or {}
        _progress(night["id"], stage="judge", batch_status=str(b.get("status") or ""),
                  batch_done=int(counts.get("completed") or 0) + int(counts.get("failed") or 0))

    try:
        answers, batch_id, ended = openai_batch.ask_many(
            reqs, org=str(owner.get("org_id") or ds.get("org_id") or ""), purpose="synapse_dream",
            batch_id=str(was.get("id") or ""), began=was.get("began"), on_submitted=submitted, beat=beat,
            give_up_after=BATCH_WAIT)
    except Exception as exc:  # noqa: BLE001 - asked at once instead, as before
        log.warning("night %s: its batch could not go out (%s); its groups are asked at once", night["number"], exc)
        return take, stopped, {"lines": len(take), "ended": f"not sent: {type(exc).__name__}: {str(exc)[:200]}"}
    shared = _Shared(trace, lock, spent)
    left = []
    for g in take:
        a = answers.get(g["seed"])
        if a is None or not a.get("ok"):
            left.append(g)
            continue
        u = a.get("usage") or {}
        cost = float(a.get("cost") or 0.0)
        shared.call(kind="generate", purpose="dream", backend="openai_batch", model=model, version=a.get("served") or model,
                    ms=0, tokens_in=u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0),
                    tokens_out=u.get("output_tokens", 0), cost=cost, items=[m["id"] for m in g["members"]])
        took(g, _checked(a.get("parsed") or {}, g["members"], True, "", cost))
    save_judged(True)
    db.run("UPDATE synapse.dream SET plan = plan - 'batch' WHERE id = %s", (night["id"],))
    if left:
        log.info("night %s: the batch %s %s and left %d of %d groups, asked at once", night["number"], batch_id,
                 ended, len(left), len(take))
    return left, stopped, {"id": batch_id, "lines": len(take), "answered": len(take) - len(left), "ended": ended,
                           "spent": round(sum(float((answers.get(g["seed"]) or {}).get("cost") or 0) for g in take), 6)}


# --- the night's end ----------------------------------------------------------------------------

def _finish(ds, night, trace, began, spent, *, status, stopped, guard, dropped) -> None:
    ms = int((time.time() - began) * 1000)
    row = db.row("SELECT * FROM synapse.dream WHERE id = %s", (night["id"],))
    pr = row.get("progress") or {}
    row.update({"counts": _counts(night["id"]), "ms": ms, "cost_usd": round(spent["usd"], 6), "status": status})
    _save(night["id"], status=status, stage="done", finished_at=_now(), ms=ms, cost_usd=round(spent["usd"], 6),
          counts=row["counts"], health=health(ds), guard=guard, stopped_why=stopped,
          progress={"stage": "done", **{k: pr[k] for k in ("tries", "cuts") if k in pr}}, plan={},
          summary=summary_text(row), diary=diary(ds, row, dropped, guard, stopped))
    trace.finish("done", night=night["number"], changes=sum(_n(row["counts"], k) for k in row["counts"]),
                 cost=round(spent["usd"], 6), guard=guard.get("tripped"), stopped=bool(stopped))


# --- the page's list of nights ------------------------------------------------------------------

def listing(ds: dict, viewer: list[str], s=None) -> dict:
    """The strip of nights, newest first, with what waits on each for the viewer, and the health chart."""
    s = s or datasets.settings(ds)
    running(ds["id"])
    nights = db.rows("SELECT * FROM synapse.dream WHERE dataset_id = %s ORDER BY number DESC LIMIT 60", (ds["id"],))
    waits = {r["dream_id"]: int(r["n"]) for r in db.rows(
        f"SELECT c.dream_id, count(*) AS n FROM synapse.dream_change c WHERE c.dataset_id = %s AND c.state = 'waiting' "
        f"AND {_visible(viewer)} GROUP BY 1", (ds["id"], viewer))}
    seen = {}
    for r in db.rows(f"SELECT c.dream_id, c.kind, c.state, count(*) AS n FROM synapse.dream_change c WHERE c.dataset_id = %s "
                     f"AND {_visible(viewer)} GROUP BY 1, 2, 3", (ds["id"], viewer)):
        seen.setdefault(r["dream_id"], {}).setdefault(r["kind"], {})[r["state"]] = int(r["n"])
    out = []
    for n in nights:
        b = _night_brief(n)
        if n["status"] in ("done", "stopped"):
            b["summary"] = summary_text(n)
        b["counts"] = seen.get(n["id"], {})
        b["waiting"] = waits.get(n["id"], 0)
        out.append(b)
    return {"nights": out, "waiting": sum(waits.values()), "health_now": health(ds),
            "settings": {**{k: s.get(k) for k in ("dream_cap_usd", "dream_guard_share", "dream_backfill_items",
                                                  *sorted(set(AUTO_SETTING.values())))},
                         # The Models page's, now (`numbers.MODEL_USES`).
                         "dream_model": s.dream_model,
                         # Whether the nights go through OpenAI's Batch API at half the price (`batched`).
                         "dream_batch": batched(s), "dream_batch_why": batch_why(s)},
            "kinds": [{"kind": k, "words": KIND_WORDS[k]} for k in KINDS]}


# --- the schedule: a row of Rouh's own server work at 01:00 ----------------------------------------------

JOB = "synapse_dream"
WHAT = "Compare what changed in Synapse with what came before, and mark what is replaced or closed"
#: Its line on the Reminders page and in the morning brief (`reminders.title_of`).
TITLE = "Synapse nightly dreaming"
#: 01:00, as Clockwork runs it: before the 02:00 feature run and the 03:00 refactoring run, which deploy and
#: restart Rouh. A night that is cut off by one carries on after it (`run`).
AT = "01:00"


def ensure(who, *, on: bool = False):
    """The person's row for the nightly dream on Synapse Master, made once (daily at 01:00 on their clock, before
    the 02:00 feature run and the 03:00 refactoring run). It was made paused until the evaluation gate turned it on
    (D86); it has been on, nightly at 01:00, since 17 October 2026. A row the owner paused, resumed or moved stays as
    they left it."""
    from .. import clock, reminders
    from . import master

    if not db.ready() or not ready() or not master.of(str(who.org_id), str(who.user_id)):
        return None
    got = reminders.server_row(who, JOB)
    if got is not None:
        return got
    with clock.person(who):
        first = reminders.moment_of(AT)
    row = reminders.add_server(who, job=JOB, title=TITLE, what=WHAT, first=first, repeat="daily")
    if not on:
        reminders.change(who, row.id, state="paused")
    log.info("the nightly dream is scheduled for %s/%s at %s on their clock (reminder %s, %s)", who.org_id,
             who.user_id, AT, row.id, "on" if on else "paused")
    return reminders.server_row(who, JOB)


def schedule(who) -> dict | None:
    from .. import clock, reminders

    row = reminders.server_row(who, JOB)
    if row is None:
        return None
    with clock.person(who):
        v = reminders.view(row)
    return {"id": row.id, "state": v["state"], "when": v["when"], "repeats": v["repeats"],
            "last_said": v["last_said"], "last_day": v["last_day"], "last_time": v["last_time"]}


def start_scheduled(who) -> str:
    """At 01:00 (Clockwork): tonight's dream on the person's Synapse Master, queued on the backfill lane."""
    from . import master

    ds = master.of(str(who.org_id), str(who.user_id))
    if ds is None:
        return "not started: there is no Synapse Master"
    got = queue(ds, by="schedule")
    if not got.get("ok"):
        return f"not started: {got['why']}"
    return f"started night {got['number']}; it is on the Synapse lab's Dreams page"


# --- the tool: synapse_dream ---------------------------------------------------------------------------

def tool(ds: dict, args: dict, *, by: str = "chat") -> str:
    """`synapse_dream`: run a night now, or read the latest or a given night, or what waits."""
    me = datasets.me(ds)
    viewer = search.readers_for(me)
    action = str(args.get("action") or "read")
    if action == "run":
        got = queue(ds, by=by)
        if not got.get("ok"):
            return got["why"] + " Read it with action read when it is done."
        return (f"Night {got['number']} of {ds['name']} is queued on the backfill lane and starts in a moment. It "
                "applies replaced claims, closed asks and link moves by itself and keeps merges, kind changes and "
                "sensitivity waiting; read it with action read, night latest, when it is done. Every step is in "
                "the lab's Dreams page.")
    if action == "waiting":
        rows = waiting(ds, viewer)["changes"]
        if not rows:
            return "Nothing waits for the person from any night."
        return f"{len(rows)} changes wait for the person:\n" + "\n".join(_change_line(v) for v in rows[:40])
    which = str(args.get("night") or "latest").strip().lower()
    if which in ("latest", "last", ""):
        number = db.value("SELECT max(number) FROM synapse.dream WHERE dataset_id = %s", (ds["id"],))
    else:
        number = which.lstrip("#")
    if not number:
        return f"{ds['name']} has never been dreamed over. Action run starts a night now."
    got = night(ds, number, viewer)
    if got is None:
        return f"There is no night {number}."
    lines = [f"Night {got['number']} of {ds['name']}, {got['status']}, started {_day(got['started_at'])} "
             f"(by {got['by']}), cost ${float(got['cost_usd'] or 0):.4f}, took {_took(got['ms'] or 0)}.",
             got.get("summary") or ""]
    if got["status"] in ("running", "queued"):
        pr = got.get("progress") or {}
        lines.append(f"Still {got['status']}: {pr.get('stage', '')} {pr.get('done', '')} of {pr.get('groups', '')}.")
    for d in got.get("diary") or []:
        lines.append("- " + d["text"])
    if got.get("stopped_why"):
        lines.append("Stopped: " + got["stopped_why"])
    for v in got["changes"][:30]:
        lines.append(_change_line(v))
    if len(got["changes"]) > 30:
        lines.append(f"... and {len(got['changes']) - 30} more on the Dreams page.")
    return "\n".join(l for l in lines if l)
