"""Goals: working out how to reach something, and then doing the steps.

Petar, 27 September 2026, the first time he had a real goal to put in:

    "Goals should be mostly about designing the plan and action and analyzing
    difficulties and who will do them and how and helping with the
    difficulties ... The goal will essentially become one task with a
    label/Tag Goal (not folder) and will have its sub tasks and sub-sub-tasks
    just the same as our system is designed ... the value of this section is
    to organize/invent the path/journey steps, and try to do as much as
    possible of the easy ones and try to help as much as possible with the
    difficult ones."

Until then a goal was a count - five times a week, twenty pages a day - with a
check-in reminder, a row of its own in a table of its own (6c601a1). That is
gone (migration 0033). What a goal is now:

- **One numbered task, tagged.** Its meta (`rouh/taskmeta.py`) carries `"tags": ["goal"]`
  and a `"goal"` block: the stage it is at, why it needs help rather than just
  being done, and the chat it is worked out in. It is filed under a project
  like any task, found in the task browser like any task, and opened like any
  task. `TAG` is the one word, and `is_goal` the one test of it.
- **What the person knows about it is `goal.md`** in its folder, in their own
  words, written once when it is made. It is a file of the task's, so it is on
  the task's own page, in git and in grep.
- **The plan is its subtasks**, and a step's own parts are sub-subtasks, made
  through `objecttree.create` like any other. What makes one a step of a plan
  is a `"goal_step"` block in its meta: who does it, how, the hard part
  and what to do about it, and when Rouh should do it (`run`).
- **It has one chat, its own**, owned by the task, titled with a target. The
  first thing in it is Rouh reading what the person wrote and asking what it
  needs to know - including why this is a goal they need help with - and
  `plan_goal` is how Rouh then writes the plan (`tools.py`). It is the only
  chat a goal ever has (see the streams, below).

A step Rouh can do is done now, at a time, or after another step is done
(`RUN_MODES`). "Now" is a background run of its own (`brief_for_step`,
`timekeeper.do_step`); "at" is a reminder of kind `do` in the goal's chat
(`rouh/reminders.py`), whose turn starts that run when it is due; "after"
waits here and is started the moment the step it waits on is marked done
(`timekeeper.step_status`).

A step is complete when what it is for has happened. Petar, 27 September
2026 (fr_a5668026d08d): "a step to be completed, means two things: Rouh did
its job, but then the step is completed as part of the journey to the goal ...
Research the best tool to transcribe ... task is complete only where the
software has been chosen". So a step whose real deliverable is his - a
decision, or an action only he can take - is not complete when Rouh's part
of it is: it waits on him (`ROUH_DONE`), with what is left for him, until he
has done it.

And nothing else waits on him. Petar, 4 October 2026 (fr_5404edbbea30): "the
goals are so setup that after each step rouh does it requires my approval and
confirmation. Please remove that. If rouh feels it did the job, I don't have
to approve it or check it. I only should make decisions or actions rouh can't
do. Not verify work". So when Rouh says its part is done and nothing is left
that only he can decide or do, the step is complete (`done_by` "rouh"), the
count goes up and the steps after it start, with no Mark complete asked of
him; there is no such thing as a step asking him to review Rouh's work
(`KINDS`). When Rouh cannot tell whether a step worked, it says so and why,
and the step waits on him as stuck, never as a check. He can still Reopen a
step, or have Rouh do it again, if he does not like what it did.
A step may say what has to be true for it to be complete (`outcome`).

A goal has a page of its own (`PAGE`, drawn by `goalpage.js`), and its task's
page lists it as one thing among its chats and subtasks. Petar, 27 September
2026 (fr_b083c37a634d): "the homepage should remain with list of things
(chats, subtasks, etc), and just like HTML can be clicked the goal can be
clicked to go to the specialized page ... manage things that can go in
parallel streams ... at every stream I should see that it is waiting on me to
unblock it - decision or action that AI can't take." So the steps are laid
out in **streams** (`STREAMS`): each an order of steps that follow one
another, and the streams side by side, going on at the same time. Rouh
proposes them when it plans (a step's `stream`), and the person moves steps
between them and within them on the goal's page (`arrange`). A stream's
first step not yet complete is where it stands (`stream_view`): Rouh on it,
Rouh able to go on by itself, or waiting on the person, with what it needs
from them and what has been prepared for it.

The streams really do go on at the same time. Petar, 27 September 2026
(fr_a25fe6a202a3), looking at a plan that sat waiting for him to say go:
"whatever the plan, should start executing in parallel all tasks that are in
different streams. Basically streams are groups that are not blocking each
other and can work in parallel." So the moment a plan is written, every
stream whose next step Rouh can take up (`can_start`) is started, side by side
(`timekeeper.start_streams`); a stream whose next step only the person can
take waits on them. Inside a stream the steps still follow one another: the
next is started once the one before is complete.

A goal has exactly one chat, and a stream is never one. For an afternoon on
27 September 2026 every stream was worked in a chat of its own, because turns
in one chat follow one another; goal 67's sidebar filled up with chats that
looked like one per subtask. Petar, the same day: "the main chat is the one
for the entire goal. each stream or tasks should be managed by the system,
and be executed in parallel runs and result most of the times in visual
explainer htmls + decisions and actions I have to do." So a step Rouh takes
up is a background run like any job (`starting.start`, the assistant's
preset), owned by the goal's task, drawn on the orb, reporting to the goal's
chat, and the streams go on side by side because runs do. What a run is asked
for (`brief_for_step`) is a visual explainer page in the step's own folder
(`EXPLAINER`), which is the step's result on its own page, and, where it
needs him, the decision (what is decided, the options) or the action that is
his (`read_step_result`). When it finishes (`run_finished`) that is what the
goal's page and the step's page show as waiting on him, and one short line in
the goal's own chat says what finished and what now needs him. Nothing is
drawn as cards in a chat for it. The stream chats made that afternoon are
kept, readable under the goal on its task's page and out of the chat list
(`retire_stream_chats`); nothing new is written to `STREAM_CHATS`.

The words and numbers the page draws are worked out here, once, so the page and
what Rouh is told about a goal cannot disagree.

This module keeps what a goal is and where it is kept: the words and limits, the
reading and writing of a goal's and a step's meta, making a goal, and its own
settings (deadline, pause, direction). The rest is a module a subject beside it:
`goals_finding.py` finds goals and steps, `goals_steps.py` one step and a change
to it, `goals_plans.py` a plan written, `goals_streams.py` the streams,
`goals_wording.py` the person's wording, `goals_results.py` what a step leaves
behind, `goals_views.py` what the page draws, `goals_words.py` a goal in words for
Rouh, and `goals_briefs.py` what a turn or a step's run is told and answers.
"""
from __future__ import annotations

import contextlib
import contextvars
import copy
import logging
import os
import re
import time
from datetime import date
from pathlib import Path

from . import owner

log = logging.getLogger("rouh.goals")

#: The tag that makes a task a goal. Written into its meta as `tags`.
TAG = "goal"

#: Where a goal is. Understanding: Rouh has read it and is asking. Planned: it
#: has steps.
STAGES = ("understanding", "planned")

#: A step's own status, the workspace's words for it (`taskrecord.STATUSES`, less stopped).
STATUSES = ("not-started", "in-progress", "waiting", "done")

#: Other words for a status, as a model might say it.
STATUS_WORDS = {"started": "in-progress", "doing": "in-progress", "todo": "not-started",
                "blocked": "waiting", "finished": "done", "complete": "done"}

#: In a step's `goal_step` block: Rouh has done its part and the step waits on
#: the person for a decision or an action only they can take - {"at": seconds,
#: "left": words}. Never for a look over Rouh's work (fr_5404edbbea30).
ROUH_DONE = "rouh_done"

#: Who does a step. Anybody else is named in their own words ("An accountant").
#: "Together" alone was the page's word for the third until 27 September 2026,
#: and Petar could not tell what it meant (fr_89eebb50bd23): "I dint understand
#: what together means. Whatever it is, I have no way to follow through." So
#: it names both of them, and `WHO_MEANS` says what that asks of him.
#:
#: The fourth is a quest's (`rouh/quests.py`), for a goal whose task also
#: carries one. Petar, 6 October 2026, of quest 89: "please make a goal for
#: this quest. it is hard to organize like that and also for me to track and
#: understand and support". The quest's own beats do the work; the goal lays
#: it out beside his decisions so he can follow it. So a step of the quest's
#: is never started as a run of the goal's (`can_start`, `timekeeper.do_step`),
#: which would be a second executor beside the quest, and asks nothing of him.
QUEST = "quest"
#: The person whose goal it is. Written "owner" since 20 October 2026; a step
#: written before says "petar", which is read as "owner" (`held_who`).
OWNER = "owner"
WHO = {"rouh": "Rouh", OWNER: "You", "together": "You and Rouh", QUEST: "Rouh's quest"}

#: What each of those means for the person, beside the name on a step's page
#: and in its tooltip on the Goals page, with the way to act on it.
WHO_MEANS = {
    "rouh": "Rouh does it by itself: now, at a time you pick, or once another step is "
            "complete. When Rouh has done it, it is complete; nothing is asked of you.",
    OWNER: "This one is yours to do. Mark it complete when it is, and Rouh starts "
             "anything that was waiting on it.",
    "together": "You and Rouh do this one together. Start it with Rouh: Rouh does its part "
                "in the background and asks you only for the decision or action that is "
                "yours.",
    QUEST: "Rouh's quest does this one, in the beats the heartbeat gives it, inside the "
           "quest's own budget and rules. The goal never starts it by itself; the quest "
           "marks it complete when it is done, and nothing is asked of you.",
}

#: The same, as Rouh reads it in the plan, where "You" would be Rouh itself.
WHO_FOR_MODEL = {"rouh": "done by you, Rouh", OWNER: "done by the person",
                 "together": "done by the person and you together",
                 QUEST: "done by the quest this goal's task carries, in its own beats; "
                        "never started as a run for the goal"}

#: How Rouh gets to a step it can do.
RUN_MODES = ("now", "at", "after")

#: What a step asks of the person, in its `goal_step` block as `kind`, with
#: `ask` saying it in a line and, for a decision, `options` to choose from.
#: Petar, 27 September 2026 (fr_14155d5f5e95), of step 67-02, the research
#: into ways to capture meetings, which asked him to "Look at what Rouh made
#: and say whether this step is complete": "this is wrong. I shouldn't just
#: read the research. I should pick a software to capture our voice meetings.
#: that is a decision, not just action ... you should be very careful whta the
#: deliverable on each step is". So a step says which it is: something he
#: does, or something he decides. A third kind, Rouh's work he looks over
#: ("review"), was taken out on 4 October 2026 (fr_5404edbbea30): "I only
#: should make decisions or actions rouh can't do. Not verify work". A step
#: that asks nothing of him has no kind, and an old step of kind review reads
#: as one that asks nothing (`_kind`).
KINDS = ("action", "decision")

#: What each kind is called where the step says what it needs from him.
KIND_LABELS = {"action": "Your action", "decision": "Your decision"}

MAX_OPTIONS = 8

ABOUT_FILE = "goal.md"

#: A goal's own page is its `goal.md`, opened: the one thing on the task's
#: page that is the goal, as a page Rouh built is its page. At that address
#: the goal is drawn whole rather than the file read (`objectindex.goal_page`).
PAGE = ABOUT_FILE

#: A step's explainer: what Rouh does in it with what it made, and what the
#: person does with where and how, as a page rather than a Markdown file.
#: Petar, 27 September 2026 (fr_e2dde690a576): "html explainer page in this
#: subtask. currently. i am getting md file, which I don't like". A page Rouh
#: wrote into the step under this name is it; otherwise it is drawn fresh
#: from the step at its folder's `EXPLAINER_DOC` (`objectindex.step_explainer`).
EXPLAINER = "explainer.html"
EXPLAINER_DOC = "explainer"

#: A step's How to do it page: what the person does, with inputs of their own
#: and Mark as complete, apart from Rouh's research (`objectindex.step_yours`).
#: Petar, 27 September 2026 (fr_6acc50075110): "both buttons RESULTS and HOW
#: do to it lead to the same page. the page is the research of Rouh. So
#: "results" is correct. How to do it, should be an entirely different HTML
#: page that has instructions and inputs for me. that's where "Mark as
#: complete" should be if I don't want to do anything."
YOURS_DOC = "your-part"

#: In a step's `goal_step` block: what the person wrote on that page, and the
#: option they picked for a decision (`change_step`).
NOTE = "your_note"
CHOICE = "your_choice"
MAX_NOTE = 4000

#: In a step's `goal_step` block: the person's part as steps to take, in
#: order, each {"text", "done"}, ticked one by one on the How to do it page
#: (`tick_your_step`). Petar, 28 September 2026 (fr_84b6c5266a52), on that
#: page of a step where he sets a tool up himself: "for stuff like that I need
#: step by step instructions on all the points. and ability to check
#: "complete" on each step." Written by Rouh (`goal_step` your_steps, or a
#: step's run under `RESULT_STEPS`); ticking every one does not complete the
#: step, which stays his own Mark as complete.
YOUR_STEPS = "your_steps"
MAX_YOUR_STEPS = 30
MAX_YOUR_STEP = 600

#: In the goal block: its streams, in order, each {"id", "name", "steps"},
#: steps being the ids of its top-level steps in the order they follow.
STREAMS = "streams"

#: In the goal block, from 27 September 2026 only: the chat each stream was
#: worked in, {stream id: chat id}. Nothing writes it any more; it is read once,
#: to take those chats out of the chat list (`retire_stream_chats`), and cleared.
STREAM_CHATS = "stream_chats"

#: In a step's `goal_step` block: the background run last started on it, and
#: whose it was (a user id), so its end finds the step (`step_of_job`).
JOB = "job"

#: In the goal block: the person paused it, {"at": seconds}. Asked for on 2
#: October 2026, after reading how OpenAI's Dots are controlled: a goal is a
#: responsibility Rouh carries on with between conversations, so the person
#: can hold it - nothing starts by itself until they resume it - and steer it.
PAUSED = "paused"

#: In the goal block: the person's redirect, {"text", "at"}: what they want
#: done differently from now on, told to every run started after it.
DIRECTION = "direction"
MAX_DIRECTION = 1200

#: What Rouh may do for a goal, as the goal's page says it under Where it
#: stands. Not a setting: each line is a rule enforced elsewhere, and read
#: here so the page cannot claim more or less than the code does. A turn
#: nobody started may do anything but two groups (`rouh/protected.py`); a
#: step's run is told the same two (`brief_for_step`, `protected.WORDS`);
#: and a step whose deliverable is the person's decision or action waits on
#: them (`ROUH_DONE`).
BOUNDARIES = (
    {"key": "alone", "label": "By itself",
     "words": "Research, use your connected apps, send mail as Rouh, change the calendar, "
              "share and publish, as background runs owned by this goal, and plan the next "
              "steps. It tells you everything it did."},
    {"key": "asks", "label": "Hands to you",
     "words": "Paying, buying, booking, submitting a form or an application, or signing up: "
              "it gets it ready to that step, hands it to you and tells your phone."},
    {"key": "yours", "label": "Never by itself",
     "words": "Deleting anything for good, changing Rouh itself, its rules or permissions, "
              "signing in, codes and card details, and the decisions that are yours. A step "
              "Rouh has done is complete without asking you."},
)

#: What a goal's one stream is called before anybody has split it.
FIRST_STREAM = "The plan"

MAX_STREAMS = 8
MAX_STREAM_NAME = 40
MAX_NAME = 120
MAX_ABOUT = 20000
MAX_FIELD = 1200
MAX_STEPS = 12
MAX_PARTS = 8


class Refused(ValueError):
    """A sentence to say back, rather than a goal half made."""


# --- where things are -----------------------------------------------------------


def _store():
    from . import owning

    return owning.store()


def _root() -> str:
    known = _TREE_NOW.get()
    if known is not None:
        return known["root"]
    from . import owning

    return owning._workspace()


#: Every task's meta by folder, read once for the length of a `listing` (`_metas_read_once`).
_METAS_NOW: contextvars.ContextVar[dict | None] = contextvars.ContextVar("rouh_goal_metas", default=None)


@contextlib.contextmanager
def _metas_read_once():
    """Inside this, `_meta` answers from one read of every task's meta (`metas_at`) rather than
    with three queries a task: the goals listing, which reads nothing but writes nothing either,
    read some 240 of them for four goals, and the system prompt asks for it every turn
    (23 October 2026). A folder no row names is read on its own as before."""
    if _METAS_NOW.get() is not None:
        yield
        return
    from .models import Task

    try:
        found = metas_at(Task.objects.exclude(folder="").values_list("folder", flat=True))
    except Exception:  # noqa: BLE001 - one at a time still answers
        log.exception("every task's meta could not be read at once")
        found = None
    token = _METAS_NOW.set(found)
    try:
        yield
    finally:
        _METAS_NOW.reset(token)


#: Every task row and who owns which, read once for the length of a `listing` (`_tree_read_once`).
_TREE_NOW: contextvars.ContextVar[dict | None] = contextvars.ContextVar("rouh_goal_tree", default=None)


@contextlib.contextmanager
def _tree_read_once():
    """Inside this, `_parts`, `_owner_of` and `_goal_tasks` answer from one read of every task
    and one of every task a task owns, rather than three queries a step.

    On 29 November 2026 GET /api/goals took 12.3 s on the live Rouh while a chat turn ran: ten
    goals with 129 steps were 424 queries, a row, its parts and its owner for every step. Idle
    that is a third of a second, but each query gives Python's one lock up and waits for it
    again behind the turn, and 424 of those waits were the twelve seconds. A listing writes
    nothing, so what it read at its start is what is there for the whole of it.

    The disk is asked the same way, for the same reason: every call that waits on the disk
    gives the lock up too, and the workspace's folder was looked for 684 times and every
    step's folder listed twice, with a look at each file in it. Inside this the workspace is
    looked for once and each step's folder listed once (`_files`)."""
    if _TREE_NOW.get() is not None:
        yield
        return
    from .models.objects import Link
    from .objects import OWNS

    st = _store()
    root = _root()
    found = None
    if st is not None:
        try:
            rows = {t.id: t for t in st.list_tasks(limit=None)}
            children: dict[str, list[str]] = {}
            owner_of: dict[str, tuple[str, str]] = {}
            # The task's own owner may be a project: only its kind and id are needed.
            for src_type, src_id, dst_id in (
                    Link.objects.filter(rel=OWNS, dst_type="task")
                    .order_by("created_at", "id").values_list("src_type", "src_id", "dst_id")):
                owner_of[dst_id] = (src_type, src_id)
                if src_type == "task":
                    children.setdefault(src_id, []).append(dst_id)
            found = {"rows": rows, "children": children, "owner": owner_of, "root": root,
                     "files": {}}
        except Exception:  # noqa: BLE001 - one at a time still answers
            log.exception("every task and its owner could not be read at once")
            found = None
    token = _TREE_NOW.set(found)
    try:
        yield
    finally:
        _TREE_NOW.reset(token)


#: What a step's folder holds that is its bookkeeping, not its work.
_KEEPING = frozenset({"AGENTS.md", ABOUT_FILE})


#: A step folder's file names (`_files`) by its path, with the folder's own (mtime, inode) when
#: they were read: a name is only added, taken away or renamed by changing that mtime.
_FOLDER_NAMES: dict[str, tuple[tuple[int, int], list[str]]] = {}
_FOLDER_NAMES_MOST = 20000
#: How old a folder's mtime must be, in nanoseconds, before its names are kept: one changed
#: within the clock's own tick of being read could otherwise keep the same mtime.
_SETTLED_NS = 2_000_000_000


def _files(folder: Path) -> list[str] | None:
    """The names of the files directly in a step's folder that are its work, not its
    bookkeeping (`_KEEPING`) nor hidden, in no order; None when it cannot be read.

    Listing a folder waits on the disk once for every name in it, and each wait gives
    Python's one lock up and, behind a chat turn, waits for it again: 130 step folders were
    2.5 of the 3.3 seconds a listing took behind a busy thread. So the names are kept, and a
    folder whose mtime has not moved is one look rather than a listing. Inside a `listing`
    (`_tree_read_once`) a folder is not even looked at twice."""
    known = _TREE_NOW.get()
    key = str(folder)
    if known is not None and key in known["files"]:
        return known["files"][key]
    try:
        st = os.stat(folder)
        stamp = (st.st_mtime_ns, st.st_ino)
        kept = _FOLDER_NAMES.get(key)
        if kept is not None and kept[0] == stamp:
            names = list(kept[1])
        else:
            # A directory entry says whether it is a file without a look at each one.
            with os.scandir(folder) as entries:
                names = [e.name for e in entries
                         if not e.name.startswith(".") and e.name not in _KEEPING
                         and e.is_file()]
            if time.time_ns() - st.st_mtime_ns > _SETTLED_NS:
                if len(_FOLDER_NAMES) >= _FOLDER_NAMES_MOST:
                    _FOLDER_NAMES.clear()
                _FOLDER_NAMES[key] = (stamp, list(names))
            else:
                _FOLDER_NAMES.pop(key, None)
    except OSError:
        names = None
    if known is not None:
        known["files"][key] = names
    return names


def _owner_of(task_id: str) -> tuple[str, str] | None:
    """Who owns this task, as (type, id), or None: from `_tree_read_once` when inside it."""
    known = _TREE_NOW.get()
    if known is not None:
        return known["owner"].get(task_id)
    st = _store()
    return st.owner_of("task", task_id) if st is not None else None


def _meta(folder: Path) -> dict:
    """A goal's or a step's meta (`rouh/taskmeta.py`), with its
    status as its row says it.

    The status is the row's, never the meta's (`rouh/taskrecord.py`): it is put
    in under "status" here so everything below reads a step as one dict, and
    `_write_meta` takes it out again on the way back and hands it to the row.
    """
    from . import taskmeta, taskrecord

    root = _root()
    known = _METAS_NOW.get()
    if known is not None and root:
        # By its words, without asking the disk: the folders asked about here are the
        # workspace's own, written as the root and the row's folder (`_folder`).
        base, said = str(root).rstrip("/") + "/", str(folder)
        rel = said[len(base):].strip("/") if said.startswith(base) else ""
        if rel in known:
            return copy.deepcopy(known[rel])
    body = taskrecord.strip(taskmeta.get(folder, root or None))
    said = taskrecord.status_at(folder, root) if root else ""
    if said:
        body["status"] = said
    return body


def metas_at(folders) -> dict[str, dict]:
    """`_meta` for many workspace folders at once, by folder, in one query: for each, the row
    `taskmeta.task_id` would find (the newest made with that folder), its meta without the
    status and the status as the row says it. A folder no row names is not in the answer, and
    is read with `_meta`, by its `.object.json`. The decisions read every waiting and every
    finished task this way, which was three queries a task - 864 of them on every task page
    opened on the first Rouh (23 October 2026)."""
    from . import taskrecord
    from .models import Task

    wanted = [f for f in dict.fromkeys(str(f or "").strip().strip("/") for f in folders) if f]
    if not wanted:
        return {}
    out: dict[str, dict] = {}
    for row in (Task.objects.filter(folder__in=wanted).order_by("folder", "-created_at", "id")
                .values("folder", "meta", "status")):
        if row["folder"] in out:
            continue
        body = taskrecord.strip(row["meta"]) if isinstance(row["meta"], dict) else {}
        body = dict(body) if isinstance(body, dict) else {}
        if row["status"]:
            body["status"] = str(row["status"])
        out[row["folder"]] = body
    return out


def _write_meta(folder: Path, meta: dict) -> None:
    """The meta put on the row without the status, and the status, if it moved, to the row."""
    from . import taskmeta, taskrecord

    status = taskrecord.word(meta.get("status")) if isinstance(meta, dict) else ""
    if not taskmeta.write(folder, taskrecord.strip(meta), _root() or None):
        log.warning("no task at %s to write a goal's meta on", folder)
    if status:
        _set_status(folder, status)


def _set_status(folder: Path, status: str) -> None:
    """The row of the goal or step in this folder told its status, if it is not that already."""
    from .models import Task

    root = _root()
    if not root:
        return
    try:
        rel = folder.resolve().relative_to(Path(root).resolve()).as_posix()
    except (ValueError, OSError):
        return
    row = Task.objects.filter(folder=rel).values("id", "status").first()
    if row is not None and row["status"] != status:
        _store().update_task(row["id"], status=status)


def _folder(task) -> Path | None:
    root = _root()
    if not root or task is None or not task.folder:
        return None
    return Path(root) / task.folder


def is_goal(meta: dict) -> bool:
    tags = meta.get("tags") if isinstance(meta, dict) else None
    return isinstance(tags, list) and any(str(t).strip().lower() == TAG for t in tags)


def page_address(goal) -> str:
    """Rouh's address for a goal's own page, as a chat or the Goals list opens it."""
    return "/task/" + (goal.folder or "") + "/" + PAGE if getattr(goal, "folder", "") else ""


def _one_line(text, limit: int = MAX_FIELD) -> str:
    return " ".join(str(text or "").split())[:limit]


def _words(text, limit: int = MAX_FIELD) -> str:
    """Kept as written, lines and all, only trimmed."""
    text = str(text or "").replace("\r\n", "\n").strip()
    return re.sub(r"\n{3,}", "\n\n", text)[:limit]


# --- making one -------------------------------------------------------------------


def create(name: str, about: str) -> dict:
    """A goal: a numbered task, tagged, with what the person knows in `goal.md`.

    The chat is the caller's to make (`timekeeper.set_goal`, through the
    runtime), and `attach_chat` writes down which it is. Raises Refused in words to say back.
    """
    from . import owning

    name = _one_line(name, MAX_NAME)
    about = _words(about, MAX_ABOUT)
    if not name:
        raise Refused("Give the goal a short name.")
    if not about:
        raise Refused("Write what you know about it - the more the better.")
    task = owning.new_task(name)
    folder = _folder(task)
    if task is None or folder is None or not folder.is_dir():
        raise Refused("There is no workspace on this machine to keep a goal in.")
    meta = _meta(folder)
    tags = [t for t in meta.get("tags") or [] if isinstance(t, str)]
    if TAG not in tags:
        tags.append(TAG)
    meta["tags"] = tags
    meta["goal"] = {"stage": "understanding", "why": "", "chat": "",
                    "created_at": time.time()}
    _write_meta(folder, meta)
    from . import steps

    path = folder / ABOUT_FILE
    path.write_text(owner.say(f"# {name}\n\nWhat ‹owner› knows about this goal, in ‹his› own words.\n\n"
                    f"{about}\n"), encoding="utf-8")
    steps.own_as_workspace(path, Path(_root()))
    return {"task": task, "folder": folder}


def attach_chat(task, chat_id: str) -> None:
    """Remember which chat is the goal's own. The runtime made it the task's."""
    folder = _folder(task)
    if folder is None:
        return
    meta = _meta(folder)
    block = meta.get("goal") if isinstance(meta.get("goal"), dict) else {}
    block["chat"] = chat_id
    meta["goal"] = block
    _write_meta(folder, meta)


# --- a goal's own settings: its deadline, whether it is paused, its direction ------


def read_deadline(said) -> str:
    """A deadline as the day it falls on, "2026-12-31", or "" for none.

    Raises Refused for anything that is not a day, so a wrong one is said
    back rather than kept."""
    text = str(said or "").strip()[:10]
    if not text or text.lower() in ("none", "no", "clear"):
        return ""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise Refused("Give the deadline as a day, like 2026-12-31.") from None


def set_deadline(goal, said) -> str:
    """Give the goal a deadline, or take it away with "". Returns what is kept.

    Petar, 27 September 2026 (fr_b7586f638301), of the list of goals: "their
    titles only and if they have a deadline". A goal had nothing to say it was
    due until then; it is in the goal block, like the rest of what a goal is."""
    day = read_deadline(said)
    folder = _folder(goal)
    if folder is None:
        raise Refused("That goal has no folder to keep a deadline in.")
    meta = _meta(folder)
    block = meta.get("goal") if isinstance(meta.get("goal"), dict) else {}
    if day:
        block["deadline"] = day
    else:
        block.pop("deadline", None)
    meta["goal"] = block
    _write_meta(folder, meta)
    return day


def deadline_words(day: str, today: date | None = None) -> tuple[str, str]:
    """"31 Dec 2026" and how far off it is - "in 95 days", "tomorrow",
    "today", "3 days ago" - or two empty strings for no deadline."""
    try:
        when = date.fromisoformat(day) if day else None
    except ValueError:
        when = None
    if when is None:
        return "", ""
    today = today or date.today()
    left = (when - today).days
    said = when.strftime("%-d %b %Y")
    if left == 0:
        return said, "today"
    if left == 1:
        return said, "tomorrow"
    if left == -1:
        return said, "yesterday"
    return said, (f"in {left} days" if left > 0 else f"{-left} days ago")


def _goal_block(goal) -> tuple[Path, dict, dict]:
    folder = _folder(goal)
    if folder is None:
        raise Refused("That goal has no folder to keep this in.")
    meta = _meta(folder)
    block = meta.get("goal") if isinstance(meta.get("goal"), dict) else {}
    return folder, meta, block


def is_paused(goal) -> bool:
    """Whether the person paused this goal (`PAUSED`): nothing of it starts by itself."""
    folder = _folder(goal)
    if folder is None:
        return False
    block = _meta(folder).get("goal")
    return isinstance(block, dict) and isinstance(block.get(PAUSED), dict)


def set_paused(goal, paused: bool) -> bool:
    """Pause the goal, or let it go on. Returns whether it changed.

    Paused, nothing of the goal starts by itself or from Rouh: no stream, no
    step set to follow another, no step set for a time (`timekeeper.pause`).
    A run already under way is not stopped, the way pausing a dot leaves its
    delegated work running; it finishes and says so in the goal's chat."""
    folder, meta, block = _goal_block(goal)
    if paused == isinstance(block.get(PAUSED), dict):
        return False
    if paused:
        block[PAUSED] = {"at": int(time.time())}
    else:
        block.pop(PAUSED, None)
    meta["goal"] = block
    _write_meta(folder, meta)
    return True


def scheduled_reminders(goal) -> list[str]:
    """The reminder of every step of the goal set for a time (`RUN_MODES` "at"),
    read from the steps themselves rather than the view, which drops one it has
    no reminder row for."""
    out = []
    for _row, m, _d in _all_steps(goal):
        b = m.get("goal_step") if isinstance(m.get("goal_step"), dict) else {}
        run = b.get("run") if isinstance(b.get("run"), dict) else {}
        if run.get("mode") == "at" and run.get("reminder"):
            out.append(str(run["reminder"]))
    return out


def set_direction(goal, text: str) -> str:
    """The person's redirect, kept on the goal (`DIRECTION`), or cleared with "".

    Every run started for a step from then on is told it first
    (`brief_for_step`), and so is Rouh whenever the goal is in front of it
    (`detail_for_model`), so the plan bends to it without anybody rewriting it."""
    said = _words(text, MAX_DIRECTION)
    folder, meta, block = _goal_block(goal)
    if said:
        block[DIRECTION] = {"text": said, "at": int(time.time())}
    else:
        block.pop(DIRECTION, None)
    meta["goal"] = block
    _write_meta(folder, meta)
    return said


# Finding goals, their steps, plans, streams, wording, results, views, words and
# briefs are modules of their own. They read what they need from this one, so they
# are imported here, at the bottom, once everything above is defined, and every
# name in them that anything else reads stays reachable as `goals.<name>`.
from .goals_briefs import (  # noqa: E402, F401
    again_why, brief_for_step, note_to_redirect, note_to_understand, run_finished)
from .goals_finding import (  # noqa: E402, F401
    _all_steps, _flat, _goal_tasks, find, find_step, goal_above, goal_of_chat, of_step, step_in,
    step_of_job, waiting_on)
from .goals_plans import plan, plan_notes, plan_problems  # noqa: E402, F401
from .goals_results import done_pill, file_result, mend, needs_a_result, settle  # noqa: E402, F401
from .goals_steps import (  # noqa: E402, F401
    DONE_BY, change_step, put_back, step_state, tick_your_step)
from .goals_streams import (  # noqa: E402, F401
    arrange, put_in_stream, rename_stream, retire_stream_chats, split, split_guess, unsplit)
from .goals_views import can_start, counts, listing, part_states, standing, view  # noqa: E402, F401
from .goals_wording import revise, reword  # noqa: E402, F401
from .goals_words import block, detail_for_model, line_for_model, plan_text  # noqa: E402, F401
