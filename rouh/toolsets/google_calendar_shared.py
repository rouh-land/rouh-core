"""What the calendar's tools share before they say or change anything: whose turn it is and which calendars it
reaches, and an argument read as addresses or as a number.

`_calendar_reader` is the limit a reader of some of the person's silos has, `_real_calendar` and
`NOT_THEIR_CALENDAR` hold a calendar asked for against a list of the ones shared, and `_calendar_in_case` and
`_calendar_reached` say why a contact's case may not change what it asked to. A contact's grant asks
`_calendar_in_case` the same question before its work starts (`rouh/grants.py`), by the name `rouh.tools` keeps
for it.
"""
from __future__ import annotations

from .. import mail_turn


NOT_THEIR_CALENDAR = ("That calendar is not shared with them, so nothing on it can be read or said here. "
                      "list_calendars names the ones that are.")


async def _real_calendar(calendar, calendar_id: str) -> str:
    """A calendar's own id, "primary" said as the one it is, so it can be held against a list of ids."""
    return (await calendar.about("primary"))["id"] if calendar_id == "primary" else calendar_id


def _calendar_reader():
    """(user id, org id, silos) for a turn whose reader is limited to some of the person's silos,
    or None for the person themselves (`silos.limit_now`): calendars are read through it
    (191-01 weak spot 16)."""
    from .. import silos

    limit = silos.limit_now()
    if limit is None:
        return None
    turn = mail_turn.now()
    if turn is not None:
        return str(turn.user_id), str(turn.org_id), limit
    from ..tenancy import speaker

    me = speaker()
    # A limit with nobody to read it for shows nothing rather than everything.
    return (str(me.user_id), str(me.org_id), limit) if me is not None else ("", "", frozenset())


def _an_int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _calendar_in_case(*, guests=(), answer: str = "") -> str:
    """Why a calendar change asked in a case's turn goes beyond committing the owner's time, or "".

    A contact's ask may change the owner's calendar only under a grant that lifts that hard limit, or
    their Allow once (`grants.LIFTS`), and that is all it lifts: inviting somebody is sharing with
    somebody else, and answering an invitation answers for the owner. Google emails nobody from such
    a turn either."""
    turn = mail_turn.now()
    if turn is None or not turn.mode:
        return ""
    if guests and "third_party" not in turn.limits:
        return ("Nobody can be invited from this message's work: inviting somebody is sharing "
                "with somebody other than the contact, a hard limit. Put the event in without "
                "guests, and say in case_report who would be invited.")
    if answer:
        return ("Answering an invitation is ‹owner›'s own decision, never this message's work. "
                "Say in case_report what the answer would be.")
    return ""


async def _calendar_reached(calendar, calendar_id: str, *, named: bool = True) -> tuple[str, str]:
    """The calendar a case's turn may change, and why not ("" when it may).

    A contact's calendar grant reaches only the calendars the owner ticked under it on their page
    (`grants.calendar_reach`, `MailTurn.calendars`; Petar, 16 October 2026, fr_6c6d23abe250).
    Left without a calendar, an event goes on the usual one when the grant reaches it, and on
    the first it reaches otherwise; any other calendar is refused, naming the ones it reaches."""
    turn = mail_turn.now()
    reach = turn.calendars if turn is not None and turn.mode else None
    if reach is None:
        return calendar_id, ""
    real = calendar_id
    if real == "primary":
        real = (await calendar.about("primary"))["id"]
    if real in reach:
        return real, ""
    listed = [one for one in await calendar.calendars() if one["id"] in reach]
    if not named and listed:
        return listed[0]["id"], ""
    names = ", ".join(f"{one['name']!r} (id {one['id']})" for one in listed)
    return "", ("This contact's calendar grant does not reach that calendar: ‹owner› ticked "
                + (f"only these for them: {names}. Use one of those, or" if names else
                   "none of the calendars connected now for them, so")
                + " say in case_report which calendar it would need.")


def _addresses(value) -> list[str]:
    """Email addresses, from a list or from one string with commas in it."""
    if isinstance(value, str):
        value = value.replace(";", ",").split(",")
    out: list[str] = []
    for one in value or ():
        one = str(one or "").strip()
        if one and one.lower() not in (seen.lower() for seen in out):
            out.append(one)
    return out
