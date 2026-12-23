"""What to raise at each meeting on the morning brief's calendar.

Worked out once, with the brief (`rouh/meeting_brief.py` does the reading), kept on the
event as `raise`, carried over when the calendar is read again, and replaced only by the
person's own correction.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date

from .calendar import _calendar
from .days import _change, kept

log = logging.getLogger("rouh.morning_brief")


async def _calendar_and_raises(who, services, today: date, zone,
                               before: dict | None = None) -> dict:
    """The calendar, with What to raise worked out for each meeting on it now.

    Petar, 8 October 2026 (fr_5fb00def9d2d): "the analysis for the event
    should be generated once at the brief creation and saved and just
    displayed. First so I don't have to wait every time I open it, but also
    so I dint get different version every time." Until then it was worked out
    when a meeting was opened, after its mail was read again, and one new
    email in between made a new one. So it is made here, with the brief, and
    kept on each event as `raise`; the page draws what is kept and never asks.

    `before` is the calendar of the brief made before this one (`make`, its `base`): a
    meeting already on it keeps what was worked out for it, as it was, and only
    a meeting that is new is worked out (fr_e7c51081dc50, 9 October 2026: "if
    we have the same events in calendar, no extra calendar work or research or
    what to raise should done").
    """
    raw: dict = {}
    part = await _calendar(who, services, today, zone, raw=raw)
    if part.get("ok"):
        _carry_raises(before, part)
    if part.get("ok") and services is not None:
        await _raises(who, services, part, raw)
    return part


async def _raises(who, services, part: dict, raw: dict) -> None:
    """What to raise at every meeting of the part, kept on each as `raise`.

    One a meeting, however many calendars it is on. A meeting with nobody from
    outside is kept as having nothing (`people: []`), so the page knows without
    asking. One that could not be worked out just now, or with the feature
    switched off, is left without, and the page asks for it the once when the
    meeting is opened (`raise_kept`, `keep_raise`).
    """
    from .. import meeting_brief
    from ..meeting_prep import event_key

    meetings: dict[str, list[dict]] = {}
    for one in (part.get("today") or []) + (part.get("tomorrow") or []):
        event = raw.get((one.get("calendar_id") or "", one.get("id") or ""))
        if event is not None:
            meetings.setdefault(event_key(event), []).append(one)

    async def work_out(shown: list[dict]) -> None:
        had = next((one["raise"] for one in shown if isinstance(one.get("raise"), dict)
                    and not redo_raise(one["raise"])), None)
        if had is not None:
            # Worked out already, for the brief before: kept as it was.
            for one in shown:
                one["raise"] = had
            return
        event = raw[(shown[0]["calendar_id"], shown[0]["id"])]
        try:
            made = await meeting_brief.make(who, event, services=services)
        except Exception:
            log.exception("what to raise at %r could not be made with the brief",
                          event.get("title"))
            return
        if meeting_brief.settled(made):
            for one in shown:
                one["raise"] = made

    await asyncio.gather(*(work_out(shown) for shown in meetings.values()))


def redo_raise(made) -> bool:
    """Whether a kept What to raise is asked for again rather than drawn: one whose Slack
    lines were chosen under an older rule (`meeting_slack.stale`), one made before Slack was
    read with the mail (`meeting_brief.stale`), or one that read nothing (`meeting_brief.unread`)."""
    from .. import meeting_brief, meeting_slack

    return meeting_slack.stale(made) or meeting_brief.stale(made) or meeting_brief.unread(made)


def _same_event(one: dict, calendar_id: str, event_id: str) -> bool:
    return one.get("id") == event_id and one.get("calendar_id") == calendar_id


def raise_kept(who, day: str, calendar_id: str, event_id: str) -> dict | None:
    """What to raise at one meeting, as the day's kept brief has it, or None, as for one whose
    Slack lines were chosen under an older rule or that read nothing (`redo_raise`)."""
    brief = kept(who, day) or {}
    cal = brief.get("calendar") or {}
    for one in (cal.get("today") or []) + (cal.get("tomorrow") or []):
        if (_same_event(one, calendar_id, event_id) and isinstance(one.get("raise"), dict)
                and not redo_raise(one["raise"])):
            return one["raise"]
    return None


def keep_raise(who, day: str, calendar_id: str, event_id: str, made: dict) -> None:
    """What to raise at one meeting, put on it in the day's kept brief.

    For a meeting the brief was made without one for: added to the calendar
    since, or made before What to raise was made with the brief. Once kept it
    is what is drawn, every time, unless it read nothing (`redo_raise`), and the same
    answer again is not written again.
    """
    def put(brief: dict) -> bool:
        cal = brief.get("calendar") or {}
        hit = False
        for one in (cal.get("today") or []) + (cal.get("tomorrow") or []):
            if _same_event(one, calendar_id, event_id) and one.get("raise") != made and (
                    not isinstance(one.get("raise"), dict) or redo_raise(one["raise"])):
                one["raise"] = made
                hit = True
        return hit

    _change(who, day, put)


def replace_raise(who, day: str, calendar_id: str, event_id: str, before: dict,
                  made: dict) -> bool:
    """What to raise at one meeting, made again with his correction, put over `before`.

    On the meeting itself, and on the same meeting where it is on another of his
    calendars too, which carries the same reading (`_raises`). Whether it was there.
    """
    was = (before or {}).get("made_at")
    hits: list[bool] = []

    def put(brief: dict) -> bool:
        cal = brief.get("calendar") or {}
        hit = False
        for one in (cal.get("today") or []) + (cal.get("tomorrow") or []):
            held = one.get("raise")
            if _same_event(one, calendar_id, event_id) or (
                    was and isinstance(held, dict) and held.get("made_at") == was):
                one["raise"] = made
                hit = True
        hits.append(hit)
        return hit

    _change(who, day, put)
    return any(hits)


def drop_stale_raises(brief: dict) -> None:
    """What to raise taken off each meeting whose Slack lines were chosen under an older rule
    or that read nothing (`redo_raise`), in the brief as it is sent to the page, which then
    asks for it."""
    cal = brief.get("calendar") or {}
    for one in (cal.get("today") or []) + (cal.get("tomorrow") or []):
        if redo_raise(one.get("raise")):
            one.pop("raise", None)


def _carry_raises(before: dict | None, part: dict) -> dict:
    """The calendar read again, with what was worked out for each meeting kept on it."""
    kept_raises = {}
    for one in ((before or {}).get("today") or []) + ((before or {}).get("tomorrow") or []):
        # One whose Slack lines were chosen under an older rule, or that read nothing, is left
        # off, so it is worked out again (`redo_raise`): the mail's reading comes back from
        # what was kept.
        if isinstance(one.get("raise"), dict) and not redo_raise(one["raise"]):
            kept_raises[(one.get("calendar_id"), one.get("id"))] = one["raise"]
    for one in (part.get("today") or []) + (part.get("tomorrow") or []):
        got = kept_raises.get((one.get("calendar_id"), one.get("id")))
        if got is not None:
            one["raise"] = got
    return part
