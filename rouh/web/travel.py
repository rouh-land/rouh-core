"""Travel, at /travel: a packing list for each trip (`rouh/travel.py`, `rouh/travel_read.py`).

    GET  /api/travel          the trip that matters now, whole; the others, the one to ask about, and past ones
    POST /api/travel          {"act": "new", "place", "start", "nights"}: a trip begun by hand, answered whole
    GET  /api/travel/<n>      one trip
    POST /api/travel/<n>      one change of it: pack, count, out, group, add, keep, again, repack, days, dismiss,
                              undismiss, done, reopen; answers the trip after it
    GET  /api/travel/<n>/poster/<tall|wide>   its own poster, a WebP picture
    GET  /api/travel/list     the whole list
    POST /api/travel/list     one change of it: add, item, move, remove, drop, restore, rename, when, newgroup, note

Only the signed-in person's own, asked for by their organisation and account together.
"""
from __future__ import annotations

import asyncio

from django.http import HttpRequest, HttpResponse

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
        travel_read.soon(travel_read.ready(me, number))
        return await asyncio.to_thread(travel.one, me, number)

    return await _answer(request, read if request.method == "GET" else new)


@only("GET", "POST")
async def one(request: HttpRequest, number: int):
    from rouh import travel, travel_pics, travel_read

    async def work(me):
        if request.method == "GET":
            return await asyncio.to_thread(travel.one, me, number)
        op = body_of(request)
        got = await asyncio.to_thread(travel.change, me, number, op)
        if op.get("act") == "days" and got["choosing"]:
            travel_read.soon(travel_read.ready(me, number))
        elif op.get("act") == "done" and (got.get("learned") or {}).get("sorting"):
            travel_read.soon(travel_read.sort(me, number))
        if op.get("act") in ("add", "done"):
            travel_read.soon(travel_pics.learn(me))
        return got

    return await _answer(request, work)


@only("GET", "POST")
async def whole(request: HttpRequest):
    from rouh import travel, travel_pics, travel_read

    async def work(me):
        if request.method == "GET":
            return await asyncio.to_thread(travel.listed, me)
        op = body_of(request)
        got = await asyncio.to_thread(travel.change_list, me, op)
        if op.get("act") in ("add", "item", "rename", "newgroup"):
            travel_read.soon(travel_pics.learn(me))
        return got

    return await _answer(request, work)


@only("GET")
async def poster(request: HttpRequest, number: int, shape: str):
    from rouh import travel_posters

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    data = await asyncio.to_thread(travel_posters.kept, me, number, shape)
    if data is None:
        return refuse("This trip has no poster of its own.", 404)
    # Its address changes with it (`travel_posters.address`), and it is this person's alone.
    return HttpResponse(data, content_type="image/webp", headers={"Cache-Control": "private, max-age=31536000, immutable"})
