"""Reading the five back: one by its id, its number or its folder, and the lists of each.

`Reading` is one part of `objects.ObjectStore`: its lock and its other methods are that class's.
"""
from __future__ import annotations

from collections.abc import Sequence

from django.db.models import F, Q

from .models import objects as tables
from .models.objects import ARTIFACT_KINDS, CHAT_STATES, NESTS, OWNS, RUN_STATES, TASK_STATES
from .objects_rows import (_NEWEST_NESTED, _READ_NOW, _TABLE, _artifact, _chat, _cut, _project, _run, _seen_folders,
                           _task, _vals)
from .objects_types import UNSET, Artifact, Chat, Project, Run, Task, _kind, _one_of, _Unset, number_said


class Reading:
    """The `get_*` and the `list_*`, and the whole tree in one read."""

    def get_project(self, project_id: str) -> Project | None:
        row = self._one("project", project_id)
        return _project(row) if row else None

    def get_task(self, task_id: str) -> Task | None:
        row = self._one("task", task_id)
        return _task(row) if row else None

    def get_tasks(self, task_ids: Sequence[str]) -> dict[str, Task]:
        """The tasks with these ids that there are, by id, in one query: `get_task` for many at once."""
        ids = [str(i) for i in task_ids if i]
        if not ids:
            return {}
        return {row["id"]: _task(row) for row in _vals(_TABLE["task"].objects.filter(id__in=ids))}

    def numbered_task(self, number: int) -> Task | None:
        """The task the person calls by this number, or None. The number is
        unique, so there is at most one."""
        row = _vals(_TABLE["task"].objects.filter(number=number)).first()
        return _task(row) if row else None

    def task_called(self, parts: Sequence[int]) -> Task | None:
        """The task or subtask a person means by 62, or by 62-16, or None.

        A task's number is its row's; a subtask has none, and is called by
        the start of its folder's name, `62-16.sharing-changes`, so that is
        where it is looked for, zeros in front of a part or not. Archived or
        not: a number is a name, and an archived task is still called by it.
        Two folders called the same are one of them, the live one first.
        """
        parts = [int(p) for p in parts]
        if not parts:
            return None
        if len(parts) == 1:
            found = self.numbered_task(parts[0])
            if found is not None:
                return found
        called = "-0*".join(str(p) for p in parts)
        where = Q(folder__regex=rf"(^|/)0*{called}(\.[^/]*)?$")
        if len(parts) > 1:
            # A step written the older way: its own number only, in its
            # task's folder, `11.winter-jacket/01-price-comparison`.
            over = "-0*".join(str(p) for p in parts[:-1])
            where |= Q(folder__regex=rf"(^|/)0*{over}\.[^/]*/0*{parts[-1]}([.-][^/]*)?$")
        row = _vals(_TABLE["task"].objects.filter(where)
                    .order_by(F("archived_at").asc(nulls_first=True),
                              F("updated_at").desc(nulls_last=True), "id")).first()
        if row is None:
            # A number nobody is called now may be one a move took away: the
            # task that was 92-08 is found under the number it has now
            # (`rouh/moving.py`, `numbers_before`).
            row = _vals(_TABLE["task"].objects
                        .filter(numbers_before__contains=[number_said(parts)])
                        .order_by(F("archived_at").asc(nulls_first=True),
                                  F("updated_at").desc(nulls_last=True), "id")).first()
        return _task(row) if row else None

    def get_chat(self, chat_id: str) -> Chat | None:
        row = self._one("chat", chat_id)
        return _chat(row) if row else None

    def tasks_owning_chats(self, chat_ids) -> dict[str, Task | None]:
        """For each of these chats that has an owner: the task that owns it, or None when its
        owner is not a task. A chat with no owner is not in the answer. Three queries at most."""
        ids = [c for c in dict.fromkeys(chat_ids or ()) if c]
        if not ids:
            return {}
        # bounded: the owners of the chats given, one each
        owners = dict((dst, (src_type, src_id)) for dst, src_type, src_id in
                      tables.Link.objects.filter(rel=OWNS, dst_type="chat", dst_id__in=ids)
                      .values_list("dst_id", "src_type", "src_id"))
        wanted = [src_id for src_type, src_id in owners.values() if src_type == "task"]
        tasks = ({row["id"]: _task(row) for row in _vals(tables.Task.objects.filter(id__in=wanted))}
                 if wanted else {})
        return {chat: (tasks.get(src_id) if src_type == "task" else None)
                for chat, (src_type, src_id) in owners.items()}

    def get_chats(self, chat_ids) -> dict[str, Chat]:
        """The chats that are there of these, by id, in one query."""
        ids = [c for c in dict.fromkeys(chat_ids or ()) if c]
        if not ids:
            return {}
        return {row["id"]: _chat(row) for row in _vals(tables.Chat.objects.filter(id__in=ids))}

    def get_run(self, run_id: str) -> Run | None:
        row = self._one("run", run_id)
        return _run(row) if row else None

    def get_artifact(self, artifact_id: str) -> Artifact | None:
        row = self._one("artifact", artifact_id)
        return _artifact(row) if row else None

    def by_folder(self, kind: str, folder: str) -> Project | Task | None:
        """The project or the task whose folder in the workspace is this one.

        The two that nest are the two that are folders, so they are the two
        that can be asked for by where they are; a chat, a run and an artifact
        have no folder and are never asked this. `rouh/addressing.py` is what
        asks, because a folder is what a task and a project are called in an
        address.
        """
        kind = _one_of(_kind(kind), NESTS, "a kind with a folder of its own")
        rel = str(folder or "").strip().strip("/")
        if not rel:
            return None
        seen = _READ_NOW.get()
        if seen is not None:
            row = _seen_folders(seen, kind).get(rel)
            return (_project if kind == "project" else _task)(dict(row)) if row else None
        row = _vals(_TABLE[kind].objects.filter(folder=rel)
                    .order_by("-created_at", "folder", "id")).first()
        if row is None:
            return None
        return (_project if kind == "project" else _task)(row)

    def list_projects(self, *, limit: int = 200) -> list[Project]:
        """Every project, newest first."""
        rows = _cut(tables.Project.objects.order_by(*_NEWEST_NESTED).values(), limit)
        return [_project(r) for r in rows]

    def descriptions(self) -> dict[str, str]:
        """What every project says it is for, by id, and only where it says one.

        One query rather than one per project: the task browser is redrawn
        whole every time anything in it changes, and the model that files a new
        task is given every project at once (`rouh/filing.py`). Both want the
        same small map. `description` is a column of `project` alone and not of
        the `object` view, so this is how anything reading the tree gets at it.
        """
        # bounded: the projects alone, a sentence or two each: 2 ms for 500 made-up ones
        return dict(tables.Project.objects.exclude(description="")
                    .values_list("id", "description"))

    def colors(self) -> dict[str, str]:
        """The colour every project was given by hand, by id, and only where
        one was. The same one query as `descriptions`, for the same page."""
        # bounded: the projects alone, one colour each: 1 ms for 500 made-up ones
        return dict(tables.Project.objects.exclude(color="")
                    .values_list("id", "color"))

    def list_tasks(self, *, state: str | None = None, folder: str | None = None,
                   limit: int = 200) -> list[Task]:
        """Every task, newest first, narrowed by state or folder if asked."""
        rows = tables.Task.objects.all()
        if state is not None:
            rows = rows.filter(state=_one_of(state, TASK_STATES, "a task's state"))
        if folder is not None:
            rows = rows.filter(folder=folder)
        return [_task(r) for r in _cut(_vals(rows.order_by(*_NEWEST_NESTED)), limit)]

    def list_chats(self, *, state: str | None = None, limit: int = 200) -> list[Chat]:
        """Every chat, the one used most recently first.

        `last_activity` and not `last_spoke`: the list is ordered by the last
        time the person did something to a chat, which is speaking in it or
        editing it, and never by opening one to read it.
        """
        rows = tables.Chat.objects.all()
        if state is not None:
            rows = rows.filter(state=_one_of(state, CHAT_STATES, "a chat's state"))
        return [_chat(r) for r in
                _cut(rows.order_by("-last_activity", "id").values(), limit)]

    def list_runs(self, *, state: str | None = None, parent_run_id=UNSET,
                  limit: int = 200) -> list[Run]:
        """Every run, newest first.

        `parent_run_id` left out means every run whatever its parent; None means
        only the runs that are nobody's sub-agent; an id means that run's own
        sub-agents.
        """
        rows = tables.Run.objects.all()
        if state is not None:
            rows = rows.filter(state=_one_of(state, RUN_STATES, "a run's state"))
        if not isinstance(parent_run_id, _Unset):
            if parent_run_id is None:
                rows = rows.filter(parent_run_id__isnull=True)
            else:
                rows = rows.filter(parent_run_id=parent_run_id)
        return [_run(r) for r in _cut(rows.order_by("-started_at", "-id").values(), limit)]

    def runs_by_id(self, run_ids) -> list[Run]:
        """These runs, in one query; one the register never heard of is left out."""
        return [_run(r) for r in tables.Run.objects.filter(id__in=list(run_ids)).values()]

    def newest_runs_where(self, keep, *, limit: int = 200) -> list[Run]:
        """The runs nobody started, among the newest `limit` of them, for which
        `keep(state, ended_at)` is true, newest first: the same answer as reading every one
        of those runs and keeping some, for the price of reading three columns of each and
        whole rows only of the few kept. The work tree and the conflict sweep ask several
        times a second, and read three hundred whole rows each time until 23 October 2026,
        on the loop every tab waits on."""
        newest = (tables.Run.objects.filter(parent_run_id__isnull=True)
                  .order_by("-started_at", "-id").values_list("id", "state", "ended_at"))
        wanted = [ident for ident, state, ended in _cut(newest, limit) if keep(state, ended)]
        if not wanted:
            return []
        return [_run(r) for r in tables.Run.objects.filter(id__in=wanted)
                .order_by("-started_at", "-id").values()]

    def list_artifacts(self, *, kind: str | None = None, limit: int = 200) -> list[Artifact]:
        """Every artifact, newest first, of one kind if asked."""
        rows = tables.Artifact.objects.all()
        if kind is not None:
            rows = rows.filter(kind=_one_of(kind, ARTIFACT_KINDS, "an artifact's kind"))
        return [_artifact(r) for r in
                _cut(rows.order_by("-created_at", "-id").values(), limit)]

    def objects(self, *, type: str | None = None) -> list[dict]:
        """Every project and every task, as the `object` view sees them.

        Plain dictionaries rather than `Project` and `Task`, because the
        callers that want this want the two together: the whole tree, checked
        against the folders on disk, counted. Asking about one of them is
        `list_projects` and `list_tasks`.

        Ordered by type, then number with the unnumbered first, then folder
        name, which is the order SQLite gave until 23 September 2026 and the
        one the task browser was drawn in; two steps with the same name in
        different tasks then go by where they are, parent folders first, and
        last by id, so the order never changes between two reads. The pin comes
        back as 1 or 0, as it did then, because these dictionaries go to the
        page as they are.
        """
        rows = tables.ObjectRow.objects.all()
        if type is not None:
            rows = rows.filter(type=_one_of(type, NESTS, "an object type"))
        out = []
        for row in rows.order_by("type", F("number").asc(nulls_first=True), "slug",
                                 "folder", "id").values():
            row["pinned"] = int(bool(row["pinned"]))
            out.append(row)
        return out
