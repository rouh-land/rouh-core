"""Anatomy, Behaviour, Permissions, at /anatomy/behaviour/permissions (`rouh/unrestricted.py`).

    GET  /api/permissions        the mode now and when it ends, the flips, What Rouh did, what is
                                 still asked in every mode, what rouh-open has open, and what the
                                 switch opens for the runs (`rouh/run_access.py`)
    POST /api/permissions        {mode, how, hours}: the owner's own press of the switch; how is
                                 "hours" or "permanent" ("until_back" is still taken)
    POST /api/permissions/undo   {id}: one row of What Rouh did put back, where its service allows
    POST /api/permissions/browser {name, on}: one of the three protections of Rouh in Your Browser
                                 (`rouh/browser_protections.py`), the owner's own press, no second step
    POST /api/permissions/host   {on}: Your runs may use this Mac (`rouh/mac_host.py`), the owner's own
                                 press, taken by Rouh for Mac at its next look; only where Rouh for
                                 Mac looks after this Rouh
    POST /api/permissions/intro  {act}: the owner's answer to the card that asks once more, after
                                 setup (`rouh/mode_intro.py`): "kept", "closed", "restricted" or
                                 "unrestricted", the last two the same press as the switch, through
                                 the same `OwnerPress.of`

Reading needs a sign-in. The switch is the owner's alone: `unrestricted.OwnerPress.of` takes this
signed-in POST, which Django's CSRF check has let through (this view is never csrf_exempt), and
refuses anyone but the installation's owner. Nothing else in Rouh can make that press.
"""
from __future__ import annotations

import asyncio
import logging

from django.http import HttpRequest

from rouh import mode_intro

from .clock import _signed_in, their_clock
from .common import answer, body_of, only, refuse

log = logging.getLogger("rouh.web.permissions")
NO_STORE = {"Cache-Control": "no-store"}


def _access(me) -> list[dict]:
    """What the switch opens for the owner's runs (`rouh/run_access.py`): the five rouh-open
    items, each in Restricted and in Unrestricted, and whether its standing access is ready.
    An empty list when it cannot be read, which the page says."""
    try:
        from rouh import run_access

        return [dict(one) for one in run_access.items(me)]
    except Exception:  # noqa: BLE001 - the page says it could not be read
        log.exception("what the switch opens could not be read")
        return []


def _browser(me) -> list[dict]:
    try:
        from rouh import browser_protections

        return browser_protections.for_page(str(me.user_id), str(me.org_id))
    except Exception:  # noqa: BLE001 - the page draws without them and says so
        log.exception("the browser protections could not be read")
        return []


def _preset() -> str:
    """The Rouh's kind (`rouh/lean.py`): an Installed one folds away what only builders use."""
    try:
        from rouh import lean

        return str(lean.preset() or "")
    except Exception:  # noqa: BLE001 - the page draws as it always did
        log.exception("the preset could not be read for Permissions")
        return ""


def _page(me, most: int = 100) -> dict:
    from rouh import unrestricted

    mode = unrestricted.current(me)
    return {"mode": mode.as_dict(), "flips": unrestricted.flips(me),
            "did": unrestricted.feed(me, most), "did_total": unrestricted.feed_total(me),
            "still_asks": list(unrestricted.STILL_ASKS_PAGE.values()),
            "preset": _preset(),
            "grants": unrestricted.grants_open(), "access": _access(me),
            "browser": _browser(me),
            "most_hours": unrestricted.MOST_HOURS, "offered_hours": list(unrestricted.OFFERED_HOURS),
            "can_change": bool(getattr(me, "is_admin", False)) and unrestricted._is_owner(me)}


@only("GET", "POST")
@their_clock
async def page(request: HttpRequest):
    from rouh import unrestricted

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if request.method == "GET":
        try:
            most = max(1, min(2000, int(request.GET.get("most") or 100)))
        except ValueError:
            most = 100
        return answer({"ok": True, **await asyncio.to_thread(_page, me, most)}, headers=NO_STORE)
    body = body_of(request)

    def press():
        made = unrestricted.OwnerPress.of(request, me)
        return unrestricted.flip(made, str(body.get("mode") or ""), str(body.get("how") or ""),
                                 body.get("hours"))

    try:
        await asyncio.to_thread(press)
        # The key proxy hears the switch at once, not at its next look (`rouh/run_access.py`).
        from rouh import run_access

        await run_access.now()
    except unrestricted.NotAPress as exc:
        return refuse(str(exc), 403)
    except ValueError as exc:
        return refuse(str(exc), 400)
    except Exception:  # noqa: BLE001 - said plainly, and the log has why
        log.exception("the mode could not be switched")
        return refuse("That could not be saved. Try again.", 500)
    return answer({"ok": True, **await asyncio.to_thread(_page, me)}, headers=NO_STORE)


@only("POST")
@their_clock
async def undo(request: HttpRequest):
    from rouh import unrestricted

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if not (getattr(me, "is_admin", False) and await asyncio.to_thread(unrestricted._is_owner, me)):
        return refuse("Only the owner of this Rouh can undo what it did.", 403)
    try:
        ident = int(body_of(request).get("id"))
    except (TypeError, ValueError):
        return refuse("Which one?", 400)
    # The server's own loop goes with it: Google's, iCloud's and Slack's clients are run there.
    got = await asyncio.to_thread(unrestricted.undo, me, ident, asyncio.get_running_loop())
    page_now = await asyncio.to_thread(_page, me)
    if not got["ok"]:
        return refuse(got["said"], 400, **page_now)
    return answer({"ok": True, "said": got["said"], **page_now}, headers=NO_STORE)


@only("POST")
@their_clock
async def browser(request: HttpRequest):
    """One protection of Rouh in Your Browser on or off: Petar, 8 December 2026, "I want them to be in
    my settings with a toggle. By default, let's have them ON". The owner's own press, nothing else."""
    from rouh import browser_protections, unrestricted

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)

    def press():
        made = unrestricted.OwnerPress.of(request, me)
        return browser_protections.switch(made, str(body.get("name") or ""), bool(body.get("on")))

    try:
        await asyncio.to_thread(press)
    except unrestricted.NotAPress as exc:
        return refuse(str(exc).replace("change its mode", "switch its protections"), 403)
    except ValueError as exc:
        return refuse(str(exc), 400)
    except Exception:  # noqa: BLE001 - said plainly, and the log has why
        log.exception("a browser protection could not be switched")
        return refuse("That could not be saved. Try again.", 500)
    return answer({"ok": True, **await asyncio.to_thread(_page, me)}, headers=NO_STORE)


@only("POST")
@their_clock
async def host(request: HttpRequest):
    """Your runs may use this Mac, on or off: Petar, 11 December 2026, "a toggle somewhere ... we should be
    able to do it post-factum". The same switch as Rouh for Mac's Settings; the owner's own press only."""
    from rouh import mac_host, unrestricted

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)

    def press():
        made = unrestricted.OwnerPress.of(request, me)
        return mac_host.press(made, bool(body.get("on")))

    try:
        await asyncio.to_thread(press)
        from rouh import run_access

        await run_access.now()
    except unrestricted.NotAPress as exc:
        return refuse(str(exc).replace("change its mode", "switch this"), 403)
    except ValueError as exc:
        return refuse(str(exc), 400)
    except Exception:  # noqa: BLE001 - said plainly, and the log has why
        log.exception("the Mac's switch could not be pressed")
        return refuse("That could not be saved. Try again.", 500)
    return answer({"ok": True, **await asyncio.to_thread(_page, me)}, headers=NO_STORE)


@only("POST")
@their_clock
async def intro(request: HttpRequest):
    """The second ask's answer (`rouh/mode_intro.py`). A switch is a press of the switch, made here, in
    the one view that may make one; Keep and a close only put the card away for good."""
    from rouh import unrestricted

    me = await asyncio.to_thread(_signed_in, request)
    if me is None:
        return refuse("Sign in first.", 401)
    act = str(body_of(request).get("act") or "")
    if act not in mode_intro.CHOICES:
        return refuse("Keep, switch or close.", 400)
    if act in (unrestricted.RESTRICTED, unrestricted.UNRESTRICTED):
        def press():
            made = unrestricted.OwnerPress.of(request, me)
            return unrestricted.flip(made, act, how=unrestricted.PERMANENT if act == unrestricted.UNRESTRICTED else "",
                                     where="the card that asks once more after setup")

        try:
            await asyncio.to_thread(press)
            from rouh import run_access

            await run_access.now()
        except unrestricted.NotAPress as exc:
            return refuse(str(exc), 403)
        except Exception:  # noqa: BLE001 - said plainly, and the log has why
            log.exception("the mode could not be switched from the card")
            return refuse("That could not be saved. Try again, or switch it in Permissions.", 500)
    elif not (getattr(me, "is_admin", False) and await asyncio.to_thread(unrestricted._is_owner, me)):
        return refuse("Only the owner of this Rouh answers this.", 403)
    got = await asyncio.to_thread(mode_intro.answered, me, act)
    mode = await asyncio.to_thread(unrestricted.current, me)
    now = "unrestricted" if mode.unrestricted else "restricted"
    said = mode_intro.AGAIN.get(f"done_{act}") or mode_intro.AGAIN["kept"][now]
    return answer({"ok": True, **got, "mode": mode.as_dict(), "said": said}, headers=NO_STORE)
