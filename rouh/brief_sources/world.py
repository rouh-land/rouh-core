"""The world news in the morning brief: three stories from BBC News' world feed, picked by
a model, or the newsroom's own first three."""
from __future__ import annotations

import logging
import os
import xml.etree.ElementTree as ET

import httpx

from .shared import _ask, _text

log = logging.getLogger("rouh.morning_brief")

#: BBC News' world feed, in the newsroom's own order. No key needed.
WORLD_FEED = os.environ.get("ROUH_BRIEF_WORLD_FEED", "https://feeds.bbci.co.uk/news/world/rss.xml")

#: How many world stories there are, and how many of the feed's are read to
#: pick them from.
WORLD_STORIES = 3
WORLD_POOL = 30


def headlines(feed: str, most: int = 3) -> list[dict]:
    """The first stories of an RSS feed, in the order the newsroom put them."""
    root = ET.fromstring(feed)
    out = []
    for item in root.iter("item"):
        title = _text(item, "title")
        if not title:
            continue
        link = _text(item, "link").split("?at_medium")[0]
        out.append({"title": title, "summary": _text(item, "description")[:400],
                    "link": link, "when": _text(item, "pubDate")})
        if len(out) >= most:
            break
    return out


#: The first words of what the model picking the world stories is told, which
#: is also how the stand-in for the model knows it (`rouh/testing/fake_model.py`).
WORLD_ASK = "You pick the world news for a morning brief."

WORLD_SYSTEM = WORLD_ASK + f"""

You are given the stories in BBC News' world feed, numbered, in the order the
newsroom put them. Pick the {WORLD_STORIES} most significant of the day: the
ones that matter most to the most people and that someone who reads nothing
else today should know about - wars and peace, elections and governments
falling, disasters, the economy, decisions that change many lives. Prefer
significance over recency, three different stories over three angles on one,
and a reported story over a "Watch:" clip of the same thing. The newsroom's
order is a hint, not the answer.

Answer with one JSON object and nothing else: {{"picked": [n, n, n]}}, the
numbers of the stories, most significant first."""

#: How the world stories say they were picked by the newsroom, not by a model.
NEWSROOM = "the newsroom's own order"


def _story_id(one: dict) -> str:
    return one.get("link") or one.get("title") or ""


async def _world(http, who, before: dict | None = None) -> dict:
    """The three most significant stories in the BBC's world news today.

    The feed's own headlines and summaries, as they are. A model reads the
    whole feed and picks which three (`WORLD_SYSTEM`); with no model to ask,
    or no usable answer, they are the newsroom's own first three.

    `before` is the world part of the brief made before this one (`make`, its `base`).
    When the feed has no story in it that was not in the feed then, the
    stories picked then are kept exactly as they were and no model is asked
    (fr_e7c51081dc50: "if the same articles are in the search, no need to
    extract and summarize them"). The stories it read are kept as `pool`.
    """
    try:
        got = await http.get(WORLD_FEED)
        got.raise_for_status()
        pool = headlines(got.text, WORLD_POOL)
    except (httpx.HTTPError, ET.ParseError) as exc:
        log.warning("the morning brief could not read the world news: %s", exc)
        return {"ok": False, "note": "The world news could not be read just now."}
    if not pool:
        return {"ok": False, "note": "The world news feed had no stories in it."}
    ids = [_story_id(one) for one in pool]
    was = before or {}
    if (was.get("ok") and was.get("stories") and isinstance(was.get("pool"), list)
            and set(ids) <= set(was["pool"])
            and (was.get("picked_by") != NEWSROOM or len(pool) <= WORLD_STORIES)):
        return {k: v for k, v in was.items() if k != "source"}
    picked, by = [], NEWSROOM
    if len(pool) > WORLD_STORIES:
        listed = "\n\n".join(f"{n}. {one['title']}\n{one['summary']}"
                               for n, one in enumerate(pool, 1))
        try:
            said = await _ask(who, "brief_world", WORLD_SYSTEM, listed, 4000)
        except Exception as exc:
            log.warning("the morning brief could not have the world news picked: %s", exc)
            said = None
        for n in (said or {}).get("picked") or []:
            if isinstance(n, int) and 1 <= n <= len(pool) and pool[n - 1] not in picked:
                picked.append(pool[n - 1])
        if len(picked) >= WORLD_STORIES:
            by = "the most significant, picked from " + str(len(pool)) + " stories"
        else:
            picked = []
    stories = (picked or pool)[:WORLD_STORIES]
    return {"ok": True, "stories": stories, "picked_by": by, "pool": ids}
