"""Settings, Connections, Phone, at /anatomy/connections/phone, and the relay's two open addresses
(`rouh/relay.py`).

    GET  /api/settings/phone            the address, the real state, the certificate, this month's
                                        traffic beside the fair limit when the relay says it
    POST /api/settings/phone/on         "Reach me from my phone": frpc starts, the address opens
    POST /api/settings/phone/off        the address closes; it stays this Rouh's
    POST /api/settings/phone/claim      ask the relay for the address again (when the claim at
                                        birth did not get through)
    POST /api/settings/phone/signin     a one-time sign-in link for the phone, with its QR code
    GET  /api/settings/phone/name?name= whether that name is free on rouh.is, as rouh.land says
    GET  /api/settings/phone/names      the names the owner's other Rouhs have, which setup offers to move here
    POST /api/settings/phone/name       {"name"}: Change, the address moves to that name (and back
                                        to the old one if the new one never comes up);
                                        {"do": "seen"}: the result of a change is closed

    GET  /.well-known/acme-challenge/<token>   Let's Encrypt's HTTP-01 check, open to everybody
    GET  /phone/in?code=...&next=...           the QR code's link, or a hop's way back: signs in, once
    GET  /phone/hop?back=&next=&i=             a link opened on another of this Rouh's addresses: a
                                               browser signed in here goes back there with a code

Only an administrator turns the address on or off or makes a sign-in link; everybody signed in
reads the state.
"""
from __future__ import annotations

import asyncio
import logging
from urllib.parse import urlencode

from django.contrib.auth import alogin
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render

from .clock import _signed_in
from .common import answer, body_of, client_ip, only, refuse

log = logging.getLogger("rouh.web.relay")
NO_STORE = {"Cache-Control": "no-store"}


async def _me(request):
    return await asyncio.to_thread(_signed_in, request)


@only("GET")
async def page(request: HttpRequest) -> HttpResponse:
    from rouh import relay

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    got = await asyncio.to_thread(relay.status)
    got["admin"] = bool(getattr(me, "is_admin", False))
    return answer(got, headers=NO_STORE)


async def _admin_do(request, work):
    from rouh import relay

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if not getattr(me, "is_admin", False):
        return refuse("Only an administrator of this Rouh does that.", 403)
    try:
        got = await work(me)
    except relay.Refused as exc:
        return refuse(str(exc), 400, **(await asyncio.to_thread(relay.status)), admin=True)
    # The page draws what comes back, and only an administrator got here: without this its
    # buttons went until the next look.
    if isinstance(got, dict) and "state" in got:
        got["admin"] = True
    return answer(got, headers=NO_STORE)


@only("POST")
async def turn_on(request: HttpRequest) -> HttpResponse:
    from rouh import relay

    return await _admin_do(request, lambda me: relay.turn_on())


@only("POST")
async def turn_off(request: HttpRequest) -> HttpResponse:
    from rouh import relay

    # Who and from where, kept and told (`relay.turn_off`): the address is never switched off silently.
    async def work(me):
        by = str(getattr(me, "name", "") or getattr(me, "email", "") or "")
        where = ("through the address itself" if await asyncio.to_thread(relay.through, request)
                 else f"from {client_ip(request) or 'this computer'}")
        return await relay.turn_off(by=by, where=where)
    return await _admin_do(request, work)


@only("POST")
async def claim(request: HttpRequest) -> HttpResponse:
    from rouh import relay

    async def work(me):
        # A Rouh born before its first run asked, already linked to its owner's rouh.land account:
        # that link is the choice of Connected, so its address is asked for now.
        if await asyncio.to_thread(relay.chose_connected) is None and await asyncio.to_thread(relay.in_account):
            await asyncio.to_thread(lambda: relay.linked_later(claim=False))
        await asyncio.to_thread(relay.claim)
        return await asyncio.to_thread(relay.status)

    return await _admin_do(request, work)



@only("POST")
async def signin(request: HttpRequest) -> HttpResponse:
    from rouh import relay
    from rouh.models import User

    body = body_of(request)

    async def work(me):
        user = await asyncio.to_thread(User.objects.get, pk=me.user_id)
        # "open": this browser itself, moving to the address after a change (`phonepage.js`); its own
        # code, so the phone's QR code stays good.
        purpose = "open" if body.get("purpose") == "open" else "phone"
        return await asyncio.to_thread(relay.signin_link, user, purpose)

    return await _admin_do(request, work)


@only("GET")
async def names(request: HttpRequest) -> HttpResponse:
    """The names the owner's other Rouhs have, for the address step of setup (`relay.names_elsewhere`)."""
    from rouh import relay

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if not getattr(me, "is_admin", False):
        return refuse("Only an administrator of this Rouh does that.", 403)
    return answer({"names": await asyncio.to_thread(relay.names_elsewhere)}, headers=NO_STORE)


@only("GET", "POST")
async def name(request: HttpRequest) -> HttpResponse:
    """Change, on Your Rouh's URL card: GET looks a name up, POST changes to it."""
    from rouh import relay

    if request.method == "GET":
        me = await _me(request)
        if me is None:
            return refuse("Sign in first.", 401)
        if not getattr(me, "is_admin", False):
            return refuse("Only an administrator of this Rouh does that.", 403)
        if await asyncio.to_thread(relay.chose_connected) is not True:
            return refuse("Only a Connected Rouh has an address to change.", 409)
        try:
            got = await asyncio.to_thread(relay.name_free, request.GET.get("name", ""))
        except relay.Refused as exc:
            return refuse(str(exc), 502)
        return answer(got, headers=NO_STORE)
    body = body_of(request)

    async def work(me):
        if body.get("do") == "seen":
            await asyncio.to_thread(relay.rename_seen)
        else:
            from rouh import clock

            held = await asyncio.to_thread(relay.read)
            if held.get("chosen") and body.get("confirm") is not True:
                # Every link sent on the chosen name stops at once: said, and ticked, first (Petar,
                # 7 December 2026: "they should be warned that all their shares will be void").
                raise relay.Refused(f"Every link you have sent on {held['chosen']} stops working at once. "
                                    "Confirm that first.")
            await asyncio.to_thread(relay.change_name, str(body.get("name") or ""), None, clock.zone_of(me))
            asked = (request.get_host() or "").split(":")[0].lower()
            if held.get("chosen") and asked == str(held["chosen"]).lower():
                # This page is on the name just given up, which stops at once: the person goes on, signed
                # in, at the born address (backup access) while the new one comes up.
                from rouh.models import User

                user = await asyncio.to_thread(User.objects.get, pk=me.user_id)
                born = await asyncio.to_thread(relay.address)
                link = await asyncio.to_thread(relay.signin_link, user, "open", born)
                got = await asyncio.to_thread(relay.status)
                got["go"] = link["link"] + "&" + urlencode({"next": "/anatomy/your-rouh"})
                return got
        return await asyncio.to_thread(relay.status)

    return await _admin_do(request, work)


@only("GET")
async def challenge(request: HttpRequest, token: str) -> HttpResponse:
    from rouh import relay

    said = relay.challenge_answer(token)
    if not said:
        raise Http404
    return HttpResponse(said, content_type="text/plain", headers=NO_STORE)


@only("GET")
async def phone_in(request: HttpRequest) -> HttpResponse:
    """The QR code's link. The code is taken out of the address at once, whatever it is."""
    from rouh import relay
    from rouh.models import User

    code = request.GET.get("code", "")
    uid = relay.take_signin(code) if code else ""
    if not uid:
        if code:
            log.warning("phone sign-in: a used, wrong or old code from %s", client_ip(request))
        response = render(request, "rouh/phone_in.html", {}, status=403 if code else 200)
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "same-origin"
        return response
    user = await asyncio.to_thread(lambda: User.objects.filter(pk=uid, is_active=True).first())
    if user is None:
        return HttpResponseRedirect("/login", status=303)
    await alogin(request, user, backend="rouh.accounts.CaseInsensitiveBackend")
    log.info("phone sign-in: %s signed in on a phone from %s", user.username, client_ip(request))
    from .gate import next_page

    response = HttpResponseRedirect(next_page(request.GET.get("next")), status=303)
    response["Cache-Control"] = "no-store"
    return response


def _signed_in_here(request, user) -> bool:
    """One of this Rouh's own people, signed in here: never a guest, and never a phone that was removed."""
    if not getattr(user, "is_authenticated", False) or getattr(user, "is_guest", False) \
            or not getattr(user, "is_active", False):
        return False
    device = request.session.get("mobile_device")
    if device:
        from rouh import mobile

        return bool(mobile.session_ok(str(device)))
    return True


@only("GET")
async def phone_hop(request: HttpRequest) -> HttpResponse:
    """A link opened on another of this Rouh's addresses by a browser not signed in there
    (`gate.hop_first`). Signed in here: back there with a one-time code, which signs the same person
    in there (`/phone/in`). Not: on to the next address to ask, and from the last back to the link.
    Only ever back to one of this Rouh's own addresses (`relay.own_origin`)."""
    from urllib.parse import urlencode

    from rouh import relay

    from .gate import next_page

    back = await asyncio.to_thread(relay.own_origin, request.GET.get("back", ""))
    if not back:
        return HttpResponse("Not found.", status=404, content_type="text/plain")
    then = next_page(request.GET.get("next"))
    try:
        i = max(0, min(int(request.GET.get("i") or 0), 20))
    except ValueError:
        i = 0
    user = await request.auser()
    if await asyncio.to_thread(_signed_in_here, request, user):
        code = await asyncio.to_thread(relay.hop_code, user)
        log.info("hop: %s, signed in on %s, taken to %s", user.username, request.get_host(), back)
        go = back + relay.SIGNIN_PATH + "?" + urlencode({"code": code, "next": then})
    else:
        chain = await asyncio.to_thread(relay.hop_chain, back)
        go = (chain[i + 1] + relay.HOP_PATH + "?" + urlencode({"back": back, "next": then, "i": i + 1})
              if i + 1 < len(chain) else back + then)
    response = HttpResponseRedirect(go, status=303)
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "no-referrer"
    return response
