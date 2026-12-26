"""Settings, Connections, Add another, at /anatomy/connections/add/<category> (`rouh/new_connection.py`).

    GET  /api/settings/new-connection?category=   the open request of that category and how it stands, what stops a
                                                  look or a build on this Rouh, and the newest builds started here
    POST /api/settings/new-connection             {category, do}: `look` {words} or {change} or {retry}, `reset`, and
                                                  `build` {look}: the id of the look the person has in front of them

Every answer is the page again; `build` adds `started`. Only an administrator may look, change or build, and each
person has only their own requests.
"""
from __future__ import annotations

import asyncio
import logging

from django.http import HttpRequest

from .clock import _signed_in, their_clock
from .common import answer, body_of, only, refuse
from .google import Meter

log = logging.getLogger("rouh.web.new_connection")
NO_STORE = {"Cache-Control": "no-store"}
meter = Meter(20, 60.0)


@only("GET", "POST")
@their_clock
async def endpoint(request: HttpRequest):
    from rouh import new_connection as nc

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if request.method == "GET":
        return answer(await nc.page(me, request.GET.get("category", "")), headers=NO_STORE)
    if not getattr(me, "is_admin", False):
        return refuse("Only an administrator of this Rouh can add a connection.", 403)
    if meter.too_many("new-connection:" + str(me.user_id)):
        return refuse("That is too many at once. Wait a minute.", 429)
    body = body_of(request)
    cat, do = nc.category(body.get("category")), body.get("do")
    more = {}
    try:
        if do == "look":
            await nc.look(me, cat, words=body.get("words") or "", change=body.get("change") or "",
                          retry=body.get("retry") is True)
        elif do == "reset":
            await nc.reset(me, cat)
        elif do == "build":
            more["started"] = await nc.build(me, cat, str(body.get("look") or ""))
        else:
            return refuse("Choose look, build or start over.", 400)
    except nc.Refused as exc:
        return refuse(str(exc), 400, **(await nc.page(me, cat)))
    return answer({**(await nc.page(me, cat)), **more}, headers=NO_STORE)
