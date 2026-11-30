"""A stand-in for Spotify's accounts service and Web API, so the Music page and the `music` tool can be driven end to
end with nothing real (`rouh/spotify.py`).

A real HTTP server in front of the real client, speaking enough of Spotify, in its own shapes:

- the sign-in: ``GET /authorize`` is a page with Agree and Cancel that sends the browser back to ``redirect_uri``
  with a code (or ``error=access_denied``) and the state; ``POST /api/token`` changes a code (checking the PKCE
  ``code_verifier`` against the ``code_challenge`` it was given, and the client id) or a refresh token for an
  access token (an hour) and a new refresh token. The app it knows is `CLIENT_ID`; any other is refused.
- the Web API, under ``/v1``: ``/me``, the player (state, devices, play, pause, next, previous, seek, volume,
  shuffle, repeat, transfer, queue), ``/search`` (at most 10 of each kind, 400 above it, as since February
  2026), ``/me/playlists`` (GET and POST), ``/playlists/{id}`` and its ``/items`` (GET, POST, DELETE), and
  ``/me/library`` (PUT, DELETE) with ``/me/library/contains``. A control with no device active answers 404
  ``NO_ACTIVE_DEVICE``; a volume change on a device that cannot answers 403 ``VOLUME_CONTROL_DISALLOW``.
- covers: ``/img/<name>.svg``, a square of colour.

The account has two speakers, "Rouh" (a Speaker, the home one) and "Phone" (no volume control), nothing playing,
three playlists of its own and one it follows.

Knobs: ``POST /_device {"name", "type", "volume", "remove"}`` adds or takes away a speaker; ``POST /_expire``
makes every access token stop working; ``POST /_lapse`` refuses every refresh token; ``POST /_product
{"product"}`` sets the plan. ``GET /_state`` says everything, ``GET /_calls`` every call.

Point ``ROUH_SPOTIFY_API`` at ``http://127.0.0.1:<port>/v1`` and ``ROUH_SPOTIFY_ACCOUNTS`` at ``http://127.0.0.1:<port>``
(in a test world: ``ROUH_TEST_SPOTIFY_API`` and ``ROUH_TEST_SPOTIFY_ACCOUNTS``).

    python -m rouh.testing.fake_spotify --port 8099
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import secrets
import time
import urllib.parse

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

CLIENT_ID = "0123456789abcdef0123456789abcdef"
app = FastAPI()
BASE = {"url": ""}

COLOURS = ["#2f6f9f", "#7a4fa0", "#a0603a", "#3d8a6a", "#8a3d55", "#5a6a8a"]


def _img(n: int) -> list[dict]:
    return [{"url": f"{BASE['url']}/img/c{n}.svg", "width": 300, "height": 300}]


def _artist(i, name):
    return {"type": "artist", "id": f"ar{i}aaaaaa", "uri": f"spotify:artist:ar{i}aaaaaa", "name": name, "images": _img(i)}


def _album(i, name, artist):
    return {"type": "album", "id": f"al{i}aaaaaa", "uri": f"spotify:album:al{i}aaaaaa", "name": name,
            "artists": [artist], "images": _img(i)}


def _catalog():
    a1, a2, a3 = _artist(1, "Mira Calden"), _artist(2, "Ostrava Fields"), _artist(3, "North Pier")
    al1, al2, al3 = _album(1, "Low Tide Hours", a1), _album(2, "Greenhouse", a2), _album(3, "Harbour", a3)
    names = [("Slow Harbour Lights", al1, 247000), ("Morning Without Phones", al1, 201000), ("Calm Water", al1, 189000),
             ("Glass Garden", al2, 198000), ("Satellites", al2, 233000), ("Quiet Engine", al3, 265000),
             ("Copper Rain", al3, 223000), ("Evening Calm", al2, 240000)]
    tracks = []
    for i, (n, al, ms) in enumerate(names):
        tracks.append({"type": "track", "id": f"tr{i}aaaaaa", "uri": f"spotify:track:tr{i}aaaaaa", "name": n,
                       "artists": al["artists"], "album": al, "duration_ms": ms})
    return [a1, a2, a3], [al1, al2, al3], tracks


ARTISTS, ALBUMS, TRACKS = [], [], []
S: dict = {}


def reset() -> None:
    global ARTISTS, ALBUMS, TRACKS
    ARTISTS, ALBUMS, TRACKS = _catalog()
    S.clear()
    S.update({
        "codes": {}, "access": {}, "refresh": {}, "lapsed": False, "product": "premium", "calls": [],
        "devices": [{"id": "dev-rouh", "name": "Rouh", "type": "Speaker", "volume_percent": 50, "supports_volume": True},
                    {"id": "dev-phone", "name": "Phone", "type": "Smartphone", "volume_percent": 100,
                     "supports_volume": False}],
        "active": "", "playing": False, "item": None, "context": None, "started": 0.0, "progress": 0,
        "shuffle": False, "repeat": "off", "queue": [], "saved": set(),
        "playlists": [
            {"id": "plrun000001", "name": "Running", "owner": "me", "items": [TRACKS[4]["uri"], TRACKS[6]["uri"]]},
            {"id": "plcalm00001", "name": "Calm evenings", "owner": "me",
             "items": [TRACKS[0]["uri"], TRACKS[2]["uri"], TRACKS[7]["uri"]]},
            {"id": "pldinner001", "name": "Dinner with friends", "owner": "me", "items": [TRACKS[3]["uri"]]},
            {"id": "plfollow001", "name": "Calm Harbour Mornings", "owner": "spotify",
             "items": [TRACKS[1]["uri"], TRACKS[2]["uri"]]},
        ],
    })


reset()


def _err(status: int, message: str, reason: str = "") -> JSONResponse:
    e = {"status": status, "message": message}
    if reason:
        e["reason"] = reason
    return JSONResponse({"error": e}, status_code=status)


def _authed(request: Request):
    S["calls"].append({"method": request.method, "path": request.url.path, "query": str(request.url.query)})
    auth = request.headers.get("authorization", "")
    tok = auth.split(" ", 1)[-1] if auth.lower().startswith("bearer ") else ""
    exp = S["access"].get(tok)
    if not exp or exp < time.time():
        return _err(401, "The access token expired")
    return None


def _by_uri(uri: str):
    for t in TRACKS + ALBUMS + ARTISTS:
        if t["uri"] == uri:
            return t
    for p in S["playlists"]:
        if f"spotify:playlist:{p['id']}" == uri:
            return _pl_view(p)
    return None


def _progress() -> int:
    if not S["item"]:
        return 0
    p = S["progress"] + (int((time.time() - S["started"]) * 1000) if S["playing"] else 0)
    if p >= S["item"]["duration_ms"]:
        _advance()
        return 0
    return p


def _advance() -> None:
    if S["queue"]:
        S["item"] = _by_uri(S["queue"].pop(0))
    else:
        idx = TRACKS.index(S["item"]) if S["item"] in TRACKS else -1
        S["item"] = TRACKS[(idx + 1) % len(TRACKS)]
    S["progress"], S["started"] = 0, time.time()


def _device(d: dict) -> dict:
    return {"id": d["id"], "name": d["name"], "type": d["type"], "is_active": d["id"] == S["active"],
            "is_private_session": False, "is_restricted": False, "volume_percent": d["volume_percent"],
            "supports_volume": d["supports_volume"]}


def _active():
    for d in S["devices"]:
        if d["id"] == S["active"]:
            return d
    return None


def _need_device(request: Request):
    want = request.query_params.get("device_id") or ""
    if want:
        if not any(d["id"] == want for d in S["devices"]):
            return _err(404, "Device not found")
        S["active"] = want
    if not _active():
        return _err(404, "Player command failed: No active device found", "NO_ACTIVE_DEVICE")
    if S["product"] != "premium":
        return _err(403, "Player command failed: Premium required", "PREMIUM_REQUIRED")
    return None


def _pl_view(p: dict, with_items: bool = False) -> dict:
    out = {"type": "playlist", "id": p["id"], "uri": f"spotify:playlist:{p['id']}", "name": p["name"],
           "collaborative": False, "images": _img(len(p["name"]) % 6),
           "owner": {"id": "alexexample" if p["owner"] == "me" else "spotify",
                     "display_name": "Alex Example" if p["owner"] == "me" else "Spotify"},
           "items": {"total": len(p["items"])}}
    return out


def _pl(pid: str):
    for p in S["playlists"]:
        if p["id"] == pid:
            return p
    return None


# --- the sign-in -------------------------------------------------------------------------------------

@app.get("/authorize")
async def authorize(request: Request):
    q = request.query_params
    if q.get("client_id") != CLIENT_ID:
        return HTMLResponse("<h1>INVALID_CLIENT: Invalid client</h1>", status_code=400)
    back = q.get("redirect_uri") or ""
    code = secrets.token_urlsafe(16)
    S["codes"][code] = {"challenge": q.get("code_challenge") or "", "redirect": back, "scope": q.get("scope") or ""}
    ok = back + ("&" if "?" in back else "?") + urllib.parse.urlencode({"code": code, "state": q.get("state") or ""})
    no = back + ("&" if "?" in back else "?") + urllib.parse.urlencode({"error": "access_denied", "state": q.get("state") or ""})
    page = (f"<!doctype html><title>Spotify (stand-in)</title><h1>Connect Rouh to Spotify?</h1>"
            f"<p>Scopes: {html.escape(q.get('scope') or '')}</p>"
            f"<p><a href=\"{html.escape(ok)}\">Agree</a> <a href=\"{html.escape(no)}\">Cancel</a></p>")
    return HTMLResponse(page)


def _tokens(scope: str = "user-read-playback-state user-modify-playback-state") -> dict:
    a, r = "acc-" + secrets.token_urlsafe(16), "ref-" + secrets.token_urlsafe(16)
    S["access"][a] = time.time() + 3600
    S["refresh"][r] = True
    return {"access_token": a, "token_type": "Bearer", "expires_in": 3600, "refresh_token": r,
            "scope": scope}


@app.post("/api/token")
async def token(request: Request):
    form = dict((await request.form()).items())
    if form.get("client_id") != CLIENT_ID:
        return JSONResponse({"error": "invalid_client"}, status_code=400)
    if form.get("grant_type") == "authorization_code":
        got = S["codes"].pop(form.get("code") or "", None)
        if not got or got["redirect"] != form.get("redirect_uri"):
            return JSONResponse({"error": "invalid_grant", "error_description": "Invalid authorization code"}, 400)
        verifier = form.get("code_verifier") or ""
        want = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        if want != got["challenge"]:
            return JSONResponse({"error": "invalid_grant", "error_description": "code_verifier was incorrect"}, 400)
        return _tokens(got.get("scope") or "user-read-playback-state user-modify-playback-state")
    if form.get("grant_type") == "refresh_token":
        if S["lapsed"] or not S["refresh"].pop(form.get("refresh_token") or "", None):
            return JSONResponse({"error": "invalid_grant", "error_description": "Refresh token revoked"}, 400)
        return _tokens()
    return JSONResponse({"error": "unsupported_grant_type"}, 400)


# --- the Web API ------------------------------------------------------------------------------------

@app.get("/v1/me")
async def me(request: Request):
    if (bad := _authed(request)):
        return bad
    return {"id": "alexexample", "display_name": "Alex Example", "product": S["product"]}


@app.get("/v1/me/player")
async def player(request: Request):
    if (bad := _authed(request)):
        return bad
    d = _active()
    if not d:
        return Response(status_code=204)
    prog = _progress()
    return {"device": _device(d), "is_playing": S["playing"], "item": S["item"], "progress_ms": prog,
            "shuffle_state": S["shuffle"], "repeat_state": S["repeat"],
            "context": {"uri": S["context"]} if S["context"] else None, "currently_playing_type": "track"}


@app.get("/v1/me/player/devices")
async def devices(request: Request):
    if (bad := _authed(request)):
        return bad
    return {"devices": [_device(d) for d in S["devices"]]}


@app.put("/v1/me/player/play")
async def play(request: Request):
    if (bad := _authed(request)) or (bad := _need_device(request)):
        return bad
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    body = body or {}
    if body.get("uris"):
        S["item"], S["context"] = _by_uri(body["uris"][0]), None
        S["progress"] = 0
    elif body.get("context_uri"):
        ctx = body["context_uri"]
        S["context"] = ctx
        first = None
        if ctx.startswith("spotify:playlist:"):
            p = _pl(ctx.split(":")[-1])
            uris = p["items"] if p else []
            want = (body.get("offset") or {}).get("uri")
            first = _by_uri(want if want in uris else (uris[0] if uris else TRACKS[0]["uri"]))
        elif ctx.startswith("spotify:album:"):
            first = next((t for t in TRACKS if t["album"]["uri"] == ctx), TRACKS[0])
        elif ctx.startswith("spotify:artist:"):
            first = next((t for t in TRACKS if t["artists"][0]["uri"] == ctx), TRACKS[0])
        S["item"], S["progress"] = first or TRACKS[0], 0
    elif not S["item"]:
        return _err(404, "Player command failed: Restriction violated", "UNKNOWN")
    S["playing"], S["started"] = True, time.time()
    return Response(status_code=204)


@app.put("/v1/me/player/pause")
async def pause(request: Request):
    if (bad := _authed(request)) or (bad := _need_device(request)):
        return bad
    S["progress"], S["playing"] = _progress(), False
    return Response(status_code=204)


@app.post("/v1/me/player/next")
async def next_(request: Request):
    if (bad := _authed(request)) or (bad := _need_device(request)):
        return bad
    if S["item"]:
        _advance()
    return Response(status_code=204)


@app.post("/v1/me/player/previous")
async def previous(request: Request):
    if (bad := _authed(request)) or (bad := _need_device(request)):
        return bad
    S["progress"], S["started"] = 0, time.time()
    return Response(status_code=204)


@app.put("/v1/me/player/seek")
async def seek(request: Request):
    if (bad := _authed(request)) or (bad := _need_device(request)):
        return bad
    S["progress"], S["started"] = int(request.query_params.get("position_ms") or 0), time.time()
    return Response(status_code=204)


@app.put("/v1/me/player/volume")
async def volume(request: Request):
    if (bad := _authed(request)) or (bad := _need_device(request)):
        return bad
    d = _active()
    if not d["supports_volume"]:
        return _err(403, "Player command failed: Cannot control device volume", "VOLUME_CONTROL_DISALLOW")
    d["volume_percent"] = max(0, min(100, int(request.query_params.get("volume_percent") or 0)))
    return Response(status_code=204)


@app.put("/v1/me/player/shuffle")
async def shuffle(request: Request):
    if (bad := _authed(request)) or (bad := _need_device(request)):
        return bad
    S["shuffle"] = request.query_params.get("state") == "true"
    return Response(status_code=204)


@app.put("/v1/me/player/repeat")
async def repeat(request: Request):
    if (bad := _authed(request)) or (bad := _need_device(request)):
        return bad
    S["repeat"] = request.query_params.get("state") or "off"
    return Response(status_code=204)


@app.put("/v1/me/player")
async def transfer(request: Request):
    if (bad := _authed(request)):
        return bad
    body = await request.json()
    want = (body.get("device_ids") or [""])[0]
    if not any(d["id"] == want for d in S["devices"]):
        return _err(404, "Device not found")
    S["progress"] = _progress()
    S["active"] = want
    if body.get("play"):
        if not S["item"]:
            S["item"] = TRACKS[0]
        S["playing"] = True
    S["started"] = time.time()
    return Response(status_code=204)


@app.post("/v1/me/player/queue")
async def enqueue(request: Request):
    if (bad := _authed(request)) or (bad := _need_device(request)):
        return bad
    S["queue"].append(request.query_params.get("uri") or "")
    return Response(status_code=204)


@app.get("/v1/me/player/queue")
async def queue(request: Request):
    if (bad := _authed(request)):
        return bad
    nxt = [_by_uri(u) for u in S["queue"]]
    if S["item"] in TRACKS:
        i = TRACKS.index(S["item"])
        nxt += [TRACKS[(i + k) % len(TRACKS)] for k in range(1, 4)]
    return {"currently_playing": S["item"] if _active() else None, "queue": [x for x in nxt if x]}


@app.get("/v1/search")
async def search(request: Request):
    if (bad := _authed(request)):
        return bad
    q = (request.query_params.get("q") or "").lower()
    limit = int(request.query_params.get("limit") or 5)
    if limit > 10:
        return _err(400, "Invalid limit")
    kinds = (request.query_params.get("type") or "track").split(",")
    words = q.split()

    def hit(x):
        text = (x["name"] + " " + " ".join(a["name"] for a in x.get("artists", []))).lower()
        return all(w in text for w in words)
    out = {}
    if "track" in kinds:
        out["tracks"] = {"items": [t for t in TRACKS if hit(t)][:limit]}
    if "album" in kinds:
        out["albums"] = {"items": [a for a in ALBUMS if hit(a)][:limit]}
    if "artist" in kinds:
        out["artists"] = {"items": [a for a in ARTISTS if hit(a)][:limit]}
    if "playlist" in kinds:
        out["playlists"] = {"items": [_pl_view(p) for p in S["playlists"] if all(w in p["name"].lower() for w in words)][:limit] + [None]}
    return out


@app.get("/v1/me/playlists")
async def my_playlists(request: Request):
    if (bad := _authed(request)):
        return bad
    return {"items": [_pl_view(p) for p in S["playlists"]], "next": None, "total": len(S["playlists"])}


@app.post("/v1/me/playlists")
async def make_playlist(request: Request):
    if (bad := _authed(request)):
        return bad
    body = await request.json()
    p = {"id": "plnew" + secrets.token_hex(3), "name": body.get("name") or "New", "owner": "me", "items": []}
    S["playlists"].insert(0, p)
    return JSONResponse(_pl_view(p), status_code=201)


@app.get("/v1/playlists/{pid}")
async def one_playlist(pid: str, request: Request):
    if (bad := _authed(request)):
        return bad
    p = _pl(pid)
    return _pl_view(p) if p else _err(404, "Not found")


@app.get("/v1/playlists/{pid}/items")
async def playlist_items(pid: str, request: Request):
    if (bad := _authed(request)):
        return bad
    p = _pl(pid)
    if not p:
        return _err(404, "Not found")
    if p["owner"] != "me":
        return _err(403, "Forbidden")
    return {"items": [{"added_at": "", "item": _by_uri(u), "is_local": False} for u in p["items"]], "total": len(p["items"]),
            "next": None}


@app.post("/v1/playlists/{pid}/items")
async def add_items(pid: str, request: Request):
    if (bad := _authed(request)):
        return bad
    p = _pl(pid)
    if not p:
        return _err(404, "Not found")
    p["items"] += (await request.json()).get("uris") or []
    return JSONResponse({"snapshot_id": secrets.token_hex(4)}, status_code=201)


@app.delete("/v1/playlists/{pid}/items")
async def remove_items(pid: str, request: Request):
    if (bad := _authed(request)):
        return bad
    p = _pl(pid)
    if not p:
        return _err(404, "Not found")
    gone = {i.get("uri") for i in (await request.json()).get("items") or []}
    p["items"] = [u for u in p["items"] if u not in gone]
    return {"snapshot_id": secrets.token_hex(4)}


@app.put("/v1/me/library")
async def save(request: Request):
    if (bad := _authed(request)):
        return bad
    S["saved"].update((request.query_params.get("uris") or "").split(","))
    return Response(status_code=200)


@app.delete("/v1/me/library")
async def unsave(request: Request):
    if (bad := _authed(request)):
        return bad
    S["saved"].difference_update((request.query_params.get("uris") or "").split(","))
    return Response(status_code=200)


@app.get("/v1/me/library/contains")
async def contains(request: Request):
    if (bad := _authed(request)):
        return bad
    return [u in S["saved"] for u in (request.query_params.get("uris") or "").split(",")]


@app.get("/img/{name}.svg")
async def img(name: str):
    n = sum(map(ord, name)) % len(COLOURS)
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><rect width='100' height='100' fill='{COLOURS[n]}'/>"
           f"<circle cx='70' cy='32' r='20' fill='rgba(255,255,255,.2)'/></svg>")
    return Response(svg, media_type="image/svg+xml")


# --- knobs -------------------------------------------------------------------------------------------

@app.post("/_device")
async def k_device(request: Request):
    b = await request.json()
    S["devices"] = [d for d in S["devices"] if d["name"] != b.get("name")]
    if not b.get("remove"):
        S["devices"].append({"id": "dev-" + secrets.token_hex(3), "name": b.get("name") or "Speaker",
                             "type": b.get("type") or "Speaker", "volume_percent": int(b.get("volume") or 50),
                             "supports_volume": True})
    return {"devices": S["devices"]}


@app.post("/_expire")
async def k_expire():
    S["access"] = {k: 0 for k in S["access"]}
    return {"ok": True}


@app.post("/_lapse")
async def k_lapse():
    S["lapsed"] = True
    return {"ok": True}


@app.post("/_product")
async def k_product(request: Request):
    S["product"] = (await request.json()).get("product") or "premium"
    return {"ok": True}


@app.get("/_state")
async def k_state():
    return {k: (sorted(v) if isinstance(v, set) else v) for k, v in S.items() if k not in ("access", "refresh", "codes", "calls")} | \
        {"progress_now": _progress()}


@app.get("/_calls")
async def k_calls():
    return S["calls"][-200:]


def main() -> None:
    import uvicorn

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8099)
    args = ap.parse_args()
    BASE["url"] = f"http://127.0.0.1:{args.port}"
    reset()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
