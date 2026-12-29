"""What every part of Evolution shares: its words, its limits, where a gene stands, and the small helpers.

The kinds, the states a gene goes through and which list each is in, the kinds of events, what a trial
starts with, `Refused`, the clock and the text helpers, and one gene read by its number (`_gene`)."""
from __future__ import annotations

import time
from datetime import datetime

#: The four kinds, by what a gene asks of the person, cheapest first.
KINDS: tuple[str, ...] = ("invisible", "shows_up", "ask_for", "changes_work")
KIND_NAMES = {"invisible": "Invisible", "shows_up": "Shows up by itself",
              "ask_for": "You ask for it", "changes_work": "Changes how you work"}
KIND_SAID = {"invisible": "Works in the background; you notice only that things are better.",
             "shows_up": "Appears in a place you already look: the brief, a decision, a chat.",
             "ask_for": "Does nothing until you say or press something.",
             "changes_work": "Changes how you handle something, often with other people."}
#: Parameters' limits: genes a night, and the proposal's starting night (page 11's typical night).
MOST = 20
DEFAULTS = {"total": 10, "invisible": 4, "shows_up": 3, "ask_for": 2, "changes_work": 1}
#: Offers at the moment.
OFFERS_A_DAY = 3
TRIES = 2
#: How often a gene's moment comes. Before 18 October 2026 it set the trial's length; a trial
#: started then, with no settings of its own, still runs that long (`trial_of`).
RHYTHMS = ("daily", "weekly", "monthly", "seasonal")
TRIAL_DAYS = {"daily": 7, "weekly": 7, "monthly": 31, "seasonal": None}
#: A trial's settings (Petar, 18 October 2026: "Sometimes I don't want to evaluate ... Other
#: times, I may want to change the evaluation parameters"): the defaults a new trial starts from,
#: which Parameters changes. What counts is the gene's own use signals, every one of them when a
#: trial starts (19 October 2026: a real use is never ignored because a box was unticked).
TRIAL_DEFAULTS = {"days": 14, "needed": 1}
TRIAL_MOST_DAYS = 90
NEEDED_MOST = 50
#: Every trial ends with one result, Passed or Failed, and a reason that says who decided it:
#: he did, or the data did (Petar, 18 October 2026: "trial should be very clearly success or
#: not. Either by me saying it or by data supporting it"). A trial whose moment never came runs
#: once more as long first, and is said so while it runs.
EXTENDED_SAID = "Trial extended: its moment did not come"
NO_MOMENT_SAID = "Passed: its moment never came, so it was kept"
UNSEEN_SAID = "Passed: Rouh cannot see its use, so it was kept"
#: A trial that timed out with no word from him is accepted (Petar, 16 December 2026, task 232, W4).
TIMED_OUT_SAID = "Passed: its trial ended with no word from you, so it was accepted"
#: A gene its old trial switched off for disuse, brought back on (Petar, 19 December 2026: "I think
#: nothing should be switched off if I didn't reject it purposefully. The fact that in a week we
#: didn't use them doesn't mean they won't be used or they are not meaningful"). It was not used: the
#: verdict says it came back by that rule, never that it was used.
BROUGHT_BACK_SAID = "Passed: back on by your rule of 19 December, nothing goes off unless you turn it off"
#: What a switch the old trial turned off said (`settle` before 16 December 2026).
DISUSE_BY = "Mutations: failed its trial, not used"

#: Where a gene stands. Since 18 October 2026 a gene is on, on trial, the moment it is built
#: ("Everything that is produced should be ON by default"), and out of trial it has Passed (on)
#: or Failed (off, or rejected and its code taken out). Failed is two lists since 27 October 2026
#: (fr_c1aa7f60359d: "If that the category for the things I reject only, let's call it so. If
#: those are rejected by some other mechanism should be a different category"): Rejected, what he
#: rejected or turned off himself, and Not used, what its trial failed by itself. REVIEW holds the states of before, which
#: migration 0189 put on trial; nothing makes them now.
REVIEW = ("candidate", "review_on", "later", "mutation", "booked")
IN_ROUH = ("trial", "kept")
PASSED = ("kept",)
FAILED = ("off", "off_disuse", "rejected", "removing", "removed")
#: Failed by its trial, with nobody deciding it: the Not used list.
UNUSED = ("off_disuse",)
OFF = FAILED + ("replaced",)
STATES = REVIEW + IN_ROUH + OFF
STATE_NAMES = {
    "candidate": "On trial", "review_on": "On trial", "later": "On trial",
    "mutation": "On trial", "booked": "On trial", "trial": "On trial",
    "kept": "Passed", "off": "Turned off", "off_disuse": "Not used in its trial", "rejected": "Rejected",
    "removing": "Rejected, its code being taken out",
    "removed": "Rejected, its code taken out", "replaced": "Replaced by a newer version"}
#: Rejected genes are off too, but have a view of their own, so one is found again with its reason
#: (fr_509a4e1d7867). Since fr_5654dc340c44 Reject also takes the code out, so a rejected gene is
#: usually being taken out or removed, and keeps its "Rejected: <why>" verdict through both.
REJECTED_STATES = ("rejected", "removing", "removed")
#: The prefix of a rejected gene's verdict; what follows is Petar's reason.
REJECTED_SAID = "Rejected: "


def is_rejected(g) -> bool:
    """Whether Petar rejected the gene: rejected, or rejected and its code taken out."""
    return g.state in REJECTED_STATES and (g.state == "rejected" or (g.verdict or "").startswith(REJECTED_SAID))


#: Every kind of thing that happens to a gene. The first group is its decisions, the second
#: what is learned about its use.
DECIDING = ("built", "brought_in", "released", "kept", "kept_mutation", "kept_original",
            "turned_off", "rejected", "turned_on", "later", "mutation_requested", "mutation_started",
            "mutation_changed", "mutation_withdrawn", "mutation_built", "mutation_landed", "mutation_failed",
            "booked", "keep_anyway", "removal_queued", "removal_started", "removed", "replaced", "verdict",
            "night_answered", "trial_started", "trial_ended", "trial_changed", "seen", "kept_in_trial")
#: `day_question` and `day_answer` are the retired day-2/day-7 quiz's, kept so its history reads.
USING = ("offered", "taken", "declined", "never_offer", "used", "ran", "tried",
         "day_question", "day_answer")
EVENTS = DECIDING + USING

#: The five lists the mutation check compares, and the verb a difference is said with.
CHECKED = (("reads", "also read"), ("changes", "also changed"), ("sends", "also sent"),
           ("jobs", "also ran on a schedule"), ("accounts", "also used"))
LIST_MOST = 30
TEXT_MOST = 2000


class Refused(ValueError):
    """Something asked of Mutations that cannot be done, in words to show."""


def _models():
    from . import models

    return models


def _whose(who) -> dict:
    return {"org_id": str(who.org_id), "user_id": str(who.user_id)}


def _cut(value, most: int = 300) -> str:
    text = " ".join(str(value or "").split())
    # Never an em dash in what Rouh shows (AGENTS.md).
    return text.replace("\u2014", "-")[:most]


def _list(value, most: int = LIST_MOST) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    out = []
    for one in value:
        said = _cut(one, 200)
        if said and said not in out:
            out.append(said)
    return out[:most]


def _now() -> float:
    return time.time()


def _zone(who):
    from . import clock

    return clock.zone_of(who)


def _day_of(at: float, who) -> datetime:
    return datetime.fromtimestamp(at, _zone(who))


def when_words(at: float | None, who) -> str:
    """"13 Oct, 07:40", on the person's clock."""
    if not at:
        return ""
    d = _day_of(at, who)
    return f"{d.day} {d.strftime('%b')}, {d.strftime('%H:%M')}"


def _gene(who, gene_id, *, lock: bool = False):
    try:
        ident = int(gene_id)
    except (TypeError, ValueError):
        return None
    rows = _models().MutationsGene.objects.filter(**_whose(who), id=ident)
    if lock:
        rows = rows.select_for_update()
    return rows.first()
