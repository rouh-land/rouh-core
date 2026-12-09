"""Night 67's four genes for building Rouh faster, over the web (`rouh/build_neat.py`).

``POST /api/build-neat`` ``{switch, event, detail}``: one of them was used, as the page saw it.
``GET /api/build-neat/files``: the files of Rouh's code, for @ in Start a run's brief (`at_files`).
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import build_neat

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in build_neat.GENES:
        return refuse("That is not one of night 67's genes.", 400)
    if not await sync_to_async(build_neat.used)(me, switch, str(body.get("event") or ""),
                                        str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


@only("GET")
async def files(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    got = await sync_to_async(build_neat.files)(me)
    if got is None:
        return refuse("That is switched off.", 404)
    return answer({"files": got})


__all__ = ["files", "used"]
