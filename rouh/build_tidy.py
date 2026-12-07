"""Four genes for building Rouh faster (night 65 of the ledger, 7 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch, and each lives in the page (the night 65 part of
`rouh/static/app/build_more.js`):

- **What the browser kept for this screen, in a run's brief** (`brief_kept`, invisible). A run
  started on Rouh's code is sent what Rouh's page kept in this browser (its own keys in
  localStorage and sessionStorage, short values, never one that looks like a key or a token), so a
  fault that comes from a tip said once or a remembered choice can be found again.
- **Words lying over other words say so, with Fix it** (`text_overlap`, shows up by itself). Once
  a screen, when the words of one part are drawn over the words of another, a notice names both,
  with Fix it, which opens Start a run with them written.
- **Check the focus, in Start a run** (`focus_check`, you ask for it). Each part of the screen
  behind that the keyboard reaches is focused in turn; those that look no different focused are
  listed, with Put it in the brief.
- **Nudge a part, in Start a run** (`nudge_part`, changes how you work). Press a part of the
  screen behind and make it bigger or smaller, give it more or less room, change its words' size
  or move it, where it stands; Done writes each change, From and To in pixels, into the brief and
  puts the screen back.

The page is told which are on in `#rouhBuildTidy` (`for_page`) and reports each use through
``POST /api/build-tidy`` (`rouh/web/build_tidy.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brief_kept": ("What the browser kept for this screen, in a run's brief", ("started",)),
    "text_overlap": ("Words lying over other words say so, with Fix it", ("fixed",)),
    "focus_check": ("Check the focus, in Start a run", ("checked",)),
    "nudge_part": ("Nudge a part, in Start a run", ("started",)),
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
    """What `#rouhBuildTidy` tells the page: which are on, and the workspace a change of Rouh's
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
    if switch == "brief_kept":
        evolution.used("brief_kept", "started", who=who, detail=detail)
    elif switch == "text_overlap":
        evolution.used("text_overlap", "fixed", who=who, detail=detail)
    elif switch == "focus_check":
        evolution.used("focus_check", "checked", who=who, detail=detail)
    else:
        evolution.used("nudge_part", "started", who=who, detail=detail)
    return True


__all__ = ["CODE", "GENES", "for_page", "on_for", "used"]
