"""Automatic recall's look-ups (`autorecall.run`): one thing to look up (`Entity`), one find for each, how they
connect, the entries of the person's vocabulary the message uses, and what is back so far (`Call`, `Lookups`),
which the turn reads while the rest still run (`rouh/recalling.py`).

Moved whole out of `autorecall.py`, which starts them and waits for them. What they find is ordered in
`autorecall_ranking.py`; the models' reading that says what to look up is `autorecall_understanding.py`."""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .. import dbwork
from . import db, search
from .autorecall_ranking import NOISE, _rank, rank_of

if TYPE_CHECKING:
    from .autorecall_understanding import Pick

log = logging.getLogger("rouh.synapse.autorecall")

#: The longest a look-up is let run, in seconds; one not back by then has failed.
CEILING_S = 30.0
#: Things looked up on one message, at most, and items kept from each look-up.
MOST_ENTITIES = 6
PER_ENTITY = 4
#: What the connection walk may add, at most, and only items it scored at least `CONNECT_FROM` (its pack's
#: scores run from 1 for its best seed down to a few hundredths for what it wandered to): on 10 October 2026
#: it brought 24 items for "define and vitality", and "Canine reshaping" and an unrelated person went into the turn.
CONNECT_MOST = 3
CONNECT_FROM = 0.6


@dataclass
class Entity:
    """One thing the message is about, as the model picked it, and how it is looked up."""
    kind: str                     # person, task, project or topic
    label: str                    # how it is said, in the trace, the timeline and the block: Bo (Robert Smith)
    name: str                     # what the connection question calls it: Robert Smith
    words: list[str] = field(default_factory=list)      # a topic's phrase, held whole
    phrases: list[str] = field(default_factory=list)    # any one may be held (a person's name, address)
    person: str | None = None     # a person item's id
    item: str | None = None       # the thing's own item (a person, a task), first in its list
    said: str = ""                # what the model or the message called it
    folder: str = ""              # a task's or a project's folder in the workspace


def _under(ds: dict, e: Entity, readers: list[str], limit: int) -> list[dict]:
    """A task's own files, the newest first; or a project's tasks and steps, the most recently said first."""
    prefix = e.folder.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    if e.kind == "task":
        where, arg, order = "i.source_key LIKE %s", f"file:{prefix}/%", search.NEAREST
    else:
        where, arg, order = "i.kind = 'task' AND i.meta->>'thread' LIKE %s", f"task:{prefix}/%", "i.said_at DESC"
    return db.rows("SELECT i.id, i.kind, i.title, i.source_key, i.said_at, i.tier, i.meta FROM synapse.item i "
                   "WHERE i.dataset_id = %s AND i.deleted_at IS NULL AND " + where + " AND " +
                   search.readable_sql("i") + f" ORDER BY {order} NULLS LAST LIMIT %s",
                   (ds["id"], arg, list(readers), int(limit)))


def _look_up(ds: dict, e: Entity, readers: list[str]) -> list[dict]:
    """One thing's items: twice as many as are kept read, the best kinds kept (`rank_of`), nearest first.
    Everything found holds what was picked: a person's name or address or a link to them, a topic's whole
    phrase, or a place in a task's or a project's folder."""
    if e.kind == "person":
        rows = search.mentioning(ds["id"], e.phrases, person=e.person, readers=readers, limit=PER_ENTITY * 2)
    elif e.kind in ("task", "project") and e.folder:
        rows = _under(ds, e, readers, PER_ENTITY * 2)
    else:
        rows = search.containing(ds["id"], e.words, readers=readers, limit=PER_ENTITY * 2, kinds_out=("rule",),
                                 nearest=True) if e.words else []
    rows = sorted((r for r in rows if not NOISE.search(str(r.get("source_key") or ""))), key=rank_of)[:PER_ENTITY]
    if e.item and e.kind == "task" and all(r["id"] != e.item for r in rows):
        rows = [{"id": e.item, "kind": "task"}] + rows
    return rows


def question(ents: list[Entity]) -> str:
    names = [e.name for e in ents]
    joined = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
    return f"{joined}: how they connect"


def _holding(ds: dict, ids: list[str], ents: list[Entity], readers: list[str]) -> set[str]:
    """Of these items, those that hold one of the things picked, as their own look-ups would have found them:
    a person's name or address or a link to them, a topic's phrase, a place in a task's or a project's folder."""
    if not ids:
        return set()
    conds, params = [], []
    for e in ents:
        for p in (e.phrases if e.kind == "person" else e.words):
            if len(p) >= 3:
                conds.append("i.title ILIKE %s OR EXISTS (SELECT 1 FROM synapse.passage p WHERE p.dataset_id = "
                             "i.dataset_id AND p.item_id = i.id AND NOT p.from_xray AND p.text ILIKE %s)")
                params += [search._like(p), search._like(p)]
        if e.person:
            conds.append("EXISTS (SELECT 1 FROM synapse.link l WHERE l.dataset_id = i.dataset_id AND l.src = i.id "
                         "AND l.dst = %s::uuid AND l.type = ANY(%s::text[]))")
            params += [e.person, search.PERSON_LINKS]
        if e.folder:
            prefix = e.folder.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conds.append("i.source_key LIKE %s OR i.meta->>'thread' LIKE %s OR i.meta->>'thread' = %s")
            params += [f"file:{prefix}/%", f"task:{prefix}/%", f"task:{e.folder}"]
    if not conds:
        return set()
    rows = db.rows("SELECT i.id FROM synapse.item i WHERE i.dataset_id = %s AND i.id = ANY(%s::uuid[]) AND (" +
                   " OR ".join(f"({c})" for c in conds) + ") AND " + search.readable_sql("i"),
                   [ds["id"], list(ids), *params, list(readers)])
    return {str(r["id"]) for r in rows}


def _connect(ds: dict, ents: list[Entity], me: str) -> dict:
    from . import recall

    got = recall.run(ds, question(ents), asker=me, mode="background", by="rouh", label="automatic recall",
                     answer=False, engaged=False)
    pack = list((got.get("pack") or {}).get("items") or [])
    # Only what it scored highly, the best first, and only what holds one of the things picked: its scores are
    # its own, its best seed always 1, so a meeting that shares only vague words with the question scored 0.9
    # (10 October 2026), and further down its pack it wanders further still.
    strong = sorted((it for it in pack if float(it.get("score") or 0) >= CONNECT_FROM), key=lambda it: -float(it["score"]))
    holding = _holding(ds, [str(it["id"]) for it in strong], ents, search.readers_for(me))
    kept = [str(it["id"]) for it in strong if str(it["id"]) in holding]
    return {"query": got.get("query"), "trace": got.get("trace"), "ms": got.get("ms_total"), "walked": len(pack),
            "ids": kept[:CONNECT_MOST]}


#: Each look-up gives its database connection back to the pool when it is done (`rouh/dbwork.py`).
_POOL = dbwork.Executor(max_workers=8, thread_name_prefix="recall")


@dataclass
class Call:
    """One look-up, for the trace, the log, its twig on the orb and its bar on the message's timeline."""
    id: str
    tool: str                     # recall_pick (the model reading the message), synapse_find or synapse_query
    what: str
    started: float                # time.monotonic()
    ms: int | None = None
    count: int = 0
    ok: bool = True
    error: str = ""
    ended: bool = False
    ended_at: float | None = None
    won: bool = False             # a reader's answer was the one used
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def end(self, say, ok: bool, error: str = "") -> bool:
        """Mark it ended, once: by its own thread when it is back, or by `run` at the ceiling when it is not."""
        with self.lock:
            if self.ended:
                return False
            self.ended = True
            self.ended_at = time.monotonic()
            self.ms = int((self.ended_at - self.started) * 1000)
            self.ok, self.error = ok, error
        if say:
            say("end", self)
        return True


class Lookups:
    """One message's look-ups as they go, shared by the thread running them (`run`) and the turn reading them
    (`rouh/recalling.py`): what the message named, each look-up, and what each one brought back, readable at
    any moment, so the first request takes what is back by its wait and a later one the rest."""

    def __init__(self) -> None:
        self.entities: list[Entity] = []
        self.named = False            # the message has been read, and `entities` is what it is about
        self.names_ms = 0             # from the start to the model's answer, its lists and the chat read too
        self.pick: Pick | None = None
        self.pick_calls: list[Call] = []     # each model's reading, as a bar and a twig of its own
        self.why = ""
        self.calls: list[Call] = []
        self.results: dict[str, object] = {}
        # The entries of the person's vocabulary the message uses (`rouh/vocabulary.py`), matched before anything
        # is read or searched, and first in every block.
        self.vocabulary: list[dict] = []
        self.lock = threading.Lock()

    def back(self) -> list[Call]:
        """The look-ups that are back with something to read, in the order they were started."""
        with self.lock:
            calls = list(self.calls)
        return [c for c in calls if c.ended and c.ok and c.id in self.results]

    def found(self, ids=None) -> dict:
        """What the look-ups named by `ids` found (every one back, when None), best first, in `run`'s shape."""
        wanted = None if ids is None else set(ids)
        ents = list(self.entities)
        found: dict[int, list[str]] = {}
        ranks: dict[str, int] = {}
        connect = None
        for c in self.back():
            if wanted is not None and c.id not in wanted:
                continue
            got = self.results.get(c.id)
            if c.id == VOCABULARY_CALL:
                continue
            if isinstance(got, dict):
                connect = got
            elif got is not None:
                n = int(c.id)
                found[n] = [str(r["id"]) for r in got]
                ranks.update({str(r["id"]): rank_of(r) for r in got})
        items, hits = _rank(ents, found, (connect or {}).get("ids") or [], ranks)
        # The vocabulary the message uses goes first, whichever look-ups are asked for: matched, not searched.
        said = [e["id"] for e in self.vocabulary]
        items = said + [i for i in items if i not in said]
        return {"entities": ents, "calls": list(self.calls), "items": items, "hits": hits, "connect": connect,
                "why": self.why, "names_ms": self.names_ms, "pick": self.pick, "vocabulary": list(self.vocabulary)}


def _in_thread(call: Call, say, look: Lookups, fn, *args):
    """One look-up on the pool's thread (a connection lent for the look-up: `db` is Django's), ending its
    own twig the moment it is back."""
    try:
        got = fn(*args)
    except Exception as exc:  # noqa: BLE001 - one look-up failing leaves the others
        if call.end(say, False, f"{type(exc).__name__}: {exc}"[:300]):
            log.warning("recall: %s failed: %s", call.what, call.error)
        raise
    call.count = len(got["ids"]) if isinstance(got, dict) else len(got)
    look.results[call.id] = got
    if not call.end(say, True):
        log.info("recall: %s came back %d ms after it started, after it had been given up", call.what,
                 int((time.monotonic() - call.started) * 1000))
    return got


#: The look-up that matches the person's vocabulary, by its id.
VOCABULARY_CALL = "v"


def _vocabulary(ds: dict, text: str, look: Lookups, say, readers: list[str]) -> None:
    """The entries of the person's vocabulary the message uses, by their term or another name, whole and in any
    case (`vocabulary.matches`): before any model reads the message, so an entry is in the block even when
    neither model answers, and never left out for scoring low on meaning, as a short nickname would."""
    from .. import vocabulary

    call = Call(VOCABULARY_CALL, "vocabulary", "Matching your vocabulary", time.monotonic())
    try:
        got = vocabulary.matches(ds, text, readers=readers)
    except Exception as exc:  # noqa: BLE001 - the rest of recall goes on without it
        log.exception("recall: the vocabulary could not be matched")
        with look.lock:
            look.calls.append(call)
        call.end(say, False, f"{type(exc).__name__}: {exc}"[:300])
        return
    if not got:
        return
    with look.lock:
        look.calls.append(call)
        look.vocabulary = got
    if say:
        say("start", call)
    call.count = len(got)
    look.results[call.id] = [{"id": e["id"], "kind": "vocabulary"} for e in got]
    call.end(say, True)
