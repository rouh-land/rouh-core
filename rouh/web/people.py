"""A contact's face and addresses, for the contact card, the meeting card and the profile.

    GET  /api/people/<person id>/photo              the picture, or 404 when they have none
    GET  /api/people/<person id>/addresses          every address of theirs, as one list
    POST /api/people/<person id>/addresses/silo     {"address", "silo"}: that address's silo

The picture on their iCloud card when it carries one, else the LinkedIn photo Rouh kept for
them before a meeting (`rouh/meeting_people.py`, `photo_of`). Only ever the signed-in person's
own contact: the person is looked up in their own Synapse Master, by both their ids, so an id
from somebody else's Master is simply not found.
"""
from __future__ import annotations

import asyncio
import re

from django.http import HttpRequest, HttpResponse

from .common import answer, body_of, only, refuse, who

#: A person's id in Synapse.
_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


@only("GET")
async def photo(request: HttpRequest, person_id: str):
    from rouh import meeting_people

    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if not _ID.match(person_id or ""):
        return refuse("not found", 404)
    got = await asyncio.to_thread(meeting_people.photo_of, me, person_id)
    if got is None:
        return refuse("not found", 404)
    body, kind = got
    response = HttpResponse(body, content_type=kind if kind.startswith("image/") else "image/jpeg")
    # Private: the person's own contact, behind their sign-in. The address changes with the
    # picture (`photo_url`), so it can be kept a day.
    response["Cache-Control"] = "private, max-age=86400"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response


def _addresses_now(me, person_id: str) -> dict | None:
    from rouh import person_addresses
    from rouh.people import People

    person = People().person(str(me.user_id), str(me.org_id), person_id)
    if person is None:
        return None
    # The person's own (their picked card, or the profile Rouh keeps for them when none is picked):
    # their whole list, with which addresses receive shares (`rouh/landemails.py`), as Anatomy, You draws it.
    mine = _is_mine(me, person)
    land = None
    if mine:
        from rouh import landemails

        land = landemails.current(me)
    return person_addresses.view(str(me.user_id), str(me.org_id), person, land, mine=mine)


def _is_mine(me, person) -> bool:
    from rouh import my_card
    from rouh.people import People

    if getattr(person, "is_me", False) or my_card.is_my_card(str(me.user_id), str(me.org_id), person):
        return True
    own = People().person(str(me.user_id), str(me.org_id), "me")
    return own is not None and str(own.id or "") == str(person.id or "")


@only("GET")
async def addresses(request: HttpRequest, person_id: str):
    """GET /api/people/<person id>/addresses: every address of the person as one list
    (`rouh/person_addresses.py`), the same rows the contact card and the profile draw."""
    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if not _ID.match(person_id or ""):
        return refuse("not found", 404)
    got = await asyncio.to_thread(_addresses_now, me, person_id)
    if got is None:
        return refuse("That contact is not there.", 404)
    return answer({"ok": True, **got}, headers={"Cache-Control": "no-store"})


@only("POST")
async def address_silo(request: HttpRequest, person_id: str):
    """POST /api/people/<person id>/addresses/silo {"address", "silo"}: one of the person's addresses put in
    a silo, or ("" for silo) taken out of it. Answers the list as it now reads."""
    from rouh import person_addresses, silos

    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if not _ID.match(person_id or ""):
        return refuse("not found", 404)
    body = body_of(request)
    address = str(body.get("address") or "").strip().lower()[:320]
    now = await asyncio.to_thread(_addresses_now, me, person_id)
    if now is None:
        return refuse("That contact is not there.", 404)
    if address not in {r["address"].lower() for r in now["rows"]}:
        return refuse("That address is not one of theirs.", 400)
    try:
        await asyncio.to_thread(person_addresses.set_silo, str(me.user_id), str(me.org_id), address,
                                str(body.get("silo") or "") or None)
    except silos.Refused as exc:
        return refuse(str(exc), 400)
    got = await asyncio.to_thread(_addresses_now, me, person_id)
    return answer({"ok": True, **(got or {})})


@only("POST")
async def address_land(request: HttpRequest, person_id: str):
    """POST /api/people/<person id>/addresses/land {"do": "add"|"again"|"remove", "email", "silo"?}: one of
    the person's own addresses put on their rouh.land account for shares (its link goes), its link sent
    again, or taken off (`rouh/landemails.py`). Only on their own card. rouh.land alone says whether an
    address is verified; this only asks it. Answers the list as it now reads, with `said`."""
    from rouh import landemails

    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if not _ID.match(person_id or ""):
        return refuse("not found", 404)
    now = await asyncio.to_thread(_addresses_now, me, person_id)
    if now is None:
        return refuse("That contact is not there.", 404)
    if not now.get("me"):
        return refuse("Only your own addresses can be set up for shares.", 403)
    body = body_of(request)
    try:
        got = await asyncio.to_thread(landemails.act, me, str(body.get("do") or ""), body.get("email"),
                                      str(body.get("silo") or "") or None)
    except landemails.Refused as exc:
        return refuse(str(exc), 400, **(await asyncio.to_thread(_addresses_now, me, person_id) or {}))
    after = await asyncio.to_thread(_addresses_now, me, person_id)
    return answer({"ok": True, "said": got.get("said") or "Done.", **(after or {})})
