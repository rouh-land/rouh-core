"""What a grant reaches: the work one contact may decide for (`Scope`), read as it is now.

And whether a decision is inside it (`covers_decision`), and why one that is stays the
owner's (`never_for_decision`)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .delegation_grants import _grants_of, name_of_row
from .delegation_kinds import DECISION_SOURCES, NEVER, _Who, _tree


@dataclass
class Scope:
    """What one contact may decide, and read, worked out from the one record as it is now
    (`rouh/task_access.py`): decide on a task is decide on everything that inherits it."""

    contact: object = None
    grants: list = field(default_factory=list)
    #: Every task they may decide for, the goal or task granted and all under it.
    task_ids: set = field(default_factory=set)
    #: The goals among them (their tasks' ids) and the quests (record ids).
    goal_ids: set = field(default_factory=set)
    quest_ids: set = field(default_factory=set)
    #: Every task they may read, at any level.
    read_ids: set = field(default_factory=set)
    access: object = None

    @classmethod
    def of(cls, user_id, org_id, contact, tree=None) -> "Scope":
        """Their scope now. Nothing for a contact switched off, or with no address left."""
        from . import quests, task_access

        scope = cls(contact=contact)
        if contact is None or getattr(contact, "implicit", False) or \
                not getattr(contact, "trusted", False) or not contact.addresses:
            return scope
        store, root = task_access._store(), task_access._root()
        if store is None or not root:
            return scope
        who = _Who(user_id, org_id)
        tree = tree if tree is not None else _tree()
        access = task_access.Access(store, root, contact, who, tree=tree)
        scope.access = access
        scope.grants = _grants_of(user_id, org_id, contact, tree=access.tree)
        levels = access.levels()
        scope.read_ids = set(levels)
        scope.task_ids = {i for i, lvl in levels.items() if lvl == task_access.DECIDE}
        if scope.task_ids:
            for q in quests.all_of(who):
                if getattr(q, "task_id", "") in scope.task_ids:
                    scope.quest_ids.add(str(q.id))
                    scope.goal_ids.add(q.task_id)
            down, _up = access.links()
            scope.goal_ids |= {g for q, gs in down.items() if q in scope.task_ids for g in gs
                               if g in scope.task_ids}
            scope.goal_ids |= {g.task_id for g in scope.grants
                               if g.kind == "goal" and g.task_id in scope.task_ids}
        return scope

    def decides(self) -> bool:
        return bool(self.task_ids or self.quest_ids)

    def covers_task(self, task_id) -> bool:
        return str(task_id or "") in self.task_ids

    def covers_quest(self, record_id) -> bool:
        return str(record_id or "") in self.quest_ids

    def grant_for(self, task_id="", quest_id=""):
        """The record that reaches this, for the record of acts."""
        if quest_id and not task_id:
            task_id = next((g.task_id for g in self.grants
                            if g.kind == "quest" and g.target == str(quest_id)), "")
        if task_id and self.access is not None:
            _lvl, _came, where = self.access.why_from(str(task_id))
            hit = next((g for g in self.grants if g.task_id == where), None)
            if hit is not None:
                return hit
        return next((d for d in self.grants if d.power == "decide"), None)

    def words(self) -> str:
        out = []
        down = self.access.links()[0] if self.access is not None else {}
        for d in self.grants:
            if d.power != "decide":
                continue
            said = name_of_row(d)
            goals = [g for g in down.get(d.task_id, ()) if g in self.task_ids]
            if goals and self.access is not None:
                said += " with its goals " + ", ".join(
                    self.access.number_of(g) or g for g in goals)
            out.append(said)
        return "; ".join(out)


def decision_task(row) -> str:
    """The task a decision belongs to, by id, for the sources a delegate can answer. A goal
    step's is its step, found by its folder, or, when the step has moved since it was asked,
    the goal its batch names ("goal:<id>")."""
    from .models import Task

    if row.source == "task":
        return str(row.source_id or "")
    if row.source == "goal" and row.source_id:
        found = Task.objects.filter(folder=row.source_id).values_list("id", flat=True).first()
        if not found:
            # Moved since: its own folder name is the same wherever it went.
            tail = "/".join(str(row.source_id).strip("/").split("/")[-2:])
            found = Task.objects.filter(folder__endswith="/" + tail).values_list(
                "id", flat=True).first() if tail.count("/") == 1 else None
        if not found:
            batch = str(getattr(row, "batch", "") or "")
            found = batch.split(":", 1)[1] if batch.startswith("goal:") else ""
        return str(found or "")
    return ""


def decision_quest(row) -> str:
    batch = str(getattr(row, "batch", "") or "")
    return batch.split(":", 1)[1] if row.source == "approval" and batch.startswith("quest:") \
        else ""


def covers_decision(scope: Scope, row) -> bool:
    """Whether a decision is inside what this contact may decide: a goal step's or a task's
    in a task they decide for, or a quest's approval for a quest they decide for."""
    if row.source not in DECISION_SOURCES:
        return False
    if row.source == "approval":
        return scope.covers_quest(decision_quest(row))
    return scope.covers_task(decision_task(row))


def never_for_decision(row) -> str:
    """Why a decision in scope is still the owner's, or "": what its answer would do."""
    from . import decisions

    if row.risk in decisions.GATED:
        return {"money": NEVER["money"], "sending": NEVER["send"],
                "publishing": NEVER["publish"],
                "irreversible": "anything that cannot be undone"}.get(row.risk, row.risk) + \
            " stays ‹owner›'s"
    return ""
