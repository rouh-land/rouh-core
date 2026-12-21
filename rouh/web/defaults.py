"""Settings for the models: the mode, the router's bar, two tiers, the choice of every
use, locks, and the Auto toggle and Sync of each box.

    GET  /api/settings/models            what the Models page draws
    POST /api/settings/models            one change:
         {"which": "mode", "mode"}         best, balanced or saver
         {"which": "bar", "bar"}           the router's bar set by hand (0.5 to 1), or
                                           null to follow the service's
         {"which": "<tier>", "models"}     a tier's whole ordered list of models
         {"which": "<tier>", "model"}      one model moved to the front of a tier's list
         {"which": "<tier>", "main"}       a provider's first model moved to the front
         {"which": "<use>", "tier"}        a use on a tier, or "off"
         {"which": "<use>", "models"}      a use on models of its own (Custom), in order
         {"which": "share", "on"}          the anonymous daily totals shared or not
         {"which": "compare", "on", "per_day"}  the blind comparisons on or off
         {"which": "<item>", "lock"}       a tier or a use locked (true) or not (false)
         {"which": "auto", "on", "box"}    Auto on in a box, "tiers" or "uses" (the service;
                                           while either is on, the day's counts and double
                                           calls) or off (the manual settings)
         {"which": "sync", "box"}          Sync: the box's manual settings made the
                                           service's, once; "changed" says how many
         {"which": "fetch"}                Fetch now: the service's standard fetched from
                                           rouh.land this moment; "fetched_new" says
                                           whether it said anything new
         {"which": "undo_sync"}            what the last Sync or Reset changed, put back
         {"which": "reset", "box"}         the box's manual settings not locked back to the
                                           defaults
         {"which": "media", "role", "model"}  a picture or video role on a model
                                           (`rouh/media.py`), or "" for its defaults
    GET  /api/settings/models/share      what would be sent today, exactly, and what double
                                         calls cost this month
    GET  /api/settings/models/sent       exactly what was last sent, or kept as what would
                                         have been sent, for "See exactly what was sent"
    POST /api/settings/models/keys       {"provider": "google", "xai" or "fal", "key"}: an
                                         organisation's own key kept sealed, or removed
                                         with an empty one; never given back
                                         {"provider": "local" or "openrouter", "url", "key",
                                         "models"}: a server of its own or OpenRouter (G23),
                                         sealed; an empty url (local) or key (OpenRouter)
                                         removes it
    POST /api/models/vote                {"token", "vote"}: a blind comparison's vote
                                         (`rouh/modelvotes.py`)

They are the organisation's, like its Google app, and only its administrators
may change them: which model answers decides what everybody in it is answered
with and what that costs. Anybody in it may read them. `rouh/modeldefaults.py`
holds what they mean and where they are kept, and `rouh/modeloutcomes.py` what
is shared; this file is only the routes.
"""
from __future__ import annotations

import logging

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import modeldefaults, modeloutcomes
from rouh.config import config

from .common import answer, body_of, only, refuse, who

log = logging.getLogger("rouh.modeldefaults")

NOT_ADMIN = "Only an administrator of your organisation can change these."


@only("GET", "POST")
async def settings_models(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)

    def now():
        # When each key was last asked, and the key to start with (`rouh/first_settled.py`, piece B).
        from rouh import first_settled

        return {**modeldefaults.shown(me.org_id, config, who=me), **first_settled.models_extra(me)}

    # Whether this Rouh's own Claude Code is on a Claude plan, which the page says beside each use that runs
    # there (`claude_plan`, task 182).
    from rouh import claude_plan, codex_plan

    await claude_plan.know()
    await codex_plan.know()
    if request.method == "GET":
        return answer(await sync_to_async(now)())
    if not modeldefaults.may_change(me):
        return refuse(NOT_ADMIN, 403, **(await sync_to_async(now)()))
    sent = body_of(request)
    by = me.name or me.email or me.user_id
    if str(sent.get("which") or "") == "media":
        from rouh import media

        try:
            await sync_to_async(media.put)(me.org_id, str(sent.get("role") or ""),
                                           str(sent.get("model") or ""), by=by)
        except media.Refused as exc:
            return refuse(str(exc), 400, **(await sync_to_async(now)()))
        from rouh import runtime

        await runtime.announce_model_defaults()
        return answer({"ok": True, **(await sync_to_async(now)())})
    if str(sent.get("which") or "") == "fetch":
        new = await sync_to_async(modeldefaults.fetch_now)(config)
        if new is None:
            return refuse("The newest model choices could not be fetched from rouh.land. "
                          "Try again in a few minutes.", 502,
                          **(await sync_to_async(now)()))
        from rouh import runtime

        await runtime.announce_model_defaults()
        return answer({"ok": True, "fetched_new": new, **(await sync_to_async(now)())})
    try:
        changed = await sync_to_async(modeldefaults.put)(
            me.org_id, str(sent.get("which") or ""),
            model=str(sent.get("model") or "") or None,
            tier=str(sent.get("tier") or "") or None,
            main=str(sent.get("main") or "") or None,
            lock=bool(sent["lock"]) if "lock" in sent else None,
            on=bool(sent["on"]) if sent.get("on") is not None else None,
            box=str(sent.get("box") or "") or None, mode=str(sent.get("mode") or "") or None,
            bar=sent.get("bar") if "bar" in sent else None,
            models=[str(m) for m in sent["models"]] if isinstance(sent.get("models"), list) else None,
            per_day=sent.get("per_day") if "per_day" in sent else None, by=by, cfg=config)
    except modeldefaults.Refused as exc:
        return refuse(str(exc), 400, **(await sync_to_async(now)()))
    from rouh import runtime

    await runtime.announce_model_defaults()
    return answer({"ok": True, "changed": changed, **(await sync_to_async(now)())})


@only("GET")
async def settings_models_share(request: HttpRequest):
    """Exactly what Auto sends rouh.land today, and what double calls cost this month, for
    the (i) beside each Auto toggle."""
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    return answer(await sync_to_async(modeloutcomes.preview)(me.org_id, config))


@only("GET")
async def settings_models_sent(request: HttpRequest):
    """Exactly what this organisation last sent rouh.land, or kept as what would have been
    sent while sending is a dry run: the payload itself, as JSON, with nothing added to it."""
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    import json

    from django.http import HttpResponse

    said = await sync_to_async(modeloutcomes.last_sent)(me.org_id)
    response = HttpResponse(json.dumps(said, indent=2, ensure_ascii=False) + "\n",
                            content_type="application/json; charset=utf-8")
    response["Cache-Control"] = "no-store"
    return response


@only("POST")
async def settings_models_keys(request: HttpRequest):
    """An organisation's own Google or xAI key, kept sealed (`rouh/providerkeys.py`), or
    removed. Only its administrators; the answer is the Models page again, which says only
    whether a key is set and its last four characters."""
    from rouh import providerkeys

    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)

    def now():
        # When each key was last asked, and the key to start with (`rouh/first_settled.py`, piece B).
        from rouh import first_settled

        return {**modeldefaults.shown(me.org_id, config, who=me), **first_settled.models_extra(me)}

    if not modeldefaults.may_change(me):
        return refuse(NOT_ADMIN, 403, **(await sync_to_async(now)()))
    sent = body_of(request)
    provider = str(sent.get("provider") or "").strip().lower()
    if provider in providerkeys.SERVERS:
        # OpenRouter, or a server of the organisation's own by its address (G23): its address, its key
        # (absent keeps the one kept) and the models it offers, checked against what it lists first.
        try:
            kept = await sync_to_async(providerkeys.save_server)(
                me.org_id, provider, url=str(sent.get("url") or ""),
                key_=str(sent["key"]) if sent.get("key") is not None else None,
                models=sent.get("models") or [], by=me.name or me.email or me.user_id,
                check=not sent.get("remove"))
        except providerkeys.Refused as exc:
            return refuse(str(exc), 400, **(await sync_to_async(now)()))
        from rouh import runtime

        await runtime.announce_model_defaults()
        if kept and provider == providerkeys.PICTURES:
            # Said beside the Save on the page: that the server answered, and that the model named is
            # the one it has, not the box's example (trial 1103).
            said = (f"Saved. Rouh reached your picture server, and it draws your pictures there now, "
                    f"with {', '.join(kept[:8])}, instead of OpenAI.")
        else:
            said = (f"Saved, with {len(kept)} model{'s' if len(kept) != 1 else ''}: " + ", ".join(kept[:8])
                    + ("..." if len(kept) > 8 else "") + ". Put one on a tier, or on a use, below." if kept
                    else "Removed.")
        return answer({"ok": True, **(await sync_to_async(now)()), "said": said})
    # A key pasted with what was around it, or into the other company's box, is cleaned and kept as
    # its own company's (`rouh/new_owner.py`, key_clean); off, it is what was typed.
    from rouh import new_owner

    said_moved = ""
    if str(sent.get("key") or "").strip():
        provider, sent["key"], said_moved = await sync_to_async(new_owner.tidy)(provider, sent.get("key"), me)
        sent["provider"] = provider
    if provider in providerkeys.CHAT_OWN:
        # This Rouh's own Anthropic or OpenAI key: checked and kept the way the first run does it,
        # in the keys folder the key proxy reads, and given to Rouh's calls at once (no restart).
        from . import claude_signin, firstrun

        key = "".join(str(sent.pop("key", "") or "").split())
        if not providerkeys.own_writable():
            return refuse("This server's own key is set where the server runs, not here.", 400,
                          **(await sync_to_async(now)()))
        said = firstrun._shape(provider, key)
        if not said:
            got = await firstrun.check_key(provider, key, request.user)
            said = "" if got.state == "ok" else got.said
        if said:
            return refuse(said, 400, **(await sync_to_async(now)()))
        await sync_to_async(claude_signin.keep_key)(key, provider)
        key = ""
        from rouh import runtime

        await runtime.announce_model_defaults()
        return answer({"ok": True, **(await sync_to_async(now)()), **({"said": said_moved} if said_moved else {})})
    try:
        await sync_to_async(providerkeys.save)(me.org_id, str(sent.get("provider") or ""),
                                               str(sent.get("key") or ""),
                                               by=me.name or me.email or me.user_id)
    except providerkeys.Refused as exc:
        return refuse(str(exc), 400, **(await sync_to_async(now)()))
    from rouh import runtime

    await runtime.announce_model_defaults()
    return answer({"ok": True, **(await sync_to_async(now)())})


@only("POST")
async def models_vote(request: HttpRequest):
    """A blind comparison's vote: A, B, Tie, Neither or Skip, by its one-time token."""
    from rouh import modelvotes

    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    sent = body_of(request)
    try:
        await sync_to_async(modelvotes.vote)(me, str(sent.get("token") or ""), str(sent.get("vote") or ""))
    except modelvotes.Refused as exc:
        return refuse(str(exc), 400)
    return answer({"ok": True})
