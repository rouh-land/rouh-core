"""The checks made before an event is booked or moved: not into the past, not twice, not on a guest's public
holiday, and not over somebody busy.

`GoogleCalendarGuards` is a part of `GoogleCalendarTools` (`google_calendar.py`). Each answers with why not, or ""
when it is switched off, all is well or it cannot tell, and notes in Evolution that it held a booking. What each
looks for is in a module of its own (`rouh/past_guard.py`, `not_twice.py`, `holiday_guard.py`, `busy_guard.py`).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from .. import busy_guard, clock, holiday_guard, not_twice, past_guard
from .google_calendar_shared import _addresses

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class GoogleCalendarGuards:
    """Why an event should not be booked, or moved, as it was asked."""

    async def _past_guard(self, start, what: str, *, moving: bool = False) -> str:
        """Not booked in the past (night 45, `rouh/past_guard.py`): why not, when the start asked for
        has already passed on the person's clock; "" when it is off or still to come."""
        from ..google_api import when_given

        who = self.google.person()
        if not await asyncio.to_thread(past_guard.on, who):
            return ""
        zone = clock.zone_of(who)
        stop = past_guard.check(when_given(start, zone), zone, moving=moving)
        if stop:
            from .. import evolution

            await asyncio.to_thread(evolution.used, past_guard.SWITCH, "held", who=who,
                                    detail=("a move" if moving else "a booking") + f" of {str(what)[:80]!r} into the past")
        return stop

    async def _not_twice(self, calendar, title: str, args: dict, guests: list[str]) -> str:
        """Not put on twice (night 38, `rouh/not_twice.py`): why not, when the same event is already
        on a calendar at that time; "" when it is off, new or cannot tell."""
        from ..google_api import when_given

        who = self.google.person()
        if not await asyncio.to_thread(not_twice.on, who):
            return ""
        try:
            zone = clock.zone_of(who)
            stop, there = await not_twice.check(
                calendar, title=title, start=when_given(args.get("start"), zone),
                end=when_given(args.get("end"), zone), minutes=args.get("minutes"),
                guests=guests, own=[self.google.address() or ""], zone=zone)
        except Exception:  # noqa: BLE001 - booked as asked when the look itself cannot be made
            log.exception("the calendar could not be read for the same event")
            return ""
        if stop:
            from .. import evolution

            await asyncio.to_thread(evolution.used, not_twice.SWITCH, "held", who=who,
                                    detail=f"{title[:80]!r} already there as {str((there or {}).get('title'))[:80]!r}")
        return stop

    async def _holiday_guard(self, calendar, guests, start) -> str:
        """Not booked on a guest's public holiday (night 36, `rouh/holiday_guard.py`): why not, when
        the day is a public holiday in a guest's country; "" when it is off, fine or cannot tell."""
        from ..google_api import when_given

        who = self.google.person()
        if not await asyncio.to_thread(holiday_guard.on, who):
            return ""
        try:
            stop = await holiday_guard.check(calendar, guests, when_given(start), clock.zone_of(who),
                                             own=[self.google.address() or ""])
        except Exception:  # noqa: BLE001 - booked as asked when the check itself cannot be made
            log.exception("the guests' public holidays could not be read")
            return ""
        if stop:
            from .. import evolution

            await asyncio.to_thread(evolution.used, holiday_guard.SWITCH, "held", who=who,
                                    detail=f"{len(guests)} guests, one on a public holiday")
        return stop

    async def _busy_guard(self, calendar, guests, start, end, minutes, moving=None) -> tuple[str, str]:
        """Not booked over someone busy (night 33, `rouh/busy_guard.py`): (why not, when a guest
        is busy then; a note of whose calendars were checked). ("", "") when it is off or cannot tell."""
        from ..google_api import event_span, when_given

        who = self.google.person()
        if not await asyncio.to_thread(busy_guard.on, who):
            return "", ""
        try:
            a, b = event_span(when_given(start), when_given(end), minutes)
            me = str((await calendar.about("primary")).get("id") or "")
            stop, note = await busy_guard.check(calendar, guests, a, b, clock.zone_of(who), me=me,
                                                moving=moving)
        except Exception:  # noqa: BLE001 - booked as asked when the check itself cannot be made
            log.exception("the guests' free and busy times could not be read")
            return "", ""
        if stop:
            from .. import evolution

            await asyncio.to_thread(evolution.used, busy_guard.SWITCH, "held", who=who,
                                    detail=f"{len(guests)} guests, one busy")
        return stop, note

    async def _busy_guard_move(self, calendar, where: str, event_id: str, args) -> str:
        """The same check for an event being moved: its own guests at its new time."""
        from ..google_api import when_given

        try:
            before = await calendar.event(where, event_id)
        except Exception:  # noqa: BLE001 - the change itself says what is wrong
            return ""
        guests = [g["email"] for g in before.get("guests") or []
                  if not g.get("this_calendar") and not g.get("resource") and g.get("email")]
        guests += _addresses(args.get("add_guests"))
        if not guests:
            return ""
        start = when_given(args.get("start"))
        if not isinstance(start, datetime) or not isinstance(before.get("start"), datetime):
            return ""
        end = when_given(args.get("end")) or (start + (before["end"] - before["start"]))
        stop, _note = await self._busy_guard(calendar, guests, start, end, None,
                                             moving=(before["start"], before["end"]))
        return stop
