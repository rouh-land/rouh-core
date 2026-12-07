"""Four genes for somebody new to Rouh (night 65 of the ledger, 7 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for first-time users, technical or not. Each has its own switch, and each lives
in the page (the night 65 part of `rouh/static/app/new_here.js`):

- **A notice waits while you are pressing** (`tip_wait`, invisible). A notice that is not an
  error waits while the person presses, scrolls or types, and comes two seconds after, so it never
  drops in under a finger and takes a press meant for what was there.
- **Drop a file anywhere to give it to Rouh** (`drop_anywhere`, shows up by itself). A file
  dragged over any part of the screen shows where it goes, and dropped anywhere it is attached to
  the chat's message, the chat opened first where it was hidden.
- **A new chat from this answer** (`chat_from_answer`, you ask for it). An answer's buttons have
  New chat from this: a new chat opens with the answer quoted in its box.
- **Swipe from the left edge for your chats, on a phone** (`edge_swipe`, changes how you work). A
  finger drawn in from the left edge opens the list of chats and tasks, as in other phone apps.

The page is told which are on in `#rouhFirstEasy` (`for_page`) and reports each use through
``POST /api/first-easy`` (`rouh/web/first_easy.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "tip_wait": ("A notice waits while you are pressing", ("waited",)),
    "drop_anywhere": ("Drop a file anywhere to give it to Rouh", ("dropped",)),
    "chat_from_answer": ("A new chat from this answer", ("started",)),
    "edge_swipe": ("Swipe from the left edge for your chats, on a phone", ("opened",)),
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
    """What `#rouhFirstEasy` tells the page: which are on."""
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
    if switch == "tip_wait":
        evolution.used("tip_wait", "waited", who=who, detail=detail)
    elif switch == "drop_anywhere":
        evolution.used("drop_anywhere", "dropped", who=who, detail=detail)
    elif switch == "chat_from_answer":
        evolution.used("chat_from_answer", "started", who=who, detail=detail)
    else:
        evolution.used("edge_swipe", "opened", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
