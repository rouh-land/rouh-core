"""What a title on the watch list is, and whose: the words, the limits, the owner's rows and one title's own values.

The kinds and statuses with what the page calls each, how long each thing may be, the two refusals
(`NotFound`, `Unreachable`), the person a shared list is shared with (`Member`), the query every other
reads its titles from (`_mine`, held to one list for a `Member`), and what is worked out from one title
alone: its seasons and ticks made clean, its next episode, a rating, its tags, and a name as it is
compared (`_norm`).

`watchlist` is the way in; the other `watchlist_*` modules stand on this one.
"""
from __future__ import annotations

import re
import unicodedata

#: The kinds of title, and what the page calls each.
KINDS = {"film": "Film", "show": "Show", "miniseries": "Mini-series", "documentary": "Documentary"}
#: Kinds that have seasons and episodes.
SERIAL = {"show", "miniseries", "documentary"}
#: Where a title is in Up next, and what the page calls each (step 202-06: watched is a switch of its own,
#: `WatchItem.watched`, so "off" is simply not on Up next).
STATUSES = {"to_watch": "To watch", "watching": "Watching", "off": "Not on Up next"}
#: The statuses that are on Up next.
UP_NEXT = ("to_watch", "watching")

TITLE_MOST = 300
TEXT_MOST = 4000
SEASONS_MOST = 60
EPISODES_MOST = 400
RATING_MOST = 10
TAGS_MOST = 12
TAG_MOST = 30


class NotFound(LookupError):
    pass


class Unreachable(RuntimeError):
    """A lookup could not be made: the service did not answer, or not usefully."""


# --- whose ---------------------------------------------------------------------------------------


class Member:
    """A person a shared list is shared with, reading or changing that one list (step 202-03).

    Every query runs as the list's owner (their organisation and account), held to the one list
    (`list_id`), so nothing else of the owner's is ever reached. `email` is who they are, `name` what
    the owner calls them, `can_change` whether the share lets them change the list."""

    def __init__(self, org_id, user_id, list_id, email, name="", can_change=True, token=""):
        self.org_id, self.user_id, self.list_id = str(org_id), str(user_id), int(list_id)
        self.email, self.name, self.can_change, self.token = str(email or ""), str(name or ""), bool(can_change), token


#: Whose mark the owner's own is (`WatchMark.person`).
OWNER = "owner"


def _owners(who):
    """Every title of the owner's, on every list: for numbering, which is one count for them all."""
    from .models import WatchItem

    return WatchItem.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id))


def _mine(who):
    rows = _owners(who)
    if isinstance(who, Member):
        rows = rows.filter(entries__wlist_id=who.list_id)
    return rows


def _get(who, number):
    try:
        number = int(str(number).strip().lstrip("#"))
    except (TypeError, ValueError):
        raise NotFound("Which title? Give its number.") from None
    item = _mine(who).filter(number=number).first()
    if item is None:
        raise NotFound(f"There is no title {number} on the watch list.")
    return item


# --- what a title is -------------------------------------------------------------------------------


def _int(v, lo=None, hi=None):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    if lo is not None and n < lo:
        return None
    if hi is not None and n > hi:
        return None
    return n


def _clean_seasons(value) -> list[dict]:
    out = []
    for i, s in enumerate(value or []):
        if not isinstance(s, dict):
            continue
        n = _int(s.get("n"), 0, 999)
        n = n if n is not None else i + 1
        eps = _int(s.get("episodes"), 0, EPISODES_MOST) or 0
        out.append({"n": n, "name": str(s.get("name") or "")[:120], "episodes": eps,
                    "year": _int(s.get("year"), 1880, 2200)})
        if len(out) >= SEASONS_MOST:
            break
    out.sort(key=lambda s: s["n"])
    return out


def _clean_seen(value, seasons) -> dict:
    by_n = {str(s["n"]): s["episodes"] for s in seasons}
    out = {}
    for k, v in (value or {}).items():
        n = _int(v, 0, EPISODES_MOST)
        k = str(k)
        if n is None or k not in by_n:
            continue
        top = by_n[k] or EPISODES_MOST
        if n:
            out[k] = min(n, top)
    return out


def episodes_total(item) -> int:
    return sum(s.get("episodes") or 0 for s in (item.seasons or []))


def episodes_seen(item) -> int:
    seasons = {str(s["n"]): s.get("episodes") or 0 for s in (item.seasons or [])}
    return sum(min(int(v), seasons.get(k, 0) or int(v)) for k, v in (item.seen or {}).items())


def next_episode(item) -> dict | None:
    """The next episode not seen, as {"season", "episode", "name"}, or None when all are, or it has none."""
    if item.kind not in SERIAL:
        return None
    for s in item.seasons or []:
        eps = s.get("episodes") or 0
        had = int((item.seen or {}).get(str(s["n"]), 0) or 0)
        if eps and had < eps:
            return {"season": s["n"], "episode": had + 1, "name": s.get("name") or ""}
    return None


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode() or str(text or "")
    return re.sub(r"[^a-z0-9а-я]+", " ", text.lower()).strip()


def _rating(value) -> int | None:
    """A person's own rating, 1 to 10, or None to clear it; anything else is refused, never cleared."""
    if value in (None, "", 0, "0"):
        return None
    n = _int(value, 1, RATING_MOST)
    if n is None:
        raise ValueError(f"A rating is a whole number from 1 to {RATING_MOST}.")
    return n


def clean_tags(value) -> list[str]:
    """Free tags, as typed, without repeats whatever their case: "cosy, With the kids" or a list."""
    if isinstance(value, str):
        value = re.split(r"\s*[,;\n]\s*", value)
    out: list[str] = []
    seen = set()
    for t in value or []:
        t = " ".join(str(t or "").lstrip("#").split())[:TAG_MOST]
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
        if len(out) >= TAGS_MOST:
            break
    return out
