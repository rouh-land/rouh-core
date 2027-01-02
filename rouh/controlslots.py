"""The Control room: the slots at the very top of the left column (`rouh/models/controlroom.py`).

The owner, 12 December 2026 (task 62, step 62-31), on what he does with browser tabs today:
"I start the task, job, I right click it and add it to a tab group that explains the job with
one word or one emoji ... I can have 5-10 tasks in parallel that I can read and work on while
others execute; quick visual at a glance; can stretch to 15-20; clear 'I am working on this' or
I delete the tab group and it is 'done' or I give up". And the same evening: "Control room
should be what you call desk. Another word is needed for the full history of active projects
and past projects" - which is History, at /control, where the old cluster map was.

So a slot is his alone: nothing is put in by Rouh unless he asks it to in a
chat (`rouh/activelist.py`, 25 December 2026), nothing old shows up, and a slot taken
out as Done or Dropped is kept and listed in History, from where it can be put back. A slot
holds one or more chats, runs, tasks or subtasks (a slot can mix them); each is in one slot in the room at most, so putting it
in a second moves it. Its state (working, your turn, quiet) and its unread count are worked out
by the page from what it already knows of each chat and run, so nothing here reads a list.

Every change is pushed to every open tab of the same person (`broadcast`), so two tabs and the
phone show the same slots at once. The page is given the slots with its first paint
(`page_state`, `CONTROL_SLOTS` in `web/views.py`) and reads nothing at its start.
"""
from __future__ import annotations

import logging
import time
from .wording import w

log = logging.getLogger(__name__)

#: The colours a slot may have. Never amber or green: those are the your-turn and working marks.
#: The slot colours, in the order the box offers them; seventeen since 13 December 2026 (Petar: "Colors
#: are not enough. We need like 15 at least."). The six before keep their names.
COLOURS = ("blue", "sky", "cyan", "teal", "indigo", "violet", "magenta", "rose", "red", "orange",
           "navy", "plum", "wine", "petrol", "brown", "slate", "stone")
#: A task or a subtask (a step) since 13 December 2026: the owner, "The subtasks have no way to be
#: added to the control room. And they need to be added. Just like chats." Its ref is the task's
#: id, which stays the same when it moves and its folder and number change.
#: A live space (`rouh/link/spaces.py`) since 18 December 2026: Petar, "Live spaces should be like any
#: other content ... I should be able to add it to Active." Its ref is the space's id.
KINDS = ("chat", "run", "task", "space")
HOWS = ("done", "dropped")
#: The group's name, at most: 12 until 13 December 2026, when the owner asked for 50, so the name
#: the Add box suggests is never cut short.
WORD_MAX = 50
#: How many slots History lists.
HISTORY_MAX = 300


def _whose(who) -> tuple[str, str]:
    return str(getattr(who, "org_id", "") or ""), str(getattr(who, "user_id", "") or "")


def _models():
    from .models import ControlItem, ControlSlot

    return ControlSlot, ControlItem


def _clean_word(word) -> str:
    return " ".join(str(word or "").split())[:WORD_MAX]


def _clean_emoji(emoji) -> str:
    return str(emoji or "").strip()[:16]


def _clean_colour(colour, fallback: str = "blue") -> str:
    colour = str(colour or "").strip().lower()
    return colour if colour in COLOURS else fallback


def _row(slot, items, folders=None) -> dict:
    folders = folders or {}
    return {
        "id": slot.id, "position": slot.position, "emoji": slot.emoji, "colour": slot.colour,
        "word": slot.word, "created_at": slot.created_at, "touched_at": slot.touched_at,
        "taken_out_at": slot.taken_out_at, "how": slot.how,
        "items": [{"id": i.id, "kind": i.kind, "ref": i.ref, "title": i.title, "position": i.position,
                   "opened_at": i.opened_at,
                   # A task's folder as it is now, so its page opens wherever it has moved to.
                   **({"folder": (folders.get(i.ref) or ("", ""))[0],
                       # Its own emoji, for its line under the slot's chevron (`taskicons.shown`).
                       "icon": (folders.get(i.ref) or ("", ""))[1]} if i.kind == "task" else {})}
                  for i in items],
    }


def _folders_of(ids) -> dict[str, tuple[str, str]]:
    """The folder and the emoji of each of these tasks as they are now, in one read; {} when they
    cannot be read."""
    if not ids:
        return {}
    try:
        from rouh import owning, taskicons
        st = owning.store()
        if st is None:
            return {}
        return {tid: (str(row.folder or ""),
                      taskicons.shown(str(getattr(row, "icon", "") or ""), str(row.title or ""))["icon"])
                for tid, row in st.get_tasks(sorted(ids)).items()}
    except Exception:
        log.exception("control room: the tasks' folders could not be read")
        return {}


def state(who) -> dict:
    """{slots: the room's, top first; history: every slot taken out, newest first}."""
    ControlSlot, ControlItem = _models()
    org_id, user_id = _whose(who)
    if not user_id:
        return {"slots": [], "history": [], "colours": list(COLOURS)}
    slots = list(ControlSlot.objects.filter(org_id=org_id, user_id=user_id, taken_out_at=0)
                 .order_by("position", "id"))
    gone = list(ControlSlot.objects.filter(org_id=org_id, user_id=user_id, taken_out_at__gt=0)
                .order_by("-taken_out_at")[:HISTORY_MAX])
    ids = [s.id for s in slots + gone]
    items: dict[int, list] = {i: [] for i in ids}
    for item in (ControlItem.objects.filter(org_id=org_id, user_id=user_id, slot_id__in=ids)
                 .order_by("position", "id")):
        items.setdefault(item.slot_id, []).append(item)
    folders = _folders_of({i.ref for many in items.values() for i in many if i.kind == "task"})
    return {"slots": [_row(s, items[s.id], folders) for s in slots],
            "history": [_row(s, items[s.id], folders) for s in gone],
            "colours": list(COLOURS)}


def page_state(who) -> dict:
    """What the page is given with its first paint. Never raises: a page without slots still opens."""
    try:
        return state(who)
    except Exception:  # noqa: BLE001 - the page opens whatever this says
        log.exception("control room: the slots could not be read for the page")
        return {"slots": [], "history": [], "colours": list(COLOURS)}


def _slot(who, slot_id, *, in_room: bool | None = True):
    ControlSlot, _ = _models()
    org_id, user_id = _whose(who)
    try:
        sid = int(slot_id)
    except (TypeError, ValueError):
        return None
    q = ControlSlot.objects.filter(org_id=org_id, user_id=user_id, id=sid)
    if in_room is True:
        q = q.filter(taken_out_at=0)
    elif in_room is False:
        q = q.filter(taken_out_at__gt=0)
    return q.first()


def _take_out_of_others(who, kind: str, ref: str, keep_slot: int | None) -> str:
    """The chat or run leaves any other slot in the room (one home). The word of the slot it left, or ""."""
    ControlSlot, ControlItem = _models()
    org_id, user_id = _whose(who)
    left = ""
    for item in ControlItem.objects.filter(org_id=org_id, user_id=user_id, kind=kind, ref=ref,
                                           slot__taken_out_at=0).select_related("slot"):
        if keep_slot is not None and item.slot_id == keep_slot:
            continue
        left = item.slot.word or item.slot.emoji or "another slot"
        item.delete()
    return left


def _next_position(who) -> int:
    ControlSlot, _ = _models()
    org_id, user_id = _whose(who)
    last = (ControlSlot.objects.filter(org_id=org_id, user_id=user_id, taken_out_at=0)
            .order_by("-position").values_list("position", flat=True).first())
    return (last + 1) if last is not None else 0


def _space_of(who, ref: str) -> str:
    """The title of this organisation's live space `ref`, or None when it has none by that id."""
    from .models import LinkSpace

    org_id, _ = _whose(who)
    row = LinkSpace.objects.filter(org_id=org_id, space_id=ref).values_list("title", flat=True).first()
    return None if row is None else " ".join(str(row or "").split())[:200]


def _title_of(kind: str, ref: str) -> str:
    """A chat's or a task's own title, kept with the item so History can name it when the page's
    lists are not loaded. '' when it cannot be read; the page then names it by what it is."""
    if kind == "task":
        try:
            from rouh import owning
            st = owning.store()
            row = st.get_task(ref) if st is not None else None
            return " ".join(str(getattr(row, "title", "") or "").split())[:200]
        except Exception:
            return ""
    if kind != "chat":
        return ""
    try:
        from rouh import conversations
        row = conversations.chat(ref) or {}
        return " ".join(str(row.get("title") or "").split())[:200]
    except Exception:
        return ""


def _task_of(ref: str, folder: str) -> str:
    """The id of the task named by its id or, from its own page, by its folder; "" when there is
    no such task. A task's page knows its folder, not its id (`owning.task_at`)."""
    from rouh import owning
    if folder:
        return owning.task_at(folder)
    try:
        st = owning.store()
        return ref if st is not None and st.get_task(ref) is not None else ""
    except Exception:
        log.exception("control room: the task %s could not be read", ref)
        return ""


def put(who, *, kind: str, ref: str, title: str = "", emoji: str = "", colour: str = "",
        word: str = "", slot_id=None, folder: str = "") -> dict:
    """Put a chat, run, task or live space in the room: in a new slot, or added to `slot_id`. {ok, did|why, slot}."""
    ControlSlot, ControlItem = _models()
    org_id, user_id = _whose(who)
    kind = str(kind or "")
    ref = str(ref or "").strip()
    folder = "/".join(p for p in str(folder or "").split("/") if p)
    if kind == "task" and (ref or folder):
        ref = _task_of(ref, folder)
        if not ref:
            return {"ok": False, "why": w("Rouh cannot find that task.")}
    if kind not in KINDS or not ref:
        return {"ok": False, "why": w("Say which chat, run, task or live space to add to Active.")}
    if kind == "space":
        space_title = _space_of(who, ref)
        if space_title is None:
            return {"ok": False, "why": "Rouh cannot find that live space."}
        title = " ".join(str(title or "").split())[:200] or space_title
    title = " ".join(str(title or "").split())[:200] or _title_of(kind, ref)
    now = time.time()
    if slot_id not in (None, ""):
        slot = _slot(who, slot_id)
        if slot is None:
            return {"ok": False, "why": "That group is not active any more."}
        if ControlItem.objects.filter(slot=slot, kind=kind, ref=ref).exists():
            return {"ok": True, "did": "It is already in that slot.", "slot": slot.id}
        left = _take_out_of_others(who, kind, ref, slot.id)
        last = ControlItem.objects.filter(slot=slot).order_by("-position").values_list("position", flat=True).first()
        ControlItem.objects.create(slot=slot, org_id=org_id, user_id=user_id, kind=kind, ref=ref, title=title,
                                   position=(last + 1) if last is not None else 0, added_at=now, opened_at=now)
        slot.touched_at = now
        slot.save(update_fields=["touched_at"])
        did = f"Added to Active, in {slot.word or slot.emoji}." + (f" It left {left}." if left else "")
        return {"ok": True, "did": did, "slot": slot.id}
    left = _take_out_of_others(who, kind, ref, None)
    slot = ControlSlot.objects.create(org_id=org_id, user_id=user_id, position=_next_position(who),
                                      emoji=_clean_emoji(emoji) or "📌", colour=_clean_colour(colour),
                                      word=_clean_word(word), created_at=now, touched_at=now)
    ControlItem.objects.create(slot=slot, org_id=org_id, user_id=user_id, kind=kind, ref=ref, title=title,
                               position=0, added_at=now, opened_at=now)
    # Which group it went into, by its name (trial 1442: "Added to Active" did not say where).
    did = (f"Added to Active, as {slot.word}." if slot.word else "Added to Active.") + (
        f" It left {left}." if left else "")
    return {"ok": True, "did": did, "slot": slot.id}


def edit(who, slot_id, *, emoji=None, colour=None, word=None) -> dict:
    slot = _slot(who, slot_id, in_room=None)
    if slot is None:
        return {"ok": False, "why": "There is no such slot."}
    fields = []
    if emoji is not None and _clean_emoji(emoji):
        slot.emoji = _clean_emoji(emoji)
        fields.append("emoji")
    if colour is not None:
        slot.colour = _clean_colour(colour, slot.colour)
        fields.append("colour")
    if word is not None:
        slot.word = _clean_word(word)
        fields.append("word")
    if fields:
        slot.save(update_fields=fields)
    return {"ok": True, "did": "Changed.", "slot": slot.id}


def order(who, ids) -> dict:
    """The room's slots in this order, top first. Slots not named keep their order after them."""
    ControlSlot, _ = _models()
    org_id, user_id = _whose(who)
    if not isinstance(ids, list):
        return {"ok": False, "why": "Give the slots in their new order."}
    slots = {s.id: s for s in ControlSlot.objects.filter(org_id=org_id, user_id=user_id, taken_out_at=0)}
    wanted = []
    for raw in ids:
        try:
            sid = int(raw)
        except (TypeError, ValueError):
            continue
        if sid in slots and sid not in wanted:
            wanted.append(sid)
    rest = sorted((s for s in slots.values() if s.id not in wanted), key=lambda s: (s.position, s.id))
    for n, sid in enumerate(wanted + [s.id for s in rest]):
        s = slots[sid]
        if s.position != n:
            s.position = n
            s.save(update_fields=["position"])
    return {"ok": True, "did": "Moved."}


def take_out(who, slot_id, how: str) -> dict:
    """Done or Dropped: out of the room, into History, items and all."""
    if how not in HOWS:
        return {"ok": False, "why": "Say done or dropped."}
    slot = _slot(who, slot_id)
    if slot is None:
        return {"ok": False, "why": "That group is not active."}
    slot.taken_out_at = time.time()
    slot.how = how
    slot.save(update_fields=["taken_out_at", "how"])
    return {"ok": True, "did": "Done." if how == "done" else "Dropped.", "slot": slot.id}


def put_back(who, slot_id, at=None) -> dict:
    """A slot from History back in the room, at the bottom; Undo is this too.

    Its chats and runs come back with it, except one that is in another slot in the room by now,
    which stays where it is (one home)."""
    ControlSlot, ControlItem = _models()
    org_id, user_id = _whose(who)
    slot = _slot(who, slot_id, in_room=False)
    if slot is None:
        return {"ok": False, "why": "That slot is not in History."}
    items = list(ControlItem.objects.filter(slot=slot))  # bounded: one slot's things
    moved = [i for i in items if ControlItem.objects.filter(
        org_id=org_id, user_id=user_id, kind=i.kind, ref=i.ref, slot__taken_out_at=0).exists()]
    # Refused before anything is taken out of it, so History keeps what it held. Undo (`at`) of a
    # slot that was empty when it was taken out brings it back empty.
    if len(moved) == len(items) and (items or at is None):
        return {"ok": False, "why": "Everything in it is in another slot now."}
    for item in moved:
        item.delete()
    slot.taken_out_at = 0
    slot.how = ""
    slot.position = _next_position(who)
    slot.touched_at = time.time()
    slot.save(update_fields=["taken_out_at", "how", "position", "touched_at"])
    if isinstance(at, int) and at >= 0:
        # Undo: back in the place it was taken out of.
        ids = list(ControlSlot.objects.filter(org_id=org_id, user_id=user_id, taken_out_at=0)
                   .exclude(id=slot.id).order_by("position", "id").values_list("id", flat=True))
        ids.insert(min(at, len(ids)), slot.id)
        order(who, ids)
    return {"ok": True, "did": "Back in Active.", "slot": slot.id}


def remove_item(who, item_id) -> dict:
    """One chat or run out of its slot. The last one cannot be: the slot is taken out instead."""
    _, ControlItem = _models()
    org_id, user_id = _whose(who)
    try:
        iid = int(item_id)
    except (TypeError, ValueError):
        return {"ok": False, "why": "Say which one."}
    item = ControlItem.objects.filter(org_id=org_id, user_id=user_id, id=iid).select_related("slot").first()
    if item is None:
        return {"ok": False, "why": "It is not in a slot."}
    if ControlItem.objects.filter(slot_id=item.slot_id).count() <= 1:
        return {"ok": False, "why": "It is the only one in its slot: take the slot out with Done or Dropped."}
    from . import active_hand

    active_hand.leaves(item)
    item.delete()
    return {"ok": True, "did": "Taken out of the slot."}


def opened(who, slot_id, item_id=None) -> dict:
    """The slot was opened, on this item: it opens on it next time, and is not quiet."""
    _, ControlItem = _models()
    slot = _slot(who, slot_id)
    if slot is None:
        return {"ok": False, "why": "That group is not active."}
    now = time.time()
    slot.touched_at = now
    slot.save(update_fields=["touched_at"])
    if item_id not in (None, ""):
        try:
            ControlItem.objects.filter(slot=slot, id=int(item_id)).update(opened_at=now)
        except (TypeError, ValueError):
            pass
    return {"ok": True, "did": ""}


def act(who, body: dict) -> dict:
    """One change, from the page's POST: {"do": put|edit|order|out|back|remove|run|opened, ...}."""
    do = str(body.get("do") or "")
    if do == "put":
        return put(who, kind=body.get("kind"), ref=body.get("ref"), title=body.get("title") or "",
                   emoji=body.get("emoji") or "", colour=body.get("colour") or "", word=body.get("word") or "",
                   slot_id=body.get("slot"), folder=str(body.get("folder") or ""))
    if do == "edit":
        return edit(who, body.get("slot"), emoji=body.get("emoji"), colour=body.get("colour"),
                    word=body.get("word"))
    if do == "order":
        return order(who, body.get("ids"))
    if do == "out":
        return take_out(who, body.get("slot"), str(body.get("how") or ""))
    if do == "back":
        at = body.get("at")
        return put_back(who, body.get("slot"), at if isinstance(at, int) and not isinstance(at, bool) else None)
    if do == "remove":
        return remove_item(who, body.get("item"))
    if do == "run":
        from . import active_hand

        return active_hand.set_run(who, body.get("run"), body.get("to"))
    if do == "opened":
        return opened(who, body.get("slot"), body.get("item"))
    return {"ok": False, "why": "Say what to do: put, edit, order, out, back, remove, run or opened."}


async def broadcast(who) -> None:
    """Every open tab of this person's hears the slots now."""
    import asyncio

    from . import runtime

    org_id, user_id = _whose(who)
    said = await asyncio.to_thread(state, who)
    for tab in list(runtime.Hub.sockets):
        me = getattr(tab, "me", None)
        if getattr(tab, "closed", False) or me is None or _whose(me) != (org_id, user_id):
            continue
        try:
            await tab.send({"type": "control_slots", **said})
        except Exception:
            log.exception("control room: a tab could not be told")


__all__ = ["COLOURS", "act", "broadcast", "page_state", "state"]
