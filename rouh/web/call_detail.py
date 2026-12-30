"""GET /api/chat/call?chat=&call=: everything recorded of one tool call of a chat, for its full-screen view
(`rouh/call_detail.py`, `app/steps.js`)."""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import call_detail

from .common import answer, only, refuse, who


NO_STORE = {"Cache-Control": "no-store"}


@only("GET")
async def chat_call(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    chat, call = (request.GET.get("chat") or "").strip(), (request.GET.get("call") or "").strip()
    if not chat or not call_detail.CALL_ID.match(call):
        return refuse("A chat and one of its calls are needed.", 400)
    got = await call_detail.full(me, chat, call)
    if got is None:
        return refuse("Nothing more was kept about this one.", 404)
    return answer({k: v for k, v in got.items() if k != "chat"}, headers=NO_STORE)
