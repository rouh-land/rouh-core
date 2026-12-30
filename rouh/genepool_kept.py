"""What the Gene Pool's pages need of two big things, kept small: where each gene to be shared stands
(`review_counts`), and the Pool's catalogue without the words only one gene's own page shows (`shelf`).

Petar, 30 December 2026, of the Gene Pool page, which took 150 seconds: to say three numbers it wrote
again, one question at a time, everything 663 genes and their sub-genes would send, in 23,279 queries,
and it sent the browser the whole catalogue, 20 MB, to count it.

**Where a gene stands** needs the hash of what it would send (`body_sha`) and whether a check blocks
it. Both change only when the gene's own row, its parent's contract, the names taken out of its words
or the code that writes them does. So the two are kept for each node beside a stamp of exactly those
things, made by the database in one query, and only the nodes whose stamp moved are worked out again,
all of them in two queries. What the log holds of it (approved, sent, its status) is read every time,
never kept. When too much moved to work out while somebody waits (`PATIENCE`: the first time, new
code, a new person), the answer is what was counted last and the rest is done
behind it; the Pool's beat does the same (`warm`), so a page seldom meets that.

**The shelf** is made when the catalogue is fetched, and again by whoever finds it older than the
catalogue. One gene's own page reads its family whole from the catalogue itself (`family_whole`).

Both are kept in `app_state`, by organisation, because Rouh starts again many times a day.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from functools import lru_cache
from pathlib import Path

from .genepool_bodies import BRIEF_REVISIONS, _people_re, body, body_sha, identity, owner_names, people
from .genepool_checks import checks
from .genepool_wire import _m, _now

log = logging.getLogger("rouh.genepool")

#: How long somebody waits for genes to be worked out, in seconds, before the rest is done behind them.
PATIENCE = 0.15
#: How many nodes are worked out at a time.
BATCH = 50
#: A node written to within this many seconds is worked out and not kept: a version landing on it
#: writes the node first and the version's line just after (`genelog._land`).
SETTLES = 3.0
#: The code that decides what a gene sends and what the checks find in it.
_RULES = ("genepool_bodies.py", "genepool_checks.py", "genepool_wire.py")

_LOCK = threading.Lock()
_COUNTING: set = set()


@lru_cache(maxsize=1)
def _code() -> str:
    here = Path(__file__).resolve().parent
    return hashlib.sha256(b"".join((here / f).read_bytes() for f in _RULES)).hexdigest()


def _read(key: str) -> dict:
    from .models.memory import AppState

    raw = AppState.objects.filter(key=key).values_list("value", flat=True).first()
    try:
        got = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


def _write(key: str, value: dict) -> None:
    from .models.memory import AppState

    AppState.objects.bulk_create([AppState(key=key, value=json.dumps(value, ensure_ascii=False, separators=(",", ":")))],
                                 update_conflicts=True, unique_fields=["key"], update_fields=["value"])


# --- where each gene to be shared stands -----------------------------------------------------------

#: Every node of the families chosen for the Pool: what the log holds of it, and a stamp of the
#: columns its body and its checks are written from.
_NODES = """
SELECT n.id, n.root_id, n.parent_id, n.status, n.pool_node <> '', n.synced_sha, n.approved_sha, n.updated_at,
       n.key, n.manifest,
       md5(ROW(n.key, n.name, n.sentence, n.contract, n.uses, n.revisions, n.pool_edit, n.pool_origin, n.origin,
               n.relation)::text)
FROM gene_log n JOIN gene_log r ON r.id = n.root_id
WHERE n.org_id = %s AND r.org_id = %s AND r.parent_id IS NULL AND r.share = 'selected'
"""

#: The newest versions of each of some nodes, newest first.
_REVISIONS = """
SELECT gene_id, detail FROM (
  SELECT gene_id, detail, row_number() OVER (PARTITION BY gene_id ORDER BY at DESC, id DESC) AS nth
  FROM gene_log_events WHERE org_id = %s AND root_id = ANY(%s) AND gene_id = ANY(%s) AND kind = 'revision') x
WHERE nth <= %s ORDER BY gene_id, nth
"""


class _Named:
    """As much of a gene as `identity` asks for."""

    __slots__ = ("key", "manifest")

    def __init__(self, key, manifest):
        self.key, self.manifest = key, manifest


def _rows(sql: str, args: list) -> list:
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


class _Standing:
    """The nodes to be shared, what is kept of each, and which must be worked out again."""

    def __init__(self, org: str, mine: list[str]):
        self.org, self.mine = org, mine
        names = people(org)
        self.names_re = _people_re(names)
        self.key = _standing_key(org, mine)
        self.rules = _hash([_code(), names, mine])
        kept = _read(self.key)
        self.kept = kept.get("nodes") or {} if kept.get("rules") == self.rules else {}
        self.nodes = _rows(_NODES, [org, org])
        own = {r[0]: r[10] for r in self.nodes}
        in_family = {(r[1], r[0]) for r in self.nodes}
        self.stamps, self.parents = {}, {}
        for r in self.nodes:
            parent = r[2] if (r[1], r[2]) in in_family else None
            self.parents[r[0]] = parent
            self.stamps[r[0]] = f"{r[10]}.{own[parent]}" if parent is not None else f"{r[10]}.{identity(_Named(r[8], r[9]))}"
        self.known = {i: k[1:] for i, st in self.stamps.items()
                      if (k := self.kept.get(str(i))) is not None and k[0] == st}
        self.lack = [r for r in self.nodes if r[0] not in self.known]

    def work_out(self, until: float | None = None) -> bool:
        """The nodes lacking, a batch at a time, until the clock says `until`. Whether none is left."""
        if not self.lack:
            if len(self.kept) != len(self.nodes):
                self._keep(set())
            return True
        fresh, todo = set(), self.lack
        while todo and (until is None or time.monotonic() < until):
            batch, todo = todo[:BATCH], todo[BATCH:]
            ids = [r[0] for r in batch]
            above = {p for i in ids if (p := self.parents[i]) is not None}
            by_id = _m().GeneLogGene.objects.in_bulk([*ids, *above])
            revs: dict = {}
            for gene, detail in _rows(_REVISIONS, [self.org, sorted({r[1] for r in batch}), ids, BRIEF_REVISIONS]):
                revs.setdefault(gene, []).append(detail)
            for r in batch:
                n = by_id.get(r[0])
                if n is None:
                    continue
                parent = by_id.get(self.parents[n.id])
                b = body(n, None, [parent] if parent is not None else [], self.names_re,
                         revs=revs.get(n.id, []), mine=self.mine)
                found = checks(b, n, parent, self.names_re)
                self.known[n.id] = [body_sha(b), int(any(f["level"] == "block" for f in found))]
                if _now() - r[7] < SETTLES:
                    fresh.add(n.id)
        self.lack = todo
        self._keep(fresh)
        return not todo

    def _keep(self, fresh: set) -> None:
        _write(self.key, {"rules": self.rules, "nodes": {str(i): [self.stamps[i], *k] for i, k in self.known.items()
                                                         if i not in fresh}})

    def counts(self, joined: bool) -> dict:
        """How many families wait for a look, are approved and are in the Pool (`family_state`)."""
        from .genepool_review import family_state, state_of

        families: dict = {}
        for i, root, _, status, in_pool, synced, approved, *_rest in self.nodes:
            got = self.known.get(i)
            if got is not None:
                families.setdefault(root, []).append(
                    {"state": state_of(status, bool(got[1]), got[0], in_pool, synced, approved)})
        out = {"review": 0, "approved": 0, "sent": 0}
        # bounded: the ids of the families chosen for the Pool, a few hundred
        roots = _m().GeneLogGene.objects.filter(org_id=self.org, parent_id__isnull=True, share="selected").only("id", "share")
        for root in roots:
            state, _ = family_state(root, families.get(root.id, []), joined)
            out["review" if state == "changed" else "sent" if state == "sent" else "approved"] += 1
        return out


def _hash(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()


def _standing_key(org: str, mine: list[str]) -> str:
    return f"genepool.standing.{org}.{_hash(mine)[:12]}"


def review_counts(org: str, joined: bool) -> dict:
    """The chosen families by where they stand. While too many genes changed to say it at once they are
    counted behind this, and it is what was counted last, with `again`; with nothing counted before,
    the numbers are None."""
    mine = owner_names()
    key = _standing_key(org, mine)
    with _LOCK:
        busy = key in _COUNTING
    if not busy:
        st = _Standing(org, mine)
        if st.work_out(time.monotonic() + PATIENCE):
            return {**_said(st, joined), "again": False}
        with _LOCK:
            busy = key in _COUNTING
            _COUNTING.add(key)
        if not busy:
            threading.Thread(target=_behind, args=(org, mine, key, joined), name="genepool-counting", daemon=True).start()
    last = _read(key + ".said")
    return {**{k: last.get(k) for k in ("review", "approved", "sent")}, "again": True}


def _said(st: _Standing, joined: bool) -> dict:
    """The counts, kept as the last ones counted when they moved."""
    now = st.counts(joined)
    if _read(st.key + ".said") != now:
        _write(st.key + ".said", now)
    return now


def _behind(org: str, mine: list[str], key: str, joined: bool) -> None:
    from django.db import connections

    try:
        st = _Standing(org, mine)
        st.work_out()
        _said(st, joined)
    except Exception:  # noqa: BLE001 - the next reading tries again
        log.exception("the genes to be shared could not be counted")
    finally:
        with _LOCK:
            _COUNTING.discard(key)
        connections.close_all()


def warm(org: str) -> None:
    """On the Pool's beat: everything the pages would otherwise work out while somebody waits."""
    from .genepool_wire import lean_membership

    try:
        mem = lean_membership(org)
        joined = mem is not None and mem.status == "member"
        if joined:
            shelf(mem)
        st = _Standing(org, owner_names())
        st.work_out()
        _said(st, joined)
    except Exception:  # noqa: BLE001 - the pages work it out themselves
        log.exception("the Gene Pool's pages could not be got ready")


# --- the Pool's catalogue, in short ----------------------------------------------------------------

#: The shape of the shelf: a new number when it changes, so an old one is made again.
SHELF = 1
#: What of each node is kept: what the lists show and what is compared with this Rouh's genes. Its
#: contract is kept as the two hashes it is compared by, its brief not at all.
_NODE = ("id", "relation", "name", "sentence", "giver", "mine", "identity", "updated_at", "revisions")

#: Each organisation's shelf as this process last read it: (its stamp, itself).
_SHELVES: dict = {}


def _shelf_key(org: str) -> str:
    return f"genepool.shelf.{org}"


def _stamp(mem) -> list:
    return [SHELF, mem.catalogue_at, mem.joined_at, mem.rouh_id]


def _in_short(catalogue: dict) -> dict:
    from . import genelog
    from .genepool_matching import _contract_key

    families = []
    for f in catalogue.get("families") or []:
        nodes = [{**{k: nd[k] for k in _NODE if nd.get(k)}, "id": nd.get("id"),
                  "_key": _contract_key(nd.get("contract")), "_sha": genelog.contract_sha(nd.get("contract") or {})}
                 for nd in f.get("nodes") or []]
        first = ((f.get("nodes") or [{}])[0].get("signals")) or {}
        families.append({"id": f.get("id"), "name": f.get("name"), "identity": f.get("identity") or "", "nodes": nodes,
                         "signals": {k: first.get(k) for k in ("score", "installs", "thanks")}})
    return {"families": families, "at_least": catalogue.get("at_least")}


def put_shelf(mem, catalogue: dict) -> dict:
    """The catalogue in short, kept as the one `mem` has now."""
    org, stamp = str(mem.org_id), _stamp(mem)
    value = _in_short(catalogue)
    _SHELVES[org] = (stamp, value)
    try:
        _write(_shelf_key(org), {"stamp": stamp, **value})
    except Exception:  # noqa: BLE001 - made again by the next process that asks
        log.exception("the Gene Pool's catalogue in short could not be kept")
    return value


def shelf(mem) -> dict:
    """The catalogue in short; shared between readings, so never changed in place."""
    org, stamp = str(mem.org_id), _stamp(mem)
    got = _SHELVES.get(org)
    if got is not None and got[0] == stamp:
        return got[1]
    kept = _read(_shelf_key(org))
    if kept.get("stamp") == stamp:
        _SHELVES[org] = (stamp, kept)
        return kept
    # The only reading of the whole catalogue here: the first after an update of Rouh changed the shelf.
    return put_shelf(mem, _m().PoolMembership.objects.filter(id=mem.id).values_list("catalogue", flat=True).first() or {})


def family_whole(mem, family_id: str) -> dict | None:
    """One gene's family with every word the Pool has of it, taken out of the catalogue by the database."""
    at = next((i for i, f in enumerate(shelf(mem)["families"]) if f["id"] == family_id), None)
    if at is None:
        return None
    rows = _rows("SELECT (catalogue->'families'->%s::int)::text FROM pool_membership WHERE id = %s", [at, mem.id])
    f = json.loads(rows[0][0]) if rows and rows[0][0] else None
    return f if isinstance(f, dict) and f.get("id") == family_id else None
