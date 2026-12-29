"""Twenty genes for a newcomer's first hour: a set-up done where it is easiest, and answers held to what was
asked (night 87 of the ledger, 29 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "Improve Rouh so that a new comer has
better experience in hte first hour. Wording, connections, guidance, usefulness, becoming one with rouh etc."
Connections say Connected in plain words, send a set-up's steps to whoever can do them, and say which device
is the easier one. An answer that left somebody out, went over the budget, planned two things at once or gave a
made-up address says so. A contact, a day's way and a starting time come out of an answer with one press, and
the message box counts days, hours, quarters and tax.

The page is told which are on in `#rouhFirstApt` (`for_page`) and reports each use through
``POST /api/first-apt`` (`rouh/web/first_apt.py`). The work is the page's own (app/new_here.js,
app/cardblocks.js, app/subscriptions.js, slackpage.js). No model is asked, and nothing is sent anywhere: what
somebody else is given goes by the person's own share sheet or clipboard, and never has a key in it.
"""
from __future__ import annotations

#: Each gene's switch: its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    # Invisible.
    "key_says": ("A connected company says Connected", ("opened",)),
    "codes_folded": ("Slack's permission codes stay out of the way", ("read",)),
    "pipe_cell": ("A table keeps its columns", ("read",)),
    "entity_drawn": ("Signs written in page code are drawn", ("read",)),
    "dot_list": ("A list written with dots is a list", ("read",)),
    # Shows up by itself.
    "desk_first": ("A set-up that is quicker at a computer says so", ("seen", "copied",)),
    "left_out": ("Somebody you named is missing", ("seen", "asked",)),
    "over_budget": ("Over the money you said", ("seen", "asked",)),
    "slots_clash": ("Two things at once in a plan", ("seen", "asked",)),
    "sample_said": ("A made-up address says so", ("seen", "asked",)),
    # You ask for it.
    "steps_send": ("Send the steps to whoever helps you", ("sent",)),
    "card_save": ("Save a contact from an answer", ("saved",)),
    "route_map": ("The way between the places", ("opened",)),
    "ready_by": ("When do I start?", ("asked",)),
    "phone_here": ("Set up Telegram on your phone", ("opened",)),
    # Changes how you work.
    "until_typed": ("Type how long until a date, and get the days", ("written",)),
    "span_typed": ("Type when work began and ended, and get the hours", ("written",)),
    "period_typed": ("Type last month or Q3, and get its dates", ("written",)),
    "vat_typed": ("Type 240 plus 20% VAT, and get the amount", ("written",)),
    "cleared_back": ("A message cleared by mistake comes back", ("written",)),
}

#: The page of this Rouh a phone's camera is sent to by `phone_here`: that one and no other.
PHONE_PATH = "/anatomy/connections/telegram"


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def for_page(who) -> dict:
    """What `#rouhFirstApt` tells the page: which are on."""
    return {"on": [name for name in GENES if on(who, name)]}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the twenty used, as the page saw it: counted, nothing else. False for one not known, an
    event it does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "key_says" and event == "opened":
        evolution.used("key_says", "opened", who=who, detail=detail)
    elif switch == "codes_folded" and event == "read":
        evolution.used("codes_folded", "read", who=who, detail=detail)
    elif switch == "pipe_cell" and event == "read":
        evolution.used("pipe_cell", "read", who=who, detail=detail)
    elif switch == "entity_drawn" and event == "read":
        evolution.used("entity_drawn", "read", who=who, detail=detail)
    elif switch == "dot_list" and event == "read":
        evolution.used("dot_list", "read", who=who, detail=detail)
    elif switch == "desk_first" and event == "seen":
        evolution.used("desk_first", "seen", who=who, detail=detail)
    elif switch == "desk_first" and event == "copied":
        evolution.used("desk_first", "copied", who=who, detail=detail)
    elif switch == "left_out" and event == "seen":
        evolution.used("left_out", "seen", who=who, detail=detail)
    elif switch == "left_out" and event == "asked":
        evolution.used("left_out", "asked", who=who, detail=detail)
    elif switch == "over_budget" and event == "seen":
        evolution.used("over_budget", "seen", who=who, detail=detail)
    elif switch == "over_budget" and event == "asked":
        evolution.used("over_budget", "asked", who=who, detail=detail)
    elif switch == "slots_clash" and event == "seen":
        evolution.used("slots_clash", "seen", who=who, detail=detail)
    elif switch == "slots_clash" and event == "asked":
        evolution.used("slots_clash", "asked", who=who, detail=detail)
    elif switch == "sample_said" and event == "seen":
        evolution.used("sample_said", "seen", who=who, detail=detail)
    elif switch == "sample_said" and event == "asked":
        evolution.used("sample_said", "asked", who=who, detail=detail)
    elif switch == "steps_send" and event == "sent":
        evolution.used("steps_send", "sent", who=who, detail=detail)
    elif switch == "card_save" and event == "saved":
        evolution.used("card_save", "saved", who=who, detail=detail)
    elif switch == "route_map" and event == "opened":
        evolution.used("route_map", "opened", who=who, detail=detail)
    elif switch == "ready_by" and event == "asked":
        evolution.used("ready_by", "asked", who=who, detail=detail)
    elif switch == "phone_here" and event == "opened":
        evolution.used("phone_here", "opened", who=who, detail=detail)
    elif switch == "until_typed" and event == "written":
        evolution.used("until_typed", "written", who=who, detail=detail)
    elif switch == "span_typed" and event == "written":
        evolution.used("span_typed", "written", who=who, detail=detail)
    elif switch == "period_typed" and event == "written":
        evolution.used("period_typed", "written", who=who, detail=detail)
    elif switch == "vat_typed" and event == "written":
        evolution.used("vat_typed", "written", who=who, detail=detail)
    elif switch == "cleared_back" and event == "written":
        evolution.used("cleared_back", "written", who=who, detail=detail)
    return True


__all__ = ["GENES", "PHONE_PATH", "for_page", "on", "used"]
