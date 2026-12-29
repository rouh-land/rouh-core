"""The parts of the morning brief that are read again as it opens, read beside the page and not before it.

Petar, 29 December 2026, of a brief that took 77 seconds to open: each part that is read again on
every opening - his mail's promises, documents shared with him, comments on them, nine months of
calendar, the notes of every task - was asked for one after another, from Google, Slack and the
workspace, before the page was answered. So now:

- **The page is answered with what the last reading found** (`put`), from memory or, after a
  restart, from one row of the person's settings (`KEPT`). Nothing on its way is asked of anybody
  but Rouh's own database.
- **The reading happens beside it** (`start`), a few parts at a time, each kept as it comes. The
  answer says so (`reading`) with the parts it has nothing to show for yet (`pending`), and the page
  asks again until it is over (`briefpage.js`, `liveLoad`).
- **The brief made in the morning is followed by a reading** (`Mornings.beat`), so the first opening
  of the day has everything at once.

**What is held is shown only while it is still true to what the person did.** A part is held with
what it was read under (`_under`): the day, the clock, and when the person last put a line of that
part away. Anything else, and it is not shown but read again: a line he pressed Done on never comes
back from here, whichever way it was put away, and yesterday's "tomorrow" is never said today.

**Whose.** Everything held is keyed by the person and their organisation, in memory and in the row.
"""
from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import time
from collections.abc import Awaitable, Callable

from asgiref.sync import ThreadSensitiveContext, sync_to_async

log = logging.getLogger("rouh.brief_live")

#: The person's setting the last reading is kept in: {part: {"under": [...], "at": seconds, "value": ...}}.
KEPT = "brief_live"
#: How long a reading is good for before opening the page reads again, in seconds: long enough that the
#: page asking twice as it opens reads once.
FRESH = 15.0
#: How many parts are read at once, and how long one may take before what was held is left as it is.
TOGETHER = 4
SECONDS = 90.0

#: The sections of the page that are only there when they have something to say: the module that reads
#: each (its `again`, its `SWITCH`, and `KEPT`, the setting its put away lines are in), by its key.
SECTIONS = {"owed": "owed_to_you", "my_word": "my_word", "answer_waiting": "answer_waiting",
            "no_notes": "notes_missing", "next_meeting": "next_meeting", "others_changed": "others_changed",
            "shared_with_you": "shared_with_you", "not_opened": "not_opened", "new_comments": "new_comments",
            "talk_deck": "talk_deck", "not_handed": "not_handed", "task_dates": "task_dates",
            "flight_open": "flight_open", "invite_missing": "invite_missing", "no_place": "no_place",
            "not_said_yes": "not_said_yes", "not_answered": "not_answered", "gone_quiet": "gone_quiet"}
#: Which of them are told the workspace, and which the person's Google.
_ROOT = {"others_changed", "shared_with_you", "new_comments", "not_handed", "task_dates"}
_GOOGLE = {"shared_with_you", "new_comments", "talk_deck", "flight_open", "invite_missing", "no_place",
           "not_said_yes", "not_answered", "gone_quiet"}


class _Person:
    """What is held for one person, and what is being read for them now."""

    def __init__(self) -> None:
        self.loaded = False
        #: {part: {"under": [...], "at": seconds, "value": the part or None}}
        self.parts: dict[str, dict] = {}
        #: {part: (what it is being read under, its task)}
        self.going: dict[str, tuple[list, asyncio.Task]] = {}
        self.few = asyncio.Semaphore(TOGETHER)


_people: dict[tuple[str, str], _Person] = {}


def _of(who) -> _Person:
    return _people.setdefault((str(who.org_id or ""), str(who.user_id)), _Person())


def forget() -> None:
    """Nothing held in memory, as after a restart."""
    _people.clear()


def _module(key: str):
    from importlib import import_module

    return import_module("rouh." + SECTIONS[key])


# --- what is kept -----------------------------------------------------------------------------


def _load(who, person: _Person) -> None:
    from .models import UserSetting

    if person.loaded:
        return
    value = (UserSetting.objects.filter(user_id=str(who.user_id), org_id=who.org_id or "", name=KEPT)
             .values_list("value", flat=True).first())
    try:
        held = json.loads(value) if value else {}
    except (TypeError, ValueError):
        held = {}
    for key, one in (held.items() if isinstance(held, dict) else ()):
        if isinstance(one, dict) and "under" in one and "value" in one:
            person.parts.setdefault(key, one)
    person.loaded = True


def _save(who, person: _Person) -> None:
    from .models import UserSetting

    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(who.user_id), org_id=who.org_id or "", name=KEPT,
                     value=json.dumps(dict(person.parts), ensure_ascii=False), updated_at=time.time())],
        update_conflicts=True, unique_fields=["user_id", "name"],
        update_fields=["org_id", "value", "updated_at"])


def _put_away(who) -> dict[str, float]:
    """When the person last put a line away, by the setting it is kept in: one query for every part."""
    from .models import UserSetting

    names = [_module(key).KEPT for key in SECTIONS]
    # bounded: one row for each setting named, and the names are this file's own short list
    return dict(UserSetting.objects.filter(user_id=str(who.user_id), org_id=who.org_id or "", name__in=names)
                .values_list("name", "updated_at"))


def _under(who, brief: dict, zone, settings: dict) -> dict[str, list]:
    """What each part has to have been read under to be shown now. A part not here is not read again."""
    from . import clock, morning_brief

    zone = zone or clock.zone_of(who)
    today = morning_brief.today_of(who, zone)
    away = _put_away(who)
    out = {key: [today, zone.key, away.get(_module(key).KEPT, 0)] for key in SECTIONS}
    if brief.get("day") != today:
        return out  # an older brief is shown as it was kept
    out["report"] = [today, zone.key]
    if (brief.get("slack") or {}).get("items"):
        out["slack"] = [today, brief.get("made_at"), brief.get("updated_at")]
    if morning_brief.weather_moved(brief, settings):
        # Kept for a place the person has since left, by their location: only the weather is read again.
        out["weather"] = [today, *(settings.get(k) for k in ("lat", "lon", "as_of", "old"))]
    bdays = brief.get("birthdays")
    if bdays is None or (bdays.get("ok") and bdays.get("name_days") is None):
        # Kept before the brief had birthdays, or their name days: only they are read, not the rest.
        out["birthdays"] = [today]
    return out


# --- the page -----------------------------------------------------------------------------------


def put(who, brief: dict, under: dict[str, list]) -> list[str]:
    """The brief with what is held put on it, in place; and the parts there is nothing to show for yet."""
    person = _of(who)
    _load(who, person)
    pending = []
    for key, now in under.items():
        held = person.parts.get(key)
        good = held is not None and held["under"] == now
        if key in ("report", "slack"):
            # The one kept with the brief stands until it has been read again.
            if good and held["value"]:
                brief[key] = held["value"]
            continue
        if key == "weather":
            if not good:
                # A place he has left is never said as where he is.
                brief[key] = {"ok": False, "source": (brief.get(key) or {}).get("source"),
                              "note": "Reading the weather where you are now."}
                pending.append(key)
            continue
        if key == "birthdays":
            if not good:
                pending.append(key)
            continue
        brief.pop(key, None)
        if not good:
            pending.append(key)
        elif held["value"] and _module(key).on(who):
            brief[key] = held["value"]
    if brief.get("slack"):
        from . import slack_brief

        slack_brief.put_away(who, brief)
    return pending


def reading(who) -> bool:
    return bool(_of(who).going)


def start(who, brief: dict, under: dict[str, list], *, zone=None, google=None, root=None,
          seen: bool = True, fresh: float = FRESH) -> None:
    """Read again, beside whoever asked, every part whose reading is old or was made under something else.
    `seen` is whether the person has the page open, which is what a section says it was shown by; `fresh`
    how old a reading may be, which for a page asking whether it is over is any age."""
    person = _of(who)
    now = time.time()
    due = []
    for key, want in under.items():
        going, held = person.going.get(key), person.parts.get(key)
        if going is not None and going[0] == want:
            continue
        if held is not None and held["under"] == want and now - held["at"] < fresh:
            continue
        due.append(key)
    if not due:
        return
    # What the page cannot show until it is read comes before what is only getting old.
    due.sort(key=lambda key: person.parts.get(key, {}).get("under") == under[key])
    readers = _readers(who, brief, zone, google, root)
    for key in due:
        task = asyncio.get_running_loop().create_task(
            _read(who, person, key, under[key], readers[key], zone, seen), name=f"brief {key}",
            # Nothing of the request that asked goes with it: not its thread, which the page is
            # still being answered on, nor its clock of queries (`rouh/reqtiming.py`).
            context=contextvars.Context())
        person.going[key] = (under[key], task)


async def wait(who) -> None:
    """Until nothing is being read for this person any more."""
    while going := [task for _under_what, task in _of(who).going.values()]:
        await asyncio.wait(going)


def _readers(who, brief: dict, zone, google, root) -> dict[str, Callable[[], Awaitable]]:
    """How each part is read: a call that answers with the part, or None when it has nothing to say."""
    from . import morning_brief, slack_brief

    def section(key: str):
        async def read():
            args = ([root] if key in _ROOT else []) + ([google] if key in _GOOGLE else [])
            sheet: dict = {}
            await _module(key).again(who, sheet, *args)
            return sheet.get(key)

        return read

    async def report():
        return await morning_brief.report_again(who, zone=zone, brief={"day": brief["day"]})

    async def slack():
        sheet = {"slack": waiting}
        await slack_brief.again(who, sheet)
        return sheet["slack"]

    async def weather():
        # Kept with the brief itself, as the birthdays are.
        await morning_brief.weather_again(who, zone=zone, brief={"settings": brief.get("settings")})

    async def birthdays():
        await morning_brief.birthdays_again(who, google=google, zone=zone)

    waiting = brief.get("slack")
    return {**{key: section(key) for key in SECTIONS},
            "report": report, "slack": slack, "weather": weather, "birthdays": birthdays}


async def _read(who, person: _Person, key: str, under: list, read, zone, seen: bool) -> None:
    from . import clock, evolution_use, tenancy

    tenancy.set_speaker(who)
    evolution_use.UNSEEN.set(not seen)
    try:
        # A thread of its own, so parts read together do not queue behind each other's database.
        async with person.few, ThreadSensitiveContext():
            zone = zone or await sync_to_async(clock.zone_of)(who)
            try:
                with clock.person(who, zone):
                    value = await asyncio.wait_for(read(), SECONDS)
            except Exception:  # noqa: BLE001 - what was held is left as it is, for the next opening
                log.exception("the morning brief's %s could not be read again", key)
                held = person.parts.get(key)
                value = held["value"] if held is not None and held["under"] == under else None
            if person.going.get(key, (None, None))[1] is asyncio.current_task():
                person.parts[key] = {"under": under, "at": time.time(), "value": value}
                del person.going[key]
                if not person.going:
                    await sync_to_async(_save)(who, person)
    except Exception:  # noqa: BLE001 - it is held in memory all the same
        log.exception("what the morning brief read again could not be kept")
    finally:
        if person.going.get(key, (None, None))[1] is asyncio.current_task():
            del person.going[key]


async def after_making(who, brief: dict, *, zone=None, google=None, root=None) -> None:
    """The reading that follows the morning's brief, so its first opening has everything at once."""
    def ready() -> dict[str, list]:
        from . import morning_brief

        _load(who, _of(who))
        return _under(who, brief, zone, morning_brief.settings_of(who))

    start(who, brief, await sync_to_async(ready)(), zone=zone, google=google, root=root, seen=False)
