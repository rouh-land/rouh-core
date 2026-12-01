"""Four genes for somebody new to Rouh (night 60 of the ledger, 1 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for a first-time user, technical or not. Each has its own switch, and each lives
in the page (the night 60 part of `rouh/static/app/new_here.js`):

- **Dates in an answer in plain words** (`dates_plain`, invisible). An answer that passes on a
  date the way a machine writes it ("2026-12-03T14:00:00Z", "2026-12-03 14:00") is shown with the
  date as a person says it, in the person's own time and language ("Thursday 3 December, 16:00");
  the machine's form stays in its tooltip. Code and links are left alone.
- **A button that cannot be pressed says why** (`why_disabled`, shows up by itself). A greyed-out
  button did nothing when pressed, and its reason was only in a tooltip, which a phone never shows.
  Now a press on it says, beside it, why it cannot be used now, in its own words.
- **Hold a button to see what it does** (`hold_tip`, you ask for it). On a phone the buttons under
  the chat's box are icons whose names were only in tooltips, which a touch never brings up. Now
  holding one says what it does, and letting go does not press it.
- **Keep an answer at the top** (`answer_keep`, changes how you work). Keep under an answer pins
  its first words to the top of that chat, with Show, which goes back to it, and Take it off; kept
  on this device for that chat, so steps to follow stay in reach while the chat goes on.

The page is told which are on in `#rouhFirstEase` (`for_page`) and reports each use through
``POST /api/first-ease`` (`rouh/web/first_ease.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "dates_plain": ("Dates in an answer in plain words", ("shown",)),
    "why_disabled": ("A button that cannot be pressed says why", ("explained",)),
    "hold_tip": ("Hold a button to see what it does", ("held",)),
    "answer_keep": ("Keep an answer at the top", ("kept", "shown")),
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who) -> dict:
    """What `#rouhFirstEase` tells the page: which are on."""
    return {"on": on_for(who)}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the four used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "dates_plain":
        evolution.used("dates_plain", "shown", who=who, detail=detail)
    elif switch == "why_disabled":
        evolution.used("why_disabled", "explained", who=who, detail=detail)
    elif switch == "hold_tip":
        evolution.used("hold_tip", "held", who=who, detail=detail)
    elif event == "kept":
        evolution.used("answer_keep", "kept", who=who, detail=detail)
    else:
        evolution.used("answer_keep", "shown", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
