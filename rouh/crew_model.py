"""What a crewmate is: its row as an object, the words for how it is doing, and what can go wrong.

`Crewmate` is one delegated job and mirrors a row of the ``crewmates`` table; `STATUSES` is every status it can hold.
The errors every part of the crew raises are here too, with the small helpers that name a new job and read which files
it said it will touch. Every other part of the crew (`rouh/crew.py`) imports this one, and this one imports none.
"""
from __future__ import annotations

import json
import re
import shlex
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


# --------------------------------------------------------------------------------------
# Status vocabulary
# --------------------------------------------------------------------------------------

#: Every status a crewmate can hold.
#:
#: ``starting``  the window exists and the prompt has been handed over
#: ``running``   Claude Code is working
#: ``waiting``   Claude Code raised a notification: it wants a human
#: ``done``      Claude Code finished a turn (the ``Stop`` hook fired); still alive
#: ``lost``      the tmux window is gone and we never saw it finish
#: ``killed``    we stopped it on purpose
#: ``failed``    it reported a failure
STATUSES = ("starting", "running", "waiting", "done", "lost", "killed", "failed")

#: Statuses reconciliation will not overwrite.
TERMINAL_STATUSES = frozenset({"done", "lost", "killed", "failed"})


# --------------------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------------------


class CrewError(RuntimeError):
    """Anything this module refuses to do, or cannot do."""


class UnknownCrewmate(CrewError):
    """No crewmate with that id is on record."""


class TmuxError(CrewError):
    """A tmux command failed. Carries the command, exit code and stderr."""

    def __init__(self, argv: Sequence[str], returncode: int, stderr: str) -> None:
        self.argv = list(argv)
        self.returncode = returncode
        self.stderr = stderr.strip()
        super().__init__(
            f"tmux failed ({returncode}): {shlex.join(self.argv)}\n{self.stderr}"
        )


# --------------------------------------------------------------------------------------
# The record
# --------------------------------------------------------------------------------------


@dataclass
class Crewmate:
    """One delegated job. Mirrors a row of the ``crewmates`` table."""

    id: str
    title: str
    task: str
    mode: str
    status: str
    session: str
    window_name: str
    workdir: str
    repo: str | None = None
    branch: str | None = None
    is_worktree: bool = False
    window_id: str | None = None
    pane_id: str | None = None
    created_at: str = ""
    updated_at: str = ""
    started_at: str | None = None
    finished_at: str | None = None
    exit_code: int | None = None
    last_event: str | None = None
    #: Put out of the person's way in the lists, and brought back. Archiving
    #: stops the job too: see ``CrewManager.archive``. Its checkout is left
    #: alone either way.
    archived: bool = False
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def alive(self) -> bool:
        """True while the job has not ended, by its status alone.

        Not whether its process is running: a "done" job is not alive here and
        usually still sits at its prompt in its window (see ``archive``).
        """
        return self.status not in TERMINAL_STATUSES

    @property
    def workdir_path(self) -> Path:
        return Path(self.workdir)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    # The web layer reads a result as if it were a JSON object, so a crewmate answers
    # to both `mate.status` and `mate.get("status")`. Fields it does not have, such as
    # "detail", come back as the default rather than raising.
    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)

    def __getitem__(self, key: str) -> Any:
        try:
            return getattr(self, key)
        except AttributeError:
            raise KeyError(key) from None

    def keys(self) -> Iterable[str]:
        return self.as_dict().keys()

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "Crewmate":
        """One crewmate from a ``crewmates`` row, as a mapping of its columns."""
        data = dict(row)
        data["is_worktree"] = bool(data["is_worktree"])
        data["archived"] = bool(data.get("archived"))
        data["meta"] = json.loads(data["meta"] or "{}")
        return cls(**data)


# --------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------


def _new_id() -> str:
    return uuid.uuid4().hex[:8]


_SLUG_STRIP = re.compile(r"[^a-z0-9]+")


def slugify(text: str, *, words: int = 4, max_len: int = 32) -> str:
    """Turn a task sentence into something safe for a branch and a tmux window name.

    Only lowercase letters, digits and single dashes survive, so the result can never
    carry a tmux target character (``:`` or ``.``) or a git refname character.
    """
    cleaned = _SLUG_STRIP.sub(" ", text.lower()).split()
    slug = "-".join(cleaned[:words])[:max_len].strip("-")
    return slug or "task"


def _expects(given: Any) -> set[str]:
    """The files a job declared, as plain relative paths inside its checkout."""
    if isinstance(given, str):
        given = given.replace(",", " ").split()
    if not given:
        return set()
    out = set()
    for item in given:
        path = str(item or "").strip().strip("/")
        if path and ".." not in path.split("/"):
            out.add(path)
    return set(sorted(out)[:40])
