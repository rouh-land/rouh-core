"""Night 75's eight genes for reading and searching the Guide, over the web (`rouh/guide_ease.py`).

``POST /api/guide-ease`` ``{switch, event, detail}``: one of them was used, as the page saw it.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import guide_ease

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in guide_ease.GENES:
        return refuse("That is not one of night 75's genes.", 400)
    if not await sync_to_async(guide_ease.used)(me, switch, str(body.get("event") or ""),
                                                 str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


__all__ = ["used"]
