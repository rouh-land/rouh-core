"""Night 67's genes (three since left_chat was taken out) for somebody new, over the web (`rouh/first_snug.py`).

``POST /api/first-snug`` ``{switch, event, detail}``: one of them was used, as the page saw it.
``GET /api/first-snug/qr?path=/chat/...``: that address of this Rouh, whole, and its QR code as an SVG picture's data address (`phone_qr`).
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import first_snug

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in first_snug.GENES:
        return refuse("That is not one of night 67's genes.", 400)
    if not await sync_to_async(first_snug.used)(me, switch, str(body.get("event") or ""),
                                        str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


@only("GET")
async def qr(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    path = str(request.GET.get("path") or "/")
    # Only an address of this Rouh's own, as the desk reached it: never one somewhere else.
    if not path.startswith("/") or path.startswith("//") or "\\" in path:
        return refuse("That is not an address of this Rouh.", 400)
    svg = await sync_to_async(first_snug.qr)(me, request.build_absolute_uri(path))
    if svg is None:
        return refuse("That is switched off.", 404)
    return answer({"qr": svg, "address": request.build_absolute_uri(path)})


__all__ = ["qr", "used"]
