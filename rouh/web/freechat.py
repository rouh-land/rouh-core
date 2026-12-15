"""Free Chat over HTTP (`rouh/freechat.py`).

    GET  /free                     the newest free chat, opened at its own address (a new one when
                                   there is none); while Free Chat is switched off, a page saying so
    GET  /api/freechat             {enabled, chats}: this person's free chats, newest first
    POST /api/freechat             {"start": true}: a new free chat, as {"chat": id}
    GET  /api/freechat/<chat>      one free chat's options, session and the choices there are
    GET  /api/freechat/account     this person's own Claude subscription: connected, plan, and what
                                   Claude Code's sign-in printed while one is open
    POST /api/freechat/account     {"do": "start" | "send" | "cancel" | "logout", "line"}: Claude Code's
                                   own sign-in in this person's own folder; "line" is typed at its prompt,
                                   passed on and never kept or logged
    POST /api/freechat/<chat>      options changed ({model, effort, where, may, context, browser,
                                   extra}), {"fresh": true} to start the session again, or
                                   {"reset": true} for the defaults; answers as GET does

Every row is asked for with the person's organisation and account (`who`), so another person's free
chat is "not found".
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest, HttpResponseRedirect
from django.shortcuts import render

from rouh import freechat

from .common import answer, body_of, only, refuse, who


def _off():
    return refuse("Free Chat is switched off in this Rouh.", 404)


def _here(me) -> bool:
    """Free Chat is on in this installation and, as a gene on trial, on for this organisation
    (`genes.here`; 185-07, item 5: until 15 December 2026 it was only left out of the menu)."""
    from rouh import genes

    return freechat.enabled() and genes.here("free-chat", getattr(me, "org_id", None) or None)


@only("GET")
async def page(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return HttpResponseRedirect("/login?next=/free")
    if not await sync_to_async(_here)(me):
        return render(request, "rouh/free_off.html", status=404)
    chat = await sync_to_async(freechat.latest)(me.org_id, me.user_id)
    if not chat:
        chat = await sync_to_async(freechat.start)(me.org_id, me.user_id)
    return HttpResponseRedirect(f"/chat/{chat}")


@only("GET", "POST")
async def chats(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    if not await sync_to_async(_here)(me):
        return _off()
    if request.method == "POST":
        if not body_of(request).get("start"):
            return refuse("Say start.", 400)
        chat = await sync_to_async(freechat.start)(me.org_id, me.user_id)
        from rouh import runtime

        await runtime.announce_chats()
        return answer({"chat": chat})
    got = await sync_to_async(freechat.listing)(me.org_id, me.user_id)
    return answer({"enabled": True, "chats": got})


@only("GET", "POST")
async def account(request: HttpRequest):
    """The person's own Claude subscription (`freechat.account`). Who it is for is the signed-in person,
    never anything the page sends."""
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    if not await sync_to_async(_here)(me):
        return _off()
    if request.method == "GET":
        return answer(await freechat.account(me.user_id, "status"))
    sent = body_of(request)
    do = str(sent.get("do") or "")
    if do not in ("start", "send", "cancel", "logout"):
        return refuse("Say start, send, cancel or logout.", 400)
    line = sent.get("line") if isinstance(sent.get("line"), str) else ""
    return answer(await freechat.account(me.user_id, do, line))


@only("GET", "POST")
async def one(request: HttpRequest, chat: str):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    if not await sync_to_async(_here)(me):
        # Asked of every chat the page opens: where Free Chat is not on, no chat is a free chat.
        return answer({"chat": chat, "free": False}) if request.method == "GET" else _off()
    if request.method == "POST":
        got = await sync_to_async(freechat.change)(me.org_id, me.user_id, chat, body_of(request))
    else:
        got = await sync_to_async(freechat.view)(me.org_id, me.user_id, chat)
    if got is None:
        if request.method == "GET":
            # Asked of every chat the page opens (app/freechat.js): "not a free chat" is an answer, not an error.
            return answer({"chat": chat, "free": False})
        return refuse("That is not one of your free chats.", 404)
    return answer({**got, "free": True})
