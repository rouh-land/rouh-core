"""The page that takes an export from Notion, and its API (`rouh/notion_import.py`).

    GET  /api/notion-import/page      the page's own document, drawn in a frame on Rouh's page at /notion, for the
                                      reason the dream journal is: nothing that reads the screen sees a title
    GET  /api/notion-import/state     the uploads, with their counts, and whether there is a lock
    GET  /api/notion-import/items?uid=&under=&grp=&after=   open things: inside one, or the first of a group
    GET  /api/notion-import/problems?uid=&after=            what could not be read or has a gap
    GET  /api/notion-import/locked?uid=&under=&after=       locked things, still sealed *
    GET  /api/notion-import/keys?uid=&n=&after=             their sealed keys *
    POST /api/notion-import/begin     {"name", "size"}: a file is coming, or going on
    POST /api/notion-import/part?uid=&n=     8 MB of it, as it is
    POST /api/notion-import/finish    {"uid"}: all of it is here
    POST /api/notion-import/move      {"uid", "n", "grp"}
    POST /api/notion-import/undo      {"uid", "runs"}
    POST /api/notion-import/lock      {"uid", "n"}
    POST /api/notion-import/free      {"uid", "grp", "keys"}: out of the lock *
    POST /api/notion-import/delete    {"uid"}: all of an upload, for good

    * asks for `X-Dream-Proof`, which only an opened lock gives.

The lock itself is the dream journal's, made and opened through its own API. Only ever the signed-in person's own, and
no title is logged or in an address."""
from __future__ import annotations

import asyncio
import secrets

from django.http import HttpRequest
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from rouh import notion_import as ni

from .common import only
from .dream_journal import _do, _get, _post


def policy(nonce: str, here: str) -> str:
    """What the page may do: its own two scripts, and these two sets of addresses."""
    return "; ".join((
        "default-src 'none'", f"script-src 'nonce-{nonce}'", f"style-src 'nonce-{nonce}'",
        f"connect-src {here}/api/notion-import/ {here}/api/dream-journal/", "img-src 'self' data:", "form-action 'none'",
        "base-uri 'none'", "frame-ancestors 'self'"))


@only("GET")
@ensure_csrf_cookie
async def page(request: HttpRequest):
    nonce = secrets.token_urlsafe(18)
    response = await asyncio.to_thread(render, request, "rouh/notion_import.html", {"nonce": nonce})
    response["Content-Security-Policy"] = policy(nonce, f"{request.scheme}://{request.get_host()}")
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["Permissions-Policy"] = "microphone=(), camera=(), geolocation=(), browsing-topics=()"
    response["Cross-Origin-Opener-Policy"] = "same-origin"
    return response


def _n(q, name: str) -> int:
    said = q.get(name, "")
    return int(said) if said.isascii() and said.isdigit() and len(said) < 9 else -1


def _int(b, name: str) -> int:
    return b[name] if type(b.get(name)) is int else -1


state = _get(lambda me, proof, q: ni.state(me))
items = _get(lambda me, proof, q: ni.items(me, q.get("uid"), _n(q, "under"), q.get("grp", ""), _n(q, "after")))
problems = _get(lambda me, proof, q: ni.problems(me, q.get("uid"), _n(q, "after")))
locked = _get(lambda me, proof, q: ni.locked(me, proof, q.get("uid"), _n(q, "under"), _n(q, "after")))
keys = _get(lambda me, proof, q: ni.keys(me, proof, q.get("uid"), _n(q, "n"), _n(q, "after")))
begin = _post(lambda me, proof, b: ni.begin(me, b.get("name"), b.get("size")))
link = _post(lambda me, proof, b: ni.begin_link(me, b.get("url")))
finish = _post(lambda me, proof, b: ni.finish(me, b.get("uid")))
move = _post(lambda me, proof, b: ni.move(me, b.get("uid"), _int(b, "n"), str(b.get("grp") or "")))
undo = _post(lambda me, proof, b: ni.undo(me, b.get("uid"), b.get("runs")))
lock = _post(lambda me, proof, b: ni.lock(me, b.get("uid"), _int(b, "n")))
free = _post(lambda me, proof, b: ni.free(me, proof, b.get("uid"), str(b.get("grp") or ""), b.get("keys")))
delete = _post(lambda me, proof, b: ni.delete(me, b.get("uid")))


@only("POST")
async def part(request: HttpRequest):
    return await _do(request, lambda me, proof: ni.put(me, request.GET.get("uid"), _n(request.GET, "n"), request.body))
