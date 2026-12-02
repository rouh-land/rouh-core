"""Four genes for building Rouh faster (night 61 of the ledger, 2 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch, and each lives in the page
(the night 61 part of `rouh/static/app/build_more.js`):

- **What the screen told you, in a run's brief** (`brief_notices`, invisible). A notice the
  screen showed the person ("Could not save", "This screen is wider than the window") was gone
  by the time they started a run to fix it, and the run had to be told it again. Now the page
  keeps the notices it showed in the last half hour, and Start a run on Rouh's code from that
  screen carries them, under "What the screen told you".
- **Words too faint to read say so, with Fix it** (`faint_text`, shows up by itself). Words on
  one of Rouh's screens whose colour is too close to the colour behind them (under 3 to 1, where
  the rule for words is 4.5 to 1) are said once for that screen, naming the words and both
  colours, with Fix it, which opens Start a run on Rouh's code with it written.
- **Check this screen, in Start a run** (`screen_check`, you ask for it). Start a run on Rouh's
  code has Check this screen: it looks at the screen behind the dialog against Rouh's design
  rules (a button or link with no name, a box with no label, a picture with no words, a target
  smaller than 44 px on a phone, words too faint) and lists what it found, with Put it in the brief.
- **Alt-press a part to fix it** (`alt_fix`, changes how you work). Holding Alt (Option on a
  Mac) and pressing any part of one of Rouh's screens opens Start a run on Rouh's code with that
  part already written in, in one move instead of four.

The page is told which are on in `#rouhBuildBrisk` (`for_page`) and reports each use through
``POST /api/build-brisk`` (`rouh/web/build_brisk.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brief_notices": ("What the screen told you, in a run's brief", ("started",)),
    "faint_text": ("Words too faint to read say so, with Fix it", ("fixed",)),
    "screen_check": ("Check this screen, in Start a run", ("checked",)),
    "alt_fix": ("Alt-press a part to fix it", ("pressed",)),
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
    """What `#rouhBuildBrisk` tells the page: which are on, and the workspace a change of Rouh's own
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
    if switch == "brief_notices":
        evolution.used("brief_notices", "started", who=who, detail=detail)
    elif switch == "faint_text":
        evolution.used("faint_text", "fixed", who=who, detail=detail)
    elif switch == "screen_check":
        evolution.used("screen_check", "checked", who=who, detail=detail)
    else:
        evolution.used("alt_fix", "pressed", who=who, detail=detail)
    return True


__all__ = ["CODE", "GENES", "for_page", "on_for", "used"]
