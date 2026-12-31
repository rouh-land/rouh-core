"""The five objects as Python sees them, and the rules about them that need no database.

- a row handed out as an object: `Project`, `Task`, `Chat`, `Run`, `Artifact`, the two children `Message` and
  `ArtifactVersion`, and a `Link`;
- what the store will not do, as `Refused` and its two kinds, and the checks that raise it (`_one_of`, `_kind`);
- `UNSET`, which is "leave this column alone" where `None` is "empty it";
- which type may own which (`may_own`), what each reference joins (`REF_ENDS`), what stopping is (`STOPPED`).

What the five are, and why, is said at the top of `rouh/objects.py`.
"""
from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from .models.objects import KINDS, NESTS, RANK


#: What each reference joins, checked before it is written. `about` is the wide
#: one on purpose: anything may be about a task, including another task.
REF_ENDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "made": (("run",), ("artifact",)),
    "from": (("run",), ("chat",)),
    "about": (KINDS, ("task",)),
}

#: What **stopping** is, per type, and it is the whole of what the red dot on
#: the three tabs of the rail means: the thing is not working any more and it
#: is the person's turn. Finished, ended badly, and stopped to ask a question
#: are all of them, because all three are something to go and look at; only
#: work actually going on is left out.
#:
#: A task's `open` and a run's `running` are the two that are not here, and
#: that is the point. The dot used to be on while a job ran, which is the one
#: moment there is nothing for anybody to do about it.
STOPPED: dict[str, tuple[str, ...]] = {
    "task": ("waiting", "done"),
    "run": ("waiting", "conflict", "done", "failed"),
}

#: What a cascade may not take: a set of (type, id) pairs, or None for the
#: ordinary case of nothing being spared. `owning.KEEP` is the only one there
#: is, and it holds General.
Keep = set[tuple[str, str]] | frozenset[tuple[str, str]] | None

#: The most objects one delete may take with it. Not a policy about how much a
#: person may delete: a stop, for a walk that has found something wrong. The
#: whole of this database on the server is a few hundred objects, so a cascade
#: of ten thousand is a ring the walk cannot see or a bug, and either way the
#: right thing is to stop and say so in the log rather than to spin.
LIMIT_CASCADE = 10000


def may_own(owner_type: str, child_type: str) -> bool:
    """Whether that pair of types is an ownership the model allows."""
    if RANK[owner_type] < RANK[child_type]:
        return True
    return owner_type == child_type and owner_type in NESTS


class Refused(ValueError):
    """The store would not do it, and the message says why.

    A ValueError because that is what the rest of Rouh raises when what it
    was handed is not a thing it can store - see `google_store.check_client_id`.
    """


class UnknownKind(Refused):
    """A type that is not one of project, task, chat, run, artifact."""


class NotDownward(Refused):
    """An ownership that does not point down the ranking.

    Which is to say a cycle waiting to happen, and the reason there is no
    cycle check anywhere in this module.
    """


class _Unset:
    """Not given: leave the column as it is, or do not filter on it."""

    __slots__ = ()

    def __repr__(self) -> str:                               # pragma: no cover
        return "UNSET"


#: The difference between "set this column to NULL" and "do not touch this
#: column", which `None` alone cannot say.
UNSET = _Unset()


@dataclass(frozen=True)
class Project:
    """A body of work. Owns whatever is filed under it, including projects.

    Owned by a project or by nothing at all. A project with no owner is what
    the person calls a group: Work and Personal are two of them, and there is
    no group object anywhere, because being at the top is the whole of what a
    group is.
    """

    id: str
    number: int | None
    slug: str
    title: str
    status: str
    folder: str
    pinned: bool
    created_at: float
    updated_at: float | None
    #: What belongs in here, in the person's own words. Written by them and
    #: read by the model that files a new task (`rouh/filing.py`).
    description: str = ""
    #: The colour the person picked, or empty for the one its place gives it.
    color: str = ""


@dataclass(frozen=True)
class Task:
    """Something that has to be done, with the number people say out loud."""

    id: str
    number: int | None
    slug: str
    title: str
    state: str
    folder: str
    pinned: bool
    created_at: float
    updated_at: float | None
    #: When it last stopped - went to waiting or done - as Rouh saw it happen
    #: (`update_task`). None for a task that has never stopped in front of
    #: Rouh, which includes one that was already waiting or done when it was
    #: taken in from the workspace.
    closed_at: float | None
    #: When the person last looked at it: after it stopped, or after its
    #: artifact was made ready to display. 0 is never, which is what a task
    #: that has done neither reads as too.
    seen_at: float = 0.0
    #: When it was archived, or None while it is live (`rouh/archiving.py`).
    archived_at: float | None = None
    #: What it is, where it stands and what is open, in 50 to 90 words, kept
    #: here and nowhere else (`rouh/taskrecord.py`), and the paragraph
    #: `_tasks.md` is generated with (`rouh/tasklist.py`).
    summary: str = ""
    #: How far along it is in the workspace's five words (`TASK_STATUSES`),
    #: of which `state` is the three-word summary. Kept here and nowhere else.
    status: str = "not-started"
    #: The picture in front of its title: one emoji, or the file name of a picture uploaded
    #: for it, or "" for none picked yet (`rouh/taskicons.py`).
    icon: str = ""


@dataclass(frozen=True)
class Chat:
    """A conversation. Its messages are its own and go when it goes.

    Two clocks, and they are two on purpose: `last_spoke` is when anything was
    last said here, and `last_activity` is when the person last used it - a
    turn, or editing the chat: a title, a project, a pin - and is what the list
    is ordered by. Opening a chat to read it moves neither. Neither expires
    anything.
    """

    id: str
    title: str | None
    state: str
    pinned: bool
    unread: bool
    last_spoke: float
    last_activity: float
    created_at: float


@dataclass(frozen=True)
class Run:
    """An agent doing something, once. `parent_run_id` is a sub-agent's parent.

    Every kind of running work is one of these since `runs.py`: a background
    worker, a run of the one program, and a sub-agent inside either of those,
    which is a run with its parent's id on it.
    """

    id: str
    parent_run_id: str | None
    title: str
    brief: str
    agent: str
    workspace: str
    policy: str
    state: str
    phase: str
    detail: str
    archived: bool
    pinned: bool
    question: str | None
    branch: str | None
    worktree: str | None
    exit_code: int | None
    cost_usd: float | None
    started_at: float
    updated_at: float | None
    ended_at: float | None
    #: When the person last looked at it after it stopped, or archived it.
    seen_at: float = 0.0
    #: What it was for, in one plain sentence, written from its brief as it
    #: starts and shown once it has finished well (`rouh/runsummary.py`).
    summary: str = ""
    #: "mutation", "everyday", or "" when nothing has said yet (`runs.kind_of`).
    kind: str = ""
    model: str = ""
    actual_model: str = ""
    #: When the person had its result in front of them, since it last stopped (`Run.read_at`).
    read_at: float = 0.0
    #: Why it is outdated in its chat, "" while it is not (`Run.outdated`).
    outdated: str = ""
    #: The person's own word on whether it stands in Active (`Run.by_hand`).
    by_hand: str = ""


@dataclass(frozen=True)
class Artifact:
    """Something a person looks at: a card, a page, a document, a diff, a file, a picture."""

    id: str
    kind: str
    title: str
    path: str | None
    mime: str | None
    head_version: int
    pinned: bool
    created_at: float


@dataclass(frozen=True)
class Message:
    """One turn in a chat. Cascades with the chat, because it is part of it."""

    id: str
    chat_id: str
    seq: int
    role: str
    body: str


@dataclass(frozen=True)
class ArtifactVersion:
    """One version of an artifact. Cascades with the artifact, for the same reason."""

    artifact_id: str
    version: int
    body: str | None
    made_by_run: str | None


@dataclass(frozen=True)
class Link:
    """One row of the link table: one relationship between two objects."""

    id: str
    rel: str
    src_type: str
    src_id: str
    dst_type: str
    dst_id: str
    created_at: float


def _new_id(kind: str) -> str:
    """An id that says what it is, the way `memory.new_chat` makes one."""
    return f"{kind}-{uuid.uuid4().hex[:12]}"


def _one_of(value: str, allowed: tuple[str, ...], what: str) -> str:
    if value not in allowed:
        raise Refused(f"{what} is one of {', '.join(allowed)}, and not {value!r}")
    return value


def _kind(value: str, what: str = "an object type") -> str:
    if value not in RANK:
        raise UnknownKind(f"{what} is one of {', '.join(KINDS)}, and not {value!r}")
    return value


def _text(value):
    """A piece of text PostgreSQL will store, and anything else as it is.

    PostgreSQL refuses a NUL character anywhere in a text column, and SQLite
    never minded one, so a title or a body that has always been storable -
    words read out of a file that turned out to be half binary, a line off a
    terminal - would stop being storable on the day the data moved. One
    character is given up rather than the whole write: the NUL becomes the
    replacement character, which says on the screen that something was there.
    """
    if isinstance(value, str) and "\x00" in value:
        return value.replace("\x00", "\ufffd")
    return value


def number_said(parts: Sequence[int]) -> str:
    """A task's or a subtask's number as it is written down: `62`, `62-09`, `62-09-03`."""
    parts = [int(p) for p in parts]
    return "-".join([str(parts[0])] + [f"{p:02d}" for p in parts[1:]]) if parts else ""


def _as_flag(value):
    """A pin, an unread mark or an archive as the column keeps it, leaving UNSET alone."""
    return value if isinstance(value, _Unset) else bool(value)
