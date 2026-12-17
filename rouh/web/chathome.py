"""Chats, the home of Rouh, over the web (`rouh/chathome.py`).

``GET /api/chathome``: one page of the Chats screen, read while it is open (`app/chathome.js`): `limit`
chats from the top of the list, or from just `after` the last one the page has, each with its sub-chats,
state and jobs, and only what a row draws.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import chathome

from .common import answer, only, refuse, who

NO_STORE = {"Cache-Control": "no-store"}


@only("GET")
async def home(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in first.", 401)
    try:
        limit = int(request.GET.get("limit") or chathome.PAGE)
    except ValueError:
        limit = chathome.PAGE
    after = request.GET.get("after") or None
    return answer(await sync_to_async(chathome.read)(me, limit=limit, after=after), headers=NO_STORE)


__all__ = ["home"]
