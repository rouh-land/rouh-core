"""Spotify through its Web API: the sign-in, what is playing, and every control the Music page and the voice use.

Petar, 30 November 2026: "okay build whatever you think makes sense. I have premium. let's go. I want to see it
working and then I will customize the UI". Spotify never hands over the songs; it lets an app *control* a
Premium account's playback on any Spotify Connect device. So three parts:

* **The speaker.** "Rouh" is the projector's wall itself: the Raspberry Pi behind the projector runs Spotify's
  own Web Playback SDK in the wall's browser (the home speaker at the end of `projector.js`, `player_token`), and its sound goes to the
  projector over HDMI. It was librespot (the open-source receiver) until the evening it was built: Spotify
  refuses librespot the key to every song for accounts like the owner's (librespot issue 1649), so it is off
  (`deploy/spotify-receiver/README.md`).
* **The remote, here.** The organisation's Spotify developer app (Development Mode: its owner needs Premium and
  up to five allowlisted people may use it) is only its Client ID: the sign-in is Authorization Code with PKCE,
  which needs no client secret. Connect sends the person to Spotify's own page (`consent_url`), which comes back
  to `/auth/spotify/callback`; the code is changed for an access token (an hour) and a refresh token, both
  sealed (`encryption.SecretBox`). The access token is renewed a few minutes before it ends and once more if
  Spotify refuses it; a refused renewal marks the connection lapsed (`lapse`), which the page and the tool say.
* **What is asked.** Only endpoints a Development Mode app still has after Spotify's February 2026 changes:
  the player (state, devices, play, pause, next, previous, seek, volume, shuffle, repeat, transfer, queue),
  search (at most 10 of each kind), the person's playlists (`/me/playlists`, items at `/playlists/{id}/items`,
  made at `POST /me/playlists`) and the library (`/me/library`, `/me/library/contains`). Recommendations,
  related artists and audio features are closed to new apps and are not used.

A play with no device playing goes to the home speaker when Spotify lists it, else the device that played
last, else the first one listed (`_wake`). Covers come through Rouh (`cover`), so the page asks no other site.

`ROUH_SPOTIFY_API` and `ROUH_SPOTIFY_ACCOUNTS` point every call at a stand-in (`rouh/testing/fake_spotify.py`);
`ROUH_SPOTIFY_SIGN_IN` is the sign-in page alone, for a stand-in the browser reaches at another address.
"""
from __future__ import annotations

import base64
import difflib
import hashlib
import logging
import os
import re
import secrets
import threading
import time
import urllib.parse
from collections import OrderedDict

from .encryption import box as _box

log = logging.getLogger("rouh.spotify")

API = os.environ.get("ROUH_SPOTIFY_API", "https://api.spotify.com/v1").rstrip("/")
ACCOUNTS = os.environ.get("ROUH_SPOTIFY_ACCOUNTS", "https://accounts.spotify.com").rstrip("/")
SIGN_IN = os.environ.get("ROUH_SPOTIFY_SIGN_IN", ACCOUNTS).rstrip("/")
PAGE = "/music"
CALLBACK = "/auth/spotify/callback"
SCOPES = ("user-read-playback-state user-modify-playback-state user-read-currently-playing user-read-private user-read-email "
          "playlist-read-private playlist-read-collaborative playlist-modify-private playlist-modify-public "
          "user-library-read user-library-modify user-follow-read user-follow-modify streaming")
TIMEOUT = 15
RENEW_BEFORE = 300.0
STATE_LIFE = 900.0
#: Search gives at most 10 of each kind since February 2026.
SEARCH_MOST = 10
#: Waits after a 429 when Spotify does not say how long; then it gives up.
RETRIES = (1.0, 2.0, 4.0)
RETRY_MOST = 12.0
LOGGED = 300
REACHED_EVERY = 60.0
LAPSED = "Spotify would no longer renew Rouh's sign-in."
HOME = "Rouh"
#: Where a cover may come from: Spotify's own picture hosts, and a stand-in's in a test world.
COVER_HOSTS = (".scdn.co", ".spotifycdn.com")
COVER_MOST = 2_500_000
COVERS_KEPT = 300


class Refused(ValueError):
    """Something asked that cannot be done, said for the person."""


class NotSetUp(LookupError):
    """No Spotify app for this organisation, or no connection for this person."""


class Lapsed(RuntimeError):
    """The sign-in cannot be renewed."""


class SpotifyError(Exception):
    """A call Spotify refused or never answered, with a sentence that can be said."""


class NoDevice(SpotifyError):
    """Nothing to play on: no Spotify Connect device is on."""


class NotPremium(SpotifyError):
    """Spotify refused a control because the account is not Premium."""


# --- the rows -------------------------------------------------------------------------------------

def _models():
    from .models import SpotifyApp, SpotifyConnection

    return SpotifyApp, SpotifyConnection


def app_of(org_id: str):
    return _models()[0].objects.filter(org_id=str(org_id)).first() if org_id else None


def connection(user_id: str, org_id: str):
    """This person's Spotify connection, or None. Both ids, always."""
    if not (user_id and org_id):
        return None
    return _models()[1].objects.filter(user_id=str(user_id), org_id=str(org_id)).first()


def _set(conn, **fields) -> None:
    fields["updated_at"] = time.time()
    _models()[1].objects.filter(id=conn.id, user_id=conn.user_id, org_id=conn.org_id).update(**fields)
    for k, v in fields.items():
        setattr(conn, k, v)


def lapse(conn, why: str = LAPSED) -> None:
    _set(conn, lapsed_at=time.time(), lapsed_said=why)
    log.info("spotify: connection %s for user %s lapsed", conn.id, conn.user_id)


def lapsed_line(why: str = "") -> str:
    return f"Spotify needs connecting again: {why or LAPSED} ‹Owner› presses Connect again on the Music page ({PAGE})."


# --- the app --------------------------------------------------------------------------------------

_CLIENT_ID = re.compile(r"^[A-Za-z0-9]{16,64}$")


def can_set(who) -> bool:
    return bool(getattr(who, "is_admin", False))


def save_app(who, client_id: str) -> None:
    """Keep the organisation's Spotify app's Client ID (not a secret: the sign-in is PKCE)."""
    if not can_set(who):
        raise Refused("Only an administrator of this organisation sets up the Spotify app.")
    client_id = str(client_id or "").strip()
    if not _CLIENT_ID.match(client_id):
        raise Refused("That does not look like a Spotify Client ID: it is 32 letters and numbers, on the app's "
                      "page at developer.spotify.com. Nothing was saved.")
    model = _models()[0]
    row = app_of(who.org_id)
    fields = {"client_id": client_id, "saved_by": str(who.user_id), "saved_at": time.time()}
    if row is None:
        model.objects.create(org_id=str(who.org_id), **fields)
    else:
        model.objects.filter(id=row.id, org_id=str(who.org_id)).update(**fields)
    log.info("spotify: app saved for org %s by user %s", who.org_id, who.user_id)


# --- the sign-in ----------------------------------------------------------------------------------

def callback_url(base: str) -> str:
    return base.rstrip("/") + CALLBACK


def new_state() -> str:
    return secrets.token_urlsafe(24)


def new_verifier() -> str:
    return secrets.token_urlsafe(64)[:96]


def challenge_of(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def consent_url(app, state: str, verifier: str, base: str) -> str:
    q = {"client_id": app.client_id, "response_type": "code", "redirect_uri": callback_url(base), "state": state,
         "scope": SCOPES, "code_challenge_method": "S256", "code_challenge": challenge_of(verifier)}
    return f"{SIGN_IN}/authorize?" + urllib.parse.urlencode(q)


def _failed(method: str, path: str, status, said: str, secret: tuple = ()) -> None:
    said = str(said or "")
    for value in secret:
        if value and len(value) >= 6:
            said = said.replace(value, "[hidden]")
    log.warning("spotify: %s %s failed: %s %s", method, path, status, " ".join(said.split())[:LOGGED])


def _token_call(form: dict) -> dict:
    import httpx

    try:
        r = httpx.post(f"{ACCOUNTS}/api/token", data=form, timeout=TIMEOUT, headers={"Accept": "application/json"})
    except httpx.HTTPError as exc:
        _failed("POST", "/api/token", type(exc).__name__, "")
        raise SpotifyError(f"Spotify's sign-in could not be reached ({type(exc).__name__}).") from None
    if r.status_code >= 300:
        _failed("POST", "/api/token", r.status_code, r.text, (form.get("code", ""), form.get("refresh_token", "")))
    if r.status_code in (400, 401, 403):
        try:
            error = str(r.json().get("error_description") or r.json().get("error") or r.status_code)
        except ValueError:
            error = str(r.status_code)
        raise Lapsed(error)
    if r.status_code >= 300:
        raise SpotifyError(f"Spotify's sign-in answered HTTP {r.status_code}.")
    try:
        got = r.json()
    except ValueError:
        raise SpotifyError("Spotify's sign-in answered with something that is not JSON.") from None
    if not isinstance(got, dict) or not got.get("access_token"):
        raise SpotifyError("Spotify's sign-in answered without an access token.")
    return got


def _token_fields(got: dict, now: float) -> dict:
    try:
        life = float(got.get("expires_in") or 3600)
    except (TypeError, ValueError):
        life = 3600.0
    out = {"access_sealed": _box().seal(str(got["access_token"])), "access_expires_at": now + life,
           "refreshed_at": now}
    if got.get("refresh_token"):
        out["refresh_sealed"] = _box().seal(str(got["refresh_token"]))
    if got.get("scope"):
        out["scopes"] = str(got["scope"])[:2000]
    return out


def finish(who, code: str, verifier: str, base: str):
    """Back from Spotify: the code changed for tokens, the account read, the connection kept."""
    app = app_of(who.org_id)
    if app is None or not app.client_id:
        raise NotSetUp("The Spotify app is not set up yet: its Client ID comes first.")
    got = _token_call({"grant_type": "authorization_code", "code": code, "redirect_uri": callback_url(base),
                       "client_id": app.client_id, "code_verifier": verifier})
    now = time.time()
    fields = _token_fields(got, now)
    fields.update(connected_at=now, lapsed_at=0, lapsed_said="", updated_at=now)
    model = _models()[1]
    conn = connection(who.user_id, who.org_id)
    if conn is None:
        conn = model.objects.create(org_id=str(who.org_id), user_id=str(who.user_id), made_at=now, **fields)
    else:
        _set(conn, **fields)
    me = Spotify(conn).call("GET", "/me") or {}
    _set(conn, account_name=str(me.get("display_name") or me.get("id") or "")[:200],
         account_id=str(me.get("id") or "")[:200], product=str(me.get("product") or "")[:40])
    log.info("spotify: connected for user %s (%s)", who.user_id, conn.product or "plan not said")
    return conn


_LOCKS: dict[int, threading.Lock] = {}
_LOCKS_LOCK = threading.Lock()


def _lock(conn_id: int) -> threading.Lock:
    with _LOCKS_LOCK:
        return _LOCKS.setdefault(conn_id, threading.Lock())


def refresh(conn, *, force: bool = False):
    """Renew the access token, once even when several calls want it at the same moment; the row is read
    again inside the lock, since Spotify may replace the refresh token and an old one must not be used."""
    with _lock(conn.id):
        fresh = connection(conn.user_id, conn.org_id)
        if fresh is None or not fresh.refresh_sealed:
            raise NotSetUp("Spotify is not connected.")
        if fresh.lapsed_at:
            raise Lapsed(lapsed_line(fresh.lapsed_said))
        if fresh.access_sealed != conn.access_sealed or (
                not force and fresh.access_expires_at - time.time() > RENEW_BEFORE):
            return fresh
        app = app_of(fresh.org_id)
        if app is None or not app.client_id:
            raise NotSetUp("The Spotify app is not set up on the Music page.")
        try:
            got = _token_call({"grant_type": "refresh_token", "client_id": app.client_id,
                               "refresh_token": _box().open_(fresh.refresh_sealed)})
        except Lapsed as exc:
            log.info("spotify: refresh refused for user %s (%s)", fresh.user_id, exc)
            lapse(fresh)
            raise Lapsed(lapsed_line()) from None
        _set(fresh, **_token_fields(got, time.time()))
        return fresh


#: The scopes Spotify's Web Playback SDK needs, which the home speaker on the projector's wall is built on.
PLAYER_SCOPES = ("streaming", "user-read-email", "user-read-private")


def can_be_the_speaker(conn) -> bool:
    """Whether this sign-in lets the wall's browser be a Spotify speaker (an older one lacks user-read-email)."""
    have = set((conn.scopes or "").split())
    return not have or all(s in have for s in PLAYER_SCOPES)


def player_token(user_id: str, org_id: str) -> dict:
    """An access token for the home speaker on the projector's wall (Spotify's Web Playback SDK), renewed when
    near its end, with its name and when it ends; or `connected: False`. The token lives an hour and is only
    ever handed to the owner's own display key or their own signed-in browser (`rouh/web/projector.py`)."""
    conn = connection(user_id, org_id)
    if conn is None or not conn.refresh_sealed or conn.lapsed_at:
        return {"connected": False}
    if conn.access_expires_at - time.time() < RENEW_BEFORE:
        conn = refresh(conn)
    return {"connected": True, "token": _box().open_(conn.access_sealed), "name": conn.home_speaker or HOME,
            "expires_in": max(0, int(conn.access_expires_at - time.time())),
            "ready": can_be_the_speaker(conn)}


def disconnect(who) -> bool:
    n, _ = _models()[1].objects.filter(user_id=str(who.user_id), org_id=str(who.org_id)).delete()
    log.info("spotify: disconnected for user %s", who.user_id)
    return bool(n)


# --- calls ------------------------------------------------------------------------------------------

def _reason(r) -> tuple[str, str]:
    try:
        err = r.json().get("error") or {}
    except ValueError:
        return "", r.text[:200]
    if isinstance(err, dict):
        return str(err.get("reason") or ""), str(err.get("message") or "")
    return "", str(err)


class Spotify:
    """One person's Spotify account. Every call has the bearer token, renewed near its end or refused once."""

    def __init__(self, conn, *, sleep=time.sleep) -> None:
        self.conn = conn
        self._sleep = sleep

    def call(self, method: str, path: str, params: dict | None = None, body=None):
        import httpx

        if self.conn.access_expires_at and self.conn.access_expires_at - time.time() < RENEW_BEFORE:
            self.conn = refresh(self.conn)
        url = API + path
        renewed = False
        tries = 0
        while True:
            token = _box().open_(self.conn.access_sealed)
            headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
            try:
                r = httpx.request(method, url, params=params, json=body, headers=headers, timeout=TIMEOUT)
            except httpx.HTTPError as exc:
                _failed(method, path, type(exc).__name__, str(exc), (token,))
                raise SpotifyError(f"Spotify could not be reached ({type(exc).__name__}).") from None
            if r.status_code == 401 and not renewed:
                renewed = True
                self.conn = refresh(self.conn, force=True)
                continue
            if r.status_code == 429 and tries < len(RETRIES):
                try:
                    wait = max(0.5, float(r.headers.get("Retry-After") or RETRIES[tries]))
                except ValueError:
                    wait = RETRIES[tries]
                if wait > RETRY_MOST:
                    raise SpotifyError(f"Spotify asks Rouh to wait {int(wait)} seconds before calling again.")
                self._sleep(wait)
                tries += 1
                continue
            break
        if r.status_code >= 400:
            _failed(method, path, r.status_code, r.text, (token,))
            reason, message = _reason(r)
            if reason == "NO_ACTIVE_DEVICE" or (r.status_code == 404 and "device" in message.lower()):
                raise NoDevice("No Spotify speaker is on right now.")
            if reason == "VOLUME_CONTROL_DISALLOW":
                raise SpotifyError("That speaker sets its own volume: change it on the device itself.")
            if reason == "PREMIUM_REQUIRED":
                raise NotPremium("Spotify only lets an app control playback on a Premium account.")
            if r.status_code == 401:
                raise Lapsed(lapsed_line())
            if r.status_code == 403:
                raise SpotifyError("Spotify refused that" + (f": {message}" if message else ".") +
                                   (" If this account is not on the developer app's list of users, add it under "
                                    "User Management at developer.spotify.com." if "user" in message.lower() else ""))
            if r.status_code == 429:
                raise SpotifyError("Spotify is limiting Rouh's calls just now. Try again in a minute.")
            raise SpotifyError(f"Spotify answered HTTP {r.status_code}" + (f": {message}" if message else "."))
        now = time.time()
        if now - (self.conn.reached_at or 0) > REACHED_EVERY:
            _set(self.conn, reached_at=now)
        if r.status_code == 204 or not r.content:
            return None
        try:
            return r.json()
        except ValueError:
            return None


def usable(who) -> Spotify:
    """This person's connection, ready to call, or why not."""
    app = app_of(who.org_id)
    if app is None or not app.client_id:
        raise NotSetUp(f"Spotify is not set up yet: ‹Owner› connects it on the Music page ({PAGE}).")
    conn = connection(who.user_id, who.org_id)
    if conn is None or not conn.refresh_sealed:
        raise NotSetUp(f"Spotify is not connected yet: ‹Owner› presses Connect Spotify on the Music page ({PAGE}).")
    if conn.lapsed_at:
        raise Lapsed(lapsed_line(conn.lapsed_said))
    return Spotify(conn)


# --- covers -------------------------------------------------------------------------------------

_COVERS: OrderedDict[str, tuple[str, bytes]] = OrderedDict()
_COVERS_LOCK = threading.Lock()


def _cover_host_ok(url: str) -> bool:
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if os.environ.get("ROUH_SPOTIFY_API"):
        stand_in = urllib.parse.urlsplit(API)
        if parts.scheme in ("http", "https") and host == (stand_in.hostname or "").lower() and \
                parts.port == stand_in.port:
            return True
    return parts.scheme == "https" and any(host.endswith(h) for h in COVER_HOSTS)


def cover_link(url: str) -> str:
    """The address the page loads a cover from: through Rouh, or nothing for a host that is not Spotify's."""
    if not url or not _cover_host_ok(url):
        return ""
    return "/api/music/cover?u=" + urllib.parse.quote(url, safe="")


def cover(url: str) -> tuple[str, bytes]:
    """One cover's type and bytes, from Spotify's picture hosts only, kept for the next ask."""
    import httpx

    if not _cover_host_ok(url):
        raise Refused("That picture is not Spotify's.")
    with _COVERS_LOCK:
        if url in _COVERS:
            _COVERS.move_to_end(url)
            return _COVERS[url]
    try:
        r = httpx.get(url, timeout=TIMEOUT, follow_redirects=False)
    except httpx.HTTPError:
        raise SpotifyError("The cover could not be fetched.") from None
    kind = r.headers.get("content-type", "").split(";")[0].strip()
    if r.status_code != 200 or not kind.startswith("image/") or len(r.content) > COVER_MOST:
        raise SpotifyError("The cover could not be fetched.")
    got = (kind, r.content)
    with _COVERS_LOCK:
        _COVERS[url] = got
        while len(_COVERS) > COVERS_KEPT:
            _COVERS.popitem(last=False)
    return got


# --- what Spotify says, made plain --------------------------------------------------------------

def _image(images, want: int = 300) -> str:
    imgs = [i for i in (images or []) if isinstance(i, dict) and i.get("url")]
    if not imgs:
        return ""
    imgs.sort(key=lambda i: abs((i.get("width") or want) - want))
    return cover_link(str(imgs[0]["url"]))


def _names(artists) -> str:
    return ", ".join(str(a.get("name") or "") for a in (artists or []) if isinstance(a, dict) and a.get("name"))


def item_view(it: dict | None) -> dict | None:
    """A track, an episode, an album, an artist or a playlist, as the page and the tool show it."""
    if not isinstance(it, dict):
        return None
    kind = str(it.get("type") or "track")
    out = {"uri": str(it.get("uri") or ""), "id": str(it.get("id") or ""), "name": str(it.get("name") or ""),
           "kind": kind, "cover": "", "artists": "", "album": "", "duration_ms": int(it.get("duration_ms") or 0),
           "line": ""}
    if kind == "track":
        album = it.get("album") or {}
        out.update(artists=_names(it.get("artists")), album=str(album.get("name") or ""),
                   cover=_image(album.get("images")))
        out["line"] = out["artists"] + (", " + out["album"] if out["album"] else "")
    elif kind == "episode":
        show = it.get("show") or {}
        out.update(artists=str(show.get("publisher") or show.get("name") or ""), album=str(show.get("name") or ""),
                   cover=_image(it.get("images") or show.get("images")))
        out["line"] = "Episode, " + out["album"]
    elif kind == "album":
        out.update(artists=_names(it.get("artists")), cover=_image(it.get("images")))
        out["line"] = "Album, " + out["artists"]
    elif kind == "artist":
        out.update(cover=_image(it.get("images")), line="Artist")
    elif kind == "playlist":
        owner = (it.get("owner") or {}).get("display_name") or ""
        out.update(cover=_image(it.get("images")), line="Playlist" + (", by " + owner if owner else ""),
                   artists=owner)
    return out


def _count(pl: dict):
    for key in ("items", "tracks"):
        v = pl.get(key)
        if isinstance(v, dict) and v.get("total") is not None:
            return int(v["total"])
    return None


def device_view(d: dict, home: str) -> dict:
    name = str(d.get("name") or "")
    return {"id": str(d.get("id") or ""), "name": name, "type": str(d.get("type") or ""),
            "active": bool(d.get("is_active")), "volume": d.get("volume_percent"),
            "can_volume": bool(d.get("supports_volume", True)) and d.get("volume_percent") is not None,
            "home": bool(home) and name.strip().lower() == home.strip().lower(),
            "restricted": bool(d.get("is_restricted"))}


def devices(sp: Spotify) -> list[dict]:
    got = sp.call("GET", "/me/player/devices") or {}
    home = sp.conn.home_speaker or HOME
    out = [device_view(d, home) for d in got.get("devices") or [] if isinstance(d, dict) and d.get("id")]
    out.sort(key=lambda d: (not d["active"], not d["home"], d["name"].lower()))
    return out


def player_view(got: dict | None, home: str) -> dict | None:
    if not isinstance(got, dict) or not got.get("device"):
        return None
    return {"playing": bool(got.get("is_playing")), "device": device_view(got.get("device") or {}, home),
            "item": item_view(got.get("item")), "progress_ms": int(got.get("progress_ms") or 0),
            "shuffle": bool(got.get("shuffle_state")), "repeat": str(got.get("repeat_state") or "off")}


def is_saved(sp: Spotify, uri: str) -> bool:
    if not uri or uri.startswith("spotify:local:"):
        return False
    got = sp.call("GET", "/me/library/contains", {"uris": uri})
    return bool(isinstance(got, list) and got and got[0])


def now(sp: Spotify) -> dict:
    """Everything the page's strip shows: the player, the devices, whether the song is in Liked Songs."""
    home = sp.conn.home_speaker or HOME
    p = player_view(sp.call("GET", "/me/player", {"additional_types": "track,episode"}), home)
    devs = devices(sp)
    if p and p["device"]["id"] and p["device"]["id"] != sp.conn.last_device_id:
        _set(sp.conn, last_device_id=p["device"]["id"])
    saved = False
    if p and p["item"] and p["item"]["kind"] == "track":
        try:
            saved = is_saved(sp, p["item"]["uri"])
        except SpotifyError:
            saved = False
    return {"player": p, "devices": devs, "saved": saved, "home": home,
            "home_found": any(d["home"] for d in devs)}


def account(sp: Spotify) -> dict:
    c = sp.conn
    return {"name": c.account_name, "product": c.product}


# --- finding a device by what was said ------------------------------------------------------------

def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", str(s or "").lower()).replace(" the ", " ").strip()


def find_device(devs: list[dict], said: str) -> tuple[dict | None, list[dict]]:
    """The device a name means: exact, then contained, then close; two that fit equally come back as both."""
    s = _norm(said)
    if not s:
        return None, []
    exact = [d for d in devs if _norm(d["name"]) == s]
    if len(exact) == 1:
        return exact[0], []
    if s in ("home", "home speaker", "rouh speaker", "projector", "living room", "here at home"):
        home = [d for d in devs if d["home"]]
        if len(home) == 1:
            return home[0], []
    inside = [d for d in devs if s in _norm(d["name"]) or _norm(d["name"]) in s]
    if len(inside) == 1:
        return inside[0], []
    if len(inside) > 1:
        return None, inside
    close = difflib.get_close_matches(s, [_norm(d["name"]) for d in devs], n=2, cutoff=0.6)
    hits = [d for d in devs if _norm(d["name"]) in close]
    if len(hits) == 1:
        return hits[0], []
    return None, hits


def _wake(sp: Spotify) -> dict:
    """The device to play on when none is active: the home speaker, the last that played, or the first."""
    devs = devices(sp)
    if not devs:
        raise NoDevice(f"No Spotify speaker is on. The home speaker \"{sp.conn.home_speaker or HOME}\" is the projector's "
                       "wall and shows up while the projector's Raspberry Pi is on; or open Spotify on a phone or computer.")
    for d in devs:
        if d["active"]:
            return d
    for d in devs:
        if d["home"]:
            return d
    for d in devs:
        if d["id"] == sp.conn.last_device_id:
            return d
    return devs[0]


def _with_device(sp: Spotify, method: str, path: str, params: dict | None = None, body=None, device: str = ""):
    """A player call; when Spotify says nothing is active, it is made again on the device `_wake` picks."""
    params = dict(params or {})
    if device:
        params["device_id"] = device
    try:
        return sp.call(method, path, params or None, body)
    except NoDevice:
        if device:
            raise
        d = _wake(sp)
        params["device_id"] = d["id"]
        return sp.call(method, path, params, body)


# --- the controls ---------------------------------------------------------------------------------

_URI = re.compile(r"^spotify:(track|album|artist|playlist|episode|show):[A-Za-z0-9]{6,40}$")


def _uri(value: str) -> str:
    value = str(value or "").strip()
    m = re.match(r"^https?://open\.spotify\.com/(?:intl-[a-z-]+/)?(track|album|artist|playlist|episode|show)/([A-Za-z0-9]+)", value)
    if m:
        value = f"spotify:{m.group(1)}:{m.group(2)}"
    if not _URI.match(value):
        raise Refused("That is not a Spotify song, album, artist or playlist.")
    return value


def _id_of(uri_or_id: str, kind: str = "playlist") -> str:
    v = str(uri_or_id or "").strip()
    if v.startswith(f"spotify:{kind}:"):
        v = v.split(":")[-1]
    if not re.match(r"^[A-Za-z0-9]{6,40}$", v):
        raise Refused(f"That is not a Spotify {kind}.")
    return v


def play_uri(sp: Spotify, uri: str, *, context: str = "", device: str = "") -> None:
    """Start a song (in its playlist or album when `context` is given), or an album, artist or playlist."""
    uri = _uri(uri)
    kind = uri.split(":")[1]
    if context:
        body = {"context_uri": _uri(context), "offset": {"uri": uri}}
    elif kind in ("track", "episode"):
        body = {"uris": [uri]}
    else:
        body = {"context_uri": uri}
    _with_device(sp, "PUT", "/me/player/play", body=body, device=device)


def press(sp: Spotify, args: dict) -> dict:
    """One press of the Music page: what it did, in a line, and how to undo it when it can be undone."""
    act = str(args.get("action") or "")
    said, undo = "", None
    if act == "play":
        _with_device(sp, "PUT", "/me/player/play", device=str(args.get("device") or ""))
    elif act == "pause":
        sp.call("PUT", "/me/player/pause")
    elif act == "next":
        sp.call("POST", "/me/player/next")
    elif act == "previous":
        sp.call("POST", "/me/player/previous")
    elif act == "seek":
        sp.call("PUT", "/me/player/seek", {"position_ms": max(0, int(args.get("ms") or 0))})
    elif act == "volume":
        pct = max(0, min(100, int(round(float(args.get("percent") or 0)))))
        sp.call("PUT", "/me/player/volume", {"volume_percent": pct})
    elif act == "shuffle":
        sp.call("PUT", "/me/player/shuffle", {"state": "true" if args.get("on") else "false"})
    elif act == "repeat":
        mode = str(args.get("mode") or "off")
        if mode not in ("off", "context", "track"):
            raise Refused("Repeat is off, context or track.")
        sp.call("PUT", "/me/player/repeat", {"state": mode})
    elif act == "transfer":
        dev = str(args.get("device") or "")
        if not dev:
            raise Refused("Which speaker?")
        sp.call("PUT", "/me/player", body={"device_ids": [dev], "play": True})
        said = f"Playing on {args.get('name') or 'that speaker'}."
    elif act == "play_uri":
        play_uri(sp, str(args.get("uri") or ""), context=str(args.get("context") or ""),
                 device=str(args.get("device") or ""))
    elif act == "queue":
        _with_device(sp, "POST", "/me/player/queue", {"uri": _uri(str(args.get("uri") or ""))})
        said = f"Added {args.get('name') or 'it'} to the queue."
    elif act == "save":
        uri = _uri(str(args.get("uri") or ""))
        on = bool(args.get("on", True))
        sp.call("PUT" if on else "DELETE", "/me/library", {"uris": uri})
        said = "Saved to Liked Songs." if on else "Taken out of Liked Songs."
    elif act == "add":
        pid, uri = _id_of(str(args.get("playlist") or "")), _uri(str(args.get("uri") or ""))
        sp.call("POST", f"/playlists/{pid}/items", body={"uris": [uri]})
        name = _playlist_name(sp, pid)
        said = f"Added to {name}."
        undo = {"action": "remove", "playlist": pid, "uri": uri}
    elif act == "remove":
        pid, uri = _id_of(str(args.get("playlist") or "")), _uri(str(args.get("uri") or ""))
        sp.call("DELETE", f"/playlists/{pid}/items", body={"items": [{"uri": uri}]})
        said = f"Removed {args.get('name') or 'it'} from {_playlist_name(sp, pid)}."
        undo = {"action": "add", "playlist": pid, "uri": uri}
    elif act == "create":
        name = " ".join(str(args.get("name") or "").split())[:100]
        if not name:
            raise Refused("A new playlist needs a name.")
        made = sp.call("POST", "/me/playlists", body={"name": name, "public": False,
                                                      "description": "Made from Rouh"}) or {}
        said = f"Made the playlist {name}."
        if args.get("uri") and made.get("id"):
            sp.call("POST", f"/playlists/{made['id']}/items", body={"uris": [_uri(str(args['uri']))]})
            said = f"Made the playlist {name} and put the song in it."
    else:
        raise Refused("That is not something the Music page does.")
    return {"ok": True, "said": said, "undo": undo}


def _playlist_name(sp: Spotify, pid: str) -> str:
    try:
        got = sp.call("GET", f"/playlists/{pid}", {"fields": "name"}) or {}
        return str(got.get("name") or "the playlist")
    except SpotifyError:
        return "the playlist"


def search(sp: Spotify, q: str, kinds: str = "track,album,artist,playlist", limit: int = SEARCH_MOST) -> dict:
    q = " ".join(str(q or "").split())[:200]
    if not q:
        raise Refused("Type something to search for.")
    limit = max(1, min(SEARCH_MOST, int(limit or SEARCH_MOST)))
    got = sp.call("GET", "/search", {"q": q, "type": kinds, "limit": limit}) or {}
    out = {}
    for key in ("tracks", "albums", "artists", "playlists"):
        items = ((got.get(key) or {}).get("items")) or []
        out[key] = [v for v in (item_view(i) for i in items if isinstance(i, dict)) if v and v["uri"]]
    return out


def playlists(sp: Spotify, most: int = 200) -> list[dict]:
    """The person's playlists, theirs and the ones they follow, up to `most`."""
    out, offset = [], 0
    me = sp.conn.account_id
    while len(out) < most:
        got = sp.call("GET", "/me/playlists", {"limit": 50, "offset": offset}) or {}
        items = [i for i in got.get("items") or [] if isinstance(i, dict) and i.get("id")]
        for pl in items:
            owner = pl.get("owner") or {}
            out.append({"id": str(pl["id"]), "uri": str(pl.get("uri") or ""), "name": str(pl.get("name") or ""),
                        "count": _count(pl), "cover": _image(pl.get("images")),
                        "mine": bool(me) and str(owner.get("id") or "") == me or bool(pl.get("collaborative")),
                        "owner": str(owner.get("display_name") or "")})
        if not got.get("next") or not items:
            break
        offset += len(items)
    return out[:most]


def playlist(sp: Spotify, pid: str, most: int = 100) -> dict:
    pid = _id_of(pid)
    meta = sp.call("GET", f"/playlists/{pid}", {"fields": "id,uri,name,owner(id,display_name),collaborative"}) or {}
    mine = str((meta.get("owner") or {}).get("id") or "") == sp.conn.account_id or bool(meta.get("collaborative"))
    out = {"id": pid, "uri": str(meta.get("uri") or f"spotify:playlist:{pid}"), "name": str(meta.get("name") or ""),
           "mine": mine, "items": [], "note": ""}
    try:
        got = sp.call("GET", f"/playlists/{pid}/items", {"limit": min(most, 50), "additional_types": "track,episode"}) or {}
    except SpotifyError as exc:
        out["note"] = ("Spotify only shows the songs of playlists you own or work on together." if "403" in str(exc)
                       or "refused" in str(exc).lower() else str(exc))
        return out
    total = int(got.get("total") or 0)
    for row in got.get("items") or []:
        if not isinstance(row, dict):
            continue
        v = item_view(row.get("item") or row.get("track"))
        if v and v["uri"]:
            out["items"].append(v)
    if total > len(out["items"]):
        out["note"] = f"The first {len(out['items'])} of {total} songs."
    return out


def queue(sp: Spotify) -> dict:
    got = sp.call("GET", "/me/player/queue") or {}
    return {"now": item_view(got.get("currently_playing")),
            "next": [v for v in (item_view(i) for i in (got.get("queue") or [])[:30]) if v]}


# --- the page -------------------------------------------------------------------------------------

def public(who, base: str) -> dict:
    """What the Music page draws: the steps to connect, or the strip."""
    app = app_of(who.org_id)
    setup = {"client_id": app.client_id if app else "", "redirect": callback_url(base), "can_set": can_set(who)}
    conn = connection(who.user_id, who.org_id)
    if conn is None or not conn.refresh_sealed or app is None or not app.client_id:
        return {"connected": False, "setup": setup}
    if conn.lapsed_at:
        return {"connected": False, "lapsed": True, "setup": setup, "said": lapsed_line(conn.lapsed_said)}
    sp = Spotify(conn)
    out = {"connected": True, "account": account(sp), "setup": setup, "reconnect": not can_be_the_speaker(conn)}
    try:
        out.update(now(sp))
    except (NotSetUp, Lapsed):
        raise
    except SpotifyError as exc:
        home = conn.home_speaker or HOME
        out.update(player=None, devices=[], saved=False, home=home, home_found=True, problem=str(exc))
    return out


# --- the tool ---------------------------------------------------------------------------------------

def _ms(ms: int) -> str:
    s = int(ms / 1000)
    return f"{s // 60}:{s % 60:02d}"


def describe(state: dict) -> str:
    p = state.get("player")
    lines = []
    if p and p.get("item"):
        it = p["item"]
        lines.append(f"{'Playing' if p['playing'] else 'Paused'}: {it['name']} by {it['artists'] or 'unknown'}"
                     + (f" ({it['album']})" if it.get("album") else "")
                     + f", {_ms(p['progress_ms'])} of {_ms(it['duration_ms'])}, on {p['device']['name']}"
                     + (f" at volume {p['device']['volume']}%" if p['device'].get('volume') is not None else "")
                     + (", shuffle on" if p.get("shuffle") else "") + (f", repeat {p['repeat']}" if p.get("repeat") != "off" else "")
                     + (". In Liked Songs." if state.get("saved") else "."))
    else:
        lines.append("Nothing is playing.")
    devs = state.get("devices") or []
    if devs:
        lines.append("Speakers: " + "; ".join(
            f"{d['name']} ({d['type']}{', playing' if d['active'] else ''}{', the home speaker' if d['home'] else ''})"
            for d in devs) + ".")
    else:
        lines.append("No Spotify speaker is on.")
    if not state.get("home_found"):
        lines.append(f"The home speaker \"{state.get('home') or HOME}\" is not in Spotify's list: it is the "
                     "projector's wall, and appears while the projector's Raspberry Pi is on and showing Rouh.")
    return " ".join(lines)


def _pick_device(sp: Spotify, said: str) -> dict:
    devs = devices(sp)
    d, several = find_device(devs, said)
    if d:
        return d
    if several:
        raise Refused(f"\"{said}\" fits more than one speaker: " + ", ".join(x["name"] for x in several) + ". Which one?")
    names = ", ".join(x["name"] for x in devs) or "none is on"
    raise Refused(f"There is no speaker called \"{said}\". The speakers Spotify lists: {names}.")


def _find_one(sp: Spotify, query: str, kind: str) -> dict:
    kind = kind if kind in ("track", "album", "artist", "playlist") else "track"
    found = search(sp, query, kind, 5)[kind + "s"]
    if not found:
        raise Refused(f"Nothing on Spotify matches \"{query}\".")
    return found[0]


def _my_playlist(sp: Spotify, name: str, *, mine_only: bool = False) -> dict:
    lists = playlists(sp)
    if mine_only:
        lists = [p for p in lists if p["mine"]]
    s = _norm(name)
    exact = [p for p in lists if _norm(p["name"]) == s]
    if exact:
        return exact[0]
    inside = [p for p in lists if s and (s in _norm(p["name"]))]
    if len(inside) == 1:
        return inside[0]
    if len(inside) > 1:
        raise Refused(f"\"{name}\" fits several playlists: " + ", ".join(p["name"] for p in inside[:8]) + ". Which one?")
    close = difflib.get_close_matches(s, [_norm(p["name"]) for p in lists], n=1, cutoff=0.6)
    if close:
        return [p for p in lists if _norm(p["name"]) == close[0]][0]
    raise Refused(f"There is no playlist of yours called \"{name}\".")


def run(who, args: dict) -> str:
    """The `music` tool: one action, said back in a line."""
    try:
        sp = usable(who)
        return _run(sp, args)
    except (NotSetUp, Lapsed, Refused, SpotifyError) as exc:
        return str(exc)


def _run(sp: Spotify, args: dict) -> str:
    act = str(args.get("action") or "status")
    query = str(args.get("query") or "").strip()
    kind = str(args.get("kind") or "track").strip().lower()
    dev_said = str(args.get("device") or "").strip()
    picked = _pick_device(sp, dev_said) if dev_said else None
    device = picked["id"] if picked else ""
    dev_said = picked["name"] if picked else ""
    if act == "status":
        return describe(now(sp))
    if act == "devices":
        st = now(sp)
        return describe({**st, "player": st["player"]})
    if act == "play":
        if query:
            if kind == "playlist":
                try:
                    hit = _my_playlist(sp, query)
                    play_uri(sp, hit["uri"], device=device)
                    return f"Playing your playlist {hit['name']}" + (f" on {dev_said}." if dev_said else ".")
                except Refused:
                    pass
            hit = _find_one(sp, query, kind)
            play_uri(sp, hit["uri"], device=device)
            return f"Playing {hit['name']}" + (f" ({hit['line']})" if hit.get("line") else "") + \
                (f" on {dev_said}." if dev_said else ".")
        if args.get("uri"):
            play_uri(sp, str(args["uri"]), device=device)
            return "Playing it."
        if device:
            sp.call("PUT", "/me/player", body={"device_ids": [device], "play": True})
            return f"Playing on {dev_said}."
        _with_device(sp, "PUT", "/me/player/play")
        return "Playing."
    if act == "pause":
        sp.call("PUT", "/me/player/pause")
        return "Paused."
    if act == "next":
        sp.call("POST", "/me/player/next")
        return "Skipped to the next song."
    if act == "previous":
        sp.call("POST", "/me/player/previous")
        return "Back to the previous song."
    if act == "volume":
        st = now(sp)
        p = st["player"]
        cur = (p and p["device"].get("volume")) or 50
        if args.get("percent") is not None:
            pct = float(args["percent"])
        else:
            step = float(args.get("step") or 15)
            pct = cur + (step if str(args.get("direction") or "up") == "up" else -step)
        pct = max(0, min(100, int(round(pct))))
        sp.call("PUT", "/me/player/volume", {"volume_percent": pct, **({"device_id": device} if device else {})})
        return f"Volume {pct}%."
    if act == "seek":
        sec = float(args.get("seconds") or 0)
        sp.call("PUT", "/me/player/seek", {"position_ms": int(max(0, sec) * 1000)})
        return f"Moved to {_ms(int(sec * 1000))}."
    if act == "shuffle":
        on = bool(args.get("on", True))
        sp.call("PUT", "/me/player/shuffle", {"state": "true" if on else "false"})
        return "Shuffle on." if on else "Shuffle off."
    if act == "repeat":
        mode = str(args.get("mode") or "context")
        press(sp, {"action": "repeat", "mode": mode})
        return {"off": "Repeat off.", "context": "Repeating.", "track": "Repeating this song."}[mode]
    if act == "transfer":
        if not device:
            raise Refused("Which speaker? Say its name.")
        sp.call("PUT", "/me/player", body={"device_ids": [device], "play": True})
        return f"Playing on {dev_said}."
    if act == "queue":
        if not query:
            raise Refused("What should go in the queue?")
        hit = _find_one(sp, query, "track")
        _with_device(sp, "POST", "/me/player/queue", {"uri": hit["uri"]})
        return f"Queued {hit['name']} ({hit['line']})."
    if act == "up_next":
        q = queue(sp)
        if not q["next"]:
            return "Nothing is queued."
        return "Up next: " + "; ".join(f"{i['name']} by {i['artists']}" for i in q["next"][:10]) + "."
    if act == "search":
        if not query:
            raise Refused("What should Rouh search for?")
        kinds = kind + "s" if kind in ("track", "album", "artist", "playlist") else "tracks"
        found = search(sp, query, kinds[:-1], SEARCH_MOST)[kinds]
        if not found:
            return f"Nothing on Spotify matches \"{query}\"."
        return f"{len(found)} found: " + "; ".join(f"{i['name']} ({i['line']}) {i['uri']}" for i in found) + "."
    if act == "playlists":
        lists = playlists(sp)
        if not lists:
            return "There are no playlists on this account."
        return f"{len(lists)} playlists: " + "; ".join(
            f"{p['name']}" + (f" ({p['count']} song{'' if p['count'] == 1 else 's'})" if p["count"] is not None else "") + ("" if p["mine"] else ", followed")
            for p in lists) + "."
    if act == "playlist":
        hit = _my_playlist(sp, str(args.get("playlist") or query))
        pl = playlist(sp, hit["id"], 50)
        if not pl["items"]:
            return f"{pl['name']} has no songs Rouh can read. {pl['note']}".strip()
        return f"{pl['name']}: " + "; ".join(f"{i['name']} by {i['artists']}" for i in pl["items"]) + \
            (f". {pl['note']}" if pl["note"] else ".")
    if act in ("add_to_playlist", "remove_from_playlist", "save", "unsave", "create_playlist"):
        target = None
        if query:
            target = _find_one(sp, query, "track")
        elif act != "create_playlist" or args.get("add_current"):
            st = now(sp)
            if not (st["player"] and st["player"]["item"]):
                raise Refused("Nothing is playing, so say which song.")
            target = st["player"]["item"]
        if act == "create_playlist":
            name = str(args.get("playlist") or "").strip()
            r = press(sp, {"action": "create", "name": name, **({"uri": target["uri"]} if target else {})})
            return r["said"]
        if act in ("save", "unsave"):
            return press(sp, {"action": "save", "uri": target["uri"], "on": act == "save"})["said"].replace(
                "Saved", f"Saved {target['name']}")
        pl = _my_playlist(sp, str(args.get("playlist") or ""), mine_only=True)
        r = press(sp, {"action": "add" if act == "add_to_playlist" else "remove", "playlist": pl["id"],
                       "uri": target["uri"], "name": target["name"]})
        return (f"Added {target['name']} to {pl['name']}." if act == "add_to_playlist" else r["said"])
    raise Refused("That is not something the music tool does.")
