# SPDX-License-Identifier: Apache-2.0
"""Ask Rouh's bar, inside Rouh and on the web (app/ask_box.js, `rouh/mac_ask.py`).

    POST /api/ask   {id, text, files: [{id, session_id}]} -> a new chat, being answered: {ok, chat, path}
"""
from __future__ import annotations

import asyncio

from django.http import HttpRequest

from .common import answer, body_of, only, refuse, who

NO_STORE = {"Cache-Control": "no-store"}


async def _theirs(request: HttpRequest, fn):
    from rouh import mobile

    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Your sign-in has run out: reload Rouh.", 401)
    rec = {"id": f"web-{me.user_id}", "user_id": me.user_id, "org_id": me.org_id}
    try:
        return answer(await fn(rec), headers=NO_STORE)
    except mobile.Refused as exc:
        return refuse(exc.words, exc.status, **({"code": exc.code} if exc.code else {}))


@only("POST")
async def ask(request: HttpRequest):
    from rouh import mac_ask

    body = body_of(request)
    return await _theirs(request, lambda rec: mac_ask.take(rec, body, source="web"))


__all__ = ["ask"]
