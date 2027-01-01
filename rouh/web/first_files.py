"""Night 89's twenty genes for a newcomer's first hour, over the web (`rouh/first_files.py`).

``POST /api/first-files`` ``{switch, event, detail}``: one of them was used, as the page saw it.
``GET /api/first-files/facts?id=``: what the chip of a file just given says, each ``{line, bad}``.
``GET /api/first-files/words?id=``: the words of a file, to read in the page.
``GET /api/first-files/given?q=``: the person's own files by a part of their name, newest first.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import first_files

from .common import answer, body_of, only, refuse, who

NO_STORE = {"Cache-Control": "no-store"}


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in first_files.GENES:
        return refuse("That is not one of night 89's genes.", 400)
    if not await sync_to_async(first_files.used)(me, switch, str(body.get("event") or ""), str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


@only("GET")
async def facts(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    got = await sync_to_async(first_files.facts, thread_sensitive=False)(me, request.GET.get("id", "")[:80])
    return refuse("not found", 404) if got is None else answer({"lines": got}, headers=NO_STORE)


@only("GET")
async def words(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    got = await sync_to_async(first_files.words, thread_sensitive=False)(me, request.GET.get("id", "")[:80])
    return refuse("not found", 404) if got is None else answer(got, headers=NO_STORE)


@only("GET")
async def given(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    if not await sync_to_async(first_files.on)(me, "file_again"):
        return refuse("That is switched off.", 404)
    got = await sync_to_async(first_files.given, thread_sensitive=False)(me, request.GET.get("q", ""))
    return answer({"files": got}, headers=NO_STORE)


__all__ = ["facts", "given", "used", "words"]
