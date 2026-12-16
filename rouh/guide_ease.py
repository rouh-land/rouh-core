"""Eight genes that make reading and searching the Guide easier (night 75 of the ledger, 16 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." Each comes from where testers stopped in the Guide (`rouh/handholding.py`,
`static/handholdingpage.js`). After ‹owner› rejected a row of small buttons on every screen's head
("that ai slop line"), none of these draws a button on a screen's head: each works through what is
already there (a key, the Back that is there, the bar at a tip's foot, the search box).

- **The Done bar steps aside while you read a tip on a phone** (`reading_room`, invisible). On a phone,
  while you scroll down a tip, the Done bar slides out of the way and Back stays (trial 1626); scroll up
  a little, or reach the tip's end, and the bar comes back (problems 15070 and 18837).
- **The Guide's search knows everyday words for its own** (`guide_words`, invisible). A word no tip
  has, such as "pricing", "integrations" or "erase", is read as the Guide's own
  word for it, and the count line says which.
- **A tip you left half read opens where you stopped** (`tip_where_stopped`, shows up by itself), with
  one quiet line there, on this device.
- **No tip for your words: ask Rouh instead** (`guide_ask_rouh`, shows up by itself). A search that
  finds nothing offers one button that puts the question in the chat's box, ready to send.
- **Left and right arrow keys between the Guide's tips** (`tip_arrows`, you ask for it).
- **Up and down arrows choose a result in the Guide's search** (`result_arrows`, you ask for it).
- **Back from a tip goes back to your search results** (`back_to_results`, changes how you work),
  and says so (problem 18829).
- **A tip opened from a search lands on your word** (`search_lands`, changes how you work), marked,
  when the tip's title does not have it (problem 18775).

Nothing is kept in the database and no model is asked; where a tip was left is kept in the browser.
The page is told which are on in `#rouhGuideEase` (`for_page`) and reports each use through
``POST /api/guide-ease`` (`rouh/web/guide_ease.py`).
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "reading_room": ("The Done bar steps aside while you read a tip on a phone", ("read_through",)),
    "guide_words": ("The Guide's search knows everyday words for its own", ("opened",)),
    "tip_where_stopped": ("A tip you left half read opens where you stopped", ("carried_on",)),
    "guide_ask_rouh": ("No tip for your words: ask Rouh instead, in one press", ("asked",)),
    "tip_arrows": ("Left and right arrow keys between the Guide's tips", ("moved",)),
    "result_arrows": ("Up and down arrows choose a result in the Guide's search", ("opened",)),
    "back_to_results": ("Back from a tip goes back to your search results", ("back",)),
    "search_lands": ("A tip opened from a search lands on your word", ("landed",)),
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
    """What `#rouhGuideEase` tells the page: which are on."""
    return {"on": on_for(who)}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the eight used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "reading_room":
        evolution.used("reading_room", "read_through", who=who, detail=detail)
    elif switch == "guide_words":
        evolution.used("guide_words", "opened", who=who, detail=detail)
    elif switch == "tip_where_stopped":
        evolution.used("tip_where_stopped", "carried_on", who=who, detail=detail)
    elif switch == "guide_ask_rouh":
        evolution.used("guide_ask_rouh", "asked", who=who, detail=detail)
    elif switch == "tip_arrows":
        evolution.used("tip_arrows", "moved", who=who, detail=detail)
    elif switch == "result_arrows":
        evolution.used("result_arrows", "opened", who=who, detail=detail)
    elif switch == "back_to_results":
        evolution.used("back_to_results", "back", who=who, detail=detail)
    else:
        evolution.used("search_lands", "landed", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on", "on_for", "used"]
