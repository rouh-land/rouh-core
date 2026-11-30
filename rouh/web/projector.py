"""The projector's addresses (`rouh/projector.py`).

    GET  /projector                  the wall: the Robot chat full screen. Holds nothing of anybody's: what it
                                     shows comes from the feed, with the Pi's key or the person's sign-in
    GET  /api/projector/feed         the newest card, what was heard and said; a display key or a sign-in
    GET  /api/projector/image?src=   a picture on that card, fetched by Rouh, for the same two
    GET  /api/projector/picture?id=  a picture Rouh drew in the Robot chat, no bigger than the wall, the same two
    GET  /api/projector/spotify      the owner's Spotify token for the home speaker the wall plays as (Spotify's
                                     Web Playback SDK, the end of `projector.js`); the same two
    GET  /api/projector/live?since=  the voice's live view (`rouh/walllive.py`): what is on now and every event
                                     after `since`, held open up to 12 s until there is one; the same two
    GET  /projector/setup            the setup page, signed in
    GET  /api/projector/state        whether a projector is set up and when it was last seen, signed in
    POST /api/projector/setup-file   {origin}: a new key for the projector, ending the old one, in its setup
                                     file, signed in
    POST /api/projector/off          end the projector's key, signed in
    POST /api/projector/pair         a wall with no key: a code to show and a secret ticket to keep, no sign-in
    POST /api/projector/pair/take    {ticket}: the key once the person has typed the code, no sign-in
    POST /api/projector/pair/claim   {code}: the code the wall shows, signed in: makes the projector's key

The feed and the picture answer to `Authorization: Bearer <display key>` (`rouh/web/gate.py`, TOKEN_PATHS),
and to nothing else that is not a sign-in: a voice device's key, a revoked key or an account that is gone is
told to set the projector up.
"""
from __future__ import annotations

import asyncio
import logging

from django.http import HttpRequest, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.middleware.csrf import get_token
from django.shortcuts import render

from .common import answer, body_of, only, refuse, who

log = logging.getLogger("rouh.web.projector")
NO_STORE = {"Cache-Control": "no-store"}
NOT_SET_UP = "This projector is not set up, or it was turned off."


def _display(request: HttpRequest) -> str | None:
    """The user id of the person whose projector this is, from a display key or a sign-in, or None."""
    from rouh import devices

    header = request.headers.get("authorization") or ""
    if header[:7].lower() == "bearer ":
        rec = devices.who(header[7:].strip(), strict=True)
        if rec is None or rec.get("kind") != "display":
            return None
        from rouh.models import User

        account = User.objects.filter(pk=rec["user_id"], org_id=rec["org_id"], is_active=True).first()
        if account is None or getattr(account, "is_guest", False):
            return None
        from rouh import projector

        projector.saw(rec["user_id"])
        return str(rec["user_id"])
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False) or getattr(user, "is_guest", False):
        return None
    me = who(request)
    return str(me.user_id) if me is not None else None


@only("GET")
async def wall(request: HttpRequest):
    response = render(request, "rouh/projector.html", {})
    response["Cache-Control"] = "no-store"
    return response


def _display_owner(request: HttpRequest) -> tuple[str, str] | None:
    """The user id and organisation of the person whose projector this is, as `_display`, or None."""
    from rouh import devices

    header = request.headers.get("authorization") or ""
    if header[:7].lower() == "bearer ":
        rec = devices.who(header[7:].strip(), strict=True)
        if rec is None or rec.get("kind") != "display":
            return None
        from rouh.models import User

        account = User.objects.filter(pk=rec["user_id"], org_id=rec["org_id"], is_active=True).first()
        if account is None or getattr(account, "is_guest", False):
            return None
        return str(rec["user_id"]), str(rec["org_id"])
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False) or getattr(user, "is_guest", False):
        return None
    me = who(request)
    return (str(me.user_id), str(me.org_id)) if me is not None else None


@only("GET")
async def spotify(request: HttpRequest):
    """The token the wall's browser plays the owner's Spotify with, as the home speaker (`rouh/spotify.py`)."""
    from rouh import spotify as sp

    try:
        owner = await asyncio.to_thread(_display_owner, request)
    except Exception:  # noqa: BLE001 - the key could not be checked just now
        return refuse("Rouh is busy for a moment; asking again.", 503, retry=True)
    if owner is None:
        return refuse(NOT_SET_UP, 401)
    try:
        got = await asyncio.to_thread(sp.player_token, *owner)
    except (sp.Lapsed, sp.NotSetUp):
        got = {"connected": False}
    except sp.SpotifyError as exc:
        return refuse(str(exc), 502, retry=True)
    return answer(got, headers=NO_STORE)


@only("GET")
async def feed(request: HttpRequest):
    from rouh import projector

    try:
        user_id = await asyncio.to_thread(_display, request)
    except Exception:  # noqa: BLE001 - the key could not be checked just now (Rouh starting, the database away)
        log.warning("the projector's key could not be checked just now; the wall keeps it and asks again")
        return refuse("Rouh is busy for a moment; asking again.", 503, retry=True)
    if user_id is None:
        # `forget`: only now, when Rouh has read the key and it is unknown or turned off, does the wall drop the
        # key it keeps and show a pairing code. Anything else (a restart, a 502 on the way) keeps it (200-05).
        return refuse(NOT_SET_UP, 401, set_up=False, forget=True)
    got = await asyncio.to_thread(projector.feed, user_id)
    return answer(got, headers=NO_STORE)


#: A display key read lately, kept a short while: the live view asks several times a second, and each time
#: the database would be asked whose key it is. A key turned off is refused within `KEY_FOR` seconds.
KEY_FOR = 20.0
_keys: dict[str, tuple[float, str]] = {}


def _display_soon(request: HttpRequest) -> str | None:
    import hashlib
    import time

    header = request.headers.get("authorization") or ""
    if header[:7].lower() != "bearer ":
        return _display(request)
    mark = hashlib.sha256(header.encode()).hexdigest()
    got = _keys.get(mark)
    if got is not None and time.monotonic() - got[0] < KEY_FOR:
        return got[1]
    user_id = _display(request)
    if user_id is None:
        _keys.pop(mark, None)
        return None
    if len(_keys) > 64:
        _keys.clear()
    _keys[mark] = (time.monotonic(), user_id)
    return user_id


@only("GET")
async def live(request: HttpRequest):
    """The voice's live view for the wall (task 200, step 200-09): held open until something happens."""
    from rouh import projector, walllive

    try:
        user_id = await asyncio.to_thread(_display_soon, request)
    except Exception:  # noqa: BLE001 - the key could not be checked just now
        return refuse("Rouh is busy for a moment; asking again.", 503, retry=True)
    if user_id is None:
        return refuse(NOT_SET_UP, 401, set_up=False)
    try:
        since = int(request.GET.get("since") or 0)
    except ValueError:
        since = 0
    try:
        most = float(request.GET.get("wait") or walllive.WAIT_S)
    except ValueError:
        most = walllive.WAIT_S
    got = await walllive.wait(user_id, since, most)
    got["view"] = await asyncio.to_thread(projector.view_of, user_id)
    return answer(got, headers=NO_STORE)


@only("GET")
async def image(request: HttpRequest):
    from rouh import picture

    try:
        user_id = await asyncio.to_thread(_display, request)
    except Exception:  # noqa: BLE001 - the key could not be checked just now
        return refuse("Rouh is busy for a moment.", 503, retry=True)
    if user_id is None:
        return refuse(NOT_SET_UP, 401, set_up=False)
    try:
        body, media = await picture.fetch(request.GET.get("src", ""))
    except picture.Refused as exc:
        return refuse(str(exc), 400)
    except picture.Unreadable as exc:
        return refuse(str(exc), 502)
    response = HttpResponse(body, content_type=media)
    for name, value in dict(picture.ANSWER_HEADERS).items():
        response[name] = value
    return response


@only("GET")
async def picture(request: HttpRequest):
    """A picture Rouh drew in this person's Robot chat, made no bigger than the wall (`projector.picture_file`)."""
    from rouh import projector

    try:
        user_id = await asyncio.to_thread(_display, request)
    except Exception:  # noqa: BLE001 - the key could not be checked just now
        return refuse("Rouh is busy for a moment.", 503, retry=True)
    if user_id is None:
        return refuse(NOT_SET_UP, 401, set_up=False)
    got = await asyncio.to_thread(projector.picture_file, user_id, str(request.GET.get("id") or "")[:80])
    if got is None:
        return refuse("not found", 404)
    body, media = got
    response = HttpResponse(body, content_type=media)
    response["Cache-Control"] = "private, max-age=86400"
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "no-referrer"
    return response


def _me(request: HttpRequest):
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False) or getattr(user, "is_guest", False):
        return None
    return who(request)


@only("GET")
async def setup(request: HttpRequest):
    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    get_token(request)  # the page's two writes carry Django's token (`csrf.js`)
    from rouh import robotchat

    response = render(request, "rouh/projector_setup.html", {"robot_chat": robotchat.chat_id_for(me)})
    response["Cache-Control"] = "no-store"
    return response


@only("GET")
async def state(request: HttpRequest):
    from rouh import projector

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    got = await asyncio.to_thread(projector.state, str(me.user_id), str(me.org_id))
    return answer(got, headers=NO_STORE)


@only("POST")
async def setup_file(request: HttpRequest):
    from rouh import projector

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    origin = str(body_of(request).get("origin") or "").strip() or f"{request.scheme}://{request.get_host()}"
    try:
        text = await asyncio.to_thread(projector.make, str(me.user_id), str(me.org_id), origin)
    except ValueError as exc:
        return refuse(str(exc), 422)
    log.info("a projector setup file was made for user %s", me.user_id)
    return answer({"ok": True, "file": text}, headers=NO_STORE)


@only("POST")
async def off(request: HttpRequest):
    from rouh import projector

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    ended = await asyncio.to_thread(projector.turn_off, str(me.user_id), str(me.org_id))
    return answer({"ok": True, "ended": ended}, headers=NO_STORE)


# The wall itself, with no key and no sign-in, asks for a pairing and collects its key: nothing of anybody's
# is in either answer but the key made for that ticket, and that only after the person typed the code.
@csrf_exempt
@only("POST")
async def pair(request: HttpRequest):
    from rouh import projector

    return answer(await asyncio.to_thread(projector.pair_start), headers=NO_STORE)


@csrf_exempt
@only("POST")
async def pair_take(request: HttpRequest):
    from rouh import projector

    ticket = str(body_of(request).get("ticket") or "")[:200]
    if not ticket:
        return refuse("No ticket.", 400)
    return answer(await asyncio.to_thread(projector.pair_take, ticket), headers=NO_STORE)


@only("POST")
async def pair_claim(request: HttpRequest):
    from rouh import projector

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    code = str(body_of(request).get("code") or "")[:40]
    try:
        ok = await asyncio.to_thread(projector.pair_claim, str(me.user_id), str(me.org_id), code)
    except PermissionError as exc:
        return refuse(str(exc), 429)
    if not ok:
        return refuse("That code is not on any projector now. Check the wall and type it again.", 404)
    return answer({"ok": True}, headers=NO_STORE)
