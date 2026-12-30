"""Deleting one of the five, and everything it owns with it, in one transaction.

What goes and what stays is said at the top of `rouh/objects.py`, "Deleting an owner deletes what it owns".

`Deleting` is one part of `objects.ObjectStore`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import logging

from django.db.models import Q

from .models import objects as tables
from .models.objects import KINDS, OWNS
from .objects_rows import _TABLE, _rows
from .objects_types import LIMIT_CASCADE, Keep, _kind

log = logging.getLogger("rouh.objects")


class Deleting:
    """The one cascade, the `delete_*` that are it with the type written in, and the sweep of stray links."""

    def owned_tree(self, kind: str, obj_id: str, *,
                   keep: Keep = None) -> list[tuple[str, str]]:
        """Everything this object owns, all the way down, deepest first.

        The `owns` edges, plus a run's sub-agents, which are owned by their
        parent through `parent_run_id` rather than through a row. Deepest
        first, so walking the answer and deleting as you go never takes an
        owner away before what it owned.

        It is the question the confirmation asks - "what else goes with it" -
        and the list `delete` deletes, so the sentence a person reads and the
        write that follows cannot be about different things.

        `keep` is the few things a cascade may never take, as (type, id)
        pairs. One of them is not walked into and not returned, so what it
        owns stays with it; when its owner goes it is simply unowned, which is
        legal and ordinary. There is one, and `owning.KEEP` names it: General,
        the thread that is always there.
        """
        _kind(kind)
        return self._owned_tree(kind, obj_id, keep)

    def _owned_tree(self, kind: str, obj_id: str,
                    keep: Keep = None) -> list[tuple[str, str]]:
        """The walk itself.

        Breadth first, with the set of what it has already seen carried along:
        a ring in the rows - one written before `attach` walked for rings -
        stops it rather than spinning it, and `LIMIT_CASCADE` stops a tree so
        wide that something else has gone wrong.
        """
        spared = keep or frozenset()
        found: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = {(kind, obj_id)}
        edge: list[tuple[str, str]] = [(kind, obj_id)]
        while edge and len(found) < LIMIT_CASCADE:
            at_type, at_id = edge.pop(0)
            # bounded: one object's own children, and the walk stops at LIMIT_CASCADE
            kids = list(tables.Link.objects
                        .filter(rel=OWNS, src_type=at_type, src_id=at_id)
                        .order_by("created_at", "id").values_list("dst_type", "dst_id"))
            if at_type == "run":
                # bounded: one run's own sub-agents
                kids += [("run", sub) for sub in tables.Run.objects
                         .filter(parent_run_id=at_id).order_by("started_at", "id")
                         .values_list("id", flat=True)]
            for kid in kids:
                if kid in seen or kid in spared:
                    continue
                seen.add(kid)
                found.append(kid)
                edge.append(kid)
        if len(found) >= LIMIT_CASCADE:
            log.warning("the cascade under %s %s hit the limit of %d objects",
                        kind, obj_id, LIMIT_CASCADE)
        found.reverse()
        return found

    def delete(self, kind: str, obj_id: str, *, cascade: bool = True,
               keep: Keep = None) -> list[tuple[str, str]]:
        """Delete an object and everything it owns, in one transaction.

        The one delete in this module: `delete_project`, `delete_task`,
        `delete_chat`, `delete_run` and `delete_artifact` are all this, with
        the type written in, so there is one cascade and not five.

        Answers what went, deepest first and the object itself last, as
        (type, id) pairs. An empty list means there was nothing there to
        delete, which is not an error: two tabs pressing the same cross is an
        ordinary thing to happen.

        `cascade=False` deletes the one row and orphans what it owned, which
        is what this module did for everything until 22 September 2026. It is
        kept for the one caller that wants it - undoing a create that could
        not reach the disk - and for nothing else.

        `keep` is what the cascade may not take, and is `owned_tree`'s.

        A chat's messages and an artifact's versions go with it, and a deleted
        run's sub-agents and the versions it wrote let go of its name, and all
        four are the database's doing: `ON DELETE` on the foreign keys.
        """
        _kind(kind)
        with self._writing():
            if not self._there(kind, obj_id):
                return []
            targets = self._owned_tree(kind, obj_id, keep) if cascade else []
            targets.append((kind, obj_id))
            gone: list[tuple[str, str]] = []
            for at_type, at_id in targets:
                _kind(at_type)
                deleted, _ = _TABLE[at_type].objects.filter(id=at_id).delete()
                if deleted > 0:
                    gone.append((at_type, at_id))
                # Both ways round, always: the `owns` rows where it was the
                # owner and every row where it was the far end, so nothing is
                # left pointing at something that is not there.
                tables.Link.objects.filter(
                    Q(src_type=at_type, src_id=at_id) | Q(dst_type=at_type, dst_id=at_id)
                ).delete()
                # The derived index of that object's files, which is only
                # ever a copy of what is on disk and has nothing to be a copy
                # of once the object is gone.
                tables.ContentFile.objects.filter(object_id=at_id).delete()
        return gone

    def sweep_links(self) -> int:
        """Delete every link whose either end is not there, and say how many.

        `delete` leaves none, and this is the answer to "is that still true"
        for the whole table at once - after a migration, after a row somebody
        removed at a `psql` prompt, after anything that did not come through
        here. Nothing else in this module needs it to have been run.

        Every table and column name in the statement is one of this module's
        own constants, never anything a caller handed in.
        """
        sql = " UNION ALL ".join(
            f"SELECT id FROM link WHERE {end}_type='{kind}'"
            f" AND {end}_id NOT IN (SELECT id FROM {kind})"
            for kind in KINDS for end in ("src", "dst"))
        with self._writing():
            orphans = [row["id"] for row in _rows(sql)]
            if orphans:
                tables.Link.objects.filter(id__in=orphans).delete()
        if orphans:
            log.info("swept %d link(s) pointing at something that is not there",
                     len(orphans))
        return len(orphans)

    def delete_project(self, project_id: str, *, keep: Keep = None) -> bool:
        """Delete a project and everything under it."""
        return bool(self.delete("project", project_id, keep=keep))

    def delete_task(self, task_id: str, *, cascade: bool = True,
                    keep: Keep = None) -> bool:
        """Delete a task and everything under it: its steps, chats, runs, cards."""
        return bool(self.delete("task", task_id, cascade=cascade, keep=keep))

    def delete_chat(self, chat_id: str) -> bool:
        """Delete a chat, its messages, and everything it owns.

        A run that came `from` it is a reference and stays: only what the chat
        owns goes with it.
        """
        return bool(self.delete("chat", chat_id))

    def delete_run(self, run_id: str) -> bool:
        """Delete a run, its sub-agents, and everything it owns.

        Its artifacts go if it owned them. An artifact it only `made` - one
        somebody else owns - keeps its body and forgets who wrote it.
        """
        return bool(self.delete("run", run_id))

    def delete_artifact(self, artifact_id: str) -> bool:
        """Delete an artifact and its versions, which cannot exist alone."""
        return bool(self.delete("artifact", artifact_id))
