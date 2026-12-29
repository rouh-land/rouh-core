"""The morning brief: one short page to start the day with, made every morning.

Petar, 29 September 2026 (fr_c01a16e51a05): "Make a morning brief please. Do
the best you can with the tools you have. ... Calendar is primary importance.
Maybe news. YouTube. On ai? Important piece of world news. Weather. Whatever
else you could think of. Figure out where I will get it. Link in telegram to
html page? Can I get through it on the sidebar? Options in settings?"

And the same day, once he had read the first one (fr_a2b5a77d76b3): "Move the
weather on top. I only need two days calendar - today and tomorrow. For world
news make those 3 pieces, the most significant. For ai news, please scan
YouTube videos from my favorite channels: Matt wolf, Matthew berman, the ai
grid. Transcribe and then crunch for 3 -5 items".

So it is, in this order:

1. **Weather** - today where the person is, from Open-Meteo, which needs no
   key. The place is the person's shared location; with none, the weather says so.
2. **Calendar** - today and tomorrow, and nothing further out. Read from the
   person's own Google account, every calendar it can see
   (`google_api.Calendar.events`), exactly as "what do I have tomorrow" is. A
   day with nothing on it still says so, so nothing looks missed.
3. **World** - three stories from BBC News' world feed: the three a model
   reading the whole feed judges the most significant of the day, or the
   newsroom's own first three when no model can be asked (`_world`).
4. **AI** - what the person's own YouTube channels said since the last brief
   (Matt Wolfe, Matthew Berman and The AI Grid until changed): each new
   video's captions (`rouh/youtube.py`) read by a model and condensed into
   three to five items, each naming its channel and linking to its video
   (`_ai`). A channel with nothing new is left out without a word.
5. **Inbox** and **reminders** - how much unread mail came in overnight and
   from whom, and what Rouh was asked to say or do yesterday, today and
   tomorrow, today the one made most of, as Birthdays are (`_reminders`).
6. **Today in history** - last, as Petar asked on 30 September 2026
   (fr_05fbc0c5754b): "'Today in history,' picked for your interests (Ordered
   by decreasing significance)", and since 19 October 2026 (fr_a1b47c17f8cf:
   "It is fairly uninteresting to me ... it needs to be targeted") for the
   topics the person picks with the gear at the right of the section's
   heading (`HISTORY_TOPICS`), and topics of their own such as "Steve Jobs",
   each looked for in Wikipedia's articles (`_found_for`). Up to eight things
   that happened on this date, out of Wikipedia's "On this day" (`_history`),
   each picked by a model only when it belongs to one of the topics, named
   with it and ordered most significant first. With no topics picked there
   are no events, only a line asking for them (`save_topics`).
7. **Report** - drawn right after the reminders: what ran while the person
   slept, as Petar asked on 5 October 2026: first one plain paragraph about last night's Synapse attempt (the
   idea, whether it worked, which measures moved and by how much, whether it
   was kept, and any decision that is his, with its options), or that it
   failed or did not start; then everything else scheduled that ran since the
   last brief, each with what it found or did, left out when nothing ran
   (`_report`, read again every time the page opens, `report_again`). Since
   18 October 2026 what is about Rouh and repeats - the nightly runs - is in
   neither Clockwork nor the Report: Petar sees it in his notifications.
8. **Birthdays** - right before the doodle, as Petar asked on 30 September
   2026 (fr_d3ea4a374d50): yesterday's, today's and tomorrow's, from his
   contacts and the birthdays on his calendars, each person once
   (`rouh/birthdays.py`). A calendar birthday with no contact behind it can be
   linked to one from the page, and reads as that contact from then on. Under
   each day's birthdays is whose name day it is (`rouh/name_days.py`),
   as he asked on 27 December 2026.
9. **Needs you in Slack** - drawn right after the mail, as Petar asked on 16 October 2026: what
   waits on him in Slack since the last brief, each line who, where, a few words of what they
   asked, how long it has waited and a link to it in Slack (`rouh/slack_brief.py`). Only what he
   must act on, judged by a model; anything he has answered or reacted to since is dropped, again
   every time the page opens (`slack_brief.again`). With nothing waiting, or no Slack of his,
   there is no section.
10. **Dad joke** - right after the doodle, as Petar asked on 20 October
   2026 (fr_6fb4aad2f62c): "do not invent jokes, get them from somewhere.
   preferably rated high, rather than random." One joke from Reddit's
   r/dadjokes, the highest voted of the week that the person was not shown in
   the last `JOKE_DAYS` days, word for word, setup and punchline, with a link
   to the post (`_joke`). It is the same all day, and with Reddit not
   answering there is no section.

The weather, the calendar, the inbox and the reminders are what their source
said, with no model in between. The world stories and the events in history
are their source's own words, only picked by a model; the AI items are a model's
words, each tied to the video it came from. A section whose source cannot be
reached says so in a line (`note`) and the rest of the brief is made
regardless.

**Where it is.** The page is the Morning brief row in the sidebar, at
`/brief` (`briefpage.js`), which shows the newest brief there is at once and
never makes one by being opened (fr_e7c51081dc50, 9 October 2026: "anytime I
visit that page I see the last generated routine"); before seven that is
yesterday's, and the page says so. Update makes today's, doing again only the
work whose inputs are new since the brief before it (`make`). **When.** Every morning at the person's time (07:00 until changed, on
their own clock), `Mornings` makes it afresh and, for the person whose phone
the Telegram bot reaches (`telegram.phone_owner`), sends a few lines and the
link. Both are settings of the person's own, on the Settings page under
Morning brief: on or off, the time, and the YouTube channels. The place the
weather is for is not one of them: it is wherever the Location card at the
top of Settings says the person is (`rouh/location.py`), so there is one
place in Rouh and not two (`weather_place`).

**Whose.** A brief is one person's: every row carries `user_id` and `org_id`
and every query names both (`AGENTS.md`, "Whose data is it").

**Opening it.** The page is answered from what is kept and what the last reading found; every part
that is read again as it opens is read beside the answer, not before it (`rouh/brief_live.py`).

**In the code.** This module makes the day's brief (`make`), sends it at its time (`Mornings`)
and is what the rest of Rouh imports. Each source, the person's settings and the kept days
are in modules of their own, in `rouh/brief_sources/`, and their names are here too.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import date, datetime, timedelta

from . import birthdays, clock, slack_brief
from .brief_sources.ai_news import (
    _ai, AI_ASK, AI_ITEMS, AI_MORE_ITEMS, AI_MORE_SYSTEM, AI_MOST_ITEMS, AI_SYSTEM, CHANNEL_FEED,
    _since, SINCE_FIRST, SINCE_LEAST, SINCE_MOST, TRANSCRIPT_CHARS, VIDEOS_A_CHANNEL,
)
from .brief_sources.calendar import (
    answer_event, ANSWERS, event_details, _event_ids, event_silos, event_whole, MOST_A_DAY,
    MOST_DESCRIPTION, MOST_GUESTS, _services,
)
from .brief_sources.days import DAY, _keep, kept, kept_day, latest, MOST_PAST, past, _put_part, SHAPE
from .brief_sources.history import (
    CUSTOM_ARTICLES, CUSTOM_FOUND, _history, HISTORY_ASK, HISTORY_FEED, HISTORY_PICKED,
    HISTORY_SYSTEM, KIND_WORDS, POOL_CHARS, TOPIC_EVENTS, WIKI_API,
)
from .brief_sources.joke import _joke, JOKE_CHARS, JOKE_CRUDE, JOKE_DAYS, JOKE_FEED, JOKE_SPANS, jokes
from .brief_sources.mail import _mail
from .brief_sources.raises import (
    _calendar_and_raises, drop_stale_raises, keep_raise, raise_kept, redo_raise, replace_raise,
)
from .brief_sources.refresh import (
    birthdays_again, calendar_again, reminders_now, report_again, weather_again,
)
from .brief_sources.reminders import _reminders
from .brief_sources.report import _report, _report_since, REPORT_SLACK
from .brief_sources.settings import (
    CHANNEL_ID, channel_lines, CHANNEL_PAGE, CHANNELS, CUSTOM_CHARS, CUSTOM_EXAMPLES, _custom_list,
    DEFAULTS, find_channel, HISTORY_TOPICS, MOST_CHANNELS, MOST_CUSTOM, _put, save_settings,
    SETTING, settings_of, TIME, TOPIC_NAMES, weather_place,
)
from .brief_sources.shared import _ask, _google_trouble, _http, MODEL_SECONDS, Refused, SECONDS, SOURCES
from .brief_sources.weather import NO_PLACE, OLD_PLACE, _weather, weather_moved, WEATHER_URL, WEATHER_WORDS
from .brief_sources.world import (
    headlines, NEWSROOM, _world, WORLD_ASK, WORLD_FEED, WORLD_POOL, WORLD_STORIES, WORLD_SYSTEM,
)

log = logging.getLogger("rouh.morning_brief")

#: How late a brief that could not go at its time (Rouh was down, or being
#: deployed) is still worth sending. After that it waits for Update.
LATE = 3 * 3600


async def save_topics(who, sent: dict, *, day: str = "") -> dict:
    """Keep the topics Today in history is picked for: {topics, custom}.

    `topics` are ids of `HISTORY_TOPICS` and `custom` the person's own, such
    as "Steve Jobs". When `day` is the day of a brief the person has, its Today
    in history is picked again for them at once and put into it, so the box
    the topics were chosen in shows what they give. What was kept, and that
    part when there is one.
    """
    from asgiref.sync import sync_to_async

    topics, custom = sent.get("topics"), sent.get("custom")
    if not isinstance(topics, list) or not isinstance(custom, list):
        raise Refused("The topics are a list, and so are your own.")
    unknown = [str(one) for one in topics if one not in TOPIC_NAMES]
    if unknown:
        raise Refused(f"{unknown[0][:40]!r} is not one of the topics.")
    if len(custom) > MOST_CUSTOM:
        raise Refused(f"You can keep {MOST_CUSTOM} topics of your own at most.")
    held = await sync_to_async(settings_of)(who)
    held_row = {k: held[k] for k in ("on", "time", "channels")}
    held_row["topics"] = [one["id"] for one in HISTORY_TOPICS if one["id"] in topics]
    held_row["custom"] = _custom_list(custom)
    await sync_to_async(_put)(who, held_row)
    out = {"topics": held_row["topics"], "custom": held_row["custom"]}
    brief = await sync_to_async(kept)(who, day) if day else None
    if brief is not None:
        settings = {**held, **out}
        on = date.fromisoformat(brief["day"])
        async with _http() as http:
            try:
                part = await _history(http, who, settings, on)
            except Exception:
                log.exception("the morning brief's history failed")
                part = {"ok": False, "note": "The history part of the brief could not be made."}
        part["source"] = SOURCES["history"]
        await sync_to_async(_put_part)(who, brief["day"], "history", part)
        out["history"] = part
    return out


def _first_name(who) -> str:
    """What the page calls the person, by the welcome's own rule ("Hello, Alex")."""
    from .models import User
    from .web.views import _greeting_name

    user = User.objects.filter(pk=who.user_id, org_id=who.org_id).first()
    return _greeting_name(user) if user else ""


#: The parts an Update says changed or not, in the order the page draws them,
#: and how each is named. The reminders and the Report are left out: they are
#: read afresh every time the page opens, so they are never behind.
CHANGES = {"weather": "Weather", "calendar": "Calendar", "slack": "Slack", "world": "World News",
           "ai": "AI", "history": "Today in history", "birthdays": "Birthdays"}

#: What of the weather is the day's forecast, which is what an Update says
#: changed; the reading of the moment (now, feels like, wind) always moves.
WEATHER_DAY = ("ok", "place", "words", "high", "low", "rain", "sunrise", "sunset", "note")


def _changed(before: dict, parts: dict) -> list[str]:
    """Which of `CHANGES` came out other than they were in `before`."""
    def what(key, part):
        part = dict(part or {})
        part.pop("source", None)
        if key == "weather":
            part = {k: part.get(k) for k in WEATHER_DAY}
        if key == "slack":
            # The lines by what waits, not by the verdicts kept to reuse.
            part = [(one.get("key"), one.get("ts")) for one in part.get("items") or []]
        elif key == "ai":
            # The videos by their own ids: an item is what changes the news.
            part = {**{k: part.get(k) for k in ("ok", "items", "note", "notes")},
                    "videos": [one.get("id") for one in part.get("videos") or []]}
        return json.dumps(part, sort_keys=True, ensure_ascii=False, default=str)

    return [key for key in CHANGES if what(key, before.get(key)) != what(key, parts.get(key))]


async def make(who, *, google=None, zone=None, scheduled: bool = False) -> dict:
    """Today's brief for this person, made now, kept, and handed back.

    `google` turns an identity into its Google services (`GoogleClients.for_user`),
    or is None where Google is not set up at all. `zone` is the clock of the
    page asking for it (`zone_for_page`); without one it is the person's last
    known clock, which is what the morning loop has.

    Every part is read again from its source, and the work a model does is
    only done again for what is new since the brief made before this one
    (`make`, its `base`): a meeting already worked out, world news with no story that
    was not there then, videos already condensed and today's history are all
    kept exactly as they were (fr_e7c51081dc50, 9 October 2026: "We don't want
    to generate new content that replaces the old content on the same thing").

    Pressed as Update on a brief already made today, it keeps the time that
    brief was made, and says when it was updated and which parts changed
    (`update`). `scheduled` is the morning loop's: that is the day's brief
    proper, said to be made at its own time.
    """
    from asgiref.sync import sync_to_async

    settings = await sync_to_async(settings_of)(who)
    zone = zone or clock.zone_of(who)
    with clock.person(who, zone):
        today = datetime.now(zone).date()
        before = await sync_to_async(kept)(who, today.isoformat())
        if before is not None and before.get("shape") != SHAPE:
            before = None
        base = before or await sync_to_async(latest)(who)
        since = await sync_to_async(_since)(who, today, zone)
        report_since = await sync_to_async(_report_since)(who, today)
        services = google(who) if google is not None else None
        async with _http() as http:
            (weather, calendar, world, ai, mail, due, history,
             bdays, report, waiting, joke) = await asyncio.gather(
                _weather(http, settings, zone),
                _calendar_and_raises(who, services, today, zone, (base or {}).get("calendar")),
                _world(http, who, (base or {}).get("world")),
                _ai(http, who, settings["channels"], since, zone, base),
                _mail(services), sync_to_async(_reminders)(who, zone),
                _history(http, who, settings, today, base),
                birthdays.make(who, services, today, zone),
                sync_to_async(_report)(who, report_since, zone),
                slack_brief.make(who, report_since, base),
                _joke(http, who, today, before), return_exceptions=True)
    parts = {}
    # What waits on him in Slack is there only when something does (`rouh/slack_brief.py`).
    if isinstance(waiting, BaseException):
        log.error("the morning brief's slack failed", exc_info=waiting)
    elif waiting is not None:
        waiting["source"] = waiting.get("workspace") or "Slack"
        parts["slack"] = waiting
    # So is the dad joke: a joke from r/dadjokes, or no section at all (`_joke`).
    if isinstance(joke, BaseException):
        log.error("the morning brief's joke failed", exc_info=joke)
    elif joke is not None:
        joke["source"] = SOURCES["joke"]
        parts["joke"] = joke
    for key, got in zip(("weather", "calendar", "world", "ai", "mail", "reminders", "history",
                         "birthdays", "report"),
                        (weather, calendar, world, ai, mail, due, history, bdays, report)):
        if isinstance(got, BaseException):
            log.error("the morning brief's %s failed", key, exc_info=got)
            got = {"ok": False, "note": f"The {key} part of the brief could not be made."}
        got["source"] = SOURCES[key]
        parts[key] = got
    now = time.time()
    brief = {"shape": SHAPE, "day": today.isoformat(),
             "day_words": f"{today.strftime('%A')} {today.day} {today.strftime('%B')}",
             "made_at": now, "zone": zone.key,
             "name": await sync_to_async(_first_name)(who),
             "settings": {k: settings[k] for k in ("on", "time", "place")},
             **parts}
    if before is not None and not scheduled:
        brief["made_at"] = before.get("made_at") or now
        brief["updated_at"] = now
        brief["update"] = {"at": now, "since": before.get("updated_at") or before.get("made_at"),
                           "changed": _changed(before, parts)}
    await sync_to_async(_keep)(who, brief)
    return brief


def today_of(who, zone=None) -> str:
    return datetime.now(zone or clock.zone_of(who)).date().isoformat()


def zone_for_page(who, name):
    """The clock a brief page is on, from the `X-Time-Zone` it sent, or None.

    Every time in the brief is read on one clock, and it has to be the clock of
    the device it is read on, because that is the clock the person's calendar
    shows them there. The person's own last known clock (`clock.zone_of`) is
    whichever of their devices spoke last: on 29 September 2026, on a trip, the
    person's phone said one zone and another tab kept saying a zone hours
    away, and the brief made on the tab's clock put every event hours off on
    the phone (fr_294ce26939e7). So the page's own
    wins, and is kept as the person's (`clock.remember`) like every page's is.
    """
    zone = clock.zone_named(name)
    if zone is not None:
        clock.remember(who, zone.key)
    return zone


def phone_text(brief: dict, link: str) -> str:
    """A few lines for Telegram: the day, the weather, the first thing on it, the link."""
    short, more = notice_lines(brief)
    lines = [f"☀️ Your morning brief, {brief['day_words']}", *short, *more]
    if link:
        lines.append(link)
    return "\n".join(lines)


def notice_lines(brief: dict) -> tuple[list[str], list[str]]:
    """The brief's lines under its title, as a notice's short version and its details.

    The short version is the day at a glance - the weather and the calendar - and the details
    are the rest: the first world story, Synapse's night and the decisions it ran into (Petar,
    28 November 2026: a short version shown whole, and the details by expanding)."""
    short: list[str] = []
    more: list[str] = []
    weather = brief.get("weather") or {}
    if weather.get("ok"):
        place = weather["place"].split(",")[0] + (f" (as of {weather['as_of']})" if weather.get("as_of") else "")
        rain = f", rain likely from {weather['rain_from']}" if weather.get("rain_from") else ""
        short.append(f"{weather['picture']} {place} {weather['low']}-{weather['high']}°, "
                     f"{weather['words'].lower()}{rain}")
    elif weather.get("no_place"):
        short.append("🌡️ No weather: Rouh does not know where you are today." if weather.get("old")
                     else "🌡️ No weather: no location is set in Settings.")
    cal = brief.get("calendar") or {}
    if cal.get("ok"):
        timed = [one for one in cal.get("today") or [] if not one["all_day"]]
        count = len(cal.get("today") or [])
        if not count:
            short.append("📅 Nothing on your calendar today.")
        elif timed:
            short.append(f"📅 {count} today, first at {timed[0]['start']}: {timed[0]['title']}")
        else:
            short.append(f"📅 Today: {cal['today'][0]['title']}")
    world = brief.get("world") or {}
    if world.get("ok") and world.get("stories"):
        more.append(f"📰 {world['stories'][0]['title']}")
    mem = (brief.get("report") or {}).get("memory") or {}
    if mem.get("failing") or mem.get("recovered"):
        parts = [f"{one['title']}: {one['why']}" for one in mem.get("failing") or []]
        if mem.get("recovered"):
            parts.append("failed in the night and came right: " + ", ".join(mem["recovered"]))
        more.insert(0, "⚠️ Memory: " + "; ".join(parts)[:300])
    synapse = (brief.get("report") or {}).get("synapse") or {}
    if synapse.get("outcome_words"):
        idea = synapse.get("idea") or ""
        more.append(f"🧪 Synapse last night: {synapse['outcome_words']}"
                    + (f", {idea[:1].lower() + idea[1:80]}" if idea else ""))
    for one in (brief.get("report") or {}).get("ran") or []:
        d = one.get("decision") or {}
        if d.get("number"):
            more.append(f"🌙 Decision {d['number']}: {d['title'][:90]}. "
                        + " or ".join(o["label"] for o in d.get("options") or []) + "?")
    if not short and more:
        short.append(more.pop(0))
    return short, more


class Mornings:
    """The loop that makes each person's brief at their time, and sends the link.

    It wakes once a minute. A person whose brief is on, whose time has come on
    their own clock and whose brief today has not yet been made at its time
    (`sent_at`) gets one made afresh; the person whose phone the bot reaches
    also gets it on Telegram. `sent_at` is written either way, so a restart,
    or a deploy at five past seven, never makes it twice; a brief missed by
    more than `LATE` waits for Update instead of arriving at lunch. It is made
    like Update makes it (`make`): a meeting, a video or a world story already
    worked out for the brief before is kept as it was.
    """

    def __init__(self, *, tenancy, telegram, public_url: str, google=None,
                 mailboxes=None) -> None:
        self.tenancy = tenancy
        #: The read-only mailboxes' round trip (`rouh/mailboxes.py`): each
        #: person's are looked at as their brief is made, so Waiting on others
        #: is there the moment the page opens (`rouh/ghosts.py`).
        self.mailboxes = mailboxes
        self.telegram = telegram
        self.public_url = (public_url or "").rstrip("/")
        self.google = google
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.get_running_loop().create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None

    async def _run(self) -> None:
        await asyncio.sleep(20)
        while True:
            try:
                await self.beat()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("the morning brief's beat failed")
            await asyncio.sleep(60)

    def link(self) -> str:
        from . import addressing

        return self.public_url + addressing.BRIEF if self.public_url else ""

    def _due(self) -> list:
        """Everybody whose brief is due now and has not gone yet today."""
        from .models import MorningBrief, User

        out = []
        for user in User.objects.filter(is_active=True, is_guest=False).exclude(org_id=""):
            who = self.tenancy.identity_of(str(user.pk))
            if who is None:
                continue
            settings = settings_of(who)
            if not settings["on"]:
                continue
            zone = clock.zone_of(who)
            now = datetime.now(zone)
            hour, minute = (int(part) for part in settings["time"].split(":"))
            at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if not (at <= now < at + timedelta(seconds=LATE)):
                continue
            went = (MorningBrief.objects
                    .filter(user_id=who.user_id, org_id=who.org_id, day=now.date().isoformat(),
                            sent_at__isnull=False).exists())
            if not went:
                out.append(who)
        return out

    async def beat(self) -> list[str]:
        """One look at the clock. The ids of the people whose brief was made."""
        from asgiref.sync import sync_to_async

        made = []
        for who in await sync_to_async(self._due)():
            began = time.monotonic()
            brief = await make(who, google=self.google, scheduled=True)
            from . import events

            events.emit("schedule.ran", who=who, actor="rouh", source="scheduler",
                        object_type="work", object_id="morning brief",
                        duration_ms=(time.monotonic() - began) * 1000, props={"outcome": "done"})
            if self.mailboxes is not None:
                from . import ghosts
                from .config import config

                try:
                    await ghosts.refresh_all(who, self.mailboxes, config)
                except Exception:
                    log.exception("the ghost list could not be looked at for %s", who.user_id)
            # And what the page reads again as it opens, so it is there at the first opening.
            from . import brief_live
            from .config import config as settings

            try:
                await brief_live.after_making(who, brief, google=self.google, root=settings.assistant_repo)
            except Exception:
                log.exception("the brief's live parts could not be read for %s", who.user_id)
            sent = await self._phone(who, brief)
            await sync_to_async(self._mark)(who, brief["day"])
            log.info("made the morning brief for %s%s", who.user_id,
                     " and sent the link to the phone" if sent else "")
            made.append(who.user_id)
        return made

    async def _phone(self, who, brief: dict) -> bool:
        """The brief's few lines and its link: a notice on the person's screen, which goes to
        their phone if it is left there (`rouh/notices.py`)."""
        from . import notices

        short, more = notice_lines(brief)
        said = await notices.phone(phone_text(brief, self.link()), kind="brief", who=who,
                                   key=f"brief:{brief.get('day') or ''}",
                                   summary="\n".join(short) or "Today's brief is ready.",
                                   details="\n".join(more))
        return said is not None

    @staticmethod
    def _mark(who, day: str) -> None:
        from .models import MorningBrief

        MorningBrief.objects.filter(user_id=who.user_id, org_id=who.org_id,
                                    day=day).update(sent_at=time.time())
