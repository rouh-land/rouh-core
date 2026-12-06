"""Four genes for building Rouh faster (night 64 of the ledger, 6 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch, and each lives in the page (the night 64 part
of `rouh/static/app/build_more.js`):

- **How the screen looked, in a run's brief** (`brief_look`, invisible). A run was told which
  screen and how wide the window was, but not the theme, the text size, the zoom or the browser,
  so a fault seen only in the light theme or at a larger text size was hard to find again. Now a
  run on Rouh's code is sent with one line of how the screen looked.
- **A screen showing "undefined" says so, with Fix it** (`screen_junk`, shows up by itself).
  Words a screen should never show a person ("undefined", "NaN", "[object Object]", a "{{ }}"
  left in) are said once for that screen, with Fix it, which opens Start a run with them written.
- **Check the words, in Start a run** (`words_check`, you ask for it). Start a run on Rouh's code
  has Check the words: it lists the screen's own words that break Rouh's writing rules (a long
  dash, "click here", a word twice, TODO or Lorem left in, shouting in capitals), with Put it in
  the brief.
- **Change the words where they are** (`words_edit`, changes how you work). Start a run on Rouh's
  code has Change words here: the screen behind can be typed on, words are changed where they
  stand, and Done opens Start a run with each change written as "from" and "to"; the screen is put
  back as it was.

The page is told which are on in `#rouhBuildSure` (`for_page`) and reports each use through
``POST /api/build-sure`` (`rouh/web/build_sure.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brief_look": ("How the screen looked, in a run's brief", ("started",)),
    "screen_junk": ("A screen showing \"undefined\" says so, with Fix it", ("fixed",)),
    "words_check": ("Check the words, in Start a run", ("checked",)),
    "words_edit": ("Change the words where they are", ("started",)),
}

#: The workspace of Rouh's own code in Start a run (`build_faster.CODE`).
CODE = "rouh"


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who) -> dict:
    """What `#rouhBuildSure` tells the page: which are on, and the workspace a change of Rouh's
    own code starts in ("" where this Rouh has none)."""
    from .config import config

    return {"on": on_for(who), "code": CODE if getattr(config, "app_dir", "") else ""}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the four used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "brief_look":
        evolution.used("brief_look", "started", who=who, detail=detail)
    elif switch == "screen_junk":
        evolution.used("screen_junk", "fixed", who=who, detail=detail)
    elif switch == "words_check":
        evolution.used("words_check", "checked", who=who, detail=detail)
    else:
        evolution.used("words_edit", "started", who=who, detail=detail)
    return True


__all__ = ["CODE", "GENES", "for_page", "on_for", "used"]
