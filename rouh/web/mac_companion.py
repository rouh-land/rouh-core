# SPDX-License-Identifier: Apache-2.0
"""Rouh for Mac's own addresses (`rouh/mac_companion.py`, the Desktop Companion spec).

Each is signed by the Mac's device key exactly as a phone's call is (`rouh/mobile.py`,
`check_request`), open past the gate for that reason, and answers nothing without it:

    GET  /api/mobile/glance      the menu bar's line: working, waiting or idle, next, approvals waiting
    POST /api/mobile/send        Send to Rouh: {note, text, url, files: [{name, type, b64}]} -> a chat being
                                 answered when it has a note, else a task (Shortcuts, and apps before 0.5.27)
    POST /api/mobile/ask         Ask Rouh's bar: {id, text, files} -> a chat being answered (`rouh/mac_ask.py`)
    POST /api/mobile/ask/files   a file for it, a piece at a time
    GET  /api/mobile/ask/<id>    how that answer stands, and its words, for apps before 0.5.26
    POST /api/mobile/events      a watched folder's news: {kind: "files.changed", folder, added, changed}

The commands themselves come to the Mac over `/ws/device` (`rouh/device_socket.py`) and go back on
`/api/mobile/commands/<id>/result` (`rouh/mobile_commands.py`), the same as every device's.
"""
from __future__ import annotations

import asyncio

from django.http import HttpRequest
from django.views.decorators.csrf import csrf_exempt

from .common import answer, body_of, only
from .mobile import NO_STORE, _phone, _refused, _signed

try:  # The Mac's place in the shared command framework, as soon as the addresses are read.
    from rouh import mac_companion as _companion

    _companion.register()
except Exception:  # noqa: BLE001 - the routes still answer; register() is called again on use
    pass


@csrf_exempt
@only("GET")
async def glance(request: HttpRequest):
    from rouh import mac_companion

    # Rouh for Mac before 0.5.20 took any 401 or 403 here for "this Mac was removed" and never came back: one
    # look signed before the Mac slept and sent after it woke cost the person their pairing (24 December 2026).
    return await _phone(request, mac_companion.glance, soft=True)


@csrf_exempt
@only("POST")
async def send(request: HttpRequest):
    from rouh import mac_ask, mac_companion

    body = body_of(request)
    if mac_ask.is_request(body):
        # A note is a request: answered in a chat, never a task nobody reads (25 December 2026).
        async def ask(rec):
            if await mac_ask.is_owner(rec):
                return await mac_ask.from_send(rec, body)
            return await asyncio.to_thread(mac_companion.send, rec, body)
        return await _mac(request, ask)
    return await _phone(request, lambda rec: mac_companion.send(rec, body))


async def _mac(request: HttpRequest, fn):
    """`_phone` for what has to run on Rouh's own loop, such as a turn: `await fn(rec)`, for a Mac only."""
    from rouh import mac_companion, mobile

    try:
        rec = await asyncio.to_thread(_signed, request)
        mac_companion._is_mac(rec)
        return answer(await fn(rec), headers=NO_STORE)
    except mobile.Refused as exc:
        return _refused(exc)


@csrf_exempt
@only("POST")
async def ask(request: HttpRequest):
    from rouh import mac_ask

    body = body_of(request)
    return await _mac(request, lambda rec: mac_ask.take(rec, body))


@csrf_exempt
@only("POST")
async def ask_files(request: HttpRequest):
    from rouh import mac_ask

    body = body_of(request)
    return await _mac(request, lambda rec: mac_ask.take_piece(rec, body))


@csrf_exempt
@only("GET")
async def ask_state(request: HttpRequest, ident: str):
    from rouh import mac_ask

    return await _mac(request, lambda rec: mac_ask.state(rec, ident))


@csrf_exempt
@only("POST")
async def events(request: HttpRequest):
    from rouh import mac_companion

    body = body_of(request)
    return await _phone(request, lambda rec: mac_companion.on_event(rec, body))
