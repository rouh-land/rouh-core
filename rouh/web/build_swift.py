"""Four genes for building Rouh faster, over the web (`rouh/build_swift.py`, night 59).

``POST /api/build-swift`` ``{switch, event, detail}``: one of them was used, as the page saw it.
``GET /api/build-swift/changes?path=/models``: the newest changes to that screen's files
(`screen_changes`).
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import build_swift, switches

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in build_swift.PAGE:
        return refuse("That is not one of night 59's genes.", 400)
    if not await sync_to_async(build_swift.used)(me, switch, str(body.get("event") or ""),
                                           str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


@only("GET")
async def changes(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    if not await sync_to_async(switches.on)("screen_changes", getattr(me, "org_id", None) or None):
        return refuse("That is switched off.", 404)
    found = await sync_to_async(build_swift.changes)(str(request.GET.get("path") or "/"))
    return answer(found, headers={"Cache-Control": "no-store"})


__all__ = ["changes", "used"]
