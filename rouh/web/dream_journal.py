"""The dream journal's page and its API (`rouh/dream_journal.py`).

    GET  /api/dream-journal/page             the journal's own document, drawn in a frame on Rouh's page at
                                             /dream-journal: none of Rouh's other scripts run in it
    GET  /api/dream-journal/state            is there one, its public key and its sealed ways in
    POST /api/dream-journal/start            {"public_key", "proof_hash", "ways"}: make it
    POST /api/dream-journal/pin              {"check"}: what the PIN opens, for the right check; tries are counted
    POST /api/dream-journal/add              {"uid", "sealed"}: keep a dream; needs nothing opened
    GET  /api/dream-journal/dreams?before=   a page of sealed dreams *
    POST /api/dream-journal/change           {"uid", "sealed", "rev"} *
    POST /api/dream-journal/delete           {"uid"} *
    POST /api/dream-journal/ways/add         {"way"} *
    POST /api/dream-journal/ways/remove      {"id"} *
    POST /api/dream-journal/erase            every way in is lost: erase it in seven days

    * asks for `X-Dream-Proof`, which only an opened journal can give.

Only ever the signed-in person's own (`who`). Nothing that arrives here is readable, and nothing of it is
logged. The page's policy (`policy`) is part of the lock: only its own scripts run, and they can send to
`/api/dream-journal/` and to no other address, so not even a mistake in them could hand a dream on. Its document is
under /api/ because the copy a device keeps of Rouh's page for no connection (`sw.js`) never answers there.
"""
from __future__ import annotations

import asyncio
import secrets

from django.http import HttpRequest
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from .common import answer, body_of, only, refuse, who

NO_STORE = {"Cache-Control": "no-store"}


def policy(nonce: str, api: str) -> str:
    """What the page may do. `api` ends in a slash, so it covers the addresses under it and no others."""
    return "; ".join((
        "default-src 'none'", f"script-src 'nonce-{nonce}'", f"style-src 'nonce-{nonce}'",
        f"connect-src {api}", "img-src 'self' data:", "form-action 'none'", "base-uri 'none'", "frame-ancestors 'self'"))


@only("GET")
@ensure_csrf_cookie
async def page(request: HttpRequest):
    nonce = secrets.token_urlsafe(18)
    response = await asyncio.to_thread(render, request, "rouh/dream_journal.html", {"nonce": nonce})
    response["Content-Security-Policy"] = policy(nonce, f"{request.scheme}://{request.get_host()}/api/dream-journal/")
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["Permissions-Policy"] = "microphone=(), camera=(), geolocation=(), browsing-topics=()"
    response["Cross-Origin-Opener-Policy"] = "same-origin"
    return response


async def _do(request: HttpRequest, run):
    """`run(journal module, person, proof)`, with each thing that can be wrong said in words."""
    from rouh import dream_journal as dj

    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    proof = request.headers.get("X-Dream-Proof", "")[:200]
    try:
        return answer(await asyncio.to_thread(run, dj, me, proof), headers=NO_STORE)
    except dj.Locked as exc:
        return refuse(str(exc), 403)
    except dj.Wrong as exc:
        return refuse(str(exc), 429 if isinstance(exc, dj.Wait) else 403, wait_until=exc.wait_until)
    except dj.Clash as exc:
        return refuse(str(exc), 409)
    except dj.Gone as exc:
        return refuse(str(exc), 404)
    except ValueError as exc:
        return refuse(str(exc), 400)


@only("GET")
async def state(request: HttpRequest):
    return await _do(request, lambda dj, me, proof: dj.state(me))


@only("POST")
async def start(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda dj, me, proof: dj.start(me, b))


@only("POST")
async def pin(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda dj, me, proof: dj.try_pin(me, b.get("check")))


@only("POST")
async def add(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda dj, me, proof: dj.add(me, b.get("uid"), b.get("sealed")))


@only("GET")
async def dreams(request: HttpRequest):
    before = request.GET.get("before", "")
    before = int(before) if before.isascii() and before.isdigit() and len(before) < 18 else 0
    return await _do(request, lambda dj, me, proof: dj.dreams(me, proof, before))


@only("POST")
async def change(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda dj, me, proof: dj.change(me, proof, b.get("uid"), b.get("sealed"), b.get("rev")))


@only("POST")
async def delete(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda dj, me, proof: dj.delete(me, proof, b.get("uid")))


@only("POST")
async def ways_add(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda dj, me, proof: dj.add_way(me, proof, b.get("way")))


@only("POST")
async def ways_remove(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda dj, me, proof: dj.remove_way(me, proof, b.get("id")))


@only("POST")
async def erase(request: HttpRequest):
    return await _do(request, lambda dj, me, proof: dj.erase(me))
