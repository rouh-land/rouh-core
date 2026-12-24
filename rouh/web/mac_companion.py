# SPDX-License-Identifier: Apache-2.0
"""Rouh for Mac's own addresses (`rouh/mac_companion.py`, the Desktop Companion spec).

Each is signed by the Mac's device key exactly as a phone's call is (`rouh/mobile.py`,
`check_request`), open past the gate for that reason, and answers nothing without it:

    GET  /api/mobile/glance      the menu bar's line: working, waiting or idle, next, approvals waiting
    POST /api/mobile/send        Send to Rouh: {note, text, url, files: [{name, type, b64}]} -> a task
    POST /api/mobile/events      a watched folder's news: {kind: "files.changed", folder, added, changed}

The commands themselves come to the Mac over `/ws/device` (`rouh/device_socket.py`) and go back on
`/api/mobile/commands/<id>/result` (`rouh/mobile_commands.py`), the same as every device's.
"""
from __future__ import annotations

from django.http import HttpRequest
from django.views.decorators.csrf import csrf_exempt

from .common import body_of, only
from .mobile import _phone

try:  # The Mac's place in the shared command framework, as soon as the addresses are read.
    from rouh import mac_companion as _mac

    _mac.register()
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
    from rouh import mac_companion

    body = body_of(request)
    return await _phone(request, lambda rec: mac_companion.send(rec, body))


@csrf_exempt
@only("POST")
async def events(request: HttpRequest):
    from rouh import mac_companion

    body = body_of(request)
    return await _phone(request, lambda rec: mac_companion.on_event(rec, body))
