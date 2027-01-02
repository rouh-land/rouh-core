"""A shared trip that arrives by itself in the other person's own Rouh (`rouh/travel_share.py`).

The watch list does this already (`rouh/watch_link.py`), and a trip goes the same way: the other person's Rouh is found by
their contact, trusted by its connection of Rouh Link, and every message is locked, signed and held to a fixed form
(`link/forms.py`) before anything here reads it. What is shared stays in the keeper's Rouh, in one copy. What the other
person packs stays in theirs: their Rouh says how much is left, and their list only while they let the others look at it.

    travel.offer   keeper -> theirs   "this trip is shared with you", or it goes somewhere else now
    travel.move    keeper -> theirs   the same, of a trip they have from a link already, with what they packed there; nobody is told
    travel.call    theirs -> keeper   one look at the shared half, or one change of it, answered at once (`travel_share.answer`)
    travel.ended   keeper -> theirs   taken off, or the trip is
    travel.left    theirs -> keeper   they left it

An offer, an end and a leave wait for a Rouh that is off, for up to 30 days. A call does not: while the keeper's Rouh is off
the shared half is shown as it was last read, and their own suitcase can be packed all the same.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import time

from . import travel, travel_pics, travel_share
from .travel import Refused
from .travel_share import VIA, Ended

log = logging.getLogger("rouh.travel")

#: How long a call may take, how soon after a change this Rouh says how much is left, and the largest picture handed over.
CALL, SAY, MOST = 10.0, 3.0, 1_400_000


class Away(Refused):
    """The keeper's Rouh does not answer now."""


def _peer(org: str, label: str):
    from .models import LinkPeer

    return LinkPeer.objects.filter(org_id=str(org), label=label).first()


# --- the keeper's side -------------------------------------------------------------------------------


def _offer(who, token: str) -> dict:
    m = travel_share.member_of(token, via=_via(token))
    if m is None:
        raise Refused("That share is not there any more.")
    row = travel_share._trip(m.keeper, m.number)
    return {"token": token, "owner_name": travel_share._name_of_account(row.user_id), "role": "edit" if m.can_change else "view",
            "facts": travel_share.facts(row, travel.the_list(m.keeper))}


def _via(token: str) -> str:
    from .models import PageGuest

    return PageGuest.objects.filter(token=token).values_list("via", flat=True).first() or ""


async def offer(who, token: str, peer, called: str) -> dict:
    """Gives the trip to the other person's Rouh: delivered, waiting for it, or refused by an older one, and then the share is
    an ordinary one again, opened from its link."""
    from .link import wire
    from .models import PageGuest
    from .watch_link import rouh_name

    def via(value: str):
        return asyncio.to_thread(lambda: PageGuest.objects.filter(token=token, org_id=str(who.org_id), user_id=str(who.user_id)).update(via=value))

    await via(VIA + peer.label)
    body, theirs = await asyncio.to_thread(_offer, who, token), rouh_name(peer)
    try:
        await wire.ask(str(who.org_id), peer, "travel.offer", body, timeout=8)
        return {"rouh": theirs, "said": f"It is in {called}'s own Travel now, in their Rouh, {theirs}."}
    except wire.Refusal as exc:
        await via("")
        log.info("a shared trip was refused by %s (%s)", peer.label, exc.said)
        return {"rouh": "", "said": f"{called}'s Rouh does not take shared trips yet, so it opens from the link."}
    except wire.Unreachable:
        await asyncio.to_thread(wire.queue, str(who.org_id), peer, "travel.offer", body)
        return {"rouh": theirs, "said": f"{called}'s Rouh, {theirs}, is not answering now. The trip gets there when it is back."}


async def move(who, token: str, peer) -> bool:
    """A trip shared by a link goes into its person's own Rouh, quietly (`rouh/shared_home.py`), with what they packed from the
    link. False, with nothing changed, while that Rouh is off or from before this. The link then says where the trip is."""
    from .link import wire
    from .models import PageGuest, TravelTrip
    from .tenancy import GUEST_ORG

    def theirs():
        return TravelTrip.objects.filter(share=token, peer="").first()

    def read():
        row = theirs()
        if row is not None and row.org_id != GUEST_ORG:
            return None   # they have an account on this very Rouh, and the trip is among their own there
        bag = _bag_of(row) if row is not None and row.state == travel.OPEN else None
        return {**_offer(who, token), **({"bag": bag} if bag else {})}

    def settle() -> bool:
        from django.db import transaction

        with transaction.atomic():
            g = PageGuest.objects.select_for_update().filter(token=token, org_id=str(who.org_id), user_id=str(who.user_id), via="").first()
            if g is None:
                return False
            g.via = VIA + peer.label
            g.save(update_fields=["via"])
            TravelTrip.objects.filter(share=token, peer="", org_id=GUEST_ORG).update(state=travel.DISMISSED)
        return True
    try:
        body = await asyncio.to_thread(read)
        got = await wire.ask(str(who.org_id), peer, "travel.move", body, timeout=8) if body else None
    except (Refused, wire.Refusal, wire.Unreachable, asyncio.TimeoutError):
        return False
    return bool(isinstance(got, dict) and got.get("ok") and await asyncio.to_thread(settle))


#: What goes along of a suitcase packed from a link: the trip's list as it was there, and everything done to it.
_ITEM = {"id": str, "words": str, "also": str, "b": bool, "each": (int, float), "unused": bool, "pic": int, "here": bool, "group": str}


def _bag_of(row) -> dict | None:
    """What somebody did with a trip at its link, or None while it is as it came."""
    if row.kept is None and not (row.todo or row.packed or row.extra or (row.party or {}).get("open")):
        return None
    whole = travel.the_list(travel_share.Own(row.org_id, row.user_id))
    return {"groups": whole.groups if row.kept is None else row.kept, **{k: getattr(row, k) for k in ("on", "off", "lent", "packed", "counts", "extra", "todo")},
            "open": travel_share.is_open(row)}


def _unpacked(bag) -> dict | None:
    """That, as another Rouh sent it, held to what a trip is made of."""
    if not isinstance(bag, dict):
        return None

    def thing(i: dict) -> dict:
        kept = {k: i[k] for k, kind in _ITEM.items() if isinstance(i.get(k), kind) and (kind is bool or not isinstance(i[k], bool))}
        for k, most in (("id", 40), ("words", 120), ("also", travel.ALSO), ("group", 40)):
            if k in kept:
                kept[k] = _text(kept[k], most)
        if isinstance(i.get("was"), list):   # what it was before two things were made one (`travel_same.py`)
            kept["was"] = ids(i["was"])
        if "pic" in kept and not 0 <= kept["pic"] < len(travel_pics.NAMES):
            kept.pop("pic")
        return kept

    def things(value, most: int) -> list[dict]:
        return [t for t in (thing(i) for i in _each(value, most)) if t.get("id") and t.get("words")]

    def ids(value) -> list[str]:
        return [_id(i) for i in value if isinstance(i, str)][:travel.THINGS] if isinstance(value, list) else []

    def numbers(value, most: int) -> dict:
        return {_id(k): v for k, v in list(value.items())[:travel.THINGS] if isinstance(v, int) and not isinstance(v, bool) and 0 < v <= most} if isinstance(value, dict) else {}
    groups = [{"id": _id(g.get("id")), "name": _text(g.get("name"), 60), "when": g["when"], "items": [{"b": False, "each": 0, "unused": False, **i} for i in things(g.get("items"), travel.THINGS)]}
              for g in _each(bag.get("groups"), travel.GROUPS) if g.get("when") in (travel.ALWAYS, travel.SWITCH, travel.DOOR) and g.get("id")]
    return {"kept": groups, "on": ids(bag.get("on")), "off": ids(bag.get("off")), "lent": ids(bag.get("lent")), "packed": numbers(bag.get("packed"), 10**11), "counts": numbers(bag.get("counts"), 99),
            "extra": things(bag.get("extra"), travel.EXTRA), "todo": [d for d in _errands(bag.get("todo")) if d["id"] and d["words"]], "open": bag.get("open") is True} if groups else None


def _unpack(who, number: int, bag) -> None:
    """What they packed at the link goes on, in their own Travel. Never over a list that is being packed there already."""
    from django.db import transaction

    got = _unpacked(bag)
    if got is None:
        return
    with transaction.atomic():
        row = travel.get(who, number, change=True)
        if row.kept is not None or row.packed or row.extra or row.todo:
            return
        for k in ("kept", "on", "off", "lent", "packed", "counts", "extra", "todo"):
            setattr(row, k, got[k])
        row.party = {**(row.party or {}), **({"open": True} if got["open"] else {})}
        row.used_at = time.time() if got["packed"] else row.used_at
        row.save()


def _held(org: str, shares) -> list[tuple]:
    from .watch_link import usable

    out = []
    for s in shares:
        if (s.via or "").startswith(VIA):
            peer = _peer(org, s.via[len(VIA):])
            if usable(peer):
                out.append((s, peer))
    return out


def again(who, row) -> None:
    """The trip goes somewhere else, or on other days: everybody's Rouh is told."""
    from .link import wire

    for s, peer in _held(str(who.org_id), travel_share._shares(row)):
        try:
            wire.queue(str(who.org_id), peer, "travel.offer", _offer(who, s.token))
        except Exception:
            log.exception("%s could not be told that a trip moved", peer.label)


def ended(who, token: str, label: str) -> None:
    from .link import wire

    peer = _peer(str(who.org_id), label)
    if peer is None or peer.state == "blocked":
        return
    try:
        wire.queue(str(who.org_id), peer, "travel.ended", {"token": token})
    except Exception:
        log.exception("%s could not be told that a trip is not shared any more", label)


def _called(ctx, form: dict) -> dict:
    """One call of the Rouh a trip was given to, for that trip alone."""
    from .models import PageGuest

    via = VIA + ctx.peer.label
    m = travel_share.member_of(form["token"], via=via)
    if m is None or m.keeper.org_id != str(ctx.org):
        return {"status": 410, "error": travel_share.ENDED}
    PageGuest.objects.filter(token=m.token, guest_id="").update(guest_id=via)   # their Rouh opened it: they are on the trip
    if "mine" in form:
        said = form["mine"]
        travel_share.told(m, said, _listed(said["list"]) if said.get("open") is True and "list" in said else None)
    try:
        got = travel_share.answer(m, form["method"], form.get("rest") or "", form.get("body") if isinstance(form.get("body"), dict) else {})
    except Ended as exc:
        return {"status": 410, "error": str(exc)}
    except Refused as exc:
        return {"status": 400, "error": str(exc)}
    raw, kind = (got["raw"], got["type"]) if isinstance(got, dict) and "raw" in got else (got, "image/webp") if isinstance(got, bytes) else (None, "")
    if raw is not None:
        return {"status": 200, "type": kind, "b64": base64.b64encode(raw).decode()} if len(raw) <= MOST else {"status": 400, "error": "That picture is too large."}
    return {"status": 200, "json": got}


# --- the other person's side ----------------------------------------------------------------------------


def _text(value, most: int) -> str:
    return " ".join(str(value or "").split())[:most]


def _count(value) -> int:
    return max(0, min(9999, value)) if isinstance(value, int) and not isinstance(value, bool) else 0


def _pic(value):
    return value if isinstance(value, str) and travel_share._ADDRESS.match(value) else \
        value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < len(travel_pics.NAMES) else travel_pics.PLAIN


def _also(x: dict) -> dict:
    """The quieter line under a thing, as another Rouh says it."""
    said = _text(x.get("also"), travel.ALSO)
    return {"also": said} if said else {}


def _with(x: dict) -> dict:
    """The other groups a thing is in, as another Rouh says it."""
    names = [_text(n, 60) for n in x["with"][:travel.GROUPS] if isinstance(n, str)] if isinstance(x.get("with"), list) else []
    return {"with": names} if names else {}


def _each(value, most: int) -> list[dict]:
    return [x for x in value if isinstance(x, dict)][:most] if isinstance(value, list) else []


def _id(value) -> str:
    return _text(value, 40)


def clean(h) -> dict:
    """The shared half another Rouh answered with, held to what a page here draws and nothing else."""
    h = h if isinstance(h, dict) else {}
    f, art = ((h.get(k) if isinstance(h.get(k), dict) else {}) for k in ("facts", "poster"))
    w = f.get("weather") if isinstance(f.get("weather"), dict) else {}
    people = []
    for p in _each(h.get("people"), 60):
        kind = p.get("kind") if p.get("kind") in ("child", "pet") else "person"
        photo = p.get("photo") if isinstance(p.get("photo"), str) and travel_share._ADDRESS.match(p["photo"]) else ""
        people.append({"key": _id(p.get("key")), "name": _text(p.get("name"), 40) or "Somebody", "kind": kind, "photo": photo,
                       **{k: bool(p.get(k)) for k in ("you", "owner", "joined")}, **({"goer": _count(p["goer"])} if p.get("goer") else {}),
                       **({"left": _count(p["left"]), "took": _count(p.get("took")), "open": p.get("open") is True} if "left" in p else {})})
    return {"facts": {"place": _text(f.get("place"), 80), "map": _text(f.get("map"), 120), "start": _text(f.get("start"), 10), "end": _text(f.get("end"), 10),
                      "scene": f.get("scene") if f.get("scene") in travel.SCENES else "city",
                      "kinds": [k for k in f.get("kinds") or [] if isinstance(k, int)][:20] if isinstance(f.get("kinds"), list) else [],
                      "weather": {**{k: w[k] for k in ("low", "high") if isinstance(w.get(k), int) and abs(w[k]) < 80},
                                  **{k: _text(w.get(k), 12) for k in ("sky", "kind") if w.get(k)}} if isinstance(w.get("low"), int) and isinstance(w.get("high"), int) else {}},
            "poster": {"at": _count_at(art.get("at")), "have": [s for s in ("tall", "wide") if isinstance(art.get("have"), list) and s in art["have"]]} if art else None,
            "owner": _text(h.get("owner"), 40) or "Somebody", "shared": True, "can": bool(h.get("can")), "people": people,
            "common": [{"id": _id(c.get("id")), "words": _text(c.get("words"), 120), **_also(c), "pic": _pic(c.get("pic")), "in": bool(c.get("in")),
                        "mine": c.get("mine") is True, "group": _text(c.get("group"), 60), **_with(c), "was": _text(c.get("was"), 40), **{k: _text(c.get(k), 40) for k in ("by", "by_name", "in_by", "in_name")}} for c in _each(h.get("common"), travel_share.COMMON)],
            "todo": _errands(h.get("todo"))}


def _count_at(value) -> int:
    return int(value) if isinstance(value, (int, float)) and 0 <= value < 1e11 else 0


def _listed(value) -> list[dict]:
    """The list somebody lets the others look at, as their Rouh says it, with what they have to do as one more group (`_told`).
    A picture of their own stays with them."""
    return [{"name": travel_share.ERRANDS_NAME, "todo": _errands(g["todo"])} if isinstance(g.get("todo"), list) else {"name": _text(g.get("name"), 60), "items": [{"words": _text(i.get("words"), 120), **_also(i), "pic": travel_share._plain(_pic(i.get("pic"))), "n": _count(i.get("n")), "in": bool(i.get("in"))}
                                                        for i in _each(g.get("items"), travel.THINGS)]} for g in _each(value, travel.GROUPS)]


def _errands(value) -> list[dict]:
    """What is to do, as another Rouh says it."""
    return [{"id": _id(d.get("id")), "words": _text(d.get("words"), 160), "done": bool(d.get("done"))} for d in _each(value, travel.TODO)]


def _told(who, row) -> list[dict]:
    """One's own list for the keeper's Rouh, while the others may look at it. What is to do goes as a group of it, which a
    Rouh from before each list had its own shows as one."""
    todo = travel_share.told_todo(row)
    return travel_share.told_list(who, row) + ([{"name": travel_share.ERRANDS_NAME, "todo": todo, "items": [{"words": d["words"], "pic": travel_pics.PLAIN, "n": 0, "in": d["done"]} for d in todo]}] if todo else [])


def _clean_one(got) -> dict:
    """What is packed for a child or a pet, as another Rouh says it."""
    got = got if isinstance(got, dict) else {}

    def things(value) -> list[dict]:
        return [{"id": _id(i.get("id")), "words": _text(i.get("words"), 120), **_also(i), **_with(i), "pic": _pic(i.get("pic")), "n": _count(i.get("n")), "in": bool(i.get("in")),
                 **({"extra": True} if i.get("extra") else {}), **({"why": _text(i.get("why"), 10), "group": _id(i.get("group"))} if "why" in i else {})} for i in _each(value, travel.THINGS)]

    def groups(value) -> list[dict]:
        return [{"id": _id(g.get("id")), "name": _text(g.get("name"), 60), "pic": _pic(g.get("pic")), **({"on": bool(g["on"])} if "on" in g else {}),
                 **({"many": _count(g["many"])} if "many" in g else {}), **({"items": things(g["items"])} if "items" in g else {})} for g in _each(value, travel.GROUPS)]

    g = got.get("goer") if isinstance(got.get("goer"), dict) else {}
    photo = g.get("photo") if isinstance(g.get("photo"), str) and travel_share._ADDRESS.match(g["photo"]) else ""
    return {**{k: _text(got.get(k), 120) for k in ("place", "when", "start", "scene", "state", "door_name")}, "id": _count(got.get("id")), "nights": _count(got.get("nights")),
            "away": got.get("away") if isinstance(got.get("away"), int) else 0, "weather": None, "choosing": False, "main": 0,
            "switches": groups(got.get("switches")), "groups": groups(got.get("groups")), "door": [], "out": things(got.get("out")), "out_groups": groups(got.get("out_groups")), "todo": _errands(got.get("todo")),
            **({"added": _id(got["added"])} if got.get("added") else {}),
            **({"known": [{"id": _id(i.get("id")), "words": _text(i.get("words"), 120), **_also(i), "pic": _pic(i.get("pic")), "groups": [{"id": _id(g.get("id")), "name": _text(g.get("name"), 60)} for g in _each(i.get("groups"), travel.GROUPS)]}
                          for i in _each(got["known"], travel.THINGS)]} if "known" in got else {}), **({"was": [_id(x) for x in got["was"]][:travel.THINGS]} if isinstance(got.get("was"), list) else {}),
            "goer": {"id": _count(g.get("id")), "key": _id(g.get("key")), "name": _text(g.get("name"), 40), "kind": g.get("kind") if g.get("kind") in ("child", "pet") else "person", "photo": photo}}


async def call(who, row, method: str, rest: str, op: dict | None = None) -> dict | bytes:
    """One request of the keeper's Rouh, answered as `travel_share.answer` does here, with how much is left said on the way."""
    from .link import wire
    from .watch_link import usable

    def before():
        mine = travel_share.learns(row, travel.the_list(who))
        if mine.get("open") and (rest == "tell" or row.id in _OWED):
            mine["list"] = _told(who, row)
        return _peer(str(who.org_id), row.peer), mine

    peer, mine = await asyncio.to_thread(before)
    if not usable(peer):
        raise Away("The connection to their Rouh is not there now.")
    form = {"token": row.share, "method": method, "rest": rest, "mine": mine, **({"body": op} if op is not None else {})}
    try:
        got = await wire.ask(str(who.org_id), peer, "travel.call", form, timeout=CALL)
    except (wire.Unreachable, asyncio.TimeoutError):
        raise Away("The Rouh this trip is kept in does not answer now.") from None
    except wire.Refusal as exc:
        raise Away(f"The Rouh this trip is kept in said: {_text(exc.said, 160)}") from None
    got = got if isinstance(got, dict) else {}
    _OWED.discard(row.id)
    if got.get("status") == 410:
        raise Ended(travel_share.ENDED)
    if got.get("status") != 200:
        raise Refused(_text(got.get("error"), 200) or "That was not done.")
    if "b64" in got:
        try:
            return {"raw": base64.b64decode(str(got["b64"]), validate=True)[:MOST], "type": got["type"] if got.get("type") in ("image/jpeg", "image/png", "image/webp", "image/gif") else "image/png"}
        except ValueError:
            raise Refused("That picture did not come over whole.") from None
    said = got.get("json") if isinstance(got.get("json"), dict) else {}
    return {"one": _clean_one(said["one"])} if "one" in said else {"half": clean(said.get("half"))}


_SAYING: dict[int, asyncio.Task] = {}
#: Trips whose keeper's Rouh was off when it was to hear: the next call says it all.
_OWED: set[int] = set()


def say(who, row) -> None:
    """A moment after the last press, the keeper's Rouh hears how much is left."""
    async def later():
        await asyncio.sleep(SAY)
        _SAYING.pop(row.id, None)
        try:
            await call(who, await asyncio.to_thread(travel.get, who, row.id), "POST", "tell")
        except Refused as exc:
            _OWED.add(row.id)
            log.info("how much is left could not be said: %s", exc)
        except Exception:
            log.exception("how much is left could not be said")

    old = _SAYING.pop(row.id, None)
    if old is not None:
        old.cancel()
    _SAYING[row.id] = asyncio.get_running_loop().create_task(later())


def left(who, row) -> None:
    """They leave the trip: the keeper's Rouh takes the share away."""
    from .link import wire

    peer = _peer(str(who.org_id), row.peer)
    if peer is not None and peer.state != "blocked":
        wire.queue(str(who.org_id), peer, "travel.left", {"token": row.share})


def _owner(org: str):
    """Whose Rouh this is: a trip that arrives is theirs."""
    from . import runtime
    from .synapse import master

    who = runtime.tenancy.identity_of(master.owner_id()) if master.owner_id() else None
    return who if who is not None and str(who.org_id) == str(org) else None


def _arrived(ctx, form: dict):
    from .link import trust
    from .models import TravelTrip

    who = _owner(ctx.org)
    if who is None or not trust.reaches(ctx.peer, "personal"):
        return None
    new = not TravelTrip.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id), share=form["token"], peer=ctx.peer.label).exists()
    said = clean({"facts": form.get("facts"), "owner": form.get("owner_name")})
    row = travel_share.arrive(who, form["token"], ctx.peer.label, {**said, "poster": (row_art(who, form["token"], ctx.peer.label))})
    if not row.snap:   # until it is opened, this is all that is known of it here: whose it is
        row.snap = said
        row.save(update_fields=["snap"])
    return who, row, new, said["owner"]


def row_art(who, token: str, label: str) -> dict | None:
    """The poster a trip is known to have, kept when only its days are told again."""
    row = travel.rows(who).filter(share=token, peer=label).first()
    return {"at": row.art.get("at"), "have": row.art.get("have")} if row is not None and row.art else None


def _register() -> None:
    from .link import wire

    @wire.handles("travel.offer")
    async def on_offer(ctx, form):
        got = await asyncio.to_thread(_arrived, ctx, form)
        if got is None:
            return {"ok": False, "error": "This connection was not given what is personal here."}
        who, row, new, owner = got
        if new:
            from . import addressing, notices, runtime

            address = f"{addressing.TRAVEL}/{row.id}"
            title, body = f"{owner} shared a trip with you: {row.place}", "It is in your Travel, with a packing list of your own."
            await notices.notify(title=title, body=body, link=address, link_label="Open", kind="travel", who=who, key=f"travel:shared:{row.id}",
                                 phone_text=f"{title}\n\n{body}\n\n{(runtime.config.public_url or '').rstrip('/')}{address}")
        return {"ok": True}

    @wire.handles("travel.move")
    def on_move(ctx, form):
        got = _arrived(ctx, form)
        if got is None:
            return {"ok": False, "error": "This connection was not given what is personal here."}
        who, row, new, _ = got
        if new and form.get("bag"):
            _unpack(who, row.id, form["bag"])
        return {"ok": True}

    @wire.handles("travel.call")
    def on_call(ctx, form):
        return _called(ctx, form)

    @wire.handles("travel.ended")
    def on_ended(ctx, form):
        who = _owner(ctx.org)
        for row in travel.rows(who).filter(share=form["token"], peer=ctx.peer.label) if who else []:
            travel_share.part(who, row)
        return {"ok": True}

    @wire.handles("travel.left")
    async def on_left(ctx, form):
        from .models import PageGuest

        def off():
            g = PageGuest.objects.filter(token=form["token"], org_id=str(ctx.org), via=VIA + ctx.peer.label).first()
            if g is None:
                return None
            keeper = travel_share.Own(g.org_id, g.user_id)
            try:
                gone = travel_share.leaving(keeper, travel_share.number_of(g.rel), g.email) if travel_share.is_trip(g.rel) else None
            except Refused:
                gone = None   # the trip is gone too
            g.delete()
            return (keeper, gone) if gone else None
        got = await asyncio.to_thread(off)
        if got is not None:
            await travel_share.say_left(*got)
        return {"ok": True}


_register()

__all__ = ["Away", "again", "call", "clean", "ended", "left", "move", "offer", "say"]
