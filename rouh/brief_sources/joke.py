"""The dad joke in the morning brief: the most voted post of r/dadjokes' week that the person
has not been told lately, word for word."""
from __future__ import annotations

import html
import json
import logging
import os
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import httpx

from .shared import _text

log = logging.getLogger("rouh.morning_brief")

#: r/dadjokes' most voted posts of a span ("?t=week"), as Reddit's own Atom
#: feed of them. No key needed; Reddit's JSON refuses a server, its feed does not.
JOKE_FEED = os.environ.get("ROUH_BRIEF_JOKE_FEED", "https://www.reddit.com/r/dadjokes/top/.rss")

#: The dad joke: how many days back a joke is not told again, and the spans
#: of r/dadjokes' top posts read for it, the week's first and the month's
#: when every one of the week's has been told or left out.
JOKE_DAYS = 60
JOKE_SPANS = (("week", "this week"), ("month", "this month"))

#: How long a joke may be to be one, and the words that make a post not one
#: for a morning page (the subreddit is "wholesome, some are not").
JOKE_CHARS = 400

JOKE_CRUDE = re.compile(
    r"\b(fuck\w*|shit\w*|sex|sexy|sexual\w*|porn\w*|dicks?|cocks?|puss(y|ies)|cum|cumming|bitch\w*|rap(e|ed|ist)|"
    r"penis\w*|vagina\w*|boobs?|tits?|nipples?|asshole\w*|orgasm\w*|condoms?|nazi\w*|"
    r"hitler|n[i1]gg\w*|horny|blowjob\w*|erection\w*|viagra|masturbat\w*|"
    r"testicles?|scrotum)\b", re.I)

_ATOM = "{http://www.w3.org/2005/Atom}"

#: The post's own words in Reddit's feed: its body, between these marks,
#: before the "submitted by" line Reddit adds.
_JOKE_BODY = re.compile(r'<div class="md">(.*?)</div>', re.S)
_JOKE_ID = re.compile(r"/comments/([a-z0-9]+)/")


def _joke_text(markup: str) -> str:
    """A post's body as its own words: paragraphs a line each, tags gone, nothing reworded."""
    paras = re.findall(r"<p>(.*?)</p>", markup, re.S) or [markup]
    lines = [html.unescape(re.sub(r"<[^>]+>", "", one)).strip() for one in paras]
    return "\n".join(line for line in lines if line)


def jokes(feed: str) -> list[dict]:
    """r/dadjokes' top posts in their feed's order, most voted first, each a joke or nothing.

    A post is a joke when it is words alone, short and fit for a morning page:
    one with a picture or a link in it, a long story or a word in `JOKE_CRUDE`
    is left out rather than cut or cleaned up.
    """
    out = []
    for entry in ET.fromstring(feed).findall(f"{_ATOM}entry"):
        anchor = entry.find(f"{_ATOM}link")
        link = anchor.get("href") or "" if anchor is not None else ""
        found = _JOKE_ID.search(link)
        setup = _text(entry, f"{_ATOM}title")
        # The body as Reddit's own markup, its entities still in it (`_joke_text`).
        content = entry.findtext(f"{_ATOM}content") or ""
        body = _JOKE_BODY.search(content)
        if not found or not setup:
            continue
        if body is None and "<img" in content:
            continue
        markup = body.group(1) if body else ""
        if "<a " in markup or "<img" in markup or "<table" in markup:
            continue
        punchline = _joke_text(markup) if markup else ""
        if len(setup) + len(punchline) > JOKE_CHARS or JOKE_CRUDE.search(setup + " " + punchline):
            continue
        out.append({"id": found.group(1), "setup": setup, "punchline": punchline,
                    "link": link.split("?")[0]})
    return out


def _jokes_told(who, today: date) -> set[str]:
    """The ids of the jokes this person's briefs told in the last `JOKE_DAYS` days."""
    from ..models import MorningBrief

    since = (today - timedelta(days=JOKE_DAYS)).isoformat()
    told = set()
    # bounded: one row a day for one person (morning_briefs_one_a_day), JOKE_DAYS of them at most
    for data in (MorningBrief.objects.filter(user_id=str(who.user_id), org_id=who.org_id or "",
                                             day__gte=since, day__lt=today.isoformat())
                 .values_list("data", flat=True)):
        try:
            joke = (json.loads(data) or {}).get("joke") or {}
        except (TypeError, ValueError):
            continue
        if joke.get("id"):
            told.add(joke["id"])
    return told


async def _joke(http, who, today: date, before: dict | None = None) -> dict | None:
    """Today's dad joke, from r/dadjokes, or None when there is none to tell.

    Petar, 20 October 2026 (fr_6fb4aad2f62c): "do not invent jokes, get them
    from somewhere. preferably rated high, rather than random." So it is the
    most voted post of r/dadjokes' week (`JOKE_FEED`, in Reddit's own order of
    votes) that this person's briefs have not told in `JOKE_DAYS` days, and the
    month's when the week has none left: its setup is the post's title and its
    punchline the post's own words, exactly as they are there (`jokes`). No
    model is asked anything. Today's brief made again keeps today's joke.
    With Reddit not answering, or nothing to tell, there is no joke and no
    section, and nothing is said about it.
    """
    from asgiref.sync import sync_to_async

    was = (before or {}).get("joke")
    if (before or {}).get("day") == today.isoformat() and was and was.get("ok"):
        return {k: v for k, v in was.items() if k != "source"}
    told = await sync_to_async(_jokes_told)(who, today)
    for span, words in JOKE_SPANS:
        try:
            got = await http.get(JOKE_FEED, params={"t": span, "limit": 50},
                                 headers={"User-Agent": "Rouh morning brief (+https://rouh.land)"})
            got.raise_for_status()
            found = jokes(got.text)
        except (httpx.HTTPError, ET.ParseError) as exc:
            log.warning("the morning brief could not read r/dadjokes: %s", exc)
            return None
        for rank, one in enumerate(found, 1):
            if one["id"] not in told:
                return {"ok": True, **one, "rank": rank, "span": words}
    return None
