"""Four genes for somebody new to Rouh (night 62 of the ledger, 4 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for first-time users, technical or not. Each has its own switch, and each lives
in the page (the night 62 part of `rouh/static/app/new_here.js`):

- **Web addresses in an answer can be pressed** (`web_links`, invisible). An answer that passed on
  a web address written out (https://example.test/help, www.example.test) showed it as plain text,
  to be copied into a new tab by hand. Now each is a link that opens in a new tab; code and links
  already there are left alone.
- **Back to where you were reading** (`read_place`, shows up by itself). Coming back to a chat that
  was left part way up a long answer opened it at the bottom, and the place was lost. Now the place
  is kept on this device, and the chat offers Back to where you were reading for a few seconds.
- **Contents of a long answer** (`answer_contents`, you ask for it). An answer with three headings
  or more has a Contents button under it, which lists its headings; pressing one goes to it.
- **Quote words of an answer in your reply** (`quote_part`, changes how you work). Selecting words
  in an answer offers Quote, which puts them in the chat's box as a quote with the caret under it,
  so a reply can say exactly which part it is about.

The page is told which are on in `#rouhFirstGlad` (`for_page`) and reports each use through
``POST /api/first-glad`` (`rouh/web/first_glad.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "web_links": ("Web addresses in an answer can be pressed", ("pressed",)),
    "read_place": ("Back to where you were reading", ("returned",)),
    "answer_contents": ("Contents of a long answer", ("jumped",)),
    "quote_part": ("Quote words of an answer in your reply", ("quoted",)),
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
    """What `#rouhFirstGlad` tells the page: which are on."""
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
    if switch == "web_links":
        evolution.used("web_links", "pressed", who=who, detail=detail)
    elif switch == "read_place":
        evolution.used("read_place", "returned", who=who, detail=detail)
    elif switch == "answer_contents":
        evolution.used("answer_contents", "jumped", who=who, detail=detail)
    else:
        evolution.used("quote_part", "quoted", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
