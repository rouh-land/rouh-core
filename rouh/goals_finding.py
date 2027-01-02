"""Finding a goal, its steps, and the goal a step, a chat or a run belongs to.

Every task tagged a goal (`_goal_tasks`), one goal by its number or words of
its name (`find`), the one a chat is the chat of, a goal's steps and their parts
in order (`_all_steps`), one step by its id, its place in the plan or its title
(`find_step`), and the way back up from a step or from the run started on it.
Nothing here writes.

`goals` imports this module at its bottom, so callers keep reaching each name
as `goals.<name>`.
"""
from __future__ import annotations

import re
from pathlib import Path


def _goal_tasks() -> list:
    """Every numbered task tagged a goal, newest first.

    Every task, with no limit: `list_tasks` stops at the 200 newest rows unless told
    otherwise, and steps are rows too, so once 200 tasks and steps had been made after the
    newest goal every goal fell off this list and the Goals page, the goals tool, finding a
    goal and finishing its steps all said there were none (found 4 November 2026). The
    metas are read in one query (`_metas_read_once`), not three a task.
    """
    st = _store()
    root = goals._root()
    if st is None or not root:
        return []
    found = []
    known = _TREE_NOW.get()
    with _metas_read_once():
        for task in (known["rows"].values() if known is not None else st.list_tasks(limit=None)):
            if task.number is None or not task.folder:
                continue
            if is_goal(_meta(Path(root) / task.folder)):
                found.append(task)
    found.sort(key=lambda t: -(t.number or 0))
    return found


def find(said) -> tuple[object | None, str]:
    """The goal meant by its task number, its id, or words of its name."""
    said = str(said or "").strip().lstrip("#")
    goals = _goal_tasks()
    if not said:
        if len(goals) == 1:
            return goals[0], ""
        return None, "Which goal? Give its task number or words of its name."
    for g in goals:
        if said == str(g.number) or said == g.id:
            return g, ""
    words = set(re.findall(r"\w+", said.lower()))
    scored = []
    for g in goals:
        title = g.title.lower()
        hit = len(words & set(re.findall(r"\w+", title))) + (2 if said.lower() in title else 0)
        if hit:
            scored.append((hit, g))
    scored.sort(key=lambda s: -s[0])
    if not scored:
        return None, f"No goal matches {said!r}. Call goals to see them."
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        names = ", ".join(f'{g.number} "{g.title}"' for _s, g in scored[:4])
        return None, f"More than one goal matches {said!r}: {names}. Give its number."
    return scored[0][1], ""


def goal_of_chat(chat_id: str):
    """The goal this conversation belongs to, or None."""
    if not chat_id:
        return None
    st = _store()
    if st is None:
        return None
    owner = st.owner_of("chat", chat_id)
    if not owner or owner[0] != "task":
        return None
    task = st.get_task(owner[1])
    return task if task is not None and is_goal(_meta(_folder(task) or Path("/-"))) else None


def _parts(task_id: str) -> list:
    """A step's or a goal's own steps, leaving out one archived: a step taken off the plan
    is archived, never deleted (`rouh/delegation.py`, the task browser's Archive)."""
    known = _TREE_NOW.get()
    if known is not None:
        rows = [known["rows"].get(i) for i in known["children"].get(task_id, ())]
    else:
        st = _store()
        rows = [st.get_task(ident) for _kind, ident in st.children_of("task", task_id, "task")]
    return [row for row in rows if row is not None and not getattr(row, "archived_at", None)]


def _all_steps(goal) -> list[tuple[object, dict, int]]:
    """Every step and part under a goal, in order, as (row, meta, depth)."""
    out = []

    def walk(task_id: str, depth: int) -> None:
        for row in _parts(task_id):
            out.append((row, _meta(_folder(row) or Path("/-")), depth))
            if depth < 2:
                walk(row.id, depth + 1)

    walk(goal.id, 1)
    return out


def find_step(goal, said):
    """A step of this goal by its id, its place in the plan ("2.1"), or its title."""
    said = str(said or "").strip()
    everything = _all_steps(goal)
    for row, _m, _d in everything:
        if said == row.id:
            return row, ""
    place = said.lower().removeprefix("step").strip()
    for s in _flat(view(goal)["steps"]):
        if s["n"] == place:
            return next(r for r, _m, _d in everything if r.id == s["id"]), ""
    words = set(re.findall(r"\w+", said.lower()))
    scored = sorted(((len(words & set(re.findall(r"\w+", r.title.lower()))), r)
                     for r, _m, _d in everything), key=lambda s: -s[0])
    if scored and scored[0][0] and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return scored[0][1], ""
    return None, f"No single step of \"{goal.title}\" matches {said!r}; give its id."


def waiting_on(goal, step_id: str) -> list:
    """The steps set to be done once this one is: run after it, and not started."""
    out = []
    for row, meta, _d in _all_steps(goal):
        block = meta.get("goal_step") or {}
        run = block.get("run") or {}
        if (run.get("mode") == "after" and run.get("after") == step_id
                and str(meta.get("status") or "not-started") in ("not-started", "none", "")):
            out.append(row)
    return out


def goal_above(step):
    """The goal a step or part belongs to, walking up."""
    st = _store()
    seen = 0
    current = step
    while current is not None and seen < 6:
        owner = st.owner_of("task", current.id)
        if not owner or owner[0] != "task":
            return None
        current = st.get_task(owner[1])
        if current is not None and is_goal(_meta(_folder(current) or Path("/-"))):
            return current
        seen += 1
    return None


def of_step(step) -> tuple[dict, dict] | None:
    """The goal a step's task belongs to and the step, both as the Goals page
    draws them, or None for a task that is not a step of a goal.

    For the step's own page (`objectindex._goal_step_panel`), which until 27
    September 2026 said "Nothing in this yet" and nothing else: the Goals
    page's Open took the person there, and it was a dead end."""
    if step is None or not isinstance(_meta(_folder(step) or Path("/-")).get("goal_step"), dict):
        return None
    goal = goal_above(step)
    if goal is None:
        return None
    v = view(goal)
    s = step_in(v, step.id)
    return (v, s) if s is not None else None


def step_of_job(job_id: str):
    """The step a background run was started on, and its goal, or (None, None)."""
    if not job_id:
        return None, None
    for goal in _goal_tasks():
        for row, meta, _d in _all_steps(goal):
            job = (meta.get("goal_step") or {}).get(JOB)
            if isinstance(job, dict) and job.get("id") == job_id:
                return row, goal
    return None, None


def _flat(items) -> list[dict]:
    out = []
    for s in items:
        out.append(s)
        out.extend(_flat(s["parts"]))
    return out


def step_in(v: dict, step_id: str) -> dict | None:
    def walk(items):
        for s in items:
            if s["id"] == step_id:
                return s
            found = walk(s["parts"])
            if found:
                return found
        return None

    return walk(v["steps"])


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `goals` and its modules load in either order.
# `_root` is read off `goals` each time, so whoever puts another there is heard here.
from . import goals  # noqa: E402
from .goals import JOB, _TREE_NOW, _folder, _meta, _metas_read_once, _store, is_goal  # noqa: E402
from .goals_views import view  # noqa: E402
