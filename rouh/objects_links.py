"""The one table that joins the five: who owns what, and the references, which are never ownership.

Every rule about the two is said at the top of `rouh/objects.py`, "Everything else is a link".

`Links` is one part of `objects.ObjectStore`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Iterable, Sequence

from django.db import connection

from .models import objects as tables
from .models.objects import KINDS, NESTS, OWNS, RELS
from .objects_rows import _READ_NOW, _link
from .objects_types import REF_ENDS, Link, NotDownward, Refused, _kind, _new_id, _one_of, may_own

log = logging.getLogger("rouh.objects")


class Links:
    """Ownership, up and down, and the references."""

    # --- ownership ----------------------------------------------------------

    def attach(self, owner_type: str, owner_id: str, child_type: str,
               child_id: str) -> Link:
        """Give an object an owner, in one statement.

        Attach, detach-and-reattach, and move are the same write: the partial
        unique index on `link(dst_type, dst_id)` means the child's existing
        `owns` row, whatever it is, is the row this conflicts with, and the
        upsert takes it over. So there is never a moment where an object has
        two owners or none, and there is no read-then-write to lose a race.

        Ownership points down `project > task > chat > run > artifact`, with
        one exception: **a project may own a project and a task may own a
        task**, which is the nesting the hierarchy is made of. Anything else
        raises `NotDownward`: a task may not own a project, a chat may not own
        a chat or a task, a run may not own a run, a chat or a task.

        The ranking used to make a cycle impossible on its own, and with two
        types nesting it no longer does: three projects can be written into a
        ring where each owns the next and none of them is under anything. So
        an edge between two objects of the same type walks up from the
        proposed owner first, inside the same transaction as the write, and
        refuses the edge if the child is already somewhere above it. Every
        other edge still cannot make a cycle and is not walked.
        """
        _kind(owner_type, "an owner's type")
        _kind(child_type, "a child's type")
        if not may_own(owner_type, child_type):
            raise NotDownward(
                f"a {owner_type} may not own a {child_type}: ownership points "
                f"down {' > '.join(KINDS)}, and only a project may own a project "
                "and a task a task"
            )
        if owner_type == child_type and owner_id == child_id:
            raise NotDownward(f"a {owner_type} may not own itself")
        now = time.time()
        with self._writing():
            self._must_be_there(owner_type, owner_id)
            self._must_be_there(child_type, child_id)
            if owner_type == child_type:
                self._refuse_a_circle(owner_type, owner_id, child_type, child_id)
            # The upsert against the partial unique index, as SQL, because it
            # is one statement that way and two in the ORM: PostgreSQL finds
            # the child's `owns` row by the index `link_one_owner` and moves it,
            # or writes the first one.
            with connection.cursor() as cur:
                cur.execute(
                    "INSERT INTO link (id, rel, src_type, src_id, dst_type, dst_id,"
                    " created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)"
                    " ON CONFLICT (dst_type, dst_id) WHERE rel = 'owns'"
                    " DO UPDATE SET src_type = EXCLUDED.src_type,"
                    " src_id = EXCLUDED.src_id, created_at = EXCLUDED.created_at",
                    [_new_id("link"), OWNS, owner_type, owner_id, child_type, child_id,
                     now])
            row = tables.Link.objects.filter(
                rel=OWNS, dst_type=child_type, dst_id=child_id).values().first()
        if owner_type == "task" and child_type == "chat":
            # A chat turned into a task's, or filed under one: its files move into the task's
            # folder, and the list says so, in the same step (`rouh/filestore.py`).
            try:
                from . import filestore

                filestore.follow_chat(child_id, owner_id)
            except Exception:  # noqa: BLE001 - the chat is the task's either way
                log.exception("the files of chat %s did not follow it to task %s",
                              child_id, owner_id)
        return _link(row)

    def _refuse_a_circle(self, owner_type: str, owner_id: str,
                         child_type: str, child_id: str) -> None:
        """Refuse an edge that would put the child above itself.

        Walks from the proposed owner up its own chain of owners. Reaching the
        child means the edge closes a ring; reaching nothing means it does
        not. The walk is bounded by how many objects there are, so a ring
        already in the rows - one written before this check existed - stops it
        rather than spinning. The caller holds the lock and the transaction.
        """
        seen: set[tuple[str, str]] = set()
        at: tuple[str, str] | None = (owner_type, owner_id)
        while at is not None:
            if at == (child_type, child_id):
                raise NotDownward(
                    f"that would put {child_type} {child_id} inside itself: it is "
                    f"already above {owner_type} {owner_id}")
            if at in seen:
                return
            seen.add(at)
            up = (tables.Link.objects.filter(rel=OWNS, dst_type=at[0], dst_id=at[1])
                  .values_list("src_type", "src_id").first())
            at = (up[0], up[1]) if up else None

    def detach(self, child_type: str, child_id: str) -> bool:
        """Take an object's owner away, leaving it an orphan. True if it had one."""
        _kind(child_type, "a child's type")
        with self._writing():
            deleted, _ = tables.Link.objects.filter(
                rel=OWNS, dst_type=child_type, dst_id=child_id).delete()
        return deleted > 0

    def owner_of(self, child_type: str, child_id: str) -> tuple[str, str] | None:
        """Who owns this, as (type, id), or None. There is never more than one."""
        _kind(child_type, "a child's type")
        seen = _READ_NOW.get()
        if seen is not None:
            key = ("owns", child_type)
            if key not in seen:
                found: dict[str, tuple[str, str]] = {}
                # bounded: three short columns, once inside a `read_once`: 21 ms for 20,000 made-up children
                for dst, src_type, src_id in (tables.Link.objects
                                              .filter(rel=OWNS, dst_type=child_type)
                                              .order_by("-id")
                                              .values_list("dst_id", "src_type", "src_id")):
                    found[dst] = (src_type, src_id)
                seen[key] = found
            return seen[key].get(child_id)
        row = (tables.Link.objects.filter(rel=OWNS, dst_type=child_type, dst_id=child_id)
               .values_list("src_type", "src_id").first())
        return (row[0], row[1]) if row else None

    def children_of(self, owner_type: str, owner_id: str,
                    child_type: str | None = None) -> list[tuple[str, str]]:
        """What this owns, as (type, id) pairs, oldest first.

        Pairs rather than objects because what an owner holds is a mixture:
        `get_chat`, `get_run` and the rest turn a pair into the thing itself.
        """
        _kind(owner_type, "an owner's type")
        rows = tables.Link.objects.filter(rel=OWNS, src_type=owner_type, src_id=owner_id)
        if child_type is not None:
            rows = rows.filter(dst_type=_kind(child_type, "a child's type"))
        return [(t, i) for t, i in
                rows.order_by("created_at", "id").values_list("dst_type", "dst_id")]

    def children_of_each(self, owner_type: str, owner_ids: Sequence[str],
                         child_type: str | None = None) -> dict[str, list[tuple[str, str]]]:
        """`children_of` for many owners of one type in one query: {owner id: [(type, id), ...] oldest
        first}, with every owner asked about in it, empty when it owns nothing."""
        _kind(owner_type, "an owner's type")
        out: dict[str, list[tuple[str, str]]] = {str(i): [] for i in owner_ids if i}
        if not out:
            return out
        rows = tables.Link.objects.filter(rel=OWNS, src_type=owner_type, src_id__in=list(out))
        if child_type is not None:
            rows = rows.filter(dst_type=_kind(child_type, "a child's type"))
        for src, t, i in rows.order_by("created_at", "id").values_list("src_id", "dst_type", "dst_id"):
            out[src].append((t, i))
        return out

    def homes(self, keys: Iterable[tuple[str, str]]) -> dict[tuple[str, str], tuple[str, str]]:
        """The task or project each of these lives in, as (type, id), by (type, id).

        Climbed up whatever ties a thing to where it came from, nearest
        first: its owner (a card is owned by a chat, the chat by a task); for
        a run, the run it is a sub-agent of and the chat that started it
        (`from`); for a card, the run that made it (`made`). The first task or
        project reached on the way up is the home. A task or a project is its
        own. Something none of those reach - a loose chat, and what only it
        made - is left out, and `rouh/searching.py` looks at what it says.

        One query per level and kind rather than one per key, because this
        is asked for a whole page of search results at once.
        """
        out: dict[tuple[str, str], tuple[str, str]] = {}
        at = {key: [key] for key in keys}
        seen = {key: {key} for key in at}
        for _ in range(8):
            climbing = {}
            for key, frontier in at.items():
                home = next((where for where in frontier if where[0] in NESTS), None)
                if home is not None:
                    out[key] = home
                elif frontier:
                    climbing[key] = frontier
            if not climbing:
                break
            up = self._ties_up({where for frontier in climbing.values() for where in frontier})
            at = {}
            for key, frontier in climbing.items():
                nxt = []
                for where in frontier:
                    for above in up.get(where, ()):
                        if above not in seen[key]:
                            seen[key].add(above)
                            nxt.append(above)
                at[key] = nxt[:12]
        return out

    def _ties_up(self, nodes: set[tuple[str, str]]) -> dict[tuple[str, str], list[tuple[str, str]]]:
        """What each of these came from, nearest first, for `homes`."""
        wanted: dict[str, set[str]] = {}
        for kind, ident in nodes:
            wanted.setdefault(kind, set()).add(ident)
        up: dict[tuple[str, str], list[tuple[str, str]]] = {}
        for kind, idents in wanted.items():
            # bounded: the owners of the things given, one each
            for src_type, src_id, dst_id in (
                    tables.Link.objects.filter(rel=OWNS, dst_type=kind, dst_id__in=idents)
                    .values_list("src_type", "src_id", "dst_id")):
                up.setdefault((kind, dst_id), []).append((src_type, src_id))
        runs = wanted.get("run", set())
        if runs:
            for ident, parent in (tables.Run.objects.filter(id__in=runs)
                                  .exclude(parent_run_id__isnull=True).exclude(parent_run_id="")
                                  .values_list("id", "parent_run_id")):
                up.setdefault(("run", ident), []).append(("run", parent))
            # bounded: the chats the runs given came from
            for src_id, dst_id in (tables.Link.objects
                                   .filter(rel="from", src_type="run", src_id__in=runs,
                                           dst_type="chat")
                                   .values_list("src_id", "dst_id")):
                up.setdefault(("run", src_id), []).append(("chat", dst_id))
        cards = wanted.get("artifact", set())
        if cards:
            # bounded: the runs that made the cards given
            for src_id, dst_id in (tables.Link.objects
                                   .filter(rel="made", src_type="run", dst_type="artifact",
                                           dst_id__in=cards)
                                   .values_list("src_id", "dst_id")):
                up.setdefault(("artifact", dst_id), []).append(("run", src_id))
        return up

    def owns_edges(self) -> list[tuple[str, str, str, str]]:
        """Every `owns` link, as (owner type, owner id, child type, child id).

        The whole of the hierarchy in one read, for whoever has to check that
        it is a tree: nothing owned twice, which the database already refuses,
        and nothing owning itself round a ring, which is checked on the way in
        and is checked again here because the rows can be older than the check.
        """
        # bounded: four short columns, the whole hierarchy on purpose: 39 ms for 40,000 made-up links
        return [tuple(row) for row in
                tables.Link.objects.filter(rel=OWNS).order_by("created_at", "id")
                .values_list("src_type", "src_id", "dst_type", "dst_id")]

    # --- the references, which are never ownership --------------------------

    def add_ref(self, rel: str, src_type: str, src_id: str, dst_type: str,
                dst_id: str) -> Link:
        """Write one reference: `made`, `from` or `about`. Saying it twice is one row.

        `made` is run -> artifact, many to many. `from` is run -> chat, many to
        one: which conversation started the run. `about` is anything -> task,
        many to many. None of the three is ownership and none of them holds
        anything in place: the thing at either end can be deleted without the
        other noticing. Ownership is `attach`.
        """
        if rel == OWNS:
            raise Refused("ownership is attach(), so that it can only ever be one owner")
        _one_of(rel, RELS, "a relation")
        _kind(src_type, "a source's type")
        _kind(dst_type, "a destination's type")
        froms, tos = REF_ENDS[rel]
        if src_type not in froms or dst_type not in tos:
            raise Refused(
                f"{rel!r} goes from {' or '.join(froms)} to {' or '.join(tos)}, "
                f"and not from {src_type} to {dst_type}")
        now = time.time()
        with self._writing():
            self._must_be_there(src_type, src_id)
            self._must_be_there(dst_type, dst_id)
            # ON CONFLICT DO NOTHING: the same reference written twice is the
            # one row that is already there.
            tables.Link.objects.bulk_create(
                [tables.Link(id=_new_id("link"), rel=rel, src_type=src_type, src_id=src_id,
                             dst_type=dst_type, dst_id=dst_id, created_at=now)],
                ignore_conflicts=True)
            row = tables.Link.objects.filter(
                rel=rel, src_type=src_type, src_id=src_id, dst_type=dst_type,
                dst_id=dst_id).values().first()
        return _link(row)

    def refs(self, rel: str | None = None, *, src_type: str | None = None,
             src_id: str | None = None, dst_type: str | None = None,
             dst_id: str | None = None) -> list[Link]:
        """Whichever links match, oldest first. Everything given narrows it.

        Ask by `rel` for one kind of reference, by either end for everything
        touching an object. `rel='owns'` is answered too: this reads the whole
        table, and `owner_of` and `children_of` are the two questions worth
        having a name.
        """
        rows = tables.Link.objects.all()
        for column, value, what in (("rel", rel, "a relation"),
                                    ("src_type", src_type, "a source's type"),
                                    ("src_id", src_id, ""),
                                    ("dst_type", dst_type, "a destination's type"),
                                    ("dst_id", dst_id, "")):
            if value is None:
                continue
            if column == "rel":
                _one_of(value, RELS, what)
            elif column.endswith("_type"):
                _kind(value, what)
            rows = rows.filter(**{column: value})
        return [_link(r) for r in rows.order_by("created_at", "id").values()]
