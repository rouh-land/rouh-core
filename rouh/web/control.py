"""The Control room's endpoint, Active and History (`rouh/controlslots.py`).

The old map of clusters (`/api/control`, and its switch for others' tasks at `/api/control/others`)
was taken out on 15 December 2026, on the owner's word: "I removed control room. We shouldn't have
that feature anymore. If anything is left, delete it." Others' tasks keep their one switch in the
task browser (`objectindex_write`, `show_others`).
"""
from __future__ import annotations

import asyncio
import logging

from django.http import HttpRequest

from .common import answer, body_of, refuse, who

log = logging.getLogger("rouh.web.control")

NO_STORE = {"Cache-Control": "no-store"}


async def control_slots(request: HttpRequest):
    """The Control room's slots (`rouh/controlslots.py`).

    GET says them, with History. POST {"do": ...} changes one thing, tells every open tab of the
    same person, and answers what it did with the slots as they are now.
    """
    from rouh import controlslots

    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if request.method == "POST":
        body = body_of(request)
        if not isinstance(body, dict):
            return refuse("Send a JSON object.", 400)
        try:
            did = await asyncio.to_thread(controlslots.act, me, body)
        except Exception:
            log.exception("the control room could not be changed")
            return answer({"ok": False, "why": "Rouh could not change the Control room just now."},
                          status=500, headers=NO_STORE)
        if did.get("ok"):
            if did.pop("runs", False):
                # Which jobs stand is on the jobs themselves, so every device hears those.
                from rouh.runtime import Hub, task_list

                await Hub.broadcast({"type": "tasks", "tasks": await task_list()})
            else:
                await controlslots.broadcast(me)
        said = await asyncio.to_thread(controlslots.state, me)
        return answer({**did, **said}, status=200 if did.get("ok") else 400, headers=NO_STORE)
    if request.method not in ("GET", "HEAD"):
        return refuse("GET or POST.", 405)
    said = await asyncio.to_thread(controlslots.state, me)
    return answer({"ok": True, **said}, headers=NO_STORE)
