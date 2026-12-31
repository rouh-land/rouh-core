# SPDX-License-Identifier: Apache-2.0
"""Rouh Mobile's addresses (`rouh/mobile.py`, task 218).

The Devices page, for the signed-in person on their computer:

    GET  /devices                              sends on to Anatomy, Connections, Devices (devicespage.js)
    GET  /api/devices/phones                   their phones, the permissions there are, the relay's state
    POST /api/devices/phones/add               a new device: its link and its QR, for 5 minutes ({here: true}
                                               inside the app: for the very phone this page is open on)
    POST /api/devices/phones/<id>/confirm      yes, that Mac or browser is mine (a phone needs no confirming)
    POST /api/devices/phones/<id>/refuse       no, it is not
    POST /api/devices/phones/<id>/revoke       remove it: it ends at its next request
    POST /api/devices/phones/<id>/rename       {name}
    POST /api/devices/phones/<id>/grant        {grant, on}
    POST /api/devices/phones/<id>/test         one test notification, now

The phone's own, open past the gate (`rouh/web/gate.py`) because every one of them checks the phone's
signature itself, and answers nothing without it (PROTOCOL.md, sections 2, 3 and 6):

    POST /api/mobile/pair                      the pairing request, on the one-time secret
    GET  /api/mobile/pair/<id>                 signed: waiting, paired, refused or expired
    POST /api/mobile/session                   signed: a one-time address that signs the web view in
    POST /api/mobile/push-token                signed
    GET  /api/mobile/me                        signed
    GET  /api/mobile/decisions/<id>            signed: a decision as the phone shows it, with its digest
    POST /api/mobile/decisions/<id>/answer     signed, with the Face ID signature of the approval key
    POST /api/mobile/unpair                    signed
    GET  /api/mobile/notices/<id>              signed: one notification whole, for the phone's own view of it
    POST /api/mobile/notices/<id>/act          signed, {act: dismiss | read}: so on the page too
    POST /api/mobile/notices/<id>/reply        signed, {text}: said in that notification's chat, answered there
    POST /api/mobile/notices/still             signed, {ids}: which of these still wait to be read
    GET  /m/enter?t=<token>                    the one-time address: signs the web view in, bound to the phone
"""
from __future__ import annotations

import asyncio
import logging
import re
import secrets
from functools import wraps

from django.contrib.auth import alogin
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

from ..genes import ANATOMY_ROOT, SECTIONS
from .common import answer, body_of, client_ip, only, public_base, refuse, who

log = logging.getLogger("rouh.web.mobile")

NO_STORE = {"Cache-Control": "no-store"}
#: Session key naming the phone a web session was made for (read by the gate).
SESSION_KEY = "mobile_device"
BACKEND = "rouh.accounts.CaseInsensitiveBackend"


#: The pages the app's own calls come from: its web view is a page of its own, so every call of the
#: phone to its Rouh is cross-origin, and a phone's web view sends none of them (not even the pairing)
#: unless Rouh says it may. capacitor://localhost is the iPhone app's page, https://localhost Android's.
#: Nothing here rides on a cookie: every call carries its own one-time secret or the device key's
#: signature, so credentials are never allowed and no other page gains anything from this.
APP_ORIGINS = frozenset({"capacitor://localhost", "ionic://localhost", "https://localhost", "http://localhost"})
APP_HEADERS = "Content-Type, Rouh-Device, Rouh-Time, Rouh-Nonce, Rouh-Signature, Rouh-App"


def from_the_app(view):
    """Let the app's web view make this call: answer its pre-check (OPTIONS) and mark the answer."""
    @wraps(view)
    async def wrapped(request: HttpRequest, *args, **kwargs):
        origin = request.headers.get("Origin", "")
        allowed = origin in APP_ORIGINS
        if request.method == "OPTIONS":
            if not allowed:
                return HttpResponse(status=403)
            response = HttpResponse(status=204)
            response["Access-Control-Allow-Methods"] = "GET, POST"
            response["Access-Control-Allow-Headers"] = APP_HEADERS
            response["Access-Control-Max-Age"] = "600"
        else:
            response = await view(request, *args, **kwargs)
        if allowed:
            response["Access-Control-Allow-Origin"] = origin
            response["Vary"] = ", ".join(v for v in (response.get("Vary"), "Origin") if v)
        return response
    return wrapped


def in_the_app(request: HttpRequest) -> bool:
    """Whether this page is open inside Rouh Mobile, which says so in its user agent."""
    return "RouhMobile/" in request.META.get("HTTP_USER_AGENT", "")


def phone_here(request: HttpRequest) -> str:
    """What the page does about the phone it is open on, when Rouh Mobile's web view was signed in here but
    the phone itself is not known yet: "auto", it is brought in by itself (Petar, 26 December 2026: "If I
    sign in on my phone, it's my phone"), or "ask", with one press. "" when there is nothing to do.

    An app that says ``signin/2`` always takes it by itself. Build 32 and older stop on an error when they
    still hold keys from before, so there it is by itself only for a person who never had a phone here."""
    if not in_the_app(request) or request.session.get(SESSION_KEY):
        return ""
    me = _me(request)
    if me is None:
        return ""
    from rouh import mobile

    if "signin/2" in request.META.get("HTTP_USER_AGENT", ""):
        return "auto"
    return "ask" if mobile.seen_before(str(me.user_id), str(me.org_id)) else "auto"


def _me(request: HttpRequest):
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False) or getattr(user, "is_guest", False):
        return None
    return who(request)


def _refused(exc) -> object:
    return refuse(exc.words, exc.status, **({"code": exc.code} if exc.code else {}))


# --- the Devices page ----------------------------------------------------------------------------


#: Where the Devices page is: a section of Anatomy inside Rouh's own page since 5 December 2026 (step 218-13),
#: which the gene's manifest places (`genes.SECTIONS`).
SECTION = f"{ANATOMY_ROOT}/{SECTIONS.get('devices', 'connections')}/devices"


@only("GET")
async def page(request: HttpRequest):
    """/devices, a page of its own until 5 December 2026: Petar asked for it inside Rouh's layout ("can the
    devices be an embedded page as part of the entire framework?"), so the address, kept for links already
    given out, sends on to its section, with anything asked after it."""
    query = request.META.get("QUERY_STRING", "")
    return HttpResponseRedirect(SECTION + ("?" + query if query else ""))


@only("GET")
async def phones(request: HttpRequest):
    from rouh import mobile

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    return answer(await asyncio.to_thread(mobile.listed, str(me.user_id), str(me.org_id)), headers=NO_STORE)


@only("POST")
async def add(request: HttpRequest):
    from rouh import mobile

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    base = public_base(request)
    # Signed in inside the app: the phone this very sign-in is on.
    here = in_the_app(request) and body_of(request).get("here") is True

    def make():
        key = (request.session.session_key or "") if here and not request.session.get(SESSION_KEY) else ""
        got = mobile.start_pairing(str(me.user_id), str(me.org_id), base, mobile._rouh_name(), key)
        got["qr"] = mobile.qr_svg(got["link"])
        got["address"] = base
        return got
    return answer(await asyncio.to_thread(make), headers=NO_STORE)


@only("GET")
async def approval_here(request: HttpRequest):
    """What waits for the Face ID of the phone this page is open on: {approval: {id, path} | null}. Only the
    phone's own web view has one, and only for that phone (`mobile_commands.approval_here`)."""
    from rouh import mobile, mobile_commands

    device_id = str(request.session.get(SESSION_KEY) or "")

    def find():
        me, rec = _me(request), mobile._device(device_id) if device_id else None
        if me is None or rec is None or rec.get("state") != mobile.PAIRED or rec["user_id"] != str(me.user_id):
            return None
        return mobile_commands.approval_here(rec)
    return answer({"approval": await asyncio.to_thread(find)}, headers=NO_STORE)


@only("POST")
async def act(request: HttpRequest, device_id: str, what: str):
    from rouh import mobile, mobile_relay

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)
    u, o = str(me.user_id), str(me.org_id)
    do = {
        "confirm": lambda: mobile.confirm(u, o, device_id),
        "refuse": lambda: mobile.refuse(u, o, device_id),
        "revoke": lambda: mobile.revoke(u, o, device_id),
        "rename": lambda: mobile.rename(u, o, device_id, str(body.get("name") or "")),
        "grant": lambda: mobile.set_grant(u, o, device_id, str(body.get("grant") or ""), bool(body.get("on"))),
        "test": lambda: {"sent": mobile_relay.test_push(u, o, device_id),
                         "phone": mobile.shown(mobile._mine(u, o, device_id)),
                         "relay": mobile_relay.state()},
    }.get(what)
    if do is None:
        return refuse("No such thing to do to a phone.", 404)
    try:
        got = await asyncio.to_thread(do)
    except mobile.Refused as exc:
        return _refused(exc)
    log.info("phone %s: %s by %s", device_id, what, u)
    return answer(got if what == "test" else {"ok": True, "phone": got}, headers=NO_STORE)


# --- the phone's own -----------------------------------------------------------------------------


def _path(request: HttpRequest) -> str:
    """The path and query exactly as the phone sent them, which is what it signed."""
    scope = getattr(request, "scope", None) or {}
    raw = scope.get("raw_path")
    if raw:
        path = bytes(raw).decode("latin-1")
        query = bytes(scope.get("query_string") or b"").decode("latin-1")
        return f"{path}?{query}" if query else path
    return request.get_full_path()


def _signed(request: HttpRequest, *, waiting_ok: bool = False) -> dict:
    from rouh import mobile

    return mobile.check_request(request.method, _path(request), request.headers, request.body or b"",
                                waiting_ok=waiting_ok)


async def _phone(request: HttpRequest, fn, *, waiting_ok: bool = False, soft: bool = False):
    """Check the signature, then do `fn(rec)`, both off the event loop.

    `soft` answers 409 for every refusal that passes, and keeps 403 for a device the person removed."""
    from rouh import mobile

    def go():
        rec = _signed(request, waiting_ok=waiting_ok)
        return fn(rec)
    try:
        return answer(await asyncio.to_thread(go), headers=NO_STORE)
    except mobile.Refused as exc:
        if exc.status == 401:
            log.info("device request refused from %s (%s, %s): %s", client_ip(request), exc.code or exc.status,
                     str(request.headers.get("Rouh-Device") or "")[:24], exc.words)
        if soft and exc.code and exc.code != "removed":
            exc.status = 409
        return _refused(exc)


@csrf_exempt
@from_the_app
@only("POST")
async def pair(request: HttpRequest):
    from rouh import mobile

    try:
        got = await asyncio.to_thread(mobile.pair, body_of(request))
    except mobile.Refused as exc:
        log.info("a pairing refused from %s: %s", client_ip(request), exc.words)
        return _refused(exc)
    return answer(got, status=202, headers=NO_STORE)


@csrf_exempt
@from_the_app
@only("GET")
async def pair_state(request: HttpRequest, device_id: str):
    from rouh import mobile

    def fn(rec):
        if rec["id"] != device_id:
            raise mobile.Refused("That is another phone's pairing.", 403)
        return mobile.pair_state(rec)
    return await _phone(request, fn, waiting_ok=True)


@csrf_exempt
@from_the_app
@only("POST")
async def session(request: HttpRequest):
    from rouh import mobile

    nxt = body_of(request).get("next") or "/"
    return await _phone(request, lambda rec: {"url": f"/m/enter?t={mobile.enter_token(rec, nxt)}"})


@csrf_exempt
@from_the_app
@only("POST")
async def push_token(request: HttpRequest):
    from rouh import mobile

    token = str(body_of(request).get("push_token") or "")

    def fn(rec):
        mobile.set_push_token(rec, token)
        return {"ok": True}
    return await _phone(request, fn)


@csrf_exempt
@from_the_app
@only("GET")
async def me(request: HttpRequest):
    from rouh import mobile

    return await _phone(request, mobile.me)


@csrf_exempt
@from_the_app
@only("POST")
async def unpair(request: HttpRequest):
    from rouh import mobile

    def fn(rec):
        mobile.unpair(rec)
        return {"ok": True}
    return await _phone(request, fn)


@csrf_exempt
@from_the_app
@only("GET")
async def decision(request: HttpRequest, ident: str):
    from rouh import decisions, mobile

    def fn(rec):
        ref = mobile.decision_ref(ident)
        d = decisions.get(type("Who", (), {"user_id": rec["user_id"], "org_id": rec["org_id"]})(), ref) \
            if ref is not None else None
        if d is None:
            raise mobile.Refused("There is no such question.", 404)
        return mobile.decision_for_phone(d)
    return await _phone(request, fn)


@csrf_exempt
@from_the_app
@only("GET")
async def notice(request: HttpRequest, ident: str):
    from rouh import notice_push

    return await _phone(request, lambda rec: notice_push.card(rec, ident))


@csrf_exempt
@from_the_app
@only("POST")
async def notice_act(request: HttpRequest, ident: str):
    from rouh import mobile, notice_push, notices

    what = str(body_of(request).get("act") or "")
    try:
        rec = await asyncio.to_thread(_signed, request)
        got = await asyncio.to_thread(notice_push.act, rec, ident, what)
    except mobile.Refused as exc:
        return _refused(exc)
    if got.get("changed"):
        # Every open tab of theirs: gone from the page as it went from the phone.
        await notices.tell(type("Who", (), {"user_id": rec["user_id"], "org_id": rec["org_id"]})())
    return answer(got, headers=NO_STORE)


@csrf_exempt
@from_the_app
@only("POST")
async def notice_reply(request: HttpRequest, ident: str):
    from rouh import mobile, notice_push

    text = str(body_of(request).get("text") or "")
    try:
        rec = await asyncio.to_thread(_signed, request)
        return answer(await notice_push.reply(rec, ident, text), status=202, headers=NO_STORE)
    except mobile.Refused as exc:
        return _refused(exc)


@csrf_exempt
@from_the_app
@only("POST")
async def notices_still(request: HttpRequest):
    from rouh import notice_push

    ids = body_of(request).get("ids")
    return await _phone(request, lambda rec: notice_push.still_open(rec, ids if isinstance(ids, list) else []))


@csrf_exempt
@from_the_app
@only("POST")
async def decision_answer(request: HttpRequest, ident: str):
    from rouh import mobile

    body = body_of(request)
    return await _phone(request, lambda rec: mobile.answer_decision(rec, ident, body))


@only("GET")
async def enter(request: HttpRequest):
    """The one-time address the app opens in its web view: signs it in as the phone's person."""
    from rouh import mobile

    def take():
        got = mobile.take_enter(request.GET.get("t") or "")
        if got is None:
            return None
        from rouh.models import User

        rec = got["device"]
        account = User.objects.filter(pk=rec["user_id"], org_id=rec["org_id"], is_active=True).first()
        if account is None or getattr(account, "is_guest", False):
            return None
        return account, rec, got["next"]
    got = await asyncio.to_thread(take)
    if got is None:
        return render(request, "rouh/refused.html", {
            "said": "This sign-in link has run out. Open Rouh on your phone again: it signs itself in.",
            "back": "/"}, status=410)
    account, rec, nxt = got
    await alogin(request, account, backend=BACKEND)
    request.session[SESSION_KEY] = rec["id"]
    log.info("phone %s signed its web view in for %s", rec["id"], rec["user_id"])
    if mobile.safe_path(nxt) == "/" and rec.get("platform") in mobile.PHONES:
        return _where_it_was()
    return HttpResponseRedirect(await asyncio.to_thread(_by_number, rec, mobile.safe_path(nxt)), status=303)


#: The app names no place, only Rouh's root, each time it starts its page again: when iOS ended the page or the whole
#: app, and when the app itself had to make it anew. The person did not leave, so within the hour the page opens where
#: they were, from the trail this phone keeps (`navStore` in rouh/static/app/address.js), and the box has its unsent
#: words under that chat (app/first_week.js). After an hour, or with no trail, the root, as before (31 December 2026).
_WHERE_IT_WAS = r"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Rouh</title>
<meta name="viewport" content="width=device-width,viewport-fit=cover"><meta name="color-scheme" content="dark light">
<style>html{background:#0a0c10}@media(prefers-color-scheme:light){html{background:#f5f6f8}}</style>
<script nonce="NONCE">(function(){var to='/',at=Date.now()-3600000;try{
var tabs=(JSON.parse(localStorage.getItem('rouh.navTrails')||'{}')||{}).tabs||{};
Object.keys(tabs).forEach(function(k){var t=tabs[k]||{},r=t.trail||{},e=(r.list||{})[r.cur],p=e&&e.p;
if(!(t.at>at)||typeof p!=='string'||!/^\/(?![\/\\])/.test(p)||/^\/(login|logout|accounts|api|a|static|workspace|internal|m)(\/|\?|$)/.test(p))return;
at=t.at;to=p});
if(to!=='/')sessionStorage.setItem('rouh.navAgain',to)}catch(e){}
location.replace(to)}())</script></html>"""


def _where_it_was() -> HttpResponse:
    nonce = secrets.token_urlsafe(18)
    response = HttpResponse(_WHERE_IT_WAS.replace("NONCE", nonce))
    response["Content-Security-Policy"] = f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'"
    response["Cache-Control"] = "no-store"
    # A page opened from one of Rouh's own starts a trail of its own (`navLoad`); this one takes its own back.
    response["Referrer-Policy"] = "no-referrer"
    return response


def _by_number(rec: dict, path: str) -> str:
    """A decision opened by the app as a page. Up to build 34 it names the decision's row, and the pages know
    it by its number (26 December 2026: "There is no Decision 612", which was 609). With ``on=phone`` it is
    the row for sure; without, only when nothing has that number."""
    from rouh import decisions

    m = re.fullmatch(r"/decisions/(\d{1,12})(\?on=phone)?", path)
    if m is None:
        return path
    who_ = type("Who", (), {"user_id": rec["user_id"], "org_id": rec["org_id"]})()
    if not m[2] and decisions.get(who_, m[1]) is not None:
        return path
    d = decisions.get(who_, int(m[1]))
    return decisions.page_of(d) if d else "/decisions" if m[2] else path


# --- device commands (`rouh/mobile_commands.py`, PROTOCOL.md section 8) ---------------------------
#
#     GET  /api/devices/phones/<id>/commands     the catalog, this phone's grants, its activity, saved places
#     POST /api/devices/phones/<id>/command      {command, mode, scope?}: a grant changed
#     POST /api/devices/phones/<id>/ask          {command}: ask the phone now (the page's "Ask for its status")
#     POST /api/devices/places                   {name, lat, lon, radius} | {drop: id}: saved places
#     GET  /api/mobile/commands/grants           signed: the phone's signed copy of its grants
#     GET  /api/mobile/commands/pending          signed: the commands it may still answer
#     POST /api/mobile/commands/<id>/result      signed: {ok, data?, summary?, file?, error?, code?, how?}
#     POST /api/mobile/commands/<id>/snooze      signed: Not now
#     POST /api/mobile/commands/revoke           signed: {command, scope?}: off on both sides
#     GET  /api/mobile/activity                  signed: the activity list, as the app shows it
#     POST /api/mobile/places/event              signed: {place, event: arrive|leave, at}
#     POST /api/mobile/location                  signed: {lat, lon, accuracy, zone}: where the phone
#                                                is, sent by the app itself on each opening and return


@only("GET")
async def phone_commands(request: HttpRequest, device_id: str):
    from rouh import mobile, mobile_commands as mc

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)

    def go():
        rec = mobile._mine(str(me.user_id), str(me.org_id), device_id)
        return {"catalog": mc.catalog(rec), "modes": {"off": "Off", "ask": "Ask each time", "allow": "Allowed"},
                **mc.for_page(rec), "places": mc.places(str(me.user_id), str(me.org_id)),
                "wait_s": int(mc.WAIT_S)}
    try:
        return answer(await asyncio.to_thread(go), headers=NO_STORE)
    except mobile.Refused as exc:
        return _refused(exc)


@only("POST")
async def phone_command_grant(request: HttpRequest, device_id: str):
    from rouh import mobile, mobile_commands as mc

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)

    def go():
        rec = mobile._mine(str(me.user_id), str(me.org_id), device_id)
        fresh = mc.set_mode(rec, str(body.get("command") or ""), str(body.get("mode") or ""),
                            scope=str(body.get("scope") or ""))
        return {"ok": True, "grants": mc.grants_of(fresh)}
    try:
        return answer(await asyncio.to_thread(go), headers=NO_STORE)
    except mobile.Refused as exc:
        return _refused(exc)


@only("GET", "POST")
async def mac_apps(request: HttpRequest, device_id: str):
    """A Mac's apps for computer use (`rouh/computer_use.py`, task 219): GET the apps Rouh may use and the
    ones running there (?live=1 asks the Mac), POST {app, name, grant: off|read|act} to set one, or
    POST {touch_id: send|delete|submit|save_over|files, on: true|false} for one of its Touch ID switches."""
    from rouh import computer_use as cu, device_socket, mobile

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request) if request.method == "POST" else {}
    live = request.GET.get("live") == "1"

    def go():
        rec = mobile._mine(str(me.user_id), str(me.org_id), device_id)
        if rec.get("platform") != "macos" or rec.get("state") != mobile.PAIRED:
            raise mobile.Refused("Only a paired Mac has apps for Rouh.", 409)
        said = ""
        if request.method == "POST" and "touch_id" in body:
            kind = str(body.get("touch_id") or "")
            try:
                now = cu.set_touch_id(rec["id"], kind, bool(body.get("on")))
            except cu.Refused as exc:
                raise mobile.Refused(exc.words, 400) from None
            return {"ok": True, "said": f"{dict(cu.TOUCH_ID)[kind]}: " + (
                "waits for your Touch ID." if now[kind] else "no Touch ID, Rouh does it when you ask."),
                    "touch_id": cu.touch_id_rows(rec["id"])}
        if request.method == "POST":
            app = str(body.get("app") or "")
            grant = str(body.get("grant") or "")
            if grant not in cu.GRANTS:
                raise mobile.Refused("A grant is off, read or act.", 400)
            try:
                cu.set_grant(rec["id"], app, grant, name=str(body.get("name") or "")[:80])
            except cu.Refused as exc:
                raise mobile.Refused(exc.words, 400) from None
            said = f"{str(body.get('name') or app)[:80]}: {cu.GRANT_WORDS[grant].lower()}."
        online = device_socket.online(rec["id"])
        running, access, asked = [], None, ""
        if live and online:
            cu.mirror_grants(rec["id"])
            got = cu._transport(me)(rec["id"], "apps.list", {}, 20)
            if got.get("ok"):
                running = list(got.get("apps") or [])
                access = got.get("accessibility")
            else:
                asked = str(got.get("said") or got.get("error") or "The Mac did not list its apps.")
        known = [{"app": b, "name": n} for b, n in dict(cu.KNOWN_APPS.values()).items() if not cu.never_grantable(b, n)]
        return {"ok": True, "said": said, "online": online, "asked": asked, "accessibility": access,
                "apps": cu.mac_apps(rec["id"], running), "known": known, "touch_id": cu.touch_id_rows(rec["id"]),
                "grants": [{"id": g, "words": cu.GRANT_WORDS[g]} for g in cu.GRANTS]}
    try:
        return answer(await asyncio.to_thread(go), headers=NO_STORE)
    except mobile.Refused as exc:
        return _refused(exc)


@only("POST")
async def phone_ask(request: HttpRequest, device_id: str):
    from rouh import mobile, mobile_commands as mc

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)
    name = str(body.get("command") or "device.status")
    if name not in mc.COMMANDS:
        return refuse("There is no such command.", 400)

    def go():
        # The person asking their own phone; a write still goes only after Face ID on the phone.
        if name == "location.watch":
            got = mc.watch_places(me, device_id)  # the saved places themselves, never what the page sends
            return {"ok": True, "command": got, "said": mc.said_for_tool(got)}
        got = mc.ask(me, name, body.get("args") or {}, why=str(body.get("why") or "Asked from the Devices page"),
                     task=str(body.get("task") or ""), device_id=device_id, by="person")
        return {"ok": True, "command": got, "said": mc.said_for_tool(got)}
    try:
        return answer(await asyncio.to_thread(go), headers=NO_STORE)
    except mobile.Refused as exc:
        return _refused(exc)


@only("POST")
async def places_edit(request: HttpRequest):
    from rouh import mobile, mobile_commands as mc

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)

    def go():
        u, o = str(me.user_id), str(me.org_id)
        got = mc.drop_place(u, o, str(body["drop"])) if body.get("drop") else mc.save_place(u, o, body)
        return {"ok": True, "places": got}
    try:
        return answer(await asyncio.to_thread(go), headers=NO_STORE)
    except mobile.Refused as exc:
        return _refused(exc)


@csrf_exempt
@from_the_app
@only("GET")
async def commands_grants(request: HttpRequest):
    from rouh import mobile_commands as mc

    return await _phone(request, mc.grants_doc)


@csrf_exempt
@from_the_app
@only("GET")
async def commands_pending(request: HttpRequest):
    from rouh import mobile_commands as mc

    return await _phone(request, lambda rec: {"commands": mc.pending(rec), "grants": mc.grants_doc(rec)})


@csrf_exempt
@from_the_app
@only("POST")
async def command_result(request: HttpRequest, cmd_id: str):
    from rouh import mobile_commands as mc

    body = body_of(request)
    return await _phone(request, lambda rec: mc.result(rec, cmd_id, body))


@csrf_exempt
@from_the_app
@only("POST")
async def command_snooze(request: HttpRequest, cmd_id: str):
    from rouh import mobile_commands as mc

    return await _phone(request, lambda rec: mc.snooze(rec, cmd_id))


@csrf_exempt
@from_the_app
@only("POST")
async def command_revoke(request: HttpRequest):
    from rouh import mobile_commands as mc

    body = body_of(request)
    return await _phone(request, lambda rec: mc.revoke(rec, str(body.get("command") or "")))


@csrf_exempt
@from_the_app
@only("GET")
async def phone_activity(request: HttpRequest):
    from rouh import mobile_commands as mc

    return await _phone(request, lambda rec: {"activity": mc.activity(rec["id"], 100),
                                              "catalog": mc.catalog(rec), "grants": mc.grants_of(rec)})


@csrf_exempt
@from_the_app
@only("POST")
async def place_event(request: HttpRequest):
    from rouh import mobile_commands as mc

    body = body_of(request)
    return await _phone(request, lambda rec: mc.place_event(rec, body))


@csrf_exempt
@from_the_app
@only("POST")
async def location_report(request: HttpRequest):
    from rouh import mobile_commands as mc

    from .location import tell

    body, changed = body_of(request), []

    def go(rec):
        out, who = mc.location_report(rec, body)
        if who is not None:
            changed.append(who)
        return out

    sent = await _phone(request, go)
    for one in changed:
        await tell(one)
    return sent
