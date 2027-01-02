"""The page that takes an export from Notion, and its API (`rouh/notion_import.py`).

    GET  /api/notion-import/page      the page's own document, drawn in a frame on Rouh's page at /notion, for the
                                      reason the dream journal is: nothing that reads the screen sees a title
    GET  /api/notion-import/state?first=    the uploads (and with `first` the newest one's plan), with their counts, and whether there is a lock
    GET  /api/notion-import/plan?uid=       its groups, what is chosen for each, and what has been done
    GET  /api/notion-import/pages?uid=&topic=&under=&after=&taken=   a group's pages, the first ones or inside one, with
                                      what becomes of each and why; `taken` for those that are in Rouh
    GET  /api/notion-import/read?uid=&n=    one open page to be read
    GET  /api/notion-import/picture?uid=&n=&small=   a picture on one
    GET  /api/notion-import/pictures?uid=&topic=    which pictures of a group to show a few of
    GET  /api/notion-import/look?uid=       what Start would do, counted
    GET  /api/notion-import/problems?uid=&after=            what could not be read or has a gap
    GET  /api/notion-import/locked?uid=&under=&after=       locked things, still sealed *
    GET  /api/notion-import/sealed?uid=&n=  a locked page's words, still sealed *
    GET  /api/notion-import/keys?uid=&n=&after=             their sealed keys *
    POST /api/notion-import/begin     {"name", "size"}: a file is coming, or going on
    POST /api/notion-import/part?uid=&n=     8 MB of it, as it is
    POST /api/notion-import/finish    {"uid"}: all of it is here
    POST /api/notion-import/choose    {"uid", "topic" or "ns", "want"}: a choice, which does nothing yet
    POST /api/notion-import/claude    {"uid", "topic", "under"}: let Claude read a group, or a page and what is in it
    POST /api/notion-import/claude-stop   {"uid", "topic"}
    POST /api/notion-import/take      {"uid", "topic"}: choose what came of that reading
    POST /api/notion-import/put-back  {"uid", "ns"}: pages an earlier upload put into Rouh may go in again
    POST /api/notion-import/start     {"uid", "parts"}: do what was looked over (`rouh/notion_doing.py`)
    POST /api/notion-import/undo      {"uid", "run"}: take away what one of those made
    POST /api/notion-import/again     {"uid", "run"}: go on with one that stopped
    GET  /api/notion-import/mine?uid=       what it was taken to be, thing by thing (`rouh/notion_read.py`), where that is on
    GET  /api/notion-import/thing?uid=&id=      one of them: why, what it would become, and its first pages
    GET  /api/notion-import/inside?uid=&id=&under=&after=     more pages of it, or of what is inside one page
    GET  /api/notion-import/leaf?uid=&n=    one open page to be read, and what it is part of
    GET  /api/notion-import/five?uid=       five pages by chance
    GET  /api/notion-import/find?uid=&q=    pages by a part of their name
    POST /api/notion-import/understand {"uid", "id"}: read it all, or look inside one thing again
    POST /api/notion-import/is        {"uid", "id", "kind"}: what a thing is, or yes to it
    POST /api/notion-import/yes       {"uid", "ids"}: yes to several
    POST /api/notion-import/shut      {"uid", "id", "on"}: whether the plan locks it, which locks nothing
    POST /api/notion-import/apart     {"uid", "ns", "kind"}: some pages are something else
    POST /api/notion-import/whole     {"uid", "n", "kind"}: all that is in one page is one thing
    POST /api/notion-import/unfix     {"uid", "fix"}: the last of these taken back
    POST /api/notion-import/lock      {"uid", "n"}
    POST /api/notion-import/free      {"uid", "keys"}: out of the lock *
    POST /api/notion-import/delete    {"uid"}: all of an upload, for good

    * asks for `X-Dream-Proof`, which only an opened lock gives.

The lock itself is the dream journal's, made and opened through its own API. Only ever the signed-in person's own, and
no title is logged or in an address."""
from __future__ import annotations

import asyncio
import secrets

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from rouh import notion_doing as doing
from rouh import notion_import as ni
from rouh import notion_look
from rouh import notion_plan as np
from rouh import notion_read as nr

from .common import only
from .dream_journal import _do, _get, _post


def policy(nonce: str, here: str) -> str:
    """What the page may do: its own three scripts, and these two sets of addresses."""
    return "; ".join((
        "default-src 'none'", f"script-src 'nonce-{nonce}'", f"style-src 'nonce-{nonce}'",
        f"connect-src {here}/api/notion-import/ {here}/api/dream-journal/", "img-src 'self' data:", "font-src 'self'", "form-action 'none'",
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


def _picture(raw: bytes, kind: str) -> HttpResponse:
    """A picture out of a page, which a browser may only draw."""
    return HttpResponse(raw, content_type=kind, headers={
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Content-Disposition": "inline",
        "Content-Security-Policy": "default-src 'none'; sandbox", "Cross-Origin-Resource-Policy": "same-origin"})


state = _get(lambda me, proof, q: (nr.first(me) if nr.on(me) else np.first(me)) if q.get("first") == "1" else {**ni.state(me), "understands": nr.on(me)})
mine = _get(lambda me, proof, q: nr.mine(me, q.get("uid")))
thing = _get(lambda me, proof, q: nr.thing(me, q.get("uid"), _n(q, "id")))
inside = _get(lambda me, proof, q: nr.inside(me, q.get("uid"), _n(q, "id"), _n(q, "under"), _n(q, "after")))
leaf = _get(lambda me, proof, q: nr.leaf(me, q.get("uid"), _n(q, "n")))
five = _get(lambda me, proof, q: nr.five(me, q.get("uid")))
find = _get(lambda me, proof, q: nr.find(me, q.get("uid"), q.get("q", "")))
understand = _post(lambda me, proof, b: nr.understand(me, b.get("uid"), max(0, _int(b, "id"))))
is_ = _post(lambda me, proof, b: nr.is_(me, b.get("uid"), _int(b, "id"), b.get("kind")))
yes = _post(lambda me, proof, b: nr.yes(me, b.get("uid"), b.get("ids")))
shut = _post(lambda me, proof, b: nr.shut(me, b.get("uid"), _int(b, "id"), b.get("on")))
apart = _post(lambda me, proof, b: nr.apart(me, b.get("uid"), b.get("ns"), b.get("kind")))
whole = _post(lambda me, proof, b: nr.whole(me, b.get("uid"), _int(b, "n"), b.get("kind")))
unfix = _post(lambda me, proof, b: nr.unfix(me, b.get("uid"), _int(b, "fix")))
plan = _get(lambda me, proof, q: np.plan(me, q.get("uid")))
pages = _get(lambda me, proof, q: np.pages(me, q.get("uid"), q.get("topic", ""), _n(q, "under"), _n(q, "after"), q.get("taken", "")))
read = _get(lambda me, proof, q: np.read(me, q.get("uid"), _n(q, "n")))
picture = _get(lambda me, proof, q: _picture(*(np.small(np.picture(me, q.get("uid"), _n(q, "n"))[0]) if q.get("small") == "1" else np.picture(me, q.get("uid"), _n(q, "n")))))
pictures = _get(lambda me, proof, q: np.pictures(me, q.get("uid"), q.get("topic", "")))
sealed = _get(lambda me, proof, q: np.sealed(me, proof, q.get("uid"), _n(q, "n")))
look = _get(lambda me, proof, q: doing.look(me, q.get("uid")))
problems = _get(lambda me, proof, q: ni.problems(me, q.get("uid"), _n(q, "after")))
locked = _get(lambda me, proof, q: ni.locked(me, proof, q.get("uid"), _n(q, "under"), _n(q, "after")))
keys = _get(lambda me, proof, q: ni.keys(me, proof, q.get("uid"), _n(q, "n"), _n(q, "after")))
begin = _post(lambda me, proof, b: ni.begin(me, b.get("name"), b.get("size")))
link = _post(lambda me, proof, b: ni.begin_link(me, b.get("url")))
finish = _post(lambda me, proof, b: ni.finish(me, b.get("uid")))
choose = _post(lambda me, proof, b: np.choose(me, b.get("uid"), str(b.get("topic") or ""), b.get("ns"), str(b.get("want") or "")))
claude = _post(lambda me, proof, b: notion_look.start(me, b.get("uid"), str(b.get("topic") or ""), _int(b, "under")))
claude_stop = _post(lambda me, proof, b: notion_look.stop(me, b.get("uid"), str(b.get("topic") or "")))
take = _post(lambda me, proof, b: np.take(me, b.get("uid"), str(b.get("topic") or "")))
put_back = _post(lambda me, proof, b: np.put_back(me, b.get("uid"), b.get("ns")))
start = _post(lambda me, proof, b: doing.start(me, b.get("uid"), b.get("parts")))
undo = _post(lambda me, proof, b: doing.undo(me, b.get("uid"), b.get("run")))
again = _post(lambda me, proof, b: doing.again(me, b.get("uid"), b.get("run")))
lock = _post(lambda me, proof, b: ni.lock(me, b.get("uid"), _int(b, "n")))
free = _post(lambda me, proof, b: ni.free(me, proof, b.get("uid"), b.get("keys")))
delete = _post(lambda me, proof, b: ni.delete(me, b.get("uid")))


@only("POST")
async def part(request: HttpRequest):
    return await _do(request, lambda me, proof: ni.put(me, request.GET.get("uid"), _n(request.GET, "n"), request.body))
