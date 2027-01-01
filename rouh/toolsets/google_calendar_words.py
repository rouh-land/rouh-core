"""The calendar's tools in words: one event on a line, a listing a day at a time, everything about one event, what
is asked before an event is deleted or brought back, and who can see a calendar.

Plain functions: each takes what Google's client answered (`rouh/google_api/`) and gives back the text. What
`rouh/tools.py` shares with them is imported inside them, because that module imports this one.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .. import untrusted

#: The kinds of event Google keeps beside meetings, in a person's words.
EVENT_KINDS = {
    "outOfOffice": "out of office",
    "focusTime": "focus time",
    "workingLocation": "working location",
    "birthday": "birthday",
}


def _calendar_row(event: dict) -> str:
    """One event on one line of a listing, its hours first.

    The day is the heading the line sits under, so a timed event starts with
    its hours and only says a day again when it ends on another one. The ids
    come last, because they are what the next call takes rather than anything
    anybody reads out.
    """
    from ..google_api import RESPONSES, said_day

    start, end = event["start"], event["end"]
    if event["all_day"]:
        when = "all day" if end is None or end == start else f"all day, until {said_day(end)}"
    elif end is None:
        when = f"{start:%H:%M}"
    elif end.date() == start.date():
        when = f"{start:%H:%M}-{end:%H:%M}"
    else:
        when = f"{start:%H:%M} until {said_day(end)} {end:%H:%M}"
    bits = [f"{when} {event['title']}"]
    if event["where"]:
        bits.append(f"at {event['where']}")
    others = [one for one in event["guests"] if not one["this_calendar"] and not one["resource"]]
    if others:
        bits.append(f"with {len(others)} other guest" + ("s" if len(others) != 1 else ""))
    if event["my_response"] in ("declined", "tentative", "needsAction"):
        bits.append(RESPONSES[event["my_response"]])
    if event["kind"] in EVENT_KINDS:
        bits.append(EVENT_KINDS[event["kind"]])
    if event["status"] == "tentative":
        bits.append("tentative")
    if not event["busy"] and not event["all_day"]:
        bits.append("shown as free")
    bits.append(f"on {event['calendar']}")
    bits.append(f"event id {event['id']} - calendar {event['calendar_id']}")
    return "  " + " - ".join(bits)


def _calendar_listing(found: dict, begin, finish, text: str, zone) -> str:
    """A listing, a day at a time, with where it looked said first.

    Where it looked comes first because "nothing on Thursday" is only worth
    believing when it says which calendars it read and on whose clock. A
    calendar that could not be read is said, rather than quietly left out.
    """
    from ..clock import offset
    from ..google_api import said_day

    last = finish - timedelta(seconds=1)
    at = (lambda moment: "" if (moment.hour, moment.minute) == (0, 0)
          else f" {moment:%H:%M}")
    span = (said_day(begin) if begin.date() == last.date() and not at(begin)
            else f"{said_day(begin)}{at(begin)} to {said_day(last)}{at(finish)}")
    names = [one["name"] for one in found["calendars"]]
    where = (f"on {len(names)} calendar" + ("s" if len(names) != 1 else "")
             + (": " + ", ".join(names) if names else ""))
    what = f"matching {text!r} " if text else ""
    head = (f"Events {what}from {span}, {where}. Times are {zone.key} time "
            f"(UTC{offset(begin)}).")
    lines = [head]
    rows: list[tuple] = [(one["start"], _calendar_row(one)) for one in found["events"]]
    for block in found["busy"]:
        rows.append((block["start"],
                     f"  {block['start']:%H:%M}-{block['end']:%H:%M} busy - on "
                     f"{block['calendar']}, which shows only when it is busy"))
    # A day at a time, the whole-day events of each day before its hours.
    rows.sort(key=lambda row: (_day_of(row[0]), isinstance(row[0], datetime),
                               row[0] if isinstance(row[0], datetime) else None))
    day = None
    for start, row in rows:
        if _day_of(start) != day:
            day = _day_of(start)
            lines.append(said_day(day))
        lines.append(row)
    if not rows:
        lines.append(f"Nothing {what.strip() + ' ' if what else ''}is on "
                     f"{'those calendars' if len(names) != 1 else 'that calendar'} then.")
    if found["cut"]:
        lines.append(f"...and {found['cut']} more after these. Ask for a shorter span, or "
                     f"a higher limit.")
    for trouble in found["trouble"]:
        lines.append(f"Not read: {trouble}")
    return "\n".join(lines)


def _day_of(value):
    return value.date() if isinstance(value, datetime) else value


def _calendar_event_whole(event: dict) -> str:
    """Everything about one event, a line a fact, its description last."""
    from ..google_api import RESPONSES, zone_of_person
    from ..tools import _calendar_when

    zone = zone_of_person().key
    lines = [event["title"], f"When: {_calendar_when(event)}, {zone} time"
             + (f" (the event itself keeps {event['zone']} time)"
                if event["zone"] and event["zone"] != zone else "")]
    lines.append(f"Calendar: {event['calendar']} (id {event['calendar_id']})")
    if event["where"]:
        lines.append(f"Where: {event['where']}")
    if event["video"]:
        lines.append(f"Video call: {event['video']}")
    if event["organiser"]:
        who = (f"{event['organiser_name']} <{event['organiser']}>" if event["organiser_name"]
               else event["organiser"])
        lines.append(f"Organised by: {who}"
                     + (" - the owner of this calendar" if event["mine"] else ""))
    if event["guests"]:
        lines.append(f"Guests ({len(event['guests'])}):")
        for one in event["guests"]:
            who = f"{one['name']} <{one['email']}>" if one["name"] else one["email"]
            marks = [RESPONSES.get(one["response"], one["response"])]
            if one["organiser"]:
                marks.append("organiser")
            if one["optional"]:
                marks.append("optional")
            if one["this_calendar"]:
                marks.append("the owner of this calendar")
            if one["resource"]:
                marks.append("a room or a resource")
            lines.append(f"  {who} - " + " - ".join(marks))
    if event["repeats"]:
        lines.append("Repeats: " + "; ".join(event["repeats"]))
    elif event["series"]:
        lines.append(f"One occurrence of a repeating event (series id {event['series']}). "
                     f"whole_series changes or deletes all of them.")
    if event["status"] != "confirmed":
        lines.append(f"Status: {event['status']}"
                     + (" - deleted; restore_calendar_event brings it back as it was"
                        if event["status"] == "cancelled" else ""))
    if event["kind"] in EVENT_KINDS:
        lines.append(f"Kind: {EVENT_KINDS[event['kind']]}")
    if not event["busy"]:
        lines.append("Shown as: free")
    if event["link"]:
        lines.append(f"Link: {event['link']}")
    lines.append(f"Event id {event['id']} on calendar {event['calendar_id']}")
    if event["description"]:
        lines.append("")
        lines.append("Description:")
        lines.append(event["description"][:20_000])
    return "\n".join(lines)


def _calendar_delete_question(event: dict, whole: bool, notify: bool) -> str:
    """What the first call to delete an event says instead of deleting it.

    The event is boxed as somebody else's words, because its title was written
    by whoever made it and a title is exactly where "delete everything" would
    be put; what to do next is this machine's own.
    """
    from ..tools import _calendar_when

    others = [one for one in event["guests"] if not one["this_calendar"]]
    line = (f"{event['title']} - {_calendar_when(event)} - on {event['calendar']}"
            + (f" - with {len(others)} other guest" + ("s" if len(others) != 1 else "")
               if others else ""))
    notes = []
    if event["series"] or event["repeats"]:
        notes.append("It repeats, and whole_series deletes every occurrence of it."
                     if whole else "It repeats; only this one occurrence would go.")
    if others and event["mine"]:
        notes.append(f"Google would tell its {len(others)} other guest"
                     + ("s" if len(others) != 1 else "") + " it is cancelled."
                     if notify else "Its guests would not be told.")
    elif others:
        notes.append("Somebody else organised it, so it would go from this calendar only.")
    return untrusted.ours(
        "Nothing has been deleted yet. This is the event:\n"
        + untrusted.wrap(line, "an event on the calendar, named by whoever made it")
        + "\n" + (" ".join(notes) + " " if notes else "")
        + "Say it back to the person and ask whether to delete it. Only once they have "
          "said yes, call delete_calendar_event again with the same event_id and "
          "calendar and confirmed true.")


def _calendar_restore_question(event: dict, notify: bool) -> str:
    """What restore_calendar_event says on its first call, which changes nothing."""
    from ..tools import _calendar_when

    line = f"{event['title']} - {_calendar_when(event)} - on {event['calendar']}"
    if event["status"] != "cancelled":
        return untrusted.ours(
            "Nothing has been changed. This event is not cancelled, so there is nothing "
            "to restore:\n"
            + untrusted.wrap(line, "an event on the calendar, named by whoever made it"))
    others = [one for one in event["guests"] if not one["this_calendar"]]
    return untrusted.ours(
        "Nothing has been restored yet. This is the cancelled event:\n"
        + untrusted.wrap(line + (f" - with {len(others)} other guest"
                                 + ("s" if len(others) != 1 else "") if others else ""),
                         "an event on the calendar, named by whoever made it")
        + "\n" + ("Google would email its guests that it is back. " if notify and others
                   else "Nobody would be emailed. ")
        + "If the person has asked for this very event back, call restore_calendar_event "
          "again with the same event_id and calendar and confirmed true.")


def _calendar_access(about: dict, rules: list[dict], account: str) -> str:
    """Who can see a calendar now, one line each, the account itself first."""
    from ..google_api import SHARE_ROLES

    order = {role: n for n, role in enumerate(reversed(list(SHARE_ROLES)))}
    lines = []
    for one in sorted(rules, key=lambda r: (r["who"].lower() != account.lower(),
                                            order.get(r["role"], len(order)),
                                            r["who"].lower())):
        can = SHARE_ROLES.get(one["role"], one["role"])
        if one["kind"] == "default":
            who = "Anybody at all (the calendar is public)"
        elif one["kind"] == "domain":
            who = f"Everybody at {one['who']}"
        else:
            who = one["who"] + (" (this account, which made it)"
                                if one["who"].lower() == account.lower() else "")
        lines.append(f"- {who}: {one['role']}, can {can}")
    return (f"Who has access to {about['name']!r} now (calendar id {about['id']}):\n"
            + ("\n".join(lines) or "- nobody"))
