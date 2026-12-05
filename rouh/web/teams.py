"""Settings, Connections, Microsoft Teams, at /anatomy/connections/teams (`rouh/teams.py`).

    GET  /api/settings/teams               the Microsoft app (its client and tenant ids, the
                                           secret's last four), the redirect address and the
                                           permissions to register, the administrator-consent
                                           link, and this person's connection
    POST /api/settings/teams/app           {client_id, tenant_id, client_secret}: an administrator
                                           keeps the organisation's Microsoft app; the secret is
                                           sealed, never echoed
    POST /api/settings/teams/app/remove
    GET  /auth/teams/start                 off to Microsoft's own sign-in
    GET  /auth/teams/callback              back from it (tokens kept), or back from an
                                           administrator's consent for the organisation
    POST /api/settings/teams/check         ask Graph now what Rouh reaches
    POST /api/settings/teams/disconnect    forget this person's tokens

The state and the PKCE verifier of a sign-in are kept in the browser's own session, so it can be
finished only in the browser that started it, by the person who started it, once, within
`teams.STATE_LIFE`. A secret typed here goes straight to the server and never through a chat or
a model.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
import urllib.parse

from django.http import HttpRequest, HttpResponseRedirect

from .clock import _signed_in, their_clock
from .common import answer, body_of, only, public_base, refuse
from .google import Meter

log = logging.getLogger("rouh.web.teams")
NO_STORE = {"Cache-Control": "no-store"}
SESSION_KEY = "teams_consent"
meter = Meter()
TOO_MANY = "That is too many attempts. Wait a minute."


async def _me(request):
    return await asyncio.to_thread(_signed_in, request)


async def _page(request, me) -> dict:
    from rouh import teams

    return await asyncio.to_thread(teams.public, me, public_base(request))


def _back(said: str = "", *, bad: bool = False) -> HttpResponseRedirect:
    """To the Teams section of Anatomy, with what happened to say there once."""
    from rouh import teams

    q = urllib.parse.urlencode({"teams": "error" if bad else "said", "say": said[:400]}) if said else ""
    return HttpResponseRedirect(teams.PAGE + ("?" + q if q else ""), status=303)


async def _do(request, work):
    from rouh import teams
    from rouh.encryption import NotEncryptable

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)
    try:
        said = await work(me, body)
    except teams.Refused as exc:
        return refuse(str(exc), 400, **(await _page(request, me)))
    except teams.Lapsed:
        return refuse("Microsoft Teams needs connecting again.", 409, **(await _page(request, me)))
    except (teams.NotSetUp, teams.TeamsError) as exc:
        return refuse(str(exc), 409, **(await _page(request, me)))
    except NotEncryptable:
        return refuse("Secrets cannot be kept safely on this machine yet, so nothing was kept.", 500,
                      **(await _page(request, me)))
    except Exception:  # noqa: BLE001 - never says what was typed
        log.exception("a Teams settings change failed")
        return refuse("That could not be saved. Try again.", 500, **(await _page(request, me)))
    finally:
        body.pop("client_secret", None)
    return answer({"ok": True, "said": said, **(await _page(request, me))}, headers=NO_STORE)


@only("GET")
@their_clock
async def page(request: HttpRequest):
    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    return answer(await _page(request, me), headers=NO_STORE)


@only("POST")
@their_clock
async def save_app(request: HttpRequest):
    from rouh import teams

    async def go(me, body):
        await asyncio.to_thread(teams.save_app, me, client_id=body.get("client_id") or "",
                                tenant_id=body.get("tenant_id") or "",
                                client_secret=body.pop("client_secret", "") or "")
        return "Saved. Now press Connect to sign in to your Microsoft account."
    return await _do(request, go)


@only("POST")
@their_clock
async def remove_app(request: HttpRequest):
    from rouh import teams

    async def go(me, body):
        await asyncio.to_thread(teams.remove_app, me)
        return "Rouh has forgotten the Microsoft app."
    return await _do(request, go)


@only("POST")
@their_clock
async def check(request: HttpRequest):
    from rouh import teams

    async def go(me, body):
        if meter.too_many("check:" + str(me.user_id)):
            raise teams.Refused(TOO_MANY)
        return await asyncio.to_thread(teams.check, me)
    return await _do(request, go)


@only("POST")
@their_clock
async def disconnect(request: HttpRequest):
    from rouh import teams

    async def go(me, body):
        await asyncio.to_thread(teams.disconnect, me)
        return ("Rouh has forgotten your Microsoft sign-in. To take Rouh off your account entirely, remove it "
                "under Apps and services at myaccount.microsoft.com.")
    return await _do(request, go)


@only("GET")
async def start(request: HttpRequest):
    """Off to Microsoft's own sign-in page, with a state and a PKCE verifier of this browser's own."""
    from rouh import teams

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if meter.too_many("start:" + str(me.user_id)):
        return _back(TOO_MANY, bad=True)
    app = await asyncio.to_thread(teams.app_of, me.org_id)
    if app is None or not (app.client_id and app.tenant_id and app.secret_sealed):
        return _back("The Microsoft app is not set up yet: its client ID, tenant ID and secret come first.", bad=True)
    state, verifier = teams.new_state(), teams.new_verifier()
    await request.session.aset(SESSION_KEY, {"state": state, "verifier": verifier, "user_id": str(me.user_id),
                                             "org_id": str(me.org_id), "at": time.time()})
    return HttpResponseRedirect(teams.consent_url(app, state, verifier, public_base(request)), status=303)


def _microsoft_said(request) -> str:
    """Microsoft's reason for an error, in words: its AADSTS code and the first sentence."""
    said = " ".join(str(request.GET.get("error_description") or "").split())
    code = re.search(r"AADSTS\d+", said)
    first = re.split(r"(?<=\.)\s", re.sub(r"^AADSTS\d+:\s*", "", said), maxsplit=1)[0][:240]
    return (first + (f" ({code.group(0)})" if code else "")).strip()


@only("GET")
async def callback(request: HttpRequest):
    """Back from Microsoft: an administrator's consent said back, or the state checked and spent and
    the code changed for tokens."""
    from rouh import teams

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    if meter.too_many("callback:" + str(me.user_id)):
        return _back(TOO_MANY, bad=True)
    if request.GET.get("state") == teams.CONSENT_STATE:
        # An administrator's consent changes nothing here: Microsoft keeps it. Connect again picks it up.
        if request.GET.get("admin_consent", "").lower() == "true":
            return _back("Your organisation agreed. Press Check now to pick it up.")
        return _back("The administrator consent did not go through: " + (_microsoft_said(request) or "Microsoft refused it."),
                     bad=True)
    issued = await request.session.apop(SESSION_KEY, None) or {}
    state = request.GET.get("state") or ""
    if not state or state != issued.get("state") or time.time() - float(issued.get("at") or 0) > teams.STATE_LIFE:
        return _back("That Microsoft sign-in was not started here, or took too long, so it was not used.", bad=True)
    if issued.get("user_id") != str(me.user_id) or issued.get("org_id") != str(me.org_id):
        return _back("That Microsoft sign-in was started by somebody else, so it was refused.", bad=True)
    refused = request.GET.get("error") or ""
    if refused:
        if refused == "access_denied" and "AADSTS65004" in str(request.GET.get("error_description") or ""):
            return _back("You did not give Rouh permission, so nothing was connected.", bad=True)
        return _back("Microsoft refused the sign-in: " + (_microsoft_said(request) or refused), bad=True)
    code = request.GET.get("code") or ""
    if not code:
        return _back("Microsoft came back without a sign-in code. Press Connect again.", bad=True)
    try:
        conn = await asyncio.to_thread(teams.finish, me, code, str(issued.get("verifier") or ""), public_base(request))
    except teams.Lapsed as exc:
        return _back(f"{exc} Check the Microsoft app's client ID, secret and redirect URI, then press Connect again.", bad=True)
    except (teams.NotSetUp, teams.TeamsError, teams.Refused) as exc:
        return _back(str(exc), bad=True)
    except Exception:  # noqa: BLE001
        log.exception("teams: finishing the sign-in failed")
        return _back("The sign-in with Microsoft did not finish. Press Connect again.", bad=True)
    return _back(f"Connected as {conn.name or conn.email or 'your Microsoft account'}.")
