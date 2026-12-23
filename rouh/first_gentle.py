"""Three genes for somebody new to Rouh (night 69 of the ledger, 11 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for first-time users, technical or not. Each has its own switch, and each lives
in the page (the night 69 part of `rouh/static/app/new_here.js`):

- **A pressed button shows it is working** (`press_busy`, invisible). A button pressed that asks
  the server for something and has no answer within half a second turns busy, with a small turning
  ring and "Working" to a screen reader, until the answer comes, so a press is never left looking as
  if it did nothing (the testers' "Tapping Attach files gives no visible response", seen again and
  again). A control that goes somewhere or opens something at once (the orb, the menu, Back, Chats)
  never wears it and is never held, and a reading the page says nobody is waiting on
  (`X-Rouh-Later`) is never taken for the press's (`BUSY_NEVER`, 23 December 2026).
- **What the cost beside Rouh means, said the first time** (`cost_told`, shows up by itself). The
  first time the day's cost shows beside the orb, one line beside it says in plain words what it is
  and who pays it, with See what it is made of and Got it; once put away it is put away on every
  device (`rouh/seen_once.py`).
- **Send an answer on with your phone's Share** (`answer_share`, changes how you work). Under an
  answer, where the device has a share sheet, Share hands its words to the phone's own Share (a
  message, a mail, notes), in place of copying and pasting.

Print this answer was the fourth: Petar took its icon off on 22 December 2026 (a chat's own Print, on its
three dots, stays).

The page is told which are on in `#rouhFirstGentle` (`for_page`) and reports each use through
``POST /api/first-gentle`` (`rouh/web/first_gentle.py`). No model is asked, and nothing is kept in
the database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "press_busy": ("A pressed button shows it is working", ("waited",)),
    "cost_told": ("What the cost beside Rouh means, said the first time", ("opened", "understood")),
    "answer_share": ("Send an answer on with your phone's Share", ("shared",)),
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the three that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who) -> dict:
    """What `#rouhFirstGentle` tells the page: which are on."""
    return {"on": on_for(who)}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the three used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "press_busy":
        evolution.used("press_busy", "waited", who=who, detail=detail)
    elif switch == "cost_told" and event == "opened":
        evolution.used("cost_told", "opened", who=who, detail=detail)
    elif switch == "cost_told":
        evolution.used("cost_told", "understood", who=who, detail=detail)
    else:
        evolution.used("answer_share", "shared", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
