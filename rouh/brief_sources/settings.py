"""What a person has set for their morning brief, and keeping it.

On or off, the time, the YouTube channels the AI news is read from (each looked up as it is
added) and the topics Today in history is picked for. The place the weather is for is read
from the person's location, never kept here (`weather_place`).
"""
from __future__ import annotations

import html
import json
import os
import re
import time
from datetime import datetime

import httpx

from .. import clock
from .shared import Refused, SECONDS

#: The person's own settings row (`models.UserSetting`) the brief keeps.
SETTING = "morning_brief"

#: What a person's brief is until they change it. No place: the weather is
#: for their location or it says there is none (`weather_place`).
DEFAULTS = {"on": True, "time": "07:00", "place": "", "lat": None, "lon": None}

#: The YouTube channels the AI news is read from until the person names theirs: three
#: public AI channels, the first owner's picks of 29 September 2026. From 20 October to
#: 25 November 2026 a new owner started with none; Petar, 25 November 2026 (task 98, gap
#: G16), kept them as the default for everybody, since they are public channels and the
#: AI news is empty without any (SETUP.md).
CHANNELS: list[dict] = [
    {"name": "Matt Wolfe", "id": "UChpleBmo18P08aKCIgti38g", "handle": "@mreflow"},
    {"name": "Matthew Berman", "id": "UCawZsQWqfGSbCI5yjkdVkTA", "handle": "@matthew_berman"},
    {"name": "The AI Grid", "id": "UCbY9xX3_jW5c2fjlZVBI4cg", "handle": "@TheAiGrid"},
]
MOST_CHANNELS = 8
#: Where a channel is looked up by its handle or its id.
CHANNEL_PAGE = os.environ.get("ROUH_BRIEF_CHANNEL_PAGE", "https://www.youtube.com/")

#: The person's own topics: how many, and how long each.
MOST_CUSTOM = 6
CUSTOM_CHARS = 60

#: The topics Today in history can be picked for, in the order the gear's box
#: lists them (fr_a1b47c17f8cf, 19 October 2026: "a wide array of topics ...
#: birthdays of famous people, historical events, inventions, technology ...
#: and many more"). `kinds` are which of Wikipedia's lists for the day are read
#: for it: its events, the people born and who died on it, and its holidays.
HISTORY_TOPICS = [
    {"id": "births", "name": "Birthdays of famous people", "kinds": ["births"]},
    {"id": "deaths", "name": "Famous people who died", "kinds": ["deaths"]},
    {"id": "events", "name": "Major historical events", "kinds": ["events"]},
    {"id": "inventions", "name": "Inventions and discoveries", "kinds": ["events", "births"]},
    {"id": "technology", "name": "Technology and computing", "kinds": ["events", "births"]},
    {"id": "science", "name": "Science", "kinds": ["events", "births"]},
    {"id": "space", "name": "Space exploration", "kinds": ["events"]},
    {"id": "medicine", "name": "Medicine and health", "kinds": ["events", "births"]},
    {"id": "business", "name": "Business and companies", "kinds": ["events", "births"]},
    {"id": "economy", "name": "Economy and money", "kinds": ["events"]},
    {"id": "politics", "name": "Politics and leaders", "kinds": ["events"]},
    {"id": "wars", "name": "Wars and battles", "kinds": ["events"]},
    {"id": "rights", "name": "Human rights and social change", "kinds": ["events"]},
    {"id": "exploration", "name": "Exploration and travel", "kinds": ["events"]},
    {"id": "transport", "name": "Cars, trains and flight", "kinds": ["events"]},
    {"id": "architecture", "name": "Buildings and architecture", "kinds": ["events"]},
    {"id": "art", "name": "Art and design", "kinds": ["events", "births"]},
    {"id": "music", "name": "Music", "kinds": ["events", "births"]},
    {"id": "film", "name": "Film and television", "kinds": ["events", "births"]},
    {"id": "books", "name": "Books and writers", "kinds": ["events", "births"]},
    {"id": "sport", "name": "Sport", "kinds": ["events", "births"]},
    {"id": "religion", "name": "Religion and philosophy", "kinds": ["events"]},
    {"id": "nature", "name": "Nature and disasters", "kinds": ["events"]},
    {"id": "royalty", "name": "Kings, queens and empires", "kinds": ["events"]},
    {"id": "ancient", "name": "Ancient and medieval history", "kinds": ["events"]},
    {"id": "holidays", "name": "Holidays and observances", "kinds": ["holidays"]},
]
TOPIC_NAMES = {one["id"]: one["name"] for one in HISTORY_TOPICS}

#: What the gear's box offers as examples of a topic of one's own: a person, a
#: company, a field, a place, a band and a sport.
CUSTOM_EXAMPLES = ["Steve Jobs", "Apple", "Artificial intelligence", "Japan",
                   "The Beatles", "Formula 1"]
TIME = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def settings_of(who) -> dict:
    """This person's brief settings, with the defaults filled in."""
    from ..models import UserSetting

    out = dict(DEFAULTS, channels=[dict(one) for one in CHANNELS], topics=[], custom=[])
    if who is None:
        return out
    value = (UserSetting.objects
             .filter(user_id=str(who.user_id), org_id=who.org_id or "", name=SETTING)
             .values_list("value", flat=True).first())
    try:
        held = json.loads(value) if value else {}
    except (TypeError, ValueError):
        held = {}
    if isinstance(held, dict):
        if isinstance(held.get("on"), bool):
            out["on"] = held["on"]
        if TIME.match(str(held.get("time") or "")):
            out["time"] = held["time"]
        if isinstance(held.get("channels"), list):
            out["channels"] = [
                {"name": str(one.get("name") or one["id"])[:80], "id": one["id"],
                 "handle": str(one.get("handle") or "")[:80]}
                for one in held["channels"][:MOST_CHANNELS]
                if isinstance(one, dict) and CHANNEL_ID.match(str(one.get("id") or ""))]
        out["topics"] = [one for one in held.get("topics") or [] if one in TOPIC_NAMES]
        out["custom"] = _custom_list(held.get("custom"))
    out.update(weather_place(who))
    return out


def weather_place(who) -> dict:
    """Where the weather is for: the person's own location, as {place, lat, lon}.

    The one the Location card at the top of Settings keeps (`location.get`).
    Until 30 September 2026 the brief kept a place of its own, typed into a
    "Weather for" box on its Settings card, and never read the location: a city
    was typed there on 29 September, before a trip, the Location card came the
    next day and said another, and the brief went on giving the first city's
    weather (fr_5d364b8f6ed5). That box and that place are gone,
    and whatever an old row still holds under "place" is not read. With no
    location kept, the place is empty and the weather says so (`NO_PLACE`),
    rather than being quietly for somewhere else.

    A report that has grown old (`location.current`) is not where they are:
    on 22 December 2026 the brief gave a place's weather a week after the
    person had left. While their device still keeps that place's time it is
    used, with the day it is from (`as_of`); on another clock it is not used,
    and `old` is the day it was last known.
    """
    from .. import location

    kept = location.get(who)
    if kept is None or _number(kept.get("lat")) is None or _number(kept.get("lon")) is None:
        return {"place": "", "lat": None, "lon": None, "as_of": "", "old": ""}
    lat, lon = float(kept["lat"]), float(kept["lon"])
    # The place is worked out from the point and can be missing; then the
    # point is what it is for, as the Location card itself shows it.
    place = str(kept.get("place") or "").strip()[:120] or f"{lat:.2f}, {lon:.2f}"
    if location.current(kept):
        return {"place": place, "lat": lat, "lon": lon, "as_of": "", "old": ""}
    zone = clock.zone_of(who)
    at = datetime.fromtimestamp(float(kept.get("at") or 0), zone)
    day = f"{at.day} {at.strftime('%B')}"
    if kept.get("zone") != zone.key:
        return {"place": "", "lat": None, "lon": None, "as_of": "", "old": day}
    return {"place": place, "lat": lat, "lon": lon, "as_of": day, "old": ""}


def channel_lines(channels) -> str:
    """The channels as the Settings box shows them: one a line, by handle."""
    return "\n".join(one.get("handle") or CHANNEL_PAGE + "channel/" + one["id"]
                      for one in channels)


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


async def save_settings(who, sent: dict) -> dict:
    """Keep what the Settings card sent: {on, time, channels}. What was kept.

    The channels are a line each, a handle or a link, and each new one is
    looked up on YouTube (`find_channel`) and kept by its id and its own name.
    Refused, with the reason, when the time is not a time or a channel cannot
    be found. A place is not the brief's to keep (`weather_place`), so one
    sent is not read.
    """
    from asgiref.sync import sync_to_async

    held = await sync_to_async(settings_of)(who)
    on = sent.get("on", held["on"])
    if not isinstance(on, bool):
        raise Refused("On or off is yes or no.")
    at = str(sent.get("time", held["time"]) or "").strip()
    if not TIME.match(at):
        raise Refused("The time is a time of day, such as 07:00.")
    kept = {"on": on, "time": at, "channels": held["channels"],
            "topics": held["topics"], "custom": held["custom"]}
    if "channels" in sent:
        kept["channels"] = await _channels_from(sent.get("channels"), held["channels"])
    await sync_to_async(_put)(who, kept)
    return {**kept, **{k: held[k] for k in ("place", "lat", "lon")}}


def _custom_list(sent) -> list[str]:
    """The person's own topics, each one line, tidied, each once, as many as are kept."""
    out, seen = [], set()
    for one in sent if isinstance(sent, list) else []:
        words = " ".join(str(one or "").split())[:CUSTOM_CHARS]
        if words and words.lower() not in seen:
            seen.add(words.lower())
            out.append(words)
    return out[:MOST_CUSTOM]


def _put(who, kept: dict) -> None:
    from ..models import UserSetting

    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(who.user_id), org_id=who.org_id or "", name=SETTING,
                     value=json.dumps(kept, ensure_ascii=False), updated_at=time.time())],
        update_conflicts=True, unique_fields=["user_id", "name"],
        update_fields=["org_id", "value", "updated_at"])


CHANNEL_ID = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
_CHANNEL_IN = re.compile(r"(?:youtube\.com/)?(?:channel/)?(UC[A-Za-z0-9_-]{22})\b")
_HANDLE_IN = re.compile(r"(?:youtube\.com/)?(@[\w.\-]{3,40})")


async def _channels_from(sent, held: list[dict]) -> list[dict]:
    """The channels the Settings box sent, a handle or a link a line, looked up."""
    lines = sent if isinstance(sent, list) else str(sent or "").splitlines()
    lines = [str(line).strip() for line in lines if str(line).strip()]
    if len(lines) > MOST_CHANNELS:
        raise Refused(f"The AI news reads {MOST_CHANNELS} channels at most.")
    known = {}
    for one in held + CHANNELS:
        known.setdefault(one["id"], one)
        if one.get("handle"):
            known.setdefault(one["handle"].lower(), one)
    out, seen = [], set()
    for line in lines:
        by_id, by_handle = _CHANNEL_IN.search(line), _HANDLE_IN.search(line)
        key = by_id.group(1) if by_id else by_handle.group(1).lower() if by_handle else ""
        if not key:
            raise Refused(f"{line[:60]!r} is not a YouTube channel. Give its @handle, such "
                          "as @mreflow, or its link.")
        found = known.get(key) or await find_channel(by_id.group(1) if by_id
                                                     else by_handle.group(1))
        if found["id"] not in seen:
            seen.add(found["id"])
            out.append(found)
    return out


async def find_channel(which: str) -> dict:
    """A YouTube channel by its handle ("@mreflow") or its id, as {name, id, handle}."""
    from .. import youtube

    path = which if which.startswith("@") else "channel/" + which
    try:
        async with httpx.AsyncClient(timeout=SECONDS, follow_redirects=True,
                                     headers={"User-Agent": youtube.USER_AGENT,
                                              "Accept-Language": "en-US,en;q=0.9"},
                                     cookies=youtube.CONSENT_COOKIES) as http:
            got = await http.get(CHANNEL_PAGE + path)
    except httpx.HTTPError:
        raise Refused("YouTube could not be reached just now to look the channels up. "
                      "Try again in a moment.")
    found = re.search(r'"externalId":"(UC[A-Za-z0-9_-]{22})"', got.text)
    if got.status_code == 404 or not found:
        raise Refused(f"No YouTube channel {which} was found.")
    name = re.search(r'<meta property="og:title" content="([^"]*)"', got.text)
    handle = re.search(r'"vanityChannelUrl":"https?://www\.youtube\.com/(@[^"]+)"', got.text)
    return {"name": html.unescape(name.group(1)) if name else which, "id": found.group(1),
            "handle": handle.group(1) if handle else (which if which.startswith("@") else "")}
