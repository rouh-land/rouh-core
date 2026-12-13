"""Four genes for somebody new to Rouh (night 64 of the ledger, 6 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for first-time users, technical or not. Each has its own switch, and each lives
in the page (the night 64 part of `rouh/static/app/new_here.js`):

- **Lists you type go on by themselves** (`list_continue`, invisible). A new line after a line
  that starts "- ", "* ", "• " or "1. " in the chat's box starts the next item by itself, the
  number counted on; a new line on an empty item ends the list, as in a notes app or an email.
- **A long paste offered as a file** (`long_paste`, shows up by itself). Pasting a long text into
  the chat's box (a document, a log, an email thread) says how long it is, with Make it a file,
  which takes it out of the box and attaches it as a text file, so the chat stays readable.
- **Find in this chat** (`chat_find`, you ask for it). Find in this chat is in the chat's three
  dots (its head's search icon until 13 December 2026): the words typed are marked in every message, with how many there are, and Up and Down go
  from one to the next.
- **Hold an answer for what you can do with it** (`answer_hold`, changes how you work). On a
  phone, holding a finger on an answer opens a sheet of everything that can be done with it
  (copy, reply, read it full screen, ...) as big, named rows, instead of small icons to guess at.

The page is told which are on in `#rouhFirstWarm` (`for_page`) and reports each use through
``POST /api/first-warm`` (`rouh/web/first_warm.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "list_continue": ("Lists you type go on by themselves", ("continued",)),
    "long_paste": ("A long paste offered as a file", ("filed",)),
    "chat_find": ("Find in this chat", ("found",)),
    "answer_hold": ("Hold an answer for what you can do with it", ("chosen",)),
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
    """What `#rouhFirstWarm` tells the page: which are on."""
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
    if switch == "list_continue":
        evolution.used("list_continue", "continued", who=who, detail=detail)
    elif switch == "long_paste":
        evolution.used("long_paste", "filed", who=who, detail=detail)
    elif switch == "chat_find":
        evolution.used("chat_find", "found", who=who, detail=detail)
    else:
        evolution.used("answer_hold", "chosen", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
