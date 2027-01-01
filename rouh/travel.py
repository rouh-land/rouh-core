"""Travel, at /travel: a packing list that knows which trip it is for.

‹owner›, 1 January 2027, of the travel list he kept in Notion: "I can just pack luggage without thinking about what to
take". So the list is two things:

- **The whole list** (`TravelList`), in the person's own words: groups that are on every trip (`always`), groups that
  come up when the trip fits (`switch`: winter, beach, golf), and what is checked at the front door (`door`). A new
  person starts with `STARTER`. Pressing things on a trip never changes it.
- **Trips** (`TravelTrip`), each worked out from it while it is read (`seen`): the basics, the groups that are on, a
  number on what goes by nights (`many`), less what is left out, plus what only this trip has. A trip comes from the
  calendar or is begun by hand (`rouh/travel_read.py`), and every one starts with nothing packed.

After a trip that was packed for there is one question: what was missed, and what was never used (`done`). What was missed goes on
the whole list, what was never used is left out of the next suitcase until it is put back, and a number the person
changed is how many they take from then on. `reopen` takes all of that back before it is answered again.

Every row is read and written by organisation and account together, one change at a time under a lock, so two devices
pressing at once lose nothing.
"""
from __future__ import annotations

import logging
import secrets
import time
from datetime import date, datetime, timedelta

from . import clock

log = logging.getLogger("rouh.travel")

ALWAYS, SWITCH, DOOR = "always", "switch", "door"
OPEN, DONE, DISMISSED = "open", "done", "dismissed"
SCENES = ("snow", "sun", "city", "hills")
#: The most of each a list can hold, so a mistake cannot make a page nobody can open.
GROUPS, THINGS, EXTRA = 60, 400, 100
#: Nobody packs more than this many of one thing by the nights: they wash.
MOST_DAYS = 10
#: How long after a trip its question is still asked, and how long Rouh may take to choose the groups.
ASK_DAYS, CHOOSING = 30, 150


class Refused(ValueError):
    """Said to the person as it is."""


def _new() -> str:
    return secrets.token_hex(4)


#: The list somebody starts with: * is never without it, and ~ how many a night.
STARTER = (
    ("Clothes", ALWAYS, "*Underwear~1|*Socks~1|T-shirts~1|Trousers~.33|Jumper or hoodie|Pyjamas|Belt|Shoes|Smart outfit|Sports kit"),
    ("Bathroom", ALWAYS, "*Toothbrush|*Toothpaste|Deodorant|Razor|Shampoo|Face cream|Hairbrush|Nail scissors|Plasters|*Medicine you take"),
    ("Electronics", ALWAYS, "*Phone charger|Laptop|Laptop charger|Headphones|Power bank"),
    ("Papers", ALWAYS, "*Health insurance card|Driving licence|Some cash"),
    ("Cold weather", SWITCH, "*Warm coat|Gloves|Hat|Scarf|Thermal layer~.33|Warm shoes|Lip balm"),
    ("Warm weather", SWITCH, "Shorts~.33|Sunglasses|Sun cream|Sandals|Cap|Insect spray"),
    ("Beach", SWITCH, "Swimwear|Beach towel|Flip-flops|Beach bag"),
    ("Skiing", SWITCH, "*Ski jacket|*Ski trousers|*Goggles|Helmet|Ski gloves|Ski socks~.33|Ski pass"),
    ("Hiking", SWITCH, "Hiking boots|Rain jacket|Backpack|Water bottle|Blister plasters"),
    ("City", SWITCH, "Comfortable shoes|Umbrella|Day bag"),
    ("Work", SWITCH, "Smart clothes~.5|Notebook|Business cards|Work badge"),
    ("Abroad", SWITCH, "Travel adapter|Foreign currency|Visa or entry papers"),
    ("Children", SWITCH, "Children's clothes|Snacks|Favourite toy|Children's medicine"),
    ("Pet", SWITCH, "Lead|Food|Bowl|Vaccination papers"),
    ("Last check", DOOR, "*Passport or ID|*Wallet|*Phone|*Keys|Heating off|Windows shut|Rubbish out"),
)


def starter() -> list[dict]:
    groups = []
    for name, when, things in STARTER:
        items = []
        for one in things.split("|"):
            words, _, each = one.lstrip("*").partition("~")
            items.append(_item(words, b=one.startswith("*"), each=float(each or 0)))
        groups.append({"id": _new(), "name": name, "when": when, "items": items})
    return groups


def _item(words: str, *, b: bool = False, each: float = 0) -> dict:
    return {"id": _new(), "words": words, "b": b, "each": each, "unused": False}


# --- rows, always somebody's --------------------------------------------------------------------


def _mine(who) -> dict:
    return {"org_id": str(who.org_id or ""), "user_id": str(who.user_id)}


def rows(who):
    from .models import TravelTrip

    return TravelTrip.objects.filter(**_mine(who))


def the_list(who, *, change: bool = False, make: bool = True):
    """The person's whole list, made from the starting one the first time it is asked for."""
    from .models import TravelList

    found = (TravelList.objects.select_for_update() if change else TravelList.objects).filter(**_mine(who)).first()
    if found is None and make:
        TravelList.objects.get_or_create(**_mine(who), defaults={"groups": starter(), "updated_at": time.time()})
        return the_list(who, change=change, make=False)
    return found


def today_of(who) -> date:
    return datetime.now(clock.zone_of(who)).date()


def get(who, number: int, *, change: bool = False):
    row = (rows(who).select_for_update() if change else rows(who)).filter(id=number).first()
    if row is None:
        raise Refused("That trip is not here any more.")
    return row


# --- what a trip takes ---------------------------------------------------------------------------


def nights(row) -> int:
    return max(0, (row.end - row.start).days)


def days(n: int) -> int:
    """How many days' worth of clothes a trip of `n` nights takes."""
    return min(n + 1, MOST_DAYS)


def many(each: float, n: int) -> int:
    return max(1, round(each * days(n))) if each else 0


def when_said(start: date, end: date, today: date) -> str:
    """ "Sat 6 to Sat 13 February", with the year when it is not this one."""
    year = f" {end.year}" if end.year != today.year and abs((end - today).days) > 120 else ""
    if start == end:
        return f"{start:%a} {start.day} {start:%B}{year}"
    first = f"{start:%a} {start.day}" + ("" if start.month == end.month else f" {start:%B}")
    return f"{first} to {end:%a} {end.day} {end:%B}{year}"


def state_of(row, today: date) -> str:
    if row.state != OPEN:
        return row.state
    if row.end < today:
        return "back" if row.packed and (today - row.end).days <= ASK_DAYS else DONE
    return "ahead" if row.start >= today else "away"


def choosing(row) -> bool:
    return bool(row.choosing_at) and time.time() - row.choosing_at < CHOOSING


def light(row, today: date) -> dict:
    """A trip as a line in a list."""
    from . import travel_posters

    return {"id": row.id, "place": row.place, "when": when_said(row.start, row.end, today), "start": row.start.isoformat(),
            "scene": row.scene, "state": state_of(row, today), "poster": travel_posters.address(row)}


def seen(row, groups: list[dict], today: date) -> dict:
    """One trip as its page reads it, worked out from the whole list as it is now."""
    from . import travel_pics

    n, on, off, packed = nights(row), set(row.on), set(row.off), row.packed

    def thing(item: dict, g: dict) -> dict:
        count = row.counts.get(item["id"]) or many(item.get("each") or 0, n)
        return {"id": item["id"], "words": item["words"], "b": bool(item.get("b")), "n": count,
                "in": item["id"] in packed, "pic": travel_pics.of(item, g)}

    def added(item: dict, g: dict) -> dict:
        return {"id": item["id"], "words": item["words"], "b": False, "n": 0, "in": item["id"] in packed, "extra": True,
                "pic": travel_pics.of(item, g)}

    shown, door, out = [], [], []
    for g in groups:
        if g["when"] == SWITCH and g["id"] not in on:
            continue
        items = []
        for item in g["items"]:
            # Put aside after an earlier trip, unless this one already has it in.
            aside = item.get("unused") and item["id"] not in packed
            if item["id"] in off or aside:
                out.append({"id": item["id"], "words": item["words"], "why": "" if item["id"] in off else "unused",
                            "pic": travel_pics.of(item, g)})
            else:
                items.append(thing(item, g))
        if g["when"] == DOOR:
            door += items
            continue
        items += [added(x, g) for x in row.extra if x.get("group") == g["id"]]
        shown.append({"id": g["id"], "name": g["name"], "items": items})
    # Something only this trip has, whose group is gone or off since, is still on it.
    placed = {i["id"] for g in shown for i in g["items"]}
    lost = [x for x in row.extra if x["id"] not in placed]
    if lost and shown:
        shown[0]["items"] += [added(x, shown[0]) for x in lost]
    # What this trip is for comes first, under the switches that brought it; the list itself keeps its own order.
    shown.sort(key=lambda g: g["id"] not in on)
    weather = {k: row.weather.get(k) for k in ("low", "high", "sky", "kind")} if row.weather.get("low") is not None else None
    return {**light(row, today), "away": (row.start - today).days, "nights": n,
            "weather": weather, "from": row.source, "choosing": choosing(row),
            "switches": [{"id": g["id"], "name": g["name"], "on": g["id"] in on, "pic": travel_pics.of_group(g)} for g in groups if g["when"] == SWITCH],
            "groups": shown, "door": door,
            "door_name": next((g["name"] for g in groups if g["when"] == DOOR), ""), "out": out, "learned": _learned(row, groups)}


def _learned(row, groups: list[dict]) -> dict | None:
    from . import travel_pics

    got = row.learned or {}
    if row.state != DONE or not got:
        return None
    held = {i["id"]: (i, g) for g in groups for i in g["items"]}
    return {"missed": [{k: m.get(k) for k in ("id", "words", "group", "had")} for m in got.get("missed") or []],
            "unused": [{"id": u["id"], "words": u["words"], "pic": travel_pics.of(*held.get(u["id"], (u, None)))}
                       for u in got.get("unused") or []], "sorting": bool(got.get("sorting"))
            and time.time() - float(got.get("at") or 0) < CHOOSING}


def one(who, number: int) -> dict:
    return seen(get(who, number), the_list(who).groups, today_of(who))


def page(who) -> dict:
    """The trip that matters now, whole, and the others as lines."""
    today = today_of(who)
    ahead = list(rows(who).filter(state=OPEN, end__gte=today).order_by("start", "id")[:20])
    over = list(rows(who).filter(end__lt=today).exclude(state=DISMISSED).order_by("-end", "-id")[:20])
    states = [(r, state_of(r, today)) for r in over]
    ask = next((r for r, s in states if s == "back"), None)
    now = ahead[0] if ahead else None
    groups = the_list(who).groups
    return {"trip": seen(now, groups, today) if now else None, "others": [light(r, today) for r in ahead[1:]],
            "ask": light(ask, today) if ask else None,
            "past": [light(r, today) for r, s in states if r is not ask and (s == "back" or r.packed)]}


# --- changing a trip -----------------------------------------------------------------------------


def _words(value, most: int = 120) -> str:
    said = " ".join(str(value or "").split())[:most]
    if not said:
        raise Refused("Say what it is.")
    return said


def _day(value) -> date:
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        raise Refused("Say which day you leave.") from None


def _nights(value) -> int:
    try:
        return max(0, min(365, int(value)))
    except (TypeError, ValueError):
        raise Refused("Say how many nights.") from None


def _find(groups: list[dict], item_id: str) -> tuple[dict, dict]:
    for g in groups:
        for item in g["items"]:
            if item["id"] == item_id:
                return g, item
    raise Refused("That is not on your list any more.")


def begin(who, place, start, n) -> int:
    """A trip begun by hand. What fits it is chosen after (`travel_read.choose`)."""
    from .models import TravelTrip

    first = _day(start)
    row = TravelTrip.objects.create(**_mine(who), source="you", place=_words(place, 80), start=first,
                                    end=first + timedelta(days=_nights(n)), moved=True, choosing_at=time.time(),
                                    created_at=time.time())
    return row.id


def change(who, number: int, op: dict) -> dict:
    """One change of one trip, and the trip after it."""
    from django.db import transaction

    act, item = str(op.get("act") or ""), str(op.get("item") or "")
    extra: dict = {}
    with transaction.atomic():
        whole = the_list(who, change=act in ("keep", "out", "done", "reopen"))
        row = get(who, number, change=True)
        groups = whole.groups
        if act == "pack":
            if op.get("on"):
                row.packed.setdefault(item, int(time.time()))
                row.used_at = row.used_at or time.time()
            else:
                row.packed.pop(item, None)
        elif act == "repack":
            row.packed = {str(i): int(time.time()) for i in (op.get("items") or [])[:THINGS]}
        elif act == "again":
            extra["was"], row.packed = list(row.packed), {}
        elif act == "count":
            row.counts[item] = max(1, min(99, int(op.get("n") or 1)))
        elif act == "out":
            only_here = _extra(row, item)
            row.extra = [x for x in row.extra if x["id"] != item]
            row.off = [i for i in row.off if i != item] + ([item] if op.get("on") and not only_here else [])
            row.packed.pop(item, None)
            if not op.get("on"):
                _find(groups, item)[1]["unused"] = False
                _save(whole)
                if row.learned:
                    row.learned["unused"] = [u for u in row.learned.get("unused") or [] if u["id"] != item]
                    added = [m for m in row.learned.get("missed") or [] if m["id"] == item and not m.get("had")]
                    if added:   # what this trip put on the list, off it again
                        row.learned["missed"] = [m for m in row.learned["missed"] if m not in added]
                        for g in groups:
                            g["items"] = [i for i in g["items"] if i["id"] != item]
                        _save(whole)
        elif act == "group":
            group = str(op.get("group") or "")
            if not any(g["id"] == group and g["when"] == SWITCH for g in groups):
                raise Refused("That group is not on your list any more.")
            row.on = [g for g in row.on if g != group] + ([group] if op.get("on") else [])
            row.chose, row.choosing_at = True, 0
        elif act == "add":
            if len(row.extra) >= EXTRA:
                raise Refused("That is as much as one trip can hold.")
            extra["added"] = _new()
            row.extra.append({"id": extra["added"], "group": str(op.get("group") or ""), "words": _words(op.get("words"))})
        elif act == "keep":
            kept = next((x for x in row.extra if x["id"] == item), None)
            if kept is None:
                raise Refused("That is not on this trip any more.")
            group = next((g for g in groups if g["id"] == kept["group"]), groups[0] if groups else None)
            if group is None:
                raise Refused("Your list has no group to put it in.")
            group["items"].append({**_item(kept["words"]), **{k: kept[k] for k in ("id", "pic") if k in kept}})
            row.extra = [x for x in row.extra if x["id"] != item]
            _save(whole)
        elif act == "days":
            place = _words(op.get("place"), 80)
            start = _day(op.get("start"))
            end = start + timedelta(days=_nights(op.get("nights")))
            if place != row.place or (start, end) != (row.start, row.end):
                if place != row.place:
                    row.map_name = ""
                if start > row.start:
                    row.ready_told_at = 0
                row.place, row.start, row.end, row.moved, row.weather = place, start, end, True, {}
                row.choosing_at = time.time()
        elif act in ("dismiss", "undismiss"):
            row.state = DISMISSED if act == "dismiss" else OPEN
        elif act == "done":
            _learn(row, whole, op)
        elif act == "reopen":
            extra["was"], extra["missed"] = _unlearn(row, whole)
        else:
            raise Refused("That is not something a trip can do.")
        row.save()
    return {**seen(row, groups, today_of(who)), **extra}


def _extra(row, item: str) -> bool:
    return any(x["id"] == item for x in row.extra)


def _save(whole) -> None:
    whole.updated_at = time.time()
    whole.save(update_fields=["groups", "updated_at"])


# --- after the trip ------------------------------------------------------------------------------


def _learn(row, whole, op: dict) -> None:
    """What was missed goes on the list, what was never used is left out next time, and the numbers taken are kept."""
    if row.state == DONE:
        return
    groups, missed, unused, each = whole.groups, [], [], []
    everything = {i["words"].casefold(): (g, i) for g in groups for i in g["items"]}
    for said in (op.get("missed") or [])[:40]:
        words = " ".join(str(said or "").split())[:120]
        if not words:
            continue
        found = everything.get(words.casefold())
        if found:
            missed.append({"id": found[1]["id"], "words": found[1]["words"], "group": found[0]["name"], "had": True,
                           "aside": bool(found[1].get("unused"))})
            found[1]["unused"] = False
            continue
        group = next((g for g in groups if g["when"] == ALWAYS), groups[0] if groups else None)
        if group is None:
            continue
        item = _item(words)
        group["items"].append(item)
        everything[words.casefold()] = (group, item)
        missed.append({"id": item["id"], "words": words, "group": group["name"], "had": False})
    for item_id in (op.get("unused") or [])[:THINGS]:
        for g in groups:
            for item in g["items"]:
                if item["id"] == item_id and not item.get("unused"):
                    item["unused"] = True
                    unused.append({"id": item["id"], "words": item["words"]})
    worth = days(nights(row))
    for g in groups:
        for item in g["items"]:
            count = row.counts.get(item["id"])
            if count and item["id"] in row.packed and item.get("each") and count != many(item["each"], nights(row)):
                each.append({"id": item["id"], "was": item["each"]})
                item["each"] = round(count / worth, 3)
    row.state = DONE
    row.learned = {"at": time.time(), "missed": missed, "unused": unused, "each": each,
                   "sorting": any(not m["had"] for m in missed)}
    _save(whole)


def _unlearn(row, whole) -> tuple[list, list]:
    """Takes back what `_learn` did, so the question can be answered again."""
    got = row.learned or {}
    added = {m["id"] for m in got.get("missed") or [] if not m.get("had")}
    aside = {m["id"] for m in got.get("missed") or [] if m.get("aside")}
    unused = {u["id"] for u in got.get("unused") or []}
    each = {e["id"]: e["was"] for e in got.get("each") or []}
    for g in whole.groups:
        g["items"] = [i for i in g["items"] if i["id"] not in added]
        for item in g["items"]:
            if item["id"] in unused or item["id"] in aside:
                item["unused"] = item["id"] in aside
            if item["id"] in each:
                item["each"] = each[item["id"]]
    _save(whole)
    row.state, row.learned = OPEN, {}
    return sorted(unused), [m["words"] for m in got.get("missed") or []]


def placed(who, number: int, where: dict[str, str]) -> None:
    """What was missed, moved to the groups it fits ({item: group id}), once Rouh has chosen them (`travel_read.sort`)."""
    from django.db import transaction

    with transaction.atomic():
        whole = the_list(who, change=True)
        row = get(who, number, change=True)
        if row.state != DONE or not row.learned:
            return
        for m in row.learned.get("missed") or []:
            group = next((g for g in whole.groups if g["id"] == where.get(m["id"])), None)
            held = next(((g, i) for g in whole.groups for i in g["items"] if i["id"] == m["id"]), None)
            if m.get("had") or group is None or held is None or held[0] is group:
                continue
            held[0]["items"].remove(held[1])
            group["items"].append(held[1])
            m["group"] = group["name"]
        row.learned["sorting"] = False
        _save(whole)
        row.save(update_fields=["learned"])


# --- the whole list ------------------------------------------------------------------------------


def listed(who) -> dict:
    whole = the_list(who)
    return {"groups": _pictured(whole.groups), "note": whole.note}


def _pictured(groups: list[dict]) -> list[dict]:
    """The whole list with the picture of each thing, which the page draws."""
    from . import travel_pics

    return [{**g, "items": [{**i, "pic": travel_pics.of(i, g)} for i in g["items"]]} for g in groups]


def change_list(who, op: dict) -> dict:
    """One change of the whole list, and the list after it."""
    from django.db import transaction

    act, extra = str(op.get("act") or ""), {}
    with transaction.atomic():
        whole = the_list(who, change=True)
        groups = whole.groups

        def group(key="group") -> dict:
            found = next((g for g in groups if g["id"] == op.get(key)), None)
            if found is None:
                raise Refused("That group is not on your list any more.")
            return found

        def room() -> None:
            if sum(len(g["items"]) for g in groups) >= THINGS or len(groups) >= GROUPS:
                raise Refused("That is as much as one list can hold.")

        if act == "add":
            room()
            group()["items"].append(_item(_words(op.get("words"))))
        elif act == "item":
            item = _find(groups, str(op.get("item")))[1]
            if "words" in op:
                item["words"] = _words(op["words"])
                item.pop("pic", None)
            if "each" in op:
                item["each"] = max(0.0, min(10.0, float(op["each"] or 0)))
            for key in ("b", "unused"):
                if key in op:
                    item[key] = bool(op[key])
        elif act == "move":
            from_, item = _find(groups, str(op.get("item")))
            from_["items"].remove(item)
            group()["items"].append(item)
        elif act == "remove":
            from_, item = _find(groups, str(op.get("item")))
            extra["gone"] = {"words": item["words"], "group": from_["id"], "at": from_["items"].index(item), "item": item}
            from_["items"].remove(item)
        elif act == "drop":
            found = group()
            extra["gone"] = {"words": found["name"], "at": groups.index(found), "whole": found}
            groups.remove(found)
        elif act == "restore":
            _restore(groups, op.get("gone") or {}, room)
        elif act == "rename":
            group()["name"] = _words(op.get("name"), 60)
            group().pop("pic", None)
        elif act == "when":
            if op.get("when") not in (ALWAYS, SWITCH, DOOR):
                raise Refused("Say when the group comes up.")
            group()["when"] = op["when"]
        elif act == "newgroup":
            room()
            groups.append({"id": _new(), "name": _words(op.get("name"), 60), "when": SWITCH, "items": []})
        elif act == "note":
            whole.note = str(op.get("note") or "")[:4000]
            whole.save(update_fields=["note"])
        else:
            raise Refused("That is not something the list can do.")
        _save(whole)
    return {"groups": _pictured(whole.groups), "note": whole.note, **extra}


def _clean(item: dict) -> dict:
    return {"id": str(item.get("id") or _new())[:40], "words": _words(item.get("words")), "b": bool(item.get("b")),
            "each": max(0.0, min(10.0, float(item.get("each") or 0))), "unused": bool(item.get("unused")), **_pic(item)}


def _pic(x: dict) -> dict:
    """The picture a thing or a group was given, when it was."""
    from . import travel_pics

    n = x.get("pic")
    return {"pic": n} if isinstance(n, int) and 0 <= n < len(travel_pics.NAMES) else {}


def _restore(groups: list[dict], gone: dict, room) -> None:
    """Undo of a thing or a group taken off, with the ids it had, so trips that have it in still do."""
    room()
    at = max(0, int(gone.get("at") or 0))
    have = {i["id"] for g in groups for i in g["items"]} | {g["id"] for g in groups}
    if isinstance(gone.get("whole"), dict):
        g = gone["whole"]
        if g.get("id") in have:
            return
        groups.insert(at, {"id": str(g.get("id") or _new())[:40], "name": _words(g.get("name"), 60),
                           "when": g.get("when") if g.get("when") in (ALWAYS, SWITCH, DOOR) else SWITCH,
                           "items": [_clean(i) for i in (g.get("items") or [])[:THINGS]], **_pic(g)})
    elif isinstance(gone.get("item"), dict) and gone["item"].get("id") not in have:
        group = next((g for g in groups if g["id"] == gone.get("group")), groups[0] if groups else None)
        if group is None:
            raise Refused("Its group is not on your list any more.")
        group["items"].insert(at, _clean(gone["item"]))


__all__ = ["Refused", "begin", "change", "change_list", "get", "listed", "one", "page", "seen", "the_list"]
