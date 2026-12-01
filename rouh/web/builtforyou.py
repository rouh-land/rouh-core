"""Evolution's Built for you, at /evolution/built and /evolution/built/YYYY-MM (`rouh/builtforyou.py`).

    GET  /api/evolution/built?month=YYYY-MM   the month: its entries newest first, its counts, what was
                                              shared of it, and whether this Rouh can share
    POST /api/evolution/built                 {"month", "edit": {"id", "words"?, "built"?}} keeps the
                                              person's own words for an entry;
                                              {"month", "share": [ids]} is their yes: exactly those go
                                              public on rouh.land, and nothing else of the month;
                                              {"month", "take_down": true} takes the month down again
"""
from __future__ import annotations

import asyncio

from django.http import HttpRequest

from .common import answer, body_of, refuse, who

NO_STORE = {"Cache-Control": "no-store"}


async def page(request: HttpRequest):
    from rouh import builtforyou

    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    try:
        if request.method == "GET":
            month = str(request.GET.get("month") or "")
            return answer(await asyncio.to_thread(builtforyou.view, me, month), headers=NO_STORE)
        if request.method != "POST":
            return refuse("GET or POST.", 405)
        b = body_of(request)
        month = str(b.get("month") or "") or await asyncio.to_thread(builtforyou.this_month, me)
        await asyncio.to_thread(builtforyou.bounds, me, month)
        if isinstance(b.get("edit"), dict):
            e = b["edit"]
            got = await asyncio.to_thread(builtforyou.edit, me, month, str(e.get("id") or ""),
                                          words=e.get("words"), built=e.get("built"))
            return answer({**got, "said": "Kept."}, headers=NO_STORE)
        if isinstance(b.get("share"), list):
            return answer(await asyncio.to_thread(builtforyou.share, me, month, b["share"]), headers=NO_STORE)
        if b.get("take_down"):
            return answer(await asyncio.to_thread(builtforyou.take_down, me, month), headers=NO_STORE)
        return refuse("Say edit, share or take_down.", 400)
    except builtforyou.Refused as exc:
        return refuse(str(exc), 400)
