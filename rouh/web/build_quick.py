"""Four genes for building Rouh faster, over the web (`rouh/build_quick.py`, night 58).

``POST /api/build-quick`` ``{switch, event, detail}``: one of them was used, as the page saw it.
``POST /api/build-quick/drop`` ``{code, away, screen, why}``: the page's connection to Rouh
dropped and came back, kept for a run's brief (`socket_drops`).
``GET /api/build-quick/owner?path=/models``: the genes that make that screen and their files
(`screen_owner`).
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import build_quick, switches

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in build_quick.GENES:
        return refuse("That is not one of night 58's genes.", 400)
    if not await sync_to_async(build_quick.used)(me, switch, str(body.get("event") or ""),
                                           str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


@only("POST")
async def drop(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    kept = await sync_to_async(build_quick.drop)(me, body.get("code") or 0, body.get("away") or 0,
                                           str(body.get("screen") or ""), str(body.get("why") or ""))
    if not kept:
        return refuse("That was not kept: it is switched off.", 404)
    return answer({"ok": True})


@only("GET")
async def owner(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    if not await sync_to_async(switches.on)("screen_owner", getattr(me, "org_id", None) or None):
        return refuse("That is switched off.", 404)
    found = await sync_to_async(build_quick.owner)(str(request.GET.get("path") or "/"))
    return answer(found, headers={"Cache-Control": "no-store"})


__all__ = ["drop", "owner", "used"]
