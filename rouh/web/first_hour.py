"""Night 85's twenty genes for a newcomer's first hour, over the web (`rouh/first_hour.py`).

``GET /api/first-hour/connections``: how each connection stands, for the rows of Connections.
``POST /api/first-hour`` ``{switch, event, detail}``: one of them was used, as the page saw it.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import first_apt, first_fair, first_hour

from .common import answer, body_of, only, refuse, who


@only("GET")
async def connections(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)

    def read():
        if not any(first_hour.on(me, name) for name in ("conn_state", "conn_ready", "conn_help")) \
                and not first_fair.on(me, "conn_pick") \
                and not any(first_apt.on(me, name) for name in ("desk_first", "steps_send")):
            return None
        return first_hour.states(me)

    found = await sync_to_async(read)()
    if found is None:
        return refuse("That is switched off.", 404)
    return answer({"connections": found})


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in first_hour.GENES:
        return refuse("That is not one of night 85's genes.", 400)
    if not await sync_to_async(first_hour.used)(me, switch, str(body.get("event") or ""),
                                                  str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


__all__ = ["connections", "used"]
