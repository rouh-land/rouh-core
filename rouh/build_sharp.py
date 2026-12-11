"""Four genes for building Rouh faster (night 69 of the ledger, 11 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch, and each lives in the page (the night 69 part of
`rouh/static/app/build_more.js`):

- **What testers tripped on here, in a run's brief** (`brief_problems`, invisible). A run started
  on Rouh's code from a screen is told the problems the testers' trials found on that same screen
  that are still open, worst and most seen first, and how the owner decided any of them should be
  fixed, so the run fixes them on the way rather than a tester finding them again.
- **A picture far bigger than it is shown says so, with Fix it** (`big_pictures`, shows up by
  itself). A picture on the screen sent at four times the pixels it is drawn with, or more, is named
  once a day, with what it weighs, and Fix it opens Start a run with it written.
- **Check the headings, in Start a run** (`heading_check`, you ask for it). The screen behind as its
  outline of headings, with a level skipped, a heading with no words, no first heading or more than
  one, and Put it in the brief.
- **Type ^ to name a recent change, in Start a run** (`caret_changes`). A ^ typed in the brief lists
  the latest commits of Rouh's code (`changes`, read with git), narrowed as more is typed; the one
  picked is written as its short id, its subject and its day, with the files it changed.

The page is told which are on in `#rouhBuildSharp` (`for_page`) and reports each use through
``POST /api/build-sharp`` (`rouh/web/build_sharp.py`), which also gives the problems
(``GET /api/build-sharp/problems?path=``) and the changes (``GET /api/build-sharp/changes``).
No model is asked, and nothing is kept in the database.
"""
from __future__ import annotations

import subprocess
import time

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brief_problems": ("What testers tripped on here, in a run's brief", ("started",)),
    "big_pictures": ("A picture far bigger than it is shown says so, with Fix it", ("fixed",)),
    "heading_check": ("Check the headings, in Start a run", ("checked",)),
    "caret_changes": ("Type ^ to name a recent change, in Start a run", ("named",)),
}

#: The workspace of Rouh's own code in Start a run (`build_faster.CODE`).
CODE = "rouh"

#: How many problems a brief carries, and how many changes ^ lists.
PROBLEMS_MOST = 8
CHANGES_MOST = 150

#: The changes are read again after this many seconds.
KEEP_S = 120

_CHANGES: dict = {"at": 0.0, "list": []}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who) -> dict:
    """What `#rouhBuildSharp` tells the page: which are on, and the workspace a change of Rouh's own
    code starts in ("" where this Rouh has none)."""
    from .config import config

    return {"on": on_for(who), "code": CODE if getattr(config, "app_dir", "") else ""}


def problems(who, path: str) -> list[dict] | None:
    """The testers' problems still open on the screen at `path`, worst and most seen first, or None
    while brief_problems is off. A problem the owner decided carries how they said to fix it."""
    from . import switches
    from .trials import HOW_BAD, screen_key, standing
    from .models import TrialProblem

    if who is None or not switches.on("brief_problems", _org(who)):
        return None
    key = screen_key(str(path or "/")[:400])
    rows = list(TrialProblem.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id), screen=key)
                .exclude(status="closed")
                .only("number", "what", "how_bad", "count", "verdict", "decision", "fix", "status", "last_at"))
    rows = [p for p in rows if standing(p) in ("open", "decided")]
    rows.sort(key=lambda p: (HOW_BAD.index(p.how_bad) if p.how_bad in HOW_BAD else 9, -p.count, -(p.last_at or 0)))
    return [{"number": p.number, "what": " ".join(str(p.what or "").split())[:240], "how_bad": p.how_bad,
             "count": p.count, "decided": " ".join(str(p.decision or "").split())[:300] if standing(p) == "decided" else "",
             "fix": " ".join(str(p.fix or "").split())[:200]}
            for p in rows[:PROBLEMS_MOST]]


def _read_changes() -> list[dict]:
    """The latest commits of Rouh's code, newest first, each with its files."""
    from .config import config

    where = str(getattr(config, "app_dir", "") or "")
    if not where:
        return []
    try:
        out = subprocess.run(
            ["git", "-C", where, "log", f"-{CHANGES_MOST}", "--no-merges", "--name-only",
             "--format=%x1e%h%x1f%ad%x1f%s", "--date=short"],
            capture_output=True, text=True, timeout=15, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    got: list[dict] = []
    for block in out.split("\x1e"):
        lines = [ln for ln in block.strip().split("\n") if ln.strip()]
        if not lines or lines[0].count("\x1f") < 2:
            continue
        sha, day, subject = lines[0].split("\x1f", 2)
        files = [ln.strip() for ln in lines[1:]]
        got.append({"sha": sha.strip(), "day": day.strip(), "subject": subject.strip()[:200],
                    "files": files[:8], "more": max(0, len(files) - 8)})
    return got


def changes(who) -> list[dict] | None:
    """The latest changes of Rouh's code for ^, or None while caret_changes is off for this person."""
    from . import switches

    if who is None or not switches.on("caret_changes", _org(who)):
        return None
    now = time.monotonic()
    if not _CHANGES["list"] or now - _CHANGES["at"] > KEEP_S:
        _CHANGES["list"] = _read_changes()
        _CHANGES["at"] = now
    return list(_CHANGES["list"])


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the four used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "brief_problems":
        evolution.used("brief_problems", "started", who=who, detail=detail)
    elif switch == "big_pictures":
        evolution.used("big_pictures", "fixed", who=who, detail=detail)
    elif switch == "heading_check":
        evolution.used("heading_check", "checked", who=who, detail=detail)
    else:
        evolution.used("caret_changes", "named", who=who, detail=detail)
    return True


__all__ = ["CODE", "GENES", "changes", "for_page", "on_for", "problems", "used"]
