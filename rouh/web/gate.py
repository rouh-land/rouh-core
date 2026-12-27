"""The gate: every address answers only to a signed-in person, with a short
list of exceptions that is written down here and nowhere else.

This process can read mail-shaped things, spend money on tokens and start jobs
on a server; it does not get to be open to anyone who finds the hostname. So
one thing decides for every address this server answers on, and it is this
middleware. A view that forgets to check is not a hole, because a view never
checks - it is already past the gate by the time it runs, and `request.user`
says who it is. The websocket has the same gate in front of it
(`rouh/web/consumers.py`), reading the same Django session.

What it replaced (until 23 September 2026) was an ASGI class in front of
FastAPI that read Rouh's own cookie; the addresses it lets through, and what
it answers everybody else, are unchanged.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from urllib.parse import quote, urlencode

from asgiref.sync import iscoroutinefunction, markcoroutinefunction, sync_to_async
from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect

from rouh import accounts, dbwork, filelinks, pages, picturelinks, sharing

from .common import answer, client_ip

log = logging.getLogger("rouh.gate")

#: Addresses that answer without a sign-in, and nothing else does.
#:
#: - the sign-in page and the form it posts to, or nobody could ever get in,
#:   and the start of signing in with Google, for the same reason;
#: - asking for a new password, and the link that answers it with the form it
#:   leads to (`/login/reset/<uid>/...`), because they are for somebody who
#:   cannot sign in. The link is the credential there, a signed token that
#:   works once, within the hour, for one account (`rouh/password_reset.py`);
#: - Google coming back from a consent screen. The view itself decides: a
#:   sign-in with Google has nobody signed in yet, and connecting a Google
#:   account is refused there unless somebody is (`rouh/web/google.py`);
#: - signing out, which is about ending a cookie and cannot need a live one;
#: - the health check, which systemd, the deploy and the rollback all read
#:   before anybody has signed in to anything. Signed out it says only whether
#:   Rouh is up (`views.healthz`);
#: - the few files the pages in front of the gate are drawn with, by name
#:   (`rouh/open_doors.json`), and no other. Until 26 December 2026 every
#:   front-end file was open, as "the same bytes for everyone". They are not:
#:   a Rouh changes its own code, and what it changed can say things about its
#:   person. Petar that day: "People's content, code and everything should not
#:   be seen, downloadable on the login page";
#: - a page the person deliberately made public, and only such a page. This is
#:   the one prefix here that carries something of theirs, and it is the whole
#:   reason the token in the address is 32 random characters rather than a
#:   number: the token **is** the credential (`sharing.py`). One route lives
#:   under it, it serves one page per token, and there is no listing at this
#:   end - nothing under `/p/` can be walked, guessed or enumerated.
#: - the address Google's Pub/Sub posts a note to when a watched inbox
#:   changes (`/hooks/gmail/<token>`). Google has no sign-in to give, so the
#:   token in the address is the credential, the way a public page's is, and
#:   the most a note can do is make Rouh look at that inbox for new mail
#:   (`rouh/mail_alerts.py`).
#: - the address Stripe posts its events to (`/hooks/stripe/<token>`). The
#:   token picks whose webhook it is, and nothing in an event is read until
#:   its signature is checked against that webhook's own signing secret
#:   (`payments.verify`): an event nobody signed is refused.
#: - the address the meeting library posts "a meeting changed" to
#:   (`/api/hooks/meeting-library`). The library has no sign-in to give: the
#:   HMAC of the raw body with the library's webhook secret is the credential,
#:   checked with a timestamp and a list of signatures already taken, and a
#:   message that fails any of them is refused with 401. All one that passes
#:   can do is make Rouh read that meeting again from the library itself
#:   (`rouh/synapse/meetings.py`).
#:
#: - the address Meta posts WhatsApp messages to (`/hooks/whatsapp`). Meta has no sign-in to give:
#:   the HMAC of the raw body with the WhatsApp app's secret kept in Keys is the credential, and a post
#:   that is not signed with it is refused with 401 before anything in it is read; Meta's GET check of
#:   the address is answered only with the verify token kept there (`rouh/whatsapp_chat.py`). All a
#:   signed message can do is reach the owner's General if it is from their own number, or a case if
#:   it is from a number they linked to a trusted contact.
#:
#: - the address the owner's Mac posts iMessages to (`/hooks/imessage`), from its BlueBubbles server, which
#:   signs nothing: the token Rouh made and put in the address when it registered the webhook is the
#:   credential, checked before the body is read, and a post without it is refused with 401. Even with it, a
#:   post only names a message: Rouh reads that message back from the Mac with the server's password and
#:   uses only what the Mac says (`rouh/imessage_chat.py`), so a post made up elsewhere does nothing.
#:
#: - a phone vendor's webhooks (`/hooks/phone/<vendor>/...`, `rouh/web/calls.py`): each is checked against the
#:   vendor's own signature (Twilio's X-Twilio-Signature, HMAC with the Auth Token kept in Keys) before
#:   anything in it is read, and one that does not check is refused with 403. And the call brain's
#:   OpenAI-compatible endpoint (`/phone/brain/...`), which a vendor calls with the brain's own secret as
#:   its Bearer token, refused with 401 without it. A call reaches only the caller's own profile: a
#:   stranger's call holds nothing private (`rouh/calls/brain.py`).
#:
#: - an invitation to a page shared by email (`/join/<token>`), which is for
#:   somebody who has no account yet: the token in the address is the
#:   credential, and all it can do is make an account for the one address it
#:   was sent to (`rouh/web/guests.py`).
#: - a download link beside one of a task's files (`/files/<token>/<name>`),
#:   because it is pressed inside the task frame, which sends no sign-in. The
#:   token in the address is the credential: signed by this server, for one
#:   account and one file, for half a day, and checked again against the
#:   account and the file when it is used (`rouh/filelinks.py`).
#: - a picture of a page on the canvas (`/pictures/<token>/<path>`), fetched by
#:   the sandboxed frame, which sends no sign-in. The token is the credential:
#:   signed by this server, for one account and one task's pictures, for the
#:   day, and checked again against the account and the file when it is used
#:   (`rouh/picturelinks.py`).
#: - Django's list of common passwords (`/login/common-passwords`), which the
#:   invitation's form and the new-password form tick a rule off against as a
#:   password is typed. It is the same for everybody and public already.
#:
#: - Let's Encrypt's HTTP-01 check (`/.well-known/acme-challenge/<token>`), which comes
#:   through the relay's port 80 with no sign-in to give; it answers only the token a
#:   certificate order of this Rouh's is waiting on, and 404 to anything else
#:   (`rouh/relay.py`).
#: - the link in the QR code that signs the owner in on their phone (`/phone/in`): the
#:   code in it is the credential, made for one account by its owner signed in on the
#:   computer, good once and for ten minutes (`relay.signin_link`).
#:
#: A request that came in through the relay never reaches the first-run pages and their
#: setup code, or the internal addresses, whatever else it carries: they answer it 404
#: (`relay.local_only`), the setup page stays on the computer it runs on.
#: A hosted Rouh (`rouh/hosted.py`) is the one exception: its customer is never on its machine, so its
#: first-run screens answer through the relay, on the setup code or the owner's sign-in.
#:
#: `/internal/` is not on this list because it is not open: its endpoints are
#: for Claude Code's hooks and for the notes a job queues for the person
#: (`rouh/outbox.py`), all from this machine, and are held to
#: `from_this_machine`, which is stricter than a sign-in, not looser.
#: An address that answers to a key rather than a sign-in, and checks the key itself:
#: `/api/task`, where `workspace/bin/task` on Petar's laptop changes a task's status or
#: summary (`rouh/web/taskapi.py`). A request there with no live key is refused by the view.
#: The projector's feed and its pictures (`rouh/web/projector.py`), where a Raspberry Pi behind the person's
#: projector reads their Robot chat on a display key made for it on the setup page; the view checks the key
#: and that it is a display's, and answers a sign-in too, for Preview it here.
#: An apps server's agent (`rouh/web/apps_hosting.py`, `deploy/apps-server/CONTRACT.md`), on the key the
#: server was given when it joined; the view checks it, and answers nothing to a sign-in.
#: rouh.land's nudge that mail waits at the Rouh's own rouhmail.com address (`rouh/web/rouhmail.py`), on the
#: token the Rouh gave it; it carries nothing, and only starts the Rouh taking its mail.
TOKEN_PATHS = frozenset({"/api/task", "/api/projector/feed", "/api/projector/spotify", "/api/projector/live", "/api/projector/image",
                         "/api/projector/picture", "/api/apps/agent", "/api/rouhmail/wake"})

OPEN_PATHS = frozenset({"/shared/in", "/shared/in/back", "/login", "/setup", "/setup/connect", "/setup/you",
                        # A hosted Rouh's Bring back your copy, on the setup code like the two before it.
                        "/setup/restore", "/setup/restore/state", "/phone/in", "/login/forgot",
                        # The owner's link opened on another of this Rouh's addresses: asks whether this
                        # browser is signed in here, and answers only with a one-time code for one of
                        # this Rouh's own addresses (`relay.hop_chain`, `web/relay.phone_hop`).
                        "/phone/hop",
                        "/login/help", "/login/passkey/options", "/login/passkey/verify", "/logout", "/healthz",
                        "/favicon.ico", "/auth/google/callback", "/login/common-passwords",
                        "/api/hooks/meeting-library", "/hooks/whatsapp", "/hooks/imessage",
                        # The projector's wall (`rouh/web/projector.py`): the page alone, the same for
                        # everybody and holding nothing; what it shows comes from its feed, on a key.
                        "/projector",
                        # Its pairing (`rouh/projector.py`, pair_start and pair_take): a code to show and a
                        # secret ticket, and the key for that ticket once the signed-in person typed the code.
                        "/api/projector/pair", "/api/projector/pair/take",
                        # Rouh Link (`rouh/web/link.py`): the Rouh card, at A2A's two addresses, other
                        # Rouhs' locked envelopes, and other agents' A2A messages. Each is checked by
                        # its view: signatures and keys, never a sign-in.
                        "/.well-known/agent-card.json", "/.well-known/agent.json", "/link/in", "/link/a2a",
                        # The phone's one-time address that signs its web view in (`rouh/web/mobile.py`): the
                        # token in it is the credential, made by a signed request, good once for 60 seconds.
                        "/m/enter"})
OPEN_PREFIXES = ("/internal/", "/login/reset/", "/login/link/", "/hooks/gmail/", "/.well-known/acme-challenge/",
                 "/hooks/stripe/",
                 # Rouh Phone: the vendors' signed webhooks and the call brain on its secret (`rouh/web/calls.py`).
                 "/hooks/phone/", "/phone/brain/",
                 # A new apps server's one-line setup and its one call back (`rouh/apps_hosting.py`): the
                 # join code in the address is the credential, made by the signed-in owner, for one server.
                 "/apps/join/",
                 # A run's one question, opened on the phone by its own unguessable address, where
                 # Rouh passes the one program's pages on (`rouh/onebridge.py`, which lets nothing
                 # else of the program's through without a sign-in).
                 "/one/q/",
                 # Rouh for Mac's native first run (`rouh/web/setup_api.py`): every call there
                 # checks the setup code itself, and the relay never lets one through.
                 "/setup/api/",
                 sharing.ROUTE, "/join/", filelinks.ROUTE, picturelinks.ROUTE,
                 # A connect link opened in a browser: a page saying what it is, holding nothing.
                 "/link/join/",
                 # Rouh Mobile's phone (`rouh/web/mobile.py`, task 218): pairing on a one-time secret, and
                 # every other call signed by the phone's own device key, checked by its view.
                 "/api/mobile/")

#: What is open with no sign-in, written down with why: every address (`routes`, as `project/urls.py`
#: spells it) and every file (`files`), and the files a guest's own pages need besides (`guest_files`).
#: The files are let through from here. The addresses are let through by the lists above, and
#: `rouh/selfcheck/signed_out.py` refuses a change that opens one that is not written there, a new
#: address under a prefix that is already open included.
DOORS = json.loads((Path(__file__).resolve().parent.parent / "open_doors.json").read_text(encoding="utf-8"))
OPEN_FILES = frozenset(DOORS["files"])
GUEST_FILES = OPEN_FILES | frozenset(DOORS["guest_files"])


def file_asked(path: str) -> str | None:
    """The front-end file an address names (`assets.asset`, `assets.static_file`, the service
    worker), or None for any other address."""
    if path == "/sw.js":
        return "sw.js"
    if path.startswith("/a/"):
        return path[3:].partition("/")[2]
    if path.startswith("/static/"):
        return path[len("/static/"):]
    return None


#: The sign-ins this gate let in a moment ago: {session key: (until, whether a guest)}. Rouh's page
#: asks for some 150 files as it opens; each asking the database who is there would be 150 more
#: chances to find it busy, and one file missing is a black screen. The page itself has just been
#: through the whole gate, so its files go on that for `PASS_SECONDS`. Only for files.
_PASSES: dict[str, tuple[float, bool]] = {}
PASS_SECONDS = 60.0


def _session_key(request: HttpRequest) -> str:
    return request.COOKIES.get(settings.SESSION_COOKIE_NAME) or ""


def _let_in(request: HttpRequest, guest: bool) -> None:
    key = _session_key(request)
    if not key:
        return
    now = time.monotonic()
    if len(_PASSES) > 500:
        for old in [k for k, (until, _) in _PASSES.items() if until <= now]:
            _PASSES.pop(old, None)
    _PASSES[key] = (now + PASS_SECONDS, guest)


def _passed(request: HttpRequest) -> bool | None:
    """Whether the gate let this sign-in in a moment ago: None when not, else whether it is a guest."""
    until, guest = _PASSES.get(_session_key(request), (0.0, False))
    return guest if until > time.monotonic() else None


def file_refused(status: int = 401) -> HttpResponse:
    return answer({"error": "Sign in to Rouh first.", "sign_in": "/login"}, status=status,
                  headers={"Cache-Control": "no-store"})


async def the_owners(request: HttpRequest) -> bool:
    """Whether somebody whose Rouh this is, not a guest, is signed in: for an open address that says
    more to them (`views.healthz`). False when the database cannot say."""
    passed = _passed(request)
    if passed is not None:
        return not passed
    if not _session_key(request):
        return False
    try:
        user = await request.auser()
        device = request.session.get("mobile_device") if user.is_authenticated else None
        await sync_to_async(dbwork.release)()
        if device:
            from rouh import mobile

            if not await asyncio.to_thread(mobile.session_ok, str(device)):
                return False
    except Exception:  # noqa: BLE001 - no database, nobody known
        return False
    return bool(user.is_authenticated) and not getattr(user, "is_guest", False)


#: Where a guest may go, past the addresses open to everybody. A guest is an
#: account made from an invitation to one shared page, and what it may reach
#: is the pages shared with that address and signing out (`rouh/web/guests.py`):
#: not Rouh, not the socket, not a setting, not anybody's workspace.
GUEST_PATHS = frozenset({"/shared", "/logout"})
GUEST_PREFIXES = ("/shared/",)


def _plain_through_relay(request: HttpRequest) -> str:
    """The https address to send a plain http request through the relay's port 80 to, or "":
    that port is only for Let's Encrypt's check."""
    from rouh import relay

    if request.is_secure() or request.path.startswith(relay.CHALLENGE_PATH) or not relay.through(request):
        return ""
    asked = (request.headers.get("host") or "").split(":")[0].strip().lower()
    held = relay.read()
    base = relay.address(held)
    if base and asked in relay.hostnames(held) and asked != held.get("hostname"):
        # The owner's own name (step 140-13): sent on to https on the same name.
        base = base.replace(f"//{held.get('hostname')}", f"//{asked}", 1)
    if base.startswith("http://"):
        # A test world's stand-in names, served plainly (`relay.origin`): nothing to move to.
        return ""
    return base + request.get_full_path() if base else ""


#: The header the stack's ``edge`` part (Caddy, for the owner's own domain: ``rouh domain``, task
#: 176, step 176-25) sets on everything it passes on. A visitor who sends it too only makes the
#: request be treated as from outside, which is the stricter way.
EDGE_HEADER = "x-rouh-edge"


def edge_domain() -> str:
    """The owner's own domain, when ``rouh domain`` turned one on for this server; else ""."""
    import os

    return os.environ.get("ROUH_DOMAIN", "").strip().lower().rstrip(".")


def through_edge(request: HttpRequest) -> bool:
    """Whether this request came from the internet through the edge part: its mark, or the domain."""
    if EDGE_HEADER in request.headers:
        return True
    own = edge_domain()
    return bool(own) and (request.headers.get("host") or "").split(":")[0].strip().lower() == own


def relay_retired(request: HttpRequest) -> bool:
    """Whether the request came on a relay name this Rouh gave up (`relay.retired_host`)."""
    from rouh import relay

    try:
        return relay.retired_host(request.headers.get("host") or "")
    except Exception:  # noqa: BLE001 - no relay state
        return False


def _local_only_from_outside(request: HttpRequest) -> bool:
    from rouh import relay

    return relay.local_only(request.path) and (relay.through(request) or through_edge(request))


def a_guest_may(path: str) -> bool:
    return path in GUEST_PATHS or path.startswith(GUEST_PREFIXES)


def open_to_everyone(path: str) -> bool:
    return path in OPEN_PATHS or path.startswith(OPEN_PREFIXES)


def next_page(value: str | None) -> str:
    """Where to go once signed in: a plain path on this site, or the start.

    Anything that could leave this site is thrown away rather than repaired, so
    a sign-in link cannot be made to land the person on somebody else's page.
    """
    value = (value or "").strip()
    if (len(value) > 200 or not value.startswith("/") or value.startswith("//")
            or not all(c.isalnum() or c in "/_.-?=&" for c in value)):
        return "/"
    return value


def wants_json(request: HttpRequest) -> bool:
    """Would a refusal here be read by a script rather than shown to a person?

    A page the person typed the address of, or clicked a link to, should end up
    looking at the sign-in form. Everything else - the canvas asking for its
    cards, the paperclip uploading a file, a picture in the transcript - is a
    fetch whose caller wants to be told in JSON what went wrong, not handed a
    page of HTML it will try to parse as an answer.
    """
    if request.method != "GET":
        return True
    if request.path.startswith("/api/"):
        return True
    if request.headers.get("sec-fetch-mode") not in (None, "navigate"):
        return True
    return "text/html" not in (request.headers.get("accept") or "")


def sign_in_first(request: HttpRequest) -> HttpResponse:
    """What an unsigned-in caller gets back."""
    if request.path.startswith(pages.ROUTE):
        # A workspace page is not answered with Rouh's sign-in form, because
        # what asked for it is almost always a sandboxed frame that took itself
        # somewhere, and it carries no sign-in by design. `pages.signed_out_page`
        # hands its own address back to Rouh's page, which is signed in,
        # fetches it and puts it back, so the frame still lands where it meant
        # to. Anything that is not a browser gets the four words.
        if "text/html" in (request.headers.get("accept") or ""):
            response = HttpResponse(pages.signed_out_page(), status=401,
                                    content_type=pages.TYPES[".html"])
        else:
            response = HttpResponse(pages.SIGNED_OUT, status=401, content_type="text/plain")
        for name, value in pages.HEADERS.items():
            response[name] = value
        return response
    if wants_json(request):
        return answer({"error": "Sign in to Rouh first.", "sign_in": "/login"}, status=401)
    where = request.get_full_path()
    back = next_page(where)
    # The whole address, query and all, escaped so that its own "?" and "="
    # cannot be read as more of /login's query string and quietly drop the part
    # of the address that says which page the person asked for.
    return HttpResponseRedirect(
        "/login" + (f"?next={quote(back, safe='/')}" if back != "/" else ""), status=303)


async def shared_sign_in_first(request: HttpRequest) -> HttpResponse:
    """What an unsigned-in caller gets back, where somebody a page or a task was shared with goes:
    on a Connected Rouh rouh.land says who they are (`rouh/landshare.py`); on a Rouh On its own,
    this Rouh's own sign-in, as before (`sign_in_first`)."""
    from rouh import landshare

    if (request.path == "/shared" or request.path.startswith("/shared/")) and not wants_json(request) \
            and await asyncio.to_thread(landshare.ready):
        return HttpResponseRedirect(
            landshare.IN_PATH + "?" + urlencode({"next": request.get_full_path()}), status=303)
    return sign_in_first(request)


def hop_first(request: HttpRequest) -> HttpResponse | None:
    """A page opened here by a browser not signed in here: first asks this Rouh's other addresses
    whether it is signed in on one of them (`relay.hop_chain`), once in `relay.HOP_AGAIN` seconds,
    so its owner opens their own links wherever they signed in (Petar, 7 December 2026). None when
    there is nothing to ask: a fetch, a frame, no other address, or asked already."""
    from rouh import relay

    if request.method != "GET" or wants_json(request) or request.path.startswith(pages.ROUTE) \
            or request.COOKIES.get(relay.HOP_COOKIE):
        return None
    try:
        here = relay.here_origin(request)
        chain = relay.hop_chain(here) if here else []
    except Exception:  # noqa: BLE001 - never in the way of the page itself
        log.exception("hop: the other addresses could not be listed")
        return None
    if not chain:
        return None
    response = HttpResponseRedirect(chain[0] + relay.HOP_PATH + "?" + urlencode(
        {"back": here, "next": next_page(request.get_full_path()), "i": 0}), status=303)
    response.set_cookie(relay.HOP_COOKIE, "1", max_age=relay.HOP_AGAIN, httponly=True, samesite="Lax")
    response["Cache-Control"] = "no-store"
    return response


def guest_refused(request: HttpRequest) -> HttpResponse:
    """What a guest gets anywhere but the pages shared with them.

    A page they typed the address of is the list of what was shared with them,
    which is the whole of what their account is for. Anything a script asked
    for is a refusal in words.
    """
    if wants_json(request):
        return answer({"error": "This account can open the pages shared with it, and "
                                "nothing else."}, status=403)
    return HttpResponseRedirect("/shared", status=303)


def database_busy(request: HttpRequest, exc: BaseException) -> HttpResponse:
    """What a request gets when no database connection was free in time: 503 and when to try
    again, which the page's own readers wait for, instead of a 500 (`rouh/dbwork.py`)."""
    log.warning("%s %s: the database is busy (%s)", request.method, request.path, exc)
    if request.path.startswith("/api/"):
        response = answer({"error": "Rouh is busy for a moment. Try again."}, status=503)
    else:
        response = HttpResponse("Rouh is busy for a moment. Try again.", status=503,
                                content_type="text/plain; charset=utf-8")
    response["Retry-After"] = "2"
    return response


class SignInRequired:
    """The gate, in front of every view.

    Async, because nearly every view here is: a middleware that could only run
    in a thread would hand every request to a thread and back for nothing.
    """

    sync_capable = False
    async_capable = True

    def __init__(self, get_response):
        self.get_response = get_response
        if iscoroutinefunction(self.get_response):
            markcoroutinefunction(self)

    async def __call__(self, request: HttpRequest):
        to_https = _plain_through_relay(request)
        if to_https:
            return HttpResponseRedirect(to_https, status=301)
        if relay_retired(request):
            # A chosen name this Rouh gave up: it stops at once, and sends nobody anywhere (Petar,
            # 7 December 2026: "their old links will immediately stop working with old name").
            return HttpResponse("Nothing answers at this address any more.", status=404,
                                content_type="text/plain; charset=utf-8")
        if _local_only_from_outside(request):
            log.warning("%s %s through the relay, refused: it is for this computer only", request.method, request.path)
            return HttpResponse("Not found", status=404, content_type="text/plain")
        if through_edge(request) and not request.path.startswith("/.well-known/acme-challenge/") \
                and request.path != "/healthz":
            from . import firstrun

            # Nothing of a Rouh is reachable from the internet before it has its owner: the owner is
            # made on the server itself, in the terminal (rouh setup), never through this door.
            if not await asyncio.to_thread(firstrun.has_owner):
                return HttpResponse("This Rouh is not set up yet. Its owner sets it up on the server, with: rouh setup",
                                    status=503, content_type="text/plain")
        wanted = file_asked(request.path)
        if wanted is None and open_to_everyone(request.path):
            if request.path == "/logout":
                _PASSES.pop(_session_key(request), None)
            return await self.get_response(request)
        if wanted is not None:
            passed = _passed(request)
            if wanted in OPEN_FILES or passed is False or (passed and wanted in GUEST_FILES):
                return await self.get_response(request)
        if request.path in TOKEN_PATHS and (request.headers.get("authorization") or "") \
                .lower().startswith("bearer "):
            return await self.get_response(request)
        try:
            user = await request.auser()
        except Exception as exc:
            if dbwork.busy(exc):
                return database_busy(request, exc)
            raise
        # The sign-in was read on this request's own thread; its connection goes
        # back now rather than when the response ends, which for a stream such as
        # Ask AI's answer is minutes later (`rouh/dbwork.py`).
        await sync_to_async(dbwork.release)()
        if not user.is_authenticated:
            log.info("%s %s without a sign-in", request.method, request.path)
            if wanted is not None:
                return file_refused()
            hop = await asyncio.to_thread(hop_first, request)
            if hop is not None:
                return hop
            return await shared_sign_in_first(request)
        request.user = user
        from rouh import landshare

        if not landshare.may_stay(user, request.session):
            # A guest who is rouh.land's comes in only through rouh.land (`rouh/landshare.py`): a
            # sign-in from before, or by any road of this Rouh's own, is ended here.
            from django.contrib.auth import alogout

            await alogout(request)
            return await shared_sign_in_first(request)
        device = request.session.get("mobile_device")
        if device:
            from rouh import mobile

            if not await asyncio.to_thread(mobile.session_ok, str(device)):
                # A sign-in made for a phone that was removed on the Devices page ends with it (task 218).
                from django.contrib.auth import alogout

                log.info("%s %s: its phone %s was removed, so its sign-in ends", request.method, request.path, device)
                await alogout(request)
                return await shared_sign_in_first(request)
        self._renew(request)
        guest = bool(getattr(user, "is_guest", False))
        _let_in(request, guest)
        if wanted is not None:
            return file_refused(403) if guest and wanted not in GUEST_FILES else await self.get_response(request)
        if guest and not a_guest_may(request.path):
            return guest_refused(request)
        return await self.get_response(request)

    def process_exception(self, request: HttpRequest, exception: Exception):
        """A view that could not get a database connection in time answers 503, not 500."""
        if dbwork.busy(exception):
            return database_busy(request, exception)
        return None

    @staticmethod
    def _renew(request: HttpRequest) -> None:
        """Push the end of a sign-in back, once a day, while it is being used.

        Somebody who uses Rouh every day is never signed out; a browser left
        somewhere stops working thirty days after it was last used. Once a day
        rather than on every request, because renewing writes the session row
        and sends the cookie again, and a page asks for a great many things.
        """
        session = request.session
        now = time.time()
        last = session.get("renewed_at") or 0
        if now - float(last) >= accounts.RENEW_AFTER:
            session["renewed_at"] = now          # marks it modified: saved, cookie re-sent


#: HSTS (Strict-Transport-Security: the header that tells a browser to use only https for this
#: name from now on), for a year. Never includeSubDomains or preload: an owner's own domain may
#: have other sites under it that are not Rouh's to decide for.
HSTS = "max-age=31536000"


class SecureCookiesWhenHttps:
    """Mark every cookie Secure, and say HSTS, when the browser came over https, and only then.

    The site is https everywhere a browser reaches it, through nginx. What
    reaches Rouh over plain http is this machine: the hooks, the health check,
    a laptop, the browser environment. A cookie marked Secure on plain http is
    a cookie the browser throws away, which is a sign-in that never sticks, so
    the flag follows the request rather than being set for everybody.

    HSTS follows it the same way (Petar, 25 November 2026, task 98 gap G6): a browser that has
    once reached Rouh over https never again tries the name over plain http, where a sign-in could
    be read or changed on the way. A browser ignores the header on plain http and on a bare
    address such as 127.0.0.1, so the machine's own http is untouched.
    """

    sync_capable = True
    async_capable = True

    def __init__(self, get_response):
        self.get_response = get_response
        self._async = iscoroutinefunction(self.get_response)
        if self._async:
            markcoroutinefunction(self)

    def __call__(self, request):
        if self._async:
            return self._acall(request)
        return self._mark(request, self.get_response(request))

    async def _acall(self, request):
        return self._mark(request, await self.get_response(request))

    @staticmethod
    def _mark(request, response):
        if request.is_secure():
            for morsel in response.cookies.values():
                morsel["secure"] = True
            if "Strict-Transport-Security" not in response:
                response["Strict-Transport-Security"] = HSTS
        return response


def unknown_address(request: HttpRequest) -> str:
    """The name a write was posted from when this Rouh was never told it, such as a tunnel's
    (irena.example.test through Cloudflare to 127.0.0.1:8420); "" otherwise. A reload cannot
    help that, so the refusal says what can: ROUH_PUBLIC_HOSTS in the settings file."""
    from urllib.parse import urlsplit

    from django.conf import settings
    from django.utils.http import is_same_domain

    origin = request.headers.get("Origin", "")
    name = (urlsplit(origin).hostname or "").lower() if origin and origin != "null" else ""
    if not name or any(is_same_domain(name, host) for host in settings.ALLOWED_HOSTS):
        return ""
    return name


def csrf_failure(request: HttpRequest, reason: str = "") -> HttpResponse:
    """A write without the page's token. Said in JSON to a script, plainly to a person."""
    log.warning("refused a %s to %s from %s: %s", request.method, request.path,
                client_ip(request), reason)
    name = unknown_address(request)
    said = (f"This Rouh has not been told it is reached at {name}, so it refused that. "
            f"Add ROUH_PUBLIC_HOSTS={name} to its settings file, or open it on its own machine."
            if name else "")
    if request.headers.get("sec-fetch-mode") == "navigate" and not request.path.startswith("/api/"):
        # A form a person sent, such as the first run's: a page, not JSON.
        from django.shortcuts import render

        return render(request, "rouh/refused.html", {
            "said": said or "That did not come from Rouh's own page, so it was refused. "
                            "Go back, reload the page and try again.",
            "back": request.path,
        }, status=403)
    if wants_json(request):
        return answer({"error": said or "That request did not come from Rouh's own page, so it "
                                        "was refused. Reload the page and try again."}, status=403)
    return HttpResponse(said or "That did not come from Rouh's own page, so it was refused. "
                                "Go back, reload the page and try again.",
                        status=403, content_type="text/plain; charset=utf-8")
