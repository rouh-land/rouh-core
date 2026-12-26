"""Rouh's own address on rouhmail.com, in Settings, Connections, Rmail (`rouh/rouhmail.py`).

    GET  /api/settings/rouh-address           the address, how it stands, and its newest mail
    POST /api/settings/rouh-address/check     ask rouh.land again and take what waits there now
                                              (before there is one: `suggest`, up to four names for it)
    POST /api/settings/rouh-address/name/look {name}: is it free? free, taken or refused, and
                                              why; asked as the name is typed. {names: [...]}: the same
                                              for the suggestions, {"looks": [one each]}
    POST /api/settings/rouh-address/name      {name, terms}: the name the owner picked, once and for good,
                                              with the version of the Rouh Mail Terms the page showed
    POST /api/settings/rouh-address/key       the mail recovery key, for the owner's screen; {saved: true}
                                              says they saved it
    POST /api/settings/rouh-address/restore   {key}: bring back the mail kept locked with that key; how far
                                              it is comes with GET /api/settings/rouh-address
    GET  /api/settings/rouh-address/plan?ask= the plan as rouh.land has it now, and how the thing asked for stands
    POST /api/settings/rouh-address/plan      {do}: rouh.land's page for the plan, at start, change, keep, card, cancel
                                              or withdraw: it is all done there, and leads back here
    POST /api/rouhmail/wake                   rouh.land's nudge that mail waits, on the token this
                                              Rouh gave it (`Authorization: Bearer`); it carries nothing

The address is the Rouh's, and its mail is the owner's to read and answer: everybody else signed in is
told so, and nothing of it is sent to them.
"""
from __future__ import annotations

import asyncio
import json
import logging

from django.http import HttpRequest
from django.views.decorators.csrf import csrf_exempt

from .clock import _signed_in
from .common import answer, body_of, only, refuse
from .google import Meter

log = logging.getLogger("rouh.web.rouhmail")
NO_STORE = {"Cache-Control": "no-store"}
asks = Meter(30, 60.0)
wakes = Meter(30, 60.0)
#: A look for each pause in the typing: rouh.land holds a Rouh to 40 a minute itself.
looks = Meter(40, 60.0)
#: How often the page may ask how a payment stands: every 1.5 seconds while it waits.
plans = Meter(60, 60.0)
TOO_MANY = "That is too many attempts. Wait a minute."
NOT_YOURS = "Rouh's own address is its owner's, and only they read or answer its mail."


async def _owner(request):
    from rouh import rouhmail

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return None, refuse("Sign in first.", 401)
    if not await asyncio.to_thread(rouhmail.is_owner, me):
        return None, refuse(NOT_YOURS, 403)
    return me, None


@only("GET")
async def page(request: HttpRequest):
    from rouh import rouhmail

    me, no = await _owner(request)
    if no:
        return no
    return answer(await asyncio.to_thread(rouhmail.summary, me, host=request.get_host()), headers=NO_STORE)


@only("POST")
async def check(request: HttpRequest):
    from rouh import rouhmail

    me, no = await _owner(request)
    if no:
        return no
    if asks.too_many("check:" + str(me.user_id)):
        return refuse(TOO_MANY, 429)

    def go():
        said = ""
        try:
            new = rouhmail.take(me)
            row = rouhmail.box(me)
            if row.state == "ready":
                said = f"{new} new." if new else "Nothing new."
        except rouhmail.Refused as exc:
            said = str(exc)
        return {**rouhmail.summary(me, host=request.get_host()), "notice": said}

    return answer(await asyncio.to_thread(go), headers=NO_STORE)


async def _name(request, meter, ask):
    me, no = await _owner(request)
    if no:
        return no
    if meter.too_many("name:" + str(me.user_id)):
        return refuse(TOO_MANY, 429)
    from rouh import rouhmail

    try:
        got = await asyncio.to_thread(ask, me, body_of(request))
    except rouhmail.Refused as exc:
        return refuse(str(exc), 409)
    return answer(got, headers=NO_STORE)


@only("POST")
async def look(request: HttpRequest):
    from rouh import rouhmail

    return await _name(request, looks, lambda me, b: rouhmail.look_names(me, b["names"]) if "names" in b
                       else rouhmail.look_name(me, b.get("name")))


@only("POST")
async def choose(request: HttpRequest):
    from rouh import notices, rouhmail

    said = await _name(request, asks, lambda me, b: rouhmail.choose_name(me, b.get("name"), b.get("terms")))
    got = json.loads(said.content) if said.status_code == 200 else {}
    if got.get("state") == "ready" and len((got.get("summary") or {}).get("addresses") or []) < 2:
        # The notice that asked for a name has its answer, so it goes from the screen.
        me = await asyncio.to_thread(_signed_in, request)
        for link in (rouhmail.PAGE, "/?settings=rouh-address"):  # the second is where it opened before 24 December 2026
            await notices.settled(me, kind="mail", link=link)
    return said


@only("GET", "POST")
async def plan(request: HttpRequest):
    """The upgrade, for email only, and the way back to free. rouh.land does it all: this passes the press on."""
    from rouh import notices, rouhmail

    if request.method == "GET":
        ask = request.GET.get("ask") or ""
        said = await _name(request, plans, lambda me, _b: rouhmail.plan_look(me, ask))
        if said.status_code == 200 and ((json.loads(said.content).get("summary") or {}).get("plan") or {}).get("state") != "late":
            await notices.settled(await asyncio.to_thread(_signed_in, request), kind="mail", link=rouhmail.LATE)
        return said
    back = f"{request.scheme}://{request.get_host()}{rouhmail.PAGE}"
    return await _name(request, asks, lambda me, b: rouhmail.plan_ask(me, b, back))


@only("POST")
async def key(request: HttpRequest):
    from rouh import rouhmail

    me, no = await _owner(request)
    if no:
        return no
    if asks.too_many("key:" + str(me.user_id)):
        return refuse(TOO_MANY, 429)
    go = rouhmail.key_saved if body_of(request).get("saved") is True else rouhmail.key_text
    try:
        return answer(await asyncio.to_thread(go, me), headers=NO_STORE)
    except rouhmail.Refused as exc:
        return refuse(str(exc), 409)


@only("POST")
async def restore(request: HttpRequest):
    from rouh import rouhmail

    me, no = await _owner(request)
    if no:
        return no
    if asks.too_many("restore:" + str(me.user_id)):
        return refuse(TOO_MANY, 429)
    try:
        return answer(await asyncio.to_thread(rouhmail.restore, me, str(body_of(request).get("key") or "")[:400]),
                      headers=NO_STORE)
    except rouhmail.Refused as exc:
        return refuse(str(exc), 409)


@csrf_exempt
@only("POST")
async def wake(request: HttpRequest):
    """rouh.land's nudge. A wrong token is 404, as if there were nothing here."""
    from rouh import rouhmail

    if wakes.too_many("wake"):
        return refuse(TOO_MANY, 429)
    token = (request.headers.get("authorization") or "")[7:].strip()
    if not await asyncio.to_thread(rouhmail.wake, token):
        return refuse("Not found", 404)
    return answer({"ok": True}, status=202, headers=NO_STORE)
