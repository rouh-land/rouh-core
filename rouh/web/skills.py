"""Anatomy, Connections, Skills, at /anatomy/connections/skills (`rouh/skill_hub.py`).

    GET  /api/settings/skills                 the skills in the workspace (from a catalog, with source,
                                              licence and version, or the workspace's own), how big
                                              each catalog is, and whether this person may install
    GET  /api/settings/skills/search?q=&catalog=both|clawhub|hermes
                                              skills whose words match, from ClawHub and the Hermes
                                              Skills Hub; what the catalogs wrote is shown as their text
    POST /api/settings/skills/look            {catalog, ref}: fetch it into memory, run nothing, check
                                              its licence and safety; what would happen, and a token
    POST /api/settings/skills/install         {token, seen, override?}: install exactly what was looked at
    POST /api/settings/skills/remove          {name}: take an installed skill out (set aside, for Undo)
    POST /api/settings/skills/restore         {name}: Undo: put the skill just removed back

Installing and removing change the workspace every job reads, so only an administrator of the
organisation may do them, and only an administrator may install anyway what a check refused.
"""
from __future__ import annotations

import asyncio
import logging

from django.http import HttpRequest

from .clock import _signed_in, their_clock
from .common import answer, body_of, only, refuse
from .google import Meter

log = logging.getLogger("rouh.web.skills")
NO_STORE = {"Cache-Control": "no-store"}
meter = Meter(30, 60.0)
TOO_MANY = "That is too many searches at once. Wait a minute."


async def _me(request):
    return await asyncio.to_thread(_signed_in, request)


def _admin(me) -> bool:
    return bool(getattr(me, "is_admin", False))


def _who(me) -> str:
    return str(getattr(me, "name", "") or getattr(me, "username", "") or getattr(me, "user_id", "") or "someone")


async def _page(me) -> dict:
    from rouh import skill_hub

    got = await asyncio.to_thread(skill_hub.listing)
    got["counts"] = await asyncio.to_thread(skill_hub.counts)
    got["can_install"] = _admin(me)
    return got


@only("GET")
@their_clock
async def page(request: HttpRequest):
    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    return answer(await _page(me), headers=NO_STORE)


@only("GET")
@their_clock
async def search(request: HttpRequest):
    from rouh import skill_hub

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if meter.too_many("skills:" + str(me.user_id)):
        return refuse(TOO_MANY, 429)
    try:
        got = await asyncio.to_thread(skill_hub.search, request.GET.get("q", ""), request.GET.get("catalog", "both"))
    except skill_hub.Refused as exc:
        return refuse(str(exc), 400)
    except Exception:  # noqa: BLE001
        log.exception("a skill search failed")
        return refuse("The search did not work. Try again.", 500)
    return answer(got, headers=NO_STORE)


@only("POST")
@their_clock
async def look(request: HttpRequest):
    from rouh import skill_hub

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if meter.too_many("skills:" + str(me.user_id)):
        return refuse(TOO_MANY, 429)
    body = body_of(request)
    try:
        rev = await skill_hub.look(str(body.get("catalog") or ""), str(body.get("ref") or ""), who=me)
    except skill_hub.Refused as exc:
        return refuse(str(exc), 400)
    except Exception:  # noqa: BLE001
        log.exception("a skill could not be looked at")
        return refuse("The skill could not be fetched. Try again.", 500)
    rev["can_install"] = _admin(me)
    return answer(rev, headers=NO_STORE)


@only("POST")
@their_clock
async def install(request: HttpRequest):
    from rouh import skill_hub

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if not _admin(me):
        return refuse("Installing a skill changes what every job reads, so only an administrator can.", 403)
    body = body_of(request)
    try:
        rec = await asyncio.to_thread(skill_hub.install, str(body.get("token") or ""), by=_who(me),
                                      override=str(body.get("override") or ""), may_override=True,
                                      seen=str(body.get("seen") or ""))
    except skill_hub.Refused as exc:
        return refuse(str(exc), 400, **(await _page(me)))
    except Exception:  # noqa: BLE001
        log.exception("a skill could not be installed")
        return refuse("The skill could not be installed. Nothing was changed.", 500, **(await _page(me)))
    return answer({"ok": True, "installed": rec["name"], "said": f"Installed {rec['title']}.", **(await _page(me))},
                  headers=NO_STORE)


@only("POST")
@their_clock
async def remove(request: HttpRequest):
    from rouh import skill_hub

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if not _admin(me):
        return refuse("Removing a skill changes what every job reads, so only an administrator can.", 403)
    body = body_of(request)
    try:
        got = await asyncio.to_thread(skill_hub.remove, str(body.get("name") or ""), by=_who(me))
    except skill_hub.Refused as exc:
        return refuse(str(exc), 400, **(await _page(me)))
    return answer({"ok": True, "removed": got["name"], "said": f"Removed {got['title']}.", **(await _page(me))},
                  headers=NO_STORE)


@only("POST")
@their_clock
async def restore(request: HttpRequest):
    from rouh import skill_hub

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if not _admin(me):
        return refuse("Only an administrator can put a skill back.", 403)
    body = body_of(request)
    try:
        got = await asyncio.to_thread(skill_hub.restore, str(body.get("name") or ""), by=_who(me))
    except skill_hub.Refused as exc:
        return refuse(str(exc), 400, **(await _page(me)))
    return answer({"ok": True, "restored": got["name"], "said": f"Put {got['title']} back.", **(await _page(me))},
                  headers=NO_STORE)
