"""The Notifications page, at /notifications: every notification ever kept, to find, read,
follow and clear (`rouh/notices.py`, `noticespage.js`).

    GET  /api/notifications          one page of the view the query asks for, with every
                                     filter's choices and counts: ?q= words to find, &kind= kinds
                                     (comma separated), &show= unread | read | cleared (else every
                                     one not cleared), &when= today | week | month | older |
                                     custom (&since=, &until=, seconds), &today= the start of the
                                     person's day, seconds, &to= places it leads (comma separated),
                                     &task= a task's folder, &sub= groups of Jobs (comma separated:
                                     failed, waiting, live, tasks, research, auto, other),
                                     &sort= newest | oldest | kind | unread, &offset=, &limit= (at
                                     most 200 cards). Every notification about one job, or one
                                     task, is one card (`stack`: how many, their ids, the rest).
    POST /api/notifications/act      {act: read | unread | clear | restore | seen | later, ids?: [...],
                                     match?: {the same criteria as the query}}: on the ones picked,
                                     or on every one a view shows; answers what each changed one
                                     was before, `changed`, for Undo
    POST /api/notifications/undo     {changed: [[id, state], ...]}: puts them back
    GET  /api/notifications/one      ?id=: one notification whole, for a push's tap that opens it
                                     on the page when the view does not list it
    GET  /notifications/go/<id>      where a tap on a push leads: marks it read and goes there, to the
                                     chat or task it came from (`notice_push.tap_path`), or, for one
                                     Rouh sent itself, to its place, in Rouh or on another site
                                     (`notice_push.open_path`)

Only the signed-in person's own, always asked for by their organisation and account together
(`who`), and every open tab of theirs is told the list moved (`notices.tell`), so the bell and
the drop-in stack follow a press made here.
"""
from __future__ import annotations

import asyncio
import json
from html import escape

from django.http import HttpRequest, HttpResponse, HttpResponseRedirect

from .common import answer, body_of, only, refuse, who

NO_STORE = {"Cache-Control": "no-store"}


async def _me(request):
    return await asyncio.to_thread(who, request)


@only("GET")
async def listing(request: HttpRequest):
    from rouh import notices

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    asked = {k: request.GET.get(k, "") for k in (
        "q", "kind", "sub", "show", "when", "since", "until", "today", "to", "task", "sort",
        "offset", "limit")}
    got = await asyncio.to_thread(notices.browse, me, asked)
    return answer(got, headers=NO_STORE)


@only("GET")
async def one(request: HttpRequest):
    from rouh import notices

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    got = await asyncio.to_thread(notices.one, me, request.GET.get("id", ""))
    if got is None:
        return refuse("There is no such notification.", 404)
    return answer({"item": got}, headers=NO_STORE)


#: What the phone's app shows for the moment it hands another site to the phone's own browser. The app
#: cancels the load of any page that is not Rouh's, so without this the person would come back to
#: whatever was there before, or to nothing: this leaves them on the notification instead.
_OUTSIDE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark"><title>Opening %(host)s</title>
<style>:root{--bg:#fff;--ink:#1b1b1d;--link:#0a58ca}
@media (prefers-color-scheme:dark){:root{--bg:#141416;--ink:#f2f2f3;--link:#8ab4ff}}
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
background:var(--bg);color:var(--ink);font:17px/1.5 -apple-system,system-ui,sans-serif}
a{color:var(--link);padding:12px 20px;min-height:44px;box-sizing:border-box;overflow-wrap:anywhere;text-align:center}
</style></head><body><a href="%(href)s">Opening %(host)s</a>
<script>location.href=%(js)s;setTimeout(function(){location.replace(%(back)s)},1500)</script></body></html>"""


@only("GET")
async def go(request: HttpRequest, ident: int):
    from urllib.parse import urlsplit

    from rouh import mobile, notices
    from .mobile import SESSION_KEY

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    got = await asyncio.to_thread(notices.one, me, ident)
    if got is None:
        return HttpResponseRedirect("/notifications", status=303)
    back = f"/notifications?open={int(ident)}"
    if await asyncio.to_thread(notices.act, me, [int(ident)], "read"):
        await notices.tell(me)
    came = got.get("from") or {}
    link = str(got.get("link") or "") if got["pushed"] else came["href"] if came.get("tap") else ""
    if link.startswith("/"):
        return HttpResponseRedirect(mobile.safe_path(link), status=303)
    host = urlsplit(link).hostname if link.startswith(("https://", "http://")) else ""
    if not host:
        return HttpResponseRedirect(back, status=303)
    if not await asyncio.to_thread(request.session.get, SESSION_KEY):
        return HttpResponseRedirect(link, status=303)

    def js(text: str) -> str:
        return json.dumps(text).replace("<", "\\u003c")
    return HttpResponse(_OUTSIDE % {"host": escape(host), "href": escape(link), "js": js(link),
                                    "back": js(back)}, headers=NO_STORE)


@only("POST")
async def act(request: HttpRequest):
    from rouh import notices

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)
    what = str(body.get("act") or "")
    if what not in (*notices.BULK, "seen", "later"):
        return refuse("That is not something a notification can have done to it.", 400)
    match = body.get("match")
    ids = body.get("ids")
    if match is not None and not isinstance(match, dict):
        return refuse("Which notifications was not said.", 400)
    if match is None and not isinstance(ids, list):
        return refuse("Which notifications was not said.", 400)
    got = await asyncio.to_thread(lambda: notices.bulk(me, what, ids=ids, match=match))
    if got["count"] and what != "seen":  # "later" moves the stack on every tab
        await notices.tell(me)
    return answer({"ok": True, **got}, headers=NO_STORE)


@only("POST")
async def undo(request: HttpRequest):
    from rouh import notices

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    changed = body_of(request).get("changed")
    if not isinstance(changed, list):
        return refuse("Nothing to put back was said.", 400)
    n = await asyncio.to_thread(notices.undo, me, changed)
    if n:
        await notices.tell(me)
    return answer({"ok": True, "count": n}, headers=NO_STORE)
