"""The registry's tools that put something on a calendar: an event, and an out-of-office or focus-time block.

`GoogleCalendarEventTools` is a part of `GoogleCalendarTools` (`google_calendar.py`), which declares these tools.
`_create_calendar_event` asks every check in `google_calendar_guards.py` before it books. What a booking may carry
is here too: a Meet link it was not asked for (`_meet_link`), and its guest list hidden from the guests
(`_guest_list`), which a change to an event uses as well.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
from datetime import datetime

from .. import (away_replies, calendar_away, clock, guest_list, mail_turn, meet_link, their_hours,
                untrusted)
from .google_calendar_shared import _addresses, _calendar_in_case, _calendar_reached


class GoogleCalendarEventTools:
    """An event or a block of time put on a calendar."""

    async def _guest_list(self, calendar, calendar_id: str, event_id: str, rules: dict) -> str:
        """A meeting's guest list hidden from its guests (night 49, `rouh/guest_list.py`): set as asked,
        quietly, and said as Google says it after."""
        done = await calendar.guest_rights(calendar_id, event_id, rules)
        if not done["organiser"]:
            return ("Who may see the guest list and invite others is the organiser's to choose, and this "
                    "calendar is not the organiser's, so that was not changed.")
        if not done["changed"]:
            return f"Its guest settings were already that way, so they were not changed: {guest_list.words(done['after'])}."
        from .. import evolution

        detail = f"{done['title']}: {', '.join(done['changed'])}"[:200]
        if any(done["after"][k] is False for k in done["changed"]):
            await asyncio.to_thread(evolution.used, guest_list.SWITCH, "kept", who=self.google.person(), detail=detail)
        else:
            await asyncio.to_thread(evolution.used, guest_list.SWITCH, "allowed", who=self.google.person(),
                                    detail=detail)
        return f"Its guest settings were changed quietly, with no email to the guests: {guest_list.words(done['after'])}."

    async def _block_my_time(self, args, emit):
        """An out-of-office or focus-time block on the person's own calendar (`rouh/calendar_away.py`)."""
        from ..tools import _in_case

        return untrusted.ours(await calendar_away.answer(self.google, args or {}, in_case=_in_case()))

    async def _create_calendar_event(self, args, emit):
        from ..tools import _calendar_when, _google_trouble, _in_case

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        from ..google_api import CannotDoThat, when_given

        title = str(args.get("title") or "").strip()
        if not title:
            return untrusted.ours("Say what the event is called.")
        guests = _addresses(args.get("guests"))
        refused = _calendar_in_case(guests=guests)
        if refused:
            return untrusted.ours(refused)
        repeats = str(args.get("repeats") or "").strip()
        notify = args.get("notify") is not False and not _in_case()
        rights = guest_list.wanted(args)
        if rights and not await asyncio.to_thread(guest_list.on, self.google.person()):
            # A meeting's guest list hidden from its guests (night 49, `rouh/guest_list.py`).
            return untrusted.ours(guest_list.OFF)
        calendar = self.google.services().calendar
        named = str(args.get("calendar") or "").strip()
        try:
            target, refused = await _calendar_reached(
                calendar, await calendar.calendar_id(named), named=bool(named))
            if refused:
                return untrusted.ours(refused)
            checked = ""
            if guests and not args.get("address_checked"):
                # A mistyped address caught when inviting (night 47, `rouh/share_address.py`).
                stop = await self._share_address(guests, booking=True)
                if stop:
                    return untrusted.ours(stop)
            if not args.get("even_if_past"):
                # Not booked in the past (night 45, `rouh/past_guard.py`): a time already gone.
                stop = await self._past_guard(args.get("start"), title)
                if stop:
                    return untrusted.ours(stop)
            if not args.get("even_if_twice"):
                # Not put on twice (night 38, `rouh/not_twice.py`): the same event already there.
                stop = await self._not_twice(calendar, title, args, guests)
                if stop:
                    return untrusted.ours(stop)
            if guests and not args.get("even_if_busy"):
                stop, checked = await self._busy_guard(
                    calendar, guests, args.get("start"), args.get("end"), args.get("minutes"))
                if stop:
                    return untrusted.ours(stop)
            if guests and not args.get("even_if_away"):
                # Away, said their automatic reply (night 34, `rouh/away_replies.py`): held before
                # any invitation goes, so the dates in it can be read first.
                who = self.google.person()
                away = await away_replies.note(
                    who, away_replies.people(guests, own=[self.google.address() or ""]),
                    clock.zone_of(who), booking=True)
                if away:
                    return untrusted.ours("Not booked yet, and nobody was emailed." + away)
            if guests and not args.get("even_if_their_night"):
                # Not in their night (night 35, `rouh/their_hours.py`): held before any invitation
                # goes when it falls in a guest's early morning or night, on their own clock.
                from ..google_api import event_span

                who = self.google.person()
                a, b = event_span(when_given(args.get("start")), when_given(args.get("end")),
                                  args.get("minutes"))
                stop = await their_hours.check(
                    who, away_replies.people(guests, own=[self.google.address() or ""]),
                    a, b, clock.zone_of(who))
                if stop:
                    return untrusted.ours(stop)
            if guests and not args.get("even_on_holiday"):
                # Not booked on a guest's public holiday (night 36, `rouh/holiday_guard.py`).
                stop = await self._holiday_guard(calendar, guests, args.get("start"))
                if stop:
                    return untrusted.ours(stop)
            video, linked = bool(args.get("video_call")), False
            if not video and guests:
                linked = await self._meet_link(calendar, args, guests)
                video = linked
            made = await calendar.create(
                target,
                title=title, start=when_given(args.get("start")),
                end=when_given(args.get("end")), minutes=args.get("minutes"),
                where=str(args.get("where") or "").strip(),
                description=str(args.get("description") or "").strip(),
                guests=guests, repeats=[repeats] if repeats else [],
                video=video, notify=notify)
            rights_said = ""
            if rights:
                # A meeting's guest list hidden from its guests (night 49, `rouh/guest_list.py`).
                rights_said = await self._guest_list(calendar, made["calendar_id"], made["id"], rights)
        except CannotDoThat as exc:
            return untrusted.ours(str(exc))
        except Exception as exc:
            return _google_trouble(exc)
        if linked and made.get("video") and not _in_case():
            from .. import evolution

            await asyncio.to_thread(evolution.used, meet_link.SWITCH, "booked",
                                    who=self.google.person(),
                                    detail=f"{len(guests)} guests, a Meet link added")
        said = (f"Put {made['title']!r} on the calendar {made['calendar']} - "
                + _calendar_when(made)
                + (f" - at {made['where']}" if made["where"] else "")
                + (f" - repeating ({', '.join(made['repeats'])})" if made["repeats"] else "")
                + (f" - invited {', '.join(guests)}"
                   + (", and Google emailed each of them the invitation" if notify
                      else ", with no email from Google") if guests else "")
                + (f" - video call {made['video']}" if made["video"] else "")
                + f" - event id {made['id']} on calendar {made['calendar_id']}"
                + (f" - {made['link']}" if made["link"] else "")
                + (f". {checked}" if checked else "")
                + ((" " if checked.endswith(".") else ". ") + meet_link.NOTE
                   if linked and made.get("video") else "")
                )
        if rights_said:
            # A meeting's guest list hidden from its guests (night 49, `rouh/guest_list.py`).
            said += (" " if said.endswith(".") else ". ") + rights_said
        self.google.wrote("create_calendar_event", made["id"], said)
        if _in_case():
            # A contact's ask done under a grant that lifts the limit: the event is its handle.
            await self._case_said(mail_turn.now(), said, (
                "calendar", made["id"], f"Calendar: {made['title']}, {_calendar_when(made)}"))
        return said

    async def _meet_link(self, calendar, args, guests) -> bool:
        """Booked with a call link (night 33, second run, `rouh/meet_link.py`): whether this
        booking, with guests and no place, should get a Google Meet link it was not asked for."""
        from ..google_api import when_given

        who = self.google.person()
        if not await asyncio.to_thread(meet_link.on, who):
            return False
        start = when_given(args.get("start"))
        try:
            me = str((await calendar.about("primary")).get("id") or "")
        except Exception:  # noqa: BLE001 - the guests' own addresses are judged without it
            me = ""
        return meet_link.wanted(args, guests, me=me, all_day=not isinstance(start, datetime))
