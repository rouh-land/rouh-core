"""A trip several people are on: who is on it, what they share, and the same page for everybody (`rouh/travel_share.py`).

For the person whose trip it is, and for an account whose own row it is, beside `rouh/web/travel.py`:

    GET  /api/travel/people?trip=<n>&q=     their contacts a few letters find, each with what they are called and their addresses
    POST /api/travel/<n>/people             {"act": "add", "contact"}            a child, a pet or somebody they pack for
                                            {"act": "remove" | "rename", "goer", "name"}
                                            {"act": "share", "email", "name", "contact", "notify"}   the person packs for themselves
                                            {"act": "unshare", "token"}, {"act": "putback", "was"}, {"act": "allow", "token", "on"}
    GET  /api/travel/<n>/with/<goer>        what is packed for a child or a pet on this trip; POST one change of it
    GET  /api/travel/<n>/half/<rest>        a picture of the shared half: thing/<n>, face/<key> or poster/<shape>
    POST /api/travel/<n>/leave              off a trip somebody else shared

For somebody it is shared with who has no Rouh of their own, signed in through rouh.land, under their own share and for that
one trip: `/shared/<token>/travel/<the same>`, with `own` for the trip itself and `list` for the list they begin with.

Once the trip is in their own Rouh (`rouh/shared_home.py`) the link says so, with a press that opens it there, in a browser or
in the phone app: `/travel/shared/<token>` on their Rouh (`arrived`) is that trip among their own.
"""
from __future__ import annotations

import asyncio
import logging
import re

from django.http import HttpRequest, HttpResponse

from .. import travel_pics
from .clock import _signed_in
from .common import answer, body_of, only, refuse

log = logging.getLogger("rouh.travel")
NO_STORE = {"Cache-Control": "no-store"}


def _picture(data) -> HttpResponse:
    raw, kind = (data["raw"], data["type"]) if isinstance(data, dict) else (data, "image/webp")
    return HttpResponse(raw, content_type=kind, headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff",
                                                         "Content-Security-Policy": "sandbox; default-src 'none'"})


async def theirs(who, row, method: str, rest: str, op: dict | None = None):
    """The keeper's side of a shared trip, here or in another Rouh."""
    from rouh import travel_link, travel_share

    if row.peer:
        return await travel_link.call(who, row, method, rest, op)

    def here():
        m = travel_share.member_of(row.share)
        if m is None:
            raise travel_share.Ended(travel_share.ENDED)
        return travel_share.answer(m, method, rest, op)
    return await asyncio.to_thread(here)


async def page(who, number: int, base: str, op: dict | None = None) -> dict:
    """One trip as its page reads it, after one change when there is one: their own suitcase, and what is shared."""
    from rouh import travel, travel_link, travel_share

    row = await asyncio.to_thread(travel.get, who, number)
    act, half, offline, more = str((op or {}).get("act") or ""), None, "", {}
    if not row.share:
        if op is not None:
            more = await asyncio.to_thread(_keepers, who, row, act, op)
        return await asyncio.to_thread(_keeper_page, who, number, more)
    try:
        if op is not None and (act in travel_share.ALL_TODO or act in travel_share.SHARED):
            sent = {**op, "act": travel_share.ALL_TODO[act]} if act in travel_share.ALL_TODO else await asyncio.to_thread(_placed, who, row, op)
            half = (await theirs(who, row, "POST", "", sent)).get("half")
        elif act in ("everyone", "alone"):
            first = await asyncio.to_thread(_for_everyone, who, row, op)
            half = (await theirs(who, row, "POST", "", first)).get("half")
            await asyncio.to_thread(travel.change, who, number, {"act": "out", "item": op.get("item"), "on": act == "everyone"})
        elif act == "open":   # their own say, whatever they may change of what is shared
            await asyncio.to_thread(travel_share.let, who, number, op.get("on") is True)
            more = {"said": True}
            if row.peer:
                travel_link.say(who, row)
        elif op is not None:
            if act in ("days", "dismiss", "undismiss"):
                raise travel.Refused("Only whoever made this trip can change that.")
            more = await asyncio.to_thread(travel.change, who, number, op)
            if row.peer:
                travel_link.say(who, row)
        if half is None and (op is None or not row.peer):   # a press is answered from here, and the next look asks their Rouh
            half = (await theirs(who, row, "GET", "")).get("half")
    except travel_link.Away as exc:
        if op is not None and not more:
            raise
        offline = str(exc)
    except travel_share.Ended:
        await asyncio.to_thread(lambda: travel_share.part(who, travel.get(who, number)))
        raise

    def put_together() -> dict:
        row = travel.get(who, number)
        if half is not None:
            travel_share.take(row, half)
            if row.snap != half:
                row.snap = half
                row.save(update_fields=["snap"])
        said = half or row.snap or {}
        got = travel.one(who, number)
        mine = next((p for p in said.get("people") or [] if p.get("you")), None)
        if mine is not None and half is None:   # the keeper's side has not heard of the last press yet
            now = travel_share.learns(row, travel.the_list(who))
            held = [c for c in said.get("common") or [] if c.get("by") == mine["key"]]
            said = {**said, "people": [{**p, "left": now["left"] + sum(not c["in"] for c in held), "took": now["took"] + sum(c["in"] for c in held), "open": bool(now.get("open"))} if p is mine else p for p in said["people"]]}
        return {**got, **{k: v for k, v in more.items() if k in ("was", "added", "missed", "known", "reset")}, "mine": False, "offline": offline,
                "party": {k: travel_share.based(said.get(k), base) for k in ("people", "common", "todo")} | {"owner": said.get("owner") or "", "shared": True, "can": bool(said.get("can"))}}
    got = await asyncio.to_thread(put_together)
    if got.get("poster"):
        got["poster"] = {k: v.replace(f"/api/travel/{number}/", f"{base}/", 1) for k, v in got["poster"].items()}
    return got


#: What is kept with what, when a list does not have the thing itself: with the toothbrush, or with the phone's charger.
NEAR = {travel_pics.NUMBER[a]: travel_pics.NUMBER[b] for a, b in (("sun cream", "toothbrush"), ("hair dryer", "toothbrush"), ("insect spray", "toothbrush"), ("medicine", "toothbrush"),
                                                                  ("travel adapter", "phone charger"), ("power bank", "phone charger"), ("cable pouch", "phone charger")) if a in travel_pics.NUMBER and b in travel_pics.NUMBER}


def _placed(who, row, op: dict) -> dict:
    """A thing somebody writes for everybody, under the category where their own list has the same thing."""
    from rouh import travel, travel_things

    if op.get("act") != "common_add" or op.get("group"):
        return op
    words, groups = str(op.get("words") or ""), travel.the_list(who).groups
    said, looks = travel_things.key(words), travel_pics.known(words)
    here = [g for g in travel.groups_of(row, travel.the_list(who)) if g["when"] not in ("door", "switch") or g["id"] in row.on] if row is not None else groups

    def holds(among, same) -> str:
        return next((g["name"] for g in among if g["when"] != "door" and any(same(i) for i in g["items"])), "")
    # Their own words, then the same thing in other words, on this trip's list first; then where such things are kept.
    alike = [lambda i: travel_things.key(i["words"]) == said, lambda i: looks is not None and travel_pics.known(i["words"]) == looks,
             lambda i: looks in NEAR and travel_pics.known(i["words"]) == NEAR[looks]]
    name = next((n for same in alike if (n := holds(here, same))), "") or next((n for same in alike[:2] for g in (groups, travel.starter()) if (n := holds(g, same))), "")
    return {**op, "group": name} if name else op


def _for_everyone(who, row, op: dict) -> dict:
    """A thing of somebody's own, as it goes on the list for everybody, or back."""
    from rouh import travel, travel_same

    item = str(op.get("item") or "")
    if op.get("act") == "alone":
        return {"act": "common_out", "item": item}
    groups = travel.groups_of(row, travel.the_list(who))
    at = travel_same.homes(groups, row.extra).get(item) or []
    live = [g for g in travel_same.active(row, groups) if g in at and g["when"] != "door"] or at   # the groups it is seen in
    found = next(iter(travel_same.each(groups, item)), None)
    if found is None:
        found = next((x for x in row.extra if x["id"] == item), None)
    if found is None:
        raise travel.Refused("That is not on your list any more.")
    return {"act": "common_add", "item": item, "words": found["words"], **travel._also(found), "group": live[0]["name"] if live else "", "with": [g["name"] for g in live[1:]], "pic": found.get("pic"), "by": True, "in": item in row.packed}


def _keepers(who, row, act: str, op: dict) -> dict:
    """One change of a trip by whoever made it."""
    from rouh import travel, travel_link, travel_share

    if act in travel_share.SHARED:
        travel_share.change_half(who, row.id, travel_share.OWNER, _placed(who, row, op))
        return {}
    if act in travel_share.ALL_TODO:
        travel_share.change_half(who, row.id, travel_share.OWNER, {**op, "act": travel_share.ALL_TODO[act]})
        return {}
    if act == "open":
        travel_share.let(who, row.id, op.get("on") is True)
        return {}
    if act in ("everyone", "alone"):
        first = _for_everyone(who, row, op)
        was = act == "alone" and next((c for c in row.common if c["id"] == first["item"]), None)
        travel_share.change_half(who, row.id, travel_share.OWNER, first)
        got = travel.change(who, row.id, {"act": "out", "item": first["item"], "on": act == "everyone"})
        return travel.change(who, row.id, {"act": "pack", "item": first["item"], "on": True}) if was and was.get("in") else got
    got = travel.change(who, row.id, op)
    if act in ("days", "undismiss"):   # a trip that is back is there for everybody again
        now = travel.get(who, row.id)
        travel_share.moved(now)
        travel_link.again(who, now)
    return got


def _keeper_page(who, number: int, more: dict) -> dict:
    from rouh import travel, travel_share

    row = travel.get(who, number)
    said = travel_share.half(row, travel_share.OWNER)
    for p in said["people"]:
        if p.get("token") and not p.get("rouh"):   # the link is what they open, where no Rouh of theirs holds it
            p["link"] = _link(f"/shared/{p['token']}")
    return {**travel.one(who, number), **{k: v for k, v in more.items() if k in ("was", "added", "missed", "known", "reset")}, "mine": True, "offline": "",
            "party": {k: said[k] for k in ("people", "common", "todo", "owner", "shared")} | {"can": True}}


# --- one address of a trip, for its own account and for a share's page -------------------------------


_WITH = re.compile(r"^with/(\d{1,12})$")
_SEE = re.compile(r"^see/([a-z0-9]{1,24})$")
_HALF = re.compile(r"^half/(.+)$")


async def _one(request, who, number: int, base: str, rest: str):
    """`rest` of one trip's addresses, for whoever's row it is."""
    from rouh import travel, travel_link, travel_read, travel_share, travel_things

    op = body_of(request) if request.method == "POST" else None
    if rest == "":
        got = await page(who, number, base, op)
        if op is not None and op.get("act") in ("add", "done") and not getattr(who, "quiet", False):
            travel_read.soon(travel_things.soon(who))
        return answer(got, headers=NO_STORE)
    row = await asyncio.to_thread(travel.get, who, number)
    half = _HALF.match(rest)
    if half and op is None and row.share:
        return _picture(await theirs(who, row, "GET", half[1]))
    along = _WITH.match(rest)
    if along:
        goer = int(along[1])
        if row.share:
            got = travel_share.based((await theirs(who, row, "POST" if op is not None else "GET", f"with/{goer}", op))["one"], base)
        else:
            got = await asyncio.to_thread(travel_share.with_them, who, number, goer, op)
            if op is not None and op.get("act") == "add":
                travel_read.soon(travel_things.draw(who))
        return answer({**got, "main": number}, headers=NO_STORE)
    looks = _SEE.match(rest)
    if looks and op is None:   # somebody's own list, while they let the others look at it
        got = travel_share.based((await theirs(who, row, "GET", rest))["one"], base) if row.share else await asyncio.to_thread(travel_share.see, row, looks[1])
        return answer({**got, "id": number, "main": number}, headers=NO_STORE)
    if rest == "leave" and op is not None and row.share:
        if row.peer:
            await asyncio.to_thread(travel_link.left, who, row)
        else:
            m = await asyncio.to_thread(travel_share.member_of, row.share)
            if m is not None:
                from .guests import _store

                gone = await asyncio.to_thread(travel_share.leaving, m.keeper, m.number, await asyncio.to_thread(travel_share.address_of, m.token))
                await asyncio.to_thread(_store().remove, m.keeper, m.token)
                await travel_share.say_left(m.keeper, gone)
        await asyncio.to_thread(_gone, who, number)
        return answer({"left": True}, headers=NO_STORE)
    return refuse("Not found.", 404)


def _gone(who, number: int) -> None:
    from rouh import travel

    travel.rows(who).filter(id=number).update(share="", peer="", snap={}, state=travel.DISMISSED)


def _over(why: str):
    """They are off the trip. Never kept by a browser, which may keep a 410: with Undo they are on it again."""
    return answer({"error": why}, status=410, headers=NO_STORE)


async def _said(work):
    from rouh import travel, travel_share

    try:
        return await work()
    except travel_share.Ended as exc:
        return _over(str(exc))
    except travel.Refused as exc:
        return refuse(str(exc), 400)


@only("GET", "POST")
async def own(request: HttpRequest, number: int, rest: str = ""):
    who = await asyncio.to_thread(_signed_in, request)
    if who is None:
        return refuse("Sign in first.", 401)
    return await _said(lambda: _one(request, who, number, f"/api/travel/{number}", rest.strip("/")))


# --- who is on it ------------------------------------------------------------------------------------


@only("GET")
async def people(request: HttpRequest):
    from rouh import travel_people

    who = await asyncio.to_thread(_signed_in, request)
    if who is None:
        return refuse("Sign in first.", 401)
    number = request.GET.get("trip") or ""
    if not number.isdigit():
        return refuse("Not found.", 404)

    async def work():
        return answer(await asyncio.to_thread(travel_people.search, who, int(number), request.GET.get("q") or ""), headers=NO_STORE)
    return await _said(work)


@only("POST")
async def party(request: HttpRequest, number: int):
    """Somebody comes along, or stays at home; only for whoever made the trip."""
    from rouh import travel, travel_people, travel_share

    who = await asyncio.to_thread(_signed_in, request)
    if who is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)
    act = str(body.get("act") or "")

    async def work():
        row = await asyncio.to_thread(travel.get, who, number)
        if row.share:
            raise travel.Refused("Only whoever made this trip can add somebody to it.")
        more: dict = {}
        if act == "add":
            more = await asyncio.to_thread(travel_people.add, who, number, str(body.get("contact") or ""))
        elif act in ("remove", "rename"):
            goer = int(body["goer"]) if str(body.get("goer") or "").isdigit() else 0
            more = await asyncio.to_thread(travel_people.remove, who, number, goer) if act == "remove" else \
                await asyncio.to_thread(travel_people.rename, who, goer, body.get("name"))
        elif act == "share":
            more = await _share(request, who, row, body)
        elif act == "unshare":
            more = await _unshare(who, row, str(body.get("token") or ""))
        elif act == "putback":
            more = await _put_back(who, row, body.get("was"))
        elif act == "allow":
            await asyncio.to_thread(travel_share.allow, who, number, str(body.get("token") or ""), bool(body.get("on")))
        else:
            raise travel.Refused("That is not something a trip can do.")
        return answer({**await asyncio.to_thread(_keeper_page, who, number, {}), "done": more}, headers=NO_STORE)
    return await _said(work)


async def _share(request, who, row, body: dict) -> dict:
    """Shares the trip with one person: the one way anything is shared (`guests.share_and_tell`), or straight into their own
    Rouh when it is connected to this one."""
    from rouh import landshare, sharing, travel, travel_link, travel_share, watch_link
    from rouh.web import guests

    email = sharing.clean_email(body.get("email"))
    if not email:
        raise travel.Refused("That is not an email address. Write the whole of it, like name@example.com.")
    if email == sharing.clean_email(getattr(who, "email", "")):
        raise travel.Refused("That is your own address, and the trip is yours already.")
    called = " ".join(str(body.get("name") or "").split())[:40] or email.split("@")[0]
    role = "view" if body.get("role") == "view" else "edit"
    peer = await asyncio.to_thread(watch_link.rouh_for, who, email)
    why = "" if peer is not None else await asyncio.to_thread(landshare.refusal, who.org_id)
    if why:
        raise travel.Refused(why)
    rel, title = travel_share.rel_of(row.id), f"{row.place}, {travel.when_said(row.start, row.end, await asyncio.to_thread(travel.today_of, who))}"
    await asyncio.to_thread(travel_share.name, who, row.id, email, called, str(body.get("contact") or ""))
    try:
        if peer is not None:
            share, _ = await asyncio.to_thread(guests._store().invite, who, rel, title, email, role, "")
            got = await travel_link.offer(who, share["token"], peer, called)
            if got["rouh"]:
                return {"said": got["said"], "link": "", "sent": False}
            return {"said": got["said"], "link": _link(share["path"]), "sent": False}
        told = await guests.share_and_tell(who, guests._owner_name(request.user), rel, title, email, role, notify=body.get("notify", True) is not False,
                                           message=guests.clean_message(body.get("message")))
    except ValueError as exc:
        raise travel.Refused(str(exc)) from None
    log.info("trip %s was shared with a person, %s", row.id, "and the letter went" if told.sent else "without a letter")
    said = f"An email with the link went to {email}. It may land in their spam." if told.sent else \
        f"The email did not go: {told.trouble}. Send them the link." if told.trouble else "No email was sent. Send them the link."
    return {"said": said, "link": _link(told.share["path"]), "sent": told.sent}


def _link(path: str) -> str:
    from .watchlist import _link as link

    return link(path)


async def _unshare(who, row, token: str) -> dict:
    from rouh import travel, travel_link, travel_share
    from rouh.web import guests

    def read():
        g = next((s for s in travel_share._shares(row) if s.token == token), None)
        if g is None:
            raise travel.Refused("They are not on this trip any more.")
        return {"token": g.token, "email": g.email, "role": g.role, "guest_id": g.guest_id, "created_at": g.created_at, "mailed_at": g.mailed_at,
                "rouh": g.via[len(travel_share.VIA):] if (g.via or "").startswith(travel_share.VIA) else "",
                "name": ((row.party or {}).get("names") or {}).get(travel_share.key_of(row.id, g.email)) or g.email}
    was = await asyncio.to_thread(read)
    await asyncio.to_thread(travel_share.leaving, who, row.id, was["email"])
    await asyncio.to_thread(guests._store().remove, who, token)
    if was["rouh"]:
        await asyncio.to_thread(travel_link.ended, who, token, was["rouh"])
    return {"was": was, "name": was["name"]}


async def _put_back(who, row, was) -> dict:
    """Undo of taking somebody off: the very share they had, so their link and their suitcase are there again."""
    from rouh import sharing, travel, travel_link, travel_share, watch_link
    from rouh.models import LinkPeer, PageGuest, User

    def put():
        token, email = (sharing.clean_token(str(was.get("token") or "")), sharing.clean_email(was.get("email"))) if isinstance(was, dict) else ("", "")
        if not token or not email or PageGuest.objects.filter(token=token).exists():
            raise travel.Refused("They cannot be put back. Share the trip with them again.")
        guest, joined = User.objects.filter(email__iexact=email).first(), str(was.get("guest_id") or "")
        PageGuest.objects.create(token=token, user_id=str(who.user_id), org_id=str(who.org_id), rel=travel_share.rel_of(row.id), title=row.place[:200],
                                 email=email, role="view" if was.get("role") == "view" else "edit", created_at=float(was.get("created_at") or 0),
                                 guest_id=joined if guest is not None and joined == str(guest.pk) else "", mailed_at=was.get("mailed_at"))
        return LinkPeer.objects.filter(org_id=str(who.org_id), label=str(was.get("rouh") or "-")).first()
    peer = await asyncio.to_thread(put)
    if watch_link.usable(peer):
        await travel_link.offer(who, str(was["token"]), peer, str(was.get("name") or "")[:40])
    return {"back": True}


# --- the page of a share, for somebody without a Rouh of their own ----------------------------------


async def joined(request, token: str):
    """(who, their own row) for the person a trip is shared with, signed in under that very address; None when it is not theirs."""
    from rouh import travel, travel_share
    from rouh.models import PageGuest
    from rouh.tenancy import GUEST_ORG
    from rouh.web import guests

    user = request.user
    if not getattr(user, "is_authenticated", False):
        return None

    def find():
        share = guests._store().find(token)
        if share is None or not travel_share.is_trip(share["rel"]) or not guests._store().belongs_to(share, user):
            return None
        m = travel_share.member_of(token)
        if m is None:
            return None
        who = travel_share.Own(GUEST_ORG, str(user.pk), str(user.email or ""), quiet=True) if user.is_guest else _signed_in(request)
        if who is None:
            return None
        row = travel.rows(who).filter(share=token, peer="").first()
        if row is not None and user.is_guest and row.state == travel.DISMISSED:   # it was in their own Rouh, and that is not connected any more
            row.state = travel.OPEN
            row.save(update_fields=["state"])
        if row is None:
            row = travel_share.arrive(who, token, "", travel_share.answer(m, "GET", "")["half"])
            PageGuest.objects.filter(token=token, guest_id="").update(guest_id=str(user.pk))
        return who, row
    try:
        return await asyncio.to_thread(find)
    except travel.Refused:
        return None


@only("GET", "POST")
async def shared(request: HttpRequest, token: str, rest: str):
    """`/shared/<token>/travel/<rest>`: that one trip, for the person it is shared with, and the list they begin with."""
    from rouh import travel, travel_share

    got = await joined(request, token)
    if got is None and await asyncio.to_thread(at_home, request.user, token):
        return _over("This trip is in your own Rouh now. Open Travel there.")
    if got is None:
        return _over(travel_share.ENDED) if getattr(request.user, "is_authenticated", False) else refuse(travel_share.ENDED, 401)
    who, row = got
    rest, base = rest.strip("/"), f"/shared/{token}/travel/{row.id}"

    async def work():
        if rest == "list":
            return answer(await asyncio.to_thread(travel.listed, who) if request.method == "GET" else
                          await asyncio.to_thread(travel.change_list, who, body_of(request)), headers=NO_STORE)
        number, _, more = rest.partition("/")
        if number != str(row.id):
            return refuse("Not found.", 404)
        if more.startswith("poster/") and request.method == "GET":
            return _picture(await theirs(who, row, "GET", more))
        return await _one(request, who, row.id, base, more)
    return await _said(work)


def at_home(user, token: str) -> dict | None:
    """Where a trip shared with this person is now, when that is their own Rouh: {"place", "address", "path"}. A connection that
    is not there any more gives the trip back to its link."""
    from rouh import travel, travel_link, travel_share, watch_link
    from rouh.models import PageGuest
    from rouh.web import guests

    share = guests._store().find(token)
    if share is None or not travel_share.is_trip(share["rel"]) or not guests._store().belongs_to(share, user):
        return None
    g = PageGuest.objects.filter(token=token, via__startswith=travel_share.VIA).first()
    if g is None:
        return None
    peer = travel_link._peer(g.org_id, g.via[len(travel_share.VIA):])
    if peer is not None and peer.state == "blocked":
        return None
    if not watch_link.usable(peer):   # they are on the trip still, so the link they were given opens it again
        PageGuest.objects.filter(token=token, via=g.via).update(via="")
        return None
    try:
        row = travel_share._trip(travel_share.Own(g.org_id, g.user_id), travel_share.number_of(g.rel))
    except travel.Refused:
        return None
    return {"place": row.place, "address": (peer.address or "").rstrip("/"), "path": f"/travel/shared/{token}"}


def _home_page(request, home: dict) -> HttpResponse:
    from urllib.parse import quote

    from rouh.web import guests

    return guests.home_page(request, {**home, "href": home["address"] + home["path"] if home["address"] else "",
                                      "app": "rouh://open?path=" + quote(home["path"], safe="")})


@only("GET")
async def arrived(request: HttpRequest, token: str):
    """`/travel/shared/<token>`: a trip somebody shared, among this person's own, by the link it was shared with."""
    from django.http import HttpResponseRedirect

    from rouh import addressing, travel

    who = await asyncio.to_thread(_signed_in, request)
    found = await asyncio.to_thread(lambda: travel.rows(who).filter(share=token).exclude(state=travel.DISMISSED).values_list("id", flat=True).first()) if who else None
    return HttpResponseRedirect(f"{addressing.TRAVEL}/{found}" if found else addressing.TRAVEL, status=303)


async def page_of(request: HttpRequest, token: str):
    """The page `/shared/<token>` opens for a trip, or None when this share is no trip of theirs."""
    from django.http import HttpResponseRedirect
    from django.middleware.csrf import get_token
    from django.shortcuts import render

    from rouh import addressing, travel_share
    from rouh.web import guests

    home = await asyncio.to_thread(at_home, request.user, token)
    if home is not None:
        return _home_page(request, home)
    got = await joined(request, token)
    if got is None:
        share = await asyncio.to_thread(guests._store().find, token)   # a trip there is no way to any more is said, never an empty page
        return guests._gone_page(request) if share is not None and travel_share.is_trip(share["rel"]) else None
    who, row = got
    if not request.user.is_guest:   # somebody with an account here has it among their own trips
        return HttpResponseRedirect(f"{addressing.TRAVEL}/{row.id}", status=303)
    get_token(request)
    response = render(request, "rouh/travel_shared.html", {"place": row.place, "trip": row.id, "api": f"/shared/{token}/travel", "base": f"/shared/{token}",
                                                           "me": getattr(request.user, "email", "")})
    for name, value in guests.READER_HEADERS.items():
        response[name] = value
    response["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; "
                                           "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    response["X-Frame-Options"] = "DENY"
    return response


__all__ = ["arrived", "at_home", "joined", "own", "page_of", "party", "people", "shared"]
