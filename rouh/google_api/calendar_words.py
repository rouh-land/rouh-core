"""What the Calendar client says and reads: its limits and roles in a person's words, a time as a tool
gives it and as Google takes it, when an event is as it would be read out, and Google's own answers
(a calendar, a guest, an event) made into the dicts the rest of Rouh reads. Nothing here asks Google
anything; the client that does is `calendar.py`.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from ..google_oauth import CALENDAR_SCOPE
from .common import CannotDoThat, _text_of_html


#: How many events a listing gives back when it is not told, and the most it
#: ever does. Fifty is a fortnight of a busy working calendar; two hundred and
#: fifty is Google's own default page and more than anybody listens to.
EVENTS_LISTED = 50
MAX_EVENTS_LISTED = 250

#: How far a listing looks when it is given no times: the next week, from the
#: start of today. A search with words and no times looks a year either way,
#: because "when is the dentist" may be last month or next.
LOOK_AHEAD_DAYS = 7
SEARCH_REACH_DAYS = 366

#: The most calendars one account's list is read to. A person sees perhaps a
#: dozen; this is only a ceiling on a list somebody filled with subscriptions.
MAX_CALENDARS = 100

#: How long an event is when it is given a start and nothing else.
DEFAULT_MINUTES = 60

#: What each of Google's four access roles lets this account do, said the way
#: a person would say it. `freeBusyReader` is the one worth reading twice: a
#: calendar shared that way shows when its owner is busy and nothing else, so
#: its events are never listed, only its busy times.
ACCESS_WORDS = {
    "owner": "can change everything, including who it is shared with",
    "writer": "can add, change and delete events",
    "reader": "can see every event, and change nothing",
    "freeBusyReader": "can see only when it is busy",
}

#: The roles an event may be written with.
WRITABLE = ("owner", "writer")

#: The order calendars are listed in after the person's own and the account's
#: own: the ones Rouh may change first, then the ones it may only read.
ACCESS_ORDER = {"owner": 0, "writer": 1, "reader": 2, "freeBusyReader": 3}

#: An invitation's answer, as Google names it and as a person says it.
RESPONSES = {
    "accepted": "accepted",
    "declined": "declined",
    "tentative": "said maybe",
    "needsAction": "has not answered",
}


#: The time zone a calendar Rouh makes keeps when it is not told one: blank,
#: which is where the person lives now, their own clock (`zone_of_person`), as
#: Petar asked on 12 October 2026. It was a place written here until
#: 20 October 2026; it is nobody's now. A calendar's zone is only where its new
#: events start on Google's screen; every time Rouh writes carries its own
#: zone anyway.
NEW_CALENDAR_ZONE = ""

#: What a person hears when making a calendar, or changing who one is shared
#: with, finds the grant without the whole Calendar scope. Unlike
#: `CALENDAR_NEEDED` it names the scope, because a narrower calendar grant
#: reads and writes events perfectly well and still cannot do this, and what
#: has to be fixed is that one permission on Google's consent screen.
MAKING_CALENDARS_NEEDS = (
    f"Making a calendar, and changing who a calendar is shared with, need the whole "
    f"Google Calendar permission, {CALENDAR_SCOPE}, and this Google connection was "
    f"not given it: a narrower calendar permission is not enough. The connected "
    f"account has to consent again: open Settings, press Grant the new access (or "
    f"Connect Google), allow Google Calendar on Google's screen, and ask me again. "
    f"Nothing was made or shared.")

#: The four roles a calendar can be shared with somebody at, widest last, and
#: what each lets that person do, said the way a person would say it.
SHARE_ROLES = {
    "freeBusyReader": "see only when it is busy",
    "reader": "see every event",
    "writer": "add, change and delete events",
    "owner": "change everything, including who it is shared with, and delete it",
}

#: Every secondary calendar's id ends with this. A person's own calendar's id
#: is their address, and a calendar Rouh may change the sharing of is never
#: one of those (`Calendar.owned`).
SECONDARY_CALENDAR = "@group.calendar.google.com"

#: Something that is one email address and nothing else.
_ONE_ADDRESS = re.compile(r"[^@\s,;<>\"']+@[^@\s,;<>\"']+\.[^@\s,;<>\"']+")


class NotOnThisAccount(RuntimeError):
    """A calendar name this account has nothing called, with what it does have.

    Like `SeveralOfThose`, not a refusal from Google: the list was read and
    the name is not on it. The message is every calendar that is, so the
    person hears what to say instead, and it is shown as it is.
    """


def zone_of_person():
    """Where the person is, which is the clock every calendar time is read on.

    `clock.zone()`, because that is the clock the model is told "now" is on: a
    time it gives with no offset means the same wall clock as the one in its
    own prompt, and every time it is given back is on it too.
    """
    from ..clock import zone

    return zone()


def when_given(value, zone=None) -> date | datetime | None:
    """A time a tool was given, read the way the person meant it.

    "2026-09-25" is a whole day. "2026-09-25T15:00" is three in the afternoon
    on the person's clock. A time with its own offset, or a Z, keeps it and is
    then said back on the person's clock. Nothing gives None.
    """
    text = str(value or "").strip()
    if not text:
        return None
    zone = zone or zone_of_person()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            raise CannotDoThat(f"{text!r} is not a day on the calendar.") from None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{1,2}:\d{2}(:\d{2})?", text):
        text = text.replace(" ", "T", 1)
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise CannotDoThat(
            f"{text!r} is not a time I can read. Give a whole day as 2026-09-25 and a "
            f"time as 2026-09-25T15:00, on the person's own clock.") from None
    if moment.tzinfo is None:
        return moment.replace(tzinfo=zone)
    return moment.astimezone(zone)


def _from_google(part: dict, zone) -> date | datetime | None:
    """One end of an event as Google holds it: a moment, or a whole day."""
    part = part or {}
    if part.get("dateTime"):
        try:
            return datetime.fromisoformat(
                str(part["dateTime"]).replace("Z", "+00:00")).astimezone(zone)
        except ValueError:
            return None
    if part.get("date"):
        try:
            return date.fromisoformat(str(part["date"]))
        except ValueError:
            return None
    return None


def _to_google(value: date | datetime, zone_name: str, *, clearing: bool = False) -> dict:
    """One end of an event the way Google takes it.

    A moment carries its offset and the zone it belongs to, which a repeating
    event must have. `clearing` is for a change from a timed event to a whole
    day or back: a PATCH merges objects, so the half that is no longer true
    has to be said to be empty or Google keeps both.
    """
    if isinstance(value, datetime):
        out = {"dateTime": value.isoformat(timespec="seconds"), "timeZone": zone_name}
        if clearing:
            out["date"] = None
        return out
    out = {"date": value.isoformat()}
    if clearing:
        out["dateTime"] = None
    return out


def _rfc3339(value: date | datetime, zone) -> str:
    """A bound for a listing, which Google takes only as a moment with an offset."""
    if not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day, tzinfo=zone)
    return value.isoformat(timespec="seconds")


def _moment(value: date | datetime | None, zone) -> datetime:
    """Something to sort by: a whole day counts from its midnight."""
    if value is None:
        return datetime.max.replace(tzinfo=timezone.utc)
    if isinstance(value, datetime):
        return value
    return datetime(value.year, value.month, value.day, tzinfo=zone)


def event_span(start, end, minutes=None) -> tuple[date | datetime, date | datetime]:
    """Where an event begins and ends, from what a person said.

    A whole-day event's end is the last day it covers, the way a person says
    "Monday to Wednesday"; `_to_google` is given the day after, which is what
    Google means by an end. A timed event with no end lasts `minutes`, or an
    hour.
    """
    if start is None:
        raise CannotDoThat("Say when it starts.")
    if isinstance(start, datetime):
        if end is None:
            end = start + timedelta(minutes=int(minutes or DEFAULT_MINUTES))
        elif not isinstance(end, datetime):
            raise CannotDoThat("It starts at a time, so give its end as a time too, "
                          "like 2026-09-25T16:00.")
        if end <= start:
            raise CannotDoThat("It has to end after it starts.")
        return start, end
    if end is None:
        end = start
    elif isinstance(end, datetime):
        raise CannotDoThat("A whole-day event ends on a day, not at a time: give its "
                      "last day, like 2026-09-26.")
    if end < start:
        raise CannotDoThat("Its last day cannot be before its first.")
    return start, end


def listing_window(start, end, *, searching: bool = False,
                   zone=None) -> tuple[datetime, datetime]:
    """The two moments a listing runs between, from what the tool was given.

    A day alone is the whole of that day, so "what do I have tomorrow" is
    tomorrow's date and nothing else, and a day given as the end includes it.
    A time is that moment. Nothing at all is the next `LOOK_AHEAD_DAYS` from
    the start of today, or, when there are words to search for, a year either
    side of today.
    """
    zone = zone or zone_of_person()
    today = datetime.now(zone).date()

    def midnight(day: date) -> datetime:
        return datetime(day.year, day.month, day.day, tzinfo=zone)

    if start is None and end is None:
        if searching:
            return (midnight(today - timedelta(days=SEARCH_REACH_DAYS)),
                    midnight(today + timedelta(days=SEARCH_REACH_DAYS + 1)))
        return midnight(today), midnight(today + timedelta(days=LOOK_AHEAD_DAYS))
    if start is None:
        start = today
    begin = start if isinstance(start, datetime) else midnight(start)
    if end is None:
        finish = (begin + timedelta(days=LOOK_AHEAD_DAYS) if isinstance(start, datetime)
                  else midnight(start + timedelta(days=1)))
    else:
        finish = end if isinstance(end, datetime) else midnight(end + timedelta(days=1))
    if finish <= begin:
        raise CannotDoThat("The end of that span is before its start.")
    return begin, finish


def said_day(value: date | datetime) -> str:
    """'Thursday 25 September 2026'."""
    return f"{value:%A} {value.day} {value:%B %Y}"


def said_span(start, end, all_day: bool) -> str:
    """When an event is, the way it would be read out.

    'Thursday 25 September 2026, 15:00-16:00', 'Thursday 25 September 2026,
    all day', and an event that runs past midnight says both days.
    """
    if start is None:
        return "at a time Google did not say"
    if all_day or not isinstance(start, datetime):
        if end is None or end == start:
            return f"{said_day(start)}, all day"
        return f"{said_day(start)} to {said_day(end)}, all day"
    if end is None:
        return f"{said_day(start)}, {start:%H:%M}"
    if end.date() == start.date():
        return f"{said_day(start)}, {start:%H:%M}-{end:%H:%M}"
    return f"{said_day(start)}, {start:%H:%M} to {said_day(end)}, {end:%H:%M}"


def _a_calendar(raw: dict) -> dict:
    """One calendar on the account's list, keyed the way a person names things."""
    own_name = raw.get("summaryOverride") or raw.get("summary") or raw.get("id") or ""
    access = raw.get("accessRole") or "reader"
    return {
        "id": raw.get("id") or "",
        "name": own_name,
        "real_name": raw.get("summary") or "",
        "primary": bool(raw.get("primary")),
        "access": access,
        "can": ACCESS_WORDS.get(access, access),
        "writable": access in WRITABLE,
        "zone": raw.get("timeZone") or "",
        "about": (raw.get("description") or "").strip(),
        "hidden": bool(raw.get("hidden")),
        # The account that made it, which Google says only of a secondary
        # calendar: what `Calendar.owned` checks before any sharing changes.
        "made_by": raw.get("dataOwner") or "",
    }


def _a_guest(raw: dict) -> dict:
    return {
        "email": raw.get("email") or "",
        "name": raw.get("displayName") or "",
        "response": raw.get("responseStatus") or "needsAction",
        "optional": bool(raw.get("optional")),
        "organiser": bool(raw.get("organizer")),
        "this_calendar": bool(raw.get("self")),
        "resource": bool(raw.get("resource")),
        # People they may bring, or the members of a group Google expanded the count of.
        "additional": int(raw.get("additionalGuests") or 0),
    }


def _an_event(raw: dict, calendar: dict, zone) -> dict:
    """One event, keyed the way a person names things, on the person's clock.

    `this_calendar` on a guest, and `mine` on the event, are about the calendar
    this copy of the event was read from, which is what Google's own `self`
    means. On a calendar somebody shared with this account that is the sharer,
    not the account, and that is the person a reply from here speaks for.
    """
    start = _from_google(raw.get("start"), zone)
    end = _from_google(raw.get("end"), zone)
    all_day = start is not None and not isinstance(start, datetime)
    if all_day and end is not None and not isinstance(end, datetime):
        # Google's end is the day after the last one; a person's is the last.
        end = max(start, end - timedelta(days=1))
    guests = [_a_guest(one) for one in raw.get("attendees") or []]
    me = next((one for one in guests if one["this_calendar"]), None)
    organiser = raw.get("organizer") or {}
    video = raw.get("hangoutLink") or ""
    if not video:
        for point in (raw.get("conferenceData") or {}).get("entryPoints") or []:
            if point.get("entryPointType") == "video" and point.get("uri"):
                video = point["uri"]
                break
    description = raw.get("description") or ""
    if "<" in description and ">" in description:
        description = _text_of_html(description)
    return {
        "id": raw.get("id") or "",
        "calendar_id": calendar.get("id") or "",
        "calendar": calendar.get("name") or calendar.get("id") or "",
        "title": (raw.get("summary") or "").strip() or "(no title)",
        "start": start,
        "end": end,
        "all_day": all_day,
        "zone": (raw.get("start") or {}).get("timeZone") or "",
        "where": (raw.get("location") or "").strip(),
        "description": description.strip(),
        "organiser": organiser.get("email") or "",
        "organiser_name": organiser.get("displayName") or "",
        "mine": bool(organiser.get("self")),
        "guests": guests,
        # Google left part of a long guest list out of this copy of the event.
        "guests_omitted": bool(raw.get("attendeesOmitted")),
        "my_response": me["response"] if me else "",
        "video": video,
        "link": raw.get("htmlLink") or "",
        "series": raw.get("recurringEventId") or "",
        "repeats": [str(one) for one in raw.get("recurrence") or []],
        "status": raw.get("status") or "confirmed",
        "busy": raw.get("transparency") != "transparent",
        "kind": raw.get("eventType") or "default",
        # The iCloud contact a birthday Rouh put on the calendar is for
        # (`rouh/birthdays.py`), which Rouh writes into the event's own
        # private properties as it adds it.
        "contact_uid": str(((raw.get("extendedProperties") or {}).get("private") or {})
                           .get("rouhContactUid") or ""),
        # The files attached to the invitation, each a Drive file: read by What to raise
        # (`rouh/raise_attached.py`) and added to by Attach to a meeting (`rouh/meeting_attach.py`).
        "attachments": attachments_of(raw),
        # What a calendar knows the meeting by, the UID of the invitation it came in
        # (Invitations not in your calendar, `rouh/invite_missing.py`).
        "ical_uid": str(raw.get("iCalUID") or ""),
    }


def attachments_of(raw: dict) -> list[dict]:
    """The files attached to one event as Google gives them: [{title, link, file_id, mime_type}]."""
    out = []
    for one in raw.get("attachments") or []:
        if not isinstance(one, dict) or not one.get("fileUrl"):
            continue
        out.append({"title": str(one.get("title") or "").strip() or "an attached file",
                    "link": str(one.get("fileUrl") or ""), "file_id": str(one.get("fileId") or ""),
                    "mime_type": str(one.get("mimeType") or "")})
    return out


#: What an event is, field by field, for saying whether restoring it kept it:
#: everything but its status and Google's own bookkeeping (etag, updated,
#: sequence), which a restore changes by being one.
_RESTORE_KEEPS = ("summary", "description", "location", "start", "end", "recurrence",
                  "recurringEventId", "originalStartTime", "organizer", "hangoutLink",
                  "transparency", "visibility", "colorId", "eventType")


def restore_changed(before: dict, after: dict) -> list[str]:
    """Which of an event's details differ between two reads of it, by Google's name.

    Guests are compared by address and answer, and the call by its links,
    because Google rewrites the rest of both (display names, entry point
    labels) as it pleases.
    """
    changed = [name for name in _RESTORE_KEEPS if before.get(name) != after.get(name)]

    def guests(raw):
        return sorted((str(one.get("email") or "").lower(), one.get("responseStatus") or "",
                       bool(one.get("optional"))) for one in raw.get("attendees") or [])

    def call(raw):
        return sorted(str(one.get("uri") or "")
                      for one in (raw.get("conferenceData") or {}).get("entryPoints") or [])

    if guests(before) != guests(after):
        changed.append("attendees")
    if call(before) != call(after):
        changed.append("conferenceData")
    return changed


def must_be_one_address(value: str) -> str:
    """One email address, as it was given, or `CannotDoThat`.

    A calendar is only ever shared with one person at a time, by their
    address: never a list of them, never a domain, and never "anyone" or
    "default", which is how Google spells the public.
    """
    text = str(value or "").strip()
    if text.lower().startswith("mailto:"):
        text = text[len("mailto:"):]
    if not _ONE_ADDRESS.fullmatch(text):
        raise CannotDoThat(
            f"{text or 'Nothing'!r} is not one email address. A calendar is shared with "
            f"one person at a time, by their address, and never with the public or a "
            f"whole domain.")
    return text
