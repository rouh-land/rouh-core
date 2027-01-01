"""The registry's calendar tools that only look: the calendars there are, the events on them and one event whole,
and what is looked up beside them - who is free, a calendar's link, public holidays, hours in meetings.

`GoogleCalendarReadTools` is a part of `GoogleCalendarTools` (`google_calendar.py`), which declares these tools.
What a reader may not see is left out here, by the limits in `google_calendar_shared.py`, and what is found is put
in words in `google_calendar_words.py`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
from datetime import datetime

from .. import calendar_link, clock, free_busy, meeting_hours, public_holidays, turn_reach, untrusted
from .google_calendar_shared import NOT_THEIR_CALENDAR, _an_int, _calendar_reader, _real_calendar
from .google_calendar_words import _calendar_event_whole, _calendar_listing


class GoogleCalendarReadTools:
    """Calendars and events read, and what is only looked up."""

    async def _when_free(self, args, emit):
        """When others are free (night 33, `rouh/free_busy.py`): free/busy for the people named."""
        from ..tools import _google_trouble, _in_case

        who = self.google.person()
        if not await asyncio.to_thread(free_busy.on, who):
            return untrusted.ours("Reading other people's free and busy times is switched off (When "
                                  "others are free, in Evolution, Mutations).")
        if _in_case():
            return untrusted.ours("Other people's free and busy times are read only for the person, "
                                  "not in a contact's case.")
        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        from ..google_api import CannotDoThat

        try:
            said, found = await free_busy.answer(self.google.services().calendar, args or {},
                                                 clock.zone_of(who))
        except CannotDoThat as exc:
            return untrusted.ours(str(exc))
        except Exception as exc:  # noqa: BLE001 - said, as every calendar tool says it
            return _google_trouble(exc)
        if found.get("read"):
            from .. import evolution

            await asyncio.to_thread(evolution.used, free_busy.SWITCH, "asked", who=who,
                                    detail=f"{len(found['people'])} people, {found['times']} times")
        return untrusted.ours(said)

    async def _read_calendar_link(self, args, emit):
        """A calendar link read (night 33, second run, `rouh/calendar_link.py`)."""
        from ..tools import _in_case

        who = self.google.person() if self.google is not None else None
        if not await asyncio.to_thread(calendar_link.on, who):
            return untrusted.ours("Reading a calendar's link is switched off (A calendar link read, "
                                  "in Evolution, Mutations).")
        said, found = await calendar_link.answer(args or {}, clock.zone_of(who))
        if found.get("read") and not _in_case():
            from .. import evolution

            await asyncio.to_thread(evolution.used, calendar_link.SWITCH, "read", who=who,
                                    detail=f"{found.get('events', 0)} events")
        # What a published calendar says is somebody else's words: boxed as its source says.
        return said if found.get("read") else untrusted.ours(said)

    async def _public_holidays(self, args, emit):
        """Public holidays read from Google (night 34, `rouh/public_holidays.py`)."""
        from ..tools import _google_trouble, _in_case

        who = self.google.person() if self.google is not None else None
        if not await asyncio.to_thread(public_holidays.on, who):
            return untrusted.ours("Reading public holidays is switched off (Public holidays read "
                                  "from Google, in Evolution, Mutations).")
        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        today = datetime.now(clock.zone_of(who)).date()
        try:
            said, found = await public_holidays.answer(self.google, args or {}, today)
        except Exception as exc:  # noqa: BLE001 - said, as every calendar tool says it
            return _google_trouble(exc)
        if found.get("read") and not _in_case():
            from .. import evolution

            await asyncio.to_thread(evolution.used, public_holidays.SWITCH, "asked", who=who,
                                    detail=f"{found.get('holidays', 0)} holidays read")
        return untrusted.ours(said)

    async def _meeting_hours(self, args, emit):
        """Where your meeting time went, by company (night 36, `rouh/meeting_hours.py`)."""
        from ..tools import _google_trouble, _in_case

        who = self.google.person() if self.google is not None else None
        if not await asyncio.to_thread(meeting_hours.on, who):
            return untrusted.ours("Counting meeting time is switched off (Where your meeting time "
                                  "went, in Evolution, Mutations).")
        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        zone = clock.zone_of(who)
        today = datetime.now(zone).date()
        try:
            said, found = await meeting_hours.answer(self.google, args or {}, today, zone,
                                                     self.google.address() or "")
        except Exception as exc:  # noqa: BLE001 - said, as every calendar tool says it
            return _google_trouble(exc)
        if found.get("read") and not _in_case():
            from .. import evolution

            await asyncio.to_thread(evolution.used, meeting_hours.SWITCH, "asked", who=who,
                                    detail=f"{found.get('meetings', 0)} meetings counted")
        return untrusted.ours(said)

    async def _list_calendars(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        try:
            found = await self.google.services().calendar.calendars()
        except Exception as exc:
            return _google_trouble(exc)
        account = self.google.address() or "The connected Google account"
        reader = await asyncio.to_thread(_calendar_reader)
        if reader is not None:
            from .. import silos

            found = await asyncio.to_thread(lambda: [
                one for one in found if silos.calendar_fits(*reader[:2], one.get("id"), reader[2])])
        reach = await asyncio.to_thread(turn_reach.calendars)
        if reach is not None:
            found = [one for one in found if one.get("id") in reach]
            if not found:
                return untrusted.ours(turn_reach.NO_CALENDAR)
        if not found:
            return f"{account} has no calendars on its list."
        lines = [f"{account} can see {len(found)} calendar" + ("s" if len(found) != 1 else "")
                 + ":"]
        for one in found:
            whose = ("the person's own calendar, shared with this account - " if one["theirs"]
                     else "this account's own main calendar - " if one["primary"] else "")
            lines.append(f"{one['name']} - {whose}{one['can']}"
                         + (f" - time zone {one['zone']}" if one["zone"] else "")
                         + f" - id {one['id']}")
        return "\n".join(lines)

    async def _list_calendar_events(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        from ..google_api import CannotDoThat, listing_window, when_given, zone_of_person

        text = str(args.get("text") or "").strip()
        zone = zone_of_person()
        try:
            begin, finish = listing_window(when_given(args.get("start"), zone),
                                           when_given(args.get("end"), zone),
                                           searching=bool(text), zone=zone)
        except CannotDoThat as exc:
            return untrusted.ours(str(exc))
        calendar = self.google.services().calendar
        reach = await asyncio.to_thread(turn_reach.calendars)
        if reach is not None and not reach:
            return untrusted.ours(turn_reach.NO_CALENDAR)
        try:
            named = str(args.get("calendar") or "").strip()
            only = [await calendar.calendar_id(named)] if named else []
            if reach is not None:
                only = [await _real_calendar(calendar, one) for one in only] or sorted(reach)
                if not set(only) <= reach:
                    return untrusted.ours(turn_reach.NO_CALENDAR if not reach else NOT_THEIR_CALENDAR)
            found = await calendar.events(begin, finish, calendar_ids=only, text=text,
                                          limit=_an_int(args.get("limit"), 50))
        except Exception as exc:
            return _google_trouble(exc)
        reader = await asyncio.to_thread(_calendar_reader)
        if reader is not None:
            from .. import silos

            found = await asyncio.to_thread(silos.hide_calendars, reader[0], reader[1], found,
                                            reader[2])
        return _calendar_listing(found, begin, finish, text, zone)

    async def _read_calendar_event(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        event_id = str(args.get("event_id") or "").strip()
        if not event_id:
            return untrusted.ours("Say which event, by the event id list_calendar_events gave.")
        calendar = self.google.services().calendar
        try:
            where = await calendar.find_event(event_id, str(args.get("calendar") or "").strip())
            event = await calendar.event(where, event_id)
        except Exception as exc:
            return _google_trouble(exc)
        reach = await asyncio.to_thread(turn_reach.calendars)
        if reach is not None and await _real_calendar(calendar, event.get("calendar_id") or where) not in reach:
            return untrusted.ours(NOT_THEIR_CALENDAR)
        reader = await asyncio.to_thread(_calendar_reader)
        if reader is not None:
            from .. import silos

            if not await asyncio.to_thread(silos.calendar_fits, reader[0], reader[1],
                                           event.get("calendar_id") or where, reader[2]):
                return untrusted.ours("That event is on a calendar this conversation may not "
                                      "read. Nothing of it can be said here.")
        return _calendar_event_whole(event)
