"""Giving an object an owner, taking it away, and which kinds a person may be offered as one.

`attach` is the one operation for every pair the ranking allows, `detach` undoes it, and
`detach_fork_into` cuts a fork off the chat it came off and files it under a task in one step.
"""
from __future__ import annotations

import logging

from . import forks, objects
from .owning_describing import owner_of
from .owning_store import store
from .wording import w

log = logging.getLogger("rouh.owning")


#: What a person may be offered as the owner of each kind, in the order the
#: dialog lists them. Straight out of `objects.RANK`: anything above it may own
#: it.
#:
#: **A project is on this list too, because a project may own a project.** That
#: is half of the nesting the hierarchy is made of and it was missing here
#: while the dialog was written for a ranking with nothing nesting in itself,
#: so a project was the one thing on the screen that could not be filed
#: anywhere. The other half, a task owning a task, is deliberately not offered:
#: every task the dialog lists is a numbered one, a task inside a task is a
#: step and a step has no number, so the one thing that choice could do is take
#: a number away (`objecttree.move` refuses it in those words).
OWNERS_FOR: dict[str, tuple[str, ...]] = {
    kind: tuple(k for k in objects.KINDS if objects.RANK[k] < objects.RANK[kind])
    for kind in objects.KINDS if objects.RANK[kind] > 0
}
OWNERS_FOR["project"] = ("project",)


# ---------------------------------------------------------------------------
# The one operation
# ---------------------------------------------------------------------------


def attach(kind: str, obj_id: str, owner_kind: str, owner_id: str) -> dict:
    """Give an object an owner. One upsert, the same one for every legal pair.

    Returns ``{"ok": True, "owner": {...}}`` or ``{"ok": False, "why": "..."}``
    with the store's own sentence, which says why the pair is refused.

    A chat has one owner like everything else, so attaching it to a task takes
    it out of the project it was in and attaching it to a project takes it away
    from its task. Which project a chat is in **is** this link since step
    three; there is no folder column beside it to keep in step.
    """
    st = store()
    if st is None:
        return {"ok": False, "why": "The object model is not on."}
    try:
        st.attach(owner_kind, owner_id, kind, obj_id)
    except objects.Refused as exc:
        return {"ok": False, "why": str(exc)}
    except Exception:
        log.exception("could not attach %s %s to %s %s", kind, obj_id, owner_kind, owner_id)
        return {"ok": False, "why": "That could not be written down."}
    return {"ok": True, "owner": owner_of(kind, obj_id)}


def detach(kind: str, obj_id: str) -> dict:
    """Take an object's owner away, leaving it an orphan, which is legal.

    Nothing else happens. What it owns stays its own, a run keeps its diff and
    its cost, and a chat that is loose again is a chat like any other: nothing
    counts down over it, here or anywhere.
    """
    st = store()
    if st is None:
        return {"ok": False, "why": "The object model is not on."}
    try:
        st.detach(kind, obj_id)
    except objects.Refused as exc:
        return {"ok": False, "why": str(exc)}
    return {"ok": True, "owner": None}


def detach_fork_into(chat_id: str, task_id: str) -> dict:
    """Detach a fork from the chat it came off and file it under a task, as
    one step. The same answer `attach` gives.

    Petar, 6 October 2026 (fr_efa418fa7e82): "when I detach a chat I have to
    pick which task I move it to, or else I am not detaching. this is done to
    prevent loose chats". So there is no detach without a task: no task, an
    archived one or one that is not there is refused, and the fork is left
    exactly where it was, still laid out beside its parent.

    The task first and the cut after it. An attach that is refused leaves the
    fork a fork, and nothing has to be put back; the cut cannot be refused
    once the fork is known to be one (`forks.detach`).
    """
    st = store()
    if st is None:
        return {"ok": False, "why": "The object model is not on."}
    if not forks.parent_of(chat_id):
        return {"ok": False, "why": "That chat is not a fork beside another one any more."}
    if not task_id:
        return {"ok": False, "why": f"{w("Pick the task it goes to: a fork is only detached ")}"
                f"{w("into a task, so no chat is left loose.")}"}
    task = st.get_task(task_id)
    if task is None:
        return {"ok": False, "why": w("That task is not there any more.")}
    if task.archived_at is not None:
        return {"ok": False, "why": w("That task is archived. Pick one that is still open.")}
    got = attach("chat", chat_id, "task", task_id)
    if got.get("ok"):
        forks.detach(chat_id)
    return got
