"""Four genes for somebody new to Rouh (night 63 of the ledger, 5 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for first-time users, technical or not. Each has its own switch, and each lives
in the page (the night 63 part of `rouh/static/app/new_here.js`):

- **A wide table shows there is more to the side** (`table_more`, invisible). A table in an answer
  wider than the chat scrolled sideways with nothing to say so, and on a phone its right half was
  simply never seen. Now a shade on the side that has more says there is more to see, and where at
  least two whole columns fit beside it, so never on a phone, its first column stays put. Where it
  slides, a long first column wraps, so the columns after it show from the start.
- **You asked this before** (`asked_before`, shows up by itself). Typing a question already asked
  in this chat shows, above the box, that it was asked before, with See the answer, which goes to
  the earlier answer, so a newcomer need not ask and wait again.
- **Copy a table for a spreadsheet** (`table_copy`, you ask for it). A table in an answer has Copy
  table, which copies it so that it pastes into Google Sheets, Excel or Numbers as rows and
  columns, not as one line of text.
- **Swipe an answer to reply to it** (`swipe_reply`, changes how you work). On a phone, an answer
  swiped to the right is replied to, as in the messaging apps people know: its first words are
  quoted above the box, and the box is ready to type in.

The page is told which are on in `#rouhFirstKind` (`for_page`) and reports each use through
``POST /api/first-kind`` (`rouh/web/first_kind.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "table_more": ("A wide table shows there is more to the side", ("scrolled",)),
    "asked_before": ("You asked this before", ("seen",)),
    "table_copy": ("Copy a table for a spreadsheet", ("copied",)),
    "swipe_reply": ("Swipe an answer to reply to it", ("swiped",)),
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
    """What `#rouhFirstKind` tells the page: which are on."""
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
    if switch == "table_more":
        evolution.used("table_more", "scrolled", who=who, detail=detail)
    elif switch == "asked_before":
        evolution.used("asked_before", "seen", who=who, detail=detail)
    elif switch == "table_copy":
        evolution.used("table_copy", "copied", who=who, detail=detail)
    else:
        evolution.used("swipe_reply", "swiped", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
