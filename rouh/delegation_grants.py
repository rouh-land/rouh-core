"""The grants trusted contacts hold, read: which goal, quest, task or step each is over.

The work a number or an id names (`_target_of`), a contact's records of the one permission
(`rouh/task_access.py`) as `Grant`s (`rows`, `listing`), and what each is called
(`code_of_row`, `name_of_row`). Nothing here writes; giving and taking back are in
`delegation_giving.py`."""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import owner as owners
from .delegation_kinds import ACTIVE, KIND_WORDS, Refused, _Who, _store, _tree
from .wording import w


def _task_of(ref):
    """The task or step a reference names: its number ("98"), a step's as it is said
    ("98-03", "98 03"), or its object id. None when there is none."""
    from . import pinning
    from .models import Task

    if ref.isdigit():
        return Task.objects.filter(number=int(ref)).first()
    if re.fullmatch(r"\d+(?:\s*[-.\s]\s*\d+)+", ref):
        found = pinning.find(ref)
        return Task.objects.filter(id=found["id"]).first() if found.get("ok") else None
    return Task.objects.filter(id=ref).first()


def _is_step(task) -> bool:
    """Whether a task row is a step: a task inside another task."""
    st = _store()
    owner = st.owner_of("task", task.id) if st is not None else None
    return bool(owner) and owner[0] == "task"


def step_code(task_id) -> str:
    """What a step is called by, "98-03", out of its folder; "" when it has none."""
    from . import searching
    from .models import Task

    folder = Task.objects.filter(id=str(task_id or "")).values_list("folder", flat=True).first()
    return searching.number_of_folder(folder or "")


def _target_of(kind: str, ref, who) -> tuple[str, int, str]:
    """(target, number, title) for a goal, quest, task or step named by number, id or
    record id. A step's number is the task it is in, and what it is called by is in its
    folder (`step_code`)."""
    from . import goals, quests

    ref = str(ref or "").strip().lstrip("#")
    if not ref:
        raise Refused(f"Which {kind}? Give its number.")
    if kind == "quest":
        if ref.startswith("record:"):
            row = quests.get(who, ref.split(":", 1)[1])
        else:
            row = quests.by_number(who, ref) if ref.isdigit() else None
            if row is None:
                row = quests.get(who, ref) if ref.isdigit() else None
        if row is None:
            raise Refused(f"There is no quest {ref}.")
        return str(row.id), int(row.task_number or 0), row.title
    task = _task_of(ref)
    if task is None:
        raise Refused(f"There is no {'step' if kind == 'step' else 'task'} {ref}.")
    if kind == "goal":
        folder = goals._folder(task)
        if folder is None or not goals.is_goal(goals._meta(folder)):
            raise Refused(f"{w("Task ")}{task.number} is not a goal.")
    if kind == "step":
        if not _is_step(task):
            raise Refused(f"{task.number or ref} “{task.title}{w("” is a task, not a step.")}")
        number = _top_number(task.id)
        return task.id, number, task.title
    if kind == "task" and _is_step(task):
        raise Refused(f"{step_code(task.id) or ref} “{task.title}” is a step: grant it as a step.")
    return task.id, int(task.number or 0), task.title


def _top_number(task_id) -> int:
    """The number of the task a step is in, however deep."""
    st = _store()
    if st is None:
        return 0
    seen, at = set(), str(task_id)
    while at and at not in seen:
        seen.add(at)
        row = st.get_task(at)
        if row is not None and row.number is not None:
            return int(row.number)
        owner = st.owner_of("task", at)
        at = owner[1] if owner and owner[0] == "task" else ""
    return 0


@dataclass
class Grant:
    """One record of the one permission (`rouh/task_access.py`) held by a trusted contact on a
    quest, a goal, a task or a step, as this module names it: `id` is the record's token."""

    id: str
    contact_id: int
    kind: str
    #: The goal's, task's or step's id, or the quest's record id.
    target: str
    #: The task the record is on (a quest's own task).
    task_id: str
    number: int
    title: str
    #: "decide", "edit" or "read".
    power: str
    pending: str = ""
    granted_by: str = ""
    created_at: float = 0.0
    rel: str = ""
    email: str = ""
    state: str = ACTIVE
    revoked_at: float = 0.0


#: A level as a grant says it, and back.
POWER_OF = {"view": "read", "edit": "edit", "decide": "decide"}
LEVEL_OF = {"read": "view", "edit": "edit", "decide": "decide"}


def _kind_of(tree, root, ident: str, who, quests_=None) -> tuple[str, str]:
    """(kind, target) of the task a record is on: a quest by its record id, a step, a goal, or
    a task. `quests_` is `quests.all_of(who)` when the caller already read it."""
    from . import goals, quests
    from . import trusted as trust

    if quests_ is None:
        quests_ = quests.all_of(who)
    q = next((q for q in quests_ if getattr(q, "task_id", "") == ident), None)
    if q is not None:
        return "quest", str(q.id)
    if tree.rows.get(tree.owner.get(ident, ""), {}).get("type") == "task":
        return "step", ident
    folder = (tree.rows.get(ident) or {}).get("folder") or ""
    if folder and goals.is_goal(trust.task_meta(root, folder)):
        return "goal", ident
    return "task", ident


def _number_in(tree, ident: str) -> int:
    """`_top_number`, from a tree already read."""
    seen: set = set()
    while ident and ident not in seen and (tree.rows.get(ident) or {}).get("type") == "task":
        seen.add(ident)
        number = tree.rows[ident].get("number")
        if number is not None:
            return int(number)
        ident = tree.owner.get(ident, "")
    return 0


def _records(user_id, org_id, contact) -> list[dict]:
    """Every record of a contact's on the owner's tasks, goals, quests and steps, switched on or
    not: the ones a person chose, never a tick's."""
    from . import sharing, taskshare, task_access

    if contact is None or not getattr(contact, "addresses", None):
        return []
    return [p for p in sharing.Guests().with_addresses(_Who(user_id, org_id), contact.addresses,
                                                     tasks_only=True)
            if taskshare.is_task(p["rel"]) and p.get("via") != task_access.TICK]


def _grants_of(user_id, org_id, contact, tree=None, *, found=None, quests_=None) -> list[Grant]:
    """`found` and `quests_` are their records (`_records`) and the owner's quests, when the
    caller read them for several contacts at once."""
    from . import taskshare, task_access

    found = _records(user_id, org_id, contact) if found is None else found
    if not found:
        return []
    tree = tree if tree is not None else _tree()
    root = task_access._root()
    if tree is None or not root:
        return []
    who = _Who(user_id, org_id)
    folders = {(r.get("folder") or "").strip("/"): i for i, r in tree.rows.items()
               if r.get("type") == "task" and r.get("folder")}
    out = []
    # The quests are read once for all of a contact's records, not once a record (29 November 2026).
    for p in found:
        ident = folders.get(taskshare.folder_of(p["rel"]).strip("/"), "")
        if not ident:
            continue
        if quests_ is None:
            from . import quests

            quests_ = quests.all_of(who)
        kind, target = _kind_of(tree, root, ident, who, quests_)
        number = 0
        if kind == "step":
            number = _number_in(tree, ident)
        else:
            raw = tree.rows[ident].get("number")
            number = int(raw) if raw is not None else 0
        out.append(Grant(id=p["token"], contact_id=contact.id, kind=kind, target=target,
                         task_id=ident, number=number,
                         title=tree.rows[ident].get("title") or p.get("title") or "",
                         power=POWER_OF.get(p["role"], "read"), pending=p.get("pending") or "",
                         granted_by=p.get("granted_by") or "", created_at=p.get("created_at") or 0,
                         rel=p["rel"], email=p["email"]))
    return out


def _row_dict(d) -> dict:
    from . import quests

    href = ""
    if d.kind == "quest" and d.number:
        href = quests.address(_QuestRef(d.number))
    else:
        from .models import Task

        folder = Task.objects.filter(id=d.target).values_list("folder", flat=True).first()
        if folder:
            from . import goals

            href = "/task/" + folder + ("/" + goals.PAGE if d.kind == "goal" else "")
    return {"id": d.id, "contact": d.contact_id, "kind": d.kind, "target": d.target,
            "number": d.number, "code": code_of_row(d), "title": d.title, "power": d.power,
            "pending": d.pending, "state": d.state,
            "granted_by": owners.word(d.granted_by) if d.granted_by else "",
            "created_at": d.created_at, "revoked_at": d.revoked_at, "href": href,
            "name": name_of_row(d)}


class _QuestRef:
    def __init__(self, number):
        self.task_number = number


def code_of_row(d) -> str:
    """What a grant's work is called by: "101" for a goal, "98-03" for a step, or "" when
    it has no number. A step gone since says the task it was in: "in 98"."""
    kind = d["kind"] if isinstance(d, dict) else d.kind
    number = d["number"] if isinstance(d, dict) else d.number
    if kind == "step":
        if isinstance(d, dict) and d.get("code"):
            return d["code"]
        target = d["target"] if isinstance(d, dict) else d.target
        return step_code(target) or (f"in {number}" if number else "")
    return str(number) if number else ""


def name_of_row(d) -> str:
    """"goal 101 “Legal side of open-sourcing Rouh”", or "step 98-03 “Draft the
    licence”", as it is said everywhere."""
    kind = d["kind"] if isinstance(d, dict) else d.kind
    title = d["title"] if isinstance(d, dict) else d.title
    code = code_of_row(d)
    return f"{KIND_WORDS.get(kind, kind)} {code} “{title}”" if code else \
        f"{KIND_WORDS.get(kind, kind)} “{title}”"


def rows(user_id, org_id, contact_id=None, *, active: bool = True) -> list[Grant]:
    """The records trusted contacts hold on the owner's quests, goals, tasks and steps: one
    contact's, or everybody's. `active` is kept for its callers; a record taken away is gone,
    and what it was is in the record of acts."""
    from . import trusted

    store = trusted.TrustStore()
    contacts = ([store.get(str(user_id), str(org_id), contact_id)] if contact_id is not None
                else store.all(str(user_id), str(org_id)))
    return _grants_of_all(user_id, org_id, [c for c in contacts if c is not None], _tree())


def _grants_of_all(user_id, org_id, contacts, tree) -> list[Grant]:
    """`rows` for these contacts, their records and the quests read once for all of them, and
    each task's meta from one read (`taskmeta.read_once`)."""
    from . import quests, sharing, taskmeta

    who = _Who(user_id, org_id)
    held = sharing.Guests().chosen_tasks(who, contacts)
    if tree is None or not any(held.values()):
        return []
    quests_ = quests.all_of(who)
    out: list[Grant] = []
    with taskmeta.read_once():
        for c in contacts:
            out += _grants_of(user_id, org_id, c, tree=tree, found=held.get(c.id, []),
                              quests_=quests_)
    return sorted(out, key=lambda d: (d.kind, d.number, d.id))


def listing(user_id, org_id, contact_id) -> list[dict]:
    return [_row_dict(d) for d in rows(user_id, org_id, contact_id)]
