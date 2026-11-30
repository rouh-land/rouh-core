"""The Music page's routes, at /music (`musicpage.js`, `rouh/spotify.py`).

    GET  /api/music              the steps to connect, or what is playing, where, the speakers, Liked Songs
    POST /api/music              one press: {action, ...} (`spotify.press`); what it did in a line, and its undo
    GET  /api/music/queue        what is playing and what plays next
    GET  /api/music/search?q=    up to 10 songs, albums, artists and playlists
    GET  /api/music/playlists    the person's playlists
    GET  /api/music/playlist?id= one playlist's songs
    GET  /api/music/cover?u=     one cover, fetched from Spotify's picture hosts only, so the page asks no other site
    POST /api/music/app          {client_id}: an administrator keeps the organisation's Spotify app
    POST /api/music/disconnect   forget this person's Spotify sign-in
    GET  /auth/spotify/start     off to Spotify's own sign-in, with PKCE
    GET  /auth/spotify/callback  back from it: tokens kept, sealed

Each is the signed-in person's own Spotify, by their organisation and them; there is no other. The state and the
PKCE verifier of a sign-in are kept in the browser's own session, so it can be finished only in the browser that
started it, by the person who started it, once, within `spotify.STATE_LIFE`.
"""
from __future__ import annotations

import asyncio
import logging
import time
import urllib.parse

from django.http import HttpRequest, HttpResponse, HttpResponseRedirect

from .clock import _signed_in, their_clock
from .common import answer, body_of, only, public_base, refuse
from .google import Meter

log = logging.getLogger("rouh.web.music")
NO_STORE = {"Cache-Control": "no-store"}
SESSION_KEY = "spotify_consent"
#: Presses in a minute, per person: a volume slider dragged sends a few a second.
presses = Meter(240, 60.0)
signins = Meter()
TOO_MANY = "That is too many attempts. Wait a minute."


async def _me(request):
    return await asyncio.to_thread(_signed_in, request)


def _back(said: str = "", *, bad: bool = False) -> HttpResponseRedirect:
    from rouh import spotify

    q = urllib.parse.urlencode({"spotify": "error" if bad else "said", "say": said[:400]}) if said else ""
    return HttpResponseRedirect(spotify.PAGE + ("?" + q if q else ""), status=303)


def _not_here(exc) -> dict:
    from rouh import spotify

    return {"connected": False, "lapsed": isinstance(exc, spotify.Lapsed), "said": str(exc)}


async def _guarded(request, work):
    """Run one Spotify call for the signed-in person, every refusal said in a line."""
    from rouh import spotify

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    try:
        got = await asyncio.to_thread(work, me)
    except (spotify.NotSetUp, spotify.Lapsed) as exc:
        return refuse(str(exc), 409, **_not_here(exc))
    except spotify.Refused as exc:
        return refuse(str(exc), 400)
    except spotify.SpotifyError as exc:
        return refuse(str(exc), 502)
    except Exception:  # noqa: BLE001
        log.exception("music: a Spotify call failed")
        return refuse("That did not reach Spotify. Try again.", 500)
    return answer(got, headers=NO_STORE)


@only("GET", "POST")
@their_clock
async def music(request: HttpRequest):
    from rouh import spotify

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if request.method == "POST":
        if presses.too_many("press:" + str(me.user_id)):
            return refuse("That is a lot of presses at once. Wait a moment.", 429)
        body = body_of(request)
        return await _guarded(request, lambda who: spotify.press(spotify.usable(who), body))
    base = public_base(request)
    try:
        got = await asyncio.to_thread(spotify.public, me, base)
    except (spotify.NotSetUp, spotify.Lapsed) as exc:
        app = await asyncio.to_thread(spotify.app_of, me.org_id)
        got = {**_not_here(exc), "setup": {"client_id": app.client_id if app else "",
                                           "redirect": spotify.callback_url(base), "can_set": spotify.can_set(me)}}
    except spotify.SpotifyError as exc:
        return refuse(str(exc), 502)
    except Exception:  # noqa: BLE001
        log.exception("music: reading Spotify failed")
        return refuse("Spotify could not be read. Rouh will try again.", 500)
    return answer(got, headers=NO_STORE)


@only("GET")
async def queue(request: HttpRequest):
    from rouh import spotify

    return await _guarded(request, lambda who: spotify.queue(spotify.usable(who)))


@only("GET")
async def search(request: HttpRequest):
    from rouh import spotify

    q = request.GET.get("q") or ""
    return await _guarded(request, lambda who: spotify.search(spotify.usable(who), q))


@only("GET")
async def playlists(request: HttpRequest):
    from rouh import spotify

    return await _guarded(request, lambda who: {"items": spotify.playlists(spotify.usable(who))})


@only("GET")
async def playlist(request: HttpRequest):
    from rouh import spotify

    pid = request.GET.get("id") or ""
    return await _guarded(request, lambda who: spotify.playlist(spotify.usable(who), pid))


@only("GET")
async def cover(request: HttpRequest):
    from rouh import spotify

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    try:
        kind, data = await asyncio.to_thread(spotify.cover, request.GET.get("u") or "")
    except spotify.Refused as exc:
        return refuse(str(exc), 400)
    except spotify.SpotifyError as exc:
        return refuse(str(exc), 502)
    r = HttpResponse(data, content_type=kind)
    r["Cache-Control"] = "private, max-age=86400"
    return r


@only("POST")
@their_clock
async def save_app(request: HttpRequest):
    from rouh import spotify

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)
    try:
        await asyncio.to_thread(spotify.save_app, me, body.get("client_id") or "")
    except spotify.Refused as exc:
        return refuse(str(exc), 400)
    got = await asyncio.to_thread(spotify.public, me, public_base(request))
    return answer({"ok": True, "said": "Saved. Now press Connect Spotify.", **got}, headers=NO_STORE)


@only("POST")
async def disconnect(request: HttpRequest):
    from rouh import spotify

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if signins.too_many("disconnect:" + str(me.user_id)):
        return refuse(TOO_MANY, 429)
    await asyncio.to_thread(spotify.disconnect, me)
    return answer({"ok": True, "said": "Rouh has forgotten your Spotify sign-in. To take Rouh off your Spotify "
                                       "account too, remove it under Apps in your Spotify account settings."},
                  headers=NO_STORE)


@only("GET")
async def start(request: HttpRequest):
    """Off to Spotify's own sign-in page, with a state and a PKCE verifier of this browser's own."""
    from rouh import spotify

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if signins.too_many("start:" + str(me.user_id)):
        return _back(TOO_MANY, bad=True)
    app = await asyncio.to_thread(spotify.app_of, me.org_id)
    if app is None or not app.client_id:
        return _back("The Spotify app is not set up yet: its Client ID comes first.", bad=True)
    state, verifier = spotify.new_state(), spotify.new_verifier()
    await request.session.aset(SESSION_KEY, {"state": state, "verifier": verifier, "user_id": str(me.user_id),
                                             "org_id": str(me.org_id), "at": time.time()})
    return HttpResponseRedirect(spotify.consent_url(app, state, verifier, public_base(request)), status=303)


@only("GET")
async def callback(request: HttpRequest):
    """Back from Spotify: the state checked and spent, the code changed for tokens."""
    from rouh import spotify

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if signins.too_many("callback:" + str(me.user_id)):
        return _back(TOO_MANY, bad=True)
    issued = await request.session.apop(SESSION_KEY, None) or {}
    state = request.GET.get("state") or ""
    if not state or state != issued.get("state") or time.time() - float(issued.get("at") or 0) > spotify.STATE_LIFE:
        return _back("That Spotify sign-in was not started here, or took too long, so it was not used.", bad=True)
    if issued.get("user_id") != str(me.user_id) or issued.get("org_id") != str(me.org_id):
        return _back("That Spotify sign-in was started by somebody else, so it was refused.", bad=True)
    refused = request.GET.get("error") or ""
    if refused:
        return _back("You did not give Rouh permission, so nothing was connected." if refused == "access_denied"
                     else "Spotify refused the sign-in, so nothing was connected.", bad=True)
    code = request.GET.get("code") or ""
    if not code:
        return _back("Spotify came back without a sign-in code. Press Connect again.", bad=True)
    try:
        conn = await asyncio.to_thread(spotify.finish, me, code, issued.get("verifier") or "", public_base(request))
    except spotify.Lapsed:
        return _back("Spotify did not accept that sign-in. Check the app's Client ID and Redirect URI, then press "
                     "Connect again.", bad=True)
    except (spotify.NotSetUp, spotify.SpotifyError) as exc:
        return _back(str(exc), bad=True)
    except Exception:  # noqa: BLE001
        log.exception("spotify: finishing the sign-in failed")
        return _back("The sign-in with Spotify did not finish. Press Connect again.", bad=True)
    return _back(f"Connected to Spotify as {conn.account_name or 'you'}.")
