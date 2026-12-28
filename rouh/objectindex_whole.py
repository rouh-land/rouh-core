"""The whole index: everything the task browser draws, as one object.

`index_data` is what the page is given. What every task and step in it needs of
the database is read once at the start (`_Read`), and then each step works on
that: the categories, each task's line (`_task_line`), its steps all the way
down (`_steps_of`), which of them was worked on last (`_latest_of`), and the
order the tasks are listed in (`_tasks_in_order`).

`objectindex` imports this module at its bottom, so callers keep reaching
`objectindex.index_data`.
"""
from __future__ import annotations

from datetime import datetime

from . import answering, archiving, objects, task_origin, taskmeta
from .objectindex_shared import (MAX_DEPTH, STATE_WORDS, _Tree, _icon_of, _own_page,
                                 _projects_in_order, _step_number, log, project_colors, stamp)

#: How near two moments are, in seconds, to be the same moment when the tasks
#: are put in order of when they were last worked on (`index_data`).
SAME_MINUTE = 60


def _worked_on(store: objects.ObjectStore, tree: _Tree) -> dict[str, float]:
    """When each task and step was last worked on, by id, as far as the
    database knows it. Its folder's date is the rest, and is read off the disk.

    When it was made; when it last stopped, which is `closed_at` and is written
    at the moment it went to waiting or done; and when something was last said
    in a conversation it holds, which is the clock the chats list is ordered by
    and moves on every message. Talking in task 45 is working on task 45. A
    conversation with nothing said in it is not counted, because a chat made
    by opening a task is opening it and not using it.

    **Never `updated_at`.** It is Rouh's bookkeeping, rewritten on every row at
    once whenever the workspace's map grows (`objecttree.import_map`), and read
    as a touch it made every task the map knew look worked on in the same
    second. These are the same clocks, for the same reasons, as the rail's
    list of tasks (`owning.snapshot`, `byTouched` in app.js), so the two lists
    agree about what was worked on last.
    """
    said = store.message_counts()
    talked = {chat.id: float(chat.last_activity or 0.0)
              for chat in store.list_chats(limit=None) if said.get(chat.id)}
    out: dict[str, float] = {}
    for task in store.list_tasks(limit=None):
        when = float(task.created_at or 0.0)
        if task.state in objects.STOPPED["task"] and task.closed_at:
            when = max(when, float(task.closed_at))
        for chat_id in tree.chats.get(task.id, ()):
            when = max(when, talked.get(chat_id, 0.0))
        out[task.id] = when
    return out


class _Read:
    """What the index is drawn from, read once for every task and step in it."""

    def __init__(self, store: objects.ObjectStore, root, names=()) -> None:
        self.root = root
        self.names = names
        self.tree = _Tree(store)
        self.now = datetime.now()
        self.worked = _worked_on(store, self.tree)
        self.tops = self.tree.tops()
        self.top_ids = {row["id"] for row in self.tops}
        # What each project is for, in the person's own words. It is a column of
        # `project` and not of the `object` view the tree is read from, so it is
        # asked for in one query of its own. The page draws it in Manage projects,
        # and the model that files a new task reads the same words
        # (`rouh/filing.py`).
        self.said = store.descriptions()
        # Each project's colour: picked by hand in Manage projects, or the one its
        # place in its column gives it (`project_colors`).
        self.picked = store.colors()
        self.colours = project_colors(self.tree, self.picked)
        # Which tasks and steps are archived, and when (`rouh/archiving.py`). An
        # archived task is still sent, marked, because the page's Archive is where
        # it is kept; an archived step of a live task is not, because its task's
        # own page is where it is kept, under Archived.
        self.kept = archiving.archived(store)
        # Who made each task or step, where it was not the person.
        self.made_by = task_origin.origins(store)
        # Every task's meta, in one read: its tags (`rouh/taskmeta.py`).
        self.metas = taskmeta.every()
        # Each task's and step's icon, in front of its title (`rouh/taskicons.py`).
        self.icons = self.tree.icons
        # The numbers each was called by before a move renumbered it, so the
        # search finds 92-08 under the 103-01 it is now (`rouh/moving.py`).
        self.before = store.numbers_before()


def index_data(store: objects.ObjectStore, root, names=(), person=None) -> dict:
    """Everything the task browser draws, as one object.

    `names` is what the person reading it is called, which is how their
    tasks' notes name them when they say what a task waits on
    (`waiting.ask_in`). `person` is who is reading it, whose "Others' tasks"
    switch it carries (`show_others`, `rouh/task_origin.py`).

    **Others' tasks and Rouh's are sent, marked.** A task or a step made for
    somebody else, or by one of Rouh's own processes, carries `made` - which
    kind, who it was for or which process, in words (`task_origin.public`) -
    and the page leaves it out of his own list until "Others' tasks" or "Made
    by Rouh" is pressed, as it leaves the archived ones out until the Archive
    is open, unless it is pinned or waiting on him. Petar, 15 October 2026:
    "I don't want those to pollute my workspace. Maybe like a toggle similar
    to Archive?", and 16 October 2026: "Whatever any process is doing should
    be created without me being the gate. I just don't want to see it by
    default in the task browser."

    Every project inside a column is a category, however deep it is nested, so
    a project inside a project has its own button rather than its tasks
    disappearing into its parent's. Every task under a project is a task on the
    board; everything under a task is one of its steps.

    **Only tasks are in it.** What a task holds that is not a task - its
    chats, its runs, its cards, the pages it built - is not sent, so the page
    has nothing to hang under a task but its steps. Until 24 September 2026 a
    task's chats, runs and cards were lines under it here as well, and a task
    with none of those and no steps still had an arrow when it had built more
    than one page. Petar: "a task in the task browser should have a chevron and
    subitems only if they are tasks. don't display artifacts, chats or any of
    that." Every one of them is on the task's own page, which is where a press
    on the task goes (`build_task`), so nothing left the product: it left the
    tree.

    **The task worked on last is first.** Until 24 September 2026 the tasks
    were in number order, highest first, which is what the retired page did so
    that editing an old file would not reshuffle a column. Petar asked for the
    reshuffle in as many words: "the tasks are not sorted by newest (edited,
    worked on, new content) on top." So a task goes by the last time anything
    happened to it or to any of its steps - a file in its folder written, a
    step filed, a stop, a word said in its conversation (`_worked_on`) - and
    the date on its line is that same moment, so the dates
    read newest first down every column. Two tasks last worked on in the same
    minute are in number order, which is every task nobody has touched since
    the workspace was copied onto the machine. **Organising it is not working
    on it**, since 22 October 2026: a rename, a colour, a label, a move, a pin
    or an archive changes no clock read here (`objecttree.ORGANISING`).
    """
    read = _Read(store, root, names)
    sides = [{"id": row["id"], "name": row["title"]} for row in read.tops]
    cats = _categories(read)
    tasks = _tasks_in_order(read)
    show = bool(person is not None and task_origin.showing(person.user_id, person.org_id))
    fallback = _fallback(store)
    # What the person approved for demo mode, by number, for Shown in demo and its dots
    # (`demo.browser_marks`); and outside demo mode no demo copy at all.
    from . import demo
    from .objectindex_write import saved_view

    marks = demo.browser_marks(person)
    if not marks["demo"]:
        tasks = demo.hide_copies(tasks)
    return {"sides": sides, "categories": cats, "tasks": tasks, "show_others": show,
            # The view Save view kept for this person, which the page opens on.
            "saved_view": saved_view(person), "fallback": fallback, "demo": marks}


def _categories(read: _Read) -> list[dict]:
    """Every project inside a column, which is a button of the page, in the page's order."""
    return [{"id": row["id"], "name": row["title"], "side": side,
             "color": read.colours[row["id"]],
             "picked": read.picked.get(row["id"], ""),
             "description": read.said.get(row["id"], "")}
            for row, side in _projects_in_order(read.tree)]


def _steps_of(read: _Read, row, depth: int, whole: bool = False) -> tuple[list[dict], float]:
    """One object's steps, newest first, each with its own steps inside
    it, and when the one of them worked on last was worked on. `whole`
    is an archived task's, which went into the Archive with every step it
    had, so none of them is left out."""
    out, newest = [], 0.0
    if depth > MAX_DEPTH:
        return out, newest
    for kid in read.tree.kids(row["id"], "task"):
        if kid["id"] in read.kept and not whole:
            continue
        _page, _others, when = _facts(read.root, kid.get("folder") or "")
        deeper, then = _steps_of(read, kid, depth + 1, whole)
        own = max(when, read.worked.get(kid["id"], 0.0))
        newest = max(newest, own, then)
        out.append({
            "id": kid["id"],
            "num": _step_number(kid),
            "was": read.before.get(kid["id"], []),
            "title": kid["title"] or kid["slug"] or kid["id"],
            **_icon_of(read.icons, kid),
            "href": _own_page(kid),
            # Pinned to the Control Room (`rouh/pinning.py`): a step has
            # a pin of its own on its line, as its task has on its row.
            "pinned": bool(kid.get("pinned")),
            # Made for somebody else or by a process of Rouh's
            # (`rouh/task_origin.py`), or None for his own.
            "made": task_origin.public(read.made_by.get(kid["id"])),
            # When it was itself last worked on, which is how the page
            # finds the step touched last however deep it is (`latest`).
            "at": own,
            # Its own steps, all the way down, hanging under it on the
            # page the way a chat's forks hang under it. Tasks and nothing
            # else: its pages are the first lines of the step's own page,
            # which is where a press on the step goes, and so are its
            # chats, its runs and its cards. Until 10 October 2026 they
            # were one flat list under it, a single level deep on the
            # screen whatever their depth (Petar: "make them like chats.
            # I like how I can see the branching of chats").
            "kids": deeper,
        })
    return out, newest


def _latest_of(steps: list[dict]) -> str:
    """The id of the step worked on last, at any depth, or "" for none.

    To the minute, as the tasks are ordered (`SAME_MINUTE`), and of two
    in the same minute the one numbered later: steps a single git command
    wrote all have its second, and the last of a sequence is its newest.
    """
    best, key = "", None
    stack = list(steps)
    while stack:
        one = stack.pop()
        mine = (int(one["at"] // SAME_MINUTE),
                [int(n) for n in one["num"].split("-") if n.isdigit()])
        if one["at"] and (key is None or mine > key):
            best, key = one["id"], mine
        stack.extend(one["kids"])
    return best


def _tasks_in_order(read: _Read) -> list[dict]:
    """Every task on the board, as its line says it, the one worked on last first."""
    tree = read.tree
    tasks = []
    last: dict[str, float] = {}
    for row in tree.rows.values():
        if row["type"] != "task":
            continue
        held_by = tree.owner.get(row["id"])
        # A task under a task is a step of it, and is drawn there, not here.
        if held_by is not None and tree.rows[held_by]["type"] == "task":
            continue
        line, last[row["id"]] = _task_line(read, row, held_by)
        tasks.append(line)
    # The one worked on last first, to the minute, and then the highest number
    # (see "The task worked on last is first" in `index_data`). To the minute because a
    # folder's date is to the nanosecond: every task nobody has touched since
    # the workspace was checked out onto the machine was written by one git
    # command in the same second or two, and ordered by the fraction they
    # would stand in whatever order git wrote their files in, which reads to a
    # person as no order at all.
    tasks.sort(key=lambda t: (-int(last[t["id"]] // SAME_MINUTE),
                              -(t["n"] if t["n"] is not None else -1), t["dir"]))
    return tasks


def _task_line(read: _Read, row, held_by: str | None) -> tuple[dict, float]:
    """One task as the page is sent it, with its steps in it, and when it was
    last worked on. `held_by` is the project it is filed in, or None."""
    root, tree, kept = read.root, read.tree, read.kept
    _page, _others, when = _facts(root, row.get("folder") or "")
    steps, then = _steps_of(read, row, 1, row["id"] in kept)
    last = max(when, then, read.worked.get(row["id"], 0.0))
    # Every page it and its subtasks built: off the disk and off the step
    # rows both (`places_of`). A step folder a job wrote by hand has no
    # row, and a step row can name a folder outside the task's own, and
    # either alone said "No page yet" about a task whose step held the
    # whole of what it had built.
    count = len(_page_files(root, places_of(
        root, row.get("folder") or "",
        [kid.get("folder") for kid in tree.kids(row["id"], "task")])))
    state = str(row.get("status") or "open")
    # Whether a waiting task has been answered from its page already
    # (`answering.py`), which makes its pill say Answered and keeps it out
    # of Waiting on you, or its question dismissed there, an answer with
    # nothing in it, which takes the pill off and keeps it out too. What
    # it asks is not sent: the browser shows the pill alone, and the
    # question is at the top of the task's own page.
    answered = None
    if state == "waiting":
        _question, _notes, line = answering.asked_of(root, row.get("folder") or "", read.names)
        answered = answering.answers_to({row["id"]: line}).get(row["id"])
    return {
        "id": row["id"],
        "dir": row.get("folder") or "",
        "n": row.get("number"),
        "was": read.before.get(row["id"], []),
        "name": row["title"] or row["slug"] or row["id"],
        **_icon_of(read.icons, row),
        # Its own page, never a file it built: see "What a row links to" in `objectindex`.
        "href": _own_page(row),
        # When it was last worked on, which is also what the list is in
        # the order of, so the dates read newest first down a column.
        "date": stamp(last, read.now),
        # How many pages it built, for the words on its line. Never lines
        # under it: see "Only tasks are in it" in `index_data`.
        "pages": count,
        # What its arrow opens onto, and the only thing that gives it one.
        "steps": steps,
        # The step worked on last, however deep, which its line names and
        # its open tree marks, so the newest work is found without
        # opening every branch to look for it.
        "latest": _latest_of(steps),
        "category": held_by if held_by is not None and held_by not in read.top_ids else None,
        "status": state,
        "status_label": STATE_WORDS.get(state, state),
        # Its tags, from its meta (`rouh/taskmeta.py`): "goal" makes it one of the
        # person's goals (`rouh/goals.py`), which the row says in a pill.
        "tags": taskmeta.tags_of(read.metas.get(row["id"])),
        "answered": answered.answer if answered else "",
        "dismissed": bool(answered and not answered.answer),
        # Archived, and when: it is in the Archive and not the live list.
        # Pinned to the Control Room (`rouh/pinning.py`).
        "pinned": bool(row.get("pinned")),
        "archived": row["id"] in kept,
        "archived_at": kept.get(row["id"], 0.0),
        "archived_on": stamp(kept[row["id"]], read.now) if row["id"] in kept else "",
        # Made for somebody else, and who, or by a process of Rouh's, and
        # which: out of his own list until "Others' tasks" or "Made by
        # Rouh" shows it (`rouh/task_origin.py`). None for his own.
        "made": task_origin.public(read.made_by.get(row["id"])),
    }, last


def _fallback(store: objects.ObjectStore) -> str:
    """Where a task goes when it is taken out of its project with the cross at the end of
    the project's button: the project a task nobody filed goes to (`filing.fallback`)."""
    from . import filing

    try:
        return filing.where_it_goes(store)
    except Exception:  # noqa: BLE001 - only the cross on a project is lost
        log.exception("the fallback project could not be read")
        return ""


# What this module reads from `objectindex`, imported last: every function above
# reads these only when it is called, so this module and `objectindex` load in
# either order, and `objectindex` imports this one at its own bottom.
from .objectindex import _facts, _page_files, places_of  # noqa: E402
