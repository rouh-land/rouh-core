"""Who owns what, and the one operation that changes it.

`objects.py` holds the five things and the one link table; this is where the
rest of Rouh reaches them. Step five is the step that turned the other four
tables on, so everything here is about the same two sentences:

**An orphan is legal and is the default.** A run, a chat, a task and an
artifact are each made on their own, owned by nothing, and that is not a
half-made state to be tidied up later. It is what most of them stay.

**Attaching is one operation, for every pair the ranking allows.** There is no
"file a chat", "move a run under a task" and "put a card in a project": there
is `objects.attach`, one upsert against the partial unique index, and this
module is the thin layer that decides what a person may be offered, not what
the database will take. The ranking - project > task > chat > run > artifact -
is enforced in `objects.py`, by Python and by a CHECK constraint, and an
illegal pair is refused there rather than filtered out here.

What the interface can ask for
------------------------------

`snapshot` is the whole of what the page is told: the tasks, the projects, and
the workspaces and policies a new run may be started with. `under` is what one
object owns, walked down the ranking, which is how attaching a run to a task
moves its diff, its artifacts and its cost under that task without anything
being copied anywhere: they were the run's all along, and the run is now the
task's.

Where the rows come from
------------------------

The database is the source of truth, and each of the five has exactly one
writer:

* a **project** and a **chat** are rows of their own, written by
  `conversations.py`, which is where the conversations have lived since step
  three. Nothing is mirrored into them from anywhere and nothing here writes
  one;
* a numbered **task** is a folder in the person's workspace taken in as a row,
  as `task-30`, because 30 is what the person says out loud - and written back
  out from that row, which is the direction that matters;
* a **run** is `starting.py`'s, and an **artifact** is `artifacts.py`'s.

`ensure_task` in `artifacts.py` is what makes a task row, called rather than
written again here: step four already had to make those rows so that a card
filed into a folder had an owner, and a second way of making them would be a
second identity for the same thing, which is the whole problem this model
exists to be rid of.

`sync` is the tasks alone now, and is cheap enough to call whenever the page is
told about them. It never takes an owner away that a person gave.

A task made here is a task like any other: `new_task` goes through
`objecttree.create`, so it takes the next number, has a folder written out of
its row, and is then filed into a project by the model. It used to be a row
with none of that, on the reasoning that the task browser would not show it;
the browser shows every task row there is, so what that really made was a line
nothing could open and nothing could move.

Where each part is
------------------

This module is what the rest of Rouh imports; each subject is a module of its own behind it, and none of
them imports this one.

* `owning_store` - the one open store, the workspace, and `sync`.
* `owning_describing` - an object as a line, its owner, and what is under it.
* `owning_making` - `new_task`, `make` and `move`, and a subtask's folder taken in as a row.
* `owning_removing` - `plan` and `remove`, and what a deletion sweeps off the disk.
* `owning_renaming` - `rename`, in the row and in the folder.
* `owning_marks` - `pin`, and what the person has seen.
* `owning_attaching` - `attach` and `detach`, and what may be offered as an owner.
* `owning_record` - a run's diff, as the artifact it is.
* `owning_snapshot` - what the page is told, and when a piece of work is new.
"""
from __future__ import annotations

from .owning_attaching import OWNERS_FOR, attach, detach, detach_fork_into  # noqa: F401
from .owning_describing import decorate, describe, owner_of, under  # noqa: F401
from .owning_making import _take_in_step, make, move, new_task, running_in, task_at  # noqa: F401
from .owning_marks import (_tasks_under, chat_passed_runs, mark_runs_read, mark_runs_seen,  # noqa: F401
                           mark_seen, pin)
from .owning_record import record_diff  # noqa: F401
from .owning_removing import KEEP, WORDS, _count_words, plan, remove  # noqa: F401
from .owning_renaming import rename  # noqa: F401
from .owning_snapshot import _artifact_at, _ready_at, drawn, snapshot  # noqa: F401
from .owning_store import _workspace, store, sync  # noqa: F401
