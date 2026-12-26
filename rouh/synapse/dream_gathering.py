"""What a night of dreaming reads: the items in its scope, and each one's neighbours as a group (D87).

The first stage of a night, in code and with no model: where tonight's "changed" starts (`_since`), the items
changed since then and the oldest no night has read (`scope_of`), what each is worth comparing with
(`neighbours`), and the groups the judge is asked about (`groups_of`), which a night picked up again reads back
from its plan (`_plan_groups`). Everything here only reads. A night's stages (`dream_stages.py`) ask it, and
`dreaming.py` has every name of it too, for whoever asks there.
"""
from __future__ import annotations

import logging

from . import db, search
from .dream_rules import ELIGIBLE, NOT_DREAMED, _items, _ts, _when, keep_apart

#: Dreaming's one log, whichever of its modules writes to it.
log = logging.getLogger("rouh.synapse.dreaming")


# --- the scope: what changed, and what no night has read -------------------------------------------------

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


# --- the neighbours of one item --------------------------------------------------------------------------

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


# --- the groups a night judges ---------------------------------------------------------------------------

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
