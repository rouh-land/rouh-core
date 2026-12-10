"""Night 68's three genes for somebody new, over the web (`rouh/first_cosy.py`).

``POST /api/first-cosy`` ``{switch, event, detail}``: one of them was used, as the page saw it.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import first_cosy

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in first_cosy.GENES:
        return refuse("That is not one of night 68's genes.", 400)
    if not await sync_to_async(first_cosy.used)(me, switch, str(body.get("event") or ""),
                                        str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


__all__ = ["used"]
