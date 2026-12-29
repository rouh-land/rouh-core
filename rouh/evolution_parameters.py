"""Tuning's numbers and its guiding prompt, as the person keeps them (EVOLUTION.md, "Parameters").

How many genes a night and of which kinds, what a new trial starts with, and the words that guide every
place a model picks or invents ideas for development. One row per person."""
from __future__ import annotations

import logging

from .evolution_words import (
    DEFAULTS, KINDS, KIND_NAMES, MOST, NEEDED_MOST, TRIAL_DEFAULTS, TRIAL_MOST_DAYS, Refused, _cut,
    _models, _now, _whose)

log = logging.getLogger("rouh.evolution")


def spread(total: int, weights: dict) -> dict:
    """`total` over the four kinds in the proportions `weights` gives, whole numbers adding up
    to it exactly (largest remainder; ties to the cheaper kind). All-zero weights spread as the
    proposal's mix does."""
    total = max(0, min(MOST, int(total)))
    base = {k: max(0, int(weights.get(k) or 0)) for k in KINDS}
    if not sum(base.values()):
        base = {k: DEFAULTS[k] for k in KINDS}
    whole = sum(base.values())
    exact = {k: total * base[k] / whole for k in KINDS}
    out = {k: int(exact[k]) for k in KINDS}
    left = total - sum(out.values())
    for k in sorted(KINDS, key=lambda k: (-(exact[k] - out[k]), KINDS.index(k)))[:left]:
        out[k] += 1
    return out


def clean_parameters(sent: dict) -> dict:
    """What was sent, as Parameters keeps it, or Refused saying what is wrong. Every number is
    whole and 0 to 20, and the kinds add up to the genes a night."""
    if not isinstance(sent, dict):
        raise Refused("Send the genes a night and the four kinds.")
    out = {}
    for key in ("total",) + KINDS:
        value = sent.get(key)
        if isinstance(value, bool) or value is None or value == "":
            raise Refused(f"{_param_name(key)} needs a whole number from 0 to {MOST}.")
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise Refused(f"{_param_name(key)} needs a whole number from 0 to {MOST}.") from None
        if number != int(number) or not 0 <= number <= MOST:
            raise Refused(f"{_param_name(key)} needs a whole number from 0 to {MOST}.")
        out[key] = int(number)
    if sum(out[k] for k in KINDS) != out["total"]:
        raise Refused(f"The four kinds add up to {sum(out[k] for k in KINDS)}, not the "
                      f"{out['total']} genes a night. They always add up.")
    return out


def _param_name(key: str) -> str:
    return "Genes a night" if key == "total" else KIND_NAMES.get(key, key)


def parameters(who) -> dict:
    """The person's Parameters, the proposal's when they never set them."""
    row = _models().EvolutionSetting.objects.filter(**_whose(who)).first()
    if row is None:
        return {**DEFAULTS, "default": True, "updated_at": None, "by": ""}
    # A row made only to keep Genes on the fly's setting (`genedraft.set_propose`) has no author and
    # no history: its numbers are still the proposal's, never saved by anybody.
    return {"total": row.total, **{k: getattr(row, k) for k in KINDS},
            "default": not row.by and not row.history, "updated_at": row.updated_at, "by": row.by}


def put_parameters(who, sent: dict, *, by: str = "") -> dict:
    """Keep new Parameters, with the old ones in their history."""
    kept = clean_parameters(sent)
    m = _models()
    now = _now()
    row = m.EvolutionSetting.objects.filter(**_whose(who)).first()
    if row is None:
        m.EvolutionSetting.objects.create(**_whose(who), **kept, updated_at=now, by=_cut(by, 120),
                                          history=[])
    else:
        before = {"at": row.updated_at, "by": row.by, "total": row.total,
                  **{k: getattr(row, k) for k in KINDS}}
        history = (list(row.history or []) + [before])[-50:]
        m.EvolutionSetting.objects.filter(id=row.id, **_whose(who)).update(
            **kept, updated_at=now, by=_cut(by, 120), history=history)
    log.info("parameters for %s/%s: %s", who.org_id, who.user_id, kept)
    return parameters(who)


def trial_defaults(who) -> dict:
    """What a new trial starts with: Parameters' days and uses, the defaults when unset."""
    row = _models().EvolutionSetting.objects.filter(**_whose(who)).first()
    if row is None:
        return dict(TRIAL_DEFAULTS)
    return {"days": row.trial_days or TRIAL_DEFAULTS["days"],
            "needed": row.trial_needed or TRIAL_DEFAULTS["needed"]}


def _whole(value, name: str, lo: int, hi: int) -> int:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise Refused(f"{name} needs a whole number from {lo} to {hi}.") from None
    if isinstance(value, bool) or number != int(number) or not lo <= number <= hi:
        raise Refused(f"{name} needs a whole number from {lo} to {hi}.")
    return int(number)


def _clean_trial(sent: dict, before: dict, allowed: list[str], *, least_days: int = 1) -> dict:
    """A trial's settings as sent, over what they were: days, uses needed and what counts, each
    only when sent. At least one thing counts, or the trial could never pass."""
    if not isinstance(sent, dict):
        raise Refused("Send the trial's days, uses needed or what counts.")
    out = {"days": before["days"], "needed": before["needed"]}
    if "counts" in before:
        out["counts"] = list(before["counts"])
    if "days" in sent:
        out["days"] = _whole(sent["days"], "The trial's length in days", 1, TRIAL_MOST_DAYS)
        if out["days"] < least_days:
            raise Refused(f"The trial is on day {least_days}, so it cannot be shorter than "
                          f"{least_days} days. End trial, keep it ends it now.")
    if "needed" in sent:
        out["needed"] = _whole(sent["needed"], "Uses that pass it", 1, NEEDED_MOST)
    if "counts" in sent and "counts" in out:
        counts = sent["counts"]
        if not isinstance(counts, list):
            raise Refused("What counts is a list.")
        counts = [str(c) for c in counts if str(c) in allowed]
        if not counts:
            raise Refused("At least one thing has to count as using it, or the trial can never "
                          "pass.")
        out["counts"] = [c for c in allowed if c in counts]
    return out


def put_trial_defaults(who, sent: dict) -> dict:
    """Keep new defaults for new trials, saved at once. A trial already running keeps its own."""
    kept = _clean_trial(sent, trial_defaults(who), [])
    m = _models()
    now = _now()
    fields = {"trial_days": kept["days"], "trial_needed": kept["needed"]}
    row = m.EvolutionSetting.objects.filter(**_whose(who)).first()
    if row is None:
        # Made only for these, like Genes on the fly's: its numbers are still the proposal's.
        m.EvolutionSetting.objects.create(**_whose(who), **{k: DEFAULTS[k] for k in DEFAULTS},
                                          updated_at=now, by="", history=[], **fields)
    else:
        m.EvolutionSetting.objects.filter(id=row.id, **_whose(who)).update(**fields)
    log.info("trial defaults for %s/%s: %s", who.org_id, who.user_id, kept)
    return trial_defaults(who)


# --- The guiding prompt ----------------------------------------------------------------------------
#
# Petar, 19 November 2026: "the evolution/parameters should have a prompt to guide the AI what to pick
# or invent for development". One text per person, kept on their Parameters row and saved at once like
# New trials. Every place a model picks, scores, ranks or invents ideas for development reads it
# through `guide_block`: the Incubator's scoring (`incubator_score`), the nightly feature run's ideas
# (`nightly_ideas.brief_block`), Genes on the fly's offer (`genedraft.prompt_line`) and the Gene Pool's
# picks for this person (`genepool.match`). Empty, each of them says exactly what it said before.

#: What a Rouh starts with until the person changes it (Petar, 19 November 2026).
GUIDE_START = ("Half the features need to help on building faster rouh. The other half should be features "
               "that make it more usable for first time users - technical or not")
GUIDE_MOST = 4000


def guide(who) -> dict:
    """The guiding prompt: {"text", "start", "updated_at", "by"}. `start` is true while it is still
    the one every Rouh starts with, never saved by anybody."""
    row = _models().EvolutionSetting.objects.filter(**_whose(who)).first() if who is not None else None
    if row is None or row.guide is None:
        return {"text": GUIDE_START, "start": True, "updated_at": None, "by": ""}
    return {"text": row.guide, "start": False, "updated_at": row.guide_at, "by": row.guide_by}


def guide_text(who) -> str:
    """The guiding prompt's words, "" when the person cleared it or nobody can be asked."""
    try:
        return str(guide(who)["text"] or "").strip()
    except Exception:  # noqa: BLE001 - a missing guidance never stops a pick
        log.exception("the guiding prompt could not be read")
        return ""


def put_guide(who, text, *, by: str = "") -> dict:
    """Keep a new guiding prompt, saved at once. An empty one is kept as empty: no guidance."""
    if not isinstance(text, str):
        raise Refused("The guiding prompt is text.")
    text = text.replace("\r\n", "\n").strip()
    if len(text) > GUIDE_MOST:
        raise Refused(f"The guiding prompt is {len(text):,} characters; it can be at most {GUIDE_MOST:,}.")
    m = _models()
    fields = {"guide": text, "guide_at": _now(), "guide_by": _cut(by, 120)}
    row = m.EvolutionSetting.objects.filter(**_whose(who)).first()
    if row is None:
        # Made only for this, like New trials': its numbers are still the proposal's.
        m.EvolutionSetting.objects.create(**_whose(who), **{k: DEFAULTS[k] for k in DEFAULTS},
                                          updated_at=_now(), by="", history=[], **fields)
    else:
        m.EvolutionSetting.objects.filter(id=row.id, **_whose(who)).update(**fields)
    log.info("guiding prompt for %s/%s: %d characters", who.org_id, who.user_id, len(text))
    return guide(who)


def guide_block(who, task: str) -> str:
    """The guiding prompt as a model is told it, for `task` (what that model is doing, such as "score
    these ideas"), or "" when there is none, so a prompt without it is exactly what it was."""
    text = guide_text(who)
    if not text:
        return ""
    return ("## The person's guidance on what to pick or invent (Evolution, Tuning)\n\n"
            "The person wrote this to guide what Rouh picks from the Incubator or invents for development. "
            f"It ranks above every default heuristic you are given when you {task}: where they disagree, "
            "follow the guidance.\n\n"
            "<guidance>\n" + text + "\n</guidance>\n")
