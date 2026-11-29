"""The watch list: the films and shows the person wants to watch, is watching and has watched.

The owner, 28 November 2026, of the list Rouh had kept for them as a task page the day before: "I
want the watch list to be a full feature in the navigation. with all the bells and whistles you
could have." So it is a screen of its own, at `/watch` (`watchlistpage.js`), one title at
`/watch/<number>`, and a tool of Rouh's, `watch_list`, so it is kept by voice as well:

- **A title is added by its name.** The page offers the matches as the person types, each with its
  poster, year, kind and cast, because one name is often several titles ("Ancient Apocalypse" is a
  2001, a 2021 and a 2022 series). Picking one looks its details up; a name with no match, or with
  the lookup out of reach, is added as it was typed, and its details are filled in by hand or looked
  up again later.
- **Details are looked up from public sources, with no account and no key**: the matches and the
  poster from IMDb's own search suggestions, a show's seasons, episodes, genres, runtime, rating and
  the service it was made for from TVmaze, and a film's length, genres and summary from Wikidata and
  Wikipedia. `ROUH_WATCH_LOOKUP` points all of them at one stand-in (`rouh/testing/fake_watch.py`).
  Nothing about the person is sent: only the words of a title, or its IMDb number.
- **The poster is kept here**, in the data directory, and served from Rouh's own address, so the
  page asks nothing of another site and a poster never breaks when its source moves.
- **Two switches** (step 202-06, the owner: "'watched' should not be opposed to 'to watch'. It can be
  watched and still want to watch it"): whether it is on Up next (`status`: to watch, watching, or
  off), and whether they have watched it (`watched`, on or off). Neither moves the other: a title can
  be watched and on Up next to see again. Ticking an episode starts a show and puts it on Up next;
  ticking its last episode turns Watched on. Each title keeps the person's own rating (1 to 10, step
  202-04), notes, free tags and who recommended it, and its place in Up next.
- **Rewatching** (step 202-04, "I rewatch stuff"): Watch again (`again`) puts a title first in Up next
  with its episodes unticked. Nothing counts how often, or when, it was watched any more (step 202-06:
  "this is not netflix where we know when it was watched"); the old dates stay in `watches`, unshown.
- **Where to watch** comes from JustWatch (`where_to_watch`, step 202-06: "I am not going to ever fill
  Where to watch myself"): each service that streams, rents or sells it, in the US and in Bulgaria,
  with its logo, kept here like the posters.
- **Tonight** is worked out in code, never by a model: the show they are in the middle of, with its
  next episode, first, then Up next in their order, each within the time they have (`tonight`).

Only the person's own titles, always asked for by their organisation and account together.
"""
from __future__ import annotations

import difflib
import html
import json
import logging
import os
import re
import secrets
import time
import unicodedata
import urllib.parse
from pathlib import Path

log = logging.getLogger("rouh.watchlist")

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
POSTER_MOST = 4_000_000
RATING_MOST = 10
TAGS_MOST = 12
TAG_MOST = 30

#: Where the lookups go. One stand-in takes all of them in a test world.
_BASE = os.environ.get("ROUH_WATCH_LOOKUP", "").rstrip("/")
IMDB = f"{_BASE}/imdb" if _BASE else "https://v3.sg.media-imdb.com"
TVMAZE = f"{_BASE}/tvmaze" if _BASE else "https://api.tvmaze.com"
WIKIDATA = f"{_BASE}/wikidata/sparql" if _BASE else "https://query.wikidata.org/sparql"
WIKIPEDIA = f"{_BASE}/wikipedia" if _BASE else "https://en.wikipedia.org"
JUSTWATCH = f"{_BASE}/justwatch/graphql" if _BASE else "https://apis.justwatch.com/graphql"
JUSTWATCH_IMAGES = f"{_BASE}/justwatch/images" if _BASE else "https://images.justwatch.com"
#: The countries Where to watch shows, in order, and what the page calls each (step 202-06: "where to
#: watch", and "an adjacent section on the side maybe for where to watch in Bulgarian").
WHERE = (("US", "In the US"), ("BG", "In Bulgaria"))
#: How long what JustWatch said is kept before a title's page asks again.
WHERE_FRESH = 24 * 3600
TIMEOUT = 8.0
AGENT = "Rouh watch list (https://github.com/rouh-land/rouh-core)"

#: IMDb's kinds, as the list's.
_IMDB_KINDS = {"movie": "film", "tvMovie": "film", "short": "film", "video": "film", "tvSpecial": "film",
               "tvSeries": "show", "tvMiniSeries": "miniseries"}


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


def _data_dir() -> Path:
    from .config import config

    return Path(config.data_dir)


def _poster_dir(who) -> Path:
    safe = lambda s: re.sub(r"[^A-Za-z0-9_-]", "_", str(s))[:80] or "_"  # noqa: E731
    return _data_dir() / "watchlist" / safe(who.org_id) / safe(who.user_id)


def poster_path(who, number) -> tuple[Path, str] | None:
    """The poster's file of one title, and its type, or None when it has none."""
    item = _get(who, number)
    if not item.poster:
        return None
    path = _poster_dir(who) / Path(item.poster).name
    if not path.is_file():
        return None
    kind = {"png": "image/png", "webp": "image/webp"}.get(path.suffix.lstrip(".").lower(), "image/jpeg")
    return path, kind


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


# --- reading -------------------------------------------------------------------------------------


def counts(who) -> dict:
    """How many are to watch, watching, off Up next; on Up next; watched; and all of them."""
    out = {k: 0 for k in STATUSES}
    out["watched"] = 0
    for status, watched in _mine(who).values_list("status", "watched"):
        out[status] = out.get(status, 0) + 1
        out["watched"] += 1 if watched else 0
    out["up_next"] = out["to_watch"] + out["watching"]
    out["all"] = sum(out[k] for k in STATUSES)
    return out


def listing(who) -> dict:
    """Every title of theirs, in Up next's order, and the counts."""
    every = [view(i) for i in _mine(who).order_by("rank", "number").prefetch_related("entries")]
    return {"items": every, "counts": counts(who), "kinds": KINDS, "statuses": STATUSES}


def one(who, number) -> dict:
    return view(_get(who, number))


def find(who, words: str):
    """The title of theirs the words name: its number ("3", "#3"), its name, or close to it."""
    words = str(words or "").strip()
    if not words:
        raise NotFound("Which title?")
    if re.fullmatch(r"#?\d+", words):
        return _get(who, words)
    want = _norm(words)
    items = list(_mine(who))
    for item in items:
        if _norm(item.title) == want:
            return item
    hits = [i for i in items if want and (want in _norm(i.title) or _norm(i.title) in want)]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        hits.sort(key=lambda i: abs(len(_norm(i.title)) - len(want)))
        return hits[0]
    close = difflib.get_close_matches(want, [_norm(i.title) for i in items], n=1, cutoff=0.72)
    if close:
        return next(i for i in items if _norm(i.title) == close[0])
    raise NotFound(f"\"{words}\" is not on the watch list.")


# --- the lookups -----------------------------------------------------------------------------------


def _http(url: str, *, params: dict | None = None, accept: str = "application/json", raw: bool = False):
    import httpx

    try:
        r = httpx.get(url, params=params, timeout=TIMEOUT, follow_redirects=True,
                      headers={"User-Agent": AGENT, "Accept": accept})
    except httpx.HTTPError as exc:
        raise Unreachable(f"{urllib.parse.urlsplit(url).netloc or url} did not answer ({type(exc).__name__}).") from exc
    if r.status_code == 404:
        return None
    if r.status_code >= 400:
        raise Unreachable(f"{urllib.parse.urlsplit(url).netloc} answered {r.status_code}.")
    if raw:
        return r
    try:
        return r.json()
    except ValueError as exc:
        raise Unreachable(f"{urllib.parse.urlsplit(url).netloc} did not answer in JSON.") from exc


def _imdb_poster(url: str) -> str:
    """An IMDb poster at about 500 pixels wide rather than its full size."""
    if not url:
        return ""
    return re.sub(r"\._V1_[^/]*\.(jpg|png)$", r"._V1_SX500.\1", url) if "._V1_" in url else url


def search(q: str, most: int = 8) -> list[dict]:
    """The titles the words may mean, best first: {key, imdb_id, title, year, years, kind, kind_said, cast, poster}.

    Raises `Unreachable` when no source answered."""
    q = re.sub(r"\s+", " ", str(q or "")).strip()[:120]
    if len(q) < 2:
        return []
    out: list[dict] = []
    err = None
    try:
        slug = urllib.parse.quote(q.lower())
        got = _http(f"{IMDB}/suggestion/x/{slug}.json") or {}
        for r in got.get("d") or []:
            kind = _IMDB_KINDS.get(r.get("qid") or "")
            if not kind or not str(r.get("id") or "").startswith("tt"):
                continue
            image = (r.get("i") or {}).get("imageUrl") or ""
            out.append({"key": r["id"], "imdb_id": r["id"], "title": str(r.get("l") or "")[:TITLE_MOST],
                        "year": _int(r.get("y")), "years": str(r.get("yr") or r.get("y") or ""),
                        "kind": kind, "kind_said": KINDS[kind], "cast": str(r.get("s") or "")[:200],
                        "poster": _imdb_poster(image)})
    except Unreachable as exc:
        err = exc
    if not out:
        try:
            got = _http(f"{TVMAZE}/search/shows", params={"q": q}) or []
            for r in got:
                s = r.get("show") or {}
                imdb = ((s.get("externals") or {}).get("imdb") or "")
                kind = "documentary" if s.get("type") == "Documentary" else "show"
                out.append({"key": imdb or f"tvmaze:{s.get('id')}", "imdb_id": imdb, "tvmaze_id": s.get("id"),
                            "title": str(s.get("name") or "")[:TITLE_MOST],
                            "year": _int(str(s.get("premiered") or "")[:4]),
                            "years": str(s.get("premiered") or "")[:4], "kind": kind, "kind_said": KINDS[kind],
                            "cast": ((s.get("webChannel") or {}).get("name") or (s.get("network") or {}).get("name") or ""),
                            "poster": (s.get("image") or {}).get("medium") or ""})
        except Unreachable as exc:
            if err is not None or not out:
                raise Unreachable(str(err or exc)) from exc
    return out[:most]


def _strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(text or "")))).strip()


def _tvmaze(imdb_id: str = "", tvmaze_id=None) -> dict:
    """A show's details from TVmaze, or {} when it does not know it."""
    show = None
    if tvmaze_id:
        show = _http(f"{TVMAZE}/shows/{int(tvmaze_id)}")
    elif imdb_id:
        show = _http(f"{TVMAZE}/lookup/shows", params={"imdb": imdb_id})
    if not show or not show.get("id"):
        return {}
    seasons = []
    for s in _http(f"{TVMAZE}/shows/{int(show['id'])}/seasons") or []:
        if not _int(s.get("number")):
            continue
        seasons.append({"n": s["number"], "name": str(s.get("name") or "")[:120],
                        "episodes": _int(s.get("episodeOrder"), 0, EPISODES_MOST) or 0,
                        "year": _int(str(s.get("premiereDate") or "")[:4])})
    web = (show.get("webChannel") or {}).get("name") or ""
    net = (show.get("network") or {}).get("name") or ""
    rating = (show.get("rating") or {}).get("average")
    kind = "documentary" if show.get("type") == "Documentary" else "show"
    return {
        "tvmaze_id": show["id"], "kind": kind, "seasons": seasons,
        "runtime": _int(show.get("averageRuntime") or show.get("runtime"), 1, 1000),
        "genres": [str(g)[:40] for g in (show.get("genres") or [])][:6],
        "rating": float(rating) if rating else None, "rating_from": "TVmaze" if rating else "",
        "overview": _strip_html(show.get("summary"))[:TEXT_MOST],
        "where": web or net, "where_url": (show.get("officialSite") or "") if web else "",
        "year": _int(str(show.get("premiered") or "")[:4]),
        "end_year": _int(str(show.get("ended") or "")[:4]),
        "poster": (show.get("image") or {}).get("original") or (show.get("image") or {}).get("medium") or "",
        "imdb_id": ((show.get("externals") or {}).get("imdb") or imdb_id or ""),
    }


_GENRE_TAIL = re.compile(r"\s+(film|television series|series|movie)$", re.IGNORECASE)


def _wikidata(imdb_id: str) -> dict:
    """A title's length, genres and English Wikipedia article from Wikidata, by its IMDb number."""
    if not re.fullmatch(r"tt\d{5,12}", imdb_id or ""):
        return {}
    query = (
        "SELECT ?duration ?genreLabel ?article WHERE { ?item wdt:P345 \"%s\". "
        "OPTIONAL { ?item wdt:P2047 ?duration } OPTIONAL { ?item wdt:P136 ?genre } "
        "OPTIONAL { ?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/> } "
        "SERVICE wikibase:label { bd:serviceParam wikibase:language \"en\" } } LIMIT 40" % imdb_id)
    got = _http(WIKIDATA, params={"query": query, "format": "json"}, accept="application/sparql-results+json") or {}
    rows = (got.get("results") or {}).get("bindings") or []
    out: dict = {"genres": []}
    for row in rows:
        if "duration" in row and not out.get("runtime"):
            out["runtime"] = _int(float(row["duration"]["value"]), 1, 1000)
        if "article" in row and not out.get("wiki_url"):
            out["wiki_url"] = row["article"]["value"]
        g = (row.get("genreLabel") or {}).get("value") or ""
        if g and not g.startswith("Q"):
            g = _GENRE_TAIL.sub("", g).strip()
            g = g[:1].upper() + g[1:]
            if g and g not in out["genres"]:
                out["genres"].append(g)
    out["genres"] = out["genres"][:6]
    return out


def _wikipedia(article_url: str) -> str:
    """The first lines of an English Wikipedia article."""
    title = article_url.rsplit("/wiki/", 1)[-1] if "/wiki/" in article_url else ""
    if not title:
        return ""
    got = _http(f"{WIKIPEDIA}/api/rest_v1/page/summary/{title}") or {}
    return str(got.get("extract") or "")[:TEXT_MOST]


def details(pick: dict) -> dict:
    """Everything that can be looked up for one match of `search`: whatever answers, the rest left out.

    Raises `Unreachable` only when nothing at all answered."""
    imdb_id = str(pick.get("imdb_id") or "")
    kind = pick.get("kind") or "film"
    got: dict = {k: pick[k] for k in ("title", "year", "kind", "cast", "imdb_id") if pick.get(k)}
    poster = pick.get("poster") or ""
    answered = False
    failures = []
    if kind in SERIAL or pick.get("tvmaze_id"):
        try:
            tv = _tvmaze(imdb_id, pick.get("tvmaze_id"))
            answered = True
            if tv:
                poster = poster or tv.pop("poster", "")
                tv.pop("poster", None)
                if kind == "miniseries" and tv.get("kind") == "show":
                    tv["kind"] = "miniseries"
                got.update({k: v for k, v in tv.items() if v not in (None, "", [])})
        except Unreachable as exc:
            failures.append(str(exc))
    if imdb_id:
        try:
            wd = _wikidata(imdb_id)
            answered = True
            if wd.get("runtime") and not got.get("runtime"):
                got["runtime"] = wd["runtime"]
            if wd.get("genres") and not got.get("genres"):
                got["genres"] = wd["genres"]
            if wd.get("wiki_url"):
                got["wiki_url"] = wd["wiki_url"]
                if not got.get("overview"):
                    try:
                        got["overview"] = _wikipedia(wd["wiki_url"])
                    except Unreachable as exc:
                        failures.append(str(exc))
        except Unreachable as exc:
            failures.append(str(exc))
    if not answered and failures:
        raise Unreachable(failures[0])
    got["poster_from"] = poster
    return got


def _fetch_poster(who, url: str) -> str:
    """Download a poster into the person's folder; its file name, or "" when it could not be had."""
    if not url or not url.startswith(("http://", "https://")):
        return ""
    try:
        r = _http(url, accept="image/*", raw=True)
    except Unreachable as exc:
        log.info("a poster could not be fetched: %s", exc)
        return ""
    if r is None:
        return ""
    kind = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
    ext = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/webp": "webp"}.get(kind)
    body = r.content
    if not ext or not body or len(body) > POSTER_MOST:
        return ""
    name = f"{secrets.token_hex(8)}.{ext}"
    try:
        folder = _poster_folder(who)
        (folder / name).write_bytes(body)
        _hand_to_owner(folder / name)
    except OSError as exc:
        # A poster is a nicety: a folder Rouh cannot write must never stop a title being added.
        log.warning("a poster could not be saved, so the title is kept without one: %s", exc)
        return ""
    return name


def _hand_to_owner(path: Path) -> None:
    """When run as root (a command in a shell of the core), give what it made to the data folder's owner.

    The server runs as that owner; a poster folder left root's could not be written by it again
    (28 November 2026: every add answered 500 after the first title was brought over by hand)."""
    if os.geteuid() != 0:
        return
    try:
        top = _data_dir().stat()
        if top.st_uid != 0:
            os.chown(path, top.st_uid, top.st_gid)
    except OSError as exc:
        log.warning("could not hand %s to the data folder's owner: %s", path, exc)


def _poster_folder(who) -> Path:
    """The person's poster folder, made if it is not there, each new level the data folder owner's."""
    folder = _poster_dir(who)
    top = _data_dir()
    level = top
    for part in folder.relative_to(top).parts:
        level = level / part
        if not level.is_dir():
            level.mkdir(exist_ok=True)
        _hand_to_owner(level)
    return folder


# --- where to watch, from JustWatch (step 202-06) ---------------------------------------------------
#
# The owner, 28 November 2026: "I am not going to ever fill Where to watch myself. that should be extracted
# from justwatch.com and displayed logos and info on our page." JustWatch's own site reads a public GraphQL
# address with no account and no key; this asks it the same, by the title's name, picks the match with the
# same IMDb number (or the same name and year), and keeps each country's offers on the title (`offers`).
# The services' logos are fetched once and kept in the data directory, so the page asks nothing of
# another site. Nothing about the person is sent: only the words of a title.

_JW_OFFER = ("monetizationType presentationType standardWebURL retailPrice(language: $language) "
             "audioLanguages subtitleLanguages package { clearName technicalName icon(profile: S100, format: PNG) }")
_JW_QUERY = (
    "query RouhWhere($country: Country!, $language: Language!, $q: String!) { "
    "popularTitles(country: $country, first: 6, filter: {searchQuery: $q}) { edges { node { id objectType "
    "content(country: $country, language: $language) { title originalReleaseYear externalIds { imdbId } } } } } }")
_JW_OFFERS = (
    "query RouhOffers($id: ID!, $language: Language!" + "".join(f", ${c.lower()}: Country!" for c, _ in WHERE) + ") { "
    "node(id: $id) { ... on MovieOrShow { "
    + " ".join(f"{c.lower()}Path: content(country: ${c.lower()}, language: $language) {{ fullPath }} "
               f"{c.lower()}: offers(country: ${c.lower()}, platform: WEB) {{ {_JW_OFFER} }}" for c, _ in WHERE)
    + " } } }")
#: JustWatch's kinds of offer, as the page says them, in the order shown.
OFFER_KINDS = {"FLATRATE": ("stream", "Stream"), "FREE": ("free", "Free"), "ADS": ("ads", "Free with ads"),
               "RENT": ("rent", "Rent"), "BUY": ("buy", "Buy")}
_QUALITY = {"SD": 1, "HD": 2, "_4K": 3}
_LOGO_NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,60}$")


def _jw(query: str, variables: dict) -> dict:
    import httpx

    try:
        r = httpx.post(JUSTWATCH, json={"query": query, "variables": variables}, timeout=TIMEOUT,
                       headers={"User-Agent": AGENT, "Accept": "application/json"})
    except httpx.HTTPError as exc:
        raise Unreachable(f"JustWatch did not answer ({type(exc).__name__}).") from exc
    if r.status_code >= 400:
        raise Unreachable(f"JustWatch answered {r.status_code}.")
    try:
        got = r.json()
    except ValueError as exc:
        raise Unreachable("JustWatch did not answer in JSON.") from exc
    if got.get("errors") and not got.get("data"):
        raise Unreachable("JustWatch refused the question: " + str((got["errors"][0] or {}).get("message"))[:200])
    return got.get("data") or {}


def _jw_match(item) -> str:
    """The JustWatch id of this title, or "" when JustWatch does not know it."""
    want = _norm(item.title)
    film = item.kind not in SERIAL
    for country, _ in WHERE:
        data = _jw(_JW_QUERY, {"country": country, "language": "en", "q": item.title[:120]})
        nodes = [e.get("node") or {} for e in ((data.get("popularTitles") or {}).get("edges") or [])]
        if item.imdb_id:
            hit = next((n for n in nodes if ((n.get("content") or {}).get("externalIds") or {}).get("imdbId")
                        == item.imdb_id), None)
            if hit:
                return str(hit["id"])
        for n in nodes:
            c = n.get("content") or {}
            same_kind = (n.get("objectType") == "MOVIE") == film
            year = _int(c.get("originalReleaseYear"))
            if same_kind and _norm(c.get("title")) == want and (not item.year or not year or abs(year - item.year) <= 1):
                return str(n["id"])
    return ""


def _offers_of(rows) -> list[dict]:
    """JustWatch's offers in one country, one per service and kind: the cheapest price, the best
    quality, and whether it has Bulgarian sound or subtitles. Discs are left out."""
    out: dict = {}
    for o in rows or []:
        kind = OFFER_KINDS.get(o.get("monetizationType") or "")
        pkg = o.get("package") or {}
        name = str(pkg.get("clearName") or "").strip()
        if not kind or not name or (o.get("presentationType") or "") not in _QUALITY:
            continue
        key = (name, kind[0])
        tech = re.sub(r"[^a-z0-9_.-]", "", str(pkg.get("technicalName") or "").lower())[:60]
        row = out.setdefault(key, {"service": name[:60], "logo": tech if _LOGO_NAME.match(tech or "") else "",
                                   "icon": str(pkg.get("icon") or "")[:200], "kind": kind[0], "kind_said": kind[1],
                                   "price": "", "_cents": None, "quality": "", "_q": 0, "url": "",
                                   "bg_audio": False, "bg_subs": False})
        q = _QUALITY[o["presentationType"]]
        if q > row["_q"]:
            row["_q"], row["quality"] = q, {1: "SD", 2: "HD", 3: "4K"}[q]
        price = str(o.get("retailPrice") or "")[:20]
        cents = None
        m = re.search(r"\d+(?:[.,]\d+)?", price)
        if m:
            cents = float(m.group(0).replace(",", "."))
        if price and (row["_cents"] is None or (cents is not None and cents < row["_cents"])):
            row["price"], row["_cents"] = price, cents
        url = str(o.get("standardWebURL") or "")
        if not row["url"] and url.startswith("https://"):
            row["url"] = url[:600]
        row["bg_audio"] = row["bg_audio"] or "bg" in (o.get("audioLanguages") or [])
        row["bg_subs"] = row["bg_subs"] or "bg" in (o.get("subtitleLanguages") or [])
    order = [k[0] for k in OFFER_KINDS.values()]
    rows = sorted(out.values(), key=lambda r: (order.index(r["kind"]), r["_cents"] or 0, r["service"].lower()))
    for r in rows:
        r.pop("_cents", None)
        r.pop("_q", None)
    return rows[:24]


def _logo_dir() -> Path:
    return _data_dir() / "watchlist" / "_logos"


def logo_path(name: str) -> Path | None:
    """A service's logo, kept here, by its JustWatch name ("netflix"), or None."""
    name = str(name or "")
    if not _LOGO_NAME.match(name):
        return None
    path = _logo_dir() / f"{name}.png"
    return path if path.is_file() else None


def _fetch_logos(rows) -> None:
    """Every logo not kept yet, fetched once; one that cannot be had is left out (the page names the service)."""
    want = {r["logo"]: r["icon"] for r in rows if r.get("logo") and r.get("icon")}
    for name, icon in want.items():
        if logo_path(name) is not None or not icon.startswith("/icon/"):
            continue
        try:
            r = _http(JUSTWATCH_IMAGES + icon, accept="image/*", raw=True)
        except Unreachable as exc:
            log.info("a service's logo could not be fetched: %s", exc)
            continue
        if r is None or not r.content or len(r.content) > 400_000 or not r.content.startswith(b"\x89PNG"):
            continue
        try:
            folder = _logo_dir()
            if not folder.is_dir():
                folder.mkdir(parents=True, exist_ok=True)
                _hand_to_owner(folder.parent)
                _hand_to_owner(folder)
            (folder / f"{name}.png").write_bytes(r.content)
            _hand_to_owner(folder / f"{name}.png")
        except OSError as exc:
            log.warning("a service's logo could not be saved: %s", exc)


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


def where_to_watch(who, number, force: bool = False) -> dict:
    """Ask JustWatch where this title streams, rents and sells, in each country of `WHERE`, and keep it.
    Asked again only when what is kept is older than `WHERE_FRESH`, or with `force`."""
    item = _get(who, number)
    kept = item.offers or {}
    if not force and kept.get("at") and time.time() - float(kept["at"]) < WHERE_FRESH:
        return view(item)
    jw = kept.get("jw") or _jw_match(item)
    countries: dict = {}
    if jw:
        data = _jw(_JW_OFFERS, {"id": jw, "language": "en", **{c.lower(): c for c, _ in WHERE}})
        node = data.get("node") or {}
        for country, _ in WHERE:
            rows = _offers_of(node.get(country.lower()))
            path = ((node.get(f"{country.lower()}Path") or {}).get("fullPath") or "")[:300]
            countries[country] = {"path": path, "offers": rows}
            _fetch_logos(rows)
    else:
        countries = {c: {"path": "", "offers": []} for c, _ in WHERE}
    item.offers = {"at": time.time(), "jw": jw, "countries": countries}
    item.save(update_fields=["offers"])
    return view(item)


def _where_quietly(who, item) -> None:
    """Where to watch, asked while a title is added or looked up again; a JustWatch that does not answer
    never stops either (the page asks again when the title is opened)."""
    try:
        where_to_watch(who, item.number, force=True)
        item.refresh_from_db(fields=["offers"])
    except Exception as exc:  # noqa: BLE001 - a nicety, never a failure
        log.info("where to watch could not be looked up for title %s: %s", item.number, exc)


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


# --- tonight -----------------------------------------------------------------------------------------


def tonight(who, minutes=None, kind: str = "", skip=None, most: int = 5, list_id=None) -> list[dict]:
    """What to put on now, best first, each with why: the show they are in the middle of and its next
    episode first, then Up next in their order; within `minutes` when given; a film or a show when
    `kind` says ("film", "show"); never the titles in `skip`."""
    minutes = _int(minutes, 1, 1000)
    skip = {int(s) for s in (skip or []) if str(s).isdigit()}
    rows = _in_list(_mine(who), list_id)
    items = [i for i in rows.filter(status__in=UP_NEXT).order_by("rank", "number") if i.number not in skip]
    if kind == "film":
        items = [i for i in items if i.kind == "film"]
    elif kind == "show":
        items = [i for i in items if i.kind in SERIAL]

    def fits(i):
        return minutes is None or not i.runtime or i.runtime <= minutes

    out = []
    watching = sorted((i for i in items if i.status == "watching" and fits(i)), key=lambda i: -i.updated_at)
    for i in watching:
        nxt = next_episode(i)
        why = (f"You are in the middle of it: next is season {nxt['season']}, episode {nxt['episode']}."
               if nxt else "You are in the middle of it.")
        out.append({"item": view(i), "why": why})
    for i in items:
        if i.status != "to_watch" or not fits(i):
            continue
        place = len([o for o in out if o["item"]["status"] == "to_watch"]) + 1
        why = "First in Up next." if place == 1 else f"Number {place} in Up next."
        if i.recommended_by:
            why += f" {i.recommended_by} recommended it."
        if i.watched:
            why += " Watched before: this is to see it again."
        out.append({"item": view(i), "why": why})
    return out[:most]


# --- for the model, and the page's tabs ------------------------------------------------------------------


def line(v: dict) -> str:
    bits = [f"#{v['number']} {v['title']}"]
    if v.get("years"):
        bits.append(f"({v['years']})")
    bits.append(f"- {v['kind_said'].lower()}, {v['status_said'].lower()}, {'watched' if v.get('watched') else 'not watched'}")
    if v.get("where"):
        bits.append(f"on {v['where']}")
    if v.get("episodes"):
        bits.append(f"{v['episodes_seen']} of {v['episodes']} episodes seen")
    if v.get("next") and v["status"] == "watching":
        bits.append(f"next S{v['next']['season']} E{v['next']['episode']}")
    if v.get("runtime"):
        bits.append(f"{v['runtime']} min" + (" an episode" if v["kind"] in SERIAL else ""))
    if v.get("my_rating"):
        bits.append(f"rated {v['my_rating']}/10")
    streams = [o["service"] for c in v.get("where_to_watch") or [] if c["country"] == "BG"
               for o in c["offers"] if o["kind"] in ("stream", "free", "ads")]
    if streams:
        bits.append("streams in Bulgaria on " + ", ".join(dict.fromkeys(streams)))
    if v.get("tags"):
        bits.append("tags: " + ", ".join(v["tags"]))
    if v.get("recommended_by"):
        bits.append(f"recommended by {v['recommended_by']}")
    return " ".join(bits)


def for_model(who, status: str = "", list_id=None, tag: str = "") -> str:
    rows = _in_list(_mine(who), list_id).order_by("rank", "number")
    if status == "watched":
        rows = rows.filter(watched=True)
    elif status == "up_next":
        rows = rows.filter(status__in=UP_NEXT)
    elif status in STATUSES:
        rows = rows.filter(status=status)
    names = {l.id: l.name for l in _lists(who)} if not isinstance(who, Member) else {}
    want = _norm(tag)
    rows = [i for i in rows[:400] if not want or any(_norm(t) == want for t in (i.tags or []))]
    out = []
    for i in rows[:200]:
        v = view(i)
        on = (["My list"] if v["my_list"] and names else []) + [names[x] for x in v["lists"] if x in names]
        out.append(line(v) + (f" [on {', '.join(on)}]" if on and names else ""))
    return "\n".join(out)


def _in_list(rows, list_id):
    """None: every list; 0: My list; else one shared list."""
    if list_id is None:
        return rows
    return rows.filter(on_my_list=True) if not list_id else rows.filter(entries__wlist_id=int(list_id)).distinct()


def list_named(who, words) -> int | None:
    """The list the words name: None when none was named, 0 for My list, else a shared list's id."""
    words = _norm(str(words or ""))
    if not words:
        return None
    if words in ("my list", "mine", "my own", "personal", "my watch list", "just me"):
        return 0
    rows = list(_lists(who))
    for l in rows:
        if _norm(l.name) == words:
            return l.id
    hits = [l for l in rows if words in _norm(l.name) or _norm(l.name) in words or
            any(words in _norm(n) for n in (l.names or {}).values()) or any(words in e for e in (l.names or {}))]
    if len(hits) == 1:
        return hits[0].id
    raise NotFound(f"There is no list called \"{words}\". The lists: My list"
                   + "".join(f", {l.name}" for l in rows) + ".")


def lists_for_model(who) -> str:
    rows = lists_of(who)
    mine = _owners(who).filter(on_my_list=True, status__in=UP_NEXT).count()
    head = f"My list: just them; {mine} left to watch"
    if not rows:
        return (head + ". There are no other lists: make one with new_list (\"a list called With the kids\"). A "
                "list is shared on the Watch list page, where they type the person's email.")
    out = [head]
    for l in rows:
        ppl = ", ".join((p["name"] or p["email"]) + " (" + ("view only" if p["role"] == "view" else "view and edit") +
                        ("" if p["joined"] else ", invited, not opened yet") + ")"
                        for p in l["people"])
        n = _owners(who).filter(entries__wlist_id=l["id"], status__in=UP_NEXT).count()
        out.append(f"{l['name']}: " + (f"shared with {ppl}" if ppl else "just them, not shared") +
                   f"; {n} left to watch")
    tags = all_tags(who)
    return "Lists:\n" + "\n".join(out) + (f"\nTags in use: {', '.join(tags)}." if tags else "")


def all_tags(who) -> list[str]:
    """Every tag on their titles, most used first."""
    count: dict = {}
    shown: dict = {}
    for tags in _mine(who).values_list("tags", flat=True):
        for t in tags or []:
            k = t.lower()
            count[k] = count.get(k, 0) + 1
            shown.setdefault(k, t)
    return [shown[k] for k in sorted(count, key=lambda k: (-count[k], k))]


async def tell(who, number: int | None = None, opened: bool = False, chat: str = "") -> None:
    """Every open tab of this person's: the watch list changed, so an open page reads it again; with
    `opened`, the tab of that chat opens the page at that title."""
    import asyncio

    from . import runtime

    try:
        c = await asyncio.to_thread(counts, who)
        msg = {"type": "watchlist", "counts": c}
        if number:
            msg["number"] = int(number)
        if opened:
            msg["open"] = True
            if chat:
                msg["chat"] = chat
        await runtime.push_person(who, msg)
    except Exception:  # noqa: BLE001 - a page that missed it reads the list when opened
        log.exception("the watch list could not be told to the person's tabs")
    # Step 202-10: and every other person's own Rouh that holds the list, so a page open there reads it again.
    try:
        from . import watch_link

        await watch_link.changed(who, number)
    except Exception:  # noqa: BLE001 - live only: their page reads it when it opens
        log.exception("the watch list could not be told to the Rouhs that hold it")


def dump(who) -> str:
    """Every title as JSON, for a copy kept elsewhere."""
    return json.dumps([view(i) for i in _mine(who).order_by("rank", "number")], ensure_ascii=False, indent=1)


# --- shared lists (step 202-03) ---------------------------------------------------------------------
#
# The owner, 28 November 2026: "let's make a shared list with another person". A shared list is a row
# of its own (`WatchList`) holding its name; who may open it is the one permission record every
# share in Rouh is (`PageGuest`, path `_watch/<id>`), opened with a rouh.land sign-in like a shared
# page (`rouh/web/guests.py`, `rouh/landshare.py`), so nobody is given an account here. A title is on
# one list: My list (`list_id` None) or one shared list. On a shared list its status and episodes are
# the list's, watched together; each person keeps their own rating, notes and whether they had seen
# it before (`WatchMark`).
#
# Step 202-04 (the owner: "shall we have multiple lists?"): a list need not be shared. New list makes
# one that is the owner's alone ("With the kids"); inviting someone shares it, and Stop sharing takes
# everybody off and keeps the list. A title is still on one list, because a list is who it is watched
# with and carries that order and that progress; tags (`clean_tags`) are what cut across lists.
#
# Replaced (step 202-08, the owner: "I should have an add to list controller and I should be able to
# select the playlist. and vice versa"): a title is on any number of lists. My list is a tick of its own
# (`WatchItem.on_my_list`) and each other list a `WatchEntry`. A title stays one title: its progress, its
# place in Up next and the owner's rating and notes are the same on every list it is on, and each other
# person keeps their own rating and notes (`WatchMark`), seen on every shared list the title is on.

PREFIX = "_watch/"
NAME_MOST = 80
LISTS_MOST = 20


def is_watch(rel) -> bool:
    """Whether a share's path is a shared watch list's."""
    return str(rel or "").startswith(PREFIX)


def list_id_of(rel) -> int | None:
    return _int(str(rel or "")[len(PREFIX):], 1) if is_watch(rel) else None


def rel_of(list_id) -> str:
    return f"{PREFIX}{int(list_id)}"


def _lists(who):
    from .models import WatchList

    return WatchList.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id))


def _list_for(who, value, moving: bool = False) -> int | None:
    """The list a title goes on: a shared list of the owner's by its id, or None for My list.
    The person a list is shared with always adds to theirs, and never moves a title off it."""
    if isinstance(who, Member):
        if moving:
            raise ValueError("Only whoever made the list can move a title to another list.")
        return who.list_id
    lid = _int(value, 0)
    if not lid:
        return None
    if not _lists(who).filter(id=lid).exists():
        raise ValueError("There is no such list.")
    return lid


def _targets(who, one=None, many=None, moving: bool = False) -> tuple[bool, list[int]]:
    """Which lists a title goes on: (on My list, the other lists' ids). `many` is every list it is to be
    on (0 is My list); `one` the one list of before step 202-08 (0 or None: My list alone). With neither,
    My list; for the person a list is shared with, always their list alone."""
    if isinstance(who, Member):
        if moving:
            raise ValueError("Only whoever made the list can move a title to another list.")
        return False, [who.list_id]
    if many is not None:
        if not isinstance(many, (list, tuple)):
            raise ValueError("Give the lists as a list.")
        want = [_int(x, 0) for x in many]
        if any(x is None for x in want):
            raise ValueError("There is no such list.")
        ids = sorted({x for x in want if x})
        have = set(_lists(who).filter(id__in=ids).values_list("id", flat=True))
        if set(ids) - have:
            raise ValueError("There is no such list.")
        return 0 in want, ids
    lid = _list_for(who, one, moving=False)
    return (lid is None), ([lid] if lid else [])


def _put_on(who, item, ids, by=None) -> None:
    """Put a title on these lists of the owner's, as well as any it is on."""
    from .models import WatchEntry

    by = (who.email if isinstance(who, Member) else "") if by is None else by
    now = time.time()
    for lid in ids:
        WatchEntry.objects.get_or_create(item=item, wlist_id=int(lid), defaults={"added_by": by, "added_at": now})


def _set_entries(who, item, ids) -> None:
    """Exactly these lists of the owner's, besides My list."""
    item.entries.exclude(wlist_id__in=list(ids)).delete()
    _put_on(who, item, ids, by="")


def put_titles(who, list_id, add=(), remove=()) -> dict:
    """Titles put on one list, or taken off it, from that list's own picker (step 202-08: "for every
    playlist I should be able to select all the movies"); 0 is My list. Answers how many each way."""
    from .models import WatchEntry

    if isinstance(who, Member):
        raise ValueError("Only whoever made the list can pick its titles.")
    lid = _int(list_id, 0) or 0
    if lid and not _lists(who).filter(id=lid).exists():
        raise NotFound("There is no such list.")
    on = [n for n in (_int(x, 1) for x in add or ()) if n]
    off = [n for n in (_int(x, 1) for x in remove or ()) if n]
    now = time.time()
    rows_on = _owners(who).filter(number__in=on)
    rows_off = _owners(who).filter(number__in=off)
    if not lid:
        a = rows_on.filter(on_my_list=False).update(on_my_list=True, updated_at=now)
        r = rows_off.filter(on_my_list=True).update(on_my_list=False, updated_at=now)
    else:
        a = 0
        for item in rows_on:
            _, made = WatchEntry.objects.get_or_create(item=item, wlist_id=lid, defaults={"added_by": "", "added_at": now})
            a += 1 if made else 0
        r, _ = WatchEntry.objects.filter(item__in=list(rows_off), wlist_id=lid).delete()
    return {"added": a, "removed": r}


def _mark(item, person: str, own: dict) -> None:
    from .models import WatchMark

    row, _ = WatchMark.objects.get_or_create(item=item, person=person, defaults={"updated_at": time.time()})
    if "my_rating" in own:
        row.my_rating = _rating(own["my_rating"])
    if "notes" in own and own["notes"] is not None:
        row.notes = str(own["notes"]).strip()[:TEXT_MOST]
    if "seen_before" in own:
        row.seen_before = bool(own["seen_before"]) and own["seen_before"] not in ("false", "0")
    row.updated_at = time.time()
    row.save()


def _owner_name(who) -> str:
    from .models import User

    u = User.objects.filter(pk=_int(who.user_id, 1) or 0).first()
    if u is None:
        return "The owner"
    return (u.first_name or u.username or "The owner").strip()


def _people(who, list_ids) -> dict:
    """Everybody each list is shared with, from the one permission record: {list id: [person]}."""
    from .models import PageGuest

    want = {rel_of(i): int(i) for i in list_ids}
    out: dict = {i: [] for i in want.values()}
    if not want:
        return out
    names = {l.id: (l.names or {}) for l in _lists(who).filter(id__in=list(want.values()))}
    rows = list(PageGuest.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), rel__in=list(want))
                .order_by("created_at", "token"))
    # Step 202-10: a person whose own Rouh holds the list, by the name of their Rouh (`watch_link`).
    from .models import LinkPeer

    held = {r.via[5:] for r in rows if (r.via or "").startswith("rouh:")}
    from .watch_link import rouh_name

    rouhs = {p.label: rouh_name(p) for p in LinkPeer.objects.filter(org_id=str(who.org_id), label__in=held)} if held else {}
    for r in rows:
        lid = want[r.rel]
        label = r.via[5:] if (r.via or "").startswith("rouh:") else ""
        out[lid].append({"token": r.token, "email": r.email, "name": names.get(lid, {}).get(r.email, ""),
                         "joined": bool(r.guest_id), "role": "edit" if r.role in ("edit", "decide") else "view",
                         "mailed": bool(r.mailed_at), "mail_error": r.mail_error or "",
                         "rouh": rouhs.get(label, label) if label else ""})
    return out


def lists_of(who, link=None) -> list[dict]:
    """The owner's shared lists, each with its people (and, with `link`, the link each person opens)."""
    rows = list(_lists(who).order_by("created_at", "id")[:LISTS_MOST])
    people = _people(who, [l.id for l in rows])
    me = _owner_name(who)
    out = []
    for l in rows:
        ppl = people.get(l.id, [])
        if link:
            for p in ppl:
                p["link"] = link("/shared/" + p["token"])
        out.append({"id": l.id, "name": l.name, "people": ppl, "owner_name": me})
    return out


def dress(who, views: list[dict], people: dict | None = None) -> list[dict]:
    """Titles as this person sees them: their own rating, notes and whether they had seen it before;
    on a shared list, everybody else's, named; who added it; whether they may take it off."""
    from .models import WatchMark

    member = isinstance(who, Member)
    if member:
        # The person a list is shared with sees only that list: never which other lists of the owner's it is on.
        for v in views:
            v["lists"], v["list"], v["my_list"] = [who.list_id], who.list_id, False
    numbers = [v["number"] for v in views if v.get("lists")]
    lids = sorted({x for v in views for x in v.get("lists") or []})
    if people is None:
        people = _people(who, lids)
    marks: dict = {}
    if numbers:
        for m in WatchMark.objects.filter(item__org_id=str(who.org_id), item__user_id=str(who.user_id),
                                          item__number__in=numbers).select_related("item"):
            marks.setdefault(m.item.number, {})[m.person] = m
    me = who.email if member else OWNER
    owner = _owner_name(who)
    # What the owner calls each person, kept on the list even after they leave it.
    called = {l.id: (l.names or {}) for l in _lists(who).filter(id__in=lids)} if lids else {}
    out = []
    for v in views:
        v = dict(v)
        ms = marks.get(v["number"], {})
        added = v.pop("added_by", "")
        entries = v.pop("_entries", {}) or {}
        on = v.get("lists") or []
        ppl_all = {}
        for lid in on:
            for p in people.get(lid, []):
                ppl_all.setdefault(p["email"], p)
        names = {}
        for lid in on:
            names.update(called.get(lid, {}))
        names.update({e: p["name"] or e for e, p in ppl_all.items()})
        if member:
            mine = ms.get(me)
            v["my_rating"] = mine.my_rating if mine else None
            v["notes"] = mine.notes if mine else ""
            v["poster"] = v["poster"].replace("/api/watch/", f"/shared/{who.token}/watch/", 1) if v["poster"] else ""
            for c in v.get("where_to_watch") or []:
                for o in c["offers"]:
                    if o.get("logo_src"):
                        o["logo_src"] = o["logo_src"].replace("/api/watch/", f"/shared/{who.token}/watch/", 1)
        v["seen_before"] = bool(ms.get(me) and ms[me].seen_before)
        v["added_by_name"] = "" if added == (who.email if member else "") else (names.get(added, added) if added else owner)
        others = []
        if on:
            if member:
                own = ms.get(OWNER)
                # The owner's own rating and notes are on the title itself.
                others.append({"name": owner, "rating": v.get("_owner_rating"), "note": v.get("_owner_notes") or "",
                               "seen_before": bool(own and own.seen_before)})
            for p in ppl_all.values():
                if not p["joined"] or p["email"] == me:
                    continue
                m = ms.get(p["email"])
                others.append({"name": p["name"] or p["email"], "rating": m.my_rating if m else None,
                               "note": m.notes if m else "", "seen_before": bool(m and m.seen_before)})
        v["others"] = others
        v["can_remove"] = (not member) or entries.get(who.list_id) == who.email
        out.append(v)
    return out


def listing_for(who, link=None) -> dict:
    """Everything the page draws, for the owner or for a person a list is shared with."""
    member = isinstance(who, Member)
    rows = list(_mine(who).order_by("rank", "number").prefetch_related("entries"))
    views = []
    for i in rows:
        v = view(i)
        v["_owner_rating"], v["_owner_notes"] = i.my_rating, i.notes
        views.append(v)
    if member:
        l = _lists(who).filter(id=who.list_id).first()
        if l is None:
            raise NotFound("This list is not shared any more.")
        ls = [x for x in lists_of(who) if x["id"] == who.list_id]
        for x in ls:
            for p in x["people"]:
                p.pop("token", None)
                p.pop("mail_error", None)
                p["you"] = p["email"] == who.email
            x["people"] = [p for p in x["people"] if p["joined"] or p["you"]]
    else:
        ls = lists_of(who, link)
    people = {x["id"]: x["people"] for x in ls}
    items = dress(who, views, people if not member else None)
    for v in items:
        v.pop("_owner_notes", None)
        v.pop("_owner_rating", None)
    return {"items": items, "lists": ls, "kinds": KINDS, "statuses": STATUSES,
            "me": {"name": (who.name or who.email) if member else _owner_name(who)},
            "guest": member, "list": who.list_id if member else 0,
            "read_only": member and not who.can_change}


def dressed(who, item_view: dict) -> dict:
    """One title as this person sees it, after a change."""
    item = _get(who, item_view["number"])
    v = dict(item_view)
    v["_owner_rating"], v["_owner_notes"] = item.my_rating, item.notes
    out = dress(who, [v])[0]
    out.pop("_owner_rating", None)
    out.pop("_owner_notes", None)
    return out


def new_list(who, name: str, titles=()) -> dict:
    """A new list of the owner's, with these titles of My list moved onto it. It is theirs alone until
    they share it (step 202-04: "shall we have multiple lists?"); sharing it is inviting someone."""
    from .models import WatchList

    name = " ".join(str(name or "").split())[:NAME_MOST]
    if not name:
        raise ValueError("Give the list a name.")
    if any(_norm(l.name) == _norm(name) for l in _lists(who)):
        raise ValueError(f"You have a list called {name} already: give this one another name, or invite them "
                         "to that one with People and invites.")
    if _lists(who).count() >= LISTS_MOST:
        raise ValueError(f"You have {LISTS_MOST} lists already.")
    now = time.time()
    row = WatchList.objects.create(org_id=str(who.org_id), user_id=str(who.user_id), name=name,
                                   created_at=now, updated_at=now)
    nums = [n for n in (_int(t, 1) for t in titles or ()) if n]
    if nums:
        # Step 202-08: put on the new list too; nothing leaves the lists it was on.
        put_titles(who, row.id, add=nums)
    return {"id": row.id, "name": row.name}


def rename_list(who, list_id, name: str) -> dict:
    name = " ".join(str(name or "").split())[:NAME_MOST]
    if not name:
        raise ValueError("Give the list a name.")
    row = _lists(who).filter(id=_int(list_id, 1) or 0).first()
    if row is None:
        raise NotFound("There is no such list.")
    row.name, row.updated_at = name, time.time()
    row.save(update_fields=["name", "updated_at"])
    return {"id": row.id, "name": row.name}


def name_person(who, list_id, email: str, name: str) -> None:
    """What the owner calls the person a list is shared with."""
    row = _lists(who).filter(id=_int(list_id, 1) or 0).first()
    if row is None:
        raise NotFound("There is no such list.")
    names = dict(row.names or {})
    name = " ".join(str(name or "").split())[:80]
    if name:
        names[email] = name
    else:
        names.pop(email, None)
    row.names = names
    row.save(update_fields=["names"])


def people_for(who, query: str, limit: int = 8) -> dict:
    """The person's own contacts (their iCloud cards, the ones on the iPhone) that a few typed words
    or letters of an address find, for Share a list's person box (step 202-08): one row for each email
    address, best first, each with the face Rouh keeps for the contact, or none. Cards with no email
    are left out, since a list is shared by email. {"people": [...], "contacts": bool}, `contacts`
    false when no card is kept at all, so the box says it takes an address only."""
    from . import meeting_people
    from .synapse import db
    from .synapse.sources import contacts

    text = " ".join(str(query or "").split())[:80]
    user_id, org_id = str(who.user_id), str(who.org_id)
    try:
        have = contacts.count(user_id, org_id) > 0
    except Exception:  # noqa: BLE001 - no contacts store here: the box takes an address only
        log.exception("watch list: the contacts could not be counted")
        return {"people": [], "contacts": False}
    if not have or len(text) < 2:
        return {"people": [], "contacts": have}
    mine = str(getattr(who, "email", "") or "").strip().lower()
    low = text.lower()
    if "@" in low:
        # Part of an address: the cards whose address holds it, a name search would find nothing.
        cards = [c for c in contacts.search(user_id, org_id, low.split("@")[0], 40, most=40)
                 if any(low in str(e.get("address") or "").lower() for e in c.get("emails") or [])]
    else:
        cards = contacts.search(user_id, org_id, text, 24, most=40)
    cards = [c for c in cards if c.get("emails")]
    metas = {}
    if cards:
        ds = contacts.master_of(user_id, org_id, make=False)
        if ds is not None:
            metas = {str(r["id"]): r.get("meta") or {} for r in db.rows(
                "SELECT id, meta FROM synapse.item WHERE dataset_id = %s AND id = ANY(%s::uuid[])",
                (ds["id"], [c["id"] for c in cards]))}
    out, seen = [], set()
    for c in cards:
        try:
            face = meeting_people.photo_url(c["id"], metas.get(c["id"]) or {})
        except Exception:  # noqa: BLE001 - initials stand in
            face = ""
        for e in c.get("emails") or []:
            address = str(e.get("address") or "").strip()
            key = address.lower()
            if not address or key in seen or key == mine or ("@" in low and low not in key):
                continue
            seen.add(key)
            out.append({"id": c["id"], "name": c.get("name") or address, "email": address,
                        "label": str(e.get("label") or "")[:20], "organisation": c.get("organisation") or "",
                        "photo": face})
    out = out[:max(1, min(int(limit or 8), 12))]
    # Step 202-10: whose own Rouh is connected to this one, so the box can say a list goes straight into it.
    try:
        from . import watch_link

        rouhs = watch_link.rouh_by_contact(who, {p["id"] for p in out})
        for p in out:
            p["rouh"] = rouhs.get(p["id"], "")
    except Exception:  # noqa: BLE001 - the box works without it
        log.exception("watch list: which contacts have a Rouh could not be read")
    return {"people": out, "contacts": True}


def find_list(who, list_id):
    row = _lists(who).filter(id=_int(list_id, 1) or 0).first()
    if row is None:
        raise NotFound("There is no such list.")
    return row


def unshare_list(who, list_id) -> int:
    """Stop sharing a list: everybody's access goes at once, and the list stays, the owner's alone
    (step 202-04: a list need not be shared). The others' own marks stay on the titles' rows. Returns
    how many people lost it."""
    from .models import PageGuest

    row = find_list(who, list_id)
    gone, _ = PageGuest.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), rel=rel_of(row.id)).delete()
    row.updated_at = time.time()
    row.save(update_fields=["updated_at"])
    return gone


def stop_list(who, list_id) -> int:
    """Delete a list: everybody's access goes at once, its titles go back to My list with the
    owner's ratings and notes, and the list is gone. The others' own marks stay on the titles' rows
    until a title is removed. Returns how many titles came back."""
    from django.db import transaction

    from .models import PageGuest

    row = find_list(who, list_id)
    with transaction.atomic():
        PageGuest.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), rel=rel_of(row.id)).delete()
        # Titles on no other list come back to My list, so nothing is left on no list by it.
        alone = [i.pk for i in _owners(who).filter(entries__wlist_id=row.id, on_my_list=False)
                 if not i.entries.exclude(wlist_id=row.id).exists()]
        moved = _owners(who).filter(pk__in=alone).update(on_my_list=True, updated_at=time.time())
        row.delete()
    return moved


def member_for(share: dict, user) -> Member | None:
    """The person a share names, signed in, as a reader of that one list; None when it is not a
    watch list's share, the list is gone, or the share is not theirs."""
    from . import sharing

    if not share or not is_watch(share.get("rel")) or not sharing.Guests.belongs_to(share, user):
        return None
    lid = list_id_of(share["rel"])
    from .models import WatchList

    row = WatchList.objects.filter(id=lid or 0, org_id=str(share["org_id"]), user_id=str(share["owner_id"])).first()
    if row is None:
        return None
    email = sharing.clean_email(getattr(user, "email", ""))
    return Member(share["org_id"], share["owner_id"], row.id, email, name=(row.names or {}).get(email, ""),
                  can_change=sharing.can_edit(share.get("role")), token=share["token"])
