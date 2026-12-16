"""Hold for help, over the web (`rouh/hold_help.py`).

``POST /api/hold-help`` ``{act, key, day}``: something held (`held`, its registry key), its Guide link
followed (`guide`), Help opened (`help_opened`), the practice button held (`practised`), a reminder
shown (`reminded`) or closed (`reminder_closed`), the hint for someone who seems lost (`lost`), or ?
pressed (`explain`), or a control with no entry of its own held (`gap`, with `gap` = {name, at, page}).
`day` is the person's own date. Answers with what the page needs to know now.

Help texts, at /anatomy/behaviour/help-texts (`helptextspage.js`): ``GET /api/hold-help/texts`` every
entry grouped, with Rouh's words and links and the owner's own, and every place of the Guide a card may link
to; ``POST`` ``{key, field, words, how}`` the owner's words for one, or ``{key, field: "guide", links, how}``
its Guide links in order (`how` `reset` puts Rouh's back); ``GET /api/hold-help/corrections`` every correction,
newest first; ``GET /api/hold-help/export`` all of it as a file (``?format=csv`` for the corrections).
All four are the Creator Rouh's owner's alone (`hold_help.may_edit`); anyone else is answered 404.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
import csv
import io
import time

from django.http import HttpRequest, HttpResponse, HttpResponseNotAllowed

from rouh import hold_help

from .comments import NO_STORE
from .common import answer, body_of, only, refuse, who


@only("POST")
async def act(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    got = await sync_to_async(hold_help.act)(me, str(body.get("act") or ""), str(body.get("key") or ""),
                                             str(body.get("day") or ""),
                                             body.get("gap") if isinstance(body.get("gap"), dict) else None)
    if got is None:
        return refuse("That is not known here, or hold for help is switched off.", 404)
    return answer(got)


async def texts(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in to Rouh first.", 401)
    if not await sync_to_async(hold_help.may_edit)(me):
        return refuse(hold_help.texts_refused(), 404)
    if request.method in ("GET", "HEAD"):
        return answer(await sync_to_async(hold_help.texts)(me), headers=NO_STORE)
    if request.method != "POST":
        return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
    body = body_of(request)
    try:
        field = str(body.get("field") or "say")
        # The Guide links come as a list of places (`hold_help.places`); the words as text.
        words = ([str(x) for x in body.get("links") or [] if isinstance(x, str)] if field == "guide"
                 else str(body.get("words") or ""))
        got = await sync_to_async(hold_help.save)(me, str(body.get("key") or ""), field, words,
                                                  "reset" if body.get("how") == "reset" else "typed")
    except hold_help.Refused as exc:
        return refuse(str(exc), 400)
    return answer(got, headers=NO_STORE)


async def corrections(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in to Rouh first.", 401)
    if not await sync_to_async(hold_help.may_edit)(me):
        return refuse(hold_help.texts_refused(), 404)
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD"])
    return answer({"corrections": await sync_to_async(hold_help.history)(me)}, headers=NO_STORE)


async def export(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in to Rouh first.", 401)
    if not await sync_to_async(hold_help.may_edit)(me):
        return refuse(hold_help.texts_refused(), 404)
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD"])
    day = time.strftime("%Y-%m-%d")
    if request.GET.get("format") == "csv":
        rows = await sync_to_async(hold_help.history)(me)
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["when", "key", "name", "area", "field", "how", "rouh_first", "rouh", "before", "after"])
        for r in rows:
            w.writerow([time.strftime("%Y-%m-%d %H:%M", time.gmtime(r["at"])), r["key"], r["name"], r["area"],
                        r["field"], r["how"], r["first"], r["rouh"], r["was"], r["now"]])
        resp = HttpResponse(out.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="help-text-corrections-{day}.csv"'
    else:
        import json

        data = await sync_to_async(hold_help.export)(me)
        resp = HttpResponse(json.dumps(data, ensure_ascii=False, indent=1), content_type="application/json; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="help-texts-{day}.json"'
    for k, v in NO_STORE.items():
        resp[k] = v
    return resp


__all__ = ["act", "corrections", "export", "texts"]
