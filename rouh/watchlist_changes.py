"""Every change to a title: added, edited, ticked, moved, looked up again, taken off and put back.

Each value given is checked in one place (`_apply`), and each call answers with the title as the page
draws it. Which lists a title is on is `watchlist_lists`; another person's own rating and notes are
`watchlist_people`.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from .watchlist_kinds import (EPISODES_MOST, KINDS, OWNER, SERIAL, STATUSES, TEXT_MOST, TITLE_MOST, Member,
                              Unreachable, _clean_seasons, _clean_seen, _get, _int, _mine, _norm, _owners, _rating,
                              clean_tags, episodes_total, next_episode)
from .watchlist_lists import _lists, _put_on, _set_entries, _targets
from .watchlist_lookup import details, search
from .watchlist_people import _mark
from .watchlist_pictures import _fetch_poster, _poster_dir
from .watchlist_views import view
from .watchlist_where import _where_quietly


# --- writing -------------------------------------------------------------------------------------


_TEXT_FIELDS = {"title": TITLE_MOST, "overview": TEXT_MOST, "cast": 400, "where": 120, "where_url": 600,
                "notes": TEXT_MOST, "recommended_by": 200}


def _apply(item, fields: dict) -> None:
    """Put the fields given onto a title, each checked; the rest are left as they are."""
    for name, most in _TEXT_FIELDS.items():
        if name in fields and fields[name] is not None:
            value = re.sub(r"[ \t]+", " ", str(fields[name])).strip()[:most]
            if name == "title" and not value:
                raise ValueError("A title needs a name.")
            if name == "where_url" and value and not value.startswith(("http://", "https://")):
                value = ""
            setattr(item, name, value)
    if "kind" in fields and fields["kind"]:
        if fields["kind"] not in KINDS:
            raise ValueError(f"A title is one of: {', '.join(KINDS)}.")
        item.kind = fields["kind"]
    for name in ("year", "end_year"):
        if name in fields:
            setattr(item, name, _int(fields[name], 1880, 2200))
    if "runtime" in fields:
        item.runtime = _int(fields["runtime"], 1, 1000)
    if "rating" in fields:
        try:
            r = float(fields["rating"]) if fields["rating"] not in (None, "") else None
        except (TypeError, ValueError):
            r = None
        item.rating = r if r is None or 0 <= r <= 10 else None
    if "rating_from" in fields and fields["rating_from"] is not None:
        item.rating_from = str(fields["rating_from"])[:40]
    if "genres" in fields and fields["genres"] is not None:
        g = fields["genres"]
        if isinstance(g, str):
            g = [x for x in re.split(r"\s*,\s*", g) if x]
        item.genres = [str(x).strip()[:40] for x in g if str(x).strip()][:8]
    if "seasons" in fields and fields["seasons"] is not None:
        item.seasons = _clean_seasons(fields["seasons"])
        item.seen = _clean_seen(item.seen, item.seasons)
    if "my_rating" in fields:
        item.my_rating = _rating(fields["my_rating"])
    if "tags" in fields and fields["tags"] is not None:
        item.tags = clean_tags(fields["tags"])
    if "imdb_id" in fields and fields["imdb_id"] is not None:
        v = str(fields["imdb_id"]).strip()
        item.imdb_id = v if re.fullmatch(r"tt\d{5,12}", v) else ""
    if "tvmaze_id" in fields:
        item.tvmaze_id = _int(fields["tvmaze_id"], 1)
    if "wiki_url" in fields and fields["wiki_url"] is not None:
        v = str(fields["wiki_url"]).strip()
        item.wiki_url = v if v.startswith("https://") else ""
    if "seen" in fields and isinstance(fields["seen"], dict):
        item.seen = _clean_seen(fields["seen"], item.seasons or [])
    if "status" in fields and fields["status"]:
        _set_status(item, fields["status"])
    if "up_next" in fields and fields["up_next"] is not None:
        _set_status(item, "to_watch" if _yes(fields["up_next"]) else "off")
    if "watched" in fields and fields["watched"] is not None:
        _set_watched(item, _yes(fields["watched"]))


def _yes(value) -> bool:
    return bool(value) and str(value).strip().lower() not in ("false", "0", "no", "off")


def _set_status(item, status: str) -> None:
    """Where it is in Up next. "watched", as asked before step 202-06 (the voice tool, an old page), turns
    the Watched switch on and leaves Up next as it is."""
    if status == "watched":
        _set_watched(item, True)
        return
    if status not in STATUSES:
        raise ValueError("A title is to watch, watching, or off Up next; watched is a switch of its own.")
    if status == item.status:
        return
    item.status = status
    if status == "watching" and not item.started_at:
        item.started_at = time.time()


def _set_watched(item, on: bool) -> None:
    """The Watched switch: on or off, and nothing else. A show switched on has every episode ticked, as
    seeing it all is what watched means; switched off, its ticks stay as they were."""
    if on and item.kind in SERIAL and item.seasons and next_episode(item) is not None:
        item.seen = {str(s["n"]): s["episodes"] for s in item.seasons if s.get("episodes")}
        if item.status == "watching":
            item.status = "to_watch"
    item.watched = bool(on)


def again(who, number) -> dict:
    """Watch again: first in Up next, its episodes unticked. Watched stays on: they have seen it."""
    item = _get(who, number)
    item.status = "to_watch"
    item.seen = {}
    item.started_at = None
    item.rank = _first_rank(who)
    item.updated_at = time.time()
    item.save()
    return view(item)


def _next_number(who) -> int:
    from django.db.models import Max

    return int(_owners(who).aggregate(top=Max("number"))["top"] or 0) + 1


def _first_rank(who) -> float:
    from django.db.models import Min

    low = _mine(who).aggregate(low=Min("rank"))["low"]
    return (low if low is not None else 1.0) - 1.0


def _last_rank(who) -> float:
    from django.db.models import Max

    top = _mine(who).aggregate(top=Max("rank"))["top"]
    return (top if top is not None else 0.0) + 1.0


def add(who, title: str = "", *, pick: dict | None = None, via: str = "page", status: str = "to_watch",
        lookup: bool = True, **fields) -> tuple[dict, str]:
    """Add one title: by a match of `search` (`pick`), looked up, or by its name alone.

    With a name and `lookup`, the best match of `search` is taken when its name is the name asked
    for. Returns the title's view and a line saying what could not be looked up, or "".
    """
    from django.db import IntegrityError, transaction

    from .models import WatchItem

    title = str(title or (pick or {}).get("title") or "").strip()
    if not title:
        raise ValueError("A title needs a name.")
    my, ids = _targets(who, fields.pop("list", None), fields.pop("lists", None))
    said = ""
    found: dict = {}
    if pick is None and lookup:
        try:
            matches = search(title, most=8)
            want = _norm(title)
            year = _int(fields.get("year"))
            same = [m for m in matches if _norm(m["title"]) == want and (not year or m.get("year") == year)]
            kind = fields.get("kind")
            if kind:
                same = [m for m in same if (m["kind"] in SERIAL) == (kind in SERIAL)] or same
            pick = same[0] if same else None
            if pick is None:
                said = "No exact match was found, so it was added by its name alone."
        except Unreachable as exc:
            said = f"The details could not be looked up ({exc}), so it was added by its name alone."
    if pick is not None:
        try:
            found = details(pick)
        except Unreachable as exc:
            found = {k: pick[k] for k in ("title", "year", "kind", "cast", "imdb_id") if pick.get(k)}
            found["poster_from"] = pick.get("poster") or ""
            said = f"Only some details could be looked up ({exc})."
    now = time.time()
    with transaction.atomic():
        for _ in range(5):
            item = WatchItem(org_id=str(who.org_id), user_id=str(who.user_id), number=_next_number(who),
                             title=title[:TITLE_MOST], added_via=str(via or "page")[:20], added_at=now,
                             updated_at=now, rank=_last_rank(who), on_my_list=my,
                             added_by=who.email if isinstance(who, Member) else "")
            _apply(item, {**{k: v for k, v in found.items() if k not in ("poster_from",)},
                          **{k: v for k, v in fields.items() if v not in (None, "")}})
            if pick is not None and found:
                item.looked_up_at = now
                item.title = str(fields.get("title") or found.get("title") or title)[:TITLE_MOST]
            item.poster_from = str(found.get("poster_from") or "")[:600]
            _set_status(item, status or "to_watch")
            if status == "watched":
                # Added as seen already: watched, and not on Up next unless they say so.
                item.status = "off"
            try:
                with transaction.atomic():
                    item.save()
                    _put_on(who, item, ids)
                break
            except IntegrityError:
                continue
        else:
            raise ValueError("The title could not be numbered; try again.")
    if item.poster_from:
        name = _fetch_poster(who, item.poster_from)
        if name:
            item.poster = name
            item.save(update_fields=["poster"])
    if item.looked_up_at:
        _where_quietly(who, item)
    return view(item), said


def change(who, number, **fields) -> dict:
    """Change one title. A person's own (their rating, notes, whether they had seen it before) goes
    to their own mark on a shared list; the owner's rating and notes stay on the title as before."""
    item = _get(who, number)
    if "list" in fields or "lists" in fields:
        if isinstance(who, Member):
            raise ValueError("Only whoever made the list can put a title on other lists.")
        my, ids = _targets(who, fields.pop("list", None), fields.pop("lists", None), moving=True)
        item.on_my_list = my
        _set_entries(who, item, ids)
    own = {k: fields.pop(k) for k in ("my_rating", "notes", "seen_before") if k in fields}
    if isinstance(who, Member):
        if own:
            _mark(item, who.email, own)
    else:
        if "seen_before" in own:
            _mark(item, OWNER, {"seen_before": own.pop("seen_before")})
        fields.update(own)
    _apply(item, fields)
    item.updated_at = time.time()
    item.save()
    return view(item)


def tick(who, number, season, episode) -> tuple[dict, bool]:
    """Seen up to this episode of this season (0 for none of it): the seasons before it are seen whole.

    Starts a show (on Up next, watching), and turns Watched on once its last episode is seen. Returns the
    title and whether this turned Watched on."""
    item = _get(who, number)
    if item.kind not in SERIAL or not item.seasons:
        raise ValueError("Only a show with seasons has episodes to tick.")
    season = _int(season, 0, 999)
    episode = _int(episode, 0, EPISODES_MOST)
    by_n = {s["n"]: s for s in item.seasons}
    if season not in by_n or episode is None:
        raise ValueError("There is no such episode.")
    top = by_n[season].get("episodes") or EPISODES_MOST
    episode = min(episode, top)
    seen = {}
    for s in item.seasons:
        if s["n"] < season:
            seen[str(s["n"])] = s.get("episodes") or 0
        elif s["n"] == season and episode:
            seen[str(s["n"])] = episode
        elif s["n"] > season:
            had = int((item.seen or {}).get(str(s["n"]), 0) or 0)
            if had and episode >= top:
                seen[str(s["n"])] = had
    item.seen = {k: v for k, v in seen.items() if v}
    finished = False
    if next_episode(item) is None and episodes_total(item):
        # Every episode seen: Watched turns on. Up next is left to them (step 202-06).
        finished = not item.watched
        item.watched = True
        if item.status == "watching":
            item.status = "to_watch"
    elif item.seen and item.status != "watching":
        _set_status(item, "watching")
    elif not item.seen and item.status == "watching":
        _set_status(item, "to_watch")
    item.updated_at = time.time()
    item.save()
    return view(item), finished


def step(who, number) -> tuple[dict, bool]:
    """One episode more: the next one not seen."""
    item = _get(who, number)
    nxt = next_episode(item)
    if nxt is None:
        raise ValueError("Every episode is already seen." if episodes_total(item) else
                         "This title has no episodes to tick.")
    return tick(who, number, nxt["season"], nxt["episode"])


def to_front(who, number) -> dict:
    """Watch next: the title goes to the top of Up next."""
    item = _get(who, number)
    item.rank = _first_rank(who)
    item.updated_at = time.time()
    item.save(update_fields=["rank", "updated_at"])
    return view(item)


def move(who, number, before) -> dict:
    """Put a title just before another in Up next (`before` None: last)."""
    item = _get(who, number)
    if before in (None, "", 0):
        item.rank = _last_rank(who)
    else:
        ahead = _get(who, before)
        prev = (_mine(who).filter(rank__lt=ahead.rank).exclude(number=item.number)
                .order_by("-rank").values_list("rank", flat=True).first())
        item.rank = (ahead.rank - 1.0) if prev is None else (prev + ahead.rank) / 2.0
    item.updated_at = time.time()
    item.save(update_fields=["rank", "updated_at"])
    return view(item)


def refresh(who, number, pick: dict | None = None) -> tuple[dict, str]:
    """Look a title's details up again, by its IMDb number or a new match; the person's own are kept."""
    item = _get(who, number)
    if pick is None:
        if item.imdb_id or item.tvmaze_id:
            pick = {"imdb_id": item.imdb_id, "tvmaze_id": item.tvmaze_id, "kind": item.kind,
                    "title": item.title, "year": item.year}
        else:
            matches = search(item.title + (f" {item.year}" if item.year else ""), most=5) or search(item.title)
            want = _norm(item.title)
            pick = next((m for m in matches if _norm(m["title"]) == want), None)
            if pick is None:
                return view(item), "No match was found for it."
    found = details(pick)
    # A film's poster comes from its IMDb match, not from the sources asked again here: keep the one it was added with.
    poster_from = found.pop("poster_from", "") or item.poster_from or ""
    keep = {"status", "seen", "my_rating", "notes", "recommended_by", "where", "where_url", "rank", "tags", "watched"}
    if item.where:
        found.pop("where", None)
        found.pop("where_url", None)
    found.pop("title", None)
    _apply(item, {k: v for k, v in found.items() if k not in keep})
    item.looked_up_at = item.updated_at = time.time()
    if poster_from and poster_from != item.poster_from or (poster_from and not item.poster):
        name = _fetch_poster(who, poster_from)
        if name:
            item.poster, item.poster_from = name, poster_from
    item.save()
    _where_quietly(who, item)
    return view(item), ""


def delete(who, number) -> dict:
    """Take a title off the list; what it was is given back, so it can be put back (`restore`).
    On a shared list, the person it is shared with takes off only what they added."""
    from .models import WatchEntry

    item = _get(who, number)
    if isinstance(who, Member):
        entry = WatchEntry.objects.filter(item=item, wlist_id=who.list_id).first()
        if entry is None or entry.added_by != who.email:
            raise ValueError("Only the person who added it, or whoever made the list, can take it off.")
        if item.on_my_list or item.entries.exclude(wlist_id=who.list_id).exists():
            # On other lists of the owner's too (step 202-08): it comes off this list only.
            was = {"number": item.number, "title": item.title, "_entry_only": True, "added_at": entry.added_at}
            entry.delete()
            return was
    was = view(item)
    was["_poster_file"] = item.poster
    was["_poster_from"] = item.poster_from
    was["_tvmaze_id"] = item.tvmaze_id
    was["_wiki_url"] = item.wiki_url
    was["_looked_up_at"] = item.looked_up_at
    was["_watches"] = list(item.watches or [])
    was["_offers"] = item.offers or {}
    was["_watched_at"] = item.watched_at
    was.pop("_entries", None)
    item.delete()
    return was


def restore(who, was: dict) -> dict:
    """Put back a title that was just taken off, as it was, with its number when that is still free."""
    from .models import WatchItem

    if not isinstance(was, dict) or not str(was.get("title") or "").strip():
        raise ValueError("Nothing to put back.")
    if was.get("_entry_only") and isinstance(who, Member):
        from .models import WatchEntry

        item = _owners(who).filter(number=_int(was.get("number"), 1) or 0).first()
        if item is None:
            raise ValueError("It cannot be put back: it is not on the watch list any more.")
        WatchEntry.objects.get_or_create(item=item, wlist_id=who.list_id,
                                         defaults={"added_by": who.email, "added_at": float(was.get("added_at") or time.time())})
        return view(item)
    number = _int(was.get("number"), 1)
    if number is None or _owners(who).filter(number=number).exists():
        number = _next_number(who)
    now = time.time()
    item = WatchItem(org_id=str(who.org_id), user_id=str(who.user_id), number=number, title="x",
                     added_at=float(was.get("added_at") or now), updated_at=now,
                     rank=float(was.get("rank") or _last_rank(who)), added_via=str(was.get("added_via") or "page")[:20])
    _apply(item, {k: was.get(k) for k in ("title", "kind", "year", "end_year", "runtime", "rating", "rating_from",
                                          "genres", "seasons", "overview", "cast", "where", "where_url",
                                          "my_rating", "notes", "recommended_by", "imdb_id")})
    item.tvmaze_id = _int(was.get("_tvmaze_id"), 1)
    item.wiki_url = str(was.get("_wiki_url") or "")[:600]
    item.seen = _clean_seen(was.get("seen") or {}, item.seasons)
    item.status = was.get("status") if was.get("status") in STATUSES else "to_watch"
    item.watched = bool(was.get("watched"))
    item.started_at, item.watched_at = was.get("started_at"), was.get("_watched_at")
    item.looked_up_at = was.get("_looked_up_at")
    item.watches = [float(w) for w in (was.get("_watches") or []) if isinstance(w, (int, float))]
    item.offers = was.get("_offers") if isinstance(was.get("_offers"), dict) else {}
    item.tags = clean_tags(was.get("tags") or [])
    name = Path(str(was.get("_poster_file") or "")).name
    if name and (_poster_dir(who) / name).is_file():
        item.poster = name
    item.poster_from = str(was.get("_poster_from") or "")[:600]
    if isinstance(who, Member):
        item.on_my_list, item.added_by = False, who.email
        ids = [who.list_id]
    else:
        have = set(_lists(who).values_list("id", flat=True))
        ids = [i for i in (_int(x, 1) for x in (was.get("lists") or ([was.get("list")] if was.get("list") else [])))
               if i and i in have]
        item.on_my_list = bool(was.get("my_list", not ids))
        item.added_by = str(was.get("added_by") or "")[:200] if ids else ""
    item.save()
    _put_on(who, item, ids, by=item.added_by)
    return view(item)
