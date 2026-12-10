"""Said once, over the web (`rouh/seen_once.py`).

``GET /api/seen-once``: ``{seen: [keys]}``, every notice this person has put away, on any device.
``POST /api/seen-once`` ``{keys: [...]}``: these are put away, for every device; answers the same.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import seen_once

from .common import answer, body_of, only, refuse, who


@only("GET", "POST")
async def seen(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    if request.method == "POST":
        keys = body_of(request).get("keys")
        if not isinstance(keys, list):
            return refuse("Send the keys put away, as a list.", 400)
        return answer({"seen": await sync_to_async(seen_once.keep)(me, keys[:200])})
    return answer({"seen": await sync_to_async(seen_once.seen)(me)}, headers={"Cache-Control": "no-store"})


__all__ = ["seen"]
