"""Hold for help: hold anything on Rouh's screen to see what it is.

The owner, 15 December 2026 (chat "Contextual interface help"): Rouh has "a lot of functionality, a
lot of strange naming, and a lot of capabilities that people can't even imagine". Long press or long
click on everything shows a simple-English popup: what this button, element or page is, why it is
there and how to use it, with a link to the right part of the Guide; and since it is invisible by
nature, people are taught it and reminded of it "more than once". Help in the navigation is no
longer a link to the Guide but a popup that tells people to hold for info, with the Guide below.

- **One registry** (`rouh/hold_help.json`): one entry for each control of the main page, each
  navigation row (`nav:<gene>`) and each of Rouh's own pages, written from the Guide's own text.
  Every way in reads it: a hold on a phone, a long click, a resting pointer and ? then a click at a
  desk (`rouh/static/app/hold_help.js`), a screen reader's description, and Rouh in the chat
  (`answer`, through the Guide's tool). The `help` build check (`rouh/buildchecks.py`, `check`
  here) fails when a control of the main page ships without an entry.
- **What each person has held is kept per person** (`user_settings`, `NAME`), so reminders stop on
  every device once it is learned: `{"holds": {key: n}, "days": [day...], "reminded": [day...],
  "lost": day, "practised": when, "first": when}`. A day is the person's own date, as the page says it.
- **Learned** is a hold on `LEARNED_DAYS` different days. Until then a small line reminds them,
  spaced out (`GAPS`, at most `len(GAPS)` times), and once a day at most a hint when they seem lost.
- **The owner sees what is held most**, over everyone of the organisation (`most`): a thing held
  often may need a clearer name.

One switch, `hold_help`. While it is on, the older ways step aside on the page: the hold on the
chat box's buttons (`hold_tip`), the Got it lines (`fork_told`, `cost_told`, the Guide's orb note,
the quicker-way line), and ? opens explain mode, whose bar opens the list of keys.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path

log = logging.getLogger("rouh.hold_help")

SWITCH = "hold_help"
NAME = "hold_help"
FILE = Path(__file__).with_name("hold_help.json")
#: Holds on this many different days and it is learned: no more reminders.
LEARNED_DAYS = 3
#: Days to wait before each reminder, counted from the first visit and then from the last reminder.
GAPS = (0, 1, 2, 4, 7)
#: What the page may report.
ACTS = ("held", "guide", "help_opened", "practised", "reminded", "reminder_closed", "lost", "explain")
#: The longest key kept, and the most different keys kept per person.
KEY_MAX = 80
KEYS_MOST = 400
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_HELD: dict[str, tuple[float, dict]] = {}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who) -> bool:
    from . import switches

    return who is not None and switches.on(SWITCH, _org(who))


# --- the registry ---------------------------------------------------------------------------------


def registry() -> dict:
    """The data file, read again whenever it changes on disk."""
    try:
        at = os.path.getmtime(FILE)
    except OSError:
        return {"entries": {}, "aside": {}}
    held = _HELD.get("file")
    if held and held[0] == at:
        return held[1]
    with open(FILE, encoding="utf-8") as fh:
        got = json.load(fh)
    _HELD["file"] = (at, got)
    return got


def entries() -> dict[str, dict]:
    """Every entry the page is handed: {key: {name, say, line, route, title, at, heading}}, with its Guide
    lesson made into the lesson's address and title. One with no words is left out."""
    from . import handholding

    try:
        data = handholding.content()
        titles = {les["id"]: les.get("title", "") for les in handholding.lessons(data)}
    except Exception:  # noqa: BLE001 - the help works without its Guide links
        log.exception("hold_help: the Guide's lessons could not be read")
        titles = {}
    out: dict[str, dict] = {}
    for key, raw in (registry().get("entries") or {}).items():
        if not isinstance(raw, dict):
            continue
        name, say = str(raw.get("name") or "").strip(), str(raw.get("say") or "").strip()
        if not name or not say:
            continue
        lesson = str(raw.get("lesson") or "")
        row = {"name": name, "say": say}
        if raw.get("line"):
            row["line"] = str(raw["line"])
        if lesson in titles:
            row["route"] = handholding.lesson_route(lesson)
            row["title"] = titles[lesson]
        if raw.get("at"):
            row["at"] = [str(s) for s in raw["at"]]
        if raw.get("heading"):
            row["heading"] = str(raw["heading"])
        out[str(key)] = row
    return out


# --- what is kept ---------------------------------------------------------------------------------


def _blank() -> dict:
    return {"holds": {}, "days": [], "reminded": [], "lost": "", "practised": 0, "first": 0}


def _clean(got) -> dict:
    out = _blank()
    if not isinstance(got, dict):
        return out
    holds = got.get("holds") if isinstance(got.get("holds"), dict) else {}
    out["holds"] = {str(k)[:KEY_MAX]: int(v) for k, v in holds.items() if isinstance(v, (int, float)) and v > 0}
    out["days"] = [d for d in (got.get("days") or []) if isinstance(d, str) and DAY.match(d)][-10:]
    out["reminded"] = [d for d in (got.get("reminded") or []) if isinstance(d, str) and DAY.match(d)][-10:]
    out["lost"] = str(got.get("lost") or "") if DAY.match(str(got.get("lost") or "")) else ""
    out["practised"] = float(got.get("practised") or 0) or 0
    out["first"] = float(got.get("first") or 0) or 0
    return out


def _held(who) -> dict:
    from .models import UserSetting

    value = (UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=NAME)
             .values_list("value", flat=True).first())
    try:
        return _clean(json.loads(value) if value else {})
    except (TypeError, ValueError):
        return _blank()


def _keep(who, held: dict) -> None:
    from .models import UserSetting

    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=NAME,
                     value=json.dumps(held), updated_at=time.time())],
        update_conflicts=True, unique_fields=["user_id", "name"], update_fields=["org_id", "value", "updated_at"])


def learned(held: dict) -> bool:
    return len(set(held.get("days") or [])) >= LEARNED_DAYS


def _owner(who) -> bool:
    from . import rouhmail

    try:
        return rouhmail.is_owner(who)
    except Exception:  # noqa: BLE001 - no owner known: nobody sees the list
        return False


def state(who) -> dict:
    """What the page is told: {on, entries, learned, days, reminded, lost, practised, gaps, owner, most}."""
    if not on(who):
        return {"on": False}
    held = _held(who)
    if not held["first"]:
        held["first"] = time.time()
        _keep(who, held)
    mine = _owner(who)
    return {"on": True, "entries": entries(), "learned": learned(held), "days": held["days"],
            "reminded": held["reminded"], "lost": held["lost"], "practised": bool(held["practised"]),
            "first": held["first"], "gaps": list(GAPS), "need": LEARNED_DAYS,
            "owner": mine, "most": most(who) if mine else []}


def act(who, what: str, key: str = "", day: str = "") -> dict | None:
    """One thing the person did: `held` a thing (its registry key, or `own:<its words>` for one with no
    entry), followed its `guide` link, opened Help (`help_opened`), `practised` on Help's or the first
    run's button, was `reminded` or closed the reminder (`reminder_closed`), was given the `lost` hint,
    or started `explain` mode. `day` is the person's own date. None for something not known."""
    from . import evolution

    if not on(who) or what not in ACTS:
        return None
    key = str(key or "")[:KEY_MAX]
    day = day if DAY.match(str(day or "")) else time.strftime("%Y-%m-%d")
    held = _held(who)
    if what in ("held", "practised"):
        if what == "held":
            if not key:
                return None
            if key in held["holds"] or len(held["holds"]) < KEYS_MOST:
                held["holds"][key] = held["holds"].get(key, 0) + 1
        else:
            held["practised"] = held["practised"] or time.time()
        if day not in held["days"]:
            held["days"] = (held["days"] + [day])[-10:]
    elif what == "reminded":
        if day not in held["reminded"]:
            held["reminded"] = (held["reminded"] + [day])[-10:]
    elif what == "lost":
        held["lost"] = day
    if what in ("held", "practised", "reminded", "lost"):
        _keep(who, held)
    # Each written out, so the use signals' check can read them (rouh/genes/signals.py).
    if what == "held":
        evolution.used(SWITCH, "held", who=who, detail=key)
    elif what == "guide":
        evolution.used(SWITCH, "guide", who=who, detail=key)
    elif what == "help_opened":
        evolution.used(SWITCH, "help_opened", who=who)
    elif what == "practised":
        evolution.used(SWITCH, "practised", who=who, detail=key)
    elif what == "reminder_closed":
        evolution.used(SWITCH, "reminder_closed", who=who)
    elif what == "explain":
        evolution.used(SWITCH, "explain", who=who)
    elif what == "reminded":
        evolution.used(SWITCH, "reminded", who=who)
    else:
        evolution.used(SWITCH, "lost", who=who)
    return {"on": True, "learned": learned(held), "days": held["days"], "reminded": held["reminded"],
            "lost": held["lost"], "practised": bool(held["practised"])}


def most(who, limit: int = 12) -> list[dict]:
    """The things held most, over everyone of the person's organisation: [{key, name, holds, people}]."""
    from .models import UserSetting

    every = entries()
    total: dict[str, int] = {}
    people: dict[str, int] = {}
    for value in UserSetting.objects.filter(org_id=str(who.org_id or ""), name=NAME).values_list("value", flat=True):
        try:
            held = _clean(json.loads(value or "{}"))
        except (TypeError, ValueError):
            continue
        for k, n in held["holds"].items():
            total[k] = total.get(k, 0) + n
            people[k] = people.get(k, 0) + 1
    rows = sorted(total.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]

    def name(k: str) -> str:
        if k in every:
            return every[k]["name"]
        return k[4:] if k.startswith("own:") else k

    return [{"key": k, "name": name(k), "holds": n, "people": people.get(k, 0)} for k, n in rows]


def for_page(who) -> dict:
    """`#rouhHoldHelp`: the state, or {on: False} when the switch is off or nothing can be read."""
    try:
        return state(who)
    except Exception:  # noqa: BLE001 - the page works without it
        log.exception("hold_help: not read for the page")
        return {"on": False}


# --- Rouh in the chat -----------------------------------------------------------------------------

_WORD = re.compile(r"[a-z0-9]+")
_SMALL = {"the", "a", "an", "is", "what", "whats", "this", "that", "does", "do", "button", "icon", "for",
          "of", "it", "on", "in", "to", "and", "mean", "means", "how", "use", "i", "my", "s", "page", "thing",
          "where", "which", "why", "there", "called", "about"}


def answer(question: str, limit: int = 3) -> list[dict]:
    """The entries that best match a question such as "what's the Fork button?": [{name, say, route, title}].
    The words of the question are matched against each entry's name first, then its sentences."""
    words = [w for w in _WORD.findall(str(question or "").lower()) if w not in _SMALL]
    if not words:
        return []
    scored = []
    for key, e in entries().items():
        name = set(_WORD.findall(e["name"].lower())) | set(_WORD.findall(str(e.get("heading") or "").lower()))
        say = set(_WORD.findall(e["say"].lower()))
        hits = sum(3 for w in words if w in name) + sum(1 for w in words if w in say)
        if hits:
            exact = 5 if e["name"].lower() in str(question).lower() else 0
            first = _WORD.findall(e["name"].lower())[:1]
            lead = 2 if first and first[0] in words else 0
            scored.append((hits + exact + lead + (1 if key.startswith("nav:") else 0), key, e))
    scored.sort(key=lambda t: (-t[0], t[1]))
    out = []
    for _, key, e in scored[:limit]:
        row = {"name": e["name"], "say": e["say"]}
        if e.get("route"):
            row["route"] = e["route"]
            row["title"] = e.get("title", "")
        out.append(row)
    return out


# --- the coverage check ---------------------------------------------------------------------------

_CONTROL = re.compile(r"<(button|a|summary|select)\b([^>]*)>", re.I)
_ID = re.compile(r"\bid=\"([^\"{}%]+)\"")


def check(root: str | os.PathLike = ".") -> list[str]:
    """What has no entry: every button, link, summary and list box with an id in the main page's
    template, and every gene with a navigation row. [] when everything is covered."""
    root = Path(root)
    try:
        data = json.loads((root / "rouh" / "hold_help.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"rouh/hold_help.json could not be read: {exc}"]
    covered = set((data.get("aside") or {}).keys())
    for e in (data.get("entries") or {}).values():
        if isinstance(e, dict):
            if not str(e.get("name") or "").strip() or not str(e.get("say") or "").strip():
                continue
            covered.update(str(s) for s in e.get("at") or [])
    keys = set((data.get("entries") or {}).keys())
    missing: list[str] = []
    page = root / "rouh" / "templates" / "rouh" / "index.html"
    try:
        src = page.read_text(encoding="utf-8")
    except OSError:
        src = ""
    for m in _CONTROL.finditer(src):
        idm = _ID.search(m.group(2))
        if idm and f"#{idm.group(1)}" not in covered:
            line = src.count("\n", 0, m.start()) + 1
            missing.append(f"index.html:{line} <{m.group(1)} id=\"{idm.group(1)}\"> has no entry in rouh/hold_help.json")
    for f in sorted((root / "rouh" / "genes" / "manifests").glob("*.json")):
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        place = ((m.get("nav") or {}).get("place") or "")
        if place and place != "none" and f"nav:{m.get('id')}" not in keys:
            missing.append(f"the navigation row of {m.get('id')} has no entry nav:{m.get('id')} in rouh/hold_help.json")
    # The rail's group boxes, drawn by the page from the gene registry's groups.
    try:
        genes_src = (root / "rouh" / "genes" / "__init__.py").read_text(encoding="utf-8")
        groups = re.findall(r'^\s*\("(\w+)", "[^"]+"\),', genes_src.split("GROUP_IDS", 1)[0], re.M)
    except OSError:
        groups = []
    for g in groups:
        if f"#navTab-{g}" not in covered:
            missing.append(f"the rail's group {g} has no entry with #navTab-{g} in rouh/hold_help.json")
    return missing


if __name__ == "__main__":  # python -m rouh.hold_help: the coverage check
    import sys

    gaps = check(Path(__file__).resolve().parent.parent)
    for g in gaps:
        print("FAIL", g)
    print(f"{len(gaps)} without an entry" if gaps else "Every control of the main page and every navigation row has an entry.")
    sys.exit(1 if gaps else 0)
