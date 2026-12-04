"""Four genes for building Rouh faster (night 62 of the ledger, 4 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch:

- **This screen's latest changes, in a run's brief** (`brief_recent`, invisible). A run started on
  Rouh's code from a screen that broke had to find for itself what changed there lately, which is
  most often what broke it. Now a brief that says which screen it is about (night 58's "Where I
  was", or "On <screen> (<address>)" as Fix it and Alt-press write it) is given the commits of the
  last 14 days that touched that screen's own files, newest first, at most 5 (`for_code_run`, here).
- **Words cut off say so, with Fix it** (`cut_words`, shows up by itself). Words on one of Rouh's
  screens that do not fit their box and are cut with no "…" to show it are said once for that
  screen, with Fix it, which opens Start a run on Rouh's code with it written (in the page).
- **What cannot be pressed here, in Start a run** (`press_check`, you ask for it). Start a run on
  Rouh's code has What cannot be pressed: it finds the buttons and links of the screen behind that
  another part lies on top of, so a press never reaches them, and lists them with Put it in the
  brief (in the page).
- **Hold two fingers on a part to fix it** (`touch_fix`, changes how you work). On a phone, two
  fingers held still on any part of one of Rouh's screens for half a second open Start a run on
  Rouh's code with that part already written in: night 61's Alt-press, for a phone (in the page).

The page parts are the night 62 part of `rouh/static/app/build_more.js`, told which are on in
`#rouhBuildNimble` (`for_page`), and report each use through ``POST /api/build-nimble``
(`rouh/web/build_nimble.py`). No model is asked, and nothing is kept in the database.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

log = logging.getLogger(__name__)

#: Each gene's switch, its title, and the events the page reports. `brief_recent` is reported by
#: the server, as it gives a brief the screen's changes, and never by the page.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brief_recent": ("This screen's latest changes, in a run's brief", ()),
    "cut_words": ("Words cut off say so, with Fix it", ("fixed",)),
    "press_check": ("What cannot be pressed here, in Start a run", ("checked",)),
    "touch_fix": ("Hold two fingers on a part to fix it", ("pressed",)),
}

#: The workspace of Rouh's own code in Start a run (`build_faster.CODE`).
CODE = "rouh"

#: How far back a change counts as lately, and how many are given.
DAYS = 14
MOST = 5

#: The screen a brief is about: night 58's line, or "On <name> (<path>)" as the page's Fix it,
#: Alt-press and Fix this write it.
SCREEN = re.compile(r"(?:^Where I was: |^On )(?P<name>[^\n(]{1,80}?) \((?P<path>/[^)\s]*)\)", re.M)


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who) -> dict:
    """What `#rouhBuildNimble` tells the page: which are on, and the workspace a change of Rouh's
    own code starts in ("" where this Rouh has none)."""
    from .config import config

    return {"on": on_for(who), "code": CODE if getattr(config, "app_dir", "") else ""}


# --- brief_recent --------------------------------------------------------------------------------


def recent_section(brief: str, org_id: str | None = None, now: datetime | None = None) -> str:
    """The latest changes to the files of the screen a brief is about, for the brief; "" where it
    names no screen, nothing changed lately, the brief already has them, or the switch is off."""
    from . import build_swift, evolution, switches

    org = org_id or None
    if org is None:
        from .modeldefaults import org_now

        org = str(org_now() or "") or None
    if not switches.on("brief_recent", org):
        return ""
    found = SCREEN.search(brief or "")
    if not found or "## What changed on this screen lately" in brief:
        return ""
    path, name = found.group("path"), found.group("name").strip()
    got = build_swift.changes(path)
    since = (now or datetime.now(timezone.utc)) - timedelta(days=DAYS)
    fresh = []
    for c in got.get("changes") or []:
        try:
            at = datetime.fromisoformat(str(c.get("at") or ""))
        except ValueError:
            continue
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        if at >= since:
            fresh.append((at, c))
    if not fresh:
        return ""
    fresh = fresh[:MOST]
    lines = ["## What changed on this screen lately", "",
             f"The newest commits of the last {DAYS} days that touched the files of {name} ({path}), "
             f"newest first, from the gene map's files for {got.get('gene') or 'it'}:", ""]
    lines += [f"- {c['sha']} on {at.strftime('%d %b %Y %H:%M')} UTC: {c['subject']}" for at, c in fresh]
    lines += ["", "When something on this screen broke lately, start with these (`git show <sha>`)."]
    evolution.used("brief_recent", "briefed", detail=f"{path}: {len(fresh)} changes")
    return "\n".join(lines)


def for_code_run(where: dict, preset: str, brief: str, org_id: str | None = None) -> str:
    """The section for a run starting on Rouh's own code, from the Start box (its workspace is
    Rouh's code) or as gene therapy; "" for any other run."""
    if preset != "improve_myself" and str(where.get("space") or "") != CODE:
        return ""
    try:
        return recent_section(brief, org_id)
    except Exception:  # noqa: BLE001 - a run is never held back for this
        log.exception("brief_recent: the screen's changes could not be put in the brief")
        return ""


# --- what the page reports -----------------------------------------------------------------------


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the page's uses: counted, nothing else. False for one not known, an event the page
    does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "cut_words":
        evolution.used("cut_words", "fixed", who=who, detail=detail)
    elif switch == "press_check":
        evolution.used("press_check", "checked", who=who, detail=detail)
    else:
        evolution.used("touch_fix", "pressed", who=who, detail=detail)
    return True


__all__ = ["CODE", "GENES", "for_code_run", "for_page", "on_for", "recent_section", "used"]
