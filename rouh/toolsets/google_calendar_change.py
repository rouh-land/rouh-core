"""The registry's tools that act on an event already there: changing it, deleting it, and bringing it back.

`GoogleCalendarChangeTools` is a part of `GoogleCalendarTools` (`google_calendar.py`), which declares these tools.
Deleting and bringing back ask first: the first call only says what would go or come back
(`google_calendar_words.py`). A change and a deletion leave what What Rouh did needs to undo them
(`rouh/unrestricted.py`).

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio

from .. import guest_list, mail_turn, protected, unrestricted, untrusted
from .google_calendar_shared import _addresses, _calendar_in_case, _calendar_reached
from .google_calendar_words import _calendar_delete_question, _calendar_restore_question


class GoogleCalendarChangeTools:
    """An event changed, deleted or brought back."""

    async def _update_calendar_event(self, args, emit):
        from ..tools import _calendar_when, _google_trouble, _in_case

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        from ..google_api import CannotDoThat, when_given

        event_id = str(args.get("event_id") or "").strip()
        if not event_id:
            return untrusted.ours("Say which event, by the event id list_calendar_events gave.")
        answer = str(args.get("answer") or "").strip()
        if answer and answer not in ("accepted", "declined", "tentative"):
            return untrusted.ours("An answer is accepted, declined or tentative.")
        refused = _calendar_in_case(guests=_addresses(args.get("add_guests"))
                                    + _addresses(args.get("remove_guests")), answer=answer)
        if refused:
            return untrusted.ours(refused)
        notify = args.get("notify") is not False and not _in_case()
        whole = bool(args.get("whole_series"))
        rights = guest_list.wanted(args)
        if rights and not await asyncio.to_thread(guest_list.on, self.google.person()):
            # A meeting's guest list hidden from its guests (night 49, `rouh/guest_list.py`).
            return untrusted.ours(guest_list.OFF)
        calendar = self.google.services().calendar

        def said_or_none(name):
            return None if args.get(name) is None else str(args.get(name))

        try:
            where = await calendar.find_event(event_id, str(args.get("calendar") or "").strip())
            where, refused = await _calendar_reached(calendar, where)
            if refused:
                return untrusted.ours(refused)
            if args.get("start") and not args.get("even_if_past"):
                # Not booked in the past (night 45, `rouh/past_guard.py`): moved to a time already gone.
                stop = await self._past_guard(args.get("start"), event_id, moving=True)
                if stop:
                    return untrusted.ours(stop)
            if args.get("start") and not args.get("even_if_busy"):
                stop = await self._busy_guard_move(calendar, where, event_id, args)
                if stop:
                    return untrusted.ours(stop)
            # As Google holds it now, for What Rouh did's Undo, read only when somebody collects.
            kept = (await calendar.fields_of(where, event_id, whole_series=whole)
                    if unrestricted.collecting_now() else None)
            before, after, changes = await calendar.change(
                where, event_id, title=said_or_none("title"), where=said_or_none("where"),
                description=said_or_none("description"),
                start=when_given(args.get("start")), end=when_given(args.get("end")),
                add=_addresses(args.get("add_guests")),
                remove=_addresses(args.get("remove_guests")),
                response=answer, whole_series=whole, notify=notify)
            if kept is not None and changes:
                unrestricted.note_undo({"kind": "calendar", "do": "fields", "calendar": where,
                                        "id": kept["id"], "fields": kept["fields"],
                                        "title": before["title"]})
            moving = str(args.get("move_to_calendar") or "").strip()
            if moving:
                destination, refused = await _calendar_reached(
                    calendar, await calendar.calendar_id(moving))
                if refused:
                    return untrusted.ours(refused)
                if destination != after["calendar_id"]:
                    after = await calendar.move_to(where, after["id"], destination,
                                                   notify=notify)
                    changes.append(f"moved it to the calendar {after['calendar']}")
                    unrestricted.note_undo({"kind": "calendar", "do": "move", "calendar":
                                            destination, "id": after["id"], "back": where,
                                            "title": after["title"]})
            if rights:
                # A meeting's guest list hidden from its guests (night 49, `rouh/guest_list.py`).
                rights_said = await self._guest_list(calendar, after["calendar_id"], after["id"], rights)
                if not changes:
                    return untrusted.ours(f"{before['title']!r} on {before['calendar']}: {rights_said}")
                changes.append(rights_said[:1].lower() + rights_said[1:].rstrip("."))
        except CannotDoThat as exc:
            return untrusted.ours(str(exc))
        except Exception as exc:
            return _google_trouble(exc)
        if not changes:
            return untrusted.ours(
                f"Nothing about {before['title']!r} would change, so nothing was sent to "
                f"Google. It is {_calendar_when(before)}, on {before['calendar']}.")
        told = [one for one in after["guests"] if not one["this_calendar"]]
        said = (f"Changed {before['title']!r} on {before['calendar']}: "
                + ", ".join(changes) + ". "
                + f"It is now {after['title']!r}, {_calendar_when(after)}"
                + (f", at {after['where']}" if after["where"] else "")
                + f" - event id {after['id']} on calendar {after['calendar_id']}"
                + (" - Google told its guests" if told and notify else ""))
        self.google.wrote("update_calendar_event", after["id"], said)
        if _in_case():
            await self._case_said(mail_turn.now(), said, (
                "calendar", after["id"], f"Calendar: {after['title']}, {_calendar_when(after)}"))
        return said

    async def _delete_calendar_event(self, args, emit):
        from ..tools import _calendar_when, _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        event_id = str(args.get("event_id") or "").strip()
        if not event_id:
            return untrusted.ours("Say which event, by the event id list_calendar_events gave.")
        whole = bool(args.get("whole_series"))
        notify = args.get("notify") is not False
        calendar = self.google.services().calendar
        try:
            where = await calendar.find_event(event_id, str(args.get("calendar") or "").strip())
            if protected.away():
                # Nobody is watching: an event other people are invited to is
                # theirs too, and taking it away cannot be undone for them.
                event = await calendar.event(where, event_id)
                others = [one for one in event.get("guests") or () if not one.get("this_calendar")]
                if others:
                    return untrusted.ours(protected.refusal(
                        protected.DELETION,
                        f"Deleting {event.get('title') or 'that event'!r}, which "
                        f"{len(others)} other {'person is' if len(others) == 1 else 'people are'} "
                        "invited to,"))
            if not args.get("confirmed"):
                # The first of two calls, and it deletes nothing. What the person
                # is asked about is what Google holds, read now, rather than
                # whatever the model remembers of a listing: "delete my 3pm" is
                # exactly where the wrong one of two meetings goes.
                event = await calendar.event(where, event_id)
                return _calendar_delete_question(event, whole, notify)
            gone = await calendar.delete(where, event_id, whole_series=whole, notify=notify)
        except Exception as exc:
            return _google_trouble(exc)
        guests = [one for one in gone["guests"] if not one["this_calendar"]]
        said = (f"Deleted {gone['title']!r}"
                + (" and every other occurrence of it" if whole and gone["series"] else "")
                + f" - {_calendar_when(gone)} - from the calendar {gone['calendar']}"
                + f" - event id {gone['id']}"
                + (" - Google told its guests it is cancelled"
                   if guests and gone["mine"] and notify else ""))
        self.google.wrote("delete_calendar_event", gone["id"], said)
        # Google keeps a deleted event as cancelled, so What Rouh did can restore it
        # (`Calendar.restore`, `rouh/unrestricted.py`).
        unrestricted.note_undo({"kind": "calendar", "do": "restore", "calendar": where,
                                "id": gone["series"] if whole and gone["series"] else gone["id"],
                                "title": gone["title"]})
        return said

    async def _restore_calendar_event(self, args, emit):
        from ..tools import _calendar_when, _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        from ..google_api import CannotDoThat

        event_id = str(args.get("event_id") or "").strip()
        if not event_id:
            return untrusted.ours("Say which event, by its event id.")
        # Nobody is told unless the person asked for that: bringing an event
        # back is not a new invitation.
        notify = args.get("notify") is True
        calendar = self.google.services().calendar
        try:
            where = await calendar.find_event(event_id, str(args.get("calendar") or "").strip())
            if not args.get("confirmed"):
                # The first call, and it changes nothing: what the person is
                # asked about is what Google holds now.
                event = await calendar.event(where, event_id)
                return _calendar_restore_question(event, notify)
            done = await calendar.restore(where, event_id, notify=notify)
        except CannotDoThat as exc:
            return untrusted.ours(str(exc))
        except Exception as exc:
            return _google_trouble(exc)
        before, after = done["before"], done["after"]
        if not done["restored"]:
            return untrusted.ours(
                f"{before['title']!r} is not cancelled (its status is {before['status']}), "
                f"so there was nothing to restore and nothing was sent to Google. It is "
                f"{_calendar_when(before)}, on {before['calendar']} - event id {before['id']}.")
        others = [one for one in after["guests"] if not one["this_calendar"]]
        said = (f"Restored {after['title']!r} on {after['calendar']} - "
                + _calendar_when(after)
                + f" - event id {after['id']} on calendar {after['calendar_id']}"
                + " - its status is confirmed again"
                + (f" - guests {', '.join(one['email'] for one in after['guests'])}"
                   if after["guests"] else "")
                + (f" - video call {after['video']}" if after["video"] else "")
                + (" - Google told its guests" if others and notify
                   else " - nobody was emailed")
                + (" - everything else about it is as it was" if not done["changed"]
                   else " - but these came back different: " + ", ".join(done["changed"]))
                + (" - and it shows in the calendar's listing" if done["listed"]
                   else " - but a listing of its time does not show it yet"
                   if done["listed"] is False else ""))
        self.google.wrote("restore_calendar_event", after["id"], said)
        return said
