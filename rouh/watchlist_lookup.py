"""What the public sources say about a title: the matches for a name, and one match's details.

IMDb's search suggestions, TVmaze, Wikidata and Wikipedia, each asked with no account and no key, and
where they and JustWatch are (`ROUH_WATCH_LOOKUP` points all of them at one stand-in,
`rouh/testing/fake_watch.py`). Only the words of a title, or its IMDb number, are ever sent. What
JustWatch is asked is `watchlist_where`.
"""
from __future__ import annotations

import html
import os
import re
import urllib.parse

from .watchlist_kinds import EPISODES_MOST, KINDS, SERIAL, TEXT_MOST, TITLE_MOST, Unreachable, _int

#: Where the lookups go. One stand-in takes all of them in a test world.
_BASE = os.environ.get("ROUH_WATCH_LOOKUP", "").rstrip("/")
IMDB = f"{_BASE}/imdb" if _BASE else "https://v3.sg.media-imdb.com"
TVMAZE = f"{_BASE}/tvmaze" if _BASE else "https://api.tvmaze.com"
WIKIDATA = f"{_BASE}/wikidata/sparql" if _BASE else "https://query.wikidata.org/sparql"
WIKIPEDIA = f"{_BASE}/wikipedia" if _BASE else "https://en.wikipedia.org"
JUSTWATCH = f"{_BASE}/justwatch/graphql" if _BASE else "https://apis.justwatch.com/graphql"
JUSTWATCH_IMAGES = f"{_BASE}/justwatch/images" if _BASE else "https://images.justwatch.com"
TIMEOUT = 8.0
AGENT = "Rouh watch list (https://github.com/rouh-land/rouh-core)"

#: IMDb's kinds, as the list's.
_IMDB_KINDS = {"movie": "film", "tvMovie": "film", "short": "film", "video": "film", "tvSpecial": "film",
               "tvSeries": "show", "tvMiniSeries": "miniseries"}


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
