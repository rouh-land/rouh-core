"""Reading a calendar: which calendars the account can see, which one a person means, the events on
them, and when somebody is busy. It is one part of `Calendar` (`calendar.py`), which holds the
account and makes every request; nothing here changes anything at Google.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime

from ..google_oauth import NeedsReconnect, NotConnected
from .calendar_words import (ACCESS_ORDER, EVENTS_LISTED, MAX_CALENDARS, MAX_EVENTS_LISTED,
                             NotOnThisAccount, _a_calendar, _an_event, _from_google, _moment,
                             _rfc3339)
from .common import GoogleSaidNo, SeveralOfThose


class CalendarReading:
    """The part of `Calendar` that only reads."""

    # --- which calendars -----------------------------------------------------

    async def calendars(self) -> list[dict]:
        """Every calendar on the account's list: its own first, then shared ones.

        A calendar somebody shared with the account is on this list once it
        has been added to it, which Google does by itself for some shares and
        which `add` does for the rest.
        """
        if self._list is not None:
            return self._list
        found: list[dict] = []
        page = ""
        while len(found) < MAX_CALENDARS:
            params = {"maxResults": 250}
            if page:
                params["pageToken"] = page
            got = await self._call("GET", "/users/me/calendarList", params=params)
            found.extend(_a_calendar(one) for one in got.get("items") or [])
            page = got.get("nextPageToken") or ""
            if not page:
                break
        # Whose each one is. The account's own main calendar is `primary`; the
        # person's own is the one whose id is their address, which is how a
        # calendar they shared with a Google account of Rouh's own arrives.
        mine = (self._who.email or "").strip().lower()
        for one in found:
            one["theirs"] = bool(mine) and one["id"].lower() == mine
        found.sort(key=lambda one: (not one["theirs"], not one["primary"],
                                    ACCESS_ORDER.get(one["access"], len(ACCESS_ORDER)),
                                    one["name"].lower()))
        self._list = found[:MAX_CALENDARS]
        return self._list

    async def usual(self) -> str:
        """The calendar a person means by "my calendar", when they name none.

        Their own, when it is on the list and this account may write to it:
        Rouh may be connected to a Google account of its own that the person
        shared their calendar with, and then "put it in my calendar" means
        theirs, not the account's. Otherwise the account's own main calendar.
        """
        for one in await self.calendars():
            if one["theirs"] and one["writable"]:
                return one["id"]
        return "primary"

    async def find_event(self, event_id: str, calendar: str = "") -> str:
        """Which calendar an event is on, when it was not said.

        The usual calendar first, then every other on the list, and the first
        that holds it is the answer. A listing always says which calendar each
        event is on, so this is only the net under a call that left it out.
        """
        if calendar:
            return await self.calendar_id(calendar)
        first = await self.usual()
        tried = [first] + [one["id"] for one in await self.calendars()
                           if one["id"] != first and one["access"] != "freeBusyReader"]
        refused: Exception | None = None
        for calendar_id in tried:
            try:
                await self._raw(calendar_id, event_id)
                return calendar_id
            except GoogleSaidNo as exc:
                refused = refused or exc
        raise refused or GoogleSaidNo(f"There is no event {event_id} on any calendar here.")

    async def about(self, calendar_id: str) -> dict:
        """One calendar from the list, or as much as is known of one that is not on it."""
        wanted = (calendar_id or "").strip()
        for one in await self.calendars():
            if one["id"] == wanted or (wanted == "primary" and one["primary"]):
                return one
        return {"id": wanted, "name": wanted, "real_name": "", "primary": False,
                "access": "", "can": "", "writable": True, "zone": "", "about": "",
                "hidden": False, "made_by": "", "theirs": False}

    async def calendar_id(self, name_or_id: str) -> str:
        """The calendar a person means, by its name on the list or by its id.

        Left out, it is `usual`; "primary" is the account's own. Otherwise an id first,
        then a name exactly, then a name containing the words - and a name that
        fits two calendars is said back with both rather than chosen between,
        for the same reason `Drive.folder_id` does. An address that is on no
        calendar here is taken at its word, because a calendar shared with the
        account can be read before it is on the list.
        """
        wanted = (name_or_id or "").strip()
        if not wanted:
            return await self.usual()
        if wanted.lower() == "primary":
            return "primary"
        calendars = await self.calendars()
        lowered = wanted.lower()
        for one in calendars:
            if one["id"].lower() == lowered:
                return one["id"]
        exact = [one for one in calendars
                 if lowered in (one["name"].lower(), one["real_name"].lower())]
        if len(exact) == 1:
            return exact[0]["id"]
        near = exact or [one for one in calendars
                         if lowered in one["name"].lower() or lowered in one["real_name"].lower()]
        if len(near) == 1:
            return near[0]["id"]
        if near:
            lines = [f"{one['name']!r} - id {one['id']}" for one in near]
            raise SeveralOfThose(
                f"There is more than one calendar called {wanted!r} on this account, "
                f"so I have not guessed. Say which one by its id:\n" + "\n".join(lines))
        if "@" in wanted:
            return wanted
        names = ", ".join(repr(one["name"]) for one in calendars) or "none at all"
        raise NotOnThisAccount(
            f"There is no calendar called {wanted!r} on this account. The calendars it "
            f"can see are {names}.")

    # --- reading events ------------------------------------------------------

    async def events(self, start, end, *, calendar_ids=(), text: str = "",
                     limit: int = EVENTS_LISTED) -> dict:
        """Every event between two moments, on every calendar or the ones named.

        Each calendar is asked at the same moment rather than one after
        another, so ten calendars cost one round trip's wait. Repeating events
        come back as the occurrences that fall inside the window
        (`singleEvents`), which is what "what do I have on Thursday" means.

        A calendar that cannot be read does not lose the others: it is named
        in `trouble` and the rest are answered. A calendar shared as free and
        busy only has no events to list, so its busy times are asked for
        instead and come back in `busy`.

        Returns `{"events", "busy", "trouble", "calendars", "cut"}`.
        """
        want = max(1, min(int(limit or EVENTS_LISTED), MAX_EVENTS_LISTED))
        listed = await self.calendars()
        if calendar_ids:
            chosen = [await self.about(one) for one in calendar_ids]
        else:
            chosen = [one for one in listed if not one["hidden"]]
        readable = [one for one in chosen if one["access"] != "freeBusyReader"]
        busy_only = [one for one in chosen if one["access"] == "freeBusyReader"]
        bounds = {"timeMin": _rfc3339(start, self.zone), "timeMax": _rfc3339(end, self.zone)}

        async def one_calendar(calendar: dict) -> list[dict]:
            params = {**bounds, "singleEvents": "true", "orderBy": "startTime",
                      "maxResults": want, "timeZone": self.zone.key}
            if text:
                params["q"] = text
            got = await self._call("GET", self._event_path(calendar["id"]), params=params)
            return [_an_event(raw, calendar, self.zone) for raw in got.get("items") or []
                    if raw.get("status") != "cancelled"]

        answers = await asyncio.gather(*(one_calendar(one) for one in readable),
                                       return_exceptions=True)
        found: list[dict] = []
        trouble: list[str] = []
        for calendar, answer in zip(readable, answers):
            if isinstance(answer, (NotConnected, NeedsReconnect)):
                # The connection itself, not this calendar: every other
                # calendar would say the same, so it is said once, as itself.
                raise answer
            if isinstance(answer, BaseException):
                trouble.append(f"{calendar['name']} could not be read: {answer}")
                continue
            found.extend(answer)
        busy: list[dict] = []
        if busy_only and not text:
            busy, more = await self._busy(busy_only, bounds)
            trouble.extend(more)
        found.sort(key=lambda one: (_moment(one["start"], self.zone), one["title"].lower()))
        # Which calendars were really asked: a search has no words to match on
        # a free-and-busy calendar, so it is not said to have looked there.
        asked = readable + (busy_only if not text else [])
        return {"events": found[:want], "busy": busy, "trouble": trouble,
                "calendars": asked, "cut": max(0, len(found) - want)}

    async def holiday_events(self, calendar_id: str, start: date, end: date) -> list[dict]:
        """The raw events of a public calendar between two days, read without adding it to the
        account's list: Google's holiday calendars (Public holidays read from Google, night 34,
        `rouh/public_holidays.py`). Raises as every call does when Google has no such calendar."""
        params = {"timeMin": f"{start.isoformat()}T00:00:00Z", "timeMax": f"{end.isoformat()}T00:00:00Z",
                  "singleEvents": "true", "orderBy": "startTime", "maxResults": 250}
        got = await self._call("GET", self._event_path(calendar_id), params=params)
        return list(got.get("items") or [])

    async def _busy(self, calendars: list[dict], bounds: dict) -> tuple[list[dict], list[str]]:
        """When each free-and-busy-only calendar is busy, and nothing else about it."""
        got = await self._call("POST", "/freeBusy", json_body={
            **bounds, "timeZone": self.zone.key,
            "items": [{"id": one["id"]} for one in calendars]})
        out, trouble = [], []
        answered = got.get("calendars") or {}
        for calendar in calendars:
            entry = answered.get(calendar["id"]) or {}
            for error in entry.get("errors") or []:
                trouble.append(f"{calendar['name']} would not say when it is busy: "
                               f"{error.get('reason') or 'no reason given'}")
            for block in entry.get("busy") or []:
                out.append({"calendar": calendar["name"], "calendar_id": calendar["id"],
                            "start": _from_google({"dateTime": block.get("start")}, self.zone),
                            "end": _from_google({"dateTime": block.get("end")}, self.zone)})
        out.sort(key=lambda one: _moment(one["start"], self.zone))
        return out, trouble

    async def free_busy(self, ids, start: datetime, end: datetime) -> dict[str, dict]:
        """When each calendar is busy between two moments, by Google's free/busy query: a
        colleague's main calendar is named by their address, and in one Google Workspace their
        busy times are shown to the others unless they hid them (When others are free,
        `rouh/free_busy.py`). {id: {"busy": [(start, end)], "trouble": "" or Google's reason}},
        each time on the person's clock; nothing else about any event is told."""
        ids = [str(one).strip() for one in ids if str(one or "").strip()][:50]
        if not ids:
            return {}
        got = await self._call("POST", "/freeBusy", json_body={
            "timeMin": _rfc3339(start, self.zone), "timeMax": _rfc3339(end, self.zone),
            "timeZone": self.zone.key, "items": [{"id": one} for one in ids]})
        answered = got.get("calendars") or {}
        out: dict[str, dict] = {}
        for one in ids:
            entry = answered.get(one) or {}
            reasons = [str(e.get("reason") or "") for e in entry.get("errors") or []]
            spans = []
            for block in entry.get("busy") or []:
                a = _from_google({"dateTime": block.get("start")}, self.zone)
                b = _from_google({"dateTime": block.get("end")}, self.zone)
                if isinstance(a, datetime) and isinstance(b, datetime):
                    spans.append((a, b))
            out[one] = {"busy": sorted(spans), "trouble": ", ".join(r for r in reasons if r)
                        or ("" if one in answered else "notFound")}
        return out

    async def _raw(self, calendar_id: str, event_id: str) -> dict:
        return await self._call("GET", self._event_path(calendar_id, event_id))

    async def event(self, calendar_id: str, event_id: str) -> dict:
        """One event, whole: its guests and their answers, its call, its words."""
        raw = await self._raw(calendar_id, event_id)
        return _an_event(raw, await self.about(calendar_id), self.zone)
