"""Night 80's twenty genes for settling in during the first hours, over the web (`rouh/first_settled.py`).

``POST /api/first-settled`` ``{switch, event, detail}``: one of them was used, as the page saw it.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import first_settled

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in first_settled.GENES:
        return refuse("That is not one of night 80's genes.", 400)
    if not await sync_to_async(first_settled.used)(me, switch, str(body.get("event") or ""),
                                                   str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


# --- piece C: you ask for it ---


@only("GET")
async def page_words(request: HttpRequest):
    """``GET /api/first-settled/page-words?doc=<page>``: the words of a page of the workspace, as plain lines,
    for the Share menu's Copy the page's words (page_words). ``doc`` is the page as Ask AI names it, found
    the way Ask AI finds it (`askai.resolve`), so only a page a signed-in reader could open is read."""
    import asyncio

    from rouh import askai
    from rouh.config import config

    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in to Rouh first.", 401)
    if not await sync_to_async(first_settled.on)(me, "page_words"):
        return refuse("That is switched off.", 404)
    doc = str(request.GET.get("doc") or "")
    try:
        page = await asyncio.to_thread(askai.resolve, config.assistant_repo, doc)
    except askai.Unavailable as exc:
        return refuse(str(exc), 404)
    words, lines = await asyncio.to_thread(first_settled.page_words, page)
    return answer({"words": words, "lines": lines})

# --- end piece C ---


__all__ = ["page_words", "used"]
