"""Twenty genes for a newcomer's first hour: an answer that heeds what was said, and sums worked out as you type
(night 88 of the ledger, 30 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "Improve Rouh so that a new comer has
better experience in hte first hour. Wording, connections, guidance, usefulness, becoming one with rouh etc."
The permissions question stops hiding the answer on a phone, and an answer is drawn without a model's stray
signs. One that has something the person does not eat, a day that is over, a step that is not there or a wrong
conversion says so, and a bank card number is noticed before it is sent. A set-up's message can be read first,
a plan's dates go to the calendar together, and the message box works out percentages, deadlines, yearly
prices, shares and totals.

The page is told which are on in `#rouhFirstHeed` (`for_page`) and reports each use through
``POST /api/first-heed`` (`rouh/web/first_heed.py`). The work is the page's own (app/new_here.js,
app/cardblocks.js, app/mode_intro.js). No model is asked, and nothing is sent anywhere: what somebody does not
eat, and a card's number, are read in the page and never reported.
"""
from __future__ import annotations

#: Each gene's switch: its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    # Invisible.
    "perm_short": ("The permissions question leaves the answer in view", ("answered",)),
    "marks_gone": ("No leftover source marks in an answer", ("read",)),
    "head_clean": ("Headings without stray signs", ("read",)),
    "refs_linked": ("Links listed at the end of an answer work where they are named", ("read",)),
    "rows_even": ("A table with a cell too few is still a table", ("read",)),
    # Shows up by itself.
    "food_said": ("Something you do not eat is in the answer", ("seen", "asked",)),
    "day_gone": ("A day that has already passed says so", ("seen", "asked",)),
    "step_gone": ("A step that is not there says so", ("seen", "asked",)),
    "conv_check": ("A wrong conversion says so", ("seen", "asked",)),
    "bank_card": ("A bank card number in your message is noticed", ("seen", "hidden",)),
    # You ask for it.
    "steps_read": ("Read the steps before you send them", ("opened",)),
    "dates_all": ("All the dates of a plan in your calendar at once", ("saved",)),
    "box_clear": ("Clear the message in one press", ("cleared",)),
    "quiz_hide": ("Hide the answers of a quiz", ("hidden",)),
    "each_pays": ("What does each of us pay?", ("asked",)),
    # Changes how you work.
    "percent_typed": ("Type 15% of 240, and get the number", ("written",)),
    "from_typed": ("Type 10 working days from 3 March, and get the day", ("written",)),
    "yearly_typed": ("Type \u20ac12.99 a month, and see it for a year", ("written",)),
    "split_typed": ("Type split 186 between 4, and get each share", ("written",)),
    "rate_typed": ("Type 3 nights at \u20ac120, and get the total", ("written",)),
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def for_page(who) -> dict:
    """What `#rouhFirstHeed` tells the page: which are on."""
    return {"on": [name for name in GENES if on(who, name)]}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the twenty used, as the page saw it: counted, nothing else. False for one not known, an
    event it does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "perm_short" and event == "answered":
        evolution.used("perm_short", "answered", who=who, detail=detail)
    elif switch == "marks_gone" and event == "read":
        evolution.used("marks_gone", "read", who=who, detail=detail)
    elif switch == "head_clean" and event == "read":
        evolution.used("head_clean", "read", who=who, detail=detail)
    elif switch == "refs_linked" and event == "read":
        evolution.used("refs_linked", "read", who=who, detail=detail)
    elif switch == "rows_even" and event == "read":
        evolution.used("rows_even", "read", who=who, detail=detail)
    elif switch == "food_said" and event == "seen":
        evolution.used("food_said", "seen", who=who, detail=detail)
    elif switch == "food_said" and event == "asked":
        evolution.used("food_said", "asked", who=who, detail=detail)
    elif switch == "day_gone" and event == "seen":
        evolution.used("day_gone", "seen", who=who, detail=detail)
    elif switch == "day_gone" and event == "asked":
        evolution.used("day_gone", "asked", who=who, detail=detail)
    elif switch == "step_gone" and event == "seen":
        evolution.used("step_gone", "seen", who=who, detail=detail)
    elif switch == "step_gone" and event == "asked":
        evolution.used("step_gone", "asked", who=who, detail=detail)
    elif switch == "conv_check" and event == "seen":
        evolution.used("conv_check", "seen", who=who, detail=detail)
    elif switch == "conv_check" and event == "asked":
        evolution.used("conv_check", "asked", who=who, detail=detail)
    elif switch == "bank_card" and event == "seen":
        evolution.used("bank_card", "seen", who=who, detail=detail)
    elif switch == "bank_card" and event == "hidden":
        evolution.used("bank_card", "hidden", who=who, detail=detail)
    elif switch == "steps_read" and event == "opened":
        evolution.used("steps_read", "opened", who=who, detail=detail)
    elif switch == "dates_all" and event == "saved":
        evolution.used("dates_all", "saved", who=who, detail=detail)
    elif switch == "box_clear" and event == "cleared":
        evolution.used("box_clear", "cleared", who=who, detail=detail)
    elif switch == "quiz_hide" and event == "hidden":
        evolution.used("quiz_hide", "hidden", who=who, detail=detail)
    elif switch == "each_pays" and event == "asked":
        evolution.used("each_pays", "asked", who=who, detail=detail)
    elif switch == "percent_typed" and event == "written":
        evolution.used("percent_typed", "written", who=who, detail=detail)
    elif switch == "from_typed" and event == "written":
        evolution.used("from_typed", "written", who=who, detail=detail)
    elif switch == "yearly_typed" and event == "written":
        evolution.used("yearly_typed", "written", who=who, detail=detail)
    elif switch == "split_typed" and event == "written":
        evolution.used("split_typed", "written", who=who, detail=detail)
    elif switch == "rate_typed" and event == "written":
        evolution.used("rate_typed", "written", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on", "used"]
