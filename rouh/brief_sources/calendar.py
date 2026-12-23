"""The calendar in the morning brief: today's events and tomorrow's from the person's own
Google account, and one event opened from it, read whole or answered."""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta

from .. import clock
from .days import _answered_in_kept
from .shared import _google_trouble, Refused

log = logging.getLogger("rouh.morning_brief")

MOST_A_DAY = 20


def _day_words(day: date, today: date) -> str:
    gap = (day - today).days
    if gap == 0:
        return "Today"
    if gap == 1:
        return "Tomorrow"
    return f"{day.strftime('%A')} {day.day} {day.strftime('%B')}"


def _hhmm(value) -> str:
    return value.strftime("%H:%M") if isinstance(value, datetime) else ""


def _seconds(value, zone) -> float | None:
    if isinstance(value, datetime):
        return value.timestamp()
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=zone).timestamp()
    return None


def _an_event(one: dict, today: date, zone) -> dict:
    start, end = one.get("start"), one.get("end")
    day = start.astimezone(zone).date() if isinstance(start, datetime) else start
    if isinstance(start, datetime):
        start = start.astimezone(zone)
    if isinstance(end, datetime):
        end = end.astimezone(zone)
    return {
        "title": one.get("title") or "(no title)",
        "all_day": bool(one.get("all_day")),
        "start": _hhmm(start), "end": _hhmm(end),
        "day": day.isoformat() if isinstance(day, date) else "",
        "day_words": _day_words(day, today) if isinstance(day, date) else "",
        "starts_at": _seconds(start, zone) if not one.get("all_day") else None,
        "ends_at": _seconds(end, zone) if not one.get("all_day") else None,
        "where": (one.get("where") or "")[:160],
        "video": one.get("video") or "",
        "link": one.get("link") or "",
        "calendar": one.get("calendar") or "",
        "response": one.get("my_response") or "",
        # What the event opens to on the page (fr_1da7cddc045b): the ids to
        # read it again and answer it by, its words, and who is invited.
        "id": one.get("id") or "",
        "calendar_id": one.get("calendar_id") or "",
        **event_details(one),
    }


def event_silos(who, events: list[dict]) -> None:
    """Each event's silos, as the chips the page draws (`rouh/silos.py`): its label in Synapse Master when
    Synapse keeps it, else its calendar's rule. Nothing when neither says, or when it cannot be read."""
    try:
        from .. import silos
        from ..synapse import db

        uid, oid = str(who.user_id), str(who.org_id)
        keys = [f"gcal:{e['calendar_id']}:{e['id']}" for e in events if e.get("id") and e.get("calendar_id")]
        kept = {str(r["source_key"]): list(r["silos"] or []) for r in db.rows(
            "SELECT i.source_key, i.silos FROM synapse.item i JOIN synapse.dataset d ON d.id = i.dataset_id "
            "WHERE d.master AND d.user_id = %s AND d.org_id = %s AND i.source = 'gcal' AND i.deleted_at IS NULL "
            "AND i.source_key = ANY(%s)", (uid, oid, keys))} if keys else {}
        for e in events:
            got = kept.get(f"gcal:{e.get('calendar_id')}:{e.get('id')}")
            if not got and e.get("calendar_id"):
                got = silos.expand(uid, oid, silos.of_calendar(uid, oid, e["calendar_id"])[0])
            if got:
                e["silos"] = silos.chips(uid, oid, got)
    except Exception:  # noqa: BLE001 - drawn without them
        log.exception("the events' silos could not be read")


#: The most of an event's description the brief keeps, and of its guests.
MOST_DESCRIPTION = 4000
MOST_GUESTS = 60


def event_details(one: dict) -> dict:
    """An event's words and people, as the brief's open event shows them."""
    guests = [{"name": g.get("name") or "", "email": g.get("email") or "",
               "response": g.get("response") or "needsAction",
               "organiser": bool(g.get("organiser")), "optional": bool(g.get("optional")),
               "me": bool(g.get("this_calendar"))}
              for g in one.get("guests") or [] if not g.get("resource")]
    return {"description": (one.get("description") or "")[:MOST_DESCRIPTION],
            "organiser": one.get("organiser") or "",
            "organiser_name": one.get("organiser_name") or "",
            "mine": bool(one.get("mine")),
            "guests": guests[:MOST_GUESTS], "more_guests": max(0, len(guests) - MOST_GUESTS),
            "repeats": bool(one.get("series"))}


async def _calendar(who, services, today: date, zone, raw: dict | None = None) -> dict:
    """Today's events and tomorrow's, and nothing after. Declined ones are left out.

    Both days are always there, each with its own words, so an empty one is
    said to be empty rather than missing. The words are only "Today" and
    "Tomorrow", with no date (fr_854ef3f9eb57, 1 October 2026: "Label: Today
    (without the date) ... Tomorrow (without the date)").

    `raw`, when given, is filled with each event as Google gave it, by
    (calendar id, event id), which is what What to raise reads (`_raises`).
    """
    if services is None:
        return {"ok": False, "note": "Google is not connected. Connect it in Settings to see "
                                     "your calendar here."}
    first = datetime(today.year, today.month, today.day, tzinfo=zone)
    try:
        got = await services.calendar.events(first, first + timedelta(days=2),
                                             limit=2 * MOST_A_DAY + 20)
    except Exception as exc:
        return {"ok": False, "note": _google_trouble(exc, "calendar")}
    events = [_an_event(one, today, zone) for one in got.get("events") or []
              if one.get("my_response") != "declined"]
    await asyncio.to_thread(event_silos, who, events)
    if raw is not None:
        raw.update({(one.get("calendar_id") or "", one.get("id") or ""): one
                    for one in got.get("events") or [] if one.get("id")})
    tomorrow = today + timedelta(days=1)
    # An all-day event that started before today and is still going is today's.
    todays = [one for one in events if one["day"] <= today.isoformat()]
    tomorrows = [one for one in events if one["day"] == tomorrow.isoformat()]
    for day in (todays, tomorrows):
        # By the moment, not the clock words: one still going from last night
        # starts at "23:00" and comes first, not last.
        day.sort(key=lambda one: (not one["all_day"], one["starts_at"] or 0))
    return {"ok": True, "today": todays[:MOST_A_DAY], "tomorrow": tomorrows[:MOST_A_DAY],
            "today_words": "Today",
            "tomorrow_words": "Tomorrow",
            "calendars": len(got.get("calendars") or []),
            "trouble": list(got.get("trouble") or [])[:3]}


#: The answers the brief's open event can give an invitation, and how each is said.
ANSWERS = {"accepted": "Going", "declined": "Not going", "tentative": "Maybe"}


def _event_ids(calendar_id, event_id) -> tuple[str, str]:
    calendar_id, event_id = str(calendar_id or "").strip(), str(event_id or "").strip()
    if not calendar_id or not event_id or len(calendar_id) > 300 or len(event_id) > 300:
        raise Refused("That event is not one the brief can find.")
    return calendar_id, event_id


def _services(who, google):
    if google is None:
        raise Refused("Google is not set up here, so the calendar cannot be read.")
    return google(who)


async def event_whole(who, *, google, zone, calendar_id, event_id) -> dict:
    """One event of the brief's calendar, read again from Google, whole.

    What it opens to when pressed (fr_1da7cddc045b, 30 September 2026: "click
    any event and get a modal ... all the details for the events, including
    the description, the people who are invited, and the ability to confirm
    or reject my presence"). Read again rather than taken from the kept brief,
    so the answers are the ones Google has now.
    """
    from ..google_api import GoogleSaidNo

    calendar_id, event_id = _event_ids(calendar_id, event_id)
    zone = zone or clock.zone_of(who)
    with clock.person(who, zone):
        services = _services(who, google)
        try:
            one = await services.calendar.event(calendar_id, event_id)
        except GoogleSaidNo as exc:
            raise Refused(_google_trouble(exc, "event")) from exc
        today = datetime.now(zone).date()
        return _an_event(one, today, zone)


async def answer_event(who, *, google, zone, calendar_id, event_id, response) -> dict:
    """Answer an invitation on the brief: going, not going or maybe.

    Sent to Google as this calendar's own answer, with the organiser told, as
    pressing Yes or No in Google Calendar does. The brief kept for today is
    changed to match, so it says the new answer after a reload too. What the
    event is now comes back.
    """
    from ..google_api import CannotDoThat, GoogleSaidNo

    if response not in ANSWERS:
        raise Refused("An invitation is answered going, not going or maybe.")
    calendar_id, event_id = _event_ids(calendar_id, event_id)
    zone = zone or clock.zone_of(who)
    with clock.person(who, zone):
        services = _services(who, google)
        try:
            _before, after, _changes = await services.calendar.change(
                calendar_id, event_id, response=response, notify=True)
        except CannotDoThat as exc:
            raise Refused(str(exc)) from exc
        except GoogleSaidNo as exc:
            raise Refused(_google_trouble(exc, "event")) from exc
        today = datetime.now(zone).date()
        event = _an_event(after, today, zone)
    from asgiref.sync import sync_to_async

    await sync_to_async(_answered_in_kept)(who, today.isoformat(), calendar_id, event_id,
                                           event["response"])
    return event
