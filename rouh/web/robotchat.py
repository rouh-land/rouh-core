"""The Robot chat's addresses (`rouh/robotchat.py`), and connecting a robot (`rouh/devices.py`), all signed in.

    POST /api/robot/chat       {chat}: the person's Robot chat, made if it is not there yet; or, with no robot
                               connected, {setup}: the page that explains one, and no chat is made
    GET  /api/robot            their robot, whether it is on the line now, whether Rouh's voice is on, the address a
                               robot finds Rouh at where this page's own is not it, the Robot chat there is, and whether there
                               is a projector
    POST /api/robot/connect    {origin}: the program for a new robot, with its key in it, and the name of its file
    POST /api/robot/off        {name}: end that robot's key, and its line if it is open

Robot in the navigation calls the first and opens what it answers with; the Robot page (`robotpage.js`) the others.
"""
from __future__ import annotations

import asyncio

from django.http import HttpRequest

from .common import answer, body_of, only, refuse, who

NO_STORE = {"Cache-Control": "no-store"}


@only("POST")
async def chat(request: HttpRequest):
    from rouh import robotchat

    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if not await asyncio.to_thread(robotchat.connected, me):
        return answer({"ok": True, "setup": robotchat.SETUP}, headers=NO_STORE)
    cid = await asyncio.to_thread(robotchat.ensure_chat, me)
    return answer({"ok": True, "chat": cid, "title": robotchat.CHAT_TITLE}, headers=NO_STORE)


def _me(request: HttpRequest):
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False) or getattr(user, "is_guest", False):
        return None
    return who(request)


def _reachable(origin: str) -> tuple[str, bool]:
    """(the address a robot is given, whether only this same computer can reach it). A Rouh opened on its own
    computer is at 127.0.0.1, which on the robot is the robot itself, so its address on the relay is given."""
    from urllib.parse import urlsplit

    from rouh import relay

    try:
        here = (urlsplit(origin).hostname or "").lower() in ("localhost", "127.0.0.1", "::1")
    except ValueError:
        return origin, False  # refused by `devices.connect_robot`
    if not here:
        return origin, False
    held = relay.read()
    outside = relay.preferred_address(held) if held.get("on") else ""
    return (outside, False) if outside else (origin, True)


def _lines(me, name: str) -> list:
    """The open sockets of this person's robot of that name."""
    from rouh import runtime

    return [s for s in list(runtime.Hub.sockets) if s.device is not None and not s.closed
            and s.device.get("name") == name and str(s.device.get("user_id")) == str(me.user_id)
            and str(s.device.get("org_id")) == str(me.org_id)]


@only("GET")
async def robot(request: HttpRequest):
    from rouh import devices, projector, robotchat, runtime

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    rows = await asyncio.to_thread(devices.robots, str(me.user_id), str(me.org_id))
    here = f"{request.scheme}://{request.get_host()}"
    address, here_only = await asyncio.to_thread(_reachable, here)
    return answer({"here_only": here_only, "address": "" if address == here else address,
                   "chat": await asyncio.to_thread(robotchat.kept_chat, me),
                   "projector": (await asyncio.to_thread(projector.state, str(me.user_id), str(me.org_id)))["set_up"],
                   "robots": [r | {"online": bool(_lines(me, r["name"]))} for r in rows],
                   "voice": bool(runtime.ears.ready and runtime.voice.ready)}, headers=NO_STORE)


@only("POST")
async def connect(request: HttpRequest):
    from rouh import devices

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    origin, _ = await asyncio.to_thread(_reachable, str(body_of(request).get("origin") or ""))
    try:
        name, text = await asyncio.to_thread(devices.connect_robot, str(me.user_id), str(me.org_id), origin)
    except ValueError as exc:
        return refuse(str(exc), 422)
    except devices.AlreadyConnected as exc:
        return refuse(str(exc), 409)
    return answer({"ok": True, "name": name, "file": text}, headers=NO_STORE)


@only("POST")
async def off(request: HttpRequest):
    from rouh import devices

    me = await asyncio.to_thread(_me, request)
    if me is None:
        return refuse("Sign in first.", 401)
    name = str(body_of(request).get("name") or "")[:32]
    mine = await asyncio.to_thread(devices.robots, str(me.user_id), str(me.org_id))
    if name not in [r["name"] for r in mine]:
        return refuse("That robot is not connected.", 404)
    ended = await asyncio.to_thread(devices.revoke, str(me.user_id), str(me.org_id), name)
    # The key is read only as the line opens, so an open one is closed here, or it would go on until it dropped.
    for line in _lines(me, name):
        await line.ws.hang_up()
    return answer({"ok": True, "ended": ended}, headers=NO_STORE)
