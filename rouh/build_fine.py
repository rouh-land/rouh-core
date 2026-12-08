"""Four genes for building Rouh faster (night 66 of the ledger, 8 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch, and each lives in the page (the night 66 part of
`rouh/static/app/build_more.js`):

- **What is switched off here, in a run's brief** (`brief_off`, invisible). A run started on
  Rouh's code is told which switches are off in this Rouh, with the command that turns each off in
  its test world, where every switch nobody wrote is on: the screen it was sent about may look
  different there for no other reason.
- **A press that did nothing says so, with Fix it** (`dead_press`, shows up by itself). A button
  pressed that changed nothing on the screen, asked the server nothing and went nowhere is named in
  a notice, once a button and a screen, with Fix it, which opens Start a run with it written.
- **Check the colours, in Start a run** (`colour_check`, you ask for it). The colours of the
  screen behind that are none of its tokens (the CSS custom properties on its root) are listed, each
  with where it is used, with Put it in the brief.
- **Your usual lines, in Start a run** (`usual_lines`, changes how you work). A line of a brief is
  kept with one press, in this browser, and every brief after has it one press away.

The page is told which are on in `#rouhBuildFine` (`for_page`) and reports each use through
``POST /api/build-fine`` (`rouh/web/build_fine.py`). No model is asked, and nothing is kept in the
database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brief_off": ("What is switched off here, in a run's brief", ("started",)),
    "dead_press": ("A press that did nothing says so, with Fix it", ("fixed",)),
    "colour_check": ("Check the colours, in Start a run", ("checked",)),
    "usual_lines": ("Your usual lines, in Start a run", ("added",)),
}

#: The workspace of Rouh's own code in Start a run (`build_faster.CODE`).
CODE = "rouh"

#: At most this many switches that are off go into a brief.
OFF_MOST = 60


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def off_here(who) -> list[dict]:
    """The switches that are off in this person's organisation, by name, with their titles."""
    from . import switches

    rows = [r for r in switches.listing(_org(who)) if not r.get("on")]
    return [{"name": r["name"], "title": " ".join(str(r.get("title") or "").split())[:90]}
            for r in rows[:OFF_MOST]]


def for_page(who) -> dict:
    """What `#rouhBuildFine` tells the page: which are on, the workspace a change of Rouh's own code
    starts in ("" where this Rouh has none), and, while brief_off is on, the switches that are off."""
    from .config import config

    on = on_for(who)
    out: dict = {"on": on, "code": CODE if getattr(config, "app_dir", "") else ""}
    if "brief_off" in on:
        out["off"] = off_here(who)
    return out


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the four used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "brief_off":
        evolution.used("brief_off", "started", who=who, detail=detail)
    elif switch == "dead_press":
        evolution.used("dead_press", "fixed", who=who, detail=detail)
    elif switch == "colour_check":
        evolution.used("colour_check", "checked", who=who, detail=detail)
    else:
        evolution.used("usual_lines", "added", who=who, detail=detail)
    return True


__all__ = ["CODE", "GENES", "for_page", "off_here", "on_for", "used"]
