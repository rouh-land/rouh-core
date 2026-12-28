"""The heartbeat's settings and its hours: every setting with its default, a change to them
checked, its duties, and the times of day it works and is quiet.

Nothing here reads or writes the database: a heartbeat's own settings are the `config` of its
row (`HeartbeatState`), handed in. The heartbeat itself is `rouh/heartbeat.py`, where every
name used from outside is still found.
"""
from __future__ import annotations

import copy
import re
import time
from datetime import timedelta
from decimal import Decimal

DEFAULT_INTERVAL = 30
#: A new install's daily cap on what its beats cost per use (18 November 2026; $3 before). A beat
#: is a job on the person's Claude Code or Codex subscription and costs nothing per use there;
#: the cap guards a Rouh whose agents run on an API key.
DEFAULT_CAP = Decimal("1.00")
#: Why a beat may message the owner, and the words for each: the boxes on its page.
TELL_WHY = {"needs_yes": "needs your yes", "needs_human": "needs something only you can do",
            "earned": "money came in", "broken": "something broke",
            "summary": "the daily summary"}

#: The duty that has it work on the quests (`rouh/quests.py`). Its id is still "work".
WORK_DUTY = "work"
#: Its general duties, each on until the owner turns it off: (id, what it is).
DUTIES = (
    # Kept in the person's settings as it is written here (`default_config`), so the mark
    # is filled in where the duty is said (`note_for_duties`) and on the page.
    ("waiting", "Anything on the machine waiting on ‹owner› that ‹he› has not seen: jobs or "
                "one-program runs waiting on a question, and LIVE BROWSER NEEDED hand-offs. "
                "Tell ‹him› once and never nag."),
    ("unreported", "Finished jobs and runs nobody reported: check what they actually changed "
                   "and note it."),
    ("mail", "Mail in Rouh's own inbox that has not been handled."),
    ("calendar", "Calendar events in the next few hours that need something prepared."),
    ("goals", "Goal steps that are Rouh's to do (the goals and goal_step system)."),
    (WORK_DUTY, "The quests: on each beat, check which ones have something due and work "
                "on them."),
)
DUTIES_MOST = 20
DUTY_MOST = 600
EXTRA_MOST = 4000

_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def default_config() -> dict:
    return {
        # The timer beats inside working hours; in quiet hours nothing beats at all.
        "hours": {"work_from": "08:00", "work_to": "22:00",
                  "quiet_on": True, "quiet_from": "00:00", "quiet_to": "07:00"},
        "wakes": {"timer": True, "runs": True, "mail": True},
        "flood": {"gap_seconds": 30, "most": 5, "window_minutes": 10},
        "skip": {"busy": True, "nothing_new": True, "nothing_new_hours": 4, "nothing_on": True},
        "messages": {"per_hour": 1, "per_day": 6, "quiet_on": True, "quiet_from": "22:00",
                     "quiet_to": "08:00", "summary_at": "20:00",
                     "worth": {"needs_yes": True, "needs_human": True, "earned": True,
                               "broken": True, "summary": False}},
        "duties": [{"id": d, "text": t, "on": True} for d, t in DUTIES],
        "extra": "",
    }


def config_of(row) -> dict:
    """Every setting of this heartbeat, its own over the defaults."""
    out = default_config()
    mine = row.config if row is not None and isinstance(row.config, dict) else {}
    for part in ("hours", "wakes", "flood", "skip", "messages"):
        if isinstance(mine.get(part), dict):
            out[part].update({k: v for k, v in mine[part].items() if k in out[part]})
    if isinstance(mine.get("messages", {}).get("worth"), dict):
        out["messages"]["worth"] = {**default_config()["messages"]["worth"],
                                    **{k: bool(v) for k, v in mine["messages"]["worth"].items()
                                       if k in TELL_WHY}}
    if isinstance(mine.get("duties"), list):
        out["duties"] = [d for d in mine["duties"] if isinstance(d, dict) and d.get("id")]
        if not any(d["id"] == WORK_DUTY for d in out["duties"]):
            out["duties"].append({"id": WORK_DUTY, "text": dict(DUTIES)[WORK_DUTY], "on": True})
    if isinstance(mine.get("extra"), str):
        out["extra"] = mine["extra"]
    return out


def _time_of(value, what: str) -> str:
    text = str(value or "").strip()
    if not _HHMM.match(text):
        raise ValueError(f"{what} is a time of day, such as 08:00.")
    return text


def _int_of(value, what: str, least: int, most: int) -> int:
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        raise ValueError(f"{what} is a whole number.") from None
    if not least <= n <= most:
        raise ValueError(f"{what} is between {least} and {most}.")
    return n


def config_patch(current: dict, patch: dict) -> dict:
    """The settings with this change made, every value checked; a ValueError says what is wrong."""
    out = copy.deepcopy(current)
    patch = patch if isinstance(patch, dict) else {}
    if isinstance(patch.get("hours"), dict):
        h = patch["hours"]
        for key in ("work_from", "work_to", "quiet_from", "quiet_to"):
            if key in h:
                out["hours"][key] = _time_of(h[key], key.replace("_", " "))
        if "quiet_on" in h:
            out["hours"]["quiet_on"] = bool(h["quiet_on"])
    if isinstance(patch.get("wakes"), dict):
        for key in ("timer", "runs", "mail"):
            if key in patch["wakes"]:
                out["wakes"][key] = bool(patch["wakes"][key])
    if isinstance(patch.get("flood"), dict):
        f = patch["flood"]
        if "gap_seconds" in f:
            out["flood"]["gap_seconds"] = _int_of(f["gap_seconds"], "The gap between wakes", 0, 3600)
        if "most" in f:
            out["flood"]["most"] = _int_of(f["most"], "The most wakes", 1, 100)
        if "window_minutes" in f:
            out["flood"]["window_minutes"] = _int_of(f["window_minutes"], "The window", 1, 24 * 60)
    if isinstance(patch.get("skip"), dict):
        s = patch["skip"]
        for key in ("busy", "nothing_new", "nothing_on"):
            if key in s:
                out["skip"][key] = bool(s[key])
        if "nothing_new_hours" in s:
            out["skip"]["nothing_new_hours"] = _int_of(s["nothing_new_hours"],
                                                       "Hours with nothing new", 1, 72)
    if isinstance(patch.get("messages"), dict):
        m = patch["messages"]
        if "per_hour" in m:
            out["messages"]["per_hour"] = _int_of(m["per_hour"], "Messages an hour", 0, 20)
        if "per_day" in m:
            out["messages"]["per_day"] = _int_of(m["per_day"], "Messages a day", 0, 100)
        if "quiet_on" in m:
            out["messages"]["quiet_on"] = bool(m["quiet_on"])
        for key in ("quiet_from", "quiet_to", "summary_at"):
            if key in m:
                out["messages"][key] = _time_of(m[key], key.replace("_", " "))
        if isinstance(m.get("worth"), dict):
            for key, value in m["worth"].items():
                if key in TELL_WHY:
                    out["messages"]["worth"][key] = bool(value)
    if isinstance(patch.get("duties"), list):
        duties, seen = [], set()
        for d in patch["duties"][:DUTIES_MOST + 1]:
            if not isinstance(d, dict):
                continue
            text = " ".join(str(d.get("text") or "").split())[:DUTY_MOST]
            ident = re.sub(r"[^a-z0-9_-]", "", str(d.get("id") or "").lower())[:40]
            if not ident:
                ident = f"d{int(time.time() * 1000) % 10_000_000}{len(duties)}"
            if ident in seen:
                continue
            if not text and ident != WORK_DUTY:
                continue
            seen.add(ident)
            duties.append({"id": ident, "text": text or dict(DUTIES)[WORK_DUTY],
                           "on": bool(d.get("on", True))})
        if len(duties) > DUTIES_MOST:
            raise ValueError(f"At most {DUTIES_MOST} duties.")
        if WORK_DUTY not in seen:
            duties.append({"id": WORK_DUTY, "text": dict(DUTIES)[WORK_DUTY], "on": False})
        out["duties"] = duties
    if "extra" in patch:
        out["extra"] = str(patch.get("extra") or "").strip()[:EXTRA_MOST]
    return out


def duty_on(cfg: dict, ident: str) -> bool:
    return any(d["id"] == ident and d.get("on") for d in cfg.get("duties") or [])


def duty_label(cfg: dict, ident: str) -> str:
    for d in cfg.get("duties") or []:
        if d["id"] == ident:
            return d.get("text") or ident
    return {"payments": "Payments"}.get(ident, ident)


# --- hours, on the owner's clock -----------------------------------------------------------


def _mins(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def within(local, start: str, end: str) -> bool:
    """Whether this moment is inside the hours from start to end; the same two is all day."""
    s, e, m = _mins(start), _mins(end), local.hour * 60 + local.minute
    if s == e:
        return True
    return s <= m < e if s < e else (m >= s or m < e)


def until(local, at: str) -> float:
    """Seconds from this moment to the next time the clock says `at`."""
    target = local.replace(hour=_mins(at) // 60, minute=_mins(at) % 60, second=0, microsecond=0)
    if target <= local:
        target += timedelta(days=1)
    return (target - local).total_seconds()
