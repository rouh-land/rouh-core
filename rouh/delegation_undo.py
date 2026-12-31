"""Putting one action of a delegate's back, at the owner's press (`undo`)."""
from __future__ import annotations

import asyncio

from .delegation_kinds import Refused, _models, _now, _store
from .delegation_record import log_act
from .delegation_scope import decision_task


async def undo(who, act_id) -> str:
    """Put one action of a delegate's back, at the owner's press."""
    from . import archiving, decisions, goals, quests
    from .decision_sources import hooks

    m = _models()
    a = await asyncio.to_thread(lambda: m.DelegateAct.objects.filter(
        user_id=str(who.user_id), org_id=str(who.org_id), id=int(act_id)).first())
    if a is None:
        raise Refused("That action is not there.")
    if a.undone_at:
        raise Refused("It was already undone.")
    if a.outcome != "done":
        raise Refused("Only something that was done can be undone.")
    u = a.undo or {}
    said = ""
    if a.act == "decide" and u.get("decision"):
        try:
            await asyncio.to_thread(decisions.undo, who, u["decision"])
            said = "Their answer was taken back before it went; the decision waits on you."
        except decisions.Refused:
            row = await asyncio.to_thread(decisions._row, who, u["decision"])
            task_id = decision_task(row) if row is not None else ""
            if row is not None and row.source == "goal" and task_id:
                step = await asyncio.to_thread(_task_row, task_id)
                goal = await asyncio.to_thread(goals.goal_above, step) if step else None
                if goal is not None and hooks.keeper is not None:
                    await asyncio.to_thread(goals.change_step, step, choice="", note="")
                    await hooks.keeper.step_status(who, goal, step.id, "not-started")
                    said = ("The step was opened again with their choice taken off; it asks "
                            "you now.")
            if not said:
                raise Refused("Their answer has already been carried out and its source "
                              "cannot take it back; answer it again yourself on the work.")
    elif a.act in ("step", "plan", "research") and (u.get("step") or u.get("added")
                                                     or "deadline" in u or u.get("streams")):
        goal = await asyncio.to_thread(_task_row, u.get("goal"))
        if u.get("added"):
            for ident in u["added"]:
                await asyncio.to_thread(archiving.archive, ident, True)
        if u.get("archived"):
            await asyncio.to_thread(archiving.archive, u["archived"], False)
        if u.get("step") and u.get("was"):
            step = await asyncio.to_thread(_task_row, u["step"])
            if step is not None:
                await asyncio.to_thread(goals.put_back, step, tuple(u["was"]))
        if "deadline" in u and goal is not None:
            await asyncio.to_thread(goals.set_deadline, goal, u["deadline"] or "")
        if u.get("streams") is not None and goal is not None:
            await asyncio.to_thread(_put_streams, goal, u["streams"])
        if hooks.keeper is not None:
            await hooks.keeper.tell(who)
        said = "Put back as it was before."
    elif a.act == "quest" and u.get("quest"):
        row = await asyncio.to_thread(quests.get, who, u["quest"])
        if row is None:
            raise Refused("The quest is not there any more.")
        if u.get("part"):
            await asyncio.to_thread(quests.write_brief, row, u["part"], u.get("text") or " ",
                                    "replace")
        if u.get("state") and hooks.heartbeat is not None:
            await hooks.heartbeat.work_state(who, row.id, paused=u["state"] == "paused")
        said = "Put back as it was before."
    else:
        raise Refused("There is nothing to put back for this one: what it started has run.")
    now = _now()
    await asyncio.to_thread(lambda: m.DelegateAct.objects.filter(id=a.id).update(
        outcome="undone", undone_at=now, undone_said=said))
    await asyncio.to_thread(log_act, who.user_id, who.org_id, None, "undo",
                            target_kind=a.target_kind, target=a.target, number=a.number,
                            title=a.title, said=f"‹Owner› undid what {a.contact_name} did: "
                                                f"{a.said} {said}", channel="settings")
    return said


def _task_row(task_id):
    st = _store()
    return st.get_task(task_id) if st is not None and task_id else None


def _put_streams(goal, streams) -> None:
    from . import goals

    folder, meta, block = goals._goal_block(goal)
    block[goals.STREAMS] = streams
    meta["goal"] = block
    goals._write_meta(folder, meta)
