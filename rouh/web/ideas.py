"""Ideas, at /ideas: things Rouh can do for the person, each one press from a chat that does it
(`rouh/ideas.py`, `ideaspage.js`).

    GET  /api/ideas           the groups, the ideas on offer with what each needs and its state, and what
                              the signed-in person hid
    POST /api/ideas/hidden    {idea, hidden}: hide an idea ("Not for me") or show it again; answers
                              {hidden} as it now is, or 400 with the words to show
    GET  /ideas, /ideas/<id>  the page, and the page with one idea's sheet open

Only the signed-in person's own hidden list is read or written.
"""
from __future__ import annotations

import asyncio

from django.http import HttpRequest

from .clock import _signed_in
from .common import answer, body_of, only, refuse

NO_STORE = {"Cache-Control": "no-store"}


@only("GET")
async def page(request: HttpRequest):
    from rouh import ideas

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    got = await asyncio.to_thread(ideas.page, me)
    return answer(got, headers=NO_STORE)


@only("POST")
async def hidden(request: HttpRequest):
    from rouh import ideas

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)
    try:
        got = await asyncio.to_thread(ideas.hide, me, str(body.get("idea") or ""), bool(body.get("hidden")))
    except ValueError as exc:
        return refuse(str(exc), 400)
    return answer({"hidden": got}, headers=NO_STORE)


async def address(request: HttpRequest, idea: str):
    """`/ideas/<id>`: the page, which opens that idea's sheet; an idea the page does not have draws the
    list with a word that it is gone, so an old link still lands somewhere useful."""
    from .views import index

    return await index(request)
