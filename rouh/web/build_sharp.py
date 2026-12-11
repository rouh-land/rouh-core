"""Night 69's four genes for building Rouh faster, over the web (`rouh/build_sharp.py`).

``POST /api/build-sharp`` ``{switch, event, detail}``: one of them was used, as the page saw it.
``GET /api/build-sharp/problems?path=``: the testers' open problems on that screen, for a run's brief.
``GET /api/build-sharp/changes``: the latest changes of Rouh's code, for ^ in Start a run.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import build_sharp

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in build_sharp.GENES:
        return refuse("That is not one of night 69's genes.", 400)
    if not await sync_to_async(build_sharp.used)(me, switch, str(body.get("event") or ""),
                                         str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


async def problems(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    got = await sync_to_async(build_sharp.problems)(me, str(request.GET.get("path") or "/"))
    if got is None:
        return refuse("That is switched off.", 404)
    return answer({"problems": got})


async def changes(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    got = await sync_to_async(build_sharp.changes)(me)
    if got is None:
        return refuse("That is switched off.", 404)
    return answer({"changes": got})


__all__ = ["changes", "problems", "used"]
