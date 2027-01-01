"""Import from Notion (/notion): one private place to upload an export, see what arrived, and sort it.

‹owner›, 1 January 2027: "Previously, my entire life was in Notion", and "Set up the import. I'm going to do the export
and upload it." This is the first step and only that: the file is kept, gone through and sorted into four groups for
its owner to correct. Nothing goes into contacts, tasks, goals or apps, and nothing into Rouh's memory (`rouh/synapse/`),
its search, a chat, a job or a model: what should, is decided later, a group at a time.

**How it goes.** `begin` a file, `put` its parts (any order, again after a break), `finish`: a thread then goes through
it (`_work`) and the upload is ready. A restart of Rouh takes over where the work was begun, from the start of it.

**What is private, and how.** Every row is its owner's (`org_id`, `user_id`) and is only ever asked for with both. The
file and everything out of it are sealed from the first byte that arrives (`rouh/notion_store.py`). Nothing of a title
is in a log, an address or the database in plain: the database has sealed names, kinds and counts.

**What is locked.** What reads like therapy, health, the intimate or a password (`rouh/notion_sorting.py`), and anything
the person adds. Each thing has a key of its own. An open thing's key is kept under the upload's key, which this Rouh
can use. A locked one's is sealed to the dream journal's public half (`dream_stories.seal`), so only the device where
the journal's lock is opened can use it (`rouh/dream_journal.py`). The file as it came holds the locked pages too, so
its key is sealed the same way as soon as it has been gone through. Taking a page out of the lock is its owner's device
handing its key back (`free`).

**The limits**, which the page says in plain words: this Rouh reads everything once, while it goes through the file,
and the lock is on from then. An open page may still mention a locked one. Somebody who took over this whole machine
could read the open pages, and with a short PIN the locked ones. And a lock that is erased in the dream journal takes
the locked pages here with it: the export is then uploaded again."""
from __future__ import annotations

import errno
import http.client
import json
import logging
import re
import secrets
import shutil
import threading
import time
from types import SimpleNamespace

from . import notion_reading as reading
from . import notion_sorting as sorting
from . import notion_store as store
from .dream_journal import Clash, Gone, Locked, Wrong  # noqa: F401 - what the web layer answers with

log = logging.getLogger("rouh.notion")

#: The biggest export taken, and the room that must be left on the disk beside it.
MOST = 60 * 1024 ** 3
SPARE = 3 * 1024 ** 3
#: How many things a list has before Show more, and how many keys are handed over at once.
PAGE, KEYS = 40, 400
#: Seconds without a word from whoever goes through a file before another takes over.
STALE = 40
PAGE_KINDS = ("page", "row", "database")
ZIP = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")


# ---- whose ----

def _imports(who):
    from .models import NotionImport

    return NotionImport.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id))


def _mine(who, uid):
    imp = _imports(who).filter(uid=str(uid or "")).first()
    if imp is None:
        raise Gone("This upload is not here any more.")
    return imp


def _ready(who, uid):
    imp = _mine(who, uid)
    if imp.state != "ready":
        raise Clash("This upload is not open yet.")
    return imp


def _lock_of(who) -> str:
    """The public half of this person's lock, or "" when they have none."""
    from .models import DreamJournal

    return DreamJournal.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id)).values_list("public_key", flat=True).first() or ""


def _name(imp) -> str:
    try:
        return store.unshut(store.Store(imp.uid).key(), f"{imp.uid} name", store.unb64(imp.name)).decode()
    except Exception:  # noqa: BLE001 - a Rouh brought back from a copy has no folder for it
        return "An upload whose files are gone"


# ---- uploading ----

def begin(who, name, size) -> dict:
    """A file is about to come. The same file, by name and size, goes on where it was left."""
    from .models import NotionImport

    name = re.sub(r"[\x00-\x1f]", " ", str(name or "")).strip()[:200] or "export.zip"
    if not isinstance(size, int) or size < 22:
        raise ValueError("This file is empty.")
    if size > MOST:
        raise ValueError("This file is bigger than 60 GB, which is more than this page takes.")
    for imp in _imports(who).filter(size=size)[:50]:
        if _name(imp) == name and imp.state != "failed":
            if imp.state != "uploading":
                raise Clash("This file is here already.")
            return {"uid": imp.uid, "part": store.PART, "have": store.Store(imp.uid).have()}
    _room(size)
    return {"uid": _new(who, name, size).uid, "part": store.PART, "have": []}


def begin_link(who, url) -> dict:
    """The download link in Notion's email: Rouh fetches the file itself, and from there it is as if it was uploaded."""
    from . import notion_link

    url = notion_link.check(url)
    for imp in _imports(who).filter(state="fetching")[:50]:
        if store.Store(imp.uid).link()[0] == url:
            return said(imp)
    _room(0)
    imp = _new(who, "Export from Notion", 0, link=url)
    look(imp)
    return said(imp)


def _disk_free(path: str) -> int:
    """What the disk still takes. Rouh's own check of this (`selfcheck/own_notion.py`) says it instead, because the
    disk it runs on is smaller than `SPARE`."""
    return shutil.disk_usage(path).free


def _room(size: int) -> None:
    """Whether the disk takes the file and everything out of it, which is often a little bigger."""
    import os

    os.makedirs(store.root(), mode=0o700, exist_ok=True)
    need, free = int(size * 2.2) + SPARE, _disk_free(store.root())
    if free < need:
        raise ValueError(f"This Rouh's disk has {free // 1024 ** 3} GB free, and this file needs {need // 1024 ** 3 + 1} GB.")


def _sealed_name(kept, name: str) -> str:
    return store.b64(store.shut(kept.key(), f"{kept.uid} name", name.encode()))


def _new(who, name: str, size: int, *, link: str = ""):
    from .models import NotionImport

    uid = "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(20))
    kept = store.Store(uid)
    kept.make()
    if link:
        kept.keep_link(link)
    return NotionImport.objects.create(
        org_id=str(who.org_id), user_id=str(who.user_id), uid=uid, size=size, parts=-(-size // store.PART),
        state="fetching" if link else "uploading", name=_sealed_name(kept, name), made_at=time.time())


def put(who, uid, n: int, body: bytes) -> dict:
    """One part. Sending it again is the same as sending it once."""
    imp = _mine(who, uid)
    if imp.state != "uploading":
        raise Clash("This upload is complete already.")
    if not 0 <= n < imp.parts or len(body) != min(store.PART, imp.size - n * store.PART):
        raise ValueError("A piece of the file did not arrive whole.")
    if n == 0 and body[:4] not in ZIP:
        delete(who, uid)
        raise ValueError("This is not a zip file. Notion gives its export as one zip: upload that, without opening it first.")
    store.Store(imp.uid).put_part(n, body)
    return {"ok": True}


def finish(who, uid) -> dict:
    """Every part is here: go through it, or wait for a lock to put the intimate pages behind."""
    imp = _mine(who, uid)
    if imp.state in ("uploading", "waiting"):
        gone = sorted(set(range(imp.parts)) - set(store.Store(imp.uid).have()))
        if gone:
            return {**said(imp), "missing": gone[:1000]}
        lock = _lock_of(who)
        _imports(who).filter(pk=imp.pk, state=imp.state).update(state="opening" if lock else "waiting", public_key=lock)
        imp.refresh_from_db()
        look(imp)
    return said(imp)


def delete(who, uid) -> dict:
    """All of it, for good: the keys, the file, what came out of it and its rows."""
    imp = _mine(who, uid)
    kept = store.Store(imp.uid)
    kept.delete()
    imp.items.all()._raw_delete("default")   # nothing else points at them, and there may be many
    imp.delete()
    kept.delete()   # what a thread still at work put back meanwhile
    return {"ok": True}


# ---- what the page is told ----

def state(who) -> dict:
    """The uploads, newest first, and whether there is a lock. Somebody looking is also what wakes a file whose reader
    went away with a restart."""
    lock = _lock_of(who)
    imports = list(_imports(who).order_by("-id")[:30])
    for imp in imports:
        look(imp)
    return {"lock": bool(lock), "imports": [said(i, lock) for i in imports]}


def said(imp, lock: str = "") -> dict:
    out = {"uid": imp.uid, "name": _name(imp), "size": imp.size, "state": imp.state, "error": imp.error, "done": imp.done,
           "total": imp.total, "parts": imp.parts, "made_at": imp.made_at}
    if imp.state in ("uploading", "fetching"):
        out["have"] = len(store.Store(imp.uid).have())
    if imp.state == "ready":
        store.Store(imp.uid).turn()   # left undone by a restart in between
        out.update(_sums(imp), counts=imp.counts, lock_gone=bool(lock) and lock != imp.public_key)
    return out


def _sums(imp) -> dict:
    """How many pages are in each group, and behind the lock; and the files."""
    from django.db.models import Count, Q

    pages = Q(kind__in=PAGE_KINDS)
    groups = {g: 0 for g in sorting.GROUPS}
    for row in imp.items.filter(pages, apart=False).values("grp").annotate(c=Count("id")):
        groups[row["grp"]] = row["c"]
    more = imp.items.aggregate(
        locked=Count("id", filter=pages & Q(apart=True)), locked_files=Count("id", filter=Q(apart=True, kind__in=("image", "file"))),
        pages=Count("id", filter=pages), databases=Count("id", filter=Q(kind="database")),
        images=Count("id", filter=Q(kind="image")), files=Count("id", filter=Q(kind="file")),
        moved=Count("id", filter=Q(moved=True, apart=False)))
    return {"groups": groups, **more}


def _about(imp, item, key: bytes) -> dict:
    return json.loads(store.unshut(key, f"{imp.uid}:{item.n}", store.unb64(item.about)))


def _open_key(imp, item, upload_key: bytes) -> bytes:
    return store.unshut(upload_key, f"{imp.uid}:{item.n} key", store.unb64(item.key))


def items(who, uid, under=-1, grp: str = "", after=-1) -> dict:
    """Open things, a page of them: what is inside one (`under`, or -1 for the top), or the first of each `grp`."""
    from django.db.models import Exists, OuterRef, Q

    imp = _ready(who, uid)
    inside, others = imp.items.filter(apart=False), _others(imp)
    parent = others.filter(n=OuterRef("up"))
    if grp:
        rows = inside.filter(grp=grp).exclude(kind="table").filter(Q(up=-1) | ~Exists(parent.filter(apart=False, grp=grp)))
    elif under < 0:
        rows = inside.exclude(kind="table").filter(Q(up=-1) | Exists(parent.filter(apart=True)))
    else:
        rows = inside.filter(up=under).exclude(kind="table")
    return _listed(imp, rows, after, where=bool(grp) or under < 0)


def _others(imp):
    from .models import NotionItem

    return NotionItem.objects.filter(made_from=imp)


def _listed(imp, rows, after: int, *, where: bool) -> dict:
    """One page of open things, with what is inside each counted by the database."""
    from django.db.models import Count, Exists, OuterRef, Q, Subquery

    within = _others(imp).filter(apart=False, n__gt=OuterRef("n"), n__lte=OuterRef("last")).order_by().values("made_from")
    counted = lambda q: Subquery(within.filter(q).annotate(c=Count("id")).values("c"))   # noqa: E731
    got = list(rows.filter(n__gt=after).order_by("n").annotate(
        pages=counted(Q(kind__in=PAGE_KINDS)), files=counted(Q(kind__in=("image", "file"))),
        opens=Exists(_others(imp).filter(up=OuterRef("n"), apart=False).exclude(kind="table")))[:PAGE + 1])
    key = store.Store(imp.uid).key()
    above = {p.n: _about(imp, p, _open_key(imp, p, key))["t"]
             for p in _others(imp).filter(apart=False, n__in=[r.up for r in got if r.up >= 0])[:PAGE + 1]} if where else {}
    out = []
    for r in got[:PAGE]:
        about = _about(imp, r, _open_key(imp, r, key))
        out.append({"n": r.n, "title": about["t"], "why": about["w"], "kind": r.kind, "grp": r.grp, "moved": r.moved, "size": r.size,
                    "pages": r.pages or 0, "files": r.files or 0, "opens": r.opens, "where": above.get(r.up, ""), "problem": r.problem})
    return {"items": out, "next": got[PAGE - 1].n if len(got) > PAGE else None, "total": rows.count() if after < 0 else None}


def problems(who, uid, after=-1) -> dict:
    """What could not be read or has a gap, a page of it. A locked one is only counted."""
    imp = _ready(who, uid)
    rows = imp.items.exclude(problem="")
    open_ = rows.filter(apart=False)
    got = list(open_.filter(n__gt=after).order_by("n")[:PAGE + 1])
    key = store.Store(imp.uid).key()
    out = []
    for r in got[:PAGE]:
        about = _about(imp, r, _open_key(imp, r, key))
        out.append({"n": r.n, "title": about["t"], "kind": r.kind, "problem": r.problem, "said": about.get("d", [])})
    return {"items": out, "next": got[PAGE - 1].n if len(got) > PAGE else None, "total": open_.count(), "locked": rows.filter(apart=True).count()}


# ---- correcting it ----

def move(who, uid, n: int, grp: str) -> dict:
    """Put one thing, and everything inside it that is not locked, in another group. Gives back what undoes it."""
    from django.db import transaction

    if grp not in sorting.GROUPS:
        raise ValueError("There is no such group.")
    imp = _ready(who, uid)
    with transaction.atomic():
        item = imp.items.select_for_update().filter(n=n, apart=False).first()
        if item is None:
            raise Gone("That page is not in this list any more.")
        rows = imp.items.filter(n__gte=item.n, n__lte=item.last, apart=False)
        runs: list[list] = []
        for at, was, by_hand in rows.order_by("n").values_list("n", "grp", "moved").iterator():   # bounded: three small values each, folded into runs
            if runs and runs[-1][2:] == [was, by_hand]:
                runs[-1][1] = at
            else:
                runs.append([at, at, was, by_hand])
        rows.update(grp=grp, moved=True)
    return {"sums": _sums(imp), "undo": runs if len(runs) <= 2000 else None}


def undo(who, uid, runs) -> dict:
    """Put back what `move` changed."""
    from django.db import transaction

    imp = _ready(who, uid)
    if not isinstance(runs, list) or len(runs) > 2000:
        raise ValueError("That cannot be undone.")
    with transaction.atomic():
        for run in runs:
            if not (isinstance(run, list) and len(run) == 4 and type(run[0]) is type(run[1]) is int and run[2] in sorting.GROUPS and type(run[3]) is bool):
                raise ValueError("That cannot be undone.")
            imp.items.filter(n__gte=run[0], n__lte=run[1], apart=False).update(grp=run[2], moved=run[3])
    return {"sums": _sums(imp)}


# ---- the lock ----

def _seal(imp, n: int, key: bytes) -> str:
    from .dream_stories import seal

    return seal(imp.public_key, f"notion {imp.uid} {n}", store.b64(key))


def lock(who, uid, n: int) -> dict:
    """Lock one thing and all inside it. Needs nothing opened: what seals it opens nothing."""
    from django.db import transaction
    from django.db.models import Q

    imp = _ready(who, uid)
    if _lock_of(who) != imp.public_key:
        raise Clash("Your PIN lock was made anew since this upload. Upload the export again, and it is sealed for the new one.")
    upload_key = store.Store(imp.uid).key()
    with transaction.atomic():
        item = imp.items.select_for_update().filter(n=n, apart=False).first()
        if item is None:
            raise Gone("That page is not in this list any more.")
        which = Q(n__gte=item.n, n__lte=item.last)
        if item.kind == "row":
            which |= Q(up=item.up, kind="table")   # its database's table names it
        batch = []
        for row in imp.items.filter(which, apart=False).order_by("n").iterator(500):   # bounded: every one of them has to be sealed, 500 at a time
            row.key, row.apart = _seal(imp, row.n, _open_key(imp, row, upload_key)), True
            batch.append(row)
            if len(batch) == 500:
                imp.items.bulk_update(batch, ["key", "apart"])
                batch = []
        imp.items.bulk_update(batch, ["key", "apart"])
    return {"sums": _sums(imp)}


def _opened(who, proof: str, uid):
    from . import dream_journal as dj

    dj._opened(who, proof)
    return _ready(who, uid)


def locked(who, proof: str, uid, under=-1, after=-1) -> dict:
    """Locked things, still sealed, for the device that has just opened the lock."""
    from django.db.models import Exists, OuterRef, Q

    imp = _opened(who, proof, uid)
    rows = imp.items.filter(apart=True)
    rows = rows.filter(up=under) if under >= 0 else rows.filter(Q(up=-1) | Exists(_others(imp).filter(n=OuterRef("up"), apart=False)))
    got = list(rows.filter(n__gt=after).order_by("n").annotate(opens=Exists(_others(imp).filter(up=OuterRef("n"), apart=True)))[:PAGE + 1])
    return {"items": [{"n": r.n, "last": r.last, "key": r.key, "about": r.about, "kind": r.kind, "size": r.size, "opens": r.opens, "problem": r.problem}
                      for r in got[:PAGE]], "next": got[PAGE - 1].n if len(got) > PAGE else None}


def keys(who, proof: str, uid, n: int, after=-1) -> dict:
    """The sealed keys of one locked thing and all inside it, to be opened on the device."""
    imp = _opened(who, proof, uid)
    item = imp.items.filter(n=n, apart=True).first()
    if item is None:
        raise Gone("That page is not behind the lock any more.")
    got = list(imp.items.filter(n__gte=max(item.n, after + 1), n__lte=item.last, apart=True).order_by("n").values_list("n", "key")[:KEYS + 1])
    return {"keys": [list(k) for k in got[:KEYS]], "next": got[KEYS - 1][0] if len(got) > KEYS else None}


def free(who, proof: str, uid, grp: str, given) -> dict:
    """Take things out of the lock: their keys, opened by their owner's device, are kept under the upload's again."""
    from cryptography.exceptions import InvalidTag

    if grp not in sorting.GROUPS or not isinstance(given, dict) or len(given) > KEYS:
        raise ValueError("That did not arrive whole. Try again.")
    imp = _opened(who, proof, uid)
    upload_key = store.Store(imp.uid).key()
    try:
        mine = {int(n): store.unb64(str(k)) for n, k in given.items()}
        rows = list(imp.items.filter(n__in=list(mine), apart=True)[:KEYS])
        for row in rows:
            _about(imp, row, mine[row.n])   # the right key, or nothing is changed
            row.key = store.b64(store.shut(upload_key, f"{imp.uid}:{row.n} key", mine[row.n]))
            row.apart, row.grp, row.moved = False, grp, True
    except (ValueError, InvalidTag):
        raise ValueError("That did not arrive whole. Try again.") from None
    imp.items.bulk_update(rows, ["key", "apart", "grp", "moved"])
    return {"sums": _sums(imp)}


# ---- going through it ----

class _Stopped(Exception):
    """Deleted meanwhile, or somebody else's turn."""


def look(imp) -> None:
    """Start fetching or going through a file that waits for it, unless somebody is at it."""
    from .models import NotionImport

    if imp.state not in ("opening", "fetching") or time.time() - imp.beat < STALE:
        return
    claim = secrets.token_hex(8)
    if NotionImport.objects.filter(pk=imp.pk, state=imp.state, beat=imp.beat).update(claim=claim, beat=time.time()):
        threading.Thread(target=_work, args=(imp.pk, claim, imp.state), name="notion-import", daemon=True).start()


def _work(pk: int, claim: str, state: str) -> None:
    from django.db import close_old_connections

    from .models import NotionImport

    mine = NotionImport.objects.filter(pk=pk, claim=claim, state=state)
    try:
        imp = mine.first()
        if imp is not None:
            (_fetch if state == "fetching" else _go_through)(imp, mine)
    except _Stopped:
        pass
    except reading.NotAnExport as exc:
        mine.update(state="failed", error=str(exc), **({"parts": 0} if state == "fetching" else {}))   # no file ever came
    except Exception as exc:  # noqa: BLE001 - said to its owner; the log gets its kind and never its words
        log.error("an upload from Notion could not be gone through: %s", type(exc).__name__)
        mine.update(state="failed", error="Something went wrong while Rouh went through this file. Nothing is lost: it is still on your "
                                          "computer. Delete this upload and try again.")
    finally:
        if not NotionImport.objects.filter(pk=pk).exists() and "imp" in locals() and imp is not None:
            store.Store(imp.uid).delete()
        close_old_connections()


class _Beat:
    """Says now and then that the work goes on, and stops it when it is not wanted any more."""

    def __init__(self, mine):
        self.mine, self.at, self.done, self.calls = mine, time.time(), 0, 0

    def __call__(self, step: int = 1, **more) -> None:
        self.done, self.calls = self.done + step, self.calls + 1
        if more or time.time() - self.at > 1:
            self.at = time.time()
            if not self.mine.update(beat=self.at, done=self.done, **more):
                raise _Stopped
        if self.calls % 32 == 0:
            time.sleep(0.001)   # the rest of Rouh runs beside this


def _go_through(imp, mine) -> None:
    from django.db import transaction

    from .models import NotionItem

    kept, beat = store.Store(imp.uid), _Beat(mine)
    imp.items.all()._raw_delete("default")   # a start before this one got no further than here
    kept.drop("items")
    inner = iter(range(1, 1000))
    zips: list[str] = []

    def keep_zip(src):
        where = f"zip-{next(inner)}"
        zips.append(where)
        kept.drop(where)
        return _Watched(kept.whole(kept.put_whole(_Watched(src, beat), where), where), beat)

    room = _disk_free(kept.dir) - SPARE // 2
    export = reading.Export(_Watched(kept.whole(imp.size), beat), keep_zip, room)
    beat(0, total=len(export.found))
    nodes = export.tree()
    have, upload_key = export.paths(), kept.key()
    rows, faults = {}, 0
    for node in sorted(nodes, key=lambda x: (x.found is not None, x.found.info.header_offset if x.found else 0)):
        key = store.new_key()
        problem, size = _keep(kept, node, key, have, beat) if node.found else ("", 0)
        faults += bool(problem)
        about = json.dumps({"t": node.title[:400], "w": node.why, **({"d": node.said} if node.said else {})}, ensure_ascii=False).encode()
        rows[node.n] = NotionItem(
            made_from=imp, n=node.n, last=node.last, up=node.up, kind=node.kind, apart=node.apart, grp=node.grp, size=size, problem=problem,
            key=_seal(imp, node.n, key) if node.apart else store.b64(store.shut(upload_key, f"{imp.uid}:{node.n} key", key)),
            about=store.b64(store.shut(key, f"{imp.uid}:{node.n}", about)))
        beat(1 if node.found else 0)
    counts = {"files": len(export.found), "kept": sum(1 for x in nodes if x.found), "faults": faults,
              "unread": sum(1 for r in rows.values() if r.problem in ("damaged", "password", "unknown", "part")),
              "twice": export.counts["twice"], "system": export.counts["system"], "zips": export.counts["zips"],
              "parts_gone": sum(n for code, n in export.gaps if code == "parts")}
    for where in zips:
        kept.drop(where)
    # The file as it came has the locked pages in it, so once the rows are kept it is behind the lock too (`turn`).
    from .dream_stories import seal

    kept.lock_file(seal(imp.public_key, f"notion {imp.uid} file", store.b64(kept.key("file.key"))))
    beat(0, total=len(export.found))
    with transaction.atomic():
        ordered = [rows[n] for n in sorted(rows)]
        for i in range(0, len(ordered), 1000):
            NotionItem.objects.bulk_create(ordered[i:i + 1000])
        if not mine.update(state="ready", counts=counts, ready_at=time.time(), beat=time.time()):
            raise _Stopped
    kept.turn()


def _fetch(imp, mine) -> None:
    """The file, from the link in Notion's email, in the pieces an upload comes in. The link goes as soon as there is
    nothing more to fetch with it, whichever way that ends."""
    from . import notion_link

    kept, beat = store.Store(imp.uid), _Beat(mine)
    try:
        (url, tag), size, n, tries = kept.link(), imp.size, 0, 0
        if not url:
            raise notion_link.Refused("The link is not here any more. Paste it again.")
        have = set(kept.have())
        while n in have:   # where the one before this, if there was one, had got to
            n += 1
        while True:
            line = None
            try:
                line, got, name = notion_link.answer(url, n * store.PART, tag)
                if got.status != 206:
                    n = 0   # the whole of it again
                    kept.drop("file")
                    size, tag = int(got.getheader("Content-Length") or 0), (got.getheader("ETag") or "").strip()
                    kept.keep_link(url, tag)
                    if size > MOST:
                        raise reading.NotAnExport("This file is bigger than 60 GB, which is more than this page takes.")
                    _room(size)
                    beat(0, size=size, parts=-(-size // store.PART), name=_sealed_name(kept, (name or "Export from Notion")[:200]))
                while True:
                    body = b""
                    while len(body) < store.PART and (more := got.read(min(1024 * 1024, store.PART - len(body)))):
                        body += more
                        beat(0)
                    if n == 0 and body[:4] not in ZIP:
                        raise notion_link.Refused("What this link gave is not a zip file. " + notion_link.ITSELF)
                    at = n * store.PART + len(body)
                    if size and len(body) < store.PART and at < size:
                        raise notion_link.Broke
                    if at > MOST:
                        raise reading.NotAnExport("This file is bigger than 60 GB, which is more than this page takes.")
                    if body:
                        kept.put_part(n, body)
                        n, tries = n + 1, 0
                    if len(body) < store.PART or at == size:
                        size = at
                        break
                break
            except (notion_link.Broke, TimeoutError, ConnectionError, http.client.HTTPException):
                tries += 1
                if tries >= notion_link.TRIES:
                    raise notion_link.Refused(notion_link.AWAY) from None
                for _ in range(min(60, 2 ** tries)):
                    time.sleep(1)
                    beat(0)
            finally:
                if line is not None:
                    line.close()
    except _Stopped:
        raise   # deleted, or somebody else's turn now, with the same link
    except (notion_link.Refused, reading.NotAnExport, ValueError) as exc:
        kept.drop_link()
        kept.drop("file")
        raise reading.NotAnExport(str(exc)) from None
    except BaseException:
        kept.drop_link()
        raise
    lock = _lock_of(SimpleNamespace(org_id=imp.org_id, user_id=imp.user_id))
    if not mine.update(state="opening" if lock else "waiting", public_key=lock, size=size, parts=-(-size // store.PART), beat=0, done=0):
        raise _Stopped
    kept.drop_link()
    imp.refresh_from_db()
    look(imp)


class _Watched:
    """A file being read for a long time, which says so as it goes."""

    def __init__(self, src, beat):
        self.src, self.beat = src, beat

    def read(self, n: int = -1) -> bytes:
        self.beat(0)
        return self.src.read(n)

    def __getattr__(self, name):
        return getattr(self.src, name)


def _keep(kept, node, key: bytes, have: set[str], beat) -> tuple[str, int]:
    """Put one file away under its key, and say what was wrong with it."""
    found = node.found
    if found.problem:
        return found.problem, found.size
    try:
        with found.open() as src:
            size = kept.put_item(node.n, key, _Watched(src, beat))
    except reading.UNREADABLE as exc:
        kept.no_item(node.n)
        if getattr(exc, "errno", None) in (errno.ENOSPC, errno.EDQUOT, errno.EIO):
            raise reading.NotAnExport("This Rouh's disk is full, so the file could not be gone through.") from None
        return ("unknown" if isinstance(exc, NotImplementedError) else "damaged"), found.size
    if node.kind not in ("page", "row"):
        return "", size
    if not size:
        return "empty", 0
    raw = b"".join(_up_to(kept.item(node.n, key), reading.TEXT_BYTES))
    try:
        text = raw.decode("utf-8", "strict" if size <= reading.TEXT_BYTES else "ignore")
    except UnicodeDecodeError:
        return "words", size
    gone = reading.missing_links(text, found.path[:-1], have)
    node.said = gone[:reading.MOST_SAID] + ([f"and {len(gone) - reading.MOST_SAID} more"] if len(gone) > reading.MOST_SAID else [])
    return ("missing" if gone else ""), size


def _up_to(pieces, most: int):
    for piece in pieces:
        yield piece
        most -= len(piece)
        if most <= 0:
            return
