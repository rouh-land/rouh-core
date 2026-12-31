"""An organisation's row of model choices, read: whose models apply now, the row itself, and what it holds
as the choices of today.

`org_now` says which organisation, `_row` reads its row, and `_layer` with its helpers turns a set of
choices as a row or the standard keeps it, in any shape a row ever had, into tiers and uses that are still
something the organisation may have. `_shares_of` reads the totals toggle. `modeldefaults_now.Now` is what
is made of them. One part of `modeldefaults.py`.
"""
from __future__ import annotations

import logging

from . import modelstandard as standard
from .config import current_model, is_choice
from .modeldefaults_kinds import _MODELS, AUTO_FALLBACK, _is_model_id, company
from .modeldefaults_uses import BY_ID, Use
from .modelstandard import ANTHROPIC, OFF, OPENAI, TIERS

#: One log for the model choices, whichever of their files a line is written from.
log = logging.getLogger("rouh.modeldefaults")


def org_now(who=None) -> str:
    """The organisation whose models apply here and now.

    Whoever is asking, when that is known: the person on a request or a socket,
    or the speaker of the turn being answered (`tenancy.speaker`). With nobody
    - a feedback swept up in the background, a reminder that came due, a
    message from Telegram - the one person this install has, and failing that
    the default organisation. A guest is never whose models they are.
    """
    from .tenancy import DEFAULT_ORG_ID, GUEST_ORG, Tenancy, speaker

    for someone in (who, speaker()):
        org = getattr(someone, "org_id", "") or ""
        if org and org != GUEST_ORG:
            return org
    try:
        only = Tenancy().only_person()
    except Exception:              # no database to ask: the standard still answers
        only = None
    return getattr(only, "org_id", "") or DEFAULT_ORG_ID


def _row(org_id: str | None):
    org = org_id or org_now()
    try:
        from .models import ModelDefaults

        return ModelDefaults.objects.filter(org_id=org).first()
    except Exception:
        log.exception("the model choices for %s could not be read; using the standard", org)
        return None


def _tier_held(value, std: list) -> list | None:
    """A tier as a row holds it, as its ordered list of models, or None for one that is not
    usable any more. Since 24 October 2026 a tier is a list (`{"models": [...]}`); before,
    it was one OpenAI and one Anthropic model with a main one, which is read as the main
    model, then the other, then the standard's models of the providers it did not name,
    so nothing anybody ran on changes. Before the evening of 18 October 2026 a row held a
    tier as one model: that model first, then the standard's."""
    if isinstance(value, dict) and isinstance(value.get("models"), list):
        # Today's shape: the list as the organisation left it, with nothing added to it.
        return standard.ordered(current_model(str(m)) for m in value["models"]) or None
    if isinstance(value, list):
        return standard.ordered(current_model(str(m)) for m in value) or None
    if isinstance(value, str):
        model = current_model(value)
        got = [model] if is_choice(model) else []
    elif isinstance(value, dict):
        main = value.get("main") if value.get("main") in (OPENAI, ANTHROPIC) else ""
        picks = {k: current_model(str(value.get(k) or "")) for k in (OPENAI, ANTHROPIC)}
        if any(m and (m not in _MODELS or company(m) != k) for k, m in picks.items()):
            return None
        first = main or next((k for k in (ANTHROPIC, OPENAI) if picks[k]), "")
        got = [picks[k] for k in (first, OPENAI if first == ANTHROPIC else ANTHROPIC) if k and picks.get(k)]
    else:
        return None
    if not got:
        return None
    named = {company(m) for m in got}
    return got + [m for m in std if company(m) not in named and m not in got]


def _custom_of(value) -> list | None:
    """A use's model of its own (Custom), as its ordered list, from a list or one model id
    (as it was kept before 24 October 2026), or None for neither."""
    if isinstance(value, (list, tuple)):
        got = standard.ordered(current_model(str(m)) for m in value)
        return got or None
    if isinstance(value, str) and _is_model_id(value.strip()):
        model = current_model(value.strip())
        return [model] if is_choice(model) else None
    return None


def _choice_ok(use: Use, choice) -> bool:
    """Whether a use may be on this choice: a tier, off, or a list of models of its own
    (Custom), each of a provider it can ask."""
    if isinstance(choice, (list, tuple)):
        return bool(choice) and all(is_choice(m) and company(m) in use.providers for m in choice)
    if choice in TIERS:
        return True
    if choice == OFF:
        return use.can_be_off
    return False


def _read_choice(value):
    """A use's choice as a row or the standard keeps it: a tier, off, or a Custom list."""
    custom = _custom_of(value)
    if custom is not None:
        return custom
    choice = standard.tier_id(str(value or "").strip())
    if choice == standard.AUTO:      # a use on Auto before it was the page's one toggle
        choice = AUTO_FALLBACK
    return choice


def _layer(tiers, uses, doc) -> tuple[dict, dict]:
    """One set of choices as a row keeps it, only what is still something the
    organisation may have: tiers by their id, uses by theirs."""
    out_t, out_u = {}, {}
    tiers = dict(tiers or {})
    for t, v in tiers.items():
        # A row from before 23 October 2026 holds Best and Daily: Daily is Smart, and Best,
        # which no tier is any more, is left out (unless the row has no Daily to be Smart).
        if str(t).strip().lower() == "best" and any(k in tiers for k in ("daily", "smart", "recommended")):
            continue
        t = standard.tier_id(t)
        if t in TIERS:
            got = _tier_held(v, standard.tier_pick(t, doc))
            if got is not None:
                out_t[t] = got
    for u, v in dict(uses or {}).items():
        choice = _read_choice(v)
        if u in BY_ID and _choice_ok(BY_ID[u], choice):
            out_u[u] = choice
    return out_t, out_u


def _shares_of(row, org_id) -> bool:
    """The totals toggle as chosen, else its default: on only on the Creator Rouh. 185-07, item 12
    (15 December 2026): it read On on every Rouh that never chose, so the day the release side turns
    sending on (`config.model_outcomes_send`) every such Rouh would have sent. Never raises."""
    held = None if row is None else getattr(row, "share_totals", None)
    if held is not None:
        return bool(held)
    try:
        from . import lean

        return lean.preset(org_id) == "creator"
    except Exception:  # noqa: BLE001 - cannot be told: off
        log.exception("whether %s is the Creator Rouh could not be told; totals read off", org_id)
        return False
