"""Settings, Chief of Staff, over the web (`rouh/chief_of_staff.py`).

``GET /api/settings/chief-of-staff``: the two choices, what the owner did with the drafts, and the notes on their
taste, newest first; ``?before=<id>`` gives only the notes older than that one.
``POST`` ``{"on": bool}``, ``{"limit": 0..3}`` or ``{"note": id, "wrong": bool}``, one at a time: answers the page.
The owner's alone: the chats a draft is made in are theirs.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import chief_of_staff as chief

from .comments import NO_STORE
from .common import answer, body_of, only, refuse, who


@only("GET", "POST")
async def page(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in to Rouh first.", 401)
    if not await sync_to_async(chief.is_owner)(me):
        return refuse("Only this Rouh's owner has drafts here.", 403)
    if request.method == "POST":
        body = body_of(request)
        note, on, limit = body.get("note"), body.get("on"), body.get("limit")
        if note is not None:
            if not isinstance(note, int) or not isinstance(body.get("wrong"), bool):
                return refuse("Say which note, and whether it is wrong.", 400)
            if not await sync_to_async(chief.wrong)(me, note, body["wrong"]):
                return refuse("That note is not here any more.", 404)
        elif isinstance(on, bool) or (isinstance(limit, int) and not isinstance(limit, bool)
                                      and 0 <= limit <= chief.LIMIT_MOST):
            await sync_to_async(chief.put)(me, on, limit)
            if on is False:
                from rouh.chief_drafter import Desk

                await Desk.switched_off(me)
        else:
            return refuse("Nothing to change was sent.", 400)
    from rouh import claude_plan

    await claude_plan.know()
    try:
        before = max(0, int(request.GET.get("before") or 0))
    except ValueError:
        return refuse("before is a note's number.", 400)
    if before:
        return answer(await sync_to_async(chief.taste)(me, before), headers=NO_STORE)
    return answer(await sync_to_async(chief.page)(me), headers=NO_STORE)


__all__ = ["page"]
