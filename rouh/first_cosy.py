"""Four genes for somebody new to Rouh (night 68 of the ledger, 10 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for first-time users, technical or not. Each has its own switch, and each lives
in the page (the night 68 part of `rouh/static/app/new_here.js`):

- **A long message of yours folded** (`long_mine`, invisible). A message of yours longer than 12
  lines is shown as its first lines with Show all; pressed, it opens whole, and Show less folds it.
- **What a side chat is, said the first time you are in one** (`fork_told`, shows up by itself).
  The first time you are in a side chat (a fork), one line over the box says in plain words what
  it is, whether Rouh reads the chat it came from, and that what you write stays here, with Back to
  that chat and Got it. It does not come again on this device.
- **Fold the answers, to skim a long chat** (`fold_answers`, you ask for it). Over a chat with
  three or more long answers, First lines only in the chat's three dots shows the first lines of
  each; an answer pressed opens whole, and Whole answers there brings them all back.
- **Write in a bigger box** (`big_box`, changes how you work). Once what you type runs past four
  lines, Bigger box opens the same words in a box that fills the chat, with Send and Smaller.

The page is told which are on in `#rouhFirstCosy` (`for_page`) and reports each use through
``POST /api/first-cosy`` (`rouh/web/first_cosy.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "long_mine": ("A long message of yours folded", ("opened",)),
    "fork_told": ("What a side chat is, said the first time you are in one", ("back", "understood")),
    "fold_answers": ("Fold the answers, to skim a long chat", ("folded",)),
    "big_box": ("Write in a bigger box", ("opened",)),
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
    """What `#rouhFirstCosy` tells the page: which are on."""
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
    if switch == "long_mine":
        evolution.used("long_mine", "opened", who=who, detail=detail)
    elif switch == "fork_told" and event == "back":
        evolution.used("fork_told", "back", who=who, detail=detail)
    elif switch == "fork_told":
        evolution.used("fork_told", "understood", who=who, detail=detail)
    elif switch == "fold_answers":
        evolution.used("fold_answers", "folded", who=who, detail=detail)
    else:
        evolution.used("big_box", "opened", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
