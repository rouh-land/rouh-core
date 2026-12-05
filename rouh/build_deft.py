"""Four genes for building Rouh faster (night 63 of the ledger, 5 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch, and each lives in the page (the night 63 part
of `rouh/static/app/build_more.js`):

- **What was in view, in a run's brief** (`brief_view`, invisible). A run started from a screen was
  told which screen it was and the window's size, but not which part of a long screen the person
  was looking at, so it had to guess. Now the headings and the first words of what was on the
  screen as Start a run opened go with the brief, under "What was in view".
- **A picture squashed out of shape says so, with Fix it** (`squashed_pics`, shows up by itself).
  A picture drawn wider or taller than its own shape, by more than a tenth, with nothing to keep
  its shape, is said once for that screen, with Fix it, which opens Start a run with it written.
- **Check it with the keyboard, in Start a run** (`keys_check`, you ask for it). Start a run on
  Rouh's code has Check with the keyboard: it lists the parts of the screen behind that a mouse can
  press and Tab never reaches, and the parts that jump the Tab order, with Put it in the brief.
- **Mark several parts, then one run** (`mark_many`, changes how you work). Holding Shift and Alt
  (Option on a Mac) while pressing parts of a screen marks each with a number; Start a run then
  opens with every marked part written in, so one run fixes them all.

The page is told which are on in `#rouhBuildDeft` (`for_page`) and reports each use through
``POST /api/build-deft`` (`rouh/web/build_deft.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brief_view": ("What was in view, in a run's brief", ("started",)),
    "squashed_pics": ("A picture squashed out of shape says so, with Fix it", ("fixed",)),
    "keys_check": ("Check it with the keyboard, in Start a run", ("checked",)),
    "mark_many": ("Mark several parts, then one run", ("started",)),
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
    """What `#rouhBuildDeft` tells the page: which are on, and the workspace a change of Rouh's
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
    if switch == "brief_view":
        evolution.used("brief_view", "started", who=who, detail=detail)
    elif switch == "squashed_pics":
        evolution.used("squashed_pics", "fixed", who=who, detail=detail)
    elif switch == "keys_check":
        evolution.used("keys_check", "checked", who=who, detail=detail)
    else:
        evolution.used("mark_many", "started", who=who, detail=detail)
    return True


__all__ = ["CODE", "GENES", "for_page", "on_for", "used"]
