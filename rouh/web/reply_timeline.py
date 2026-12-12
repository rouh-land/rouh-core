"""GET and POST /api/settings/reply-timeline: the person's own switch for the timing and memory
line at the top of each reply (`rouh/reply_timeline.py`, drawn by `app/turnline.js`).

    GET                  {"on": bool}
    POST {"on": bool}    what is kept now
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import reply_timeline

from .common import answer, body_of, only, refuse, who


@only("GET", "POST")
async def settings_reply_timeline(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    if request.method == "GET":
        return answer({"on": await sync_to_async(reply_timeline.get)(me)})
    sent = body_of(request)
    if not isinstance(sent.get("on"), bool):
        return refuse("The switch is true or false.", 400)
    kept = await sync_to_async(reply_timeline.put)(me, sent["on"])
    return answer({"ok": True, "on": kept})
