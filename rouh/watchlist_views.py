"""A title as the page draws it (`view`), with the links out of it and where to watch it.

Read from what is kept on the title: nothing here asks another service. What JustWatch says is fetched
and kept by `watchlist_where`.
"""
from __future__ import annotations

import urllib.parse
from pathlib import Path

from .watchlist_kinds import KINDS, SERIAL, STATUSES, UP_NEXT, episodes_seen, episodes_total, next_episode
from .watchlist_pictures import logo_path

#: The countries Where to watch shows, in order, and what the page calls each (step 202-06: "where to
#: watch", and "an adjacent section on the side maybe for where to watch in Bulgarian").
WHERE = (("US", "In the US"), ("BG", "In Bulgaria"))


def links(item) -> dict:
    """Where to look further: where it streams in Bulgaria, its trailer, its IMDb page."""
    q = item.title + (f" {item.year}" if item.year else "")
    return {
        "where_find": "https://www.justwatch.com/bg/search?q=" + urllib.parse.quote(item.title),
        "trailer": "https://www.youtube.com/results?search_query=" + urllib.parse.quote(q + " trailer"),
        "imdb": f"https://www.imdb.com/title/{item.imdb_id}/" if item.imdb_id else "",
        "wiki": item.wiki_url or "",
    }


def _entries_of(item) -> dict:
    """{list id: who put it there} for the title's lists other than My list (step 202-08)."""
    if item.pk is None:
        return {}
    return {int(e.wlist_id): e.added_by or "" for e in item.entries.all()}


def view(item) -> dict:
    """A title as the page draws it."""
    nxt = next_episode(item)
    entries = _entries_of(item)
    ids = sorted(entries)
    years = ""
    if item.year:
        years = str(item.year)
        if item.kind in SERIAL and item.end_year and item.end_year != item.year:
            years = f"{item.year}-{item.end_year}"
    return {
        "number": item.number, "title": item.title, "kind": item.kind, "kind_said": KINDS.get(item.kind, item.kind),
        "year": item.year, "end_year": item.end_year, "years": years,
        "seasons": item.seasons or [], "runtime": item.runtime, "genres": item.genres or [],
        "rating": item.rating, "rating_from": item.rating_from, "overview": item.overview, "cast": item.cast,
        "where": item.where, "where_url": item.where_url,
        "poster": (f"/api/watch/{item.number}/poster?v={Path(item.poster).stem[:12]}" if item.poster else ""),
        "imdb_id": item.imdb_id, "status": item.status, "status_said": STATUSES.get(item.status, item.status),
        "up_next": item.status in UP_NEXT, "watched": bool(item.watched),
        "seen": item.seen or {}, "episodes": episodes_total(item), "episodes_seen": episodes_seen(item),
        "next": nxt, "my_rating": item.my_rating, "notes": item.notes, "recommended_by": item.recommended_by,
        "rank": item.rank, "added_via": item.added_via, "added_at": item.added_at, "updated_at": item.updated_at,
        "started_at": item.started_at, "watched_at": item.watched_at, "looked_up": bool(item.looked_up_at),
        "links": links(item), "added_by": item.added_by or "",
        # Step 202-08: on any number of lists. `my_list` is My list's tick, `lists` the others; `list` is the
        # first of them (0 when none), for what reads one list only.
        "my_list": bool(item.on_my_list), "lists": ids, "list": ids[0] if ids else 0, "_entries": entries,
        "tags": list(item.tags or []), "where_to_watch": where_view(item),
        "where_at": float((item.offers or {}).get("at") or 0),
    }


def where_view(item) -> list[dict]:
    """Where to watch, as the page draws it: each country with its offers and JustWatch's page for it."""
    kept = (item.offers or {}).get("countries") or {}
    out = []
    for country, said in WHERE:
        c = kept.get(country)
        if c is None:
            continue
        offers = []
        for o in c.get("offers") or []:
            o = {k: v for k, v in o.items() if k != "icon"}
            o["logo_src"] = f"/api/watch/logo/{o['logo']}" if o.get("logo") and logo_path(o["logo"]) is not None else ""
            o.pop("logo", None)
            offers.append(o)
        path = str(c.get("path") or "")
        out.append({"country": country, "said": said, "offers": offers,
                    "link": ("https://www.justwatch.com" + urllib.parse.quote(path, safe="/")) if path.startswith("/") else
                            f"https://www.justwatch.com/{country.lower()}/search?q=" + urllib.parse.quote(item.title)})
    return out
