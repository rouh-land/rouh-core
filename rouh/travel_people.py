"""Who comes along on a trip without packing for themselves: a child, a pet, somebody the person packs for.

‹owner›, 2 January 2027: "we may have additional contacts attached such as my son and the dog, which exists in my contacts
and should be related to this and should be having their own items". So each of them is one of the person's contacts
(`TravelGoer`), and what they take is a list like the person's own, by the very same code:

- `Goer` stands for them wherever `rouh/travel.py` asks whose a list or a trip is. Their whole list is a `TravelList`,
  remembered from trip to trip, and what is packed for them on one trip a `TravelTrip` beside the person's (`main`).
- **What their list begins with.** When the person's own list has a group for them (Dog for a dog, Children for a child,
  or one with their name), a copy of it. The group stays in the person's list as it was, and what is added to it later
  reaches them on their next trip. While they are on a trip, that group is not in the person's own suitcase (`lent`), so
  nothing is there twice, and what was packed of it goes with it, both ways (`_hand`). Otherwise a short list for their
  kind, without asking anybody.
- Taken off a trip, they are only put aside, so Undo brings back every tick.

Only the person adds and removes them. Whoever the trip is shared with sees them and may pack for them
(`rouh/travel_share.py`).
"""
from __future__ import annotations

import copy
import logging
import re
import time
from dataclasses import dataclass
from datetime import date

from . import travel, travel_pics
from .travel import ALWAYS, DISMISSED, DOOR, OPEN, SWITCH, Refused

log = logging.getLogger("rouh.travel")

CHILD, PET, PERSON = "child", "pet", "person"
#: The most that come along on one trip, and the age up to which somebody's list is a child's.
MOST, CHILD_AGE = 12, 13

#: What a list begins with when the person's own has no group for them: * is never without it, and ~ how many a night.
STARTERS = {
    CHILD: (
        ("Clothes", ALWAYS, "*Underwear~1|*Socks~1|T-shirts~1|Trousers~.5|Jumper|Pyjamas|Shoes|Jacket"),
        ("Care", ALWAYS, "*Toothbrush|Children's medicine|Wet wipes|Plasters|*Passport or ID"),
        ("On the way", ALWAYS, "Favourite toy|Book|Snacks|Water bottle"),
        ("Cold weather", SWITCH, "*Warm coat|*Gloves|*Hat|Scarf|Thermal layer~.5|Warm shoes"),
        ("Warm weather", SWITCH, "Shorts~.5|Cap|Sunglasses|Sun cream|Sandals"),
        ("Beach", SWITCH, "Swimwear|Beach towel|Sand toys"),
        ("Skiing", SWITCH, "*Ski jacket|*Ski trousers|*Goggles|*Helmet|Ski gloves|Ski socks~.5"),
        ("Hiking", SWITCH, "Hiking boots|Rain jacket|Backpack")),
    PET: (("Things", ALWAYS, "*Lead|*Food|Bowl|*Vaccination papers|Pet bed|Dog bags|Dog treats|Dog toy|Towel"),),
}
#: A short list for a grown-up is the one everybody begins with, without what is checked at the person's own door.
_NOT_THEIRS = ("Children", "Pet")

#: The groups that go by the trip and not by the person, so what one packs for, another probably does too.
KINDS = frozenset(travel_pics.NUMBER[n] for n in ("skis", "snowboard", "woolly hat", "beach towel", "sunglasses", "kite", "golf club",
                                                  "tennis racket", "hiking boots", "umbrella", "passport", "work badge"))
_SCENE = {"snow": "woolly hat", "sun": "sunglasses", "city": "umbrella", "hills": "hiking boots"}


@dataclass(frozen=True)
class Goer:
    """Somebody the person packs for, wherever `rouh/travel.py` asks whose rows are meant."""

    org_id: str
    user_id: str
    goer: str
    #: Somebody else is packing for them now, so nothing is painted or asked on the person's plan.
    quiet: bool = False


def of(who, number, quiet: bool = False) -> Goer:
    return Goer(str(who.org_id or ""), str(who.user_id), str(int(number)), quiet)


def _rows(who):
    from .models import TravelGoer

    return TravelGoer.objects.filter(org_id=str(who.org_id or ""), user_id=str(who.user_id))


def find(who, number):
    row = _rows(who).filter(id=int(number)).first()
    if row is None:
        raise Refused("They are not on your list any more.")
    return row


def along(who, trip_id: int, number=None) -> list[tuple]:
    """Everybody who comes along on a trip, each with what is packed for them there."""
    got = {r.goer: r for r in _packed(who).filter(main=trip_id, state=OPEN)}
    return [(g, got[str(g.id)]) for g in _rows(who).filter(id__in=[int(k) for k in got]).order_by("created_at", "id")
            if number is None or g.id == int(number)]


def _packed(who):
    from .models import TravelTrip

    return TravelTrip.objects.filter(org_id=str(who.org_id or ""), user_id=str(who.user_id)).exclude(goer="")


# --- who they are, by their contact ----------------------------------------------------------------


_CALLED = re.compile(r"\bcalled\s+([^\W\d_][\w'’-]*)", re.I)
_THEIRS = re.compile(r"\b(?:son|daughter|child|kid|baby|toddler|boy|girl|nephew|niece|grandson|granddaughter)\b", re.I)


def age(birthday: str, today: date) -> int | None:
    found = re.match(r"^(\d{4})-?(\d\d)-?(\d\d)", str(birthday or ""))
    if not found or int(found[1]) < 1900:
        return None
    y, m, d = map(int, found.groups())
    return today.year - y - ((today.month, today.day) < (m, d))


def kind_of(person, today: date) -> str:
    """Child, pet or person, by their contact: the age when it is there, else what is said of them."""
    if person.is_pet:
        return PET
    card = person.card or {}
    years = age(card.get("birthday") or "", today)
    if years is not None:
        return CHILD if years <= CHILD_AGE else PERSON
    return CHILD if _THEIRS.search(f"{person.organisation} {person.relationship}") else PERSON


def call(person) -> str:
    """What they are called on a list: the name the contact says they go by, or their first one."""
    card, name = person.card or {}, str(person.name or "").strip()
    called = _CALLED.search(str(card.get("note") or ""))
    if called:
        return called[1][:40]
    # "Max, Ana's Son" in the company line: who it is comes first.
    first, comma, rest = str(person.organisation or "").partition(",")
    if comma and _THEIRS.search(rest) and len(first.split()) == 1:
        return first.strip()[:40]
    return (name.split() or ["Somebody"])[0][:40]


def _people():
    from .people import People

    return People()


def faces(who, contact_ids) -> dict[str, str]:
    """Where the face of each contact is drawn from, for those who have one."""
    ids = [str(c) for c in contact_ids if c]
    if not ids:
        return {}
    try:
        return {i: p.photo for i, p in _people().persons(str(who.user_id), str(who.org_id), ids).items() if p.photo}
    except Exception:
        log.exception("the faces of a trip could not be read")
        return {}


def _card(who, p, today: date, rouhs: dict, on: set) -> dict:
    emails, seen = [], set()
    for e in [*((p.card or {}).get("emails") or []), *p.own_emails]:
        address = str(e.get("address") if isinstance(e, dict) else e or "").strip()
        if address and address.lower() not in seen:
            seen.add(address.lower())
            emails.append(address)
    kind = kind_of(p, today)
    return {"id": p.id, "name": p.name, "call": call(p), "kind": kind, "photo": p.photo, "emails": [] if kind == PET else emails[:4],
            "about": p.pet.get("species") or "pet" if kind == PET else p.organisation, "rouh": rouhs.get(p.id, ""), "on": p.id in on}


def search(who, number: int, query: str) -> dict:
    """The person's own contacts a few letters find, with or without an address, and their pets. With nothing typed, whoever
    came along before and the pets there are."""
    from . import watch_link
    from .synapse.sources import contacts

    row = travel.get(who, number)
    user, org, text = str(who.user_id), str(who.org_id), " ".join(str(query or "").split())[:80]
    from . import landshare

    on = {g.contact_id for g, _ in along(who, row.id)} | set((row.party or {}).get("cards", {}).values())
    today, store, found = travel.today_of(who), _people(), []
    try:
        have = contacts.count(user, org) > 0
        if len(text) >= 2:
            ids = [c["id"] for c in contacts.search(user, org, text.split("@")[0], 12, most=12)]
            got = store.persons(user, org, ids)
            found = [got[i] for i in ids if i in got] + store.search(user, org, text, skip=set(ids))[:6]
        elif not text:
            before = list(_rows(who).order_by("-created_at").values_list("contact_id", flat=True)[:8])
            got = store.persons(user, org, before)
            found = [got[i] for i in before if i in got]
            found += [p for p in store.search(user, org, "pet") if p.is_pet and p.id not in got][:4]
        rouhs = watch_link.rouh_by_contact(who, {p.id for p in found})
    except Exception:
        log.exception("the contacts could not be searched for a trip")
        return {"people": [], "contacts": False}
    return {"people": [_card(who, p, today, rouhs, on) for p in found if not p.is_me][:8], "contacts": have,
            "closed": not landshare.ready(org)}   # with no rouh.land nobody can be let in, so there is no Share to offer


# --- their own list ------------------------------------------------------------------------------


def _starter(kind: str) -> list[dict]:
    made = STARTERS.get(kind) or tuple((n, ALWAYS if w == DOOR else w, t) for n, w, t in travel.STARTER if n not in _NOT_THEIRS and w != DOOR)
    return travel.starter(made)


def _theirs(goer, groups: list[dict]) -> dict | None:
    """The group of the person's own list that is about them: with their name, or for their kind when it is the only one."""
    named = [g for g in groups if g["when"] != DOOR and re.search(rf"\b{re.escape(goer.name)}\b", g["name"], re.I)]
    wanted = {PET: "dog lead", CHILD: "teddy bear"}.get(goer.kind)
    kind = [g for g in groups if wanted and g["when"] == SWITCH and travel_pics.of_group(g) == travel_pics.NUMBER[wanted]]
    return named[0] if len(named) == 1 else kind[0] if len(kind) == 1 else None


def _begin_list(who, goer, whole) -> None:
    """Their list, made the first time they come along, and given what was added to their group since."""
    from .models import TravelList

    mine, fresh = of(who, goer.id), travel.the_list(of(who, goer.id), change=True, make=False)
    group = next((g for g in whole.groups if g["id"] == goer.group), None) if fresh else _theirs(goer, whole.groups)
    if fresh is None:
        groups = []
        if group is not None:
            groups.append({**copy.deepcopy(group), "when": ALWAYS})
            goer.group = group["id"]
        if group is None or goer.kind != PET:
            had = {i["words"].casefold() for g in groups for i in g["items"]}
            for g in _starter(goer.kind):
                g["items"] = [i for i in g["items"] if i["words"].casefold() not in had]
                groups.append(g)
        fresh = TravelList.objects.create(**travel._mine(mine), groups=groups, updated_at=time.time())
    elif group is not None:
        home = next((g for g in fresh.groups if g["id"] == group["id"]), None) or (fresh.groups[0] if fresh.groups else None)
        here = {i["id"] for g in fresh.groups for i in g["items"]} | set(goer.known)
        new = [copy.deepcopy(i) for i in group["items"] if i["id"] not in here]
        if home is not None and new:
            home["items"] += new
            travel._save(fresh)
    if group is not None:
        goer.known = [i["id"] for i in group["items"]]
    goer.save()


def fits(groups: list[dict], kinds, scene: str) -> list[str]:
    """Which switched groups of a list go with a trip, by what it is for and where it goes. Nobody is asked."""
    wanted = {int(k) for k in kinds} | {travel_pics.NUMBER[_SCENE[scene]]} if scene in _SCENE else {int(k) for k in kinds}
    return [g["id"] for g in groups if g["when"] == SWITCH and travel_pics.of_group(g) in wanted]


def kinds_of(row, whole) -> list[int]:
    """What a trip is for, by the pictures of the groups that are on: ski, beach, work. Never a group of somebody's."""
    return sorted({travel_pics.of_group(g) for g in travel.groups_of(row, whole) if g["id"] in row.on} & KINDS)


#: What of a trip is the same for everybody on it.
SAME = ("place", "map_name", "start", "end", "scene", "weather")


def same(row, other) -> bool:
    """Brings somebody's own part of a trip to where and when the trip is now. True when it changed."""
    new = {k: getattr(row, k) for k in SAME if getattr(other, k) != getattr(row, k)}
    for k, v in new.items():
        setattr(other, k, v)
    if new:
        other.save(update_fields=list(new))
    return bool(new)


# --- on a trip, and off it ------------------------------------------------------------------------


def _hand(one, other, group: dict | None, *, here=(), there=()) -> None:
    """What was done to a group on one list of a trip goes with it to the other. What is in another group of the person's too
    (`here` on the list it comes from, `there` on the one it goes to) is theirs as well, and stays as it is with them."""
    if group is None:
        return
    ids = {i["id"] for i in group["items"]} | {x["id"] for x in one.extra if x.get("group") == group["id"]}
    for name in ("packed", "counts"):
        had, to = getattr(one, name), getattr(other, name)
        to.update({i: v for i, v in had.items() if i in ids - set(there)})
        setattr(one, name, {i: v for i, v in had.items() if i not in ids - set(here)})
    other.off = [i for i in other.off if i not in ids - set(there)] + [i for i in one.off if i in ids - set(there)]
    one.off = [i for i in one.off if i not in ids - set(here)]
    have = {x["id"] for x in other.extra}
    other.extra = other.extra + [x for x in one.extra if x.get("group") == group["id"] and x["id"] not in have]
    one.extra = [x for x in one.extra if x.get("group") != group["id"]]


def _besides(row, whole, group: dict) -> set[str]:
    """What the person has in their other groups."""
    return {i["id"] for g in (whole.groups if row.kept is None else row.kept) if g["id"] != group["id"] and g["id"] not in row.lent for i in g["items"]}


def _group(row, whole, group_id: str) -> dict | None:
    return next((g for g in (whole.groups if row.kept is None else row.kept) if g["id"] == group_id), None) if group_id else None


def add(who, number: int, contact_id: str) -> dict:
    """Somebody from the person's contacts comes along, and their list is ready."""
    from django.db import transaction

    from .models import TravelGoer, TravelTrip

    person = _people().person(str(who.user_id), str(who.org_id), contact_id)
    if person is None or person.is_me:
        raise Refused("That contact is not there any more.")
    with transaction.atomic():
        whole, row = travel.the_list(who, change=True), travel.get(who, number, change=True)
        if row.share:
            raise Refused("Only whoever made this trip can add somebody to it.")
        if len(along(who, row.id)) >= MOST:
            raise Refused(f"That is {MOST} already, as many as one trip holds.")
        goer, made = TravelGoer.objects.select_for_update().get_or_create(
            org_id=str(who.org_id), user_id=str(who.user_id), contact_id=person.id,
            defaults={"name": call(person), "kind": kind_of(person, travel.today_of(who)), "created_at": time.time()})
        if not made and goer.kind != PET:   # a child grows up, and what they are called stays as the person wrote it
            goer.kind = kind_of(person, travel.today_of(who))
        _begin_list(who, goer, whole)
        mine = of(who, goer.id)
        theirs = _packed(who).select_for_update().filter(main=row.id, goer=str(goer.id)).first()
        if theirs is None:
            theirs = TravelTrip(**travel._mine(mine), main=row.id, source="you", moved=True, chose=True, created_at=time.time(),
                                on=fits(travel.the_list(mine).groups, kinds_of(row, whole), row.scene), **{k: getattr(row, k) for k in SAME})
        elif theirs.state == OPEN:
            return {"goer": goer.id, "name": goer.name}
        theirs.state = OPEN
        group = _group(row, whole, goer.group)
        if group is not None and group["id"] not in row.lent:
            _hand(row, theirs, group, here=_besides(row, whole, group))
            row.lent = [*row.lent, group["id"]]
            row.save()
        theirs.save()
    return {"goer": goer.id, "name": goer.name}


def remove(who, number: int, goer_id: int) -> dict:
    """They stay at home. Their list is kept for the next trip, and this one's for Undo."""
    from django.db import transaction

    with transaction.atomic():
        whole, row, goer = travel.the_list(who, change=True), travel.get(who, number, change=True), find(who, goer_id)
        theirs = _packed(who).select_for_update().filter(main=row.id, goer=str(goer.id), state=OPEN).first()
        if theirs is None:
            return {"gone": goer.contact_id, "name": goer.name}
        group = _group(row, whole, goer.group)
        if group is not None and group["id"] in row.lent:
            _hand(theirs, row, group, there=_besides(row, whole, group))
            row.lent = [g for g in row.lent if g != group["id"]]
            row.save()
        theirs.state = DISMISSED
        theirs.save()
    return {"gone": goer.contact_id, "name": goer.name}


def rename(who, goer_id: int, name) -> dict:
    goer = find(who, goer_id)
    goer.name = travel._words(name, 40)
    goer.save(update_fields=["name"])
    return {"name": goer.name}


def everyone(who) -> list[dict]:
    """Everybody there is a list for, for the page of the person's own list."""
    rows = list(_rows(who).order_by("created_at", "id")[:40])
    photos = faces(who, [g.contact_id for g in rows])
    return [{"id": g.id, "name": g.name, "kind": g.kind, "photo": photos.get(g.contact_id, "")} for g in rows]


__all__ = ["Goer", "add", "along", "call", "everyone", "faces", "find", "fits", "kind_of", "kinds_of", "of", "remove", "rename", "same", "search"]
