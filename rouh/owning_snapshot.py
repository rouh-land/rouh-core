"""What the page is told about the tasks: every task and step as the rail draws it, and what is new.

`snapshot` is the whole of it and `drawn` only the tasks asked for, both drawn by `_TaskSnapshot`. Above
them is when a piece of work finished (`_artifact_at`, `_ready_at`), which is what a red dot is read from.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Any, Iterable, Mapping

from . import answering, objects, waiting
from .owning_attaching import OWNERS_FOR
from .owning_describing import owner_of
from .owning_store import MAX_STEPS_DEEP, _workspace, store, sync

log = logging.getLogger("rouh.owning")


# ---------------------------------------------------------------------------
# When a piece of work finished, and whether anybody has seen that it did
# ---------------------------------------------------------------------------
#
# Petar, 22 September 2026: "we should consider what counts as new with regards
# to tasks. I believe when a task is completed - the artifact done and ready to
# display, that's when a task/step is ready."
#
# So that is what "new" is here, and nothing else is. A task or a step is new
# from the moment **its artifact is ready to display** until the person opens
# it, and `task.seen_at` is the other half of that sentence: the moment they
# last did. Neither half is a guess about attention - nothing here counts a row
# as seen because it was drawn on a screen - because a dot that clears itself
# while you are looking somewhere else is the dot Petar already has.
#
# A third thing bounds both halves: nothing that finished before the person
# had an account is new (`objects.news_since`). A mark of 0 means "never
# opened", and on the first day that is true of the whole workspace they were
# given, which is how a new user's first screen came to carry a red dot for
# fifty-one tasks before they had pressed anything.


#: The files that are a finished artifact: the page a person reads. `step.md`
#: is one because a step Rouh files as plain text has no built page and is
#: drawn from that file (`steps.py`, `canvasStep` in static/app.js).
#:
#: What is deliberately not here is every other file in the folder.
#: `.object.json` and `AGENTS.md` are Rouh's own bookkeeping and
#: are rewritten whenever a row and its folder disagree
#: (`conversations.write_out`), so counting them would mark a task finished
#: every time Rouh tidied up after itself.
STEP_FILE = "step.md"


def _artifact_at(root: str, folder: str) -> tuple[str, float, float]:
    """One folder, in one scan: its page, when that page was ready, when
    anything in it last changed.

    The page is `index.html` where there is one, the only other `.html` where
    there is exactly one - the early tasks named a page after themselves and
    there is no ambiguity about which it is - and `step.md` otherwise.

    The two clocks are not the same question and are deliberately not one
    number. **Ready** is when the artifact was last written, and is the only
    thing a dot is ever compared against. **Changed** is when anything at all
    in the folder moved, and is only ever an order: the list puts the work
    somebody touched last at the top, and an edit to a note is a touch.
    """
    from . import objecttree

    if not root or not folder:
        return "", 0.0, 0.0
    here = os.path.join(root, folder)
    pages_here: list[tuple[str, float]] = []
    step_at = 0.0
    changed = 0.0
    try:
        with os.scandir(here) as entries:
            for entry in entries:
                try:
                    if not entry.is_file():
                        continue
                    when = entry.stat().st_mtime
                except OSError:
                    continue
                # Not the folder's own date nor the files that say how it is
                # organised: a rename or a move is not a change to the work
                # (`objecttree.ORGANISING`).
                if entry.name not in objecttree.ORGANISING:
                    changed = max(changed, when)
                low = entry.name.lower()
                if low.endswith(".html"):
                    pages_here.append((entry.name, when))
                elif low == STEP_FILE:
                    step_at = when
    except OSError:
        return "", 0.0, 0.0
    pages_here.sort()
    page, ready = "", 0.0
    for name, when in pages_here:
        if name.lower() == "index.html":
            page, ready = name, when
            break
    if not page and len(pages_here) == 1:
        page, ready = pages_here[0]
    if not page and step_at:
        page, ready = STEP_FILE, step_at
    return (f"{folder}/{page}" if page else ""), ready, changed


def _ready_at(row: objects.Task, artifact: float) -> float:
    """When this task or step last finished, or 0 for one that never has.

    Two ways a thing finishes and both count, and this is where the red dot's
    two meanings become one number.

    A task **stops**: `objects.STOPPED` says what that is - waiting, or done -
    and it is the rule the rail's dot has counted by since 22 September 2026.
    A step never stops in that sense. It has no state of its own worth the
    name, because it is the record of work already done, so what finishes it
    is **its artifact being written**: the moment its page is ready to display
    is the moment there is something to go and read.

    Both come back as one clock, so both are compared against `seen_at` the
    same way. That matters for the second half of what a person does with
    these: a page rewritten after they read it is new again, and a flag could
    not say so.

    **The stop is `closed_at` and nothing else.** It used to fall back to
    `updated_at`, then `created_at`, and neither is a stop: `updated_at` is
    rewritten on every row whenever the workspace's map grows
    (`objecttree.import_map`), so on 24 September 2026 at 02:35 fourteen
    waiting and done tasks Petar had cleared the afternoon before were lit
    again with nothing having happened to any of them; and `created_at` made
    every task that came in already waiting or done look as though it had
    stopped the moment it was read. A task with no `closed_at` has not
    stopped in front of Rouh, and only its page can make it new.
    """
    when = float(artifact or 0.0)
    if row.state in objects.STOPPED.get("task", ()) and row.closed_at:
        when = max(when, float(row.closed_at))
    return when


# ---------------------------------------------------------------------------
# What the page is told
# ---------------------------------------------------------------------------


_LEADING_NUMBER = re.compile(r"\d+(?:-\d+)*")


def _step_number(slug: str, above: str) -> str:
    """What a step is called on its line: `19-04` out of `19-04.packages`, and
    the whole of where it is when its folder says less than that.

    A step has no `number` of its own - step numbers repeat across the
    workspace and `task.number` is unique - so the name is where it is. The
    rail lists every task and every step on one flat line each (Petar, 23
    September 2026), so the number is the only thing on the line that says
    what a row is inside, and it has to say all of it. Most folders already
    do: `56-01.garden-shed-plans` is step 01 of task 56, and `56-01-01` is a
    step of that. The older ones say only their own place - `01-store-
    extraction` inside task 4, `02.parts-manuals` inside task 1 - and
    on a flat list "01" is a row of nothing, so the number of what holds it
    goes in front: `04-01`, `01-02`, and `01-02-01` under that.

    `above` is the holder's number as it is written in a folder name, two
    digits for a task. A folder with no number at all has none here either.
    The task browser keeps its own rule (`objectindex._step_number`), because
    there a step is drawn under its task and says only its own place.
    """
    head = _LEADING_NUMBER.match(str(slug or ""))
    own = head.group(0) if head else ""
    if not own or not above or own.startswith(above + "-"):
        return own
    return f"{above}-{own}"


class _TaskSnapshot:
    """The task tree and disk facts for one snapshot, never shared between calls."""

    def __init__(self, st: objects.ObjectStore) -> None:
        self.root = _workspace()
        self.rows = {t.id: t for t in st.list_tasks(limit=None)}
        self.since = objects.news_since()
        # What the person is called, which is what a waiting task's notes call
        # them when they say what it waits on them for (`waiting.names_of`).
        self.names = _names()
        # The tree, from the `owns` links: a step of a task is a task row owned by
        # a task, and that is the whole of what tells the two apart.
        self.under: dict[str, list[str]] = {}
        self.held_by: dict[str, str] = {}
        for src_type, src_id, dst_type, dst_id in st.owns_edges():
            if dst_type in objects.NESTS:
                self.under.setdefault(src_id, []).append(dst_id)
                self.held_by[dst_id] = src_id

        # The work, and not the steps of it, **at the top of the list**. A step is
        # drawn under the task that owns it instead, since 22 September 2026: it
        # has a dot of its own and there is nowhere else for that dot to be. It is
        # still kept out of `tasks` itself, because the owner dialog and the Start
        # box are drawn from that list and a picker offering two hundred steps
        # under the name of their folders is a picker nobody can use.
        #
        # What tells a step from a task is **being owned by a task**, not having no
        # number. It was the number until now, and that quietly took the loose
        # tasks with it: `new_task` makes one with no number and no folder on
        # purpose - "a task of its own, in no project" - so every task made with
        # New task was filtered out here and never appeared on the list the button
        # sits at the head of. Making something and watching nothing happen is the
        # whole of that bug.
        steps = {ident for ident, owner in self.held_by.items()
                 if self.rows.get(owner) is not None and ident in self.rows}
        # An archived task or step is not on this list, nor in the pickers drawn
        # from it: it is kept in the task browser's Archive, and under Archived on
        # its task's page (`archiving.py`). Its rows stay in `rows`, so a step of
        # an archived task is still known to be a step and is never mistaken for
        # a task of its own.
        self.hidden = {t.id for t in self.rows.values() if t.archived_at is not None}
        self.top = [t for t in self.rows.values()
                    if (t.number is not None or t.id not in steps) and t.id not in self.hidden]
        self.top_ids = {t.id for t in self.top}

        self.facts: dict[str, tuple[str, float, float]] = {}

    def _look(self, row: objects.Task) -> tuple[str, float, float]:
        if row.id not in self.facts:
            self.facts[row.id] = _artifact_at(self.root, row.folder)
        return self.facts[row.id]

    def _draw(self, row: objects.Task, depth: int, above: str = "") -> dict:
        """One task or step as the rail draws it, with whatever is under it.

        `new` is this row's own and nobody else's. The rail draws every task
        and every step as a line of its own, each with its own dot, and
        clears the one that was opened.

        `above` is the number of what holds this row, as a folder writes it,
        which is what a step's own number is written after (`_step_number`).
        """
        page, artifact, changed = self._look(row)
        ready = _ready_at(row, artifact)
        if depth:
            step = _step_number(row.slug or os.path.basename(row.folder or ""),
                                above)
            inside = step
        else:
            step = ""
            inside = f"{row.number:02d}" if row.number is not None else ""
        kids = [self._draw(self.rows[k], depth + 1, inside) for k in self.under.get(row.id, [])
                if k in self.rows and k not in self.top_ids and k not in self.hidden
                and depth < MAX_STEPS_DEEP]
        kids.sort(key=lambda k: -k["changed_at"])
        # When it was last worked on: its folder, its artifact or its stop,
        # and when it was made. **Never `updated_at`.** That is bookkeeping,
        # written on every row at once whenever the workspace's map grows
        # (`objecttree.import_map`), and read as a touch it put every task
        # the map knew at the top of the list in one tie and buried the ones
        # made since beneath them: on 24 September 2026 the seven red dots
        # of the night's work were the bottom rows of 253, under 245 rows
        # all "touched" at 02:35:07 when nothing had happened to any of them.
        # Petar: "at the very bottom I have the red dots on the new stuff we
        # did." The same rule, and the same reason, as `_ready_at` above.
        own = max(changed, ready, float(row.created_at or 0.0))
        moved = max([own] + [k["changed_at"] for k in kids])
        # What it is waiting on the person for, in its own notes' words: the
        # tooltip of the question mark on a waiting task's row in the rail
        # (`askMark`), and the same line the task browser writes under it
        # (`waiting.py`). Read only for a waiting row, which is a handful of
        # files, never all of them. The question as its meta puts it comes
        # first, and an answer already sent from the task's page takes the
        # mark off: it is waiting on the job that took the answer in now, not
        # on the person (`answering.py`). So does a question they dismissed.
        line, answered = "", None
        if row.state == "waiting":
            _question, _notes, line = answering.asked_of(self.root, row.folder or "", self.names)
            answered = answering.answers_to({row.id: line}).get(row.id)
        return {
            "id": row.id,
            "number": row.number,
            "step": step,
            "title": row.title,
            "state": row.state,
            "folder": row.folder,
            "pinned": bool(row.pinned),
            # Where its artifact is, so a press opens the finished thing
            # rather than a page listing it.
            "page": page,
            # `new` is this row's own: it has finished - stopped, or its
            # artifact written - since the person last looked at it, and
            # since they had an account at all.
            "new": ready > max(float(row.seen_at or 0.0), self.since),
            # And the plain mark beside it, which is what the rest of the page
            # already reads: whether they have looked at this at all since it
            # last stopped.
            "seen": bool(row.seen_at),
            "changed_at": moved,
            # And when this row itself last moved, not counting what is
            # under it, which is what the rail orders its flat list by: a step
            # written a minute ago is the line at the top, and the task that
            # holds it stays where its own last change puts it.
            "touched_at": own,
            # The clock Search ranks and dates it by (`finding.py`), so the row the page finds by
            # itself stands where the whole answer puts it (`findHeld`).
            "worked_at": round(float(row.updated_at or row.created_at or 0)),
            # "" when it is not waiting, or its notes do not say what for.
            "asks": line,
            # What the person answered it, when they have and the job that
            # takes it in has not landed yet: "" otherwise.
            "answered": answered.answer if answered else "",
            # They closed its question without answering: it asks nothing of
            # them now, and nothing was sent anywhere.
            "dismissed": bool(answered and not answered.answer),
            "steps": kids,
        }

    def assemble(self) -> tuple[list[dict], dict[str, bool]]:
        drawn = [self._draw(t, 0) for t in self.top]
        for one in drawn:
            one["owned_by"] = owner_of("task", one["id"])
        # Petar, 22 September 2026: "the tasks and subtasks should be sorted by
        # latest being done/edited/modified/expanded." So the order is when the
        # work last moved, and a task counts whatever moved under it: filing a new
        # step into task 45 is task 45 being worked on, and a list that left it
        # where its own folder's date put it would bury the thing that just
        # happened. The pin is still over the top of this, on the page, where
        # every other list of the rail's puts it.
        drawn.sort(key=lambda t: -t["changed_at"])

        # A project shows a dot when anything under it is unseen, however deep:
        # project dot, task dot, step dot, which is the trail that was missing.
        # Walked here rather than on the page because the page has the tasks and
        # not the shape of the tree above them.
        unseen_under: dict[str, bool] = {}
        for one in drawn:
            if not _has_new(one):
                continue
            at = self.held_by.get(one["id"])
            seen_guard = 0
            while at and seen_guard < 20:
                if unseen_under.get(at):
                    break
                unseen_under[at] = True
                at = self.held_by.get(at)
                seen_guard += 1

        return drawn, unseen_under


def snapshot() -> dict:
    """The tasks, their steps, the projects, and what a new run may be started
    with.

    One message rather than four, for the same reason the chats and their
    folders are one: the page draws them together and half of it is not a
    picture of anything.
    """
    from . import starting

    sync()
    st = store()
    if st is None:
        return {"tasks": [], "projects": [], "workspaces": [], "policies": [],
                "owners_for": {}}
    from . import taskmeta

    # Every task, project and owner from one read of each, and every meta from one: this is
    # sent to every tab on every connect and after every change, and was 305 queries a time,
    # one task's owner and one project at a time (29 November 2026).
    with objects.read_once(), taskmeta.read_once():
        drawn, unseen_under = _TaskSnapshot(st).assemble()
        projects = st.list_projects(limit=200)

    return {
        # `pinned` is on every row because the rail draws the pinned ones
        # first and puts the mark on them, and because the row menu has to
        # know whether its first item reads Pin or Un-pin.
        # `seen` is the other mark, and both dots are drawn from it: whether
        # the person has looked at this task since it stopped. A flag rather
        # than the clock behind it, because the question the page asks of it
        # is "is there anything here I have not seen". `new` beside it is the
        # same question asked of this row's artifact as well, which is what a
        # step has instead of stopping.
        "tasks": drawn,
        # `folder` is what tells the two kinds of project apart: one of the
        # person's own projects for chats is a row and nothing else, and a
        # project of the workspace is a folder in the tree.
        "projects": [{"id": p.id, "title": p.title, "folder": p.folder,
                      "pinned": bool(p.pinned),
                      "new": bool(unseen_under.get(p.id))}
                     for p in projects],
        "workspaces": starting.workspaces(),
        "policies": list(objects.POLICIES),
        # The ranking itself, so the page has no copy of it to fall behind.
        # Generated from `objects.RANK`, which is where it lives.
        "owners_for": {kind: list(kinds) for kind, kinds in OWNERS_FOR.items()},
    }


def drawn(ids: Iterable[str]) -> dict[str, dict]:
    """These tasks and steps as `snapshot` draws them, each with its steps, by id; one that is archived or not
    there is left out. Only these are read off the disk (`rouh/activelist.py`)."""
    st = store()
    wanted = [i for i in dict.fromkeys(ids) if i]
    if st is None or not wanted:
        return {}
    from . import taskmeta

    with objects.read_once(), taskmeta.read_once():
        snap = _TaskSnapshot(st)
        return {i: snap._draw(snap.rows[i], 0) for i in wanted if i in snap.rows and i not in snap.hidden}


def _names() -> tuple[str, ...]:
    """What the person this snapshot is for goes by: whoever is on the socket
    it is being made on (`tenancy.speaker`), or, made for no socket - a job
    finishing, a command - the install's one account. Nothing when there is
    no telling whose, which still finds "the person", "the user" and "you".

    The task browser's pages ask the same question of the request's own user,
    and both answer it with `waiting.names_of`, so a waiting task's row in the
    rail and the task browser never find two different questions in one
    task's notes. Until the two were joined up the rail read the notes with no
    name at all, and "**Waiting on Petar:** whether to start building ideas 1
    and 2 now" said nothing there for three of Petar's eleven waiting tasks.
    """
    from . import tenancy
    from .models import User

    try:
        who = tenancy.speaker() or tenancy.Tenancy().only_person()
        if who is None:
            return ()
        return waiting.names_of(User.objects.filter(pk=int(who.user_id)).first())
    except Exception:
        log.exception("could not tell whose names to read the waiting tasks with")
        return ()


def _has_new(row: Mapping[str, Any]) -> bool:
    """Whether this row or anything under it is finished and unseen."""
    if row.get("new"):
        return True
    return any(_has_new(kid) for kid in row.get("steps") or ())
