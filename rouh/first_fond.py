"""Four genes for somebody new to Rouh (night 66 of the ledger, 8 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for first-time users, technical or not. Each has its own switch, and each lives
in the page (the night 66 part of `rouh/static/app/new_here.js`):

- **Errors said in plain words** (`plain_errors`, invisible). An error notice in the words of a
  machine ("HTTP 502", "Failed to fetch", "TypeError: ...") says what happened and what to do, in
  plain words; its exact words stay under it, for whoever looks after Rouh.
- **Try it again, on an answer that failed** (`error_again`, shows up by itself). When an answer
  fails, its notice offers Try it again, which asks the message again through the message's own
  Ask this again.
- **Files in this chat** (`chat_files`, you ask for it). In a chat that holds files or pictures,
  Files lists each one; pressing one goes to it in the chat. Where Find in this chat is on, it is
  Find's Files tab (since 13 December 2026); else a pill over the chat.
- **Type # to name a task** (`hash_task`, changes how you work). A # typed in the chat's box lists
  the tasks, narrowed as more is typed, and the one picked is written into the message as
  "task 58 (its name)", which Rouh reads by its number.

The page is told which are on in `#rouhFirstFond` (`for_page`) and reports each use through
``POST /api/first-fond`` (`rouh/web/first_fond.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "plain_errors": ("Errors said in plain words", ("said",)),
    "error_again": ("Try it again, on an answer that failed", ("again",)),
    "chat_files": ("Files in this chat", ("opened",)),
    "hash_task": ("Type # to name a task", ("named",)),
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
    """What `#rouhFirstFond` tells the page: which are on."""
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
    if switch == "plain_errors":
        evolution.used("plain_errors", "said", who=who, detail=detail)
    elif switch == "error_again":
        evolution.used("error_again", "again", who=who, detail=detail)
    elif switch == "chat_files":
        evolution.used("chat_files", "opened", who=who, detail=detail)
    else:
        evolution.used("hash_task", "named", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
