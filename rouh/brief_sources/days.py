"""The morning briefs a person has kept: one row a day (`models.MorningBrief`).

Keeping one, reading one or the newest back, changing a part of one in place, and the list
of them all. Nothing here reads a source or asks a model.
"""
from __future__ import annotations

import json
import re
from datetime import date

from .shared import Refused

#: Which way the brief's parts are kept. A brief kept in an older shape is not
#: drawn, rather than drawn with parts missing; the page says to press Update.
SHAPE = 4


def _keep(who, brief: dict) -> None:
    from ..models import MorningBrief

    MorningBrief.objects.bulk_create(
        [MorningBrief(user_id=str(who.user_id), org_id=who.org_id or "", day=brief["day"],
                      made_at=brief["made_at"], data=json.dumps(brief, ensure_ascii=False))],
        update_conflicts=True, unique_fields=["org_id", "user_id", "day"],
        update_fields=["made_at", "data"])


def kept(who, day: str) -> dict | None:
    """The brief this person already has for a day, or None."""
    from ..models import MorningBrief

    row = (MorningBrief.objects.filter(user_id=str(who.user_id), org_id=who.org_id or "",
                                       day=day).first())
    if row is None:
        return None
    try:
        brief = json.loads(row.data)
    except (TypeError, ValueError):
        return None
    from .. import owner

    # Words made while a plan was asked without the owner's name filled in have it here.
    brief = owner.say_all(brief, who)
    brief["sent_at"] = row.sent_at
    return brief


def latest(who) -> dict | None:
    """The newest brief this person has, of any day, that the page can draw; or None.

    What the page shows when today's is not made yet (fr_e7c51081dc50,
    9 October 2026: "A morning routine has been generated already by the last
    7am that has passed and I should be seeing the last generation"), and what
    the next one is made on (`make`).
    """
    from ..models import MorningBrief

    days = (MorningBrief.objects.filter(user_id=str(who.user_id), org_id=who.org_id or "")
            .order_by("-day").values_list("day", flat=True)[:7])
    for day in days:
        brief = kept(who, day)
        if brief is not None and brief.get("shape") == SHAPE:
            return brief
    return None


def _put_part(who, day: str, key: str, part: dict) -> None:
    def put(brief: dict) -> bool:
        brief[key] = part
        return True

    _change(who, day, put)


def _change(who, day: str, change) -> None:
    """Change the day's kept brief in place: `change(brief)` says whether it did.

    The row is held while it is changed, so the calendar read again as the
    page opens and What to raise kept for a meeting opened at the same moment
    (`keep_raise`) cannot write over each other.
    """
    from django.db import transaction

    from ..models import MorningBrief

    with transaction.atomic():
        rows = (MorningBrief.objects.select_for_update()
                .filter(user_id=str(who.user_id), org_id=who.org_id or "", day=day))
        for row in rows:
            try:
                brief = json.loads(row.data)
            except (TypeError, ValueError):
                continue
            if change(brief):
                MorningBrief.objects.filter(pk=row.pk).update(
                    data=json.dumps(brief, ensure_ascii=False))


def _answered_in_kept(who, day: str, calendar_id: str, event_id: str, response: str) -> None:
    from ..models import MorningBrief

    rows = MorningBrief.objects.filter(user_id=str(who.user_id), org_id=who.org_id or "", day=day)
    for row in rows:
        try:
            brief = json.loads(row.data)
        except (TypeError, ValueError):
            continue
        cal = brief.get("calendar") or {}
        hit = False
        for one in (cal.get("today") or []) + (cal.get("tomorrow") or []):
            if one.get("id") == event_id and one.get("calendar_id") == calendar_id:
                one["response"] = response
                for guest in one.get("guests") or []:
                    if guest.get("me"):
                        guest["response"] = response
                hit = True
        if hit:
            MorningBrief.objects.filter(pk=row.pk).update(
                data=json.dumps(brief, ensure_ascii=False))


#: How many past briefs the list of them goes back, at most.
MOST_PAST = 400
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def past(who, today: str) -> list[dict]:
    """Every brief this person has, newest first: its day, how it is said, when it was made.

    Fr_5fb00def9d2d, 8 October 2026: "There should be a link at the bottom
    that takes me to all previously generated briefs". One a day, as kept.
    """
    from ..models import MorningBrief

    rows = (MorningBrief.objects
            .filter(user_id=str(who.user_id), org_id=who.org_id or "")
            .order_by("-day").values_list("day", "made_at")[:MOST_PAST])
    this_year = today[:4]
    out = []
    for day, made_at in rows:
        try:
            on = date.fromisoformat(day)
        except ValueError:
            continue
        words = f"{on.strftime('%A')} {on.day} {on.strftime('%B')}"
        if day[:4] != this_year:
            words += f" {on.year}"
        out.append({"day": day, "words": words, "made_at": made_at, "today": day == today})
    return out


def kept_day(who, day: str) -> dict | None:
    """One day's brief exactly as it was kept, or None. Nothing in it is read again."""
    if not DAY.match(str(day or "")):
        raise Refused("That is not a day a brief can be kept for.")
    return kept(who, day)
