"""A trip that several people pack for (`rouh/travel.py`, `rouh/travel_people.py`).

‹owner›, 2 January 2027: "I should be able to share my trip with someone. Same as tasks same as watch list. Now the trip is
shared, I have my list, she has her list. We may have common items".

**It is shared like everything else**: one permission record by email (`PageGuest`, rel `_trip/<id>`), the same letter, the
same sign-in for somebody without a Rouh, and straight into the other person's own Rouh when theirs is connected to this one
(`rouh/travel_link.py`).

**Who keeps what.** The trip is the row of whoever made it, the keeper. Everybody else on it has a row of their own
(`TravelTrip.share`), under their own account and made from their own list, so a suitcase belongs to one account and is only
ever read with that account's ids. The keeper cannot open it, and neither can anybody else. What is there once, for all of
them, is on the keeper's row, and `half` is the only way another person sees any of it:

- where and when it is, and its weather and poster;
- the things one of is enough for (`common`): who takes each, and who packed it;
- what all of them have to do before it (`party["todo"]`), which is nobody's own;
- the children and pets that come along, what is packed for them, and what is to do for them;
- everybody's name and picture, and how much each has left: `learns` is the one place that says what of a suitcase the
  others are told, and it is the number alone, until somebody lets the others look at their own list (`is_open`).

**What somebody has to do is as private as what they pack** (‹owner›, 2 January 2027: "My todo list, her todo list and common
todo list"). It is on their own row, `half` never has it, and `told_todo` gives it only to the others on the trip, and only
while `is_open`.

Nothing else of the keeper's is in it: no other trip, no list of theirs, nothing of a contact but the name and the face.

Whoever may only look keeps their own suitcase and changes nothing that is shared. What another person writes is never
painted or asked about on the keeper's plan (`quiet`).
"""
from __future__ import annotations

import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date

from . import travel, travel_people, travel_pics
from .travel import DISMISSED, OPEN, Refused

log = logging.getLogger("rouh.travel")

PREFIX, OWNER, VIA = "_trip/", "owner", "rouh:"
#: The most things for everybody on one trip, and how many taken off it wait for their Undo.
COMMON, BACK = 200, 20
#: What is done to the to-do list of all of them. On the page each is `all_` before it, for the plain ones are of one's own
#: list; to the keeper's side it goes without, as it did when a trip had one list alone, so an older Rouh still takes it.
TODO = travel.ERRANDS
ALL_TODO = {f"all_{act}": act for act in TODO}
#: The heading what is to do stands under, in the list told to another Rouh (`travel_link._listed`).
ERRANDS_NAME = "To do"
SHARED = ("common_add", "common_out", "common_back", "common_pack", "common_take", "common_also")
#: What somebody the trip is shared with may do for a child or a pet; what is remembered for the next trip is the keeper's.
FOR_THEM = ("pack", "count", "also", "out", "group", "add", "link", "unlink", "known", "again", "repack", *TODO)
ENDED = "This trip is not shared with you any more."


class Ended(Refused):
    """The share is gone, and with it the shared half of the trip."""


def is_trip(rel) -> bool:
    return str(rel or "").startswith(PREFIX)


def rel_of(number: int) -> str:
    return f"{PREFIX}{int(number)}"


def number_of(rel) -> int:
    said = str(rel or "")[len(PREFIX):]
    return int(said) if is_trip(rel) and said.isdigit() else 0


def key_of(number: int, email: str) -> str:
    """How a person is named to the others on a trip: never by their address."""
    return hashlib.sha256(f"{int(number)}|{str(email).lower()}".encode()).hexdigest()[:12]


@dataclass(frozen=True)
class Own:
    """Whose rows are meant, when it is not somebody signed in to this Rouh as their own."""

    org_id: str
    user_id: str
    email: str = ""
    quiet: bool = False


@dataclass(frozen=True)
class Member:
    """Somebody a trip is shared with, as the keeper's side knows them."""

    token: str
    number: int
    key: str
    can_change: bool
    keeper: Own = field(repr=False)


# --- what the others are told of a suitcase ---------------------------------------------------------


#: What is told of a suitcase whose owner lets the others look: a group's name and picture, and of each thing what it is, how
#: many, and whether it is in.
TOLD_GROUP, TOLD_THING = ("name", "pic"), ("words", "also", "pic", "n", "in")


def is_open(row) -> bool:
    """Whether somebody lets the others on the trip look at their own list. Off until they say so themselves: ‹owner›,
    2 January 2027: "Make it an option everybody can allow sharing theirs. Default is off"."""
    return (row.party or {}).get("open") is True


def learns(row, whole) -> dict:
    """**The one place that says what of a person's own suitcase the others on the trip learn**, with `told_list` under it.
    How much is left and how much is in; what it is only when they let the others look (`is_open`)."""
    bag = travel._bag(row, travel.groups_of(row, whole))
    took = sum(1 for i in bag if i in row.packed)
    return {"left": len(bag) - took, "took": took, **({"open": True} if is_open(row) else {})}


def told_list(who, row) -> list[dict]:
    """Somebody's own list as the others may look at it, or nothing of it at all. Never their master list, what they left at
    home, or what is checked at the door."""
    if not is_open(row):
        raise Refused("They keep their list to themselves.")
    return [{**{k: g[k] for k in TOLD_GROUP if k in g}, "items": [{k: i[k] for k in TOLD_THING if k in i} for i in g["items"]]}
            for g in travel.one(who, row.id)["groups"] if g["items"]]


def told_todo(row) -> list[dict]:
    """What somebody has to do before the trip, to whoever may look at their list and to nobody else."""
    if not is_open(row):
        raise Refused("They keep their list to themselves.")
    return travel.errands(row.todo)


def let(who, number: int, on: bool) -> None:
    """Somebody lets the others look at their own list, or not any more."""
    from django.db import transaction

    with transaction.atomic():
        row = travel.get(who, number, change=True)
        row.party = {**(row.party or {}), "open": bool(on)}
        row.save(update_fields=["party"])


# --- the shared half -------------------------------------------------------------------------------


def _shares(row) -> list:
    """Everybody a trip is shared with, oldest first."""
    from . import sharing
    from .models import PageGuest

    return list(PageGuest.objects.filter(org_id=row.org_id, user_id=row.user_id, rel=rel_of(row.id)).order_by("created_at", "token")[:sharing.PEOPLE_MAX])


def _name_of_account(user_id) -> str:
    from .models import User

    u = User.objects.filter(pk=int(user_id)).first() if str(user_id).isdigit() else None
    return ((u.first_name or u.get_full_name() or u.username) if u else "").strip().split(" ")[0][:40] or "Somebody"


def _known(said) -> dict | None:
    """Two whole numbers, as a person's own Rouh says them, and whether they let the others look."""
    try:
        return {**{k: max(0, min(9999, int(said[k]))) for k in ("left", "took")}, **({"open": True} if said.get("open") is True else {})}
    except (KeyError, TypeError, ValueError):
        return None


def half(row, me: str) -> dict:
    """What everybody on the trip sees of it. `me` is who is asking, as the others know them."""
    from . import travel_posters
    from .models import LinkPeer, TravelList, TravelTrip
    from .watch_link import rouh_name

    keeper, party, shares = Own(row.org_id, row.user_id), row.party or {}, _shares(row)
    names, cards, told = party.get("names") or {}, party.get("cards") or {}, party.get("told") or {}
    along = travel_people.along(keeper, row.id)
    photos = travel_people.faces(keeper, [*cards.values(), *(g.contact_id for g, _ in along), "me"]) if shares or along else {}
    here = {t.share: t for t in TravelTrip.objects.filter(share__in=[s.token for s in shares], peer="", state=OPEN)}   # bounded: one for each of them
    lists = {(x.org_id, x.user_id): x for x in TravelList.objects.filter(goer="", user_id__in={t.user_id for t in here.values()})} if here else {}   # bounded: the same few
    labels = {s.via[len(VIA):] for s in shares if (s.via or "").startswith(VIA)}
    rouhs = {p.label: rouh_name(p) for p in LinkPeer.objects.filter(org_id=row.org_id, label__in=labels)} if labels else {}   # bounded: the same few

    present = {OWNER, *(key_of(row.id, s.email) for s in shares)}
    common = [_free(c, present) for c in row.common]
    taken: dict[str, list[int]] = {}   # what each of them took on for everybody: [left, in]
    for c in common:
        if c.get("by"):
            taken.setdefault(c["by"], [0, 0])[1 if c.get("in") else 0] += 1

    def one(key: str, name: str, kind: str, own: dict | None, **more) -> dict:
        mine = taken.get(key, [0, 0])
        return {"key": key, "name": name, "kind": kind, "you": key == me, **more,
                **({"left": own["left"] + mine[0], "took": own["took"] + mine[1], "open": bool(own.get("open"))} if own else {})}

    people = [one(OWNER, _name_of_account(row.user_id), "person", learns(row, travel.the_list(keeper)), photo=photos.get("me", ""), owner=True)]
    for s in shares:
        key, t = key_of(row.id, s.email), here.get(s.token)
        label = s.via[len(VIA):] if (s.via or "").startswith(VIA) else ""
        whole = lists.get((t.org_id, t.user_id)) if t is not None else None
        own = learns(t, whole) if whole is not None else _known(told.get(key)) if label else None
        people.append(one(key, names.get(key) or s.email.split("@")[0], "person", own, photo=photos.get(cards.get(key), ""), joined=bool(s.guest_id) or own is not None,
                          **({"token": s.token, "email": s.email, "can": _can(s), "rouh": rouhs.get(label, label) if label else "",
                              "mailed": bool(s.mailed_at), "trouble": s.mail_error or ""} if me == OWNER else {})))
    for g, t in along:
        whole = travel.the_list(travel_people.of(keeper, g.id))
        people.append(one(f"g{g.id}", g.name, g.kind, learns(t, whole), photo=photos.get(g.contact_id, ""), goer=g.id))
    called = {**names, **{p["key"]: p["name"] for p in people}}
    # What somebody who is off the trip was bringing is anybody's again, and says who was to bring it.
    was = {c["id"]: names.get(c["by"]) or "Somebody" for c in row.common if c.get("by") and c["by"] not in present and not c.get("in")}
    own_things = _things(keeper) if common else {}
    return {"facts": facts(row, travel.the_list(keeper)), "owner": people[0]["name"], "shared": bool(shares), "people": people,
            "poster": {"at": int((row.art or {}).get("at") or 0), "have": sorted((row.art or {}).get("have") or [])} if travel_posters.address(row) else None,
            "common": [{"id": c["id"], "words": c["words"], **travel._also(c), **_face(c, own_things), "in": bool(c.get("in")), "by": c.get("by") or "", "by_name": called.get(c.get("by"), ""),
                        "in_by": c.get("in_by") or "", "in_name": called.get(c.get("in_by"), ""), "mine": c.get("from") == me, "group": c.get("group") or "", **({"with": c["with"]} if c.get("with") else {}), "was": was.get(c["id"], "")} for c in common],
            "todo": travel.errands(party.get("todo"))}   # of all of them; never `row.todo`, which is the keeper's own


def _can(share) -> bool:
    from . import sharing

    return sharing.can_edit(share.role)


def _here(row) -> set:
    """Everybody who packs for themselves on it now."""
    return {OWNER, *(key_of(row.id, s.email) for s in _shares(row))}


def _free(c: dict, here) -> dict:
    """One thing for everybody, without what somebody who is off the trip took or packed: it left with them. Their name stays
    on it in the row, so that putting them back puts that back too."""
    return {k: v for k, v in c.items() if not (k == "by" and v not in here or k in ("in", "in_by") and c.get("in_by") not in here)}


def _things(keeper) -> dict:
    from . import travel_things

    return travel_things.own(keeper)


def _face(item: dict, own: dict) -> dict:
    from . import travel_things

    return travel_things.face(item, None, own)


def facts(row, whole) -> dict:
    """Where and when a trip is, and what kind it is, for the row of somebody it is shared with."""
    return {"place": row.place, "map": row.map_name, "start": row.start.isoformat(), "end": row.end.isoformat(), "scene": row.scene,
            "weather": {k: row.weather[k] for k in ("low", "high", "sky", "kind") if k in row.weather}, "kinds": travel_people.kinds_of(row, whole)}


# --- changing it --------------------------------------------------------------------------------------


def _trip(keeper, number: int, change: bool = False):
    row = travel.rows(keeper).filter(id=number)
    row = (row.select_for_update() if change else row).first()
    if row is None or row.state == DISMISSED:
        raise Ended(ENDED)
    return row


def _find(row, item: str) -> dict:
    found = next((c for c in row.common if c["id"] == item), None)
    if found is None:
        raise Refused("That is not on the list for everybody any more.")
    return found


def _settled(row, item: str) -> dict:
    """The thing, free of whoever is off the trip, to change."""
    one = _find(row, item)
    kept = _free(one, _here(row))
    one.clear()
    one.update(kept)
    return one


def _common(row, me: str, act: str, item: str, op: dict, name=lambda key: "Somebody else") -> None:
    """One change of what there is once for everybody."""
    if act == "common_add":
        if any(c["id"] == item for c in row.common):
            return   # sent twice
        if len(row.common) >= COMMON:
            raise Refused("That is as much as one list can hold.")
        new = {"id": item[:40] or travel._new(), "words": travel._words(op.get("words"))}
        if isinstance(op.get("pic"), int) and 0 <= op["pic"] < len(travel_pics.NAMES):
            new["pic"] = op["pic"]
        new.update(travel._also({"also": travel._line(op.get("also"))}))   # it came with the thing, or was written for all of them
        if op.get("group"):   # the category it stands under, by its name, for every list has its own
            new["group"] = " ".join(str(op["group"]).split())[:60]
        if isinstance(op.get("with"), list):   # and the others it is in
            new["with"] = [" ".join(str(x).split())[:60] for x in op["with"][:travel.GROUPS]]
        if op.get("by"):
            new["by"] = new["from"] = me   # off their own list, and can go back to it
        if op.get("in"):
            new.update({"in": int(time.time()), "in_by": me})
        row.common = [*row.common, new]
    elif act == "common_out":
        gone = next((c for c in row.common if c["id"] == item), None)
        if gone is not None:
            row.common = [c for c in row.common if c["id"] != item]
            row.party = {**(row.party or {}), "gone": [*((row.party or {}).get("gone") or []), gone][-BACK:]}
    elif act == "common_back":
        gone = next((c for c in (row.party or {}).get("gone") or [] if c["id"] == item), None)
        if gone is not None and not any(c["id"] == item for c in row.common):
            row.common = [*row.common, gone]
            row.party = {**row.party, "gone": [c for c in row.party["gone"] if c["id"] != item]}
    elif act == "common_pack":
        one = _settled(row, item)
        if op.get("on"):
            if not one.get("in"):   # whoever was first packed it
                one.update({"in": int(time.time()), "in_by": me})
        else:
            one.pop("in", None)
            one.pop("in_by", None)
    elif act == "common_also":
        one = _settled(row, item)
        one.pop("also", None)
        one.update(travel._also({"also": travel._line(op.get("words"))}))
    elif act == "common_take":
        one = _settled(row, item)
        if op.get("on"):
            if one.get("by") and one["by"] != me:
                raise Refused(f"{name(one['by'])} takes it already.")
            one["by"] = me
        elif one.get("by") == me or me == OWNER:
            one.pop("by", None)


def change_half(keeper, number: int, me: str, op: dict) -> None:
    """One change of the shared half, by anybody on the trip who may."""
    from django.db import transaction

    act, item = str(op.get("act") or ""), str(op.get("item") or "")
    with transaction.atomic():
        row = _trip(keeper, number, change=True)
        if act in TODO:
            row.party = {**(row.party or {}), "todo": travel.errand((row.party or {}).get("todo"), act, item, op)}
        elif act in SHARED:
            said = (row.party or {}).get("names") or {}
            _common(row, me, act, item, op, lambda key: _name_of_account(row.user_id) if key == OWNER else said.get(key) or "Somebody else")
        else:
            raise Refused("That is not something a trip can do.")
        row.save(update_fields=["common", "party"])


def with_them(keeper, number: int, goer_id: int, op: dict | None = None, quiet: bool = False) -> dict:
    """What is packed for a child or a pet on a trip, after one change when there is one."""
    row = _trip(keeper, number)
    found = travel_people.along(keeper, row.id, goer_id)
    if not found:
        raise Refused("They are not on this trip any more.")
    goer, theirs = found[0]
    who = travel_people.of(keeper, goer.id, quiet)
    travel_people.same(row, theirs)
    if op is None:
        got = travel.one(who, theirs.id)
    elif op.get("act") not in FOR_THEM and (quiet or op.get("act") not in ("keep", "reset", "uncopy")):
        raise Refused("That is not something their list can do.")
    else:
        got = travel.change(who, theirs.id, op)
    photo = travel_people.faces(keeper, [goer.contact_id]).get(goer.contact_id, "")
    return {k: v for k, v in got.items() if k not in ("like", "copies", "learned", "poster")} | {
        "main": row.id, "goer": {"id": goer.id, "key": f"g{goer.id}", "name": goer.name, "kind": goer.kind, "photo": photo}}


def address_of(token: str) -> str:
    from .models import PageGuest

    return PageGuest.objects.filter(token=token).values_list("email", flat=True).first() or ""


def leaving(keeper, number: int, email: str) -> dict:
    """Who leaves a trip and what they were bringing for everybody, read before they are off it; and their own list, if they
    let the others look, is kept here no longer."""
    from django.db import transaction

    with transaction.atomic():
        row = _trip(keeper, number, change=True)
        key, party = key_of(row.id, email), dict(row.party or {})
        if "list" in ((party.get("told") or {}).get(key) or {}):
            party["told"] = {**party["told"], key: {k: v for k, v in party["told"][key].items() if k != "list"}}
            row.party = party
            row.save(update_fields=["party"])
    return {"name": (party.get("names") or {}).get(key) or email.split("@")[0], "place": row.place, "id": row.id,
            "things": [c["words"] for c in row.common if c.get("by") == key and not c.get("in")]}


async def say_left(keeper, gone: dict) -> None:
    """Whoever made the trip hears that somebody left it, and what nobody brings now. The others see it on the trip."""
    from . import addressing, notices

    things = gone["things"]
    what = ", ".join(things[:3]) + (f" and {len(things) - 3} more" if len(things) > 3 else "")
    await notices.notify(title=f"{gone['name']} left the trip to {gone['place']}", body=f"Nobody brings this now: {what}." if things else "They were bringing nothing for everyone.",
                         link=f"{addressing.TRAVEL}/{gone['id']}", link_label="Open", kind="travel", who=keeper, key=f"travel:left:{gone['id']}:{gone['name']}", quiet=not things)


# --- the one door for everybody but the keeper -------------------------------------------------------


def see(row, key: str) -> dict:
    """The list of somebody on the trip who lets the others look at it, to read."""
    from .models import TravelTrip

    keeper, photo = Own(row.org_id, row.user_id), ""
    if key == OWNER:
        name, groups, todo = _name_of_account(row.user_id), told_list(keeper, row), told_todo(row)
    else:
        share = next((s for s in _shares(row) if key_of(row.id, s.email) == key), None)
        if share is None:
            raise Refused("They are not on this trip any more.")
        name = ((row.party or {}).get("names") or {}).get(key) or share.email.split("@")[0]
        if (share.via or "").startswith(VIA):
            told = ((row.party or {}).get("told") or {}).get(key) or {}
            if told.get("open") is not True or not isinstance(told.get("list"), list):
                raise Refused("They keep their list to themselves.")
            groups, todo = [g for g in told["list"] if "todo" not in g], next((g["todo"] for g in told["list"] if "todo" in g), [])
        else:
            t = TravelTrip.objects.filter(share=share.token, peer="", state=OPEN).first()
            if t is None:
                raise Refused("They have not opened the trip yet.")
            groups, todo = told_list(Own(t.org_id, t.user_id), t), told_todo(t)
            groups = [{**g, "pic": _plain(g.get("pic")), "items": [{**i, "pic": _plain(i.get("pic"))} for i in g["items"]]} for g in groups]
    # What they bring for everybody is on it too, or the number under their bag would not be the number of things here.
    present, own_things = _here(row), _things(keeper)
    brings = [c for c in (_free(c, present) for c in row.common) if c.get("by") == key]
    if brings:
        groups = [*groups, {"name": "For everyone", "items": [{"words": c["words"], **travel._also(c), **_face(c, own_things), "in": bool(c.get("in"))} for c in brings]}]
    contact = (row.party or {}).get("cards", {}).get(key, "") if key != OWNER else "me"
    photo = travel_people.faces(keeper, [contact]).get(contact, "") if contact else ""
    return {"id": row.id, "main": row.id, "place": row.place, "scene": row.scene, "see": True,
            "goer": {"id": 0, "key": key, "name": name, "kind": "person", "photo": photo},
            "groups": groups, "todo": todo, "switches": [], "door": [], "out": [], "out_groups": []}


def _plain(pic):
    """A picture that comes with Rouh. One painted for somebody is theirs, and is a parcel to everybody else."""
    return pic if isinstance(pic, int) else travel_pics.PLAIN


REST = re.compile(r"^(?:|tell|see/(?P<see>[a-z0-9]{1,24})|with/(?P<goer>\d{1,12})|thing/(?P<thing>\d{1,12})|face/(?P<face>[a-z0-9]{1,24})|poster/(?P<shape>tall|wide))$")


def member_of(token: str, *, via: str = "") -> Member | None:
    """Whoever holds this share, or None when it is gone or the trip is."""
    from . import share_ends
    from .models import PageGuest

    share_ends.before_open(token)
    g = PageGuest.objects.filter(token=token).first()
    if g is None or not is_trip(g.rel) or ((g.via or "") if (g.via or "").startswith(VIA) else "") != via:
        return None
    return Member(g.token, number_of(g.rel), key_of(number_of(g.rel), g.email), _can(g), Own(g.org_id, g.user_id, quiet=True))


def answer(m: Member, method: str, rest: str, op: dict | None = None) -> dict | bytes:
    """One request of somebody the trip is shared with, answered from the keeper's side: {"half"}, one list, or a picture.
    Every way in comes through here: the share's own page, an account on this Rouh, and another person's Rouh."""
    found = REST.match(rest)
    if found is None:
        raise Refused("That is not there.")
    row = _trip(m.keeper, m.number)
    if found["thing"]:
        return _picture(m.keeper, row, int(found["thing"]))
    if found["face"]:
        return _portrait(m.keeper, row, found["face"])
    if found["shape"]:
        from . import travel_posters

        data = travel_posters.kept(m.keeper, row.id, found["shape"])
        if data is None:
            raise Refused("This trip has no poster of its own.")
        return data
    if method == "POST" and rest != "tell" and not m.can_change:
        raise Refused(f"You can look at this. Ask {_name_of_account(row.user_id)} to let you change it.")
    if found["see"]:
        if method == "POST":
            raise Refused("That list is theirs to change.")
        return {"one": _bare(see(row, found["see"]))}
    if found["goer"]:
        return {"one": _bare(with_them(m.keeper, m.number, int(found["goer"]), op if method == "POST" else None, quiet=True))}
    if method == "POST" and rest == "":
        change_half(m.keeper, m.number, m.key, op or {})
        row = _trip(m.keeper, m.number)
    return {"half": _bare({**half(row, m.key), "can": m.can_change})}


def _bare(said, key: str = ""):
    """The shared half without an address of the keeper's: a picture is named by its place in this half, a face by whose it is,
    so not even the id of a contact goes out."""
    if isinstance(said, dict):
        key = str(said.get("key") or key)
        return {k: (f"face/{key}?v={v.partition('?v=')[2]}" if v else "") if k == "photo" else
                f"thing/{v.rpartition('/')[2]}" if k == "pic" and isinstance(v, str) else _bare(v, key) for k, v in said.items()}
    return [_bare(x, key) for x in said] if isinstance(said, list) else said


_ADDRESS = re.compile(r"^(?:thing/\d{1,12}|face/[a-z0-9]{1,24})\?v=[A-Za-z0-9]{1,24}$")


def based(said, base: str):
    """What the keeper's side said, with each picture at an address this page can ask for. Any other address is dropped."""
    if isinstance(said, dict):
        return {k: (f"{base}/half/{v}" if isinstance(v, str) and _ADDRESS.match(v) else "" if k == "photo" else v if isinstance(v, int) else travel_pics.PLAIN)
                if k in ("photo", "pic") else based(v, base) for k, v in said.items()}
    return [based(x, base) for x in said] if isinstance(said, list) else said


def _picture(keeper, row, number: int) -> bytes:
    """A thing painted for the keeper, when it is among what everybody sees."""
    from . import travel_things
    from .models import TravelThing

    seen = {travel_things.key(c["words"]) for c in row.common}
    if is_open(row):
        seen |= {travel_things.key(i["words"]) for g in told_list(keeper, row) for i in g["items"]}
    for g, t in travel_people.along(keeper, row.id):
        whole = travel.the_list(travel_people.of(keeper, g.id))
        seen |= {travel_things.key(i["words"]) for group in travel.groups_of(t, whole) for i in group["items"]} | {travel_things.key(x["words"]) for x in t.extra}
    found = TravelThing.objects.filter(org_id=keeper.org_id, user_id=keeper.user_id, id=number, at__gt=0).values_list("key", "data", "item").first()
    if found is None or (found[0].rpartition("#")[0] if found[2] else found[0]) not in seen:
        raise Refused("This thing has no picture of its own.")
    return bytes(found[1])


def _portrait(keeper, row, key: str) -> dict:
    """The face of somebody on the trip."""
    from . import meeting_people, people

    contact = (row.party or {}).get("cards", {}).get(key) if any(key_of(row.id, s.email) == key for s in _shares(row)) else ""
    if key == OWNER:
        me = people.People().me(keeper.user_id, keeper.org_id)
        contact = me.id if me else ""
    elif re.fullmatch(r"g\d+", key):
        contact = next((g.contact_id for g, _ in travel_people.along(keeper, row.id, int(key[1:]))), "")
    got = meeting_people.photo_of(keeper, contact) if contact else None
    if got is None:
        raise Refused("There is no picture of them.")
    return {"type": got[1] if got[1] in ("image/jpeg", "image/png", "image/webp", "image/gif") else "image/jpeg", "raw": got[0]}


# --- their own row ------------------------------------------------------------------------------------


def _day(value, other: date) -> date:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return other


def take(row, said: dict) -> None:
    """Brings somebody's own row to where and when the trip is, as the keeper's side says it."""
    f, art = said.get("facts") or {}, said.get("poster") or {}
    new = {"place": str(f.get("place") or row.place)[:80], "map_name": str(f.get("map") or "")[:120], "start": _day(f.get("start"), row.start),
           "end": _day(f.get("end"), row.end), "scene": f["scene"] if f.get("scene") in travel.SCENES else row.scene,
           "weather": f["weather"] if isinstance(f.get("weather"), dict) else {}}
    new["end"] = max(new["start"], new["end"])
    changed = [k for k, v in new.items() if getattr(row, k) != v]
    for k in changed:
        setattr(row, k, new[k])
    from . import travel_posters

    painted = {"of": travel_posters._of(row), "at": art.get("at") or 0, "have": art["have"]} if art.get("have") else {}
    if row.art != painted:
        row.art = painted
        changed.append("art")
    if changed and row.pk:
        row.save(update_fields=changed)


def arrive(who, token: str, peer: str, said: dict):
    """A trip somebody shares, in the list of the person it is shared with: their own row, with their own list. A trip to
    the same place on the same days that is there already becomes it, with everything that is packed."""
    from django.db import transaction

    from .models import TravelTrip

    f = said.get("facts") or {}
    with transaction.atomic():
        whole = travel.the_list(who, change=True)   # also keeps two first visits at once from making two
        row = travel.rows(who).filter(share=token, peer=peer).first()
        if row is None:
            start, end = _day(f.get("start"), date.max), _day(f.get("end"), date.min)
            town = str(f.get("place") or "").partition(",")[0].strip().casefold()
            row = next((r for r in travel.rows(who).filter(share="", state=OPEN, start__lte=end, end__gte=start)[:20]
                        if r.place.partition(",")[0].strip().casefold() == town), None)
            if row is not None:
                row.share, row.peer, row.moved = token, peer, True
                row.save(update_fields=["share", "peer", "moved"])
        if row is None:
            kinds = [k for k in f.get("kinds") or [] if k in travel_people.KINDS]
            row = TravelTrip(**travel._mine(who), source="shared", share=token, peer=peer, moved=True, chose=True, created_at=time.time(),
                             start=start if start != date.max else travel.today_of(who), end=end if end != date.min else travel.today_of(who),
                             on=travel_people.fits(whole.groups, kinds, str(f.get("scene") or "")))
            take(row, said)
            row.save()
        else:
            take(row, said)
    return row


def gather(who) -> None:
    """Trips shared with an account of this very Rouh stand in its own Travel without its link being opened."""
    from .models import PageGuest, TravelTrip, User
    from .sharing import clean_email

    user = User.objects.filter(pk=who.user_id).only("email", "is_guest").first() if str(who.user_id).isdigit() else None
    email = clean_email(user.email) if user is not None and not user.is_guest else ""
    if not email:
        return
    tokens = list(PageGuest.objects.filter(email=email, via="", rel__startswith=PREFIX).exclude(user_id=str(who.user_id)).order_by("-created_at").values_list("token", flat=True)[:50])
    have = set(TravelTrip.objects.filter(share__in=tokens, peer="", user_id=str(who.user_id)).values_list("share", flat=True)) if tokens else set()   # bounded: at most the 50 shares above; one taken off the list stays off
    for token in tokens:
        m = member_of(token) if token not in have else None
        if m is None:
            continue
        try:
            said = answer(m, "GET", "")["half"]
        except Refused:
            continue
        row = arrive(who, token, "", said)
        row.snap = said
        row.save(update_fields=["snap"])


def part(who, row) -> None:
    """The share is over. What they packed stays theirs, as a trip of their own; an untouched one goes."""
    kept = bool(row.packed or row.extra or row.kept or row.used_at or row.todo)
    row.share, row.peer, row.snap, row.state = "", "", {}, row.state if kept else DISMISSED
    row.save(update_fields=["share", "peer", "snap", "state"])


def moved(row) -> None:
    """The keeper changed where or when: everybody's own row on this Rouh is brought along now, not when they next look."""
    from .models import TravelTrip

    new = {k: getattr(row, k) for k in travel_people.SAME}
    TravelTrip.objects.filter(main=row.id).update(**new)
    tokens = [s.token for s in _shares(row)]
    if tokens:
        TravelTrip.objects.filter(share__in=tokens, peer="").update(**new)


# --- the keeper's side: who it is shared with ----------------------------------------------------------


def name(who, number: int, email: str, called: str, contact_id: str = "") -> None:
    """What the keeper calls somebody, and which contact they are."""
    from django.db import transaction

    with transaction.atomic():
        row = travel.get(who, number, change=True)
        key, party = key_of(row.id, email), dict(row.party or {})
        said = " ".join(str(called or "").split())[:40]
        if said:
            party["names"] = {**(party.get("names") or {}), key: said}
        if contact_id:
            party["cards"] = {**(party.get("cards") or {}), key: str(contact_id)[:60]}
        row.party = party
        row.save(update_fields=["party"])


def allow(who, number: int, token: str, on: bool) -> None:
    from .models import PageGuest

    if not PageGuest.objects.filter(token=token, org_id=str(who.org_id), user_id=str(who.user_id), rel=rel_of(number)).update(role="edit" if on else "view"):
        raise Refused("They are not on this trip any more.")


def told(m: Member, said, listed=None) -> None:
    """How much somebody has left, as their own Rouh says, and their list while they let the others look at it."""
    from django.db import transaction

    got = _known(said)
    if got is None:
        return
    with transaction.atomic():
        row = travel.rows(m.keeper).select_for_update().filter(id=m.number).first()
        if row is None:
            return
        old = ((row.party or {}).get("told") or {}).get(m.key) or {}
        mine = (listed if listed is not None else old.get("list")) if got.get("open") else None   # not any more: what was told goes
        if _known(old) == got and mine == old.get("list"):
            return
        row.party = {**(row.party or {}), "told": {**((row.party or {}).get("told") or {}), m.key: {**got, "at": int(time.time()), **({"list": mine} if mine is not None else {})}}}
        row.save(update_fields=["party"])


__all__ = ["Ended", "Member", "Own", "address_of", "allow", "is_open", "leaving", "let", "say_left", "see", "told_list", "told_todo", "answer", "arrive", "change_half", "gather", "half", "is_trip", "key_of", "learns", "member_of", "moved", "name",
           "number_of", "part", "rel_of", "take", "told", "with_them"]
