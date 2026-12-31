"""Changing the five: the `update_*` of each, the marks a person leaves on many at once, and what a task keeps
beside its columns (its icon, its meta, the numbers it had before).

`Changing` is one part of `objects.ObjectStore`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import time
from collections.abc import Iterable

from django.db import transaction
from django.db.models.functions import Coalesce

from .models import objects as tables
from .models.objects import (AGENTS, CHAT_STATES, OWNS, POLICIES, RUN_KINDS, RUN_STATES, STATE_STATUS, STATUS_STATE,
                             TASK_STATES, TASK_STATUSES)
from .objects_types import (STOPPED, UNSET, Artifact, Chat, Project, Refused, Run, Task, _as_flag, _one_of, _text,
                            _Unset)


class Changing:
    """The `update_*`, and the smaller writes to a task and a run."""

    # Every field left out is left alone, which is what UNSET is for: `None`
    # has to be able to mean "empty this column".

    def update_project(self, project_id: str, *, number=UNSET, slug=UNSET,
                       title=UNSET, status=UNSET, folder=UNSET, pinned=UNSET,
                       updated_at=UNSET, description=UNSET, color=UNSET) -> Project | None:
        """The project as it now stands, or None when there is no such project."""
        if not isinstance(status, _Unset):
            _one_of(status, TASK_STATES, "a project's status")
        self._set("project", project_id, {
            "number": number, "slug": slug, "title": title, "status": status,
            "folder": folder, "pinned": _as_flag(pinned), "updated_at": updated_at,
            "description": description, "color": color})
        return self.get_project(project_id)

    def update_task(self, task_id: str, *, number=UNSET, slug=UNSET, title=UNSET,
                    state=UNSET, folder=UNSET, pinned=UNSET, updated_at=UNSET,
                    closed_at=UNSET, seen_at=UNSET, summary=UNSET, status=UNSET,
                    by: str | None = None, run: str | None = None) -> Task | None:
        """The task as it now stands, or None when there is no such task.

        A number another task already has is refused by the database with
        Django's `IntegrityError`, and nothing is written.

        `status` is the five-word status and `state` its three-word summary;
        either may be given and the other follows it (`STATUS_STATE`), and a
        state given alone leaves a status that already means it as it is. A
        change to either the status or the summary is written down in
        `task_change`, with `by` and `run` saying who made it - or, left out,
        whoever `taskrecord.acting` says is acting now, or Rouh
        (`rouh/taskrecord.py`). This is the one place either changes.
        """
        before = None
        if not (isinstance(status, _Unset) and isinstance(state, _Unset)
                and isinstance(summary, _Unset)):
            before = self.get_task(task_id)
            if before is None:
                return None
        if not isinstance(status, _Unset):
            status = _one_of(status, TASK_STATUSES, "a task's status")
            if not isinstance(state, _Unset) and state != STATUS_STATE[status]:
                raise Refused(f"a task cannot be {status} and {state} at once")
            state = STATUS_STATE[status]
        elif not isinstance(state, _Unset):
            _one_of(state, TASK_STATES, "a task's state")
            if before is not None and STATUS_STATE.get(before.status) != state:
                status = STATE_STATUS[state]
        if not isinstance(summary, _Unset):
            summary = str(summary or "")
        if not isinstance(state, _Unset):
            _one_of(state, TASK_STATES, "a task's state")
            stops = self._stops_now("task", task_id, state)
            seen_at = self._unseen_again(seen_at, stops)
            # When it stopped is written down at the moment it stops, because
            # nothing else says so: `updated_at` moves every time Rouh tidies a
            # row, which is every row at once whenever the workspace's map
            # grows, and read as the stop it relit every waiting and done task
            # the person had already cleared (`owning._ready_at`).
            if stops and isinstance(closed_at, _Unset):
                closed_at = time.time()
        changes = []
        if before is not None:
            from . import taskrecord

            who, came_from = taskrecord.who_is_acting(by, run)
            now = time.time()
            for field, was, to in (("status", before.status, status),
                                   ("summary", before.summary, summary)):
                if not isinstance(to, _Unset) and to != was:
                    changes.append(tables.TaskChange(
                        task_id=task_id, field=field, old=was, new=to, at=now,
                        by=who, run=came_from))
        with self._writing():
            self._set("task", task_id, {
                "number": number, "slug": slug, "title": title, "state": state,
                "folder": folder, "pinned": _as_flag(pinned), "updated_at": updated_at,
                "closed_at": closed_at, "seen_at": seen_at, "summary": summary,
                "status": status})
            if changes:
                tables.TaskChange.objects.bulk_create(changes)
        return self.get_task(task_id)

    def mark_seen(self, task_ids: Iterable[str], when: float | None = None) -> int:
        """The person has now looked at these tasks or steps. One write.

        Many ids in one statement because a press clears a whole branch: the
        dot on a project means something under it is unseen, so clearing it is
        every task under that project at once, and forty separate updates for
        one press is forty chances for half of them to land. The ids come off
        the wire and are only ever parameters of the statement, never part of
        it.
        """
        ids = [str(one) for one in task_ids if one]
        if not ids:
            return 0
        now = time.time() if when is None else float(when)
        with self._writing():
            return int(tables.Task.objects.filter(id__in=ids).update(seen_at=now))

    def archived_tasks(self) -> dict[str, float]:
        """Every archived task and step, by id, with when it was archived.

        One read, because the task browser and the rail both ask it of every
        row at once, and the `object` view they walk has no column for it.
        """
        # bounded: two short columns of the archived tasks: 15 ms for 20,000 made-up ones
        return {ident: float(at) for ident, at in
                tables.Task.objects.filter(archived_at__isnull=False)
                .values_list("id", "archived_at")}

    def task_origins(self) -> dict[str, dict]:
        """Who made each task and step, by id, for those where anything is said
        (`rouh/task_origin.py`). One read, as `archived_tasks` is, for the same reason."""
        # bounded: one small value a task, for lists that draw them all: 62 ms for 20,000 made-up tasks
        return {ident: origin for ident, origin in
                tables.Task.objects.exclude(origin={}).values_list("id", "origin")
                if isinstance(origin, dict) and origin}

    def task_icons(self) -> dict[str, str]:
        """Every task's and step's icon that has one, by id, in one read (`rouh/taskicons.py`)."""
        # bounded: an emoji or a file name a task: 15 ms for 20,000 made-up tasks
        return dict(tables.Task.objects.exclude(icon="").values_list("id", "icon"))

    def tasks_for_icons(self, *, every: bool = False,
                        limit: int | None = 200) -> list[tuple[str, str, str]]:
        """Up to `limit` tasks and steps with no icon yet, or with `every` all of them, newest
        first, each as its id, its title and the title of the task it is a step of ("" for
        none): what the icon picker fills (`taskicons.fill`)."""
        rows = tables.Task.objects.all() if every else tables.Task.objects.filter(icon="")
        rows = rows.order_by("-created_at", "id").values_list("id", "title", "slug")
        rows = list(rows if limit is None else rows[:limit])
        if not rows:
            return []
        # bounded: the owners of the tasks read just above, one each
        above = dict(tables.Link.objects.filter(rel=OWNS, src_type="task", dst_type="task",
                                                dst_id__in=[r[0] for r in rows])
                     .values_list("dst_id", "src_id"))
        names = dict(tables.Task.objects.filter(id__in=set(above.values()))
                     .values_list("id", "title"))
        return [(ident, title or slug or ident, names.get(above.get(ident, ""), "") or "")
                for ident, title, slug in rows]

    def set_task_icon(self, task_id: str, icon: str, *, only_if_none: bool = False,
                      by: str | None = None, run: str | None = None) -> bool:
        """Give one task or step its icon: an emoji, or a picture's file name. Whether it was
        written: False for no such task, for the same icon again, and, with `only_if_none`,
        for a task that has one already, which is how a pick the model made in the background
        never lands over one the person made meanwhile. Every change is a row of `task_change`.
        """
        from . import taskrecord

        with self._writing():
            was = (tables.Task.objects.select_for_update().filter(id=task_id)
                   .values_list("icon", flat=True).first())
            if was is None or was == icon or (only_if_none and was):
                return False
            tables.Task.objects.filter(id=task_id).update(icon=_text(icon))
            who, came_from = taskrecord.who_is_acting(by, run)
            tables.TaskChange.objects.create(task_id=task_id, field="icon", old=was, new=icon,
                                             at=time.time(), by=who, run=came_from)
        return True

    def task_meta(self, task_id: str) -> dict | None:
        """This task's meta (`rouh/taskmeta.py`): None when it keeps none."""
        got = tables.Task.objects.filter(id=task_id).values_list("meta", flat=True).first()
        return got if isinstance(got, dict) else None

    def task_metas(self) -> dict[str, dict]:
        """Every task's and step's meta that has one, by id, in one read."""
        # bounded: only the tasks that keep a meta: 0.27 s for 20,000 made-up ones of eight steps each
        return {ident: meta for ident, meta in
                tables.Task.objects.filter(meta__isnull=False).values_list("id", "meta")
                if isinstance(meta, dict)}

    def numbers_before(self) -> dict[str, list[str]]:
        """Every task's and step's earlier numbers that has any, by id, oldest first: the
        numbers a move took away (`rouh/moving.py`)."""
        # bounded: only the tasks a move renumbered, a few numbers each: 83 ms for 20,000 made-up ones
        return {ident: [str(n) for n in was] for ident, was in
                tables.Task.objects.exclude(numbers_before__isnull=True)
                .exclude(numbers_before=[]).values_list("id", "numbers_before")
                if isinstance(was, list) and was}

    def add_number_before(self, task_id: str, number: str) -> list[str]:
        """Keep `number` as one this task was called by, after the ones kept already, and
        answer them all. One locked read and write; a number it has kept already, or none,
        changes nothing."""
        number = str(number or "").strip()
        with transaction.atomic():
            row = (tables.Task.objects.select_for_update().filter(id=task_id)
                   .values_list("numbers_before", flat=True).first())
            was = [str(n) for n in row] if isinstance(row, list) else []
            if number and number not in was:
                was.append(number)
                tables.Task.objects.filter(id=task_id).update(numbers_before=was)
        return was

    def change_task_meta(self, task_id: str, how, *, by: str | None = None,
                         run: str | None = None) -> tuple[bool, dict | None]:
        """Change one task's meta: `how` is given what it is now (a copy, or None) and
        answers what it is to be (a dict, or None for none at all).

        One read and one write under the row's lock, so two changes made at once are both
        kept rather than the second written over the first. A change that changes nothing is
        not written. Every change is a row of `task_change`, with the old and new value as
        JSON, and who made it (`taskrecord.who_is_acting`). Answers whether the task is
        there, and what its meta is afterwards.
        """
        import copy
        import json as _json

        from . import taskrecord

        with self._writing():
            row = (tables.Task.objects.select_for_update().filter(id=task_id)
                   .values_list("meta", flat=True))
            if not row.exists():
                return False, None
            was = row.first()
            was = was if isinstance(was, dict) else None
            to = how(copy.deepcopy(was))
            to = to if isinstance(to, dict) else None
            if to == was:
                return True, was
            tables.Task.objects.filter(id=task_id).update(meta=to)
            who, came_from = taskrecord.who_is_acting(by, run)

            def text(value):
                return "" if value is None else _json.dumps(value, ensure_ascii=False,
                                                            sort_keys=True)

            tables.TaskChange.objects.create(task_id=task_id, field="meta", old=text(was),
                                             new=text(to), at=time.time(), by=who,
                                             run=came_from)
        return True, to

    def set_archived(self, task_ids: Iterable[str], when: float | None) -> int:
        """Archive these tasks at `when`, or bring them back with None. One write.

        The ids are only ever parameters of the statement. Which ids go
        together - a task and whatever under it went with it - is
        `archiving.py`'s answer, not this one's.
        """
        ids = [str(one) for one in task_ids if one]
        if not ids:
            return 0
        with self._writing():
            return int(tables.Task.objects.filter(id__in=ids).update(archived_at=when))

    def update_chat(self, chat_id: str, *, title=UNSET, state=UNSET, pinned=UNSET,
                    unread=UNSET, last_spoke=UNSET, last_activity=UNSET,
                    created_at=UNSET) -> Chat | None:
        """The chat as it now stands, or None when there is no such chat.

        `created_at` is here for one caller and one moment: a row made as a
        placeholder for an `owns` link to point at, being filled in with what
        the conversation really was when the chats moved onto this table
        (`conversations.take_in_chat`). When a conversation began is not
        otherwise something a later write may rewrite.
        """
        if not isinstance(state, _Unset):
            _one_of(state, CHAT_STATES, "a chat's state")
        self._set("chat", chat_id, {
            "title": title, "state": state, "pinned": _as_flag(pinned),
            "unread": _as_flag(unread), "created_at": created_at,
            "last_spoke": last_spoke, "last_activity": last_activity})
        return self.get_chat(chat_id)

    def update_run(self, run_id: str, *, title=UNSET, brief=UNSET, summary=UNSET, state=UNSET,
                   phase=UNSET, detail=UNSET, archived=UNSET, pinned=UNSET,
                   agent=UNSET, workspace=UNSET, model=UNSET, actual_model=UNSET,
                   policy=UNSET, question=UNSET, branch=UNSET, worktree=UNSET,
                   exit_code=UNSET, cost_usd=UNSET, updated_at=UNSET,
                   ended_at=UNSET, seen_at=UNSET, kind=UNSET) -> Run | None:
        """The run as it now stands, or None when there is no such run.

        `parent_run_id` is not changeable: which run a sub-agent belongs to is
        decided when it starts, and a run that moved under a different parent
        would make a lie of every cost already added up under the first. Nor is
        `started_at`, for the same reason: when a run began is not something a
        later message about it may rewrite.
        """
        # Whether the mark was the caller's own word, which nothing below may
        # overrule: `_unseen_again` answering 0.0 is this module deciding, and
        # is not the same thing.
        told = not isinstance(seen_at, _Unset)
        read_at = outdated = outdated_at = by_hand = UNSET
        if not isinstance(state, _Unset):
            _one_of(state, RUN_STATES, "a run's state")
            stops = self._stops_now("run", run_id, state)
            seen_at = self._unseen_again(seen_at, stops)
            read_at = self._unseen_again(read_at, stops)
            # And whether it is outdated is decided afresh, of what it came to this time.
            if stops:
                outdated, outdated_at = "", 0.0
                # Taken out of Active by hand, and it stopped since: back if it now needs them (`active_hand`).
                by_hand = tables.Run.objects.filter(id=run_id).values_list("by_hand", flat=True).first() or ""
                by_hand = "asked" if by_hand == "out" else UNSET
        if not isinstance(policy, _Unset):
            _one_of(policy, POLICIES, "a policy")
        if not isinstance(agent, _Unset):
            _one_of(agent, AGENTS, "an agent")
        if not isinstance(kind, _Unset):
            _one_of(kind, RUN_KINDS, "a run's kind")
        # Putting a run out of the way is looking at it: the person has decided
        # about that run, which is the whole of what the dot was asking them to
        # do. After the rule above, and not before it, because archiving a run
        # that is still going stops it as well - one write that both ends it
        # and files it - and of those two the filing is the person's own act.
        if not isinstance(archived, _Unset) and archived and not told:
            seen_at = time.time()
        self._set("run", run_id, {
            "title": title, "brief": brief, "summary": summary, "state": state,
            "phase": phase, "detail": detail, "archived": _as_flag(archived),
            "pinned": _as_flag(pinned), "agent": agent,
            "model": model, "actual_model": actual_model,
            "workspace": workspace, "policy": policy,
            "question": question, "branch": branch, "worktree": worktree,
            "exit_code": exit_code, "cost_usd": cost_usd, "updated_at": updated_at,
            "ended_at": ended_at, "seen_at": seen_at, "read_at": read_at, "kind": kind,
            "outdated": outdated, "outdated_at": outdated_at, "by_hand": by_hand})
        return self.get_run(run_id)

    def mark_runs_read(self, run_ids: Iterable[str], *, before: float | None = None) -> list[str]:
        """These runs' results have been in front of the person (`Run.read_at`). Which of them were news
        until now. Only runs that have stopped: one still going has no result to have read. `before`
        leaves out what stopped after that moment."""
        ids = [str(i) for i in run_ids if i]
        if not ids:
            return []
        rows = tables.Run.objects.filter(id__in=ids, read_at=0, state__in=STOPPED["run"])
        if before is not None:
            rows = rows.annotate(stopped=Coalesce("ended_at", "updated_at", "started_at")).filter(stopped__lte=before)
        with self._writing():
            fresh = list(rows.values_list("id", flat=True))
            tables.Run.objects.filter(id__in=fresh).update(read_at=time.time())
        return fresh

    def unread_stops(self, limit: int = 50) -> list[str]:
        """The newest runs a chat started that stopped on a failure or a question the person has not had in
        front of them, however old."""
        asked = tables.Link.objects.filter(rel="from", src_type="run", dst_type="chat").values("src_id")
        return list(tables.Run.objects.filter(read_at=0, state__in=("failed", "waiting", "conflict"),
                                              parent_run_id__isnull=True, id__in=asked)
                    .order_by("-started_at").values_list("id", flat=True)[:limit])

    def kind_if_unknown(self, run_id: str, kind: str) -> bool:
        """Say which half of Metabolism a run is on, only where nothing has said yet.

        For the feeds, which see a run every time it changes and must never
        overrule what its start decided (`runs.kind_of`). True if it was written.
        """
        _one_of(kind, RUN_KINDS, "a run's kind")
        with self._writing():
            return tables.Run.objects.filter(id=run_id, kind="").update(kind=kind) > 0

    def update_artifact(self, artifact_id: str, *, title=UNSET, path=UNSET, mime=UNSET,
                        head_version=UNSET, pinned=UNSET) -> Artifact | None:
        """The artifact as it now stands, or None when there is no such artifact."""
        self._set("artifact", artifact_id, {
            "title": title, "path": path, "mime": mime, "head_version": head_version,
            "pinned": _as_flag(pinned)})
        return self.get_artifact(artifact_id)

    def _stops_now(self, kind: str, obj_id: str, state) -> bool:
        """Whether writing `state` is the moment this thing stops.

        The state has to actually move, and into a stopped one: the dozens of
        writes a stopped row goes on getting - a line of detail, an exit code,
        the same state said again by a folder - are not a stop, and treating
        them as one would put a dot back after the person had cleared it.
        """
        row = self._one(kind, obj_id)
        return (row is not None and row["state"] != state
                and state in STOPPED.get(kind, ()))

    @staticmethod
    def _unseen_again(seen_at, stops: bool):
        """Zero `seen_at` when this write is the moment the thing stops.

        The dot on the rail is one question - has something stopped that I have
        not looked at - and this is the half of the answer the person cannot
        give. **Every stop is a new one.** A run that finished, was opened, was
        carried on and finished again is a second thing to go and look at, and
        a mark left over from the first would be a dot that stayed off about
        it. So the mark is cleared by the change into a stopped state, and only
        by that change (`_stops_now`).

        `seen_at` given by the caller wins, so that the one write that says
        "the person has now seen this" is never undone by the state beside it.
        """
        if not isinstance(seen_at, _Unset):
            return seen_at
        return 0.0 if stops else seen_at
