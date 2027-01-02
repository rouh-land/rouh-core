"""The marks a person leaves on an object: kept, and seen.

`pin` keeps one. `mark_seen` puts out a row's dot, `mark_runs_seen` is the list of runs looked at in one
go, and `mark_runs_read` and `chat_passed_runs` say which results have really been in front of the person.
"""
from __future__ import annotations

import logging
import time
from typing import Iterable

from . import objects
from .owning_renaming import _write
from .owning_store import MAX_STEPS_DEEP, store
from .wording import w

log = logging.getLogger("rouh.owning")


# ---------------------------------------------------------------------------
# Keeping one, and renaming one
# ---------------------------------------------------------------------------
#
# Every row of a search result offers the same five: open it, open it in a new
# tab, pin it (but a task), rename it, delete it. The first two are the page's, **delete is
# `remove` above** - one cascade for every type, with the confirmation that
# names what else goes - and these two are the rest, here for the reason
# everything else in this module is here: one place the rest of Rouh reaches
# the five objects, so that "keep this" means the same thing whichever list it
# was said from.
#
# **A chat is not one of these.** Its writer is `conversations.py` and stays
# the only one: renaming a chat puts an emoji in front of the name, and that is
# not a column. `rouh/runtime.py` sends a chat's rename down the path it had.


def pin(kind: str, obj_id: str, on: bool = True) -> dict:
    """Keep this, or stop keeping it. The same word on a chat, a project, a run and an artifact.

    Never a task or a subtask, since 31 December 2026 (Petar, of the pin on them: "remove it"): the
    work he is on is kept in Active. What had been pinned keeps its mark in the table, unread.

    A mark the person sets, and nothing more: nothing in Rouh is archived or
    deleted on a clock any more, so the pin is not a reprieve from anything.
    It is the person saying this one matters, and it is offered on every row
    of a search result, which is why `project` and `run` have the column that
    a chat, a task and an artifact already had.
    """
    if kind == "task":
        return {"ok": False, "why": w("A task or a subtask is not pinned any more. Add it to Active instead.")}
    return _write(kind, obj_id, "pinned", bool(on))


def mark_seen(kind: str, obj_id: str, deep: bool = False) -> dict:
    """The person has looked at this. Its dot goes out.

    What takes the red dot off one row of the rail, and off the tab above it
    once nothing unseen is left. Opening a task, a step or a run is the whole
    of what "seen" means here - there is nothing to confirm and nothing to
    dismiss - and archiving a run says it too, which `objects.update_run` does
    for itself because a run is archived from three different places.

    `deep` is the dot itself being pressed rather than the row, and a
    **project** is always deep: a dot on a project only ever means "something
    in here", so the only honest way to clear it is to clear what it was
    pointing at. Without `deep` a task is that task and nothing under it,
    which is what makes the trail worth following - it keeps its dot while a
    step inside it is still unseen, and the person can see how far down the
    new thing is.

    Nothing here asks whether the row has stopped. The page only sends this
    about one that has something to clear, and a mark on a row that is still
    working costs a write and nothing else: the register clears it again the
    moment that row does stop (`objects._unseen_again`), which is the
    behaviour anybody would want from it anyway.
    """
    if not deep and kind != "project":
        return _write(kind, obj_id, "seen_at", time.time())
    st = store()
    if st is None or not obj_id:
        return {"ok": False, "why": "There is nothing to mark seen."}
    if kind not in ("task", "project"):
        return {"ok": False, "why": w("Only a task or a project holds anything.")}
    ids = [obj_id] if kind == "task" else []
    ids.extend(_tasks_under(st, obj_id))
    # Every id is offered and only the tasks among them match: the store writes
    # to the task table, so a project id in the list simply updates nothing
    # rather than needing a second query to take it back out.
    got = st.mark_seen(ids)
    log.info("marked %d of %d thing(s) under the %s %s as seen",
             got, len(ids), kind, obj_id)
    return {"ok": True, "seen": got}


def mark_runs_seen(run_ids: Iterable[str]) -> int:
    """A whole list of runs looked at in one go, which is landing on the list.

    The dot on a run's card says which run wants looking at; the dot on the tab
    over the list says the list does. Arriving at the list answers the second,
    and that is one act about twenty rows rather than twenty presses: one
    write each, one message, and one task list broadcast at the end of it.

    Returns how many were actually written, which is nothing more than a line
    in the log: a run the register has forgotten is a no-op here, the way an
    unknown id is everywhere else on this path.
    """
    st = store()
    if st is None:
        return 0
    when = time.time()
    done = 0
    for run_id in run_ids:
        if not run_id:
            continue
        try:
            if st.update_run(run_id, seen_at=when) is not None:
                done += 1
        except Exception:
            log.exception("could not mark the run %s seen", run_id)
    if done:
        log.info("marked %d run(s) seen: the runs list was opened", done)
    return done


def mark_runs_read(run_ids: Iterable[str]) -> list[str]:
    """These runs' results were on the person's screen: the run's own page, or its chat. Which were news.

    Apart from `mark_runs_seen`, which a glance at the whole list of runs also says. A failure seen no longer
    asks for them in Active, and a run seen gives way to the chat's next one there (`active_runs.py`), so it says
    only what has really been in front of them."""
    st = store()
    return st.mark_runs_read(run_ids) if st is not None else []


#: A run that stopped less than this before the person's message may not have been told yet: their words
#: were already on the way.
PASSED_AFTER_S = 60


def chat_passed_runs(chat_id: str) -> list[str]:
    """The person wrote in this chat, so it has moved past every run it started that had stopped by then."""
    st = store()
    if st is None or not chat_id:
        return []
    from .models.objects import Link

    ids = list(Link.objects.filter(rel="from", src_type="run", dst_type="chat", dst_id=chat_id)
               .order_by("-created_at").values_list("src_id", flat=True)[:300])
    return st.mark_runs_read(ids, before=time.time() - PASSED_AFTER_S)


def _tasks_under(st: objects.ObjectStore, obj_id: str) -> list[str]:
    """Every task and step below one object, however deep, ids only."""
    under: dict[str, list[str]] = {}
    for _src_type, src_id, dst_type, dst_id in st.owns_edges():
        if dst_type in objects.NESTS:
            under.setdefault(src_id, []).append(dst_id)
    out: list[str] = []
    want = [(obj_id, 0)]
    seen: set[str] = {obj_id}
    while want:
        at, depth = want.pop()
        if depth > MAX_STEPS_DEEP + 4:
            continue
        for kid in under.get(at, ()):
            if kid in seen:
                continue
            seen.add(kid)
            out.append(kid)
            want.append((kid, depth + 1))
    return out
