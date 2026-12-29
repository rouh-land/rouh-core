"""Night 87's twenty genes for a newcomer's first hour, over the web (`rouh/first_apt.py`).

``POST /api/first-apt`` ``{switch, event, detail}``: one of them was used, as the page saw it.
``GET /api/first-apt/phone``: the address of this Rouh's own Telegram page as a QR code (`phone_here`).
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import first_apt

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in first_apt.GENES:
        return refuse("That is not one of night 87's genes.", 400)
    if not await sync_to_async(first_apt.used)(me, switch, str(body.get("event") or ""),
                                                 str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


@only("GET")
async def phone(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    if not await sync_to_async(first_apt.on)(me, "phone_here"):
        return refuse("That is switched off.", 404)
    from .codex_signin import qr_svg

    address = request.build_absolute_uri(first_apt.PHONE_PATH)
    return answer({"qr": qr_svg(address), "address": address})


__all__ = ["phone", "used"]
