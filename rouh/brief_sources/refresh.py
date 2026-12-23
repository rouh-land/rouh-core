"""One part of a kept brief read again, without the rest being made again.

What the page asks for as it opens: the calendar, the weather once the person has moved, the
birthdays, the reminders and the Report, each put into the brief in hand or the day's kept one.
"""
from __future__ import annotations

import logging
from datetime import date, datetime

from .. import birthdays, clock
from .calendar import _calendar
from .days import _change, _put_part
from .raises import _carry_raises
from .reminders import _reminders
from .report import _report, _report_since
from .settings import settings_of
from .shared import _http, SOURCES
from .weather import _weather

log = logging.getLogger("rouh.morning_brief")


async def birthdays_again(who, *, google, zone, brief: dict | None = None) -> dict:
    """Today's Birthdays read again, and put into today's kept brief.

    After a link is made or taken away, so the brief says the contact's name
    from then on, and for a brief kept before there was a Birthdays section,
    so it has one without the rest being made again.
    """
    from asgiref.sync import sync_to_async

    zone = zone or clock.zone_of(who)
    with clock.person(who, zone):
        today = datetime.now(zone).date()
        services = google(who) if google is not None else None
        try:
            part = await birthdays.make(who, services, today, zone)
        except Exception:
            log.exception("the morning brief's birthdays failed")
            part = {"ok": False, "note": "The birthdays part of the brief could not be made."}
        part["source"] = SOURCES["birthdays"]
    await sync_to_async(_put_part)(who, today.isoformat(), "birthdays", part)
    if brief is not None:
        brief["birthdays"] = part
    return part


async def calendar_again(who, *, google, zone) -> dict:
    """Today's calendar read again from Google, and put into today's kept brief.

    Every time the brief is opened (fr_854ef3f9eb57, 1 October 2026: "every
    time I open this page, the calendar refreshes"), so an event added or moved
    since seven is there without the rest of the brief being made again.
    """
    from asgiref.sync import sync_to_async

    zone = zone or clock.zone_of(who)
    with clock.person(who, zone):
        today = datetime.now(zone).date()
        services = google(who) if google is not None else None
        try:
            part = await _calendar(who, services, today, zone)
        except Exception:
            log.exception("the morning brief's calendar failed")
            part = {"ok": False, "note": "The calendar part of the brief could not be made."}
        part["source"] = SOURCES["calendar"]
    if part.get("ok"):
        # A Google that could not be reached just now leaves the kept one as it was.
        # What to raise at each meeting stays as it was made (`_carry_raises`).
        def put(brief: dict) -> bool:
            brief["calendar"] = _carry_raises(brief.get("calendar"), part)
            return True

        await sync_to_async(_change)(who, today.isoformat(), put)
    return part


async def clock_moved(who, *, google, zone, brief: dict) -> None:
    """A kept brief opened on another clock than it was made on: its calendar read on this one.

    The times on it have to be this device's (fr_294ce26939e7), and until
    8 October 2026 that made the whole brief again, on every switch between
    Petar's phone and his other tab. Now nothing is made again
    (fr_5fb00def9d2d: "let's make this stable"): only the calendar, which is
    read again on every open anyway, is read on this clock, with What to
    raise kept as it was, and the brief says which clock it is on.
    """
    from asgiref.sync import sync_to_async

    part = await calendar_again(who, google=google, zone=zone)
    if not part.get("ok"):
        return
    brief["calendar"] = part
    brief["zone"] = zone.key
    await sync_to_async(_put_part)(who, brief["day"], "zone", zone.key)


async def weather_again(who, *, zone, brief: dict) -> dict:
    """Today's weather read again for where the person is, and put into today's kept brief."""
    from asgiref.sync import sync_to_async

    settings = await sync_to_async(settings_of)(who)
    zone = zone or clock.zone_of(who)
    with clock.person(who, zone):
        today = datetime.now(zone).date()
        async with _http() as http:
            try:
                part = await _weather(http, settings, zone)
            except Exception:
                log.exception("the morning brief's weather failed")
                part = {"ok": False, "note": "The weather part of the brief could not be made."}
    part["source"] = SOURCES["weather"]
    await sync_to_async(_put_part)(who, today.isoformat(), "weather", part)
    brief["weather"] = part
    brief["settings"] = {**(brief.get("settings") or {}), "place": settings["place"]}
    await sync_to_async(_put_part)(who, today.isoformat(), "settings", brief["settings"])
    return part


async def reminders_again(who, *, zone, brief: dict) -> dict:
    """Today's reminders read again and put into the brief as it is handed to the page.

    They are Rouh's own rows, so reading them costs nothing, and a brief made at
    seven would otherwise not have the reminder set at noon.
    """
    from asgiref.sync import sync_to_async

    try:
        part = await sync_to_async(_reminders)(who, zone)
    except Exception:
        log.exception("the morning brief's reminders failed")
        part = {"ok": False, "note": "The reminders part of the brief could not be made."}
    part["source"] = SOURCES["reminders"]
    brief["reminders"] = part
    return part


async def report_again(who, *, zone, brief: dict) -> dict:
    """The Report read again as the brief is handed to the page: a night's run may finish after seven."""
    from asgiref.sync import sync_to_async

    try:
        today = date.fromisoformat(brief["day"])
        since = await sync_to_async(_report_since)(who, today)
        part = await sync_to_async(_report)(who, since, zone)
    except Exception:
        log.exception("the morning brief's report failed")
        part = {"ok": False, "note": "The report part of the brief could not be made."}
    part["source"] = SOURCES["report"]
    brief["report"] = part
    return part
