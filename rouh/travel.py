"""Travel, at /travel: a packing list that knows which trip it is for.

‹owner›, 1 January 2027, of the travel list he kept in Notion: "I can just pack luggage without thinking about what to
take". So the list is two things:

- **The whole list** (`TravelList`), in the person's own words: groups that are on every trip (`always`), groups that
  come up when the trip fits (`switch`: winter, beach, golf), and what is checked at the front door (`door`). A new
  person starts with `STARTER`. Pressing things on a trip never changes it.
- **Trips** (`TravelTrip`), each with a list of its own (`kept`): a copy of the whole list, made the moment the person
  first does anything to the trip, and for the others once the day they leave is over (`_settle`). From then on nothing
  done to the whole list or to another trip reaches it, and it can be read years later. Until then it follows the whole
  list. What is on the page is worked out from it (`seen`): the basics, the groups that are on, a number on what goes by
  nights (`many`), less what is left out, plus what only this trip has. A trip comes from the calendar or is begun by
  hand (`rouh/travel_read.py`), and every one starts with nothing packed.

‹owner›, the same evening: "there is a list of travels, and they stay there ... Next time I'm going to a similar or the
same place, I can copy that". So `trips` is every trip, `copy_of` gives one the list of another with the numbers for its
own nights, and `similar` is the one worth offering. Each trip also has a to-do list, which is never copied.

‹owner›, 2 January 2027: "The todo list should come with every list. My todo list, her todo list and common todo list". So
what is to do is on the same row as the packing list it goes with (`TravelTrip.todo`) and is as private as that list, and
what all of them have to do is beside what one of is enough for (`party["todo"]`, `rouh/travel_share.py`).

What is not needed on a trip stays in the category it is in (`seen`, `out`), one press from being packed again.

‹owner›, 2 January 2027: "I feel like I need an extra line for clarification. Projector, Clarification: and hdmi". So a thing can
have a second, quieter line (`also`). Written on the whole list it is on every trip ahead too (`_carry`), but where the person
wrote another for one trip (`here`); a trip that is over keeps what it said. It is as private as the list it is on.

One thing can be in several groups, and a trip's list can be brought back to the whole one: `rouh/travel_same.py`.

After a trip that was packed for there is one question: what was missed, and what was never used (`done`). What was missed goes on
the whole list, what was never used is left out of the next suitcase until it is put back, and a number the person
changed is how many they take from then on. `reopen` takes all of that back before it is answered again.

Every row is read and written by organisation and account together, one change at a time under a lock, so two devices
pressing at once lose nothing.
"""
from __future__ import annotations

import copy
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
GROUPS, THINGS, EXTRA, TODO = 60, 400, 100, 100
#: How many trips that are over are read at a time, and how many ahead at the most.
PAGE = 40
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


def starter(made=STARTER) -> list[dict]:
    groups = []
    for name, when, things in made:
        items = []
        for one in things.split("|"):
            words, _, each = one.lstrip("*").partition("~")
            items.append(_item(words, b=one.startswith("*"), each=float(each or 0)))
        groups.append({"id": _new(), "name": name, "when": when, "items": items})
    return groups


def _item(words: str, *, b: bool = False, each: float = 0) -> dict:
    return {"id": _new(), "words": words, "b": b, "each": each, "unused": False}


# --- the quieter line under a thing ---------------------------------------------------------------

#: How long it can be: several medicines, by their names.
ALSO = 200


def _also(x: dict) -> dict:
    """What stands under a thing's words, when something does."""
    return {"also": x["also"]} if x.get("also") else {}


def _line(value) -> str:
    return " ".join(str(value or "").split())[:ALSO]


def _give(item: dict, also: str) -> None:
    """Puts the line under a thing, unless its words say so already ("Projector + hdmi")."""
    plain = also.casefold().removeprefix("and ").strip(" +&,")
    item.pop("also", None)
    if also and not (plain and plain in item["words"].casefold()):
        item["also"] = also


def _carry(who, groups: list[dict], item: dict) -> None:
    """What is written under a thing of the whole list, on the trips ahead that have a list of their own: under the same thing,
    or one of the same words that is on no list but the trip's. Never where the person wrote something else for that trip."""
    from . import travel_things

    known, said = {i["id"] for g in groups for i in g["items"]}, travel_things.key(item["words"])
    for row in rows(who).select_for_update().filter(state=OPEN, start__gte=today_of(who), kept__isnull=False):   # bounded: the trips ahead
        same = [i for i in [*(i for g in row.kept for i in g["items"]), *row.extra] if not i.get("here")
                and (i["id"] == item["id"] or i["id"] not in known and travel_things.key(i["words"]) == said)]
        for i in same:
            _give(i, item.get("also") or "")
        if same:
            row.save(update_fields=["kept", "extra"])


# --- rows, always somebody's --------------------------------------------------------------------


def _mine(who) -> dict:
    # Whoever does not pack for themselves has rows of their own beside the person's (`travel_people.Goer`).
    return {"org_id": str(who.org_id or ""), "user_id": str(who.user_id), "goer": str(getattr(who, "goer", "") or "")}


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


def groups_of(row, whole) -> list[dict]:
    """The list a trip is packed from: its own, or the whole list while nobody has touched the trip; without the groups
    somebody else on the trip has as theirs, such as the dog's."""
    groups = whole.groups if row.kept is None else row.kept
    return [g for g in groups if g["id"] not in row.lent] if row.lent else groups


def _hold(row, whole) -> None:
    """From here on this trip's list is its own."""
    if row.kept is None:
        row.kept = copy.deepcopy(whole.groups)


def _gone(g: dict, off: set) -> bool:
    """Whether a whole group is not needed on a trip: its id is then among what is taken off it."""
    return g["id"] in off and g["when"] != DOOR


def _settle(who, whole) -> None:
    """Before the whole list changes: a trip that began before today keeps the list as it was. One that begins today is
    still being packed, so what is added to the whole list this morning is on it."""
    rows(who).filter(kept__isnull=True, start__lt=today_of(who)).exclude(state=DISMISSED).update(kept=whole.groups)


def seen(who, row, whole, today: date) -> dict:
    """One trip as its page reads it."""
    from . import travel_pics, travel_same, travel_things

    groups, own = groups_of(row, whole), travel_things.own(who)
    at, live = travel_same.homes(groups, row.extra), {g["id"] for g in travel_same.active(row, groups)}
    n, on, off, packed = nights(row), set(row.on), set(row.off), row.packed

    def face(item: dict, g: dict) -> dict:
        return travel_things.face(item, (at.get(item["id"]) or [g])[0], own)   # one thing, one picture, in whichever group

    def beside(item: dict, g: dict) -> dict:
        names = [x["name"] for x in at.get(item["id"]) or [] if x["id"] != g["id"] and x["id"] in live]
        return {"with": names} if names else {}

    def thing(item: dict, g: dict) -> dict:
        count = row.counts.get(item["id"]) or many(item.get("each") or 0, n)
        return {"id": item["id"], "words": item["words"], **_also(item), "b": bool(item.get("b")), "n": count,
                "in": item["id"] in packed, **beside(item, g), **face(item, g)}

    def aside_(item: dict, g: dict) -> dict:
        return {"id": item["id"], "words": item["words"], **_also(item), "group": g["id"], "why": "" if item["id"] in off else "unused", **face(item, g)}

    def added(item: dict, g: dict) -> dict:
        return {"id": item["id"], "words": item["words"], **_also(item), "b": False, "n": 0, "in": item["id"] in packed, "extra": True,
                **beside(item, g), **face(item, g)}

    master = {x for g in whole.groups for x in (g["id"], g["name"].casefold())}   # a group only this trip has can be brought back to nothing
    shown, door, out, out_groups = [], [], [], []
    for g in groups:
        if _gone(g, off) and g["when"] != SWITCH:   # all of it is not needed this time: its name stays, and what is in it is a press away
            shown.append({"id": g["id"], "name": g["name"], "pic": travel_pics.of_group(g), **({} if (g["id"] in master or g["name"].casefold() in master) else {"own": True}), "items": []})
            out += [aside_(i, g) for i in g["items"]] + [aside_(x, g) for x in row.extra if x.get("group") == g["id"]]
            continue
        if _gone(g, off):   # switched off, and there again with its switch
            held = [i for i in g["items"] if i["id"] not in off and not i.get("unused")] + [x for x in row.extra if x.get("group") == g["id"] and x["id"] not in off]
            out_groups.append({"id": g["id"], "name": g["name"], "pic": travel_pics.of_group(g), "many": len(held)})
            continue
        if g["when"] == SWITCH and g["id"] not in on:
            continue
        items = []
        for item in g["items"]:
            # Put aside after an earlier trip, unless this one already has it in.
            aside = item.get("unused") and item["id"] not in packed
            if item["id"] in off or aside:
                out.append(aside_(item, g))
            else:
                items.append(thing(item, g))
        if g["when"] == DOOR:
            door += items
            continue
        items += [added(x, g) for x in row.extra if x.get("group") == g["id"] and x["id"] not in off]
        out += [aside_(x, g) for x in row.extra if x.get("group") == g["id"] and x["id"] in off]
        shown.append({"id": g["id"], "name": g["name"], "pic": travel_pics.of_group(g), **({} if (g["id"] in master or g["name"].casefold() in master) else {"own": True}), "items": items})
    # Something only this trip has, whose group is gone or off since, is still on it.
    placed = {i["id"] for g in shown for i in g["items"]}
    apart = {g["id"] for g in groups if _gone(g, off)}
    lost = [x for x in {x["id"]: x for x in row.extra}.values() if x["id"] not in placed and x["id"] not in off and x.get("group") not in apart]
    if lost and shown:
        shown[0]["items"] += [added(x, shown[0]) for x in lost]
    # What this trip is for comes first, under the switches that brought it; the list itself keeps its own order.
    shown.sort(key=lambda g: g["id"] not in on)
    weather = {k: row.weather.get(k) for k in ("low", "high", "sky", "kind")} if row.weather.get("low") is not None else None
    return {**light(row, today), "away": (row.start - today).days, "nights": n,
            "weather": weather, "from": row.source, "choosing": choosing(row),
            "todo": errands(row.todo),
            "like": similar(who, row, today), "copies": rows(who).exclude(id=row.id).exclude(state=DISMISSED).exists(),
            "switches": [{"id": g["id"], "name": g["name"], "on": g["id"] in on, "pic": travel_pics.of_group(g)} for g in groups if g["when"] == SWITCH],
            "groups": shown, "door": door,
            "door_name": next((g["name"] for g in groups if g["when"] == DOOR), ""), "out": out, "out_groups": out_groups, "learned": _learned(row, whole.groups, own)}


def errands(todos) -> list[dict]:
    """What is to do, as a page reads it."""
    return [{"id": d["id"], "words": d["words"], "done": bool(d.get("done"))} for d in todos or []]


def _learned(row, groups: list[dict], own: dict) -> dict | None:
    from . import travel_things

    got = row.learned or {}
    if row.state != DONE or not got:
        return None
    held = {i["id"]: (i, g) for g in groups for i in g["items"]}
    return {"missed": [{k: m.get(k) for k in ("id", "words", "group", "had")} for m in got.get("missed") or []],
            "unused": [{"id": u["id"], "words": u["words"], **_also(held.get(u["id"], (u, None))[0]), **travel_things.face(*held.get(u["id"], (u, None)), own)}
                       for u in got.get("unused") or []], "sorting": bool(got.get("sorting"))
            and time.time() - float(got.get("at") or 0) < CHOOSING}


def one(who, number: int) -> dict:
    return seen(who, get(who, number), the_list(who), today_of(who))


# --- every trip, and one as a copy of another -----------------------------------------------------


def _bag(row, groups: list[dict]) -> list[str]:
    """What goes in the suitcase of a trip, the door's things and what is not needed this time left out."""
    on, off = set(row.on), set(row.off)
    apart = {g["id"] for g in groups if _gone(g, off)}
    return list(dict.fromkeys([i["id"] for g in groups if g["when"] != DOOR and (g["when"] != SWITCH or g["id"] in on) and g["id"] not in apart
            for i in g["items"] if i["id"] not in off and (not i.get("unused") or i["id"] in row.packed)] \
        + [x["id"] for x in row.extra if x["id"] not in off and x.get("group") not in apart]))   # once, in however many groups it is


def line(row, whole, today: date) -> dict:
    """A trip as it stands among all of them: its days, and how much of it is done."""
    bag = _bag(row, groups_of(row, whole))
    took = sum(1 for i in bag if i in row.packed)
    # What they bring for everybody counts as on the trip's own page; of a trip somebody shares, as it was last heard.
    said = row.snap if row.share else {"common": row.common, "todo": (row.party or {}).get("todo")}
    me = next((p.get("key") for p in said.get("people") or [] if p.get("you")), "") if row.share else "owner"
    held = [c for c in said.get("common") or [] if me and c.get("by") == me]
    return {**light(row, today), **({"by": said.get("owner") or "Somebody"} if row.share else {}), "nights": nights(row), "away": (row.start - today).days, "left": len(bag) - took + sum(not c.get("in") for c in held),
            "took": took + sum(bool(c.get("in")) for c in held), "todo": sum(1 for d in [*row.todo, *(said.get("todo") or [])] if not d.get("done"))}   # their own, and what all of them have to do


def trips(who, skip: int = 0) -> dict:
    """Every trip: the ones ahead, the one to ask about, and the ones that are over, a page at a time."""
    today, whole = today_of(who), the_list(who)
    over = rows(who).filter(end__lt=today).exclude(state=DISMISSED).order_by("-end", "-id")
    ask = next((r for r in over[:10] if state_of(r, today) == "back"), None)
    if ask is not None:
        over = over.exclude(id=ask.id)
    past = list(over[skip:skip + PAGE])
    ahead = [] if skip else list(rows(who).filter(state=OPEN, end__gte=today).order_by("start", "id")[:PAGE])
    return {"ahead": [line(r, whole, today) for r in ahead], "ask": line(ask, whole, today) if ask and not skip else None,
            "past": [line(r, whole, today) for r in past], "total": over.count()}


def _country(row) -> str:
    return row.map_name.rpartition(",")[2].strip().casefold() if "," in row.map_name else ""


def similar(who, row, today: date) -> dict | None:
    """An earlier trip this one is like, while it can still be packed the same way."""
    if row.state != OPEN or row.end < today or row.packed or row.like or choosing(row):
        return None
    place, best = row.place.partition(",")[0].strip().casefold(), (1.9, None)
    for r in rows(who).filter(kept__isnull=False, start__lt=row.start).exclude(id=row.id).exclude(state=DISMISSED).order_by("-start")[:30]:
        score = 4 * (r.place.partition(",")[0].strip().casefold() == place) + (bool(_country(r)) and _country(r) == _country(row)) \
            + (r.scene == row.scene) * (2 if row.scene in ("snow", "sun") else 1) + .5 * bool(r.packed)
        if score > best[0]:
            best = (score, r)
    return {**light(best[1], today), "nights": nights(best[1])} if best[1] else None


#: What a copy replaces, kept for its Undo.
COPIED = ("kept", "on", "off", "counts", "extra", "packed", "chose", "like", "common")


def copy_of(who, row, number: int, whole) -> None:
    """Gives a trip the list of another: unpacked, with the numbers for its own nights, and what that trip taught."""
    from . import travel_same

    src = get(who, number)
    if src.id == row.id:
        raise Refused("That is this trip.")
    before = {k: getattr(row, k) for k in COPIED}
    groups, got = copy.deepcopy(whole.groups if src.kept is None else src.kept), src.learned or {}
    held = {i["id"]: i for g in groups for i in g["items"]}
    unused = {u["id"] for u in got.get("unused") or []}
    for i in (i for g in groups for i in g["items"]):
        i["unused"] = bool(i.get("unused")) or i["id"] in unused
    now = {i["id"]: (g["id"], i) for g in whole.groups for i in g["items"]}
    for m in got.get("missed") or []:   # what was missed then is on the whole list since
        if m["id"] in held:
            for i in travel_same.each(groups, m["id"]):
                i["unused"] = False
        elif m["id"] in now and groups:
            at, item = now[m["id"]]
            next((g for g in groups if g["id"] == at), groups[0])["items"].append(copy.deepcopy(item))
    for i in (i for g in groups for i in g["items"]):   # what was written for that trip alone stays with it
        i.pop("here", None)
        if i["id"] in now:
            _give(i, now[i["id"]][1].get("also") or "")
    was, will = days(nights(src)), days(nights(row))
    row.kept, row.on, row.off, row.extra, row.packed = groups, list(src.on), list(src.off), copy.deepcopy(src.extra), {}
    row.counts = {i: max(1, round(n * will / was)) if (held.get(i) or {}).get("each") else n for i, n in src.counts.items()}
    row.chose, row.like, row.before = True, src.id, before
    if src.common and not row.share:   # what one of is enough for everybody, beside what this trip has of it already
        have = {c["words"].casefold() for c in row.common}
        row.common = row.common + [{"id": _new(), "words": c["words"], **{k: c[k] for k in ("pic", "group", "also") if k in c}}
                                   for c in src.common if c["words"].casefold() not in have]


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


def begin(who, place, start, n, like=0, *, on=None, todo=None, facts=None) -> int:
    """A trip begun by hand, as a copy of another when one is given. `on` is the groups the person saw and agreed to,
    `todo` what is to be done before it, and `facts` what Rouh read of the place (`travel_told.facts`). What is not known
    of it is chosen after (`travel_read.choose`)."""
    from .models import TravelTrip

    first = _day(start)
    row = TravelTrip(**_mine(who), source="you", place=_words(place, 80), start=first, end=first + timedelta(days=_nights(n)),
                     moved=True, choosing_at=0 if facts and (like or on is not None) else time.time(), created_at=time.time(), **(facts or {}))
    if isinstance(on, list):
        have = {g["id"] for g in the_list(who).groups if g["when"] == SWITCH}
        row.on, row.chose = [g for g in dict.fromkeys(map(str, on)) if g in have], True
    for words in (todo if isinstance(todo, list) else [])[:TODO]:
        if str(words or "").strip():
            row.todo = errand(row.todo, "todo_add", "", {"words": words})
    row.save()
    if like:
        try:
            copy_of(who, row, int(like), the_list(who))
        except (Refused, TypeError, ValueError):
            row.delete()
            raise Refused("The trip to copy is not here any more.") from None
        row.before = {}
        row.save()
    return row.id


def change(who, number: int, op: dict) -> dict:
    """One change of one trip, and the trip after it."""
    from django.db import transaction

    from . import travel_same, travel_things

    act, item = str(op.get("act") or ""), str(op.get("item") or "")
    extra: dict = {}
    with transaction.atomic():
        whole = the_list(who, change=act in ("keep", "out", "done", "reopen"))
        row = get(who, number, change=True)
        groups = whole.groups
        if act in ("keep", "done", "reopen"):
            _settle(who, whole)
        if act in ("pack", "repack", "count", "also", "out", "group", "add", "keep", "done", "link", "unlink", "reset") and not (act == "out" and row.state == DONE):
            _hold(row, whole)
        if act in ("count", "also", "out", "group", "add", "keep", "days", "link", "unlink") or act == "pack" and op.get("on"):
            row.before = {}   # a copy is taken back whole or not at all
        mine = groups_of(row, whole)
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
        elif act == "also":   # for this trip alone
            held, line_ = [x for x in row.extra if x["id"] == item] or travel_same.each(mine, _find(mine, item)[1]["id"]), _line(op.get("words"))
            usual = next((i.get("also") or "" for g in groups for i in g["items"] if i["id"] == item), None)
            for x in held:
                x.update({"also": line_, "here": line_ != usual})
        elif act == "out":
            if not op.get("on") and row.state != DONE:
                _only(row, mine, item)
            row.off = [i for i in row.off if i != item] + ([item] if op.get("on") else [])
            row.packed.pop(item, None)
            if _extra(row, item):
                pass   # only this trip has it, and it waits in its category like the rest
            elif not op.get("on") and row.state != DONE:
                for i in travel_same.each(mine, _find(mine, item)[1]["id"]):
                    i["unused"] = False
            elif not op.get("on"):
                _settle(who, whole)
                for i in travel_same.each(groups, _find(groups, item)[1]["id"]):
                    i["unused"] = False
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
            found = next((g for g in mine if g["id"] == group and g["when"] != DOOR), None)
            if found is None:
                raise Refused("That group is not on this trip any more.")
            # `items` is the rest of a group that is half packed: those go, and the group stays with what is in.
            few = [str(i) for i in op["items"][:THINGS]] if isinstance(op.get("items"), list) else None
            if few:   # what another group of the trip has too is still needed
                there = travel_same.elsewhere(row, mine, group)
                few = [i for i in few if i not in there]
            row.off = [i for i in row.off if i != group and i not in (few or ())] + ([] if op.get("on") else [group] if few is None else few)
            if found["when"] == SWITCH and few is None:
                row.on = [g for g in row.on if g != group] + ([group] if op.get("on") else [])
                row.chose, row.choosing_at = True, 0
        elif act == "add":
            if len(row.extra) >= EXTRA:
                raise Refused("That is as much as one trip can hold.")
            extra["added"] = _new()
            row.extra.append({"id": extra["added"], "group": str(op.get("group") or ""), "words": _words(op.get("words"))})
            travel_things.want(who, row.extra[-1], next((g for g in mine if g["id"] == row.extra[-1]["group"]), None))
        elif act == "link":
            travel_same.link(row, mine, groups, item, str(op.get("group") or ""))
        elif act == "unlink":
            travel_same.unlink(row, mine, item, str(op.get("group") or ""))
        elif act == "known":
            return {**seen(who, row, whole, today_of(who)), "known": travel_same.known(who, row, mine, groups)}
        elif act == "reset":
            before = {k: copy.deepcopy(getattr(row, k)) for k in travel_same.RESET}
            extra["reset"] = travel_same.reset(row, groups, str(op.get("group") or ""))
            if op.get("look"):   # what it would do, with nothing done
                return {**seen(who, get(who, number), whole, today_of(who)), **extra}
            row.before = before
        elif act == "keep" and op.get("group"):   # the same thing in one more group, from now on for every trip
            group = next((g for g in groups if g["id"] == op["group"]), None)
            if group is None:
                raise Refused("That group is not on your master list.")
            found = (travel_same.each(groups, item) or travel_same.each(mine, item) or [None])[0]
            if found is None:
                raise Refused("That is not on this trip any more.")
            travel_same.put(groups, {k: v for k, v in found.items() if k != "here"}, group)
            _save(whole)
        elif act == "keep":
            kept = next((x for x in row.extra if x["id"] == item), None)
            if kept is None:
                raise Refused("That is not on this trip any more.")
            group = next((g for g in groups if g["id"] == kept["group"]), groups[0] if groups else None)
            if group is None:
                raise Refused("Your list has no group to put it in.")
            held = {**_item(kept["words"]), **{k: kept[k] for k in ("id", "pic", "also") if k in kept}}
            group["items"].append(held)
            here = next((g for g in mine if g["id"] == kept["group"]), mine[0] if mine else None)
            if here is not None:
                for g in mine:   # in each group it is in on this trip
                    if g is here or any(x["id"] == item and x.get("group") == g["id"] for x in row.extra):
                        travel_same.put(mine, held, g)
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
        elif act == "copy":
            copy_of(who, row, int(op.get("from") or 0), whole)
        elif act == "uncopy":
            for key, value in (row.before or {}).items():
                setattr(row, key, value)
            row.before = {}
        elif act == "unlike":
            row.like = -1
        elif act in ERRANDS:
            row.todo = errand(row.todo, act, item, op)
        elif act in ("dismiss", "undismiss"):
            row.state = DISMISSED if act == "dismiss" else OPEN
        elif act == "done":
            _learn(who, row, whole, op)
        elif act == "reopen":
            extra["was"], extra["missed"] = _unlearn(row, whole)
        else:
            raise Refused("That is not something a trip can do.")
        row.save()
    return {**seen(who, row, whole, today_of(who)), **extra}


#: What can be done to a to-do list, whoever it belongs to.
ERRANDS = ("todo", "todo_add", "todo_edit", "todo_out")


def errand(todos, act: str, item: str, op: dict) -> list[dict]:
    """A to-do list after one change. The page gives each line its id, so one sent twice is there once."""
    todos = [dict(d) for d in todos or []]
    found = next((d for d in todos if d["id"] == item), None)
    if act == "todo_out":
        return [d for d in todos if d["id"] != item]
    if act == "todo" and found:
        found["done"] = int(time.time()) if op.get("on") else 0
    elif act == "todo_edit" and found:
        found["words"] = _words(op.get("words"), 160)
    elif act == "todo_add" and not found:
        if len(todos) >= TODO:
            raise Refused("That is as much as one list can hold.")
        at = op.get("at") if isinstance(op.get("at"), int) else len(todos)   # one put back stands where it stood
        todos.insert(max(0, at), {"id": item[:40] or _new(), "words": _words(op.get("words"), 160), "done": int(time.time()) if op.get("on") else 0})
    return todos


def _only(row, groups: list[dict], item: str) -> None:
    """One thing of a group that is not needed at all is needed again: the group is back with that alone, and the rest of it
    stays not needed."""
    from . import travel_same

    if any(item in {i["id"] for i in g["items"]} for g in travel_same.active(row, groups)):
        return   # it is needed again in the group that is there
    at = next((g["id"] for g in groups if _gone(g, set(row.off)) and any(i["id"] == item for i in g["items"])), None) \
        or next((x.get("group") for x in row.extra if x["id"] == item), None)
    g = next((g for g in groups if g["id"] == at), None)
    if g is None or not _gone(g, set(row.off)):
        return
    there = travel_same.elsewhere(row, groups, at)
    rest = [i for i in [*(i["id"] for i in g["items"] if not i.get("unused")), *(x["id"] for x in row.extra if x.get("group") == at)] if i not in there]
    row.off = list(dict.fromkeys([i for i in row.off if i != at] + [i for i in rest if i != item]))
    for i in rest:   # packed before all of it was taken off: what is not needed is in no suitcase
        row.packed.pop(i, None)
    if g["when"] == SWITCH and at not in row.on:
        row.on = [*row.on, at]


def _extra(row, item: str) -> bool:
    return any(x["id"] == item for x in row.extra)


def _save(whole) -> None:
    whole.updated_at = time.time()
    whole.save(update_fields=["groups", "updated_at"])


# --- after the trip ------------------------------------------------------------------------------


def _learn(who, row, whole, op: dict) -> None:
    """What was missed goes on the list, what was never used is left out next time, and the numbers taken are kept."""
    from . import travel_things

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
            for i in (i for g in groups for i in g["items"] if i["id"] == found[1]["id"]):
                i["unused"] = False
            continue
        group = next((g for g in groups if g["when"] == ALWAYS), groups[0] if groups else None)
        if group is None:
            continue
        item = _item(words)
        group["items"].append(item)
        travel_things.want(who, item, group)
        everything[words.casefold()] = (group, item)
        missed.append({"id": item["id"], "words": words, "group": group["name"], "had": False})
    for item_id in (op.get("unused") or [])[:THINGS]:
        for g in groups:
            for item in g["items"]:
                if item["id"] == item_id and not item.get("unused"):
                    item["unused"] = True
                    if item_id not in {u["id"] for u in unused}:
                        unused.append({"id": item["id"], "words": item["words"]})
    worth = days(nights(row))
    for g in groups:
        for item in g["items"]:
            count = row.counts.get(item["id"])
            if count and item["id"] in row.packed and item.get("each") and count != many(item["each"], nights(row)):
                if item["id"] not in {e["id"] for e in each}:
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
    return {"groups": _pictured(who, whole.groups), "note": whole.note}


def _pictured(who, groups: list[dict]) -> list[dict]:
    """The whole list with the picture of each thing, which the page draws."""
    from . import travel_same, travel_things

    own, at = travel_things.own(who), travel_same.homes(groups)

    def one_(i: dict, g: dict) -> dict:
        first, names = at[i["id"]][0], [x["name"] for x in at[i["id"]] if x["id"] != g["id"]]
        return {**i, **({"with": names} if names else {}), **travel_things.face(i, first, own), "olds": travel_things.olds(i, first, own)}
    return [{**g, "items": [one_(i, g) for i in g["items"]]} for g in groups]


def change_list(who, op: dict) -> dict:
    """One change of the whole list, and the list after it."""
    from django.db import transaction

    from . import travel_same, travel_things

    act, extra = str(op.get("act") or ""), {}
    with transaction.atomic():
        whole = the_list(who, change=True)
        groups = whole.groups
        if act not in ("note", "redraw", "picture"):
            _settle(who, whole)

        def group(key="group") -> dict:
            found = next((g for g in groups if g["id"] == op.get(key)), None)
            if found is None:
                raise Refused("That group is not on your list any more.")
            return found

        def pressed() -> tuple[dict, dict]:
            """The thing as it stands in the group it was pressed in."""
            found = next(((g, i) for g in groups if g["id"] == op.get("from") for i in g["items"] if i["id"] == op.get("item")), None)
            return found or _find(groups, str(op.get("item")))

        def room() -> None:
            if sum(len(g["items"]) for g in groups) >= THINGS or len(groups) >= GROUPS:
                raise Refused("That is as much as one list can hold.")

        if act == "add":
            room()
            group()["items"].append(_item(_words(op.get("words"))))
            travel_things.want(who, group()["items"][-1], group())
        elif act == "item":
            within, item = _find(groups, str(op.get("item")))
            if "words" in op and _words(op["words"]) != item["words"]:
                item["words"] = _words(op["words"])
                item.pop("pic", None)
                travel_things.want(who, item, within)
            if "also" in op and _line(op["also"]) != (item.get("also") or ""):
                item["also"] = _line(op["also"])
                _carry(who, groups, item)
            if "each" in op:
                item["each"] = max(0.0, min(10.0, float(op["each"] or 0)))
            for key in ("b", "unused"):
                if key in op:
                    item[key] = bool(op[key])
            for twin in travel_same.each(groups, item["id"]):   # one thing, in every group it is in
                if twin is not item:
                    twin.clear()
                    twin.update(copy.deepcopy(item))
        elif act == "link":
            room()
            travel_same.put(groups, _find(groups, str(op.get("item")))[1], group())
        elif act == "redraw":
            within, item = _find(groups, str(op.get("item")))
            travel_things.again(who, item, within)
        elif act == "picture":
            travel_things.choose(who, _find(groups, str(op.get("item")))[1], int(op.get("picture") or 0))
        elif act == "move":
            from_, item = pressed()
            from_["items"].remove(item)
            travel_same.put(groups, item, group())
        elif act == "remove":
            from_, item = pressed()
            extra["gone"] = {"still": [g["name"] for g in travel_same.homes(groups)[item["id"]] if g is not from_], "from": from_["name"], "words": item["words"], "group": from_["id"], "at": from_["items"].index(item), "item": item}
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
    return {"groups": _pictured(who, whole.groups), "note": whole.note, **extra}


def _clean(item: dict) -> dict:
    return {"id": str(item.get("id") or _new())[:40], "words": _words(item.get("words")), "b": bool(item.get("b")),
            "each": max(0.0, min(10.0, float(item.get("each") or 0))), "unused": bool(item.get("unused")), **_also({"also": _line(item.get("also"))}), **_pic(item),
            **({"was": [str(w)[:40] for w in item["was"]][:40]} if isinstance(item.get("was"), list) else {})}


def _pic(x: dict) -> dict:
    """The picture a thing or a group was given, when it was."""
    from . import travel_pics

    n = x.get("pic")
    return {"pic": n} if isinstance(n, int) and 0 <= n < len(travel_pics.NAMES) else {}


def _restore(groups: list[dict], gone: dict, room) -> None:
    """Undo of a thing or a group taken off, with the ids it had, so trips that have it in still do."""
    room()
    at = max(0, int(gone.get("at") or 0))
    now = {i["id"]: i for g in groups for i in g["items"]}   # in another group still, it is as it is there
    if isinstance(gone.get("whole"), dict):
        g = gone["whole"]
        if any(x["id"] == g.get("id") for x in groups):
            return
        groups.insert(at, {"id": str(g.get("id") or _new())[:40], "name": _words(g.get("name"), 60),
                           "when": g.get("when") if g.get("when") in (ALWAYS, SWITCH, DOOR) else SWITCH,
                           "items": [copy.deepcopy(now[i.get("id")]) if i.get("id") in now else _clean(i) for i in (g.get("items") or [])[:THINGS]], **_pic(g)})
    elif isinstance(gone.get("item"), dict):
        group = next((g for g in groups if g["id"] == gone.get("group")), groups[0] if groups else None)
        if group is None:
            raise Refused("Its group is not on your list any more.")
        item = now.get(gone["item"].get("id"))
        if not any(i["id"] == gone["item"].get("id") for i in group["items"]):
            group["items"].insert(at, copy.deepcopy(item) if item else _clean(gone["item"]))


__all__ = ["ERRANDS", "Refused", "begin", "change", "change_list", "errand", "errands", "get", "listed", "one", "seen", "the_list", "trips"]
