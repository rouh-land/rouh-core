"""Sign in with Shop's routes (`rouh/shop_mcp.py`): the way to Shop's sign-in and back, through Rouh's relay.

    GET  /auth/shop/start?chat=  off to Shop's own sign-in, started through the relay on rouh.land, with PKCE
    GET  /auth/shop/callback     back from it, sent on by the relay: the code changed for tokens, kept sealed
    POST /api/shop/disconnect    forget this person's Shop sign-in, and ask Shop to revoke it

Each is the signed-in person's own Shop account, by their organisation and them. The state and the PKCE
verifier are kept in the browser's own session, so a sign-in finishes only in the browser that started it,
by the person who started it, once, within `shop_mcp.STATE_LIFE`. The relay never sees the verifier until
the code is changed, and never keeps a token.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
import urllib.parse

from django.http import HttpRequest, HttpResponseRedirect

from .clock import _signed_in
from .common import answer, only, public_base, refuse
from .google import Meter

log = logging.getLogger("rouh.web.shop")
NO_STORE = {"Cache-Control": "no-store"}
SESSION_KEY = "shop_signin"
signins = Meter()
TOO_MANY = "That is too many attempts. Wait a minute."
_CHAT = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")


async def _me(request):
    return await asyncio.to_thread(_signed_in, request)


def _home(chat: str = "") -> str:
    return "/" + ("?" + urllib.parse.urlencode({"chat": chat}) if chat and _CHAT.match(chat) else "")


async def _say(me, title: str, body: str = "", *, bad: bool = False) -> None:
    from rouh import notices

    try:
        await notices.notify(title=title, body=body, kind="shop", who=me,
                             key=f"shop-signin-{me.user_id}-{int(time.time())}")
    except Exception:  # noqa: BLE001 - the page still goes back
        log.exception("shop: the sign-in's notice could not be posted")


def _tell_chat(chat: str, said: str, note: str) -> None:
    """Rouh's line in the chat the sign-in was started from, so the conversation says it and the model
    knows it on the next turn: a note from Rouh's software, answered by Rouh's words (as `firstrun._greet`)."""
    from rouh import runtime, turnmarks

    if not (chat and _CHAT.match(chat)):
        return
    try:
        memory = runtime.memory
        asked = memory.add_message(chat, "user", f"{turnmarks.NOTE} {note}]", note=True)
        memory.add_message(chat, "assistant", [{"type": "text", "text": said}], root=asked)
    except Exception:  # noqa: BLE001 - the notice still says it
        log.exception("shop: the sign-in could not be said in the chat")


@only("GET")
async def start(request: HttpRequest):
    """Off to Shop's own sign-in page, started through Rouh's relay, with a state and a PKCE verifier."""
    from rouh import shop_mcp

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    chat = str(request.GET.get("chat") or "")[:120]
    if signins.too_many("start:" + str(me.user_id)):
        await _say(me, "Sign in with Shop: " + TOO_MANY, bad=True)
        return HttpResponseRedirect(_home(chat), status=303)
    state, verifier = shop_mcp.new_state(), shop_mcp.new_verifier()
    try:
        url = await asyncio.to_thread(shop_mcp.start, me, public_base(request), state, verifier)
    except shop_mcp.ShopError as exc:
        await _say(me, "Sign in with Shop is not available", exc.said, bad=True)
        return HttpResponseRedirect(_home(chat), status=303)
    await request.session.aset(SESSION_KEY, {"state": state, "verifier": verifier, "user_id": str(me.user_id),
                                             "org_id": str(me.org_id), "chat": chat, "at": time.time()})
    return HttpResponseRedirect(url, status=303)


@only("GET")
async def callback(request: HttpRequest):
    """Back from Shop through the relay: the state checked and spent, the code changed for tokens."""
    from rouh import shop_mcp

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    issued = await request.session.apop(SESSION_KEY, None) or {}
    chat = str(issued.get("chat") or "")
    home = HttpResponseRedirect(_home(chat), status=303)
    if signins.too_many("callback:" + str(me.user_id)):
        await _say(me, "Sign in with Shop: " + TOO_MANY, bad=True)
        return home
    state = request.GET.get("state") or ""
    if not state or state != issued.get("state") or time.time() - float(issued.get("at") or 0) > shop_mcp.STATE_LIFE:
        await _say(me, "Shop sign-in not used", "It was not started in this browser, or took too long. "
                   "Press Sign in with Shop again.", bad=True)
        return home
    if issued.get("user_id") != str(me.user_id) or issued.get("org_id") != str(me.org_id):
        await _say(me, "Shop sign-in refused", "It was started by somebody else.", bad=True)
        return home
    refused = request.GET.get("error") or ""
    if refused:
        await _say(me, "Not signed in with Shop", "You did not give Rouh permission, so nothing changed."
                   if refused == "access_denied" else "Shop refused the sign-in, so nothing changed.", bad=True)
        return home
    code = request.GET.get("code") or ""
    if not code:
        await _say(me, "Not signed in with Shop", "Shop came back without a sign-in code. Press Sign in with "
                   "Shop again.", bad=True)
        return home
    try:
        conn = await asyncio.to_thread(shop_mcp.finish, me, code, issued.get("verifier") or "")
    except shop_mcp.ShopError as exc:
        await _say(me, "Not signed in with Shop", exc.said, bad=True)
        return home
    except Exception:  # noqa: BLE001
        log.exception("shop: finishing the sign-in failed")
        await _say(me, "Not signed in with Shop", "The sign-in did not finish. Press Sign in with Shop again.",
                   bad=True)
        return home
    who = conn.account_email or conn.account_name
    await asyncio.to_thread(
        _tell_chat, chat,
        "You are signed in with Shop" + (f" as {who}" if who else "") + ". Now I can make the Shopify "
        "checkout here and show you its exact total, delivery and the shop's terms. Nothing is paid until you "
        "say yes to that exact total. Shall I go on with it?",
        "The person just signed in with their Shop account through the Sign in with Shop button" + (
            f" ({who})" if who else "") + ". shop_catalog checkout now makes checkouts with it. Your words to "
        "them are below.")
    await _say(me, "Signed in with Shop" + (f" as {who}" if who else ""),
               "Rouh can now make Shopify checkouts with your Shop account and pay with Shop Pay, each only "
               "after you approve its exact total. Tell Rouh in the chat to go on with the purchase.")
    return home


@only("POST")
async def disconnect(request: HttpRequest):
    from rouh import shop_mcp

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if signins.too_many("disconnect:" + str(me.user_id)):
        return refuse(TOO_MANY, 429)
    await asyncio.to_thread(shop_mcp.disconnect, me)
    return answer({"ok": True, "said": "Rouh has forgotten your Shop sign-in."}, headers=NO_STORE)
