"""Time in a question: the window it names, and the moment it asks the memory as of (task 217, step 217-02).

Mem0's Platform reads time phrases in a question and can answer as of a date; Synapse kept event times on every
item and every older version of an item, but no question read them. This module is the reading, by code alone,
in English and Bulgarian, with no model call:

- `window(text)`: the stretch of time a question names ("yesterday", "last week", "in October", "on 29
  November", "between 3 and 5 November", "вчера", "миналата седмица", "през октомври"), as `since` and
  `before`, so the search can lift the items of that stretch (`search.hybrid`, `window`) without leaving the
  others out: a file's date is when it was last saved, not when its facts happened.
- `as_of(text)`: the moment a question asks about the past at ("as of 27 November", "before the fix on 28
  November", "back in October", "към 1 ноември"), so the pack shows each item as it was then
  (`recall.as_of_pack`): an item changed since is shown from the version kept then, a claim replaced only later
  is not marked replaced, and an item made after it is left out.
- `asks_history(text)`: whether a question asks what used to be, so replaced facts are not left out of it.

Dates are read on the person's own clock (`rouh/clock.py`) when one is set, else UTC; a day is the whole day.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4, "may": 5,
    "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
    "януари": 1, "февруари": 2, "март": 3, "април": 4, "май": 5, "юни": 6, "юли": 7, "август": 8,
    "септември": 9, "октомври": 10, "ноември": 11, "декември": 12,
}
_MONTH = "(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"
_DAY = r"(\d{1,2})(?:st|nd|rd|th|-?ти|-?ви|-?ри)?"
_YEAR = r"(?:,?\s+(\d{4}))?"
#: "29 November", "November 29", "29.11", "2026-11-29".
DATE = re.compile(rf"\b(?:{_DAY}\s+{_MONTH}{_YEAR}|{_MONTH}\s+{_DAY}{_YEAR}|(\d{{4}})-(\d{{1,2}})-(\d{{1,2}})"
                  rf"|(\d{{1,2}})\.(\d{{1,2}})(?:\.(\d{{4}}))?)\b", re.I)
AS_OF = re.compile(r"\b(as of|as at|as it stood on|back (?:on|in)|at the time of|before|until|към|до|преди)\s+", re.I)
HISTORY = re.compile(r"\b(used to|previously|originally|at first|before (?:it|the|we|they|round|that|then)|what was .{0,40} then|"
                     r"history|changed? from|old (?:value|plan|price|date)|earlier version|преди това|първоначално|"
                     r"по-рано|старата?)\b", re.I)


def _now(now: datetime | None) -> datetime:
    if now is not None:
        return now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    try:
        from .. import clock

        return clock.now()
    except Exception:  # noqa: BLE001 - no person's clock in a script: UTC
        return datetime.now(timezone.utc)


def _midnight(d: datetime) -> datetime:
    return d.replace(hour=0, minute=0, second=0, microsecond=0)


def _date(m: re.Match, now: datetime) -> datetime | None:
    """One date the pattern found, at midnight, in the year it says, or else the latest such date not after now."""
    g = m.groups()
    try:
        if g[0] and g[1]:
            day, month, year = int(g[0]), MONTHS[g[1].lower().rstrip(".")], g[2]
        elif g[3] and g[4]:
            month, day, year = MONTHS[g[3].lower().rstrip(".")], int(g[4]), g[5]
        elif g[6]:
            return now.replace(year=int(g[6]), month=int(g[7]), day=int(g[8]), hour=0, minute=0, second=0, microsecond=0)
        elif g[9]:
            day, month, year = int(g[9]), int(g[10]), g[11]
        else:
            return None
        if year:
            return now.replace(year=int(year), month=month, day=day, hour=0, minute=0, second=0, microsecond=0)
        got = now.replace(month=month, day=day, hour=0, minute=0, second=0, microsecond=0)
        return got if got <= now + timedelta(days=1) else got.replace(year=now.year - 1)
    except (ValueError, KeyError):
        return None


def _month_window(month: int, now: datetime, year: int | None = None) -> tuple[datetime, datetime]:
    y = year or (now.year if month <= now.month else now.year - 1)
    start = now.replace(year=y, month=month, day=1, hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(year=y + 1, month=1) if month == 12 else start.replace(month=month + 1)
    return start, end


def window(text: str, now: datetime | None = None) -> dict | None:
    """The stretch of time `text` names, `{"since", "before", "said"}`, or None. `said` is the phrase."""
    t = " ".join(str(text or "").lower().split())
    if not t:
        return None
    now = _now(now)
    today = _midnight(now)
    week_start = today - timedelta(days=today.weekday())
    simple = [
        (r"\b(today|днес)\b", today, today + timedelta(days=1)),
        (r"\b(yesterday|вчера)\b", today - timedelta(days=1), today),
        (r"\b(this week|тази седмица)\b", week_start, today + timedelta(days=1)),
        (r"\b(last week|the week before|миналата седмица)\b", week_start - timedelta(days=7), week_start),
        (r"\b(this month|този месец)\b", today.replace(day=1), today + timedelta(days=1)),
    ]
    for pat, a, b in simple:
        m = re.search(pat, t)
        if m:
            return {"since": a, "before": b, "said": m.group(0)}
    m = re.search(r"\b(last month|миналия месец)\b", t)
    if m:
        first = today.replace(day=1)
        prev = (first - timedelta(days=1)).replace(day=1)
        return {"since": prev, "before": first, "said": m.group(0)}
    m = re.search(r"\b(?:in the )?(?:last|past|последните)\s+(\d{1,3})\s+(days?|weeks?|дни|седмици)\b", t)
    if m:
        n = int(m.group(1)) * (7 if m.group(2).startswith(("week", "седм")) else 1)
        return {"since": today - timedelta(days=n), "before": today + timedelta(days=1), "said": m.group(0)}
    m = re.search(r"\b(\d{1,3})\s+(days?|weeks?)\s+ago\b", t)
    if m:
        n = int(m.group(1)) * (7 if m.group(2).startswith("week") else 1)
        day = today - timedelta(days=n)
        return {"since": day - timedelta(days=1), "before": day + timedelta(days=2), "said": m.group(0)}
    m = re.search(rf"\b(?:between|from|от|между)\s+(\d{{1,2}})\s+(?:and|to|-|и|до)\s+(\d{{1,2}})\s+{_MONTH}", t)
    if m:
        month = MONTHS[m.group(3).lower().rstrip(".")]
        try:
            a = _month_window(month, now)[0].replace(day=int(m.group(1)))
            b = a.replace(day=int(m.group(2))) + timedelta(days=1)
            return {"since": a, "before": b, "said": m.group(0)}
        except ValueError:
            pass
    dates = [(d, mm) for mm in DATE.finditer(t) for d in [_date(mm, now)] if d is not None]
    if re.search(r"\b(between|from|от)\b", t) and len(dates) >= 2:
        a, b = sorted(d for d, _ in dates[:2])
        return {"since": a, "before": b + timedelta(days=1), "said": f"{dates[0][1].group(0)} to {dates[1][1].group(0)}"}
    if dates:
        d, mm = dates[0]
        before_word = re.search(r"\b(before|until|преди|до)\s+(?:the\s+\w+\s+on\s+)?" + re.escape(mm.group(0)), t)
        since_word = re.search(r"\b(since|after|след|от)\s+" + re.escape(mm.group(0)), t)
        if before_word:
            return {"since": None, "before": d, "said": before_word.group(0)}
        if since_word:
            return {"since": d, "before": today + timedelta(days=1), "said": since_word.group(0)}
        return {"since": d, "before": d + timedelta(days=1), "said": mm.group(0)}
    m = re.search(rf"\b(early|late|mid|in|during|през|началото на|края на)\s+{_MONTH}(?:\s+(\d{{4}}))?\b", t)
    if m:
        month = MONTHS[m.group(2).lower().rstrip(".")]
        a, b = _month_window(month, now, int(m.group(3)) if m.group(3) else None)
        part = m.group(1)
        if part in ("early", "началото на"):
            b = a + timedelta(days=11)
        elif part in ("late", "края на"):
            a = b - timedelta(days=11)
        elif part == "mid":
            a, b = a + timedelta(days=9), a + timedelta(days=21)
        return {"since": a, "before": b, "said": m.group(0)}
    return None


def as_of(text: str, now: datetime | None = None) -> datetime | None:
    """The moment `text` asks the memory as it stood at, or None: "as of 27 November", "before the fix on 28
    November", "back in October" (its first day). The end of the day named, so that day's own changes count,
    except after "before", which is its start."""
    t = " ".join(str(text or "").lower().split())
    m = AS_OF.search(t)
    if not m:
        return None
    rest = t[m.end():]
    now = _now(now)
    word = m.group(1)
    d = DATE.search(rest[:80])
    if d:
        got = _date(d, now)
        if got is None:
            return None
        return got if word in ("before", "until", "преди", "до") else got + timedelta(days=1) - timedelta(seconds=1)
    mo = re.match(rf"(?:the\s+\w+\s+(?:on|in)\s+)?(?:early\s+|late\s+)?{_MONTH}", rest)
    if mo and word in ("back in", "as of", "as at", "before", "преди", "към"):
        a, b = _month_window(MONTHS[mo.group(1).lower().rstrip(".")], now)
        return a if word in ("before", "преди") else b - timedelta(seconds=1)
    return None


def asks_history(text: str, now: datetime | None = None) -> bool:
    """Whether the question asks what used to be: an as-of moment, or words like "used to" and "originally"."""
    return as_of(text, now) is not None or bool(HISTORY.search(str(text or "")))
