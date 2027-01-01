"""Travel, at /travel: a packing list for each trip (`rouh/travel.py`, `rouh/travel_read.py`).

    GET  /api/travel          the trip that matters now, whole; the others, the one to ask about, and past ones
    POST /api/travel          {"act": "new", "place", "start", "nights"}: a trip begun by hand, answered whole
    GET  /api/travel/<n>      one trip
    POST /api/travel/<n>      one change of it: pack, count, out, group, add, keep, again, repack, days, dismiss,
                              undismiss, done, reopen; answers the trip after it
    GET  /api/travel/list     the whole list
    POST /api/travel/list     one change of it: add, item, move, remove, drop, restore, rename, when, newgroup, note

Only the signed-in person's own, asked for by their organisation and account together.
"""
from __future__ import annotations

import asyncio

from django.http import HttpRequest

from .clock import _signed_in
from .common import answer, body_of, only, refuse

NO_STORE = {"Cache-Control": "no-store"}


async def _answer(request, work):
    from rouh import travel

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    try:
        return answer(await work(me), headers=NO_STORE)
    except travel.Refused as exc:
        return refuse(str(exc), 400)


@only("GET", "POST")
async def page(request: HttpRequest):
    from rouh import travel, travel_read

    async def read(me):
        return await travel_read.opened(me, await asyncio.to_thread(travel.page, me))

    async def new(me):
        body = body_of(request)
        number = await asyncio.to_thread(travel.begin, me, body.get("place"), body.get("start"), body.get("nights"))
        travel_read.soon(travel_read.choose(me, number))
        return await asyncio.to_thread(travel.one, me, number)

    return await _answer(request, read if request.method == "GET" else new)


@only("GET", "POST")
async def one(request: HttpRequest, number: int):
    from rouh import travel, travel_read

    async def work(me):
        if request.method == "GET":
            return await asyncio.to_thread(travel.one, me, number)
        op = body_of(request)
        got = await asyncio.to_thread(travel.change, me, number, op)
        if op.get("act") == "days" and got["choosing"]:
            travel_read.soon(travel_read.choose(me, number))
        elif op.get("act") == "done" and (got.get("learned") or {}).get("sorting"):
            travel_read.soon(travel_read.sort(me, number))
        return got

    return await _answer(request, work)


@only("GET", "POST")
async def whole(request: HttpRequest):
    from rouh import travel

    async def work(me):
        if request.method == "GET":
            return await asyncio.to_thread(travel.listed, me)
        return await asyncio.to_thread(travel.change_list, me, body_of(request))

    return await _answer(request, work)
