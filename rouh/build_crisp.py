"""Four genes for building Rouh faster (night 68 of the ledger, 10 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
helps build Rouh faster. Each has its own switch, and each lives in the page (the night 68 part of
`rouh/static/app/build_more.js`):

- **When the screen stuck, in a run's brief** (`brief_stuck`, invisible). The page keeps the
  moments it could not answer a press (the browser's long animation frames, 200 ms or more), and a
  run started on Rouh's code from that screen is told the longest of them, how long each held the
  screen and the script and function that held it.
- **A screen grown too heavy says so, with Fix it** (`heavy_screen`, shows up by itself). When the
  screen holds more than 15,000 parts (elements), a notice says so at most once a day, naming the
  parts that hold the most, with Fix it, which opens Start a run with it written.
- **Check the type, in Start a run** (`type_check`, you ask for it). Every size, weight and font
  of the words on the screen behind, how many parts use each, with the words smaller than 12 px and
  the fonts that are not the screen's own named, and Put it in the brief.
- **Type ! to name a gene, in Start a run** (`bang_genes`, changes how you work). An ! typed in the
  brief lists Rouh's genes by name (`genes`, from `rouh/genes/owners.json`), narrowed as more is
  typed; the one picked is written as its name, its key and the files it owns.

The page is told which are on in `#rouhBuildCrisp` (`for_page`) and reports each use through
``POST /api/build-crisp`` (`rouh/web/build_crisp.py`), which also gives the genes for !
(``GET /api/build-crisp/genes``). No model is asked, and nothing is kept in the database.
"""
from __future__ import annotations

import json
import time

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brief_stuck": ("When the screen stuck, in a run's brief", ("started",)),
    "heavy_screen": ("A screen grown too heavy says so, with Fix it", ("fixed",)),
    "type_check": ("Check the type, in Start a run", ("checked",)),
    "bang_genes": ("Type ! to name a gene, in Start a run", ("named",)),
}

#: The workspace of Rouh's own code in Start a run (`build_faster.CODE`).
CODE = "rouh"

#: How many of a gene's files the list carries; the brief names them all up to this.
FILES_MOST = 8

#: The genes are read again after this many seconds.
KEEP_S = 600

_GENES: dict = {"at": 0.0, "list": []}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who) -> dict:
    """What `#rouhBuildCrisp` tells the page: which are on, and the workspace a change of Rouh's own
    code starts in ("" where this Rouh has none)."""
    from .config import config

    return {"on": on_for(who), "code": CODE if getattr(config, "app_dir", "") else ""}


def _listed() -> list[dict]:
    """Every gene of the map with a name, its key, its name, what it is and its first files."""
    from .genes import owners

    try:
        got = json.loads(owners.MAP.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out: list[dict] = []
    for key, gene in (got.get("genes") or {}).items():
        if not isinstance(gene, dict):
            continue
        name = str(gene.get("name") or "").strip()
        if not name:
            continue
        files = [str(f) for f in (gene.get("files") or []) if isinstance(f, str)]
        out.append({"key": str(key), "name": name[:120], "what": str(gene.get("what") or "")[:200],
                    "files": files[:FILES_MOST], "more": max(0, len(files) - FILES_MOST)})
    return out


def genes(who) -> list[dict] | None:
    """Rouh's genes for !, or None while bang_genes is off for this person."""
    from . import switches

    if who is None or not switches.on("bang_genes", _org(who)):
        return None
    now = time.monotonic()
    if not _GENES["list"] or now - _GENES["at"] > KEEP_S:
        _GENES["list"] = _listed()
        _GENES["at"] = now
    return list(_GENES["list"])


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the four used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "brief_stuck":
        evolution.used("brief_stuck", "started", who=who, detail=detail)
    elif switch == "heavy_screen":
        evolution.used("heavy_screen", "fixed", who=who, detail=detail)
    elif switch == "type_check":
        evolution.used("type_check", "checked", who=who, detail=detail)
    else:
        evolution.used("bang_genes", "named", who=who, detail=detail)
    return True


__all__ = ["CODE", "GENES", "for_page", "genes", "on_for", "used"]
