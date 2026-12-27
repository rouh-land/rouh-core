"""Birthdays and name days, at /birthdays: ready messages to copy, and present ideas (`rouh/greetings.py`).

    GET  /api/greetings             today, the next two weeks, the family's birthdays, and earlier ones
    GET  /api/greetings/<n>         one person's day; opening it is kept, so Rouh knows it was seen
    POST /api/greetings/<n>         {"act": "copied"} | {"act": "edit", "text"} | {"act": "other"} (other words) |
                                    {"act": "find"} (look for present ideas); the last two answer the day again
    GET  /api/greetings/people      who Rouh writes for, and why
    GET  /api/greetings/find?q=     contacts by name, each with what Rouh does for them
    POST /api/greetings/person      {"key", "as": family | close | brief}
    GET  /api/greetings/picture/<name>   a picture of a present idea, kept here

Only the signed-in person's own, asked for by their organisation and account together.
"""
from __future__ import annotations

import asyncio
import mimetypes

from django.http import HttpRequest

from .clock import _signed_in
from .common import answer, body_of, file_response, only, refuse

NO_STORE = {"Cache-Control": "no-store"}


async def _answer(request, work):
    """What `work(me)` gives for the person signed in, on a thread when it is not a coroutine; a refusal in words."""
    from rouh import greetings

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    try:
        got = await work(me) if asyncio.iscoroutinefunction(work) else await asyncio.to_thread(work, me)
    except greetings.Refused as exc:
        return refuse(str(exc), 400)
    return answer(got, headers=NO_STORE)


@only("GET")
async def page(request: HttpRequest):
    from rouh import greetings

    return await _answer(request, greetings.page)


@only("GET")
async def people(request: HttpRequest):
    from rouh import greetings

    return await _answer(request, greetings.people)


@only("GET")
async def find(request: HttpRequest):
    from rouh import greetings

    return await _answer(request, lambda me: greetings.find(me, str(request.GET.get("q") or "")))


@only("POST")
async def person(request: HttpRequest):
    from rouh import greetings

    body = body_of(request)

    def work(me):
        greetings.choose(me, str(body.get("key") or ""), str(body.get("as") or ""))
        return {"ok": True}

    return await _answer(request, work)


@only("GET", "POST")
async def one(request: HttpRequest, number: int):
    from rouh import greetings, greetings_ideas, greetings_words

    if request.method == "GET":
        return await _answer(request, lambda me: greetings.one(me, number, opened=True))
    body = body_of(request)
    act = str(body.get("act") or "")

    async def work(me):
        if act == "copied":
            await asyncio.to_thread(greetings.copied, me, number)
        elif act == "edit":
            await asyncio.to_thread(greetings.edit, me, number, str(body.get("text") or ""))
        elif act == "other":
            await greetings_words.other(me, number)
        elif act == "find":
            row = await asyncio.to_thread(greetings.get, me, number)
            if (row.ideas or {}).get("state") != "looking":
                await greetings_ideas.start(me, row)
        else:
            raise greetings.Refused("That is not something this page does.")
        return {"ok": True} if act in ("copied", "edit") else await asyncio.to_thread(greetings.one, me, number)

    return await _answer(request, work)


@only("GET")
async def picture(request: HttpRequest, name: str):
    from rouh import greetings_ideas

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    path = await asyncio.to_thread(greetings_ideas.picture_path, me, name)
    if path is None:
        return refuse("That picture is not here.", 404)
    response = file_response(str(path), mimetypes.guess_type(name)[0] or "image/webp")
    response["Cache-Control"] = "private, max-age=31536000, immutable"
    return response
