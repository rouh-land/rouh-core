"""The owner's worker subscriptions, in Anatomy Connections.

Uses the setup protocol and its owner gate. Only safe identity and usage metadata
cross the worker boundary; authentication always completes in the vendors' flow.
"""
import asyncio
import json
import logging

from django.http import Http404, JsonResponse

from rouh.one_client import OneRefused, OneUnavailable
from . import claude_signin, codex_signin

log = logging.getLogger("rouh.subscriptions")


async def card(provider: str) -> dict:
    ask = codex_signin._ask if provider == "codex" else claude_signin._ask
    status = await ask("status", timeout=40)
    plan = status.get("plan") if provider == "codex" else status.get("subscriptionType")
    method = status.get("method", "")
    on_plan = bool(status.get("signed_in") and method in ("chatgpt", "claude.ai", "oauth", "oauth_token")
                   and not status.get("api_key_through_proxy"))
    out = {**status, "on_plan": on_plan, "reached": True}
    if provider == "claude":
        from one.subscriptions import workspace
        out.update(plan=plan or "", workspace=workspace(str(plan or "")),
                   workspace_name=status.get("orgName") or "")
    if on_plan and not status.get("waiting") and not status.get("waiting_for_code"):
        out["limits"] = await ask("limits", timeout=25)
    return out


#: Google beside Claude Code and Codex since 10 December 2026 (Petar, on this page: "but I don't see
#: it here in connections", after Google was added to the first run's choice of a brain). It has no
#: plan to sign in with: its card is a key, checked with Google the way the first run checks one
#: (`firstrun.check_key`) and kept as the organisation's own Google key (`providerkeys.save`), the
#: one the Models page shows. Its card needs no worker, so it is there on any installation.
GOOGLE = "google"


async def google_card(user) -> dict:
    from rouh import providerkeys

    org = str(user.org_id)
    got = await asyncio.to_thread(providerkeys.typed_shown, GOOGLE, org)
    return {"reached": True, "kind": "key", "has": bool(got.get("has")), "source": got.get("source", ""),
            "last4": got.get("last4", ""), "saved_by": got.get("saved_by", ""),
            "saved_at": got.get("saved_at"), "where": providerkeys.WHERE.get(GOOGLE, "")}


async def google_endpoint(request):
    from rouh import new_owner, providerkeys
    from . import firstrun

    user = await request.auser()
    if request.method == "POST":
        try:
            body = json.loads(request.body)
        except (ValueError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict):
            return JsonResponse({"problem": "The request could not be read."}, status=400)
        do = body.get("do")
        by = str(getattr(user, "username", "") or "")
        if do == "remove":
            if body.get("confirmed") is not True:
                return JsonResponse({"problem": "Confirm Remove first."}, status=400)
            await asyncio.to_thread(providerkeys.save, str(user.org_id), GOOGLE, "", by=by)
        elif do == "key":
            raw = str(body.get("key") or "")
            if len(raw) > 2000:
                return JsonResponse({"problem": "That is not a Google key. Copy the key again from Google AI Studio."},
                                    status=400)
            own, key, _ = await asyncio.to_thread(new_owner.tidy, GOOGLE, raw, user)
            if own in firstrun.COMPANIES and own != GOOGLE:
                c = firstrun.COMPANIES[own]
                return JsonResponse({"problem": f"That is {'an' if own in ('anthropic', 'openai') else 'a'} "
                                                f"{c['name']} key. Google's keys start with AIza: copy one "
                                                "from Google AI Studio."}, status=400)
            shape = firstrun._shape(GOOGLE, key)
            if shape:
                return JsonResponse({"problem": shape}, status=400)
            got = await firstrun.check_key(GOOGLE, key, user)
            if got.state != "ok":
                return JsonResponse({"problem": got.said or "Google did not take this key."}, status=400)
            await asyncio.to_thread(providerkeys.save, str(user.org_id), GOOGLE, key, by=by)
            log.info("connections: a working Google key was kept")
        else:
            return JsonResponse({"problem": "Choose Check and save, or Remove."}, status=400)
    return JsonResponse(await google_card(user), headers={"Cache-Control": "no-store"})


async def endpoint(request, provider):
    if provider == GOOGLE:
        if not claude_signin._may(await request.auser()):
            raise Http404
        if request.method not in ("GET", "POST"):
            return JsonResponse({"problem": "Use GET or POST."}, status=405)
        return await google_endpoint(request)
    if not claude_signin.enabled() or not claude_signin._may(request.user) or provider not in ("claude", "codex"):
        raise Http404
    if request.method not in ("GET", "POST"):
        return JsonResponse({"problem": "Use GET or POST."}, status=405)
    ask = codex_signin._ask if provider == "codex" else claude_signin._ask
    try:
        if request.method == "POST":
            try:
                body = json.loads(request.body)
            except (ValueError, UnicodeDecodeError):
                return JsonResponse({"problem": "The request could not be read."}, status=400)
            if not isinstance(body, dict):
                return JsonResponse({"problem": "The request could not be read."}, status=400)
            do = body.get("do")
            allowed = ("start", "cancel", "logout", "code") if provider == "claude" else ("start", "cancel", "logout")
            if do not in allowed:
                return JsonResponse({"problem": "Choose a sign-in action."}, status=400)
            if do == "logout" and body.get("confirmed") is not True:
                return JsonResponse({"problem": "Confirm Sign out first."}, status=400)
            fields = {k: body[k] for k in ("code",) if k in body}
            await ask(do, timeout=100 if do == "code" else 60, **fields)
            if provider == "codex" and do == "start":
                # Signing in with a plan is an explicit choice of subscription billing.
                await ask("api_key", on=False)
        result = await card(provider)
        from rouh import clock
        from .common import who
        me = await asyncio.to_thread(who, request)
        result["zone"] = str(clock.zone_of(me))
        return JsonResponse(result, headers={"Cache-Control": "no-store"})
    except OneRefused as exc:
        return JsonResponse({"problem": str(exc)}, status=400, headers={"Cache-Control": "no-store"})
    except (OneUnavailable, asyncio.TimeoutError):
        return JsonResponse({"reached": False, "problem": "The worker is not answering. Press Refresh to try again."},
                            status=503, headers={"Cache-Control": "no-store"})
