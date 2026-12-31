"""What the person takes out of an opened group of Active by hand, with the × on its row, and puts back.

The owner, 31 December 2026: "When I open the group with multiple chats, I should be able to have an x on each run to
basically get rid of it from the group."

- **A job of a chat** (`set_run`) is kept on the run itself (`Run.by_hand`), so it holds after a reload and on every
  device: `out`, `back`, or "" for no word of theirs. Their word beats every rule about which jobs stand
  (`active_runs.by_hand`). Nothing is stopped or deleted. One that stops after it was taken out becomes `asked`
  (`objects_changing.update_run`): it stands again if it failed or asks something, and stays away if it finished.
- **A chat, job or task in a group of several** leaves with `controlslots.remove_item`, as its menu's "Take out of
  this group" always did. When something in it was working, that is remembered (`ControlAway`), and it is put back
  in its group if one of those jobs then fails or asks (`bring_back`). When they all finish well, it is forgotten.
"""
from __future__ import annotations

import asyncio
import logging
import time

log = logging.getLogger("rouh.active_hand")

WORDS = ("", "out", "back", "asked")
#: How often what was taken out while it worked is looked at. With nothing taken out it is one empty query.
EVERY = 15
#: The most jobs of one thing remembered, and things looked at in one beat.
MOST = 50


def _mine(who, run_id: str) -> bool:
    """Whether this job was started from a chat in one of this person's own groups."""
    from . import controlslots
    from .models import ControlItem
    from .models.objects import Link

    org_id, user_id = controlslots._whose(who)
    chats = Link.objects.filter(rel="from", src_type="run", src_id=run_id, dst_type="chat").values("dst_id")
    return bool(user_id) and ControlItem.objects.filter(org_id=org_id, user_id=user_id, kind="chat", ref__in=chats,
                                                        slot__taken_out_at=0).exists()


def set_run(who, run_id, to) -> dict:
    """One job of a chat out of its rows, or back among them. {ok, was}: `was` is what Undo sets again."""
    from . import outdated_runs
    from .models.objects import Run

    run_id, to = str(run_id or ""), str(to or "")
    if to not in WORDS:
        return {"ok": False, "why": "Say out or back."}
    if not run_id or not _mine(who, run_id):
        return {"ok": False, "why": "That job is not in one of your groups."}
    was = Run.objects.filter(id=run_id).values_list("by_hand", flat=True).first()
    if to == "back":
        outdated_runs.put_back(run_id)
    Run.objects.filter(id=run_id).update(by_hand=to)
    return {"ok": True, "did": "Back in the group." if to == "back" else "Taken out of the group.",
            "was": was or "", "runs": True}


def _working(kind: str, ref: str) -> list[str]:
    """The jobs going now in a chat, a task with its steps, or the job itself."""
    from . import activelist, owning, runs
    from .models.objects import Link

    if kind == "run":
        ids = [ref]
    else:
        chats = [ref] if kind == "chat" else []
        ids = []
        st = owning.store() if kind == "task" else None
        if st is not None:
            from .owning_marks import _tasks_under

            held = list(Link.objects.filter(rel="owns", src_type="task", src_id__in=[ref, *_tasks_under(st, ref)],
                                            dst_type__in=("run", "chat")).order_by("-created_at")
                        .values_list("dst_type", "dst_id")[:MOST * 4])
            ids = [i for k, i in held if k == "run"]
            chats = [i for k, i in held if k == "chat"]
        ids += Link.objects.filter(rel="from", src_type="run", dst_type="chat", dst_id__in=chats) \
            .order_by("-created_at").values_list("src_id", flat=True)[:MOST]
    rows = ((i, runs.row_for(i)) for i in dict.fromkeys(ids))
    return [i for i, rec in rows if rec and activelist.run_how(rec) == "going"][:MOST]


def leaves(item) -> None:
    """`item` is being taken out of its group: remember it while something in it works."""
    from .models import ControlAway

    ControlAway.objects.filter(org_id=item.org_id, user_id=item.user_id, kind=item.kind, ref=item.ref).delete()
    going = _working(item.kind, item.ref)
    if going:
        ControlAway.objects.create(slot_id=item.slot_id, org_id=item.org_id, user_id=item.user_id, kind=item.kind,
                                   ref=item.ref, title=item.title, position=item.position, opened_at=item.opened_at,
                                   away_at=time.time(), runs=going)


def bring_back() -> list[tuple[str, str]]:
    """Put back what now needs the person. Whose groups changed, as (org, user). Sync."""
    from . import activelist, runs
    from .models import ControlAway, ControlItem

    changed: list[tuple[str, str]] = []
    for away in ControlAway.objects.select_related("slot").order_by("id")[:MOST]:
        recs = [rec for rec in (runs.row_for(i) for i in away.runs) if rec]
        hows = [(activelist.run_how(rec), bool(rec.get("read"))) for rec in recs]
        needs = any(how == "asking" or (how == "stopped" and not read) for how, read in hows)
        if not needs and any(how == "going" for how, _ in hows):
            continue
        # The group may be done by now, or the thing back in a group by their own hand: then it is left as it is.
        if needs and not away.slot.taken_out_at and not ControlItem.objects.filter(
                org_id=away.org_id, user_id=away.user_id, kind=away.kind, ref=away.ref, slot__taken_out_at=0).exists():
            ControlItem.objects.create(slot=away.slot, org_id=away.org_id, user_id=away.user_id, kind=away.kind,
                                       ref=away.ref, title=away.title, position=away.position, added_at=time.time(),
                                       opened_at=away.opened_at)
            changed.append((away.org_id, away.user_id))
            log.info("back in its group in Active, it needs the person: %s %s", away.kind, away.ref)
        away.delete()
    return changed


async def loop() -> None:
    from types import SimpleNamespace

    from . import controlslots

    while True:
        await asyncio.sleep(EVERY)
        try:
            for org_id, user_id in dict.fromkeys(await asyncio.to_thread(bring_back)):
                await controlslots.broadcast(SimpleNamespace(org_id=org_id, user_id=user_id))
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("what was taken out of Active could not be looked at")
