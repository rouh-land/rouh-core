"""Signing in and signing out: one email box, and Rouh decides what follows (`rouh/signin.py`).

    GET  /login                    the email box and Continue
    POST /login  step=email        Continue: "Check your email" (a link and a code went, if the
                                   address signs anybody in), or a password box when this Rouh
                                   cannot send mail. The same answer for every address.
    POST /login  step=code         the six-digit code from the letter
    POST /login  step=password     the password: the way in when this Rouh cannot send mail, and
                                   the quiet fallback under "Can't get the email?" when it can
    GET/POST /login/link/<token>   the letter's link: in at once in the browser that asked, after
                                   one press anywhere else (so a mail scanner never uses it up)
    POST /login/passkey/options    a challenge for a passkey this device holds
    POST /login/passkey/verify     the passkey's answer
    POST /logout                   sign out

Google is never a way in here (Petar, 4 November 2026: "google will never be a login"): it is
connected as mail, calendar and Drive, and nothing more.

A refused attempt is written down, by address and by the name that was tried, and the next one
from that address or against that account waits longer before it is checked, up to a few seconds;
attempts from one address are checked one at a time. Nothing is ever locked out, by account or by
address (Petar, 25 November 2026, task 98 gap G6), so knowing the owner's email is not enough to
keep the owner out (`rouh/accounts.py`).
"""
from __future__ import annotations

import asyncio
import json
import logging
import secrets

from django.contrib import messages
from django.contrib.auth import aauthenticate, alogin, alogout
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import render

from rouh import accounts, signin

from . import firstrun
from .common import client_ip
from .gate import next_page
from .reset import SIGN_IN_AS

log = logging.getLogger("rouh.auth")

#: What a refused password says. One sentence for an address nobody has and a wrong password.
REFUSED = "That email and password do not match an account here."
#: What a wrong or used-up code says.
CODE_REFUSED = "That code is not right, or it has been used or has expired. Check the newest email, or ask for a new one."

#: The cookie a sign-in lived in until 22 September 2026, when the app was Jarvis.
OLD_COOKIE = "jarvis_session"

#: The asking browser's own token, so its letter's link signs it in without a second press.
BROWSER = "signin_browser"
#: The passkey challenge this browser was given.
CHALLENGE = "signin_passkey_challenge"
#: The address typed, kept for the page that follows Continue.
TYPED = "signin_email"
#: The backend a sign-in here names: the one that checks passwords, and keeps the session.
BACKEND = "rouh.accounts.CaseInsensitiveBackend"


def _through_relay(request: HttpRequest) -> bool:
    from rouh import relay

    try:
        return relay.through(request)
    except Exception:  # noqa: BLE001 - the sign-in page always draws
        return False


def _routes() -> list[str]:
    try:
        return signin.routes()
    except Exception:  # noqa: BLE001 - the sign-in page always draws
        return []


def _page(request: HttpRequest, template: str = "rouh/login.html", *, status: int = 200, **more) -> HttpResponse:
    routes = _routes()
    context = {
        # What this Rouh can really do, so no page offers a way in that cannot work here: an
        # Independent Rouh has no mail until its owner connects Gmail or a mail service, and no
        # guests through rouh.land (task 98, gap G6).
        "can_send": bool(routes),
        "land": "rouh.land" in routes,
        "next_to": next_page(more.pop("next_to", "")),
        "minutes": signin.LINK_MINUTES,
        # In the containers the owner can also be let in from this machine (`firstrun.py`), or, on the
        # phone address, with the QR code that machine shows (`rouh/relay.py`).
        "owner_way": firstrun.owner_way_in(),
        "phone_way": _through_relay(request),
        # Inside Rouh Mobile the page has no address bar and no way back, so it says which Rouh this is
        # and offers the way back to the app's own screens.
        "in_app": "RouhMobile/" in request.META.get("HTTP_USER_AGENT", ""),
        "host": request.get_host(),
        **more,
    }
    response = render(request, template, context, status=status)
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "same-origin"
    return response


async def _said(request) -> tuple[str, bool]:
    said = await asyncio.to_thread(lambda: list(messages.get_messages(request)))
    note = " ".join(str(m) for m in said)
    return note, bool(said) and all(m.level < messages.WARNING for m in said)


async def login(request: HttpRequest) -> HttpResponse:
    """The email box, and what it posts to. Somebody already signed in is sent on."""
    if request.method == "POST":
        step = request.POST.get("step") or ("password" if request.POST.get("password") else "email")
        if step == "code":
            return await _by_code(request)
        if step == "password":
            return await _by_password(request)
        return await _continue(request)
    if request.method not in ("GET", "HEAD"):
        return HttpResponse(status=405, headers={"Allow": "GET, HEAD, POST"})
    user = await request.auser()
    if user.is_authenticated:
        return HttpResponseRedirect(next_page(request.GET.get("next")), status=303)
    if await asyncio.to_thread(firstrun.open_now):
        return HttpResponseRedirect(firstrun.PATH, status=303)
    note, good = await _said(request)
    email = await request.session.apop(SIGN_IN_AS, "") or request.GET.get("email", "")
    return await asyncio.to_thread(_page, request, note=note, note_good=good, email=signin.normal(email),
                                   next_to=request.GET.get("next", ""))


def _browser(request) -> str:
    nonce = request.session.get(BROWSER)
    if not nonce:
        nonce = secrets.token_urlsafe(18)
        request.session[BROWSER] = nonce
    return nonce


def _link_base(request) -> str:
    """Where a letter's link points: an address that opens on any device, or "" for a letter with
    only its code (`outside_links.link_base`). Never this computer's own address: on a Mac that was
    http://127.0.0.1:8420, which another person's phone could not open (task 140, step 140-14)."""
    from rouh import outside_links

    return outside_links.link_base(request)


def _continue_sync(request, email: str, back: str):
    """What follows Continue. Returns (template, context, status)."""
    if email and "@" not in email:
        # A username: an account made with no email (`manage.py account add`) still signs in with
        # its password, so no account is ever left without a way in.
        return "rouh/login_password.html", {"email": email}, 200
    if not signin.looks_right(email):
        return "rouh/login.html", {"email": email, "note": "Type your whole email address, such as you@example.com."}, 400
    request.session[TYPED] = email
    if not signin.can_send():
        return "rouh/login_password.html", {"email": email}, 200
    try:
        made = signin.make(email, ip=client_ip(request), browser=_browser(request), next_to=back)
    except signin.Limited as exc:
        # No more letters this hour, but never a dead end: the password still signs in (task 220,
        # step 220-07: the Chrome Web Store's reviewer, who has no mailbox, was locked out after a
        # few sign-ins, with no way to the password left on the page).
        return "rouh/login_password.html", {"email": email, "note": str(exc)}, 429
    if made.get("token"):
        base = _link_base(request)
        made["link"] = base + signin.LINK_PATH + made["token"] if base else ""
    return "rouh/login_check.html", {"email": email, "_made": made}, 200


async def _continue(request: HttpRequest) -> HttpResponse:
    back = next_page(request.POST.get("next", ""))
    email = signin.normal(request.POST.get("email") or request.POST.get("username"))
    template, context, status = await asyncio.to_thread(_continue_sync, request, email, back)
    made = context.pop("_made", None) or {}
    if made.get("token"):
        # Sent after the page has answered: the time it takes says nothing about the address.
        signin.start_sending("", email, made["token"], made["link"], made["code"])
    if template == "rouh/login_check.html" and status == 200:
        log.info("a sign-in email was asked for from %s", client_ip(request))
    return await asyncio.to_thread(_page, request, template, status=status, next_to=back, **context)


class _Turn:
    """An attempt's turn: one at a time from each address, after the wait its recent failures have
    earned (`accounts.delay_for`). The wait comes before the check, so a right answer comes no
    sooner than a wrong one."""

    def __init__(self, request, name: str):
        self.ip = client_ip(request)
        self.name = name
        self.lock = accounts.one_at_a_time(self.ip)

    async def __aenter__(self):
        await self.lock.acquire()
        try:
            await asyncio.sleep(await asyncio.to_thread(accounts.delay_for, self.ip, self.name))
        except BaseException:
            self.lock.release()
            raise
        return self

    async def __aexit__(self, *exc):
        self.lock.release()
        return False


async def _refused(request, name: str) -> None:
    await asyncio.to_thread(accounts.record_failure, client_ip(request), name)


async def _in(request, user, back: str, how: str, email: str = "") -> HttpResponse:
    await asyncio.to_thread(accounts.forget_failures, client_ip(request), user.username)
    await alogin(request, user, backend=BACKEND)
    if email:
        await asyncio.to_thread(signin.retire_others, user, email)
    log.info("account %s signed in by %s from %s", user.pk, how, client_ip(request))
    return HttpResponseRedirect(back, status=303)


async def _by_code(request: HttpRequest) -> HttpResponse:
    back = next_page(request.POST.get("next", ""))
    email = signin.normal(request.POST.get("email") or request.session.get(TYPED, ""))
    async with _Turn(request, email):
        user = await asyncio.to_thread(signin.by_code, email, request.POST.get("code", ""))
        if user is None:
            await _refused(request, email)
    if user is None:
        return await asyncio.to_thread(_page, request, "rouh/login_check.html", status=401, next_to=back,
                                       email=email, note=CODE_REFUSED)
    return await _in(request, user, back, "a code from a sign-in email", email)


def _account_by_password(name: str):
    """An address that signs somebody in, or a username, to the account to check the password of."""
    user = signin.user_for(name) if "@" in name else None
    return user.username if user is not None else name


async def _by_password(request: HttpRequest) -> HttpResponse:
    back = next_page(request.POST.get("next", ""))
    name = (request.POST.get("email") or request.POST.get("username") or "").strip()
    template = request.POST.get("from") == "check" and "rouh/login_check.html" or "rouh/login_password.html"
    async with _Turn(request, name):
        username = await asyncio.to_thread(_account_by_password, name)
        person = await aauthenticate(request, username=username, password=request.POST.get("password") or "")
        if person is None:
            await _refused(request, name)
    if person is None:
        log.warning("a password sign-in was refused from %s", client_ip(request))
        return await asyncio.to_thread(_page, request, template, status=401, next_to=back, email=name,
                                       note=REFUSED, open_fallback=True)
    return await _in(request, person, back, "password", signin.normal(name) if "@" in name else "")


async def link(request: HttpRequest, token: str) -> HttpResponse:
    """A letter's link. In the browser that asked, it signs in at once; anywhere else, one press
    first, so a mail service that opens links before anybody reads them does not use it up."""
    if request.method not in ("GET", "HEAD", "POST"):
        return HttpResponse(status=405, headers={"Allow": "GET, HEAD, POST"})
    row = await asyncio.to_thread(signin.peek, token)
    bad = await asyncio.to_thread(signin.why_not, row)
    if bad:
        return await asyncio.to_thread(_page, request, "rouh/login_link.html", status=410, bad=bad)
    same = signin.same_browser(row, request.session.get(BROWSER, ""))
    if request.method != "POST" and not same:
        return await asyncio.to_thread(_page, request, "rouh/login_link.html", email=row.email, token=token)
    user = await asyncio.to_thread(signin.take, row)
    if user is None:
        return await asyncio.to_thread(_page, request, "rouh/login_link.html", status=410,
                                       bad="This link was used already. Each link works once.")
    await alogin(request, user, backend=BACKEND)
    log.info("account %s signed in by a sign-in link from %s", user.pk, client_ip(request))
    back = "/anatomy/you/account" if row.next == signin.CONFIRM else next_page(row.next)
    return HttpResponseRedirect(back, status=303)


#: The way in an administrator on the machine makes, as the help page says it.
COMMAND = "python manage.py signin_link you@example.com"
COMMAND_DOCKER = "docker compose exec core python manage.py signin_link you@example.com"


async def help_page(request: HttpRequest) -> HttpResponse:
    """Other ways in, for the owner, when no email arrives."""
    command = COMMAND_DOCKER if firstrun.code_file() else COMMAND
    return await asyncio.to_thread(_page, request, "rouh/login_help.html", command=command,
                                   next_to=request.GET.get("next", ""))


# --- passkeys ----------------------------------------------------------------------------------------


def _rp(request) -> tuple[str, str]:
    """This site as WebAuthn names it: its host, and its origin."""
    host = request.get_host()
    name = host.rsplit(":", 1)[0].strip("[]").lower() if not host.endswith("]") else host.strip("[]")
    return name, f"{request.scheme}://{host.lower()}"


def _json(request) -> dict:
    try:
        got = json.loads(request.body or b"{}")
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


async def passkey_options(request: HttpRequest) -> HttpResponse:
    """A challenge for signing in with a passkey. Asks nothing of the address typed: any passkey
    this site knows may answer, so nothing here says whether an account exists."""
    if request.method != "POST":
        return HttpResponse(status=405)
    from rouh import passkeys

    challenge = secrets.token_bytes(32)
    await request.session.aset(CHALLENGE, passkeys.b64url(challenge))
    rp_id, _origin = _rp(request)
    return JsonResponse({"challenge": passkeys.b64url(challenge), "rpId": rp_id, "timeout": 120000,
                         "userVerification": "preferred"}, headers={"Cache-Control": "no-store"})


def _passkey_in(request, got: dict):
    row = passkey_row(request, got)
    return row.user if row is not None else None


def passkey_row(request, got: dict, kept: str = CHALLENGE, *, checked: bool = False):
    """The sign-in passkey that answered the challenge this browser was given under `kept`, or None. `checked`: only
    when the device checked the person too (a face, a finger or its code), not just that somebody was there."""
    from rouh import passkeys
    from rouh.models import Passkey

    challenge = request.session.pop(kept, "")
    if not challenge:
        return None
    try:
        cred = passkeys.unb64url(got.get("id", ""))
        row = Passkey.objects.select_related("user").filter(credential_id=cred).first()
        if row is None or not row.user.is_active:
            return None
        rp_id, origin = _rp(request)
        auth_data = passkeys.unb64url(got.get("authenticatorData", ""))
        if checked and not (len(auth_data) > 32 and auth_data[32] & 0x04):
            return None
        count = passkeys.assertion(
            client_data=passkeys.unb64url(got.get("clientDataJSON", "")), auth_data=auth_data,
            signature=passkeys.unb64url(got.get("signature", "")), cose=bytes(row.public_key),
            challenge=passkeys.unb64url(challenge), origin=origin, rp_id=rp_id, sign_count=row.sign_count)
    except passkeys.Wrong as exc:
        log.warning("a passkey sign-in was refused: %s", exc)
        return None
    import time

    Passkey.objects.filter(pk=row.pk).update(sign_count=count, last_used_at=time.time())
    return row


#: The account a passkey's failures are counted against: none, so only its address is.
PASSKEY_NAME = ""


async def passkey_verify(request: HttpRequest) -> HttpResponse:
    if request.method != "POST":
        return HttpResponse(status=405)
    back = next_page(request.GET.get("next", ""))
    # Counted against the address alone (191-01 weak spot 19): a passkey names no account until
    # it signs one in, and until 20 November 2026 every failure was counted against the one
    # name "passkey", so anybody could slow everybody's passkey sign-in.
    async with _Turn(request, PASSKEY_NAME):
        user = await asyncio.to_thread(_passkey_in, request, _json(request))
        if user is None:
            await _refused(request, PASSKEY_NAME)
    if user is None:
        return JsonResponse({"error": "That passkey did not sign anybody in here. Sign in with your email instead."},
                            status=401)
    await asyncio.to_thread(accounts.forget_failures, client_ip(request), user.username)
    await alogin(request, user, backend=BACKEND)
    log.info("account %s signed in with a passkey from %s", user.pk, client_ip(request))
    return JsonResponse({"ok": True, "next": back})


async def logout(request: HttpRequest) -> HttpResponse:
    """Sign out. The session row goes first, so the cookie is dead whether or not the browser does
    as it is told with the one below."""
    user = await request.auser()
    if user.is_authenticated:
        log.info("%s signed out from %s", user.username, client_ip(request))
    phone = request.session.get("mobile_device") if user.is_authenticated else None
    if phone:
        # Signed out inside Rouh Mobile's web view (task 218): the phone's pairing ends with it, or the
        # app would sign itself straight back in from the pairing it keeps, then the app is told to forget
        # everything on the phone and show its welcome screen.
        await asyncio.to_thread(_end_phone, str(phone), str(user.pk), getattr(user, "org_id", None))
    await alogout(request)
    response = (_ToTheApp("rouh://signed-out", status=303) if phone
                else HttpResponseRedirect("/login", status=303))
    response.delete_cookie(OLD_COOKIE, path="/")
    return response


class _ToTheApp(HttpResponseRedirect):
    """A redirect to the app's own rouh:// link, which only Rouh Mobile's web view follows (Django allows
    http, https and ftp only)."""
    allowed_schemes = ["rouh"]


def _end_phone(device_id: str, user_id: str, org_id) -> None:
    """The phone a web session was made for, revoked: its keys are refused from now on (`rouh/mobile.py`)."""
    from rouh import mobile

    try:
        rec = mobile._device(device_id)
        if rec and str(rec.get("user_id")) == user_id and (org_id is None or str(rec.get("org_id")) == str(org_id)):
            mobile.unpair(rec)
            log.info("phone %s unpaired by signing out in its web view", device_id)
    except Exception:  # noqa: BLE001 - signing out never fails on the phone's record
        log.exception("phone %s could not be unpaired on sign-out", device_id)
