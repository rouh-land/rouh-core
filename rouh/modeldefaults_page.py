"""What the Models page draws of the model choices (`shown`), and the same in sentences, as Rouh says it back
(`said`).

One part of `modeldefaults.py`.
"""
from __future__ import annotations

import logging

from . import modelstandard as standard
from .config import CHOICES_OF, EFFORT_NAMES, OPEN_PROVIDERS, PROVIDER_NAMES, PROVIDERS, model_name
from .modeldefaults_kinds import BOX_NAMES, BOXES, CHOICE_NAMES, CUSTOM, NONE, Pair, _same, company, is_custom
from .modeldefaults_now import Now
from .modeldefaults_reading import _read_choice
from .modeldefaults_roads import (_codex_here, _codex_instead, _codex_model_name, _codex_shown, _memory_shown,
                                  _plan_said, on_claude_code)
from .modeldefaults_uses import GROUPS, USES, Use
from .modeldefaults_writing import may_change
from .modelstandard import ANTHROPIC, BALANCED, BEST, MODE_NAMES, MODES, OFF, SAVER, TIER_NAMES, TIERS

#: One log for the model choices, whichever of their files a line is written from.
log = logging.getLogger("rouh.modeldefaults")

# --- what the page and the model are told ----------------------------------------------------

def _model_shown(model: str, doc: dict, now: "Now") -> dict:
    e = (doc.get("efforts") or {}).get(model) or {}
    level = str(e.get("effort") or "")
    return {"id": model, "name": model_name(model), "effort": level,
            "effort_name": _effort_name(level),
            "why": e.get("why") or "", "source": e.get("source") or "",
            "source_title": e.get("source_title") or "", "company": company(model),
            "company_name": PROVIDER_NAMES[company(model)], "has_key": now.can_ask(model)}


def _offered(provider: str, now: "Now") -> list:
    """The models a provider's column offers: its list, or for OpenRouter and your own server the
    models this organisation added (`providerkeys.models_of`), and any of theirs a tier or a use
    still holds, so one taken off the server can still be taken off a list."""
    if provider not in OPEN_PROVIDERS:
        return [m for m, _ in CHOICES_OF[provider]]
    from . import providerkeys

    out = [m["id"] for m in providerkeys.models_of(provider, now.org, now.cfg)]
    held = [m for t in TIERS for m in now.tier(t)] + [
        m for u in USES for m in (now.base_choice(u.id) if is_custom(now.base_choice(u.id)) else [])]
    return out + [m for m in dict.fromkeys(held) if company(m) == provider and m not in out]


def _effort_name(level: str) -> str:
    """A level as a row says it: a model that takes none (Haiku 4.5) says so too."""
    return "No reasoning" if level in ("none", "") else EFFORT_NAMES.get(level, level)


def _pair_shown(pair: Pair) -> dict:
    if pair.model in (OFF, NONE):
        return {"model": "", "model_name": "", "effort": "", "effort_name": "", "fallback": False}
    return {"model": pair.model, "model_name": model_name(pair.model), "effort": pair.effort,
            "effort_name": _effort_name(pair.effort), "fallback": pair.fallback}


def _list_shown(models: list, asked: str, doc: dict, now: "Now", use: Use | None = None) -> list:
    """An ordered list as a row draws it: each model with its provider, whether it can be
    asked here, and which one is the one asked."""
    out = []
    for m in models:
        shown = _model_shown(m, doc, now)
        shown["asked"] = m == asked
        if use is not None and not use.needs_key and company(m) not in OPEN_PROVIDERS:
            shown["has_key"] = True        # signs in by itself
        elif use is not None and use.claude_code_on_plan and company(m) == ANTHROPIC and now.on_plan():
            shown["has_key"] = True        # Claude Code on this Rouh's own Claude plan signs in by itself
        elif use is not None and use.claude_code_on_own and company(m) == ANTHROPIC and now.own_plan():
            shown["has_key"] = True        # Claude Code on the owner's own Rouh signs in by itself
        out.append(shown)
    return out


def shown(org_id: str | None = None, cfg=None, *, who=None) -> dict:
    """What the Models page draws, and what the tool says."""
    from . import providerkeys

    now = Now(org_id, cfg)
    doc, cfg = now.doc, now.cfg
    out = {"can_change": may_change(who),
           "mode": now.mode,
           "modes": [{"id": m, "name": MODE_NAMES[m], "why": standard.mode_why(m, doc)} for m in MODES],
           "mode_default": standard.default_mode(doc),
           "bar": now.bar, "bar_standard": standard.bar(doc), "bar_set": now.manual_bar is not None,
           "bar_why": str((doc.get("router") or {}).get("why") or ""),
           "auto": {b: now.auto_in(b) for b in BOXES},
           "differs": {b: now.differs(b) for b in BOXES},
           "can_undo": bool(now.undo),
           "locked": sorted(now.locked),
           "changed_by": getattr(now.row, "changed_by", "") or "",
           "changed_at": getattr(now.row, "changed_at", None),
           "providers": providerkeys.shown(now.org, cfg),
           "provider_names": dict(PROVIDER_NAMES),
           "share_totals": now.share_totals, "compare": now.compare,
           "codex_fallback": _codex_here(now.org), "codex": _codex_shown(now.org),
           "memory": _memory_shown(now.org),
           "compare_per_day": now.compare_per_day,
           "models": {p: [_model_shown(m, doc, now) for m in _offered(p, now)] for p in PROVIDERS},
           "tiers": [], "groups": list(GROUPS), "uses": []}
    for tier in TIERS:
        models = now.tier(tier)
        std = standard.tier_pick(tier, doc)
        first = next((m for m in models if now.can_ask(m)), NONE)
        main = _model_shown(first, doc, now) if first else {"name": "", "effort_name": ""}
        out["tiers"].append({
            "id": tier, "name": TIER_NAMES[tier], "models": _list_shown(models, first, doc, now),
            "model": first, "model_name": main["name"], "effort": main.get("effort", ""),
            "effort_name": main["effort_name"], "none": not first,
            "standard": list(std), "changed": not _same(models, std), "locked": tier in now.locked,
            "tier_why": (doc["tiers"][tier].get("why") or "")})
    # What each use would ask with nothing changed, for the dot in its own chooser.
    plain = Now.__new__(Now)
    plain.__dict__.update(now.__dict__)
    plain.auto_tiers, plain.auto_uses, plain.locked, plain.mode = True, True, set(), BALANCED
    for group in GROUPS:
        for use in (u for u in USES if u.group == group):
            choice = now.choice(use.id)
            rec = doc["uses"].get(use.id) or {}
            rec_choice = _read_choice(standard.tier_of_use(use.id, doc))
            options = ([{"id": OFF, "name": CHOICE_NAMES[OFF]}] if use.can_be_off else []) + [
                {"id": t, "name": TIER_NAMES[t], **_pair_shown(now.tier_pair(use.id, t))}
                for t in TIERS] + [{"id": CUSTOM, "name": CHOICE_NAMES[CUSTOM]}]
            pair = now.pair(use.id)
            listed = now.candidates(use, choice) if choice != OFF else []
            out["uses"].append({
                "id": use.id, "group": use.group, "name": use.name, "said": use.said,
                "tier": CUSTOM if is_custom(choice) else choice,
                "custom": list(choice) if is_custom(choice) else [],
                "list": _list_shown(listed, pair.model, doc, now, use),
                "recommended": CUSTOM if is_custom(rec_choice) else rec_choice,
                "recommended_why": rec.get("why") or "",
                "recommended_model": plain.pair(use.id).model if rec_choice != OFF else "",
                "only": use.only, "providers": list(use.providers), "needs": use.needs,
                # A run on a model of your own server uses no sign-in, so the sign-in is not said.
                "fallback_said": _plan_said(use, now, pair.model),
                "on_plan": (on_claude_code(use.id, now.org, pair.model) and not use.claude_code)
                or _codex_instead(use, now, pair.model),
                "codex_model": _codex_model_name(use, now, pair.model),
                "blocked": now.blocked(use.id),
                "off_said": use.off_said, "options": options,
                "changed": not _same(choice, rec_choice), "locked": use.id in now.locked,
                **_pair_shown(pair),
                # In Balanced, for the chats the service routes, the tier is picked per message;
                # Best and Saver move what nobody set by hand (`Now.choice`).
                "routed": now.routed(use.id), "moved": now.moved(use.id),
                "subscription": use.subscription})
    fetch = standard.fetched_said()
    out["standard"] = {"revision": doc.get("revision"), "published": doc.get("published"),
                       "source": doc.get("source"), "checked_at": fetch.get("at"),
                       "checked_ok": fetch.get("ok"), "url": cfg.model_standard_url}
    out["double_rate"] = standard.double_rate(doc)
    # What Ask AI answers with, which the This page side names.
    ask = now.pair("askai")
    out["work_model"], out["work_model_name"] = ask.model, model_name(ask.model)
    out["work_effort"] = ask.effort
    # Pictures and videos: their roles and providers (`rouh/media.py`), and what the picture
    # controls offer now, so a change here reaches the composer and the editor at once.
    from . import imaging, media

    try:
        out["media"] = media.shown(now.org, cfg)
        out["media"]["pictures"] = imaging.options(cfg, now.org)
    except Exception:                       # noqa: BLE001 - the text models still draw
        log.exception("the media models could not be read")
        out["media"] = None
    from .wording import ours

    return ours("", out)


def _names(models) -> str:
    return ", then ".join(f"{model_name(m)} ({m})" for m in models)


def said(org_id: str | None = None, cfg=None) -> str:
    """Everything in a few sentences, as the model says it back."""
    now = Now(org_id, cfg)

    def box_said(box: str) -> str:
        return (f"{BOX_NAMES[box]} ({box}) is on Auto: it follows the Rouh model service, "
                "except what is locked, and cannot be changed until its Auto is off."
                if now.auto_in(box) else
                f"{BOX_NAMES[box]} ({box}) has Auto off: its manual settings apply and no "
                "standard moves them; Sync makes them what the service says now.")

    mode_said = {BEST: "every chat message is answered on Smart",
                 BALANCED: (f"the router (OpenAI's Decisions API, or without an OpenAI key a plain "
                            f"easy-or-hard question to the cheapest model) reads each chat message and "
                            f"Cheaper answers only when it is at least {round(now.bar * 100)}% sure the "
                            "message is easy" + (" (a bar set by hand)" if now.manual_bar is not None else "")
                            + "; otherwise Smart"),
                 SAVER: ("every chat message is answered on Cheaper, and every use paid per token is on "
                         "Cheaper too; Claude Code and Codex runs keep their tier, on the subscription")}
    keys = [PROVIDER_NAMES[p] for p in PROVIDERS if now.keys.get(p)]
    lines = [f"The mode is {MODE_NAMES[now.mode]} [{now.mode}]: {mode_said[now.mode]}. The modes are "
             "best, balanced and saver.",
             "This Rouh can ask " + (", ".join(keys) if keys else "no provider at all")
             + " (a provider is asked only with a key; Google's, xAI's and OpenRouter's are typed into Anatomy, Behaviour, Models, and so is the address of a server of the organisation's own, such as Ollama; their models are written openrouter/<id> and local/<id>). "
             "Each tier is an ordered list of models across providers, and a use asks the first one "
             "on its list it has a key for.",
             f"The service's standard is {now.doc.get('revision')}.", box_said("tiers"), box_said("uses"),
             ("Anonymous daily totals are shared with rouh.land" if now.share_totals else
              "Anonymous daily totals are not shared") + "; blind comparisons are "
             + (f"on (at most {now.compare_per_day} a person a day)" if now.compare else "off") + "."]
    for tier in TIERS:
        models = now.tier(tier)
        first = now.tier_model(tier)
        std = standard.tier_pick(tier, now.doc)
        mark = "" if _same(models, std) else " (the standard's: " + _names(std) + ")"
        lines.append(f"{TIER_NAMES[tier]} [{tier}]: {_names(models)}; asked here: "
                     f"{model_name(first) if now.can_ask(first) else 'none, no key for any of them'}"
                     f"{mark}" + (", locked" if tier in now.locked else "") + ".")
    uses = []
    for use in USES:
        choice = now.choice(use.id)
        rec = _read_choice(standard.tier_of_use(use.id, now.doc))
        pair = now.pair(use.id)
        if choice == OFF:
            what = "off"
        elif now.routed(use.id):
            what = ("picked per message by the router: Cheaper when it is sure the message is easy, "
                    f"else {TIER_NAMES.get(choice, choice)}")
        elif not pair.model:
            what = (f"{'Custom' if is_custom(choice) else TIER_NAMES[choice]}, but no model on its list "
                    "can be asked here, so it does not run")
        else:
            what = (f"Custom ({_names(choice)}), so {model_name(pair.model)}" if is_custom(choice)
                    else f"{TIER_NAMES[choice]}, so {model_name(pair.model)}")
            what += (f" at {pair.effort}" if pair.effort and pair.effort != "none"
                     else ", with no reasoning")
            if pair.fallback:
                what += ", as one plain question, since its own provider has no key here"
        if now.moved(use.id):
            what += f" (moved there by {MODE_NAMES[now.mode]})"
        elif not _same(choice, rec):
            what += f" (the standard's: {CHOICE_NAMES.get(rec, 'Custom') if not is_custom(rec) else 'Custom'})"
        if use.id in now.locked:
            what += ", locked"
        uses.append(f"{use.name} [{use.id}]: {what}")
    lines.append("Each use of a model: " + "; ".join(uses) + ".")
    lines.append("Nothing that Reset to defaults would change." if not now.differs() else
                 "Some of it differs from the defaults, so Reset to defaults would change it.")
    return " ".join(lines)
