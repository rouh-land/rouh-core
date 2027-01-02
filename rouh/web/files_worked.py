"""Night 90's twenty genes for a newcomer's first hour, over the web (`rouh/files_worked.py`).

``POST /api/work-files`` ``{switch, event, detail}``: one of them was used, as the page saw it.
``POST /api/work-files/quotes`` ``{chat, quotes}``: which quotes of an answer are in a file of the chat, and where.
``GET /api/work-files/grid?id=``: the cells of a sheet with their row numbers.
``GET /api/work-files/inside?id=``: what is in a .zip; with ``&n=``, one file of it to read.
``GET /api/work-files/inside/file?id=&n=``: that file itself.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest, HttpResponse
from django.utils.http import content_disposition_header

from rouh import files_worked

from .common import answer, body_of, only, refuse, who

NO_STORE = {"Cache-Control": "no-store"}


async def _for(request: HttpRequest, switch: str):
    """(whoever asks, or None, and why not)."""
    me = await sync_to_async(who)(request)
    if me is None:
        return None, refuse("sign in", 401)
    if not await sync_to_async(files_worked.on)(me, switch):
        return None, refuse("That is switched off.", 404)
    return me, None


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in files_worked.GENES:
        return refuse("That is not one of night 90's genes.", 400)
    if not await sync_to_async(files_worked.used)(me, switch, str(body.get("event") or ""), str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


@only("POST")
async def quotes(request: HttpRequest):
    me, no = await _for(request, "quote_open")
    if me is None:
        return no
    body = body_of(request)
    got = await sync_to_async(files_worked.quotes, thread_sensitive=False)(me, str(body.get("chat") or "")[:120], body.get("quotes"), body.get("files"))
    return answer({"found": got}, headers=NO_STORE)


@only("GET")
async def grid(request: HttpRequest):
    me, no = await _for(request, "cell_open")
    if me is None:
        return no
    got = await sync_to_async(files_worked.grid, thread_sensitive=False)(me, request.GET.get("id", "")[:80])
    return refuse("not found", 404) if got is None else answer(got, headers=NO_STORE)


def _n(request: HttpRequest) -> int:
    said = request.GET.get("n", "")
    return int(said) if said.isdigit() and len(said) < 7 else -1


@only("GET")
async def inside(request: HttpRequest):
    me, no = await _for(request, "zip_look")
    if me is None:
        return no
    ident = request.GET.get("id", "")[:80]
    if "n" in request.GET:
        got = await sync_to_async(files_worked.inside_words, thread_sensitive=False)(me, ident, _n(request))
    else:
        got = await sync_to_async(files_worked.inside, thread_sensitive=False)(me, ident)
    return refuse("not found", 404) if got is None else answer(got, headers=NO_STORE)


@only("GET")
async def inside_file(request: HttpRequest):
    me, no = await _for(request, "zip_look")
    if me is None:
        return no
    got = await sync_to_async(files_worked.inside_file, thread_sensitive=False)(me, request.GET.get("id", "")[:80], _n(request))
    if got is None:
        return refuse("not found", 404)
    name, shown, data = got
    # Only a picture is shown where it is. Anything else, a page of somebody's above all, is downloaded.
    res = HttpResponse(data, content_type=shown or "application/octet-stream")
    res["Content-Disposition"] = content_disposition_header(not shown or "download" in request.GET, name)
    res["X-Content-Type-Options"] = "nosniff"
    res["Cache-Control"] = "no-store"
    return res


__all__ = ["grid", "inside", "inside_file", "quotes", "used"]
