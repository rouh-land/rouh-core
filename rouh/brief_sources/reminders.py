"""The reminders in the morning brief: what Rouh was asked to say or do yesterday, today
and tomorrow (`rouh/reminders.py` keeps them)."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from .. import birthdays, clock


def _reminders(who, zone=None) -> dict:
    """Rouh's reminders yesterday, today and tomorrow, each day in time order.

    Petar, 3 October 2026 (fr_3c7faab7e0ce): "Maybe we should include
    reminders as a section in the morning routine and in the doodle? Like
    birthdays- yesterday, today highlighted, and tomorrow". So it is the three
    days Birthdays has (`birthdays.DAYS`), and each reminder is there on
    every one of them it is said: a one-off on the day it is due, or was said
    when it is done; a repeating one on each day its rule falls on, from the
    moment it was made. Each is its one-line title and never its description:
    Petar, 8 October 2026 (fr_b6dabdcc28e2), "my morning brief should have just
    the one liner". A paused one is in the past it was said in and not in
    the future it will not be. Read again every time the page opens
    (`reminders_again`), so one set at noon is in the brief straight away.
    One about Rouh itself that repeats, such as the nightly runs, is not here
    (`reminders.in_brief`, Petar, 18 October 2026): what they did is in the Report.
    """
    from .. import reminders

    zone = zone or clock.zone_of(who)
    with clock.person(who, zone):
        now = datetime.now(zone)
        today = now.date()
        days = {key: today + timedelta(days=gap) for key, _words, gap in birthdays.DAYS}
        found: dict[str, list[dict]] = {key: [] for key in days}
        for row in reminders.rows(who):
            if not reminders.in_brief(row):
                continue
            rule = reminders.Rule.of(row)
            for key, day in days.items():
                at = _reminder_on(row, rule, day, now, zone)
                if at is None:
                    continue
                found[key].append({"at": at.timestamp(), "time": at.strftime("%H:%M"),
                                   "what": reminders.title_of(row), "kind": row.kind,
                                   # Made for a trusted contact under their Clockwork grant.
                                   "owner": reminders.owner_name(row),
                                   "repeats": "" if rule.repeat == "once"
                                   else reminders.repeat_words(rule)})
    out = []
    for key, words, _gap in birthdays.DAYS:
        day = days[key]
        out.append({"key": key, "words": words, "date": day.isoformat(),
                    "date_words": f"{day.strftime('%A')} {day.day} {day.strftime('%B')}",
                    "items": sorted(found[key], key=lambda one: one["at"])[:12]})
    return {"ok": True, "days": out}


def _reminder_on(row, rule, day: date, now: datetime, zone) -> datetime | None:
    """When a reminder is said on this day, on the person's clock, or None if it is not."""
    if rule.repeat == "once":
        when = row.next_at if row.state != "done" else row.last_at
        if row.state == "paused" and row.next_at and row.next_at > now.timestamp():
            return None
        at = datetime.fromtimestamp(when, zone) if when else None
        return at if at is not None and at.date() == day else None
    if not rule.fits(day):
        return None
    h, m = rule.hm()
    at = datetime(day.year, day.month, day.day, h, m, tzinfo=zone)
    if at.timestamp() < (row.created_at or 0) - 60:
        return None
    if at <= now and row.state == "paused" and (row.updated_at or 0) < at.timestamp():
        # Paused before then, so it was not said.
        return None
    if at > now and (row.state != "on" or not row.next_at or row.next_at > at.timestamp() + 60):
        # Still to come: only when it is really due then.
        return None
    return at
