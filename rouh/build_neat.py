"""Four genes for building Rouh faster (night 67 of the ledger, 9 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch, and each lives in the page (the night 67 part of
`rouh/static/app/build_more.js`):

- **Which version of Rouh you were looking at, in a run's brief** (`brief_version`, invisible). A
  run started on Rouh's code is told which commit the screen was drawn from, when the page was
  loaded, and which commit Rouh runs now; when they differ, that the screen was older and may
  already have changed.
- **A screen that jumps as it loads says so, with Fix it** (`jumpy_screen`, shows up by itself).
  Parts of a screen that move by themselves, with no press before it, by more than the web's own
  "needs improvement" mark, are named in a notice, at most once a day, with Fix it, which opens Start a
  run with it written.
- **Check the requests, in Start a run** (`requests_check`, you ask for it). What the screen
  behind asked the server for since it opened: how many and how much, the slowest, the largest and
  any asked more than once, with Put it in the brief.
- **Type @ to name a file, in Start a run** (`at_files`, changes how you work). An @ typed in the
  brief lists the files of Rouh's code (`files`), narrowed as more is typed, and the one picked is
  written as its path.

The page is told which are on in `#rouhBuildNeat` (`for_page`) and reports each use through
``POST /api/build-neat`` (`rouh/web/build_neat.py`), which also gives the files for @
(``GET /api/build-neat/files``). No model is asked, and nothing is kept in the database.
"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brief_version": ("Which version of Rouh you were looking at, in a run's brief", ("started",)),
    "jumpy_screen": ("A screen that jumps as it loads says so, with Fix it", ("fixed",)),
    "requests_check": ("Check the requests, in Start a run", ("checked",)),
    "at_files": ("Type @ to name a file, in Start a run", ("named",)),
}

#: The workspace of Rouh's own code in Start a run (`build_faster.CODE`).
CODE = "rouh"

#: The code that is running, which is Rouh's code: its files are what a brief names.
ROOT = Path(__file__).resolve().parent.parent

#: Folders never listed: what is built, fetched or kept beside the code.
SKIP = {".git", ".venv", ".venv-e2e", "node_modules", "__pycache__", ".one", ".rouh", ".design", "data",
        "workspace", ".mypy_cache", ".pytest_cache", "staticfiles"}

#: At most this many files are listed, and they are read again after this many seconds.
MOST = 6000
KEEP_S = 600

_FILES: dict = {"at": 0.0, "list": []}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who, revision: str = "") -> dict:
    """What `#rouhBuildNeat` tells the page: which are on, the workspace a change of Rouh's own code
    starts in ("" where this Rouh has none), and, while brief_version is on, the commit the page is
    drawn from."""
    from .config import config

    on = on_for(who)
    out: dict = {"on": on, "code": CODE if getattr(config, "app_dir", "") else ""}
    if "brief_version" in on:
        out["revision"] = str(revision or "")[:40]
    return out


def _listed() -> list[str]:
    """The files of Rouh's code, by git where it is a checkout, else by walking it."""
    try:
        got = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True, timeout=8)
        if got.returncode == 0 and got.stdout.strip():
            return [line for line in got.stdout.splitlines()
                    if line and not line.startswith("workspace/")][:MOST]
    except (OSError, subprocess.SubprocessError):
        pass
    out: list[str] = []
    for top, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        for n in sorted(names):
            if n.endswith((".pyc", ".pyo")):
                continue
            out.append(os.path.relpath(os.path.join(top, n), ROOT))
            if len(out) >= MOST:
                return out
    return out


def files(who) -> list[str] | None:
    """The files of Rouh's code for @, or None while at_files is off for this person."""
    from . import switches

    if who is None or not switches.on("at_files", _org(who)):
        return None
    now = time.monotonic()
    if not _FILES["list"] or now - _FILES["at"] > KEEP_S:
        _FILES["list"] = _listed()
        _FILES["at"] = now
    return list(_FILES["list"])


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the four used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "brief_version":
        evolution.used("brief_version", "started", who=who, detail=detail)
    elif switch == "jumpy_screen":
        evolution.used("jumpy_screen", "fixed", who=who, detail=detail)
    elif switch == "requests_check":
        evolution.used("requests_check", "checked", who=who, detail=detail)
    else:
        evolution.used("at_files", "named", who=who, detail=detail)
    return True


__all__ = ["CODE", "GENES", "files", "for_page", "on_for", "used"]
