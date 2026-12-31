"""Where a title streams, rents and sells: asking JustWatch, and keeping its answer on the title.

The questions, the match by IMDb number or by name and year, the offers of one country made one line a
service, and `where_to_watch`, which asks again only when what is kept is old. How it is drawn is
`where_view` in `watchlist_views`.
"""
from __future__ import annotations

import logging
import re
import time

from .watchlist_kinds import SERIAL, Unreachable, _get, _int, _norm
from .watchlist_lookup import AGENT, JUSTWATCH, TIMEOUT
from .watchlist_pictures import _LOGO_NAME, _fetch_logos
from .watchlist_views import WHERE, view

log = logging.getLogger("rouh.watchlist")

#: How long what JustWatch said is kept before a title's page asks again.
WHERE_FRESH = 24 * 3600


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
