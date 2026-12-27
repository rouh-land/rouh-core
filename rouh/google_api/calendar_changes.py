"""Changing what is on a calendar: an event made, changed, moved, deleted and brought back, an
invitation put on it, a file or a call added, and an event's own fields kept so that a change can be
undone. It is one part of `Calendar` (`calendar.py`), which holds the account and makes every request.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from .calendar_words import (MAX_EVENTS_LISTED, RESPONSES, _an_event, _from_google, _to_google,
                             event_span, restore_changed, said_span)
from .common import CannotDoThat, GoogleSaidNo


class CalendarChanges:
    """The part of `Calendar` that writes events."""

    async def import_invite(self, *, uid: str, title: str, start, end, where: str = "",
                            description: str = "", organiser: str = "", organiser_name: str = "",
                            guests=(), sequence: int = 0, calendar_id: str = "primary") -> dict:
        """An invitation that came by email put on the account's main calendar (or `calendar_id`, the
        person's own when Rouh is connected to an account of its own: Invited Rouh, not you,
        `rouh/rouh_invited.py`) as the same event,
        by its iCalendar UID, the way Gmail adds one itself (Google's events.import): a later
        change or cancellation of it from the sender then finds it, and nobody is emailed
        (Invitations not in your calendar, `rouh/invite_missing.py`)."""
        zone_name = self.zone.key
        body: dict = {
            "iCalUID": uid, "summary": title, "sequence": int(sequence or 0),
            "start": _to_google(start, zone_name),
            "end": _to_google(end if isinstance(end, datetime) else end, zone_name),
            "organizer": {"email": organiser, **({"displayName": organiser_name} if organiser_name else {})},
            "attendees": [{"email": g["email"], **({"displayName": g["name"]} if g.get("name") else {}),
                           "responseStatus": g.get("response") or "needsAction"} for g in guests],
        }
        if where:
            body["location"] = where
        if description:
            body["description"] = description
        target = calendar_id or "primary"
        made = await self._call("POST", self._event_path(target) + "/import", json_body=body)
        return _an_event(made, await self.about(target), self.zone)

    async def add_video(self, calendar_id: str, event_id: str, *, notify: bool = True) -> dict:
        """A Google Meet link added to an event that has none, as the Add Google Meet button
        does (Meetings with nowhere to meet, `rouh/no_place.py`); the event as it is after.
        Google tells the guests of the change when `notify`."""
        params = {**self._send(notify), "conferenceDataVersion": 1}
        body = {"conferenceData": {"createRequest": {
            "requestId": uuid.uuid4().hex, "conferenceSolutionKey": {"type": "hangoutsMeet"}}}}
        made = await self._call("PATCH", self._event_path(calendar_id, event_id), params=params,
                                json_body=body)
        return _an_event(made, await self.about(calendar_id), self.zone)

    async def guest_rights(self, calendar_id: str, event_id: str, rules: dict) -> dict:
        """A guest list hidden, or guests kept from inviting others (night 49, `rouh/guest_list.py`).

        `rules` by Google's names (guestsCanSeeOtherGuests, guestsCanInviteOthers). Changed quietly,
        with no email to the guests, and only what differs. {"before", "after", "changed",
        "organiser", "title"}: `before` and `after` are both settings as Google says them.
        """
        raw = await self._raw(calendar_id, event_id)

        def state(one: dict) -> dict:
            return {key: one.get(key) is not False for key in ("guestsCanSeeOtherGuests", "guestsCanInviteOthers")}

        before = state(raw)
        organiser = bool((raw.get("organizer") or {}).get("self")) or not raw.get("organizer")
        change = {k: bool(v) for k, v in rules.items() if before.get(k) != bool(v)}
        after = before
        if change and organiser:
            made = await self._call("PATCH", self._event_path(calendar_id, event_id),
                                    params=self._send(False), json_body=change)
            after = state(made)
        return {"before": before, "after": after, "changed": list(change) if organiser else [],
                "organiser": organiser, "title": raw.get("summary") or ""}

    # --- writing events ------------------------------------------------------

    async def attach(self, calendar_id: str, event_id: str, *, file_id: str, title: str,
                     link: str, mime_type: str = "") -> dict:
        """One Drive file attached to an event's invitation, beside what it has already
        (Attach to a meeting, `rouh/meeting_attach.py`). Nobody is sent an email: the guests
        find it in the invitation. {already: True} when it was attached before."""
        raw = await self._raw(calendar_id, event_id)
        had = [dict(one) for one in raw.get("attachments") or [] if isinstance(one, dict)]
        if any(str(one.get("fileId") or "") == file_id for one in had):
            return {"already": True, "event": _an_event(raw, await self.about(calendar_id), self.zone)}
        new = {"fileUrl": link, "title": title, "fileId": file_id}
        if mime_type:
            new["mimeType"] = mime_type
        changed = await self._call(
            "PATCH", self._event_path(calendar_id, event_id),
            params={"supportsAttachments": "true", **self._send(False)},
            json_body={"attachments": had + [new]})
        return {"already": False, "event": _an_event(changed, await self.about(calendar_id), self.zone)}

    def _send(self, notify: bool) -> dict:
        # Google's own default is to tell nobody. An invitation nobody is told
        # about is not one, so the tools pass what the person wants.
        return {"sendUpdates": "all" if notify else "none"}

    async def create(self, calendar_id: str, *, title: str, start, end=None, minutes=None,
                     where: str = "", description: str = "", guests=(), repeats=(),
                     video: bool = False, notify: bool = True) -> dict:
        """A new event, with its guests invited by Google if there are any."""
        start, end = event_span(start, end, minutes)
        zone_name = self.zone.key
        body: dict = {
            "summary": title,
            "start": _to_google(start, zone_name),
            "end": _to_google(end if isinstance(end, datetime) else end + timedelta(days=1),
                              zone_name),
        }
        if where:
            body["location"] = where
        if description:
            body["description"] = description
        if guests:
            body["attendees"] = [{"email": one} for one in guests]
        if repeats:
            body["recurrence"] = [one if one.upper().startswith(("RRULE:", "EXDATE:", "RDATE:"))
                                  else "RRULE:" + one for one in repeats]
        params = self._send(notify)
        if video:
            # A Google Meet link, made by Google as the event is: the request
            # id only has to be unique, and conferenceDataVersion=1 is what
            # tells the API this client knows what conferenceData is.
            body["conferenceData"] = {"createRequest": {
                "requestId": uuid.uuid4().hex,
                "conferenceSolutionKey": {"type": "hangoutsMeet"}}}
            params["conferenceDataVersion"] = 1
        made = await self._call("POST", self._event_path(calendar_id), params=params,
                                json_body=body)
        return _an_event(made, await self.about(calendar_id), self.zone)

    async def block(self, *, kind: str, start: datetime, end: datetime, title: str,
                    message: str = "", decline: str = "new") -> dict:
        """Google's own out-of-office or focus-time block on the account's own calendar (Away and
        focus time, `rouh/calendar_away.py`). Unlike an ordinary event, Google itself declines the
        invitations that fall inside it, as `decline` says: "new" (only invitations that come
        after), "all" (those already there too) or "none". Only the primary calendar of a Google
        Workspace account can hold one; Google says so plainly otherwise."""
        modes = {"new": "declineOnlyNewConflictingInvitations",
                 "all": "declineAllConflictingInvitations", "none": "declineNone"}
        properties = {"autoDeclineMode": modes.get(decline, modes["new"])}
        if message and decline != "none":
            properties["declineMessage"] = message
        body: dict = {"summary": title, "start": _to_google(start, self.zone.key),
                      "end": _to_google(end, self.zone.key), "transparency": "opaque"}
        if kind == "focus":
            body["eventType"] = "focusTime"
            body["focusTimeProperties"] = dict(properties, chatStatus="doNotDisturb")
        else:
            body["eventType"] = "outOfOffice"
            body["outOfOfficeProperties"] = properties
        made = await self._call("POST", self._event_path("primary"), json_body=body)
        return _an_event(made, await self.about("primary"), self.zone)

    async def change(self, calendar_id: str, event_id: str, *, title=None, where=None,
                     description=None, start=None, end=None, add=(), remove=(),
                     response: str = "", whole_series: bool = False,
                     notify: bool = True) -> tuple[dict, dict, list[str]]:
        """Change one event, and say what changed.

        Returns what it was, what it is now, and the changes in words. Nothing
        is sent when nothing would change.

        Moving the start keeps the length, so "move my 3pm to Thursday" is a
        start and nothing else. With `whole_series`, one occurrence of a
        repeating event stands for the series: the series is moved by exactly
        as much as that occurrence was, so "every Monday at 9" becomes "every
        Monday at 10" rather than starting again on the day that was named.
        """
        calendar = await self.about(calendar_id)
        raw = await self._raw(calendar_id, event_id)
        before = _an_event(raw, calendar, self.zone)
        target, series_raw = event_id, None
        if whole_series and raw.get("recurringEventId"):
            series_raw = await self._raw(calendar_id, raw["recurringEventId"])
            target = series_raw.get("id") or raw["recurringEventId"]
        patch: dict = {}
        changes: list[str] = []

        if title is not None and title.strip() and title.strip() != before["title"]:
            patch["summary"] = title.strip()
            changes.append(f"the title to {title.strip()!r}")
        if where is not None and where.strip() != before["where"]:
            patch["location"] = where.strip()
            changes.append(f"the place to {where.strip()!r}" if where.strip()
                           else "the place taken off")
        if description is not None and description.strip() != before["description"]:
            patch["description"] = description.strip()
            changes.append("the description")

        if start is not None or end is not None:
            new_start, new_end = self._moved(before, start, end)
            if (new_start, new_end) != (before["start"], before["end"]):
                zone_name = (raw.get("start") or {}).get("timeZone") or self.zone.key
                switching = isinstance(new_start, datetime) != isinstance(before["start"], datetime)
                if series_raw is not None:
                    series_start = _from_google(series_raw.get("start"), self.zone)
                    series_end = _from_google(series_raw.get("end"), self.zone)
                    if switching or series_start is None or series_end is None:
                        raise CannotDoThat("A whole series can be moved to another time, but "
                                      "not between a time and a whole day. Change the one "
                                      "occurrence, or make the series again.")
                    shift = new_start - before["start"]
                    length = new_end - new_start
                    moved_start = series_start + shift
                    moved_end = (moved_start + length) if isinstance(moved_start, datetime) \
                        else series_end + shift
                    patch["start"] = _to_google(moved_start, zone_name)
                    patch["end"] = _to_google(moved_end, zone_name)
                else:
                    patch["start"] = _to_google(new_start, zone_name, clearing=switching)
                    patch["end"] = _to_google(
                        new_end if isinstance(new_end, datetime) else new_end + timedelta(days=1),
                        zone_name, clearing=switching)
                all_day = not isinstance(new_start, datetime)
                changes.append("the time to " + said_span(new_start, new_end, all_day)
                               + (" for every occurrence" if series_raw is not None else ""))

        guests = [dict(one) for one in ((series_raw or raw).get("attendees") or [])]
        if add or remove or response:
            known = {str(one.get("email") or "").lower() for one in guests}
            added = []
            for address in add or ():
                address = str(address or "").strip()
                if address and address.lower() not in known:
                    guests.append({"email": address})
                    known.add(address.lower())
                    added.append(address)
            gone = {str(one or "").strip().lower() for one in remove or () if str(one or "").strip()}
            removed = [one.get("email") for one in guests
                       if str(one.get("email") or "").lower() in gone]
            guests = [one for one in guests if str(one.get("email") or "").lower() not in gone]
            if response:
                me = next((one for one in guests if one.get("self")), None)
                if me is None:
                    raise CannotDoThat(
                        "This calendar is not on that event's guest list, so there is no "
                        "invitation of its own to answer.")
                if me.get("responseStatus") != response:
                    me["responseStatus"] = response
                    changes.append(f"the answer to {RESPONSES.get(response, response)}")
            if added:
                changes.append("invited " + ", ".join(added))
            if removed:
                changes.append("took off " + ", ".join(removed))
            if added or removed or any(c.startswith("the answer") for c in changes):
                patch["attendees"] = guests

        if not patch:
            return before, before, []
        changed = await self._call("PATCH", self._event_path(calendar_id, target),
                                   params=self._send(notify), json_body=patch)
        if series_raw is not None:
            # The series was changed; what the person pointed at was one
            # occurrence of it, and that is what is said back.
            changed = await self._raw(calendar_id, event_id)
        return before, _an_event(changed, calendar, self.zone), changes

    def _moved(self, before: dict, start, end):
        """Where an event goes, keeping its length when only the start is given."""
        old_start, old_end = before["start"], before["end"]
        if start is None:
            start = old_start
        same_kind = isinstance(start, datetime) == isinstance(old_start, datetime)
        if end is None and same_kind and old_start is not None and old_end is not None:
            end = start + (old_end - old_start)
        return event_span(start, end)

    #: An event's own fields a change can touch, kept as Google holds them so that a change can be
    #: put back exactly (What Rouh did, `rouh/unrestricted.py`).
    KEPT_FIELDS = ("summary", "location", "description", "start", "end", "attendees")

    async def fields_of(self, calendar_id: str, event_id: str, *,
                        whole_series: bool = False) -> dict:
        """{"id", "fields"}: the event (or its whole series) as Google holds it now, for
        `put_fields`. A field it does not have is kept empty, so a field added is taken off."""
        raw = await self._raw(calendar_id, event_id)
        if whole_series and raw.get("recurringEventId"):
            raw = await self._raw(calendar_id, raw["recurringEventId"])
        empty = {"summary": "", "location": "", "description": "", "attendees": []}
        return {"id": raw.get("id") or event_id,
                "fields": {k: raw.get(k, empty.get(k)) for k in self.KEPT_FIELDS
                           if k in raw or k in empty}}

    async def put_fields(self, calendar_id: str, event_id: str, fields: dict) -> dict:
        """Set an event's fields back as `fields_of` read them, telling nobody."""
        body = {k: v for k, v in (fields or {}).items() if k in self.KEPT_FIELDS and v is not None}
        changed = await self._call("PATCH", self._event_path(calendar_id, event_id),
                                   params=self._send(False), json_body=body)
        return _an_event(changed, await self.about(calendar_id), self.zone)

    async def move_to(self, calendar_id: str, event_id: str, destination: str, *,
                      notify: bool = True) -> dict:
        """Take an event off one calendar and put it on another, as it is."""
        moved = await self._call(
            "POST", self._event_path(calendar_id, event_id) + "/move",
            params={"destination": destination, **self._send(notify)})
        return _an_event(moved, await self.about(destination), self.zone)

    async def delete(self, calendar_id: str, event_id: str, *, whole_series: bool = False,
                     notify: bool = True) -> dict:
        """Delete one event, or the whole series one occurrence belongs to.

        What was deleted is read first and handed back, so what is said is
        what Google held rather than what anybody remembered.
        """
        calendar = await self.about(calendar_id)
        raw = await self._raw(calendar_id, event_id)
        target = event_id
        if whole_series and raw.get("recurringEventId"):
            target = raw["recurringEventId"]
        await self._call("DELETE", self._event_path(calendar_id, target),
                         params=self._send(notify))
        return _an_event(raw, calendar, self.zone)

    async def restore(self, calendar_id: str, event_id: str, *,
                      notify: bool = False) -> dict:
        """Bring a deleted (cancelled) event back, as the very same event.

        Google keeps a deleted event on its organiser's calendar with its
        status set to cancelled, "so that they can be restored (undeleted)",
        and setting that one field back to confirmed is the restoring
        (https://developers.google.com/workspace/calendar/api/v3/reference/events,
        `status`). So this reads the event first, patches its status and
        nothing else - never a new event, never its guests, time, call, words
        or rules - reads it again, and checks that it came back whole and that
        an ordinary listing of its time now shows it.

        An event that is not cancelled is left alone and said to be so, which
        is what makes a second call harmless. One Google no longer holds, or
        holds only the id of, is said plainly and nothing is made in its
        place. Nobody is emailed unless `notify`.

        Returns `{"before", "after", "restored", "changed", "listed"}`:
        `restored` is False for the call that found nothing to do, `changed`
        names any detail that differs after (which should be none), and
        `listed` is whether the listing shows it.
        """
        calendar = await self.about(calendar_id)
        try:
            raw = await self._raw(calendar_id, event_id)
        except GoogleSaidNo as exc:
            if exc.status in (404, 410):
                raise CannotDoThat(
                    f"Google no longer holds event {event_id} on {calendar['name']}: it has "
                    f"been purged, or it was never on that calendar. Nothing was restored "
                    f"and nothing was made in its place.") from exc
            raise
        before = _an_event(raw, calendar, self.zone)
        if raw.get("status") != "cancelled":
            return {"before": before, "after": before, "restored": False,
                    "changed": [], "listed": None}
        if not raw.get("start"):
            # "Deleted events are only guaranteed to have the id field
            # populated": confirming one of those would bring back an empty
            # event, which is not the event the person meant.
            raise CannotDoThat(
                f"Google keeps only the id of event {event_id} now, not its title or its "
                f"time, so restoring it would bring back an empty event. Nothing was "
                f"restored and nothing was made in its place.")
        if not calendar["writable"] and calendar["access"]:
            raise CannotDoThat(
                f"This account may only read {calendar['name']}, so it cannot restore an "
                f"event on it. Nothing was changed.")
        if raw.get("recurringEventId"):
            series = await self._raw(calendar_id, raw["recurringEventId"])
            if series.get("status") == "cancelled":
                raise CannotDoThat(
                    f"This is one occurrence of a repeating event whose whole series was "
                    f"deleted. Restoring it means restoring the series, by its own event "
                    f"id {raw['recurringEventId']}, which brings every occurrence back. "
                    f"Nothing was changed.")
        await self._call("PATCH", self._event_path(calendar_id, event_id),
                         params=self._send(notify), json_body={"status": "confirmed"})
        # Read again rather than trust the answer to the patch.
        now = await self._raw(calendar_id, event_id)
        after = _an_event(now, calendar, self.zone)
        if now.get("status") == "cancelled":
            raise CannotDoThat(
                f"Google took the request but {before['title']!r} is still cancelled. Only "
                f"the organiser's calendar ({before['organiser'] or 'not said'}) can bring "
                f"a deleted event back. Nothing was made in its place.")
        listed = False
        start, end = _from_google(now.get("start"), self.zone), _from_google(now.get("end"),
                                                                             self.zone)
        if start is not None and end is not None:
            shown = await self.events(start, end, calendar_ids=[calendar_id],
                                      limit=MAX_EVENTS_LISTED)
            listed = any(one["id"] == event_id or one["series"] == event_id
                         for one in shown["events"])
        return {"before": before, "after": after, "restored": True,
                "changed": restore_changed(raw, now), "listed": listed}
