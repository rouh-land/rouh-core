"""Where memory's reading is done when its owner could choose: on their own Claude or ChatGPT plan at $0, or on
their own paid key, up to a limit in dollars a day (Petar, 28 December 2026, task 182, step 182-45).

A plan is made for one person's ordinary use, and a busy memory makes many hundreds of readings a day. So whoever has
both a plan and a paid key is asked once which one memory uses (`rouh/sources/memory_reads.py`, a decision with about
what a day costs), and may change it any time on the Models page. Until they answer nothing changes: the plan reads,
and never the key. What they chose is kept per organisation in `app_state`.

On the key, a day's readings stop at the limit (`waits`): the rest wait for the next day, and the owner is told once
that day. Old items read again by themselves (`reread.py`) stay inside the same limit; a whole pile of them started
with the Memory page's own button is a yes of its own.
"""
from __future__ import annotations

import json
import logging
import math
import time
from datetime import datetime

log = logging.getLogger("rouh.synapse.reads_road")

PLAN, KEY = "plan", "key"
#: Dollars a day on the key unless the owner set another limit, and the most the page takes.
LIMIT, LIMIT_MOST = 5.0, 100.0
#: How long what a day has cost, and the choice, are held, in seconds.
_FRESH, _HELD = 30.0, 5.0

_spent: dict = {}
_choice: dict = {}
_a_day: dict = {}


def _purposes() -> list[str]:
    """Memory's reading in the cost log: the purposes of every use marked `plan_reads`."""
    from .. import modeldefaults

    return [p for u in modeldefaults.USES if u.plan_reads for p in u.purposes]


def _org(org_id) -> str:
    from ..tenancy import DEFAULT_ORG_ID

    return str(org_id or "") or DEFAULT_ORG_ID


def _key(org_id) -> str:
    return f"memory_reads_on:{_org(org_id)}"


def state(org_id) -> dict:
    """What is kept: `on` (plan, key or nothing chosen), `limit`, who chose it and when, and the day last told."""
    from ..models.memory import AppState

    held = _choice.get(_org(org_id))
    if held and time.monotonic() - held[0] < _HELD:
        return dict(held[1])
    raw = AppState.objects.filter(key=_key(org_id)).values_list("value", flat=True).first()
    try:
        got = json.loads(raw) if raw else {}
    except ValueError:
        got = {}
    got = got if isinstance(got, dict) else {}
    _choice[_org(org_id)] = (time.monotonic(), got)
    return dict(got)


def _keep(org_id, **changes) -> dict:
    from ..models.memory import AppState

    _choice.pop(_org(org_id), None)
    now = {**state(org_id), **changes}
    AppState.objects.update_or_create(key=_key(org_id), defaults={"value": json.dumps(now)})
    _choice.pop(_org(org_id), None)
    return now


def on_key(org_id) -> bool:
    """Whether the owner chose their paid key for memory's reading, and a key is still here: with it gone, the plan
    reads. Never raises: no, so nothing is paid for."""
    from .. import providerkeys

    try:
        return state(org_id).get("on") == KEY and bool(providerkeys.available(str(org_id or "") or None))
    except Exception:  # noqa: BLE001 - cannot be read: the plan, as nobody had chosen
        log.exception("where memory of %s reads could not be told", org_id)
        return False


def limit(org_id) -> float:
    try:
        return float(state(org_id).get("limit") or LIMIT)
    except (TypeError, ValueError):
        return LIMIT


class Refused(ValueError):
    """A choice that cannot be taken, in words for the page."""


def put(org_id, on: str | None = None, most=None, by: str = "") -> dict:
    """The owner's choice, saved: which one reads, and the limit in dollars a day on the key."""
    changes: dict = {}
    if on is not None:
        if on not in (PLAN, KEY):
            raise Refused("Say whether memory reads on your plan or on your key.")
        if on == KEY and not key_model(org_id):
            raise Refused("There is no key here that memory can read on. Add one first.")
        changes["on"] = on
        if on == KEY and state(org_id).get("on") != KEY:
            # What a key was already used for that day, before this choice, is not counted against its limit.
            changes.update(since=time.time(), told="")
    if most is not None:
        try:
            usd = round(float(most), 2)
        except (TypeError, ValueError):
            usd = math.nan
        if not 0.1 <= usd <= LIMIT_MOST:
            raise Refused(f"The daily limit is between $0.10 and ${LIMIT_MOST:.0f}.")
        changes.update(limit=usd, told="")
    if changes:
        _keep(org_id, **changes, by=str(by or "")[:120], at=time.time())
        log.info("memory of %s reads on %s", org_id, {k: v for k, v in changes.items() if k != "told"})
    return state(org_id)


# --- what there is to choose between -------------------------------------------------------------------

def key_model(org_id) -> str:
    """The model memory reads on when it reads on a key here, or ""."""
    from .. import modeldefaults

    got = modeldefaults.per_use_model("synapse_helper", str(org_id or "") or None)
    return "" if got in (modeldefaults.NONE, modeldefaults.OFF) else got


def has_plan(org_id) -> bool:
    """Whether a plan of the owner's is signed in here that memory may read on."""
    from .. import claude_plan, codex_plan

    return claude_plan.on() is True or (codex_plan.on() is True and codex_plan.allowed("synapse_helper", org_id))


def room_on_plans(org_id) -> int:
    """How many readings a day the plans signed in here take (`ai.PLAN_CALLS_PER_DAY`)."""
    from .. import claude_plan, codex_plan
    from . import ai

    here = {"claude_code": claude_plan.on() is True,
            ai.CODEX_BACKEND: codex_plan.on() is True and codex_plan.allowed("synapse_helper", org_id)}
    return sum(n for way, n in ai.PLAN_CALLS_PER_DAY.items() if here.get(way))


def a_day(org_id) -> int:
    """About how many new readings memory asked for a day over the last week."""
    from . import db, reread

    held = _a_day.get(_org(org_id))
    if held and held[1] and time.monotonic() - held[0] < 600:
        return held[1]
    now = time.time()
    row = db.row("SELECT count(*) AS n, min(started_at) AS since FROM llm_requests WHERE org_id = %s AND started_at > %s "
                 "AND source IS DISTINCT FROM %s AND purpose = ANY(%s)", (_org(org_id), now - 7 * 86400, reread.SOURCE, _purposes())) or {}
    days = max(1.0, min(7.0, (now - float(row.get("since") or now)) / 86400))
    got = round(int(row.get("n") or 0) / days)
    _a_day[_org(org_id)] = (time.monotonic(), got)
    return got


def about_a_day(org_id) -> float:
    """About what a day's readings cost on the key, in dollars."""
    from . import reread

    model = key_model(org_id)
    return reread.cost(model, a_day(org_id)) if model else 0.0


def shown(org_id) -> dict:
    """For the Models page: nothing to choose (`both` false) without a plan and a key."""
    from ..config import model_name

    model = key_model(org_id)
    both = bool(model) and has_plan(org_id)
    return {"both": both, "on": KEY if on_key(org_id) else PLAN, "limit": limit(org_id),
            "model": model_name(model) if model else "", "about": round(about_a_day(org_id), 2) if model else 0,
            "today": round(today(org_id), 2) if on_key(org_id) else 0}


# --- the day's limit -----------------------------------------------------------------------------------

def _midnight() -> tuple[str, float]:
    """The owner's own day, and when it began."""
    from .. import clock

    now = datetime.now(clock.zone())
    return now.strftime("%Y-%m-%d"), now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def today(org_id) -> float:
    """What memory's reading has cost on a key since the owner's midnight, or since they chose it that day, in
    dollars: old items read again included."""
    from . import db

    day, since = _midnight()
    since = max(since, float(state(org_id).get("since") or 0))
    held = _spent.get(_org(org_id))
    if held and held["day"] == day and time.monotonic() - held["at"] < _FRESH:
        return held["usd"]
    usd = float(db.value("SELECT coalesce(sum(cost_usd), 0) FROM llm_requests WHERE org_id = %s AND started_at >= %s "
                         "AND purpose = ANY(%s)", (_org(org_id), since, _purposes())) or 0)
    _spent[_org(org_id)] = {"day": day, "at": time.monotonic(), "usd": usd}
    return usd


def waits(org_id) -> str:
    """Why a reading waits for tomorrow, or "": the owner chose the key, and the day's limit is reached."""
    if not on_key(org_id):
        return ""
    most = limit(org_id)
    if today(org_id) < most:
        return ""
    _tell(org_id, most)
    return f"memory has read for ${most:.2f} today, your limit; it goes on tomorrow"


def _tell(org_id, most: float) -> None:
    """Said once that day."""
    from types import SimpleNamespace

    from .. import notices
    from . import ai, master

    day, _ = _midnight()
    if state(org_id).get("told") == day:
        return
    _keep(org_id, told=day)
    try:
        ai.run(notices.notify(
            who=SimpleNamespace(user_id=str(master.owner_id() or ""), org_id=_org(org_id)),
            key=f"memory-limit-{_org(org_id)}-{day}", title="Memory reached its limit for today",
            body=f"It has read for ${most:.2f} on your key. What is left waits until tomorrow, and is found by its "
                 "words meanwhile. You can change the limit on the Models page.",
            link="/anatomy/behaviour/models", link_label="Models", kind="rouh"), 60)
    except Exception:  # noqa: BLE001 - the Models page says it all the same
        log.warning("memory's limit could not be said", exc_info=True)


__all__ = ["KEY", "LIMIT", "PLAN", "Refused", "a_day", "about_a_day", "has_plan", "key_model", "on_key", "put", "shown",
           "state", "today", "waits"]
