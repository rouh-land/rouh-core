"""Four genes for somebody new to Rouh (night 61 of the ledger, 2 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for first-time users, technical or not. Each has its own switch, and each lives
in the page (the night 61 part of `rouh/static/app/new_here.js`):

- **Numbers and addresses in an answer can be pressed** (`links_press`, invisible). A phone
  number or an email address an answer passes on was plain text: on a phone it had to be copied
  out by hand. Now each is a link, a phone number rings and an address opens a new email; code and
  links already there are left alone.
- **A key in your message is caught before it is sent** (`key_caught`, shows up by itself). Words
  in the chat's box that look like a key or a password (an API key's shape, a token, "password:")
  are said under the box before they are sent, since a chat keeps them in its history: Take it
  out removes them, Open Keys goes where keys are kept sealed, and Send anyway sends.
- **Your questions in this chat** (`my_questions`, you ask for it). A chat with four questions
  or more has them in Find, under List messages, which lists what you asked, newest first; pressing
  one goes back to it.
- **Answered while you were away, in the tab's name** (`tab_told`, changes how you work). An
  answer that finishes while Rouh's tab is in the background puts "Answered" at the front of the
  tab's name, so a newcomer can do something else while Rouh works instead of watching it.

The page is told which are on in `#rouhFirstCalm` (`for_page`) and reports each use through
``POST /api/first-calm`` (`rouh/web/first_calm.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "links_press": ("Numbers and addresses in an answer can be pressed", ("pressed",)),
    "key_caught": ("A key in your message is caught before it is sent", ("taken_out",)),
    "my_questions": ("Your questions in this chat", ("jumped",)),
    "tab_told": ("Answered while you were away, in the tab's name", ("came_back",)),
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
    """What `#rouhFirstCalm` tells the page: which are on."""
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
    if switch == "links_press":
        evolution.used("links_press", "pressed", who=who, detail=detail)
    elif switch == "key_caught":
        evolution.used("key_caught", "taken_out", who=who, detail=detail)
    elif switch == "my_questions":
        evolution.used("my_questions", "jumped", who=who, detail=detail)
    else:
        evolution.used("tab_told", "came_back", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
