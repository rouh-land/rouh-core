"""A row of the five tables, and of the ones beside them, read and made into its object.

- a row as the object it stands for (`_project`, `_task`, ... `_link`), and the columns each is read with;
- `read_once`, inside which the store answers from one read of each table, and `holding` and `held`, inside
  which a small read is asked once for each key. What they have read is kept in `_READ_NOW` and `_HELD`, and
  every part of the store asks those two and no copy of them;
- a raw query's rows (`_rows`), and a LIMIT as this store reads one (`_limit`, `_cut`).

Nothing here writes. The store itself is `rouh/objects.py`.
"""
from __future__ import annotations

import contextlib
import contextvars
from collections.abc import Callable, Sequence

from django.db import connection

from .models import objects as tables
from .models.objects import STATE_STATUS
from .objects_types import Artifact, ArtifactVersion, Chat, Link, Message, Project, Run, Task


def _project(row) -> Project:
    return Project(id=row["id"], number=row["number"], slug=row["slug"],
                   title=row["title"], status=row["status"], folder=row["folder"],
                   pinned=bool(row["pinned"]),
                   created_at=row["created_at"], updated_at=row["updated_at"],
                   description=row["description"] or "",
                   color=row.get("color") or "")


#: A task's columns but its meta, which every ordinary read of a task leaves out: it is
#: read on its own (`task_meta`, `task_metas`), and the list of tasks is read far more often
#: than any task's steps and arrows.
_TASK_COLUMNS = tuple(f.attname for f in tables.Task._meta.concrete_fields if f.name != "meta")


def _vals(rows):
    """`.values()`, without a task's meta."""
    return rows.values(*_TASK_COLUMNS) if rows.model is tables.Task else rows.values()


def _task(row) -> Task:
    return Task(id=row["id"], number=row["number"], slug=row["slug"], title=row["title"],
                state=row["state"], folder=row["folder"], pinned=bool(row["pinned"]),
                created_at=row["created_at"], updated_at=row["updated_at"],
                closed_at=row["closed_at"], seen_at=row["seen_at"] or 0.0,
                archived_at=row.get("archived_at"), summary=row.get("summary") or "",
                status=row.get("status") or STATE_STATUS.get(row["state"], "not-started"),
                icon=row.get("icon") or "")


def _chat(row) -> Chat:
    return Chat(id=row["id"], title=row["title"], state=row["state"],
                pinned=bool(row["pinned"]), unread=bool(row["unread"]),
                last_spoke=row["last_spoke"], last_activity=row["last_activity"],
                created_at=row["created_at"])


def _run(row) -> Run:
    return Run(id=row["id"], parent_run_id=row["parent_run_id"], title=row["title"],
               brief=row["brief"], agent=row["agent"], workspace=row["workspace"],
               policy=row["policy"], state=row["state"], phase=row["phase"],
               detail=row["detail"], archived=bool(row["archived"]),
               pinned=bool(row["pinned"]), question=row["question"],
               branch=row["branch"], worktree=row["worktree"], exit_code=row["exit_code"],
               cost_usd=row["cost_usd"], started_at=row["started_at"],
               updated_at=row["updated_at"], ended_at=row["ended_at"],
               seen_at=row["seen_at"] or 0.0, summary=row.get("summary") or "",
               kind=row.get("kind") or "", model=row.get("model") or "",
               actual_model=row.get("actual_model") or "",
               read_at=row.get("read_at") or 0.0, outdated=row.get("outdated") or "",
               by_hand=row.get("by_hand") or "")


def _artifact(row) -> Artifact:
    return Artifact(id=row["id"], kind=row["kind"], title=row["title"], path=row["path"],
                    mime=row["mime"], head_version=row["head_version"],
                    pinned=bool(row["pinned"]), created_at=row["created_at"])


def _message(row) -> Message:
    return Message(id=row["id"], chat_id=row["chat_id"], seq=row["seq"],
                   role=row["role"], body=row["body"])


def _version(row) -> ArtifactVersion:
    return ArtifactVersion(artifact_id=row["artifact_id"], version=row["version"],
                           body=row["body"], made_by_run=row["made_by_run"])


def _link(row) -> Link:
    return Link(id=row["id"], rel=row["rel"], src_type=row["src_type"],
                src_id=row["src_id"], dst_type=row["dst_type"], dst_id=row["dst_id"],
                created_at=row["created_at"])


#: How a row of each table becomes the object it stands for.
_OF: dict[str, Callable] = {
    "project": _project, "task": _task, "chat": _chat,
    "run": _run, "artifact": _artifact,
}

#: Inside a `read_once`, what has been read: every task and project by id, the owners of each
#: kind of child, and any other row asked for by its id. None outside one.
_READ_NOW: contextvars.ContextVar[dict | None] = contextvars.ContextVar("rouh_objects_now",
                                                                         default=None)

#: The two kinds read whole on the first ask inside a `read_once`: a few thousand rows at most,
#: one query each, where a list of chats or tasks asked for them one at a time.
_READ_WHOLE = ("task", "project")


@contextlib.contextmanager
def read_once():
    """Inside this, the store answers a task, a project, a task by its folder and an object's
    owner from one read of each table, rather than a query a call.

    The lists every tab is sent when it connects and after every change asked for the same rows
    one at a time: the sidebar's tasks and projects 305 queries, the list of chats 201, the
    decisions' count 143, each one waiting for Python's lock behind whatever else the server was
    doing, which is what made a reading behind the screen slow (29 November 2026). For reading
    only: a write through the store inside one empties what it read, and a write anywhere else
    is not seen until the block ends.
    """
    if _READ_NOW.get() is not None:
        yield
        return
    token = _READ_NOW.set({})
    try:
        yield
    finally:
        _READ_NOW.reset(token)


#: Inside a `holding`, every answer `held` was asked for, by its key. None outside one.
_HELD: contextvars.ContextVar[dict | None] = contextvars.ContextVar("rouh_objects_held", default=None)


@contextlib.contextmanager
def holding():
    """Inside this, `held` answers each key once: a small read asked for again and again by one piece of
    work (a chat's row, the fork above it, its drafts, how far it has got) is one query, not one each time.

    Unlike `read_once`, nothing is read whole: only what is asked for, by the key it is asked by. The
    panel of what a chat reads (`reading.view`) asked the same rows 70 to 150 times, and behind a chat turn
    each query waits for Python's lock several times, about 40 ms a query (1 December 2026). For reading
    only: a write inside one is not seen by what was already held."""
    if _HELD.get() is not None:
        yield
        return
    token = _HELD.set({})
    try:
        yield
    finally:
        _HELD.reset(token)


def holding_now() -> bool:
    """Whether this is inside a `holding`."""
    return _HELD.get() is not None


def held(key, read: Callable):
    """`read()`, once for each key inside a `holding`, and every time outside one. What it gives back is
    shared by everybody who asks inside the block, so it is never changed in place."""
    seen = _HELD.get()
    if seen is None:
        return read()
    if key not in seen:
        seen[key] = read()
    return seen[key]


def _seen_one(seen: dict, kind: str, obj_id: str):
    if kind in _READ_WHOLE:
        if kind not in seen:
            seen[kind] = {r["id"]: r for r in _vals(_TABLE[kind].objects.all())}
        row = seen[kind].get(obj_id)
        return dict(row) if row is not None else None
    key = (kind, obj_id)
    if key not in seen:
        seen[key] = _vals(_TABLE[kind].objects.filter(id=obj_id)).first()
    row = seen[key]
    return dict(row) if row is not None else None


def _seen_folders(seen: dict, kind: str) -> dict:
    """Each folder's row as `by_folder` picks it: the newest made, then by folder and id."""
    key = ("folders", kind)
    if key not in seen:
        _seen_one(seen, kind, "")
        out: dict = {}
        for row in sorted(seen[kind].values(),
                          key=lambda r: (-(r.get("created_at") or 0), r.get("folder") or "",
                                         r["id"])):
            folder = row.get("folder") or ""
            if folder and folder not in out:
                out[folder] = row
        seen[key] = out
    return seen[key]


#: The model behind each of the five, and behind the two children and the link.
_TABLE: dict[str, type] = {
    "project": tables.Project, "task": tables.Task, "chat": tables.Chat,
    "run": tables.Run, "artifact": tables.Artifact,
}

#: The columns of a version row, under the names `_version` reads. The model
#: calls the run that wrote it `made_by_run_id`, because it is a foreign key to
#: a run; the column and every caller call it `made_by_run`.
_VERSION_COLUMNS = ("artifact_id", "version", "body", "made_by_run_id")

#: The columns of the content index a caller is ever handed. `search` is the
#: database's own vector of the body and is nobody's business but the query's.
_CONTENT_COLUMNS = ("object_id", "path", "sha256", "bytes", "modified", "body", "indexed_at")


def _version_of(values: dict) -> ArtifactVersion:
    return ArtifactVersion(artifact_id=values["artifact_id"], version=values["version"],
                           body=values["body"], made_by_run=values["made_by_run_id"])


def _rows(sql: str, params: Sequence = ()) -> list[dict]:
    """A raw query's rows, as dictionaries keyed by column name."""
    with connection.cursor() as cur:
        cur.execute(sql, list(params))
        names = [column[0] for column in cur.description]
        return [dict(zip(names, row)) for row in cur.fetchall()]


def _limit(limit) -> int | None:
    """A LIMIT as SQLite read one: nothing, or a negative number, is no limit."""
    if limit is None:
        return None
    limit = int(limit)
    return None if limit < 0 else limit


def _cut(queryset, limit):
    """A queryset with a LIMIT on it, or without one when there is none."""
    top = _limit(limit)
    return queryset if top is None else queryset[:top]

#: The order a list of projects or tasks comes back in: newest first, and
#: among rows made in the same instant - the whole workspace was taken in at
#: one moment - parent folders before the folders inside them. Every list here
#: ends on a column that cannot tie, the id at the last: SQLite broke a tie by
#: the order the rows were written in, which PostgreSQL has no notion of, and
#: a list that shuffled itself between two reads would move rows under a
#: person's finger. For projects and tasks the folder gives the order SQLite
#: gave, on every tie in the server's own rows.
_NEWEST_NESTED = ("-created_at", "folder", "id")
