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
ACTS = ("held", "guide", "help_opened", "practised", "reminded", "reminder_closed", "lost", "explain", "gap")
#: The most gaps kept per person (`gap`), the oldest dropped first.
GAPS_KEPT = 60
#: The longest key kept, and the most different keys kept per person.
KEY_MAX = 80
KEYS_MOST = 400
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_HELD: dict[str, tuple[float, dict]] = {}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def _orgkey(who) -> str:
    """The organisation as its rows are keyed: "" for a person with none."""
    return str(getattr(who, "org_id", "") or "")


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


def own_words(org) -> dict[str, dict]:
    """The organisation's own words over Rouh's: {key: {say, line}}, only what was changed."""
    from .models import HoldHelpText

    if org is None:
        return {}
    out: dict[str, dict] = {}
    for key, say, line in HoldHelpText.objects.filter(org_id=str(org or "")).values_list("key", "say", "line"):
        got = {}
        if say.strip():
            got["say"] = say.strip()
        if line.strip():
            got["line"] = line.strip()
        if got:
            out[key] = got
    return out


def entries(org=None) -> dict[str, dict]:
    """Every entry the page is handed: {key: {name, say, line, route, title, at, heading}}, with its Guide
    lesson made into the lesson's address and title, and the organisation's own words (`org`, from the
    Help texts page) over Rouh's. One with no words is left out."""
    from . import handholding

    try:
        data = handholding.content()
        titles = {les["id"]: les.get("title", "") for les in handholding.lessons(data)}
    except Exception:  # noqa: BLE001 - the help works without its Guide links
        log.exception("hold_help: the Guide's lessons could not be read")
        titles = {}
    try:
        mine = own_words(org)
    except Exception:  # noqa: BLE001 - Rouh's own words still show
        log.exception("hold_help: the organisation's own words could not be read")
        mine = {}
    out: dict[str, dict] = {}
    for key, raw in (registry().get("entries") or {}).items():
        if not isinstance(raw, dict):
            continue
        if key in mine:
            raw = {**raw, **mine[key]}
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
        if raw.get("own_name"):
            row["own_name"] = True
        out[str(key)] = row
    return out


# --- what is kept ---------------------------------------------------------------------------------


def _blank() -> dict:
    return {"holds": {}, "days": [], "reminded": [], "lost": "", "practised": 0, "first": 0, "gaps": {}}


def _gap(got) -> dict | None:
    """One gap as kept: {name, at, page, n, first, last}, or None for one not shaped as the page sends it."""
    if not isinstance(got, dict):
        return None
    at = str(got.get("at") or "").strip()[:200]
    name = str(got.get("name") or "").strip()[:80]
    if not at or not name:
        return None
    return {"name": name, "at": at, "page": str(got.get("page") or "")[:120],
            "n": int(got.get("n") or 1) if isinstance(got.get("n"), (int, float)) else 1,
            "first": float(got.get("first") or 0) or 0, "last": float(got.get("last") or 0) or 0}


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
    gaps = got.get("gaps") if isinstance(got.get("gaps"), dict) else {}
    for at, g in gaps.items():
        kept = _gap(g)
        if kept:
            out["gaps"][kept["at"]] = kept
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
    return {"on": True, "entries": entries(_orgkey(who)), "learned": learned(held), "days": held["days"],
            "reminded": held["reminded"], "lost": held["lost"], "practised": bool(held["practised"]),
            "first": held["first"], "gaps": list(GAPS), "need": LEARNED_DAYS,
            "owner": mine, "most": most(who) if mine else [],
            "aside": sorted(str(k) for k in (registry().get("aside") or {}))}


def act(who, what: str, key: str = "", day: str = "", gap: dict | None = None) -> dict | None:
    """One thing the person did: `held` a thing (its registry key, or `own:<its words>` for one with no
    entry), followed its `guide` link, opened Help (`help_opened`), `practised` on Help's or the first
    run's button, was `reminded` or closed the reminder (`reminder_closed`), was given the `lost` hint,
    or started `explain` mode; or held a control with no entry of its own (`gap`, with `gap` = {name, at,
    page}: what it reads, where it is, and on which page), kept so the owner sees it on Help texts and
    it is written. `day` is the person's own date. None for something not known."""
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
    elif what == "gap":
        kept = _gap(gap)
        if kept is None:
            return None
        now = time.time()
        was = held["gaps"].get(kept["at"])
        kept.update({"n": (was["n"] + 1) if was else 1, "first": (was or {}).get("first") or now, "last": now})
        held["gaps"][kept["at"]] = kept
        if len(held["gaps"]) > GAPS_KEPT:
            for old in sorted(held["gaps"], key=lambda a: held["gaps"][a]["last"])[:len(held["gaps"]) - GAPS_KEPT]:
                held["gaps"].pop(old, None)
    if what in ("held", "practised", "reminded", "lost", "gap"):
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
    elif what == "gap":
        log.warning("hold_help: %s held with no entry of its own (%s, on %s)", kept["name"], kept["at"], kept["page"])
        return {"on": True, "learned": learned(held), "days": held["days"], "reminded": held["reminded"],
                "lost": held["lost"], "practised": bool(held["practised"])}
    else:
        evolution.used(SWITCH, "lost", who=who)
    return {"on": True, "learned": learned(held), "days": held["days"], "reminded": held["reminded"],
            "lost": held["lost"], "practised": bool(held["practised"])}


def most(who, limit: int = 12) -> list[dict]:
    """The things held most, over everyone of the person's organisation: [{key, name, holds, people}]."""
    from .models import UserSetting

    every = entries(_orgkey(who))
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


# --- the owner's own words: Help texts -----------------------------------------------------------

#: Typing that saves itself while the same person changes the same words within this many seconds is
#: one correction, not one for every pause.
EDIT_JOIN = 600
#: The longest words kept for an explanation and for its short line.
SAY_MAX = 1200
LINE_MAX = 200
#: The areas the page groups the entries in, in this order (each entry's `area`).
AREAS = (
    ("menu", "The menu"),
    ("chat", "The chat and its box"),
    ("pictures", "Pictures"),
    ("canvas", "The canvas and its pages"),
    ("top", "The top bar, search and notices"),
    ("runs", "Runs and Active"),
    ("people", "Mail, messages and contacts"),
    ("settings", "Settings and you"),
    ("pages", "Pages from the menu"),
    ("live", "Live and the live browser"),
)


#: The Help texts page's own switch: a creator-only gene (`creator_only` in its manifest). Petar,
#: 15 December 2026: "Make this feature available only for me, creator." So the page, its link, the
#: corrections, the downloads and the saving are the Creator Rouh's owner's alone; holding anything for
#: help, and the words they wrote, stay everyone's.
TEXTS_SWITCH = "help_texts"


def may_edit(who) -> bool:
    """Whether this person has the Help texts page: only the Creator Rouh's owner (`switches.on_for`)."""
    from . import switches

    return who is not None and switches.on_for(TEXTS_SWITCH, who)


def texts_refused() -> str:
    return "Help texts is only on the Creator Rouh, for its owner."


def _first(raw: dict) -> dict:
    return raw.get("first") if isinstance(raw.get("first"), dict) else {}


def texts(who) -> dict:
    """The Help texts page: every entry, grouped by area, with Rouh's words, the owner's own where they
    changed them, and Rouh's first words where Rouh rewrote them; and how many were corrected."""
    from .models import HoldHelpEdit

    org = _orgkey(who)
    mine = own_words(org)
    names = dict(AREAS)
    groups: dict[str, list] = {a: [] for a, _ in AREAS}
    for key, raw in sorted((registry().get("entries") or {}).items(), key=lambda kv: (str(kv[1].get("name") or "").lower(),
                                                                                    str(kv[1].get("where") or ""))):
        if not isinstance(raw, dict) or not str(raw.get("say") or "").strip():
            continue
        area = str(raw.get("area") or "pages")
        row = {"key": key, "name": str(raw.get("name") or ""), "rouh": {"say": str(raw.get("say") or "")},
               "yours": mine.get(key, {})}
        if raw.get("where"):
            row["where"] = str(raw["where"])
        if raw.get("line"):
            row["rouh"]["line"] = str(raw["line"])
        if _first(raw):
            row["first"] = _first(raw)
        groups.setdefault(area, []).append(row)
    edits = HoldHelpEdit.objects.filter(org_id=org)
    return {"on": on(who), "may_edit": may_edit(who),
            "areas": [{"id": a, "name": names.get(a, a), "entries": groups[a]} for a in groups if groups[a]],
            "changed": len(mine), "corrections": edits.count(), "gaps": gaps(who),
            "keys": edits.values("key").distinct().count()}


def gaps(who) -> list[dict]:
    """What people held that has no entry of its own, over everyone of the organisation, most held first:
    [{name, at, page, n, people, last}]. Each needs an entry in rouh/hold_help.json; the landing's screen
    check fails on any it can see, so these are the ones only a person found."""
    from .models import UserSetting

    every = registry().get("entries") or {}
    known = {str(s) for e in every.values() if isinstance(e, dict) for s in (e.get("at") or [])}
    out: dict[str, dict] = {}
    for value in UserSetting.objects.filter(org_id=_orgkey(who), name=NAME).values_list("value", flat=True):
        try:
            held = _clean(json.loads(value or "{}"))
        except (TypeError, ValueError):
            continue
        for at, g in held["gaps"].items():
            if at in known:
                continue
            row = out.setdefault(at, {**g, "n": 0, "people": 0})
            row["n"] += g["n"]
            row["people"] += 1
            row["last"] = max(row["last"], g["last"])
    return sorted(out.values(), key=lambda r: (-r["n"], -r["last"], r["name"]))


class Refused(Exception):
    """Something the Help texts page may not do, in words for the person."""


def save(who, key: str, field: str, words: str, how: str = "typed") -> dict:
    """The owner's words for one entry's `say` or `line`; their correction is written down. Words equal
    to Rouh's own (or `how` = `reset`) put Rouh's words back. Answers the entry's words now."""
    from .models import HoldHelpEdit, HoldHelpText

    if not may_edit(who):
        raise Refused(texts_refused())
    raw = (registry().get("entries") or {}).get(key)
    if not isinstance(raw, dict):
        raise Refused("There is no help text by that name.")
    if field not in ("say", "line") or (field == "line" and not raw.get("line")):
        raise Refused("Only an explanation, or a short line where there is one, can be changed.")
    rouh = str(raw.get(field) or "").strip()
    words = re.sub(r"[ \t]+", " ", str(words or "")).strip()
    if how == "reset":
        words = rouh
    if not words:
        raise Refused("An explanation cannot be empty: put Rouh's words back instead.")
    if len(words) > (SAY_MAX if field == "say" else LINE_MAX):
        raise Refused(f"That is too long: at most {SAY_MAX if field == 'say' else LINE_MAX} letters.")
    org, now = _orgkey(who), time.time()
    row = HoldHelpText.objects.filter(org_id=org, key=key).first()
    was = (getattr(row, field) if row else "") or rouh
    if words == was:
        return _now_words(org, key, raw)
    mine = "" if words == rouh else words
    if row is None:
        row = HoldHelpText(org_id=org, key=key)
    setattr(row, field, mine)
    row.updated_at, row.updated_by = now, str(who.user_id)
    if row.pk and not row.say and not row.line:
        row.delete()
    elif row.say or row.line:
        row.save()
    last = (HoldHelpEdit.objects.filter(org_id=org, key=key, field=field).order_by("-at").first())
    if (last and last.user_id == str(who.user_id) and how == "typed" and last.how == "typed"
            and now - last.at < EDIT_JOIN):
        last.now, last.at = words, now
        if last.now == last.was:
            last.delete()
        else:
            last.save(update_fields=["now", "at"])
    else:
        HoldHelpEdit.objects.create(org_id=org, user_id=str(who.user_id), key=key, field=field, was=was, now=words,
                                    rouh=rouh, first=str(_first(raw).get(field) or ""), how=how,
                                    started_at=now, at=now)
    from . import evolution

    evolution.used(TEXTS_SWITCH, "edited", who=who, detail=key)
    return _now_words(org, key, raw)


def _now_words(org: str, key: str, raw: dict) -> dict:
    yours = own_words(org).get(key, {})
    return {"key": key, "yours": yours, "say": yours.get("say") or raw.get("say"),
            "line": yours.get("line") or raw.get("line") or ""}


def history(who, limit: int = 0) -> list[dict]:
    """Every correction, newest first: {id, key, name, field, was, now, rouh, first, how, started_at, at, by}."""
    from .models import HoldHelpEdit

    every = registry().get("entries") or {}
    rows = HoldHelpEdit.objects.filter(org_id=_orgkey(who)).order_by("-at", "-id")
    if limit:
        rows = rows[:limit]
    return [{"id": r.id, "key": r.key, "name": str((every.get(r.key) or {}).get("name") or r.key),
             "area": str((every.get(r.key) or {}).get("area") or ""), "field": r.field, "was": r.was,
             "now": r.now, "rouh": r.rouh, "first": r.first, "how": r.how, "started_at": r.started_at,
             "at": r.at, "by": r.user_id} for r in rows]


def export(who) -> dict:
    """Everything for analysis: each entry's first, Rouh's and the owner's words, and every correction."""
    org = _orgkey(who)
    mine = own_words(org)
    out = []
    for key, raw in sorted((registry().get("entries") or {}).items()):
        if not isinstance(raw, dict):
            continue
        out.append({"key": key, "name": raw.get("name"), "area": raw.get("area"), "first": _first(raw),
                    "rouh": {k: raw[k] for k in ("say", "line") if raw.get(k)}, "yours": mine.get(key, {})})
    return {"exported_at": time.time(), "entries": out, "corrections": history(who)}


# --- Rouh in the chat -----------------------------------------------------------------------------

_WORD = re.compile(r"[a-z0-9]+")
_SMALL = {"the", "a", "an", "is", "what", "whats", "this", "that", "does", "do", "button", "icon", "for",
          "of", "it", "on", "in", "to", "and", "mean", "means", "how", "use", "i", "my", "s", "page", "thing",
          "where", "which", "why", "there", "called", "about"}


def answer(question: str, limit: int = 3, org=None) -> list[dict]:
    """The entries that best match a question such as "what's the Fork button?": [{name, say, route, title}].
    The words of the question are matched against each entry's name first, then its sentences."""
    words = [w for w in _WORD.findall(str(question or "").lower()) if w not in _SMALL]
    if not words:
        return []
    scored = []
    for key, e in entries(org).items():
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


#: The owner's two tests for every explanation, 15 December 2026: someone who reads only the words can say
#: what they will find there, and the words say more than the name. These numbers are the floor a check can
#: hold: at least this many words, and this many that are neither the name's nor small words.
SAY_WORDS = 14
SAY_NEW = 7
LINE_WORDS = 4
_PLAIN = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "it", "its", "is", "are", "you", "your",
          "this", "that", "with", "here", "there", "from", "by", "at", "as", "be", "can", "rouh", "rouh's", "page",
          "button", "menu", "settings", "opens", "open", "shows", "show", "list", "lists", "what", "which", "where"}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", str(text or "").lower())


# Names inside Rouh's code that no screen shows a person.
INNER = ("anatomy",)


def quality(key: str, e: dict) -> list[str]:
    """What fails the owner's two tests in one entry, as far as a check can tell: too short, only its
    name said again, a short line that is its name, no area, or a long dash."""
    name, say, line = str(e.get("name") or ""), str(e.get("say") or ""), str(e.get("line") or "")
    out = []
    words = _words(say)
    own = set(_words(name)) | set(_words(e.get("heading") or ""))
    new = {w for w in words if w not in own and w not in _PLAIN}
    if len(words) < SAY_WORDS:
        out.append(f"{key}: its explanation has {len(words)} words; at least {SAY_WORDS} say what is there")
    if len(new) < SAY_NEW:
        out.append(f"{key}: its explanation says little beyond its name \"{name}\" ({len(new)} new words, at least {SAY_NEW})")
    if line:
        lw = _words(line)
        if len(lw) < LINE_WORDS or not {w for w in lw if w not in own and w not in _PLAIN}:
            out.append(f"{key}: its short line \"{line}\" only says its name again")
    if str(e.get("area") or "") not in {a for a, _ in AREAS}:
        out.append(f"{key}: no area of the Help texts page (one of {', '.join(a for a, _ in AREAS)})")
    inner = [w for w in INNER if w in set(_words(say + " " + line))]
    if inner:
        out.append(f"{key}: says {', '.join(inner)}, a name no screen shows; use the name on the screen")
    if "\u2014" in say + line or "\u2013" in say + line:
        out.append(f"{key}: a long dash; use a plain hyphen or a comma")
    return out


def check(root: str | os.PathLike = ".") -> list[str]:
    """What has no entry: every button, link, summary and list box with an id in the main page's
    template, every gene with a navigation row, every group of Settings; and every entry that fails the
    owner's two tests as far as `quality` can tell. [] when everything is covered and written."""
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
    # Settings' own groups, drawn in the navigation as #nav-anatomy-<group>.
    try:
        anatomy = re.findall(r'^\s*\("([\w-]+)", "[^"]+"\),', genes_src.split("ANATOMY: tuple", 1)[1].split(")\n)", 1)[0], re.M)
    except (IndexError, NameError):
        anatomy = []
    for g in anatomy:
        if f"#nav-anatomy-{g}" not in covered:
            missing.append(f"Settings' group {g} has no entry with #nav-anatomy-{g} in rouh/hold_help.json")
    shared: dict[str, list] = {}
    for key, e in sorted((data.get("entries") or {}).items()):
        if isinstance(e, dict):
            missing.extend(quality(key, e))
            shared.setdefault(str(e.get("name") or "").strip().lower(), []).append((key, str(e.get("where") or "").strip()))
    # A name several controls share ("Cancel", "Close") is told apart on the Help texts page by where each sits.
    for name, rows in sorted(shared.items()):
        if len(rows) > 1:
            wheres = [w for _, w in rows]
            for key, w in rows:
                if not w:
                    missing.append(f"{key}: \"{name}\" names {len(rows)} controls; give it a `where`, a few words on where it sits")
                elif wheres.count(w) > 1:
                    missing.append(f"{key}: another \"{name}\" has the same `where` \"{w}\"")
    return missing


if __name__ == "__main__":  # python -m rouh.hold_help: the coverage check
    import sys

    gaps = check(Path(__file__).resolve().parent.parent)
    for g in gaps:
        print("FAIL", g)
    print(f"{len(gaps)} without an entry, or not saying enough" if gaps
          else "Every control of the main page and every navigation row has an entry that says what is there.")
    sys.exit(1 if gaps else 0)
