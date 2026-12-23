"""Today in history in the morning brief: what Wikipedia says happened on this date, picked
by a model for the person's own topics."""
from __future__ import annotations

import logging
import os
import re
from datetime import date

import httpx

from .settings import HISTORY_TOPICS, TOPIC_NAMES
from .shared import _ask

log = logging.getLogger("rouh.morning_brief")

#: Wikipedia's "On this day", which the month and the day are put after
#: ("/09/30"). No key needed.
HISTORY_FEED = os.environ.get("ROUH_BRIEF_HISTORY_FEED",
                              "https://en.wikipedia.org/api/rest_v1/feed/onthisday/all")

#: Wikipedia's own search and articles, for the person's own topics. No key needed.
WIKI_API = os.environ.get("ROUH_BRIEF_WIKI_API", "https://en.wikipedia.org/w/api.php")

#: Today in history: up to this many events, and as few as belong to the topics.
TOPIC_EVENTS = 8

#: The person's own topics: how many of Wikipedia's articles are read for each,
#: and how many of what is found in them are kept.
CUSTOM_ARTICLES = 4
CUSTOM_FOUND = 6

#: How long the history pool may be, in characters, for the model to read.
POOL_CHARS = 60_000

#: The first words of what the model picking the events is told, which is also
#: how the stand-in for the model knows it (`rouh/testing/fake_model.py`).
HISTORY_ASK = "You pick today in history for a morning brief."

HISTORY_SYSTEM = HISTORY_ASK + f"""

You are given things that happened on today's date in past years, numbered,
each with its year and, in brackets, what kind of thing it is: an event, a
birth, a death, a holiday, or a sentence found in a Wikipedia article about one
of the reader's own topics. After them are the reader's topics.

Pick only what truly belongs to one of the reader's topics, at most
{TOPIC_EVENTS}, and none at all when nothing does: an event that merely
happened on the day is not enough. A sentence found for one of the reader's own
topics belongs to it only when it says something that happened on this date
that is about that topic. Spread the picks across the topics rather than
giving one topic every place, and leave out anything grim with nothing to
learn from it. Order them by how much each mattered, the most significant
first - not by year.

Answer with one JSON object and nothing else:
{{"picked": [{{"n": 12, "topic": "Music"}}, ...]}}, each the number of the thing
and the name of the reader's topic it belongs to, written exactly as the topic
is listed."""

#: How Today in history says the model picked its events.
HISTORY_PICKED = "Picked for your topics from "

#: How each of Wikipedia's lists for the day is named to the model.
KIND_WORDS = {"events": "event", "births": "birth", "deaths": "death", "holidays": "holiday"}


def _year_of(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _day_lists(body: dict) -> dict[str, list[dict]]:
    """Wikipedia's lists for the day, each thing in them as {year, text, link, kind}.

    `events` is its own selection first, then the rest of its events. The link
    is the thing's own article where it names one (a title with a year in it,
    such as "2009 Sumatra earthquakes"), or else the first thing it links to;
    for a birth or a death, the person's. A holiday has no year.
    """
    def one(item, kind) -> dict | None:
        year, text = _year_of(item.get("year")), " ".join(str(item.get("text") or "").split())
        if (year is None and kind != "holidays") or not text:
            return None
        pages = [page for page in item.get("pages") or [] if isinstance(page, dict)]
        if kind in ("births", "deaths"):
            # The person, not the article about the year.
            own = next((page for page in pages
                        if not re.fullmatch(r"(AD[ _])?\d{1,4}([ _]BC)?", str(page.get("title")))),
                       pages[0] if pages else {})
        else:
            own = next((page for page in pages if re.search(r"\d{3,4}", str(page.get("title")))),
                       pages[0] if pages else {})
        link = (((own.get("content_urls") or {}).get("desktop") or {}).get("page") or "")
        return {"year": year, "text": text[:400], "kind": kind,
                "link": link if link.startswith("https://") else ""}

    def all_of(key, kind) -> list[dict]:
        found = [one(item, kind) for item in body.get(key) or [] if isinstance(item, dict)]
        return [item for item in found if item]

    out = {kind: all_of(kind, kind) for kind in ("births", "deaths", "holidays")}
    selected = all_of("selected", "events")
    seen = {item["text"] for item in selected}
    out["events"] = selected + [item for item in all_of("events", "events")
                                if item["text"] not in seen]
    return out


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


async def _found_for(http, topic: str, today: date) -> list[dict]:
    """What Wikipedia's articles say happened on this date about one of the person's own topics.

    Wikipedia is searched for the topic beside the date written either way
    ("October 19" or "19 October"), and each of the first articles it finds is
    read for sentences that give the date with a year after it ("On October
    19, 2011, Apple employees held a private memorial service for Jobs"). Each
    is Wikipedia's own sentence, its year and a link to its article, as
    {year, text, link, kind, topic}; whether it is about the topic is the
    model's to judge (`HISTORY_SYSTEM`). Nothing, rather than an error, when
    Wikipedia cannot be read.
    """
    month, day = today.strftime("%B"), today.day
    said = re.compile(rf"\b(?:{month} {day},?|{day} {month},?)\s+(?:in\s+)?(\d{{3,4}})\b")
    try:
        got = await http.get(WIKI_API, params={
            "action": "query", "list": "search", "format": "json", "srlimit": CUSTOM_ARTICLES,
            "srprop": "", "srsearch": f'"{topic}" ("{month} {day}" OR "{day} {month}")'})
        got.raise_for_status()
        titles = [str(one.get("title") or "") for one in
                  ((got.json().get("query") or {}).get("search") or []) if isinstance(one, dict)]
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        log.warning("the morning brief could not search Wikipedia for %r: %s", topic, exc)
        return []
    out, seen = [], set()
    for title in [one for one in titles if one][:CUSTOM_ARTICLES]:
        try:
            got = await http.get(WIKI_API, params={
                "action": "query", "prop": "extracts", "explaintext": 1, "format": "json",
                "redirects": 1, "titles": title})
            got.raise_for_status()
            pages = (got.json().get("query") or {}).get("pages") or {}
            text = str(next(iter(pages.values()), {}).get("extract") or "")
        except (httpx.HTTPError, ValueError, AttributeError) as exc:
            log.warning("the morning brief could not read %r on Wikipedia: %s", title, exc)
            continue
        link = "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")
        for line in text.splitlines():
            if not line.strip() or line.lstrip().startswith("="):
                continue
            for sentence in _SENTENCE_END.split(line.strip()):
                found = said.search(sentence)
                year = int(found.group(1)) if found else 0
                words = " ".join(sentence.split())
                if not found or year > today.year or words in seen or len(words) < 25:
                    continue
                seen.add(words)
                out.append({"year": year, "text": words[:400], "link": link,
                            "kind": "custom", "topic": topic})
                if len(out) >= CUSTOM_FOUND:
                    return out
    return out


def _chosen(settings: dict) -> dict:
    return {"topics": list(settings.get("topics") or []), "custom": list(settings.get("custom") or [])}


async def _history(http, who, settings: dict, today: date, before: dict | None = None) -> dict:
    """What happened on this date that belongs to the person's topics, most significant first.

    The topics are the ones picked with the gear on the section
    (`HISTORY_TOPICS`, `save_topics`), and topics of the person's own, each
    looked for in Wikipedia's articles (`_found_for`). With none picked there
    are no events, and the page asks for topics instead (`choose`), as Petar
    asked on 19 October 2026 (fr_a1b47c17f8cf: "If I haven't selected a topic,
    I don't get events, instead I get a prompt to select my topic of
    interest"). Otherwise a model reads Wikipedia's "On this day" lists that
    the topics need, and what was found for the person's own, and picks only
    what belongs to a topic, each named with its topic (`HISTORY_SYSTEM`):
    Wikipedia's own words, with its year and a link. As few as belong, and
    none is said so; with no model to ask, nothing is guessed and the page says
    so.

    `before` is the brief made before this one (`make`, its `base`): when it is
    today's and its events were picked for the same topics, they are kept
    exactly as they were (fr_e7c51081dc50).
    """
    chosen = _chosen(settings)
    words = f"{today.day} {today.strftime('%B')}"
    if not chosen["topics"] and not chosen["custom"]:
        return {"ok": True, "choose": True, "events": [], "words": words, **chosen}
    was = (before or {}).get("history") or {}
    if ((before or {}).get("day") == today.isoformat() and was.get("ok")
            and str(was.get("picked_by") or "").startswith(HISTORY_PICKED)
            and was.get("topics") == chosen["topics"] and was.get("custom") == chosen["custom"]):
        return {k: v for k, v in was.items() if k != "source"}
    try:
        got = await http.get(f"{HISTORY_FEED}/{today.month:02d}/{today.day:02d}")
        got.raise_for_status()
        lists = _day_lists(got.json())
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        log.warning("the morning brief could not read today in history: %s", exc)
        return {"ok": False, **chosen,
                "note": "Today in history could not be read from Wikipedia just now."}
    # Each topic reads only the lists it needs; a topic of one's own may be
    # anything, so it reads them all but the holidays.
    kinds = {kind for one in HISTORY_TOPICS if one["id"] in chosen["topics"] for kind in one["kinds"]}
    if chosen["custom"]:
        kinds |= {"events", "births", "deaths"}
    pool, seen = [], set()
    for topic in chosen["custom"]:
        for one in await _found_for(http, topic, today):
            if one["text"] not in seen:
                seen.add(one["text"])
                pool.append(one)
    for kind in ("events", "births", "deaths", "holidays"):
        if kind in kinds:
            pool.extend(one for one in lists.get(kind) or [] if one["text"] not in seen)
    names = [TOPIC_NAMES[one] for one in chosen["topics"]] + chosen["custom"]
    by_name = {name.lower(): name for name in names}
    if not pool:
        return {"ok": True, "events": [], "words": words, **chosen,
                "picked_by": HISTORY_PICKED + "nothing: Wikipedia had nothing for today's date"}
    lines, used = [], 0
    for n, one in enumerate(pool, 1):
        kind = f"found for {one['topic']}" if one["kind"] == "custom" else KIND_WORDS[one["kind"]]
        line = f"{n}. {one['year'] if one['year'] is not None else 'every year'} [{kind}]: {one['text']}"
        used += len(line) + 1
        if used > POOL_CHARS:
            break
        lines.append(line)
    topics_said = "\n".join(f"- {name}" for name in names)
    try:
        said = await _ask(who, "brief_history", HISTORY_SYSTEM,
                          f"On {words}:\n\n" + "\n".join(lines)
                          + f"\n\n=== The reader's topics\n\n{topics_said}", 4000)
    except Exception as exc:
        log.warning("the morning brief could not have today in history picked: %s", exc)
        said = None
    if said is None or not isinstance(said.get("picked"), list):
        return {"ok": False, **chosen, "words": words,
                "note": "The events for your topics could not be picked just now. Update tries again."}
    picked, taken = [], set()
    for one in said["picked"]:
        n = one.get("n") if isinstance(one, dict) else None
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(lines) or n in taken:
            continue
        name = by_name.get(str(one.get("topic") or "").strip().lower())
        if name is None:
            continue
        taken.add(n)
        event = {k: v for k, v in pool[n - 1].items() if k in ("year", "text", "link")}
        picked.append({**event, "topic": name})
        if len(picked) >= TOPIC_EVENTS:
            break
    return {"ok": True, "events": picked, "words": words, **chosen,
            "picked_by": HISTORY_PICKED + f"{len(lines)} things that happened on this date"}
