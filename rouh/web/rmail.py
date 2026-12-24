"""Rmail, at /rmail: the inbox of Rouh's own address (`rouh/rmail.py`, `rmailpage.js`).

    GET  /api/rmail?view=&after=&q=&kind=&sender=   one list: how the address stands, the counts, the rows
    GET  /api/rmail/threads?ids=1,2&whole=1         conversations with their messages
    POST /api/rmail/act      {ids, do, to, at, text, was, lines}: later, aside, done, back, now, seen, new, move, mute,
                             unmute, trash, restore, rename, note, merge, undo; answers what each was, for Undo
    POST /api/rmail/sender   {id, verdict, box, bundled, notify}: the owner's word on a sender
    POST /api/rmail/reply    {id, text}: an answer to a conversation's last message, through rouh.land
    POST /api/rmail/write    {to, subject, text}: a new email to one person, where rouh.land has opened that
    GET  /api/rmail/file/<message>/<part>           a file that came with a message, always as a download

The owner's and nobody else's: everybody else signed in is told so.
"""
from __future__ import annotations

import asyncio
from urllib.parse import quote

from django.http import HttpRequest, HttpResponse

from .common import answer, body_of, only, refuse
from .google import Meter
from .rouhmail import NO_STORE, TOO_MANY, _owner

sends = Meter(20, 60.0)


async def _do(request, work, *, status: int = 409, tell: bool = False):
    from rouh import rmail

    me, no = await _owner(request)
    if no:
        return no
    try:
        got = await asyncio.to_thread(work, rmail, me)
    except rmail.Refused as exc:
        return refuse(str(exc), status)
    if tell:
        await rmail.moved(me)
    return answer(got, headers=NO_STORE)


@only("GET")
async def listing(request: HttpRequest):
    g = request.GET
    return await _do(request, lambda r, me: r.listing(me, g.get("view") or "inbox", after=g.get("after") or "", q=g.get("q") or "",
                                                      kind=g.get("kind") or "", sender=g.get("sender")), status=404)


@only("GET")
async def threads(request: HttpRequest):
    g = request.GET
    return await _do(request, lambda r, me: r.threads(me, (g.get("ids") or "").split(","), whole=g.get("whole") == "1"), status=404)


@only("POST")
async def act(request: HttpRequest):
    b = body_of(request)
    ids = b.get("ids") if isinstance(b.get("ids"), list) else []
    was = b.get("was") if isinstance(b.get("was"), list) else []
    return await _do(request, lambda r, me: r.act(me, ids, str(b.get("do") or ""), to=str(b.get("to") or ""), at=b.get("at"),
                                                  text=str(b.get("text") or ""), was=was, lines=b.get("lines") is True), tell=True)


@only("POST")
async def sender(request: HttpRequest):
    b = body_of(request)
    said = {k: b[k] for k in ("verdict", "box", "bundled", "notify") if k in b}
    return await _do(request, lambda r, me: r.decide(me, b.get("id"), **said), tell=True)


async def _send(request, work):
    me, no = await _owner(request)
    if no:
        return no
    if sends.too_many("send:" + str(me.user_id)):
        return refuse(TOO_MANY, 429)
    return await _do(request, work, tell=True)


@only("POST")
async def reply(request: HttpRequest):
    b = body_of(request)
    return await _send(request, lambda r, me: r.reply(me, b.get("id"), str(b.get("text") or "")))


@only("POST")
async def write(request: HttpRequest):
    b = body_of(request)
    return await _send(request, lambda r, me: r.write(me, str(b.get("to") or ""), str(b.get("subject") or ""), str(b.get("text") or "")))


@only("GET")
async def file(request: HttpRequest, message: int, part: int):
    from rouh import rmail

    me, no = await _owner(request)
    if no:
        return no
    try:
        name, data = await asyncio.to_thread(rmail.attachment, me, message, part)
    except rmail.Refused as exc:
        return refuse(str(exc), 404)
    # Never opened in Rouh's own address: whatever it is, it is saved.
    out = HttpResponse(data, content_type="application/octet-stream")
    out["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(name, safe='')}"
    out["X-Content-Type-Options"] = "nosniff"
    out["Content-Security-Policy"] = "sandbox; default-src 'none'"
    out["Cache-Control"] = "private, no-store"
    return out
