"""What of the models leaves this Rouh, as the organisation chose it: the anonymous daily totals, the blind
comparisons, and the model a second opinion is asked of.

`shares` and `compares` are the two choices, each apart from Auto; `compare_per_day` and `double_rate` how
often, and `second_opinion` which model of another provider answers beside the first. They are changed with
`modeldefaults_writing.put_share`. One part of `modeldefaults.py`.
"""
from __future__ import annotations

from . import modelstandard as standard
from .modeldefaults_kinds import Pair, company, is_custom
from .modeldefaults_now import Now
from .modeldefaults_reading import _row, _shares_of
from .modeldefaults_uses import BY_ID
from .modelstandard import OFF, SMART, TIERS


def shares(org_id: str | None = None) -> bool:
    """Whether this organisation sends its anonymous daily totals to rouh.land: its own
    toggle, "Share anonymous totals with rouh.land" (Petar, 24 October 2026), on unless
    turned off, and no longer Auto's. Whether they really leave is `config.model_outcomes_send`
    (`rouh/modeloutcomes.py`)."""
    return _shares_of(_row(org_id), org_id)


def compares(org_id: str | None = None) -> bool:
    """Whether this organisation takes part in blind comparisons: its own toggle, off until
    somebody turns it on, because a comparison sends the person's own request to a second
    provider (`rouh/modelvotes.py`). Double calls, which do the same, run only then too."""
    row = _row(org_id)
    return False if row is None else bool(getattr(row, "compare", False))


def compare_per_day(org_id: str | None = None) -> int:
    """At most this many comparisons a person a day: 1 to start (Petar: "start with at most 1
    comparison per person per day, adjustable")."""
    row = _row(org_id)
    try:
        return 1 if row is None else max(0, int(getattr(row, "compare_per_day", 1)))
    except (TypeError, ValueError):
        return 1


def double_rate(org_id: str | None = None) -> float:
    """The share of read-only answers nobody is there to judge that is asked of a second
    model too: the standard's with blind comparisons on, and none otherwise."""
    return standard.double_rate() if compares(org_id) else 0.0


def second_opinion(use_id: str, first: str, org_id: str | None = None, cfg=None) -> Pair | None:
    """The model a double call or a blind comparison asks beside `first`: the first model on
    the same list from another provider that can be asked here, so the two answers come from
    two providers; else, with only one provider, nothing. Only a use that can ask more than
    one provider."""
    now = Now(org_id, cfg)
    use = BY_ID.get(use_id)
    if use is None or use.only:
        return None
    choice = now.choice(use_id)
    if choice == OFF:
        return None
    tier = choice if (choice in TIERS or is_custom(choice)) else SMART
    models = now.candidates(use, tier)
    if is_custom(tier):
        models += now.candidates(use, SMART)
    for model in models:
        if model != first and company(model) != company(first) and now.can_ask(model):
            return Pair(model, standard.effort(model, now.doc))
    return None
