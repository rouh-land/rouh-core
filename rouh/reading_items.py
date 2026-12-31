"""Everything a chat may read about what it is about, together, and what a turn is told of it (`rouh/reading.py`).

Each item with whether it is read and how (`items`), which are cut to an outline to fit `BUDGET` (`plan`),
and the words a turn of a task's chat is told (`block`).
"""
from __future__ import annotations

import logging

from .reading_chats import _case_items, _fork_items
from .reading_settings import settings
from .reading_sizes import _presize
from .reading_tasks import (
    _histories, _label, _others, _records, _root, _step_parent, _task_items, Item, subtasks, task_of)
from .reading_words import BUDGET, outline, tokens

log = logging.getLogger("rouh.reading")


def items(chat_id: str, s: dict | None = None) -> tuple[object, list[Item], list]:
    """(the task, every item this chat may read about what it is about with whether it does and how, the
    task's subtasks). What a choice leaves out is listed with its size and never read. The task is None for
    a chat that is no task's, whose only item can be a fork's carried conversation."""
    from . import conversations, subtasknotes

    s = s or settings(chat_id)
    task = task_of(chat_id)
    got: list[Item] = []
    subs: list = []
    root = _root()
    if task is not None:
        number = str(task.number) if task.number is not None else subtasknotes.step_number(task)
        got += _task_items(task, number, root, main=True, group="task", read=bool(s["task"]))
        got += _others(task, number, root, read=bool(s["others"]))
        subs = subtasks(task)
        if root is not None:
            # Every subtask's notes and pages are sized, chosen or not: the ones not sized yet, all at once.
            _presize([root / t.folder for t in [task, *subs] if t.folder])
        rows = _records([sub.id for sub in subs])
        picked = set(s["picked"])
        steps_on = s["subtasks"] != "none"
        for sub in subs:
            # Every subtask is listed, with its size; one not chosen is in a group of its own, so Subtasks
            # says the size of what it brings in.
            chosen = s["subtasks"] != "some" or sub.id in picked
            label = subtasknotes.step_number(sub) or str(sub.number or "")
            got += _task_items(sub, label, root, main=False, group="steps" if chosen else "steps_not_chosen",
                               read=steps_on and chosen, what=s["steps_what"], row=rows.get(sub.id, {}))
        shown = [sub for sub in subs if not (s["subtasks"] == "some" and sub.id not in picked)]
        # Every subtask's chats in one query, not one each.
        owned = conversations.store().children_of_each("task", [sub.id for sub in shown], "chat")
        for sub in shown:
            label = subtasknotes.step_number(sub) or str(sub.number or "")
            got += _histories(sub, label, group="step_histories", read=bool(s["step_histories"]),
                              chats=owned.get(sub.id, []))
        step, parent = _step_parent(chat_id)
        if parent is not None:
            background = subtasknotes.background(parent, step, root)
            got.append(Item(id=f"parent:{parent.id}", kind="parent", label=f"Task {_label(parent)}",
                            owner=str(parent.number or ""), tokens=tokens(background), group="parent_task",
                            on=bool(s["parent_task"]), elsewhere=True))
            got += _histories(parent, str(parent.number or ""), group="parent_task_history",
                              read=bool(s["parent_task_history"]))
    got += _fork_items(chat_id, s)
    try:
        got += _case_items(chat_id)
    except Exception:  # noqa: BLE001 - a size is never worth the panel
        log.exception("the cases handled in chat %s could not be sized", chat_id)
    for it in got:
        if not it.on:
            it.how = "off"
    plan([i for i in got if i.on and not i.elsewhere])
    return task, got, subs


def plan(got: list[Item]) -> int:
    """Read whole what fits `BUDGET`, the rest as outlines: a subtask's items first, then the task's own
    notes, pages and chat histories, and its goal and AGENTS.md last, the largest first within each. The
    tokens it comes to."""
    main = got[0].owner if got and got[0].group == "task" else ""

    def order(i: Item):
        rank = 0 if i.owner != main or i.group != "task" else (2 if i.kind in ("agents", "goal") else 1)
        return (rank, -i.tokens)

    total = sum(i.tokens for i in got)
    for it in sorted(got, key=order):
        if total <= BUDGET:
            break
        if it.kind == "task":
            continue
        total -= it.tokens - it.short
        it.how = "outline"
    return total


def block(chat_id: str) -> str:
    """What a turn of a task's chat is told about the task, as the person set it, or ""."""
    try:
        task, every, _subs = items(chat_id)
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("what chat %s reads could not be put together", chat_id)
        return ""
    got = [i for i in every if i.on and not i.elsewhere]
    if task is None or not got:
        return ""
    head = (f"What the person has this chat reading, as they set it in Context, in the chat's Settings "
            f"(task {_label(task)}). It is the task's own material, read from its folder in the workspace just "
            "now; a page's words are its text without its markup.")
    outlined = [i for i in got if i.how == "outline"]
    if outlined:
        head += (f" {len(outlined)} item(s) were too long to read whole together and are given as an outline "
                 "(headings and first lines): read the file itself with read_workspace when you need more.")
    parts = [head]
    for it in got:
        where = f" ({it.path})" if it.path else ""
        body = it.text if it.how == "whole" else outline(it.text)
        tag = "" if it.how == "whole" else " [outline]"
        parts.append(f"=== {it.label}{where}{tag} ===\n{body.strip()}")
    return "\n\n".join(parts)
