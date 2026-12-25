"""Night 84's twenty genes for answers easier to trust and words quicker to write, over the web (`rouh/first_true.py`).

``POST /api/first-true`` ``{switch, event, detail}``: one of them was used, as the page saw it.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import first_true

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in first_true.GENES:
        return refuse("That is not one of night 84's genes.", 400)
    if not await sync_to_async(first_true.used)(me, switch, str(body.get("event") or ""),
                                                  str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


__all__ = ["used"]
