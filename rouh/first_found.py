"""Eight genes that make the Guide easier to find your way in (night 74 of the ledger, 15 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." The Guide (`rouh/handholding.py`, `static/handholdingpage.js`) is where a
newcomer finds their way in, and testers kept stopping on its search and its end. After ‹owner›
rejected a row of small buttons on every screen's head ("that ai slop line"), none of these draws a
button: each works through the search box, the list and the foot bar that are already there.

- **The Guide's search puts the best match first** (`guide_rank`, invisible). A tip whose title has the
  words comes first, then one whose topic or summary has them, then by how often they come in it,
  rather than in the order of the path.
- **A misspelt word still finds its tips** (`guide_typos`, invisible). When no tip has a word as typed,
  a word of the Guide one letter away from it is used, and the count line says which.
- **The end of the Guide says it is the end, and where you stand** (`guide_end`, shows up by itself).
  Under the last topic, one quiet line: that was the last of the topics, how many tips are done, and
  the next tip, which a press shows on the list; under a search's results, that is every tip with it.
- **Each topic says how long its tips take** (`topic_time`, shows up by itself). The line that says
  "2 of 9 done" says too about how many minutes the tips not done yet take.
- **Enter in the Guide's search opens the first tip** (`guide_enter`, you ask for it).
- **Press / to search the Guide** (`guide_slash`, you ask for it). The slash key, with nothing being
  typed into, puts the cursor in the Guide's search.
- **The Guide's search stays in reach while you read its results** (`search_stays`, changes how you
  work). While a search is typed, the box and its count stay at the top of the Guide.
- **Next goes through the tips you searched for** (`search_next`, changes how you work). A tip opened
  from a search has Next and Previous through that search's tips, and says so, until the search ends.

Nothing is kept in the database and no model is asked. The page is told which are on in
`#rouhFirstFound` (`for_page`) and reports each use through ``POST /api/first-found``
(`rouh/web/first_found.py`).
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "guide_rank": ("The Guide's search puts the best match first", ("opened",)),
    "guide_typos": ("A misspelt word in the Guide's search still finds its tips", ("opened",)),
    "guide_end": ("The end of the Guide says it is the end, and where you stand", ("next",)),
    "topic_time": ("Each topic of the Guide says how long its tips take", ("opened",)),
    "guide_enter": ("Enter in the Guide's search opens the first tip", ("opened",)),
    "guide_slash": ("Press / to search the Guide", ("focused",)),
    "search_stays": ("The Guide's search stays in reach while you read its results", ("searched_again",)),
    "search_next": ("Next goes through the tips you searched for", ("next",)),
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def on_for(who) -> list[str]:
    """The switches of the eight that are on for this person's organisation, for the page."""
    if who is None:
        return []
    return [name for name in GENES if on(who, name)]


def for_page(who) -> dict:
    """What `#rouhFirstFound` tells the page: which are on."""
    return {"on": on_for(who)}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the eight used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "guide_rank":
        evolution.used("guide_rank", "opened", who=who, detail=detail)
    elif switch == "guide_typos":
        evolution.used("guide_typos", "opened", who=who, detail=detail)
    elif switch == "guide_end":
        evolution.used("guide_end", "next", who=who, detail=detail)
    elif switch == "topic_time":
        evolution.used("topic_time", "opened", who=who, detail=detail)
    elif switch == "guide_enter":
        evolution.used("guide_enter", "opened", who=who, detail=detail)
    elif switch == "guide_slash":
        evolution.used("guide_slash", "focused", who=who, detail=detail)
    elif switch == "search_stays":
        evolution.used("search_stays", "searched_again", who=who, detail=detail)
    else:
        evolution.used("search_next", "next", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on", "on_for", "used"]
