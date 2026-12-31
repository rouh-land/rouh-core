"""The presets of What Rouh keeps and runs: Installed, Developer and Creator Rouh, each with its value for
every item, and which of them this Rouh is on.

A Rouh with no preset row gets one the first time it can be told which Rouh this is (`_detected`,
`ensure`); until then its preset is None. Which presets the page offers here is `offered_presets`.

Part of `lean`; callers reach every name they use as `lean.<name>`.
"""
from __future__ import annotations

import logging
import os

from .lean_catalogue import JOBS, RECORDS
from .lean_shared import _MISS, _cached, _keep, _m, _now, _org, forget

log = logging.getLogger("rouh.lean")

PRESET_NAMES = ("installed", "developer", "creator")
PRESET_SAID = {"installed": "Installed", "developer": "Developer", "creator": "Creator Rouh"}
PRESET_ABOUT = {
    "installed": "Every new install: the nightly feature run on, the creator's other night jobs and test tools off, "
                 "records kept for a while.",
    "developer": "Someone who builds Rouh: test tools and the nightly feature run on, records kept longer. "
                 "The memory lab is there too, its nightly try off until you turn it on.",
    "creator": "The Rouh that makes Rouh's releases: everything on and every record kept.",
}

#: Each preset's values: Petar's own picks in step 185-02 (`choices.json`, `by: "petar"`) where he made
#: one, else Rouh's suggestions there; database copies at 3 on every preset he did not pick otherwise
#: (Installed: 1, his pick, which is the floor). A record "on" there is "forever" here. The old versions
#: of contacts, pages, cards and files came after 185-02 (step 185-04) and are Rouh's suggestions.
#: The heartbeat came 16 November 2026 (185-05, Petar: "heartbeat should be off by default"): Off on
#: Installed and Developer, On on the Creator Rouh; a Rouh that had one running kept it on as its own
#: choice (migration 0257).
#: Changed 15 November 2026 (185-04): Installed got the nightly feature run on, the gene log as a
#: trigger, dreaming on, model-call words 14 days, Synapse searches 14 days and 1 copy; Developer got
#: Synapse's 02:00 try on, the nightly feature run on, the gene log as a trigger, the gap tracker on,
#: dreaming on and Synapse searches 30 days.
PRESETS: dict[str, dict[str, tuple[str, int | None]]] = {
    "installed": {
        "heartbeat": ("off", None),
        "synapse_nightly": ("off", None), "synapse_tests": ("off", None), "memory_judge": ("off", None),
        "nightly_refactor": ("off", None), "nightly_feature": ("on", None), "gene_log": ("trigger", None),
        "trial_stage": ("off", None), "tester_problems": ("off", None), "gap_tracker": ("off", None),
        "dreaming": ("on", None), "mutations": ("follow", None), "version_report": ("on", None),
        "apps_report": ("on", None),
        "model_words": ("keep", 14), "synapse_working": ("keep", 14), "synapse_steps": ("keep", 14),
        "synapse_searches": ("keep", 90),
        "nightly_copies": ("keep", 1), "turn_records": ("keep", 30), "model_outcome": ("keep", 90),
        "offsite_daily": ("keep", 7), "offsite_weekly": ("keep", 4), "offsite_monthly": ("keep", 3),
        "usage_events": ("keep", 90), "synapse_jobs": ("keep", 30), "audit_trails": ("keep", 90),
        "old_versions": ("keep", 90), "contact_versions": ("keep", 90), "page_versions": ("keep", 90),
        "card_versions": ("versions", 50), "file_versions": ("keep", 90),
        "run_logs": ("keep", 30), "model_costs": ("keep", 400),
    },
    "developer": {
        "heartbeat": ("off", None),
        # The lab is there for a contributor, and its nights start only once they turn them on (22 December 2026).
        "synapse_nightly": ("off", None), "synapse_tests": ("lab", None), "memory_judge": ("lab", None),
        "nightly_refactor": ("off", None), "nightly_feature": ("on", None), "gene_log": ("trigger", None),
        "trial_stage": ("on", None), "tester_problems": ("on", None), "gap_tracker": ("on", None),
        "dreaming": ("on", None), "mutations": ("follow", None), "version_report": ("on", None),
        "apps_report": ("on", None),
        "model_words": ("keep", 30), "synapse_working": ("keep", 30), "synapse_steps": ("keep", 30),
        "synapse_searches": ("keep", 90),
        "nightly_copies": ("keep", 3), "turn_records": ("keep", 90), "model_outcome": ("keep", 90),
        "offsite_daily": ("keep", 7), "offsite_weekly": ("keep", 4), "offsite_monthly": ("keep", 3),
        "usage_events": ("keep", 90), "synapse_jobs": ("keep", 30), "audit_trails": ("keep", 90),
        "old_versions": ("keep", 90), "contact_versions": ("keep", 90), "page_versions": ("keep", 90),
        "card_versions": ("versions", 100), "file_versions": ("keep", 90),
        "run_logs": ("keep", 30), "model_costs": ("keep", 400),
    },
    "creator": {
        **{j: ("on", None) for j in JOBS}, "dreaming": ("later", None),
        **{r: ("forever", None) for r in RECORDS}, "nightly_copies": ("keep", 3),
        "offsite_daily": ("keep", 14), "offsite_weekly": ("keep", 4), "offsite_monthly": ("keep", 3),
    },
}
#: Petar's own picks for the Creator Rouh where they differ from its preset (185-02, `choices.json`,
#: creator column, `by: "petar"`), written as his own choices when the Creator Rouh is first set up.
CREATOR_PICKS: dict[str, tuple[str, int | None]] = {"gene_log": ("trigger", None), "dreaming": ("on", None)}
PICKS_BY = "Petar's pick in 185-02"

_detect: list = []
#: True once the protected core itself said this Rouh does not make releases (`surely_not_creator`).
_told_not: list = []

# --- which preset ----------------------------------------------------------------------------------

def _detected() -> str | None:
    """creator on the Rouh that makes Rouh's releases, installed on any other, None when it cannot
    be told now (its protected core did not answer). Kept for the process once told."""
    if _detect:
        return _detect[0]
    said = (os.environ.get("ROUH_LEAN_PRESET") or "").strip().lower()
    if said in PRESET_NAMES:
        _detect.append(said)
        return said

    flag = (os.environ.get("ROUH_MAKES_RELEASES") or "").strip()
    if flag:
        got = "installed" if flag in ("0", "no", "false") else "creator"
    else:
        try:
            from . import guardface

            if guardface.here():
                try:
                    answer = guardface.ask("upstream", timeout=30)
                except guardface.Refused:
                    # An answer: the core of every Rouh but the Creator refuses this. The kind is still not
                    # stored from it, because Installed keeps some records for less, which its owner has not
                    # been asked about; `surely_not_creator` is what reads it.
                    _told_not[:] = [True]
                    return None
                except guardface.Unavailable:
                    return None
                got = "creator" if (answer.get("on") and answer.get("ready")) else "installed"
            else:
                # No protected core and no setting: not the Creator Rouh. Until 15 December 2026 a
                # code checkout whose git origin was rouh-core counted as one (185-07, item 1).
                got = "installed"
        except Exception:  # noqa: BLE001 - cannot be told now: behave as today, write nothing
            log.exception("lean: could not tell whether this Rouh makes releases")
            return None
    _detect.append(got)
    return got


def ensure(org_id=None) -> str | None:
    """The organisation's preset row, made once: Creator (with Petar's picks over it, as his own
    choices) on the Rouh that makes releases, Installed on every other. None while that cannot be
    told. Never changes a row that is there."""
    org = _org(org_id)
    M = _m()
    row = M.LeanState.objects.filter(org_id=org).first()
    if row is not None:
        return row.preset
    found = _detected()
    if found is None:
        return None
    now = _now()
    _, made = M.LeanState.objects.get_or_create(org_id=org, defaults={
        "preset": found, "changed_by": "set up by Rouh" + (" (the Rouh that makes releases)" if found == "creator" else ""),
        "updated_at": now})
    if made and found == "creator":
        for item, (mode, days) in CREATOR_PICKS.items():
            M.LeanChoice.objects.get_or_create(org_id=org, item=item, defaults={
                "mode": mode, "days": days, "by": PICKS_BY, "updated_at": now})
    if made:
        log.info("lean: %s set up on the %s preset", org, found)
    forget()
    return found


def preset(org_id=None) -> str | None:
    """The organisation's preset; None while it cannot be told (today's behaviour holds then)."""
    org = _org(org_id)
    key = ("preset", org)
    got = _cached(key)
    if got is not _MISS:
        return got
    try:
        value = ensure(org)
    except Exception:  # noqa: BLE001 - today's behaviour, and the log says why
        log.exception("lean: the preset of %s could not be read", org)
        value = None
    _keep(key, value)
    return value


def surely_not_creator(org_id=None) -> bool:
    """Whether this is surely not the Creator Rouh: its preset is told and is another, or its protected core
    answered that this Rouh pushes nowhere. False while neither has answered."""
    got = preset(org_id)
    return got != "creator" if got is not None else bool(_told_not)


def _makes_releases() -> bool:
    from . import base_patches

    try:
        return base_patches.makes_releases()
    except Exception:  # noqa: BLE001 - a Rouh that cannot tell is not the Creator Rouh
        log.exception("lean: whether this Rouh makes releases could not be told")
        return False


def offered_presets(current: str | None) -> tuple[str, ...]:
    """The presets Anatomy offers here. The Creator Rouh preset only on the Rouh that makes Rouh's
    releases, or where it already is: until 15 December 2026 every Rouh's owner could pick it and so
    turn on every creator-only gene, night job and rouh-core's pull-request reviews (185-07, item 2).
    Developer is the preset for someone who builds Rouh."""
    if current == "creator" or _makes_releases():
        return PRESET_NAMES
    return tuple(p for p in PRESET_NAMES if p != "creator")
