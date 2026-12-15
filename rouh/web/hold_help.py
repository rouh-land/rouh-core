"""Hold for help, over the web (`rouh/hold_help.py`).

``POST /api/hold-help`` ``{act, key, day}``: something held (`held`, its registry key), its Guide link
followed (`guide`), Help opened (`help_opened`), the practice button held (`practised`), a reminder
shown (`reminded`) or closed (`reminder_closed`), the hint for someone who seems lost (`lost`), or ?
pressed (`explain`). `day` is the person's own date. Answers with what the page needs to know now.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import hold_help

from .common import answer, body_of, only, refuse, who


@only("POST")
async def act(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    got = await sync_to_async(hold_help.act)(me, str(body.get("act") or ""), str(body.get("key") or ""),
                                             str(body.get("day") or ""))
    if got is None:
        return refuse("That is not known here, or hold for help is switched off.", 404)
    return answer(got)


__all__ = ["act"]
