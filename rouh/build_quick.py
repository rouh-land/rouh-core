"""Four genes for building Rouh faster (night 58 of the ledger, 29 November 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch:

- **A dropped connection is kept with what went wrong** (`socket_drops`, invisible). When the
  page's connection to Rouh dropped with no restart behind it, the screen only said Reconnecting
  for a moment, and nothing of it reached a run that could find out why. Now each drop (its close
  code, how long it was away, the screen it was on) is listed in What went wrong here, kept for two
  hours in memory, and handed to the next run of Rouh's own code at the end of its brief.
- **A slow screen says so, with Fix it** (`request_slow`, shows up by itself). A screen whose
  reading took ten seconds just looked empty for ten seconds. Now a reading of Rouh's own server
  that takes eight seconds or more is said once as a notice (what it was loading, how long it
  took), with Fix it, which opens Start a run on Rouh's code with the request and its timing.
  Since 29 November 2026 the notice names the page, the call and where the time went (every
  ``/api/`` answer carries a ``Server-Timing``, `rouh/reqtiming.py`), and Fix it is aimed by
  `rouh/slow_reads.py`: at the shared code of every task or chat when the reading is one of
  many, at the page's own reading when it is a one-off, one notice and one run a shared path.
- **Whose screen is this** (`screen_owner`, you ask for it). The menu's Whose screen is this says
  which gene makes the screen you are on and the files it is made of, from the gene manifests and
  `rouh/genes/owners.json`, with Start a run on it, so a brief names the right files at once.
- **Where you were, in the brief** (`brief_where`, changes how you work). Start a run on Rouh's
  code, opened from any screen, carries a line of where you were (the screen's name and address,
  the window's size, and whether it was a phone) into its brief, shown under the box with Leave it out, so
  "it is broken on the Models page on my phone" never has to be typed.

The page is told which are on, and the screens' names, in `#rouhBuildQuick` (`for_page`); each
reports its use through ``POST /api/build-quick``, a drop through ``POST /api/build-quick/drop``,
and Whose screen is this asks ``GET /api/build-quick/owner`` (`rouh/web/build_quick.py`).
No model is asked.
"""
from __future__ import annotations

import collections
import json
import logging
import threading
import time
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("rouh.build_quick")

#: Each gene's switch, its title, and the events the page reports (`socket_drops`' "briefed" is
#: the server's own, when a run's brief carries its drops).
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "socket_drops": ("A dropped connection is kept with what went wrong", ("listed",)),
    "request_slow": ("A slow screen says so, with Fix it", ("opened",)),
    "screen_owner": ("Whose screen is this", ("opened", "started")),
    "brief_where": ("Where you were, in the brief", ("started",)),
}

#: The workspace of Rouh's own code in Start a run (`build_faster.CODE`).
CODE = "rouh"

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


@lru_cache(maxsize=1)
def _manifests() -> tuple[dict, ...]:
    from . import genes

    try:
        return tuple(genes.read())
    except Exception:  # noqa: BLE001 - a screen is never held back for this
        log.warning("build_quick: the gene manifests could not be read", exc_info=True)
        return ()


@lru_cache(maxsize=1)
def _owners() -> dict:
    try:
        return json.loads((HERE / "genes" / "owners.json").read_text(encoding="utf-8")).get("genes") or {}
    except (OSError, ValueError):
        return {}


def screens() -> list[list[str]]:
    """Every screen with an address of its own, as [route, name], the longest address first, so
    the page can name the screen it is on."""
    seen: dict[str, str] = {}
    for m in _manifests():
        route = str(m.get("route") or "")
        if not route.startswith("/") or route == "/":
            continue
        # The screen's own gene names it, not a lab gene that only adds to it.
        if route not in seen or (m.get("maturity") != "lab" and seen.get(route + "#lab")):
            seen[route] = str(m.get("name") or m.get("id") or route)
            seen[route + "#lab"] = "1" if m.get("maturity") == "lab" else ""
    out = [[r, n] for r, n in seen.items() if not r.endswith("#lab")]
    out.sort(key=lambda p: -len(p[0]))
    return out


def for_page(who) -> dict:
    """What `#rouhBuildQuick` tells the page: which are on, the workspace a change of Rouh's own
    code starts in ("" where this Rouh has none), and the screens' names while one needs them."""
    from .config import config

    on = on_for(who)
    named = screens() if ("brief_where" in on or "screen_owner" in on) else []
    return {"on": on, "code": CODE if getattr(config, "app_dir", "") else "", "screens": named}


# --- screen_owner --------------------------------------------------------------------------------

#: The most genes, and files of each, Whose screen is this lists.
MOST_GENES = 8
MOST_FILES = 14


def _files(gene_id: str) -> list[str]:
    entry = _owners().get(gene_id) or {}
    return [str(f) for f in (entry.get("files") or [])][:MOST_FILES]


def owner(path: str) -> dict:
    """The genes that make the screen at this address, its own first, each with its files."""
    path = "/" + str(path or "/").split("?")[0].strip("/")
    found: list[dict] = []
    best = ""
    for m in _manifests():
        route = str(m.get("route") or "")
        if not route.startswith("/") or route == "/":
            continue
        if path == route or path.startswith(route.rstrip("/") + "/"):
            if len(route) > len(best):
                best = route
    if best:
        for m in _manifests():
            if str(m.get("route") or "") == best:
                found.append(m)
    found.sort(key=lambda m: (m.get("maturity") == "lab", str(m.get("name") or "")))
    genes = []
    for m in found[:MOST_GENES]:
        gid = str(m.get("id") or "")
        genes.append({"id": gid, "name": str(m.get("name") or gid), "title": str(m.get("title") or ""),
                      "lab": m.get("maturity") == "lab", "switch": str(m.get("switch") or ""),
                      "files": _files(gid) or [f"rouh/genes/manifests/{gid}.json"]})
    if not genes:
        # No screen of its own at this address: the main page, which the screen gene makes.
        entry = _owners().get("screen") or {}
        genes.append({"id": "screen", "name": str(entry.get("name") or "The screen"),
                      "title": str(entry.get("what") or ""), "lab": False, "switch": "",
                      "files": _files("screen")})
    return {"path": path, "route": best, "genes": genes, "more": max(0, len(found) - MOST_GENES)}


# --- socket_drops --------------------------------------------------------------------------------

#: How many of the newest a brief is given, how old the oldest may be, and how many are kept a Rouh.
MOST = 8
WITHIN = 2 * 3600
KEPT = 30

_kept: dict[str, collections.deque] = {}
_lock = threading.Lock()


def _clean(text, most: int = 200) -> str:
    from .build_flow import SECRET

    return SECRET.sub("[taken out]", " ".join(str(text or "").split()))[:most]


def drop(who, code: int, away_s: float, screen: str = "", why: str = "") -> bool:
    """A drop of the page's connection to Rouh, as the page saw it once it was back: kept in memory
    for a run's brief. False when it is off."""
    from . import switches

    if who is None or not switches.on("socket_drops", _org(who)):
        return False
    try:
        code = int(code)
    except (TypeError, ValueError):
        code = 0
    try:
        away_s = max(0.0, min(float(away_s), 24 * 3600.0))
    except (TypeError, ValueError):
        away_s = 0.0
    entry = {"at": time.time(), "code": code, "away": round(away_s, 1), "screen": _clean(screen, 160),
             "why": _clean(why, 120)}
    with _lock:
        _kept.setdefault(str(_org(who) or ""), collections.deque(maxlen=KEPT)).append(entry)
    return True


def drops(org_id: str | None, now: float | None = None) -> list[dict]:
    """The newest kept for this organisation, at most `MOST`, none older than `WITHIN`, oldest first."""
    now = time.time() if now is None else now
    with _lock:
        held = list(_kept.get(str(org_id or ""), ()))
    return [dict(e) for e in held if now - float(e["at"]) <= WITHIN][-MOST:]


#: What a close code means, in words.
CODES = {1000: "closed normally", 1001: "the page or the server went away", 1006: "cut with no word why",
         1011: "the server hit an error", 1012: "the server was restarting", 1013: "the server said try again later"}


def drops_section(org_id: str | None = None) -> str:
    """What a run of Rouh's own code is told about the page's dropped connections lately, while
    `socket_drops` is on; "" when it is off or none dropped."""
    from . import switches

    org = org_id or None
    if org is None:
        from .modeldefaults import org_now

        org = str(org_now() or "") or None
    if not switches.on("socket_drops", org):
        return ""
    found = drops(org)
    if not found:
        return ""
    lines = ["## Where the screen lost its connection to Rouh lately",
             "",
             "The person's page lost its connection to Rouh's server in the last two hours with no restart "
             "of Rouh behind it, newest last. They may have nothing to do with this brief: use them where "
             "they help, and say in your report if one was the cause.",
             ""]
    for e in found:
        when = time.strftime("%H:%M:%S UTC", time.gmtime(float(e["at"])))
        said = CODES.get(e["code"], "")
        code = f"code {e['code']}" + (f", {said}" if said else "") if e["code"] else "no close code"
        on = f", on {e['screen']}" if e["screen"] else ""
        why = f", the reason given: {e['why']}" if e["why"] else ""
        lines.append(f"- {when}{on}: dropped ({code}{why}), back after {e['away']:g} s")
    from . import evolution

    evolution.used("socket_drops", "briefed", detail=f"{len(found)} dropped connections in a run's brief")
    return "\n".join(lines)


def for_code_run(where: dict, preset: str, org_id: str | None = None) -> str:
    """The section for a run starting on Rouh's own code, from the Start box (its workspace is
    Rouh's code) or as gene therapy; "" for any other run."""
    if preset != "improve_myself" and str(where.get("space") or "") != CODE:
        return ""
    try:
        return drops_section(org_id)
    except Exception:  # noqa: BLE001 - a run is never held back for this
        log.exception("socket_drops: the dropped connections could not be put in the brief")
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
    if switch == "socket_drops":
        evolution.used("socket_drops", "listed", who=who, detail=detail)
    elif switch == "request_slow":
        evolution.used("request_slow", "opened", who=who, detail=detail)
    elif (switch, event) == ("screen_owner", "opened"):
        evolution.used("screen_owner", "opened", who=who, detail=detail)
    elif switch == "screen_owner":
        evolution.used("screen_owner", "started", who=who, detail=detail)
    else:
        evolution.used("brief_where", "started", who=who, detail=detail)
    return True


# --- request_slow --------------------------------------------------------------------------------


def screen_name(path: str) -> str:
    """The screen's name, from the gene that has its address, or "" when none has it."""
    path = str(path or "/").split("?")[0]
    if path in ("/", ""):
        return "The main page"
    for route, name in screens():
        if path == route or path.startswith(route.rstrip("/") + "/"):
            return name
    first = path.strip("/").split("/")[0]
    return {"chat": "A chat", "task": "A task's page", "project": "A project's page",
            "run": "A run", "artifact": "A card"}.get(first, "")


def slow(who, method: str, path: str, ms, status, *, timing: str = "", screen: str = "/",
         later: str = "") -> dict | None:
    """A slow reading, said exactly (`rouh/slow_reads.py`), or None where request_slow is off."""
    from . import slow_reads, switches

    if who is None or not switches.on("request_slow", _org(who)):
        return None
    try:
        ms = float(ms or 0)
        status = int(status or 0)
    except (TypeError, ValueError):
        ms, status = 0.0, 0
    name = screen_name(screen)
    return slow_reads.describe(method, path, ms, status, timing=timing, screen=screen,
                               screen_name=name, later=later)


__all__ = ["GENES", "drop", "drops", "drops_section", "for_code_run", "for_page", "on_for", "owner",
           "screen_name", "screens", "slow", "used"]
