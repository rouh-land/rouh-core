"""Night 73's eight genes that make Rouh lighter to use, over the web (`rouh/first_light.py`).

``POST /api/first-light`` ``{switch, event, detail}``: one of them was used, as the page saw it.
``GET /api/first-light/jobs``: the Schedule's line on how Rouh's own jobs went (`jobs_how`).
``GET /app.webmanifest``: the installed app's manifest, with the Share sheet's entry and the icon's
shortcuts where their switches are on (`share_into`, `icon_shortcuts`).
``GET /share-in``: where the phone's Share sheet sends what was shared (`share_into`).
"""
from __future__ import annotations

import json

from asgiref.sync import sync_to_async
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.views.decorators.csrf import csrf_exempt

from rouh import first_files, first_light

from .common import answer, body_of, log, only, refuse, who

NO_STORE = {"Cache-Control": "no-store"}


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in first_light.GENES:
        return refuse("That is not one of night 73's genes.", 400)
    if not await sync_to_async(first_light.used)(me, switch, str(body.get("event") or ""),
                                                 str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


@only("GET")
async def jobs(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    try:
        line = await sync_to_async(first_light.jobs_line)(me)
    except Exception:  # noqa: BLE001 - the Schedule draws without its line rather than failing
        log.warning("first_light: the jobs line could not be read", exc_info=True)
        line = None
    return answer({"line": line}, headers=NO_STORE)


@only("GET")
async def manifest(request: HttpRequest):
    me = await sync_to_async(who)(request)
    got = await sync_to_async(first_light.manifest)(me)
    return HttpResponse(json.dumps(got, ensure_ascii=False, indent=1),
                        content_type="application/manifest+json", headers=NO_STORE)


@csrf_exempt
@only("GET", "POST")
async def share_in(request: HttpRequest):
    """Where another app sends what it shares, and a browser a pressed email address (`mail_links`). Nothing is
    kept or done here: the words go to the message box. Files come as a form, which the page's own worker takes
    before it gets here (`rouh/static/sw.js`, share_files); one that gets here all the same brings its words only."""
    me = await sync_to_async(who)(request)
    q = request.GET if request.method == "GET" else await sync_to_async(lambda: request.POST)()
    if q.get("mail"):
        return HttpResponseRedirect(await sync_to_async(first_files.mail_address)(me, q.get("mail", "")))
    where = await sync_to_async(first_light.share_address)(me, q.get("title", ""), q.get("text", ""),
                                                            q.get("url", ""))
    got = HttpResponseRedirect(where)
    got.status_code = 303
    return got


__all__ = ["jobs", "manifest", "share_in", "used"]
