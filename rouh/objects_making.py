"""Making one of the five: a project or a task with where it belongs, a chat, a run, an artifact.

`Making` is one part of `objects.ObjectStore`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import time

from django.db.models import Max

from .models import objects as tables
from .models.objects import (AGENTS, ARTIFACT_KINDS, CHAT_STATES, KINDS, OWNS, POLICIES, RUN_KINDS, RUN_STATES,
                             STATE_STATUS, STATUS_STATE, TASK_STATES, TASK_STATUSES)
from .objects_types import (Artifact, Chat, NotDownward, Project, Refused, Run, Task, UnknownKind, _kind, _new_id,
                            _one_of, _text, may_own)
from .wording import w


class Making:
    """The `create_*` of each of the five."""

    def create_owned(self, kind: str, title: str, *,
                     owner: tuple[str, str] | None = None,
                     id: str | None = None, number: int | None = None,
                     slug: str = "", status: str = "open", folder: str = "",
                     pinned: bool | None = None, created_at: float | None = None,
                     updated_at: float | None = None,
                     closed_at: float | None = None,
                     origin: dict | None = None) -> Project | Task:
        """A project or a task, and the link saying where it belongs, in one write.

        **Making an object and saying where it sits are one act, not two.** A
        create that committed and an `attach` that did not would leave an
        object at the top of the tree that nobody put it at, with a folder
        already written on disk under an owner the rows have never heard of -
        and the whole point of stage four is that the rows decide the
        hierarchy. So the row and its `owns` edge go in under one lock and one
        commit, and anything refused on the way - a number already taken, an
        upward link - leaves nothing at all behind.

        `owner` is `(type, id)` or None, and None is not a half-made state: a
        project at the top of the workspace is owned by nothing, and that is
        what being a group means.

        `create_project` and `create_task` are this with no owner, which is why
        there is one INSERT for each type here and not two.

        `pinned` left out means off, for a task as much as for a project.
        The pin is a mark the person sets with their own hand and never a
        reprieve from anything - nothing here is swept on a clock - and it is
        the same mark on all five, so that "keep this" is one thing on every
        row rather than a word that means nothing on two of them and everything
        on a third. A task was born pinned until 22 September 2026, which was
        harmless while nothing drew the mark and is not now that a pin lifts a
        row to the top of its list.

        A number or an id somebody else already has is refused by the database
        with Django's `IntegrityError`, which is what a caller catches to ask
        for the next number.

        A task is born knowing who made it (`rouh/task_origin.py`): `origin`
        when the caller says, else what the code making it says
        (`task_origin.making`), else the task it is a step of, else the
        person's own. Every task and step on this machine is made here, so
        none is made without it.
        """
        kept = bool(pinned)
        if kind == "project":
            row: Project | Task = Project(
                id=id or _new_id("project"), number=number, slug=slug, title=title,
                status=_one_of(status, TASK_STATES, "a project's status"),
                folder=folder, pinned=kept,
                created_at=created_at if created_at is not None else time.time(),
                updated_at=updated_at)
            made = tables.Project(
                id=row.id, number=row.number, slug=_text(row.slug), title=_text(row.title),
                status=row.status, folder=_text(row.folder), pinned=row.pinned,
                created_at=row.created_at, updated_at=row.updated_at)
        elif kind == "task":
            # Either word does: a state in three ("open") or a status in five
            # ("in-progress"). The row keeps both, the one the other's summary.
            from . import taskrecord

            if status in TASK_STATUSES:
                word = status
            else:
                word = taskrecord.begins() if status == "open" else STATE_STATUS.get(
                    _one_of(status, TASK_STATES, w("a task's state")), "not-started")
            row = Task(
                id=id or _new_id("task"), number=number, slug=slug, title=title,
                state=STATUS_STATE[word], folder=folder,
                pinned=kept,
                created_at=created_at if created_at is not None else time.time(),
                updated_at=updated_at, closed_at=closed_at, seen_at=0.0, status=word)
            if origin is None:
                from . import task_origin

                above = (tables.Task.objects.filter(id=owner[1]).values_list("origin", flat=True)
                         .first() if owner is not None and owner[0] == "task" else None)
                origin = task_origin.at_birth(above, owner[1] if owner else "",
                                              owned_by_task=bool(owner and owner[0] == "task"))
            made = tables.Task(
                id=row.id, number=row.number, slug=_text(row.slug), title=_text(row.title),
                state=row.state, folder=_text(row.folder), pinned=row.pinned,
                created_at=row.created_at, updated_at=row.updated_at,
                closed_at=row.closed_at, seen_at=row.seen_at, status=row.status,
                origin=dict(origin or {}))
        else:
            raise UnknownKind(f"{w("only a project and a task nest, so ")}{kind!r} is not"
                              " made with an owner")
        if owner is not None:
            _kind(owner[0], "an owner type")
            if not may_own(owner[0], kind):
                raise NotDownward(
                    f"a {owner[0]} may not own a {kind}: ownership points down "
                    f"{' > '.join(KINDS)}, and only a project may own a project "
                    f"{w("and a task a task")}")
        with self._writing():
            made.save(force_insert=True)
            if owner is not None:
                self._must_be_there(owner[0], owner[1])
                tables.Link.objects.create(
                    id=_new_id("link"), rel=OWNS, src_type=owner[0], src_id=owner[1],
                    dst_type=kind, dst_id=row.id, created_at=time.time())
        if kind == "task":
            # Its icon, picked in the background within moments (`rouh/taskicons.py`).
            from . import taskicons

            taskicons.poke()
        return row

    def create_project(self, title: str, *, id: str | None = None,
                       number: int | None = None, slug: str = "",
                       status: str = "open", folder: str = "",
                       pinned: bool = False, created_at: float | None = None,
                       updated_at: float | None = None) -> Project:
        """A new project, owned by nothing, owning nothing.

        `id` is given rather than made for the reason `create_run` gives: when
        the thing already has a name the rest of this machine calls it by, the
        row keeps that name instead of minting a second one nothing could join
        on. A project taken in from the workspace is given the id written in
        its folder's `.object.json`, which is where that name is kept.
        """
        return self.create_owned("project", title, id=id, number=number, slug=slug,
                                 status=status, folder=folder, pinned=pinned,
                                 created_at=created_at, updated_at=updated_at)

    def create_task(self, title: str, *, id: str | None = None,
                    number: int | None = None, slug: str = "",
                    state: str = "open", folder: str = "", pinned: bool = False,
                    created_at: float | None = None,
                    updated_at: float | None = None,
                    closed_at: float | None = None,
                    origin: dict | None = None) -> Task:
        """A new task, owned by nothing and unpinned, like everything else.

        `id` is given rather than made when the task already has a name: a
        workspace task is `task-30` because 30 is what the person says out
        loud, and a second identity for it would be one more thing to drift.
        """
        return self.create_owned("task", title, id=id, number=number, slug=slug,
                                 status=state, folder=folder, pinned=pinned,
                                 created_at=created_at, updated_at=updated_at,
                                 closed_at=closed_at)

    def next_task_number(self) -> int:
        """The next task number nobody has used, out of the rows and nowhere else.

        The number is what the person says out loud - "open thirty" - and until
        21 September 2026 the next free one was found by reading the folder
        names in the workspace. It comes off `task.number` now, which is the
        column the unique index is on, so two creates in the same instant
        cannot both keep it: the second insert is refused and its caller asks
        again. A step has no number of this kind and is never counted here.
        """
        top = tables.Task.objects.aggregate(top=Max("number"))["top"]
        return int(top if top is not None else 0) + 1

    def create_chat(self, *, id: str | None = None, title: str | None = None,
                    state: str = "live", pinned: bool = False, unread: bool = False,
                    last_spoke: float | None = None,
                    last_activity: float | None = None,
                    created_at: float | None = None) -> Chat:
        """A new chat, owned by nothing. Both clocks start now unless told otherwise.

        `id` is given rather than made when the conversation already has one
        everything else calls it by: the id in the page's markup, the folder
        anything attached in it was stored under, the id a turn was written
        against. One conversation means one identity for it.

        `last_activity` follows `last_spoke` when it is not given, so a chat
        taken in from somewhere else - the move onto this model, a branch -
        lands in the list where its own history says it belongs rather than at
        the top of it.
        """
        now = time.time()
        spoke = last_spoke if last_spoke is not None else now
        row = Chat(id=id or _new_id("chat"), title=title,
                   state=_one_of(state, CHAT_STATES, "a chat's state"),
                   pinned=bool(pinned), unread=bool(unread),
                   last_spoke=spoke,
                   last_activity=last_activity if last_activity is not None else spoke,
                   created_at=created_at if created_at is not None else now)
        with self._writing():
            tables.Chat.objects.create(
                id=row.id, title=_text(row.title), state=row.state, pinned=row.pinned,
                unread=row.unread, last_spoke=row.last_spoke,
                last_activity=row.last_activity, created_at=row.created_at)
        return row

    def create_run(self, title: str, *, id: str | None = None, brief: str = "",
                   agent: str = "claude", model: str = "", actual_model: str = "",
                   workspace: str = "", policy: str = "auto", state: str = "running",
                   phase: str = "", detail: str = "", archived: bool = False,
                   pinned: bool = False,
                   parent_run_id: str | None = None, question: str | None = None,
                   branch: str | None = None, worktree: str | None = None,
                   exit_code: int | None = None, cost_usd: float | None = None,
                   started_at: float | None = None, updated_at: float | None = None,
                   ended_at: float | None = None, kind: str = "") -> Run:
        """A new run, owned by nothing.

        `parent_run_id` is the only place one of the five objects points at
        another, and it says this run is a sub-agent inside that one. Raises
        `Refused` when the parent named is not a run that is here.

        `id` is given rather than made when the run already has a name
        everything else on this machine calls it by: a crewmate's id, the id
        the one program gave a run of its own, the id Claude Code gave a
        sub-agent. One kind of running work means one identity for it, so the
        register keeps the name the rest of the world uses instead of minting a
        second one nothing could join on. Left out, an id is made here.
        """
        now = time.time()
        row = Run(id=id or _new_id("run"), parent_run_id=parent_run_id, title=title,
                  brief=brief, agent=_one_of(agent, AGENTS, "an agent"),
                  model=model, actual_model=actual_model,
                  workspace=workspace,
                  policy=_one_of(policy, POLICIES, "a policy"),
                  state=_one_of(state, RUN_STATES, "a run's state"),
                  phase=phase, detail=detail, archived=bool(archived),
                  pinned=bool(pinned), question=question, branch=branch, worktree=worktree,
                  exit_code=exit_code, cost_usd=cost_usd,
                  started_at=started_at if started_at is not None else now,
                  updated_at=updated_at if updated_at is not None else now,
                  ended_at=ended_at, kind=_one_of(kind, RUN_KINDS, "a run's kind"))
        with self._writing():
            if parent_run_id is not None and not self._there("run", parent_run_id):
                raise Refused(f"there is no run {parent_run_id!r} to be a sub-agent of")
            tables.Run.objects.create(
                id=row.id, parent_run_id=row.parent_run_id, title=_text(row.title),
                brief=_text(row.brief), agent=row.agent, workspace=_text(row.workspace),
                model=row.model, actual_model=row.actual_model,
                policy=row.policy, state=row.state, phase=_text(row.phase),
                detail=_text(row.detail), archived=row.archived, pinned=row.pinned,
                question=_text(row.question), branch=_text(row.branch),
                worktree=_text(row.worktree), exit_code=row.exit_code,
                cost_usd=row.cost_usd, started_at=row.started_at,
                updated_at=row.updated_at, ended_at=row.ended_at, kind=row.kind)
        return row

    def create_artifact(self, kind: str, title: str, *, id: str | None = None,
                        path: str | None = None,
                        mime: str | None = None, head_version: int = 1,
                        pinned: bool = False,
                        created_at: float | None = None) -> Artifact:
        """A new artifact, owned by nothing. Its bodies go in `add_version`.

        `id` is given rather than made when the thing already has a number the
        person says out loud. A card is `card-37` because 37 is what they ask
        for it by, and that number came from the screen history this model was
        migrated from, so a card kept its name across the move.
        """
        row = Artifact(id=id or _new_id("artifact"),
                       kind=_one_of(kind, ARTIFACT_KINDS, "an artifact's kind"),
                       title=title, path=path, mime=mime, head_version=head_version,
                       pinned=bool(pinned),
                       created_at=created_at if created_at is not None else time.time())
        with self._writing():
            tables.Artifact.objects.create(
                id=row.id, kind=row.kind, title=_text(row.title), path=_text(row.path),
                mime=_text(row.mime), head_version=row.head_version, pinned=row.pinned,
                created_at=row.created_at)
        return row
