"""Night 82's twenty genes for reading, copying and writing in a chat, over the web (`rouh/first_smooth.py`).

``POST /api/first-smooth`` ``{switch, event, detail}``: one of them was used, as the page saw it.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import first_smooth

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in first_smooth.GENES:
        return refuse("That is not one of night 82's genes.", 400)
    if not await sync_to_async(first_smooth.used)(me, switch, str(body.get("event") or ""),
                                                  str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


__all__ = ["used"]
