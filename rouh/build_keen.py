"""Four genes for building Rouh faster (night 60 of the ledger, 1 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch, and each lives in the page
(the night 60 part of `rouh/static/app/build_more.js`):

- **What the screen's console said, in a run's brief** (`brief_console`, invisible). A script of
  the page that caught a failure and only wrote a warning to the browser's console left no trace a
  run could read: script errors and failed requests reached a run's brief, a caught one did not.
  Now the page keeps the last warnings and errors written to its console, and Start a run on
  Rouh's code from that screen carries them, under "What the screen's console said".
- **A screen wider than the window says so, with Fix it** (`wide_screen`, shows up by itself). A
  part of one of Rouh's screens that runs past the right edge of the window, which is what makes a
  phone's screen slide sideways and cuts words off, is said once for that screen, naming the part
  and by how much, with Fix it, which opens Start a run on Rouh's code with it written.
- **Point at it** (`point_at`, you ask for it). Start a run on Rouh's code has Point at it: the
  dialog steps aside, the part of the screen under the pointer is outlined, and the one pressed is
  written into the brief by its words, its kind and where it is on the page.
- **Select words, then Fix this** (`select_fix`, changes how you work). Words selected on one of
  Rouh's own screens get a Fix this button beside them, which opens Start a run on Rouh's code with
  the words quoted, the screen and the part they are in.

The page is told which are on in `#rouhBuildKeen` (`for_page`) and reports each use through
``POST /api/build-keen`` (`rouh/web/build_keen.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brief_console": ("What the screen's console said, in a run's brief", ("started",)),
    "wide_screen": ("A screen wider than the window says so, with Fix it", ("fixed",)),
    "point_at": ("Point at it, in Start a run", ("pointed",)),
    "select_fix": ("Select words, then Fix this", ("started",)),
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
    """What `#rouhBuildKeen` tells the page: which are on, and the workspace a change of Rouh's own
    code starts in ("" where this Rouh has none)."""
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
    if switch == "brief_console":
        evolution.used("brief_console", "started", who=who, detail=detail)
    elif switch == "wide_screen":
        evolution.used("wide_screen", "fixed", who=who, detail=detail)
    elif switch == "point_at":
        evolution.used("point_at", "pointed", who=who, detail=detail)
    else:
        evolution.used("select_fix", "started", who=who, detail=detail)
    return True


__all__ = ["CODE", "GENES", "for_page", "on_for", "used"]
