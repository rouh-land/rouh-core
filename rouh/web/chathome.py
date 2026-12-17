"""Chats, the home of Rouh, over the web (`rouh/chathome.py`).

``GET /api/chathome``: every chat, its sub-chats, each one's last line, state and jobs, and what waits on
the person, read by the Chats screen while it is open (`app/chathome.js`).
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
    return answer(await sync_to_async(chathome.read)(me), headers=NO_STORE)


__all__ = ["home"]
