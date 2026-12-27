"""Calendar: calendars and their events, read and written in the person's own
time zone.

This file is the door: the client itself, with how it asks Google, which calendars are on the
account's list, and making a calendar and sharing it. Reading is `calendar_reading.py`, changing
events is `calendar_changes.py`, and the words and times both use are `calendar_words.py`; what the
rest of Rouh uses of theirs is importable from here.
"""
from __future__ import annotations

import urllib.parse
from typing import TYPE_CHECKING

from ..google_oauth import CALENDAR_NEEDED, CALENDAR_SCOPE, NeedsMoreAccess
from ..tenancy import Identity
from .calendar_changes import CalendarChanges
from .calendar_reading import CalendarReading
from .calendar_words import (ACCESS_ORDER, ACCESS_WORDS, DEFAULT_MINUTES, EVENTS_LISTED,
                             LOOK_AHEAD_DAYS, MAKING_CALENDARS_NEEDS, MAX_CALENDARS,
                             MAX_EVENTS_LISTED, NEW_CALENDAR_ZONE, NotOnThisAccount, RESPONSES,
                             SEARCH_REACH_DAYS, SECONDARY_CALENDAR, SHARE_ROLES, WRITABLE,
                             _a_calendar, event_span, listing_window, must_be_one_address,
                             restore_changed, said_day, said_span, when_given, zone_of_person)
from .common import CannotDoThat, GoogleSaidNo

if TYPE_CHECKING:
    from .clients import GoogleClients


class Calendar(CalendarReading, CalendarChanges):
    """Google Calendar: every calendar the account can see, and the events on them.

    Its own calendars and every calendar somebody has shared with it, read and
    written alike. Every request names `CALENDAR_SCOPE`, so a connection made
    before Rouh asked for calendars is told so before anything goes out, and
    nothing else it can do is stopped for it (`google_oauth.CHECKED_PER_CALL`).

    Every time in and out is on the person's clock (`zone_of_person`).
    """

    def __init__(self, clients: GoogleClients, who: Identity) -> None:
        self._clients = clients
        self._who = who
        self.zone = zone_of_person()
        #: The account's calendar list, read once per tool call at most. A
        #: Calendar is made for one call (`GoogleDesk.services`), so this is
        #: never older than the sentence it is used in.
        self._list: list[dict] | None = None

    def _url(self, path: str) -> str:
        return self._clients.base("calendar") + "/calendar/v3" + path

    @staticmethod
    def _id(value: str) -> str:
        # A calendar id is often an email address and a holiday calendar's has
        # a '#' in it, so nothing in either is left for the URL to read.
        return urllib.parse.quote(str(value or ""), safe="")

    def _event_path(self, calendar_id: str, event_id: str = "") -> str:
        path = f"/calendars/{self._id(calendar_id)}/events"
        return path + (f"/{self._id(event_id)}" if event_id else "")

    async def _call(self, method: str, path: str, **kw):
        kw.setdefault("without_it", CALENDAR_NEEDED)
        return await self._clients.call(
            self._who, method, self._url(path), needs_scope=CALENDAR_SCOPE, **kw)

    def _may_make_calendars(self) -> None:
        """Refuse up front, naming the scope, when the grant cannot make or share one.

        `calendars.insert` and every `acl` call need the whole Calendar scope;
        the narrower ones Google offers (`calendar.events`, `calendar.readonly`
        and the rest) do not reach them. Checked before anything is read, so
        what the person hears is this sentence and not the general one about
        calendars.
        """
        self._clients._must_hold(self._who, CALENDAR_SCOPE, MAKING_CALENDARS_NEEDS)

    # --- what is on the account's list ----------------------------------------

    async def add(self, calendar_id: str) -> dict:
        """Put a calendar somebody shared with this account onto its list.

        It changes nothing but the list: nobody's events, and nobody's sharing.
        Google refuses it unless the calendar's owner has shared it with this
        account, or made it public.
        """
        got = await self._call("POST", "/users/me/calendarList",
                               json_body={"id": (calendar_id or "").strip()})
        self._list = None
        return _a_calendar(got)

    async def remove(self, calendar_id: str) -> dict:
        """Take a calendar off the account's list, so Rouh no longer reads it or acts on it.

        It is `add` the other way round (`calendarList.delete`): nobody's events
        and nobody's sharing change, and the calendar itself is not deleted, so
        it can be added again by its id. The account's own main calendar cannot
        leave its list; disconnecting the account is how that one goes.
        """
        wanted = (calendar_id or "").strip()
        calendar = await self.about(wanted)
        if calendar["primary"] or wanted.lower() == "primary":
            raise GoogleSaidNo("It is this account's own calendar, which cannot leave its "
                               "list. Disconnect the account to stop Rouh reading it.")
        await self._call("DELETE", "/users/me/calendarList/" + self._id(wanted))
        self._list = None
        return calendar

    # --- making a calendar, and who it is shared with --------------------------

    async def create_calendar(self, name: str, *, account: str, description: str = "",
                              zone: str = NEW_CALENDAR_ZONE) -> dict:
        """Make a new secondary calendar on this account, and see it is on its list.

        `account` is the connected Google account's address. A calendar that
        account already made under the same name is handed back rather than
        made twice, with `made` false, because "make us a calendar" said twice
        is one calendar. Google puts a calendar on its maker's list by itself;
        if it ever has not, it is added, so the next list_calendars has it.
        """
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        self._may_make_calendars()
        name = (name or "").strip()
        if not name:
            raise CannotDoThat("Say what to call the calendar.")
        zone = (zone or "").strip() or NEW_CALENDAR_ZONE or getattr(self.zone, "key", "") or "UTC"
        try:
            ZoneInfo(zone)
        except (ZoneInfoNotFoundError, ValueError):
            raise CannotDoThat(
                f"{zone!r} is not a time zone I know. Give one like Europe/Lisbon, "
                f"Asia/Tokyo or America/Los_Angeles.") from None
        maker = (account or "").strip().lower()
        for one in await self._listing_to_make():
            if (maker and one["made_by"].lower() == maker
                    and name.lower() in (one["real_name"].lower(), one["name"].lower())):
                return dict(one, made=False)
        body = {"summary": name, "timeZone": zone}
        if (description or "").strip():
            body["description"] = description.strip()
        made = await self._call("POST", "/calendars", json_body=body,
                                without_it=MAKING_CALENDARS_NEEDS)
        calendar_id = made.get("id") or ""
        self._list = None
        try:
            entry = await self._call(
                "GET", f"/users/me/calendarList/{self._id(calendar_id)}")
        except GoogleSaidNo:
            entry = await self._call("POST", "/users/me/calendarList",
                                     json_body={"id": calendar_id})
        return dict(_a_calendar({**made, **entry}), made=True)

    async def owned(self, name_or_id: str, *, account: str) -> dict:
        """The calendar a person means, when it is one this account made itself.

        Who a calendar is shared with is only ever changed on a calendar Rouh's
        own Google account made: never the person's own calendar, never the
        account's main one, and never one somebody else shared with it, even
        when they gave it the right to change who sees it. So the calendar has
        to be a secondary one, and Google itself has to say this account made
        it (`dataOwner`), read fresh from Google rather than from the list.
        Anything else is refused before anything is changed.
        """
        self._may_make_calendars()
        wanted = (name_or_id or "").strip()
        if not wanted:
            raise CannotDoThat("Say which calendar, by its name or its id.")
        maker = (account or "").strip().lower()
        if not maker:
            raise CannotDoThat(
                "I cannot tell which Google account is connected, so I cannot tell "
                "whether it made that calendar. Nothing was changed.")
        await self._listing_to_make()
        calendar_id = await self.calendar_id(wanted)
        about = await self.about(calendar_id)
        said = about["name"] if about["name"] != calendar_id else calendar_id
        person = (self._who.email or "").strip().lower()
        if (calendar_id.lower() in ("primary", maker, person)
                or not calendar_id.lower().endswith(SECONDARY_CALENDAR)):
            raise CannotDoThat(
                f"{said!r} is not a calendar {account} made, and I only ever change who "
                f"can see a calendar Rouh made itself with create_calendar - never a "
                f"person's own calendar, and never this account's main one. Nothing was "
                f"changed.")
        raw = await self._call("GET", f"/calendars/{self._id(calendar_id)}")
        made_by = str(raw.get("dataOwner") or "").strip().lower()
        if made_by != maker:
            raise CannotDoThat(
                f"{said!r} was not made by {account}"
                + (f" but by {made_by}" if made_by else "")
                + ", so who can see it is not Rouh's to change: only its owner can "
                  "share it, in Google Calendar. Nothing was changed.")
        return {"id": calendar_id, "name": raw.get("summary") or said}

    async def _listing_to_make(self) -> list[dict]:
        """The calendar list, read first by making and sharing, and said so if refused.

        It is the first request either sends, so a token Google refuses for want
        of the Calendar scope is refused here, and what is said is the sentence
        that names the scope rather than the general one about calendars.
        """
        try:
            return await self.calendars()
        except NeedsMoreAccess:
            raise NeedsMoreAccess(MAKING_CALENDARS_NEEDS) from None

    def _acl_path(self, calendar_id: str, rule_id: str = "") -> str:
        path = f"/calendars/{self._id(calendar_id)}/acl"
        return path + (f"/{self._id(rule_id)}" if rule_id else "")

    async def sharing(self, calendar_id: str) -> list[dict]:
        """Everybody who has access to a calendar, and at which role.

        Each is `who` (an address, a domain, or "" for the public), `kind`
        (Google's scope type: user, group, domain or default) and `role`. The
        calendar's own entry for itself, which Google lists as an owner of it,
        is left out: it is not a person, and nothing could take it away.
        """
        found: list[dict] = []
        page = ""
        while True:
            params = {"maxResults": 250}
            if page:
                params["pageToken"] = page
            got = await self._call("GET", self._acl_path(calendar_id), params=params,
                                   without_it=MAKING_CALENDARS_NEEDS)
            for rule in got.get("items") or []:
                scope = rule.get("scope") or {}
                who = str(scope.get("value") or "")
                if who.lower() == calendar_id.lower():
                    continue
                found.append({"rule": rule.get("id") or "", "kind": scope.get("type") or "",
                              "who": who, "role": rule.get("role") or ""})
            page = got.get("nextPageToken") or ""
            if not page:
                return found

    @staticmethod
    def _rule_for(rules: list[dict], email: str) -> dict | None:
        return next((one for one in rules
                     if one["kind"] == "user" and one["who"].lower() == email.lower()), None)

    async def share(self, calendar_id: str, email: str, role: str, *,
                    notify: bool = True) -> tuple[str, str]:
        """Give one person access to a calendar at a role, or change theirs.

        Only ever to one email address: the scope is always a user, never a
        domain and never the public, whatever is asked. Gives back what it did,
        "added", "changed" or "unchanged", and the role they had before ("" for
        somebody who had none). Google emails them about it unless `notify` is
        false.
        """
        email = must_be_one_address(email)
        if role not in SHARE_ROLES:
            raise CannotDoThat("A calendar is shared as " + ", ".join(SHARE_ROLES) + ".")
        had = self._rule_for(await self.sharing(calendar_id), email)
        sends = {"sendNotifications": "true" if notify else "false"}
        if had is None:
            await self._call("POST", self._acl_path(calendar_id), params=sends,
                             json_body={"role": role,
                                        "scope": {"type": "user", "value": email}},
                             without_it=MAKING_CALENDARS_NEEDS)
            return "added", ""
        if had["role"] == role:
            return "unchanged", role
        await self._call("PATCH", self._acl_path(calendar_id, had["rule"]), params=sends,
                         json_body={"role": role}, without_it=MAKING_CALENDARS_NEEDS)
        return "changed", had["role"]

    async def unshare(self, calendar_id: str, email: str) -> str:
        """Take one person's access to a calendar away. Gives back the role they had,
        or "" when they had none and nothing was asked of Google."""
        email = must_be_one_address(email)
        had = self._rule_for(await self.sharing(calendar_id), email)
        if had is None:
            return ""
        await self._call("DELETE", self._acl_path(calendar_id, had["rule"]),
                         without_it=MAKING_CALENDARS_NEEDS)
        return had["role"]
