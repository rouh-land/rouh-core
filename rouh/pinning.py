"""Which task or step the person means, from how they said it: "58", "62 dash 18", "19-4-1", a name.

`find` reads a reference and `number_of` says one back. Active, delegation, Slack, and renaming and
moving a task all name one through here.

The module has its name from what it was first for. From 29 September 2026 a task or a step could be
pinned, by hand or by asking Rouh; Active took that place on 13 December, and on 31 December 2026
Petar had the pin taken off tasks and steps altogether ("remove it"). What was pinned keeps its mark in
the `pinned` column of its row, and nothing reads it. A chat, a run and a project are still pinned
(`owning.pin`).
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import archiving, objects, owning
from .wording import w as _w

#: A reference the way it is said: "58", "62-18", "62 dash 18", "19.4",
#: "19-04-1", "task 19 step 4". Only the numbers matter, in order.
_NUMBERS = re.compile(r"\d+")
#: What a spoken reference may hold besides its numbers.
_REF_WORDS = re.compile(r"^(?:pin|unpin|prioriti[sz]e|task|item|step|subtask|subitem|number|no\.?|#|dash|"
                        r"minus|point|dot|hyphen|slash|and|[-./\s,])*$", re.I)
#: The leading number of a step folder: `19-04` of `19-04.packages`, `01` of
#: `01-gather-data`, which is where a step's number is written.
_LEADING = re.compile(r"^(\d+(?:-\d+)*)")


def _store() -> objects.ObjectStore | None:
    return objects.shared_store(even_when_off=True)


def _label(row, number: str = "") -> str:
    shown = number or (str(row.number) if getattr(row, "number", None) is not None else "")
    return f"{shown} {row.title}".strip() if shown else row.title


def number_of(slug: str, number=None) -> str:
    """What a task or step is called by: its own number, or the one in its folder."""
    if number is not None:
        return str(number)
    found = _LEADING.match(str(slug or ""))
    return found.group(1) if found else ""


def find(said: str) -> dict:
    """The task or step a reference names, the way the person says it.

    ``{"ok": True, "id", "name"}``, or ``{"ok": False, "why"}`` with the words
    to say back, and ``choices`` when a name fits more than one. Numbers first:
    "58" is task 58, "62-18" and "62 dash 18" its step 18, "19-4-1" step 1
    inside step 19-04. Anything else is read as words of a name, and has to
    fit one live task or step and no other.
    """
    text = str(said or "").strip()
    if not text:
        return {"ok": False, "why": _w("No task or step was named.")}
    st = _store()
    if st is None:
        return {"ok": False, "why": _w("Rouh's register of tasks is not open on this machine.")}
    numbers = [int(n) for n in _NUMBERS.findall(text)]
    if numbers and _REF_WORDS.match(_NUMBERS.sub(" ", text)):
        return _by_numbers(st, numbers)
    return _by_name(st, text)


def _by_numbers(st: objects.ObjectStore, numbers: list[int]) -> dict:
    task = st.numbered_task(numbers[0])
    if task is None:
        return {"ok": False, "why": f"{_w("There is no task ")}{numbers[0]}."}
    at, shown = task, str(task.number)
    rest = numbers[1:]
    # "62-18" is said with the task's number again in front of the step's, and
    # so is written in its folder; "62-18-2" goes one deeper.
    for part in rest:
        kid = _kid_numbered(st, at, part)
        if kid is None:
            return {"ok": False, "why": f"{shown} {at.title} has no step {shown}-{part:02d}."}
        at = kid
        shown = number_of(kid.slug) or f"{shown}-{part:02d}"
    return {"ok": True, "id": at.id, "name": _label(at, shown)}


def _kid_numbered(st: objects.ObjectStore, parent, part: int):
    """The step under `parent` whose number ends in `part`, or None.

    Its row when it has one; a step folder a job wrote by hand that the rows
    have not taken in yet is taken in here (`owning.task_at`), because the
    person can see it on the page and names what they see."""
    for _kind, ident in st.children_of("task", parent.id, "task"):
        row = st.get_task(ident)
        if row is not None and _ends_in(row.slug, part):
            return row
    root = owning._workspace()
    if not root or not parent.folder:
        return None
    try:
        names = sorted(os.listdir(Path(root) / parent.folder))
    except OSError:
        return None
    for name in names:
        if _ends_in(name, part) and (Path(root) / parent.folder / name).is_dir():
            ident = owning.task_at(f"{parent.folder}/{name}")
            return st.get_task(ident) if ident else None
    return None


def _ends_in(slug: str, part: int) -> bool:
    found = _LEADING.match(str(slug or ""))
    return bool(found) and int(found.group(1).split("-")[-1]) == part


def _by_name(st: objects.ObjectStore, text: str) -> dict:
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in ("the", "task", "step")]
    if not words:
        return {"ok": False, "why": _w("No task or step was named.")}
    kept = archiving.archived(st)
    hits = []
    for row in st.list_tasks(limit=None):
        if row.id in kept or row.state == "done":
            continue
        hay = f"{row.title} {row.slug}".lower()
        if all(w in hay for w in words):
            hits.append(row)
    exact = [r for r in hits if r.title.strip().lower() == text.lower()]
    if len(exact) == 1:
        hits = exact
    if len(hits) == 1:
        row = hits[0]
        return {"ok": True, "id": row.id, "name": _label(row, number_of(row.slug, row.number))}
    if not hits:
        return {"ok": False, "why": f"{_w("No open task or step is called “")}{text}”."}
    return {"ok": False, "why": f"“{text}” fits {len(hits)}{_w(" tasks and steps: say which by number.")}",
            "choices": [_label(r, number_of(r.slug, r.number)) for r in hits[:12]]}
