"""The AI news in the morning brief: the new videos of the person's YouTube channels since
the last brief, their captions condensed by a model into a few items."""
from __future__ import annotations

import asyncio
import logging
import os
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime

from .shared import _ask, _text

log = logging.getLogger("rouh.morning_brief")

#: A channel's newest videos, as YouTube's own feed of them. No key needed.
CHANNEL_FEED = os.environ.get("ROUH_BRIEF_CHANNEL_FEED",
                              "https://www.youtube.com/feeds/videos.xml")

#: The AI news: how many items, how many new videos a channel gives at most,
#: how much of each transcript the model reads, and how far back "since the
#: last brief" may reach (a day at least, three at most, two with no last one).
AI_ITEMS = (3, 5)
VIDEOS_A_CHANNEL = 2
TRANSCRIPT_CHARS = 24_000
SINCE_LEAST, SINCE_MOST, SINCE_FIRST = 24 * 3600, 72 * 3600, 48 * 3600

#: The first words of what the model condensing the videos is told, which is
#: also how the stand-in for the model knows it (`rouh/testing/fake_model.py`).
AI_ASK = "You write the AI news for a morning brief."

AI_SYSTEM = AI_ASK + f"""

You are given the transcripts of the newest videos from YouTube channels about
AI that the reader follows, each numbered, with its channel and title. Condense
them into {AI_ITEMS[0]} to {AI_ITEMS[1]} items of news: distinct developments -
a new model, a product, a research result, a deal, a policy - not one item per
video. When several videos cover the same thing, make it one item and credit
the video that covers it best. Leave out sponsor reads, channel housekeeping
and speculation with nothing new in it. Rank the items by how much they matter.

Each item has a headline of at most twelve words, a summary of one to three
plain sentences with the concrete facts (names, numbers, what changed), and
the number of the video it came from.

Answer with one JSON object and nothing else:
{{"items": [{{"headline": "...", "summary": "...", "video": n}}]}}"""

#: What the model is told when only some of the videos are new: the items
#: already written for the others stay as they are, and it writes the new ones.
AI_MORE_SYSTEM = AI_ASK + """

Some of the reader's newest videos were condensed into the brief already, and
those items stay exactly as they are; their headlines come first, under
"Already in the brief". You are given the transcripts of the videos that are
new since, each numbered, with its channel and title. Write items only for what
is new in these videos: 1 to 3 items of news, distinct developments - a new
model, a product, a research result, a deal, a policy - and nothing that is
already in the brief. Leave out sponsor reads, channel housekeeping and
speculation with nothing new in it. Rank the items by how much they matter.

Each item has a headline of at most twelve words, a summary of one to three
plain sentences with the concrete facts (names, numbers, what changed), and
the number of the video it came from.

Answer with one JSON object and nothing else:
{"items": [{"headline": "...", "summary": "...", "video": n}]}. When there
is nothing new worth an item, answer {"items": []}."""

#: The most items the new videos add to the ones kept, and the most there are.
AI_MORE_ITEMS, AI_MOST_ITEMS = 3, 8


def _feed_videos(feed: str, channel: dict, since: float) -> list[dict]:
    """A channel's new videos out of its feed, newest first, Shorts left out."""
    atom = "{http://www.w3.org/2005/Atom}"
    out = []
    for entry in ET.fromstring(feed).iter(atom + "entry"):
        link = entry.find(atom + "link")
        href = link.get("href", "") if link is not None else ""
        if "/shorts/" in href or "watch?v=" not in href:
            continue
        stamp = _text(entry, atom + "published")
        try:
            at = datetime.fromisoformat(stamp).timestamp()
        except ValueError:
            continue
        if at < since:
            continue
        out.append({"id": href.split("watch?v=")[1][:11], "title": " ".join(_text(entry, atom + "title").split()),
                    "channel": channel["name"], "link": href, "at": at})
    out.sort(key=lambda one: -one["at"])
    return out[:VIDEOS_A_CHANNEL]


async def _channel(http, channel: dict, since: float) -> list[dict]:
    got = await http.get(CHANNEL_FEED, params={"channel_id": channel["id"]})
    got.raise_for_status()
    return _feed_videos(got.text, channel, since)


async def _transcript(video: dict, store) -> str:
    from .. import youtube

    found = await youtube.fetch_transcript(video["id"], store=store, use_browser=False)
    return found.text


def _since(who, today: date, zone) -> float:
    """Where "new" starts for the videos: the last brief before today, in bounds."""
    from ..models import MorningBrief

    now = time.time()
    last = (MorningBrief.objects
            .filter(user_id=str(who.user_id), org_id=who.org_id or "", day__lt=today.isoformat())
            .order_by("-day").values_list("made_at", flat=True).first())
    if not last:
        return now - SINCE_FIRST
    return min(max(float(last), now - SINCE_MOST), now - SINCE_LEAST)


def _since_words(since: float, zone) -> str:
    at = datetime.fromtimestamp(since, zone)
    return f"{at.strftime('%A')} {at.strftime('%H:%M')}"


def _names(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


async def _ai(http, who, channels: list[dict], since: float, zone, before: dict | None) -> dict:
    """What the person's own AI channels on YouTube said since the last brief.

    Each channel's new videos (Shorts left out) since `since`, each video's
    captions, and one model reading them all into three to five items
    (`AI_SYSTEM`), each with the channel and a link to its video.

    `before` is the brief made before this one (`make`, its `base`). An item it has for a
    video that is still among the new ones is kept exactly as it was, and the
    model is asked only about videos it had not read (`AI_MORE_SYSTEM`), so
    the same videos are never condensed twice (fr_e7c51081dc50). Captions are
    kept in Rouh's database with every other transcript (`rouh/youtube_store.py`),
    so a video already read is not fetched again either.
    """
    out = {"ok": True, "items": [], "videos": [], "notes": [],
           "channels": [one["name"] for one in channels], "since": since,
           "since_words": _since_words(since, zone)}
    if not channels:
        return {**out, "ok": False, "note": "No YouTube channels are chosen for the AI news. "
                                            "Add them in Settings, under Morning brief."}
    found = await asyncio.gather(*(_channel(http, one, since) for one in channels),
                                 return_exceptions=True)
    videos, unread = [], []
    for channel, got in zip(channels, found):
        if isinstance(got, BaseException):
            log.warning("the morning brief could not read %s's videos: %s", channel["name"], got)
            unread.append(channel["name"])
        else:
            videos += got
    if unread:
        out["notes"].append(f"{_names(unread)} could not be read on YouTube just now.")
    if len(unread) == len(channels):
        return {**out, "ok": False, "note": "YouTube could not be reached just now, so there "
                                            "is no AI news from your channels."}
    if not videos:
        return {**out, "ok": False,
                "note": f"No new videos from {_names(out['channels'])} since "
                        f"{out['since_words']}."}
    from .. import youtube_store

    store = youtube_store.Store.of(who)
    said = await asyncio.gather(*(_transcript(one, store) for one in videos), return_exceptions=True)
    heard = []
    for video, text in zip(videos, said):
        video = {k: video[k] for k in ("id", "title", "channel", "link", "at")}
        video["transcript"] = not isinstance(text, BaseException) and bool(text)
        out["videos"].append(video)
        if video["transcript"]:
            heard.append((video, text))
        else:
            log.warning("the morning brief could not fetch the transcript of %s: %s",
                        video["id"], text)
    if not heard:
        return {**out, "ok": False,
                "note": "The transcripts of the new videos could not be fetched, so they "
                        "could not be condensed. Here they are to watch."}
    if len(heard) < len(videos):
        missed = len(videos) - len(heard)
        out["notes"].append(f"{missed} of the {len(videos)} new videos had no transcript to "
                            "read, so " + ("it is" if missed == 1 else "they are")
                            + " only listed below.")
    ids = sorted(video["id"] for video, _text_ in heard)
    kept = (before or {}).get("ai") or {}
    links = {video["link"] for video, _text_ in heard}
    held = [one for one in kept.get("items") or [] if one.get("link") in links]
    read_then = set(kept.get("heard") or []) if held else set()
    fresh = [(video, text) for video, text in heard if video["id"] not in read_then]
    if held and not fresh:
        return {**out, "items": held, "heard": ids}
    if held:
        # Only the new videos are read by the model; what it wrote is added.
        already = "\n".join(f"- {one['headline']}" for one in held)
        listed = f"=== Already in the brief\n{already}\n\n" + "\n\n".join(
            f"=== Video {n}: {video['channel']} - {video['title']}\n{text[:TRANSCRIPT_CHARS]}"
            for n, (video, text) in enumerate(fresh, 1))
        try:
            answer = await _ask(who, "brief_ai", AI_MORE_SYSTEM, listed, 16000)
        except Exception as exc:
            log.warning("the morning brief could not have the new videos condensed: %s", exc)
            answer = None
        added = _ai_items(answer, fresh)[:AI_MORE_ITEMS]
        if answer is None:
            out["notes"].append("The newest videos could not be condensed just now, so they "
                                "are only listed below.")
        # Only what was read is counted as read: a video that could not be
        # condensed now is asked about again next time.
        done = sorted(read_then & set(ids)) if answer is None else ids
        return {**out, "items": (held + added)[:AI_MOST_ITEMS], "heard": done}
    listed = "\n\n".join(
        f"=== Video {n}: {video['channel']} - {video['title']}\n{text[:TRANSCRIPT_CHARS]}"
        for n, (video, text) in enumerate(heard, 1))
    try:
        answer = await _ask(who, "brief_ai", AI_SYSTEM, listed, 16000)
    except Exception as exc:
        log.warning("the morning brief could not have the videos condensed: %s", exc)
        return {**out, "ok": False, "note": "The videos could not be condensed just now. "
                                            "Here they are to watch.", "heard": ids}
    if answer is None:
        return {**out, "ok": False, "note": "No model could be asked to condense the videos. "
                                            "Here they are to watch.", "heard": ids}
    items = _ai_items(answer, heard)[:AI_ITEMS[1]]
    if not items:
        return {**out, "ok": False, "note": "The videos could not be condensed just now. "
                                            "Here they are to watch.", "heard": ids}
    return {**out, "items": items, "heard": ids}


def _ai_items(answer: dict | None, heard: list[tuple[dict, str]]) -> list[dict]:
    """The model's items, each tied to the video it names by its number in `heard`."""
    items = []
    for one in (answer or {}).get("items") or []:
        n = one.get("video") if isinstance(one, dict) else None
        headline = " ".join(str((one or {}).get("headline") or "").split())[:160]
        if not (isinstance(n, int) and 1 <= n <= len(heard) and headline):
            continue
        video = heard[n - 1][0]
        items.append({"headline": headline,
                      "summary": " ".join(str(one.get("summary") or "").split())[:700],
                      "channel": video["channel"], "title": video["title"],
                      "link": video["link"]})
    return items
