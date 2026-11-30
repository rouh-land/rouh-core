"""Four genes for building Rouh faster (night 59 of the ledger, 30 November 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch:

- **A run's brief names the files of the screen you were on** (`brief_files`, invisible). Start a
  run on Rouh's code already carries "Where I was: Models (/anatomy/behaviour/models)" (night 58's
  `brief_where`), and every such run then searched the repository for the files that make that
  screen. Now, as the run starts, the brief is given the screen's gene and its files from the gene
  map (`rouh/genes/owners.json`, through `build_quick.owner`), unless it already lists them.
- **A part of the screen that did not load says so, with Fix it** (`asset_broke`, shows up by
  itself). A stylesheet, script or picture of Rouh's own that failed to load left a screen half
  drawn with no error anywhere: script errors and failed requests were caught, a file that never
  arrived was not. Now the page says once which file did not load, with Fix it, which opens Start a
  run on Rouh's code with it written. Pictures from other sites are left alone.
- **When did this screen change** (`screen_changes`, you ask for it). The menu's link lists the
  newest changes to the files of the screen you are on (`changes`, git's own history of Rouh's
  code), each with its date and what it said, and Start a run on it, which names the change.
- **What you did just before, in a run's brief** (`brief_steps`, changes how you work). Start a
  run on Rouh's code carries the last screens opened and buttons pressed before it, as numbered
  steps, shown under the box with Leave it out. They are kept only in the open page.

The page is told which are on in `#rouhBuildSwift` (`for_page`) and reports each use through
``POST /api/build-swift`` (`rouh/web/build_swift.py`); `brief_files` reports its own as the run
starts. No model is asked, and nothing is kept in the database.
"""
from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path

log = logging.getLogger("rouh.build_swift")

#: Each gene's switch, its title, and the events it reports (`brief_files`' "briefed" is the
#: server's own, when a run's brief is given the screen's files).
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brief_files": ("A run's brief names the files of the screen you were on", ("briefed",)),
    "asset_broke": ("A part of the screen that did not load says so, with Fix it", ("fixed",)),
    "screen_changes": ("When did this screen change", ("opened", "started")),
    "brief_steps": ("What you did just before, in a run's brief", ("started",)),
}

#: The page reports these; `brief_files` is the server's.
PAGE = ("asset_broke", "screen_changes", "brief_steps")

#: The workspace of Rouh's own code in Start a run (`build_faster.CODE`).
CODE = "rouh"

ROOT = Path(__file__).resolve().parent.parent


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who) -> dict:
    """What `#rouhBuildSwift` tells the page: which are on, and the workspace a change of Rouh's own
    code starts in ("" where this Rouh has none)."""
    from .config import config

    return {"on": on_for(who), "code": CODE if getattr(config, "app_dir", "") else ""}


# --- brief_files ---------------------------------------------------------------------------------

#: The line night 58's brief_where puts in a brief: "Where I was: Models (/anatomy/behaviour/models), ...".
WHERE = re.compile(r"^Where I was: (?P<name>.+?) \((?P<path>/[^)\s]*)\)", re.M)


def files_section(brief: str, org_id: str | None = None) -> str:
    """The screen's gene and files, for a brief that says where the person was and does not list
    them already; "" otherwise, or while `brief_files` is off."""
    from . import build_quick, evolution, switches

    org = org_id or None
    if org is None:
        from .modeldefaults import org_now

        org = str(org_now() or "") or None
    if not switches.on("brief_files", org):
        return ""
    found = WHERE.search(brief or "")
    if not found:
        return ""
    path, name = found.group("path"), found.group("name").strip()
    got = build_quick.owner(path)
    genes = got.get("genes") or []
    if not genes:
        return ""
    main = genes[0]
    files = [f for f in main.get("files") or [] if f]
    # Start a run on it (screen_owner) already lists them, and so may the person.
    if not files or "Its files:" in brief or all(f in brief for f in files[:3]):
        return ""
    lines = ["## The files of the screen I was on", "",
             f"{name[:1].upper() + name[1:]} ({path}) is made by the gene {main['id']} ({main['name']}), by its entry in "
             f"rouh/genes/owners.json. Its files:", ""]
    lines += [f"- {f}" for f in files]
    others = [g["id"] for g in genes[1:]]
    if others:
        lines += ["", "These genes add to the same screen too: " + ", ".join(others) + "."]
    lines += ["", "Start from these files; the gene map may be behind, so say in your report if the "
              "screen was made elsewhere."]
    evolution.used("brief_files", "briefed", detail=f"{path}: {len(files)} files of {main['id']}")
    return "\n".join(lines)


def for_code_run(where: dict, preset: str, brief: str, org_id: str | None = None) -> str:
    """The section for a run starting on Rouh's own code, from the Start box (its workspace is
    Rouh's code) or as gene therapy; "" for any other run."""
    if preset != "improve_myself" and str(where.get("space") or "") != CODE:
        return ""
    try:
        return files_section(brief, org_id)
    except Exception:  # noqa: BLE001 - a run is never held back for this
        log.exception("brief_files: the screen's files could not be put in the brief")
        return ""


# --- screen_changes ------------------------------------------------------------------------------

#: How many changes are listed, and how long git may take.
MOST = 8
GIT_S = 6


#: A file owned by more genes than this is shared, not the screen's own.
SHARED = 4


def _sharers() -> dict[str, int]:
    """How many genes own each file, from the gene map."""
    from . import build_quick

    counts: dict[str, int] = {}
    for entry in build_quick._owners().values():
        for f in entry.get("files") or []:
            counts[str(f)] = counts.get(str(f), 0) + 1
    return counts


def changes(path: str) -> dict:
    """The newest changes to the files of the screen at this address, newest first: the screen's
    own gene and its files (`build_quick.owner`), and each commit that touched one of them."""
    from . import build_quick

    got = build_quick.owner(path)
    genes = got.get("genes") or []
    main = genes[0] if genes else {}
    files = [f for f in (main.get("files") or []) if f and "*" not in f and (ROOT / f).exists()]
    # A file most genes share (app.css, views.py) changes with every screen: left out while the
    # screen has files of its own.
    own = [f for f in files if _sharers().get(f, 0) <= SHARED]
    files = own or files
    out = {"path": got.get("path") or path, "gene": str(main.get("id") or ""),
           "name": str(main.get("name") or ""), "files": files, "changes": [], "error": ""}
    if not files:
        out["error"] = "No file of this screen is known."
        return out
    try:
        done = subprocess.run(
            ["git", "-C", str(ROOT), "log", f"-n{MOST}", "--no-merges",
             "--format=%h%x1f%cI%x1f%s", "--", *files],
            capture_output=True, text=True, timeout=GIT_S, check=False)
    except (OSError, subprocess.TimeoutExpired):
        log.warning("screen_changes: git did not answer for %s", path, exc_info=True)
        out["error"] = "The history of Rouh's code could not be read here."
        return out
    if done.returncode != 0:
        log.warning("screen_changes: git said %s", (done.stderr or "").strip()[:300])
        out["error"] = "The history of Rouh's code could not be read here."
        return out
    for line in (done.stdout or "").splitlines():
        parts = line.split("\x1f")
        if len(parts) == 3:
            out["changes"].append({"sha": parts[0], "at": parts[1], "subject": parts[2][:240]})
    return out


# --- what the page reports -----------------------------------------------------------------------


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the page's uses: counted, nothing else. False for one not known, an event the page
    does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in PAGE or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "asset_broke":
        evolution.used("asset_broke", "fixed", who=who, detail=detail)
    elif (switch, event) == ("screen_changes", "opened"):
        evolution.used("screen_changes", "opened", who=who, detail=detail)
    elif switch == "screen_changes":
        evolution.used("screen_changes", "started", who=who, detail=detail)
    else:
        evolution.used("brief_steps", "started", who=who, detail=detail)
    return True


__all__ = ["GENES", "PAGE", "changes", "files_section", "for_code_run", "for_page", "on_for", "used"]
