"""The nightly Synapse run: one idea a night, measured, kept only when it helps (Petar, 5 October 2026).

Petar asked by voice for a recursive self-improvement loop for Synapse, serving one goal: when he writes a
message in any Rouh chat, Rouh already has what Synapse Master knows about it, quickly and accurately.

**When.** At 02:00 on the owner's own clock, every night, as a row of Rouh's own scheduled work: a reminder of
kind `server` whose job is `synapse_nightly` (`ensure`). So it is on the Reminders page and in `upcoming`,
and he pauses it, resumes it or moves it the way he does any reminder (`change_scheduled`). It is never a
chat turn: a scheduled turn may not change Rouh (`rouh/protected.py`), and this changes Rouh.

**What.** `start` writes the night's attempt row first (`improvements.start`), so there is always a row. Then
Rouh's core measures what runs now, one worker of the kind `improve_myself` starts is told the figures
(`start_worker`, with the standing brief in the folder above, `nightly_brief.md`) and proposes one idea as
settings, and the core compares the two and keeps or discards it by its own rules: `night.py` has the whole of it,
and why. `baseline` only measures.

From 1 November to 28 December 2026 no night tried an idea: a worker in the containers cannot reach the database,
by design, and nothing else measured for it. Petar, 28 December 2026, kept that design, so the core measures.

**Where no Claude plan answers** (a contributor's Rouh), a night only measures (`measure_in_core`): comparing an
idea there would be paid for by the question.

**Always a row.** A night that could not go on is written down as failed with the reason; one nothing looks after
any more is called failed by `improvements.settle`, which the morning brief, the lab and the next night run first.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable

#: Named for the old path (`rouh/synapse/nightly.py`), so the log reads as it did before the move.
log = logging.getLogger("rouh.synapse.nightly")

JOB = "synapse_nightly"
#: What the row says on the Reminders page.
WHAT = "Try one idea to make Synapse better, measure it, and keep it only if it helps"
#: Its line on the Reminders page and in the morning brief (`reminders.title_of`).
TITLE = "Synapse nightly improvement run"
AT = "02:00"
MODES = ("full", "baseline")
BRIEF = Path(__file__).resolve().parent.parent / "nightly_brief.md"


# --- the scheduled row --------------------------------------------------------------------------

def ensure(who) -> Any | None:
    """The person's row for the nightly run, made once (daily at 02:00 on their clock) and never again.

    A row the owner paused or moved stays as they left it; a deleted one is made again, since it is Rouh's own job
    and pausing is how it is stopped. Only for a person with a Synapse Master, and not made while
    the nightly try is off here (`rouh/lean.py`): a row already there stays, and skips when due."""
    from ... import clock, lean, memory_lab, reminders
    from .. import db, master

    if not db.ready() or not master.of(str(who.org_id), str(who.user_id)):
        return None
    got = reminders.server_row(who, JOB)
    if not memory_lab.allowed(str(who.org_id)):
        # The memory lab is for the Creator Rouh and contributors (Petar, 17 and 22 December 2026): on any other
        # Rouh the row made before is taken off Clockwork, and none is made.
        if got is not None and memory_lab.surely_not(str(who.org_id)):
            reminders._mine(who).filter(id=got.id).delete()
            log.info("the nightly Synapse run's row %s is taken off %s: the memory lab is not for this Rouh",
                     got.id, who.org_id)
        return None
    if got is not None or not lean.runs("synapse_nightly", str(who.org_id)):
        return got
    with clock.person(who):
        first = reminders.moment_of(AT)
    row = reminders.add_server(who, job=JOB, title=TITLE, what=WHAT, first=first, repeat="daily")
    log.info("the nightly Synapse run is scheduled for %s/%s at %s on their clock (reminder %s)",
             who.org_id, who.user_id, AT, row.id)
    return row


def brief_for(attempt: dict, rule: str = "") -> str:
    """The standing brief, tonight's number, and `rule`: what an unattended run may see of the person's silos
    (`silos.run_rule`)."""
    from ... import owner

    # A worker's brief leaves Rouh here, so the owner's marks in the standing brief are filled in for them.
    return owner.say(f"{BRIEF.read_text()}\n\n## Tonight\n\nYour attempt is number **{attempt['number']}**.\n{rule}",
                     attempt["user_id"])


#: Why a night cannot measure anything where this Rouh runs, or "" when it can (`cannot_measure`).
IN_CONTAINERS = (
    "The nightly Synapse worker was not started, because in the containers it could not measure anything: its "
    "worker is kept off the database network on purpose and holds no database password, so it cannot reach the "
    "frozen benchmark copy of Synapse Master or this attempt's row, and the server's way in "
    "(deploy/with-rouh-env.sh, through systemd) does not exist there. How a job may reach the live database "
    "safely is Decision 422, which is the owner's; until it is answered, each night is written down as failed "
    "with this reason rather than as a failure with none.")


def cannot_measure() -> str:
    """Why tonight's worker could measure nothing, or "". On the server a worker reaches the live database
    through deploy/with-rouh-env.sh. In the containers (the protected core's socket is set) it cannot, unless
    the installation names a way that was agreed (ROUH_SYNAPSE_NIGHTLY_ROUTE, the answer to Decision 422)."""
    import os

    if (os.environ.get("ROUH_SYNAPSE_NIGHTLY_ROUTE") or "").strip():
        return ""
    if os.environ.get("ROUH_GUARD_SOCKET") or os.environ.get("ROUH_SHELL") == "worker":
        return IN_CONTAINERS
    return ""


async def start(who, *, mode: str = "full", cfg: Any = None, crew: Any = None, one: Any = None,
                emit: Callable | None = None, run_state: Callable[[str], str] | None = None) -> dict:
    """Tonight's attempt: its row, and Rouh's core measuring what runs now; its worker starts once that is there
    (`night.beat`). Returns the attempt row; never raises."""
    import asyncio

    from .. import heldout
    from . import improvements, night

    mode = mode if mode in MODES else "full"
    org, user = str(who.org_id), str(who.user_id)
    await asyncio.to_thread(improvements.settle, org, user, run_state=run_state)
    busy = await asyncio.to_thread(improvements.running, org, user)
    attempt = await asyncio.to_thread(improvements.start, org, user, mode=mode, source="nightly")
    if busy:
        return await asyncio.to_thread(improvements.fail, org, user, attempt["number"],
                                       f"Attempt {busy[0]['number']} was still running, so a second one was not "
                                       "started on top of it.")
    try:
        await asyncio.to_thread(heldout.plan_model, org)
    except heldout.Refused:
        return await asyncio.to_thread(measure_in_core, org, user, attempt)
    return await asyncio.to_thread(night.begin, org, user, attempt)


async def start_worker(who, attempt: dict, *, cfg: Any = None, crew: Any = None, one: Any = None,
                       emit: Callable | None = None) -> str:
    """The run that thinks of tonight's idea, and its id. Raises `starting.CannotStart` when nothing takes it."""
    import asyncio

    from ... import silos, starting

    org, user = str(who.org_id), str(who.user_id)
    rule = await asyncio.to_thread(silos.run_rule, user, org)
    got = await starting.start(brief=await asyncio.to_thread(brief_for, attempt, rule),
                               title=f"Synapse nightly #{attempt['number']}", preset="improve_myself", org_id=org,
                               cfg=cfg, crew=crew, one=one, emit=emit,
                               # Synapse's own nightly work (`rouh/task_origin.py`).
                               made_by="process:synapse")
    return str(got.get("id") or "")


#: Why a night with no Claude plan only measures, said on its row.
CORE_ONLY = ("Only measured: comparing an idea needs a Claude plan to answer and judge the test questions, and none "
             "is connected here, so tonight tried no idea.")


def measure_in_core(org: str, user: str, attempt: dict, *, wait: bool = False) -> dict:
    """Tonight's self-test, run by Rouh's core itself in a thread of its own, and written onto the attempt.

    The benchmark's frozen set is passed judged when Synapse's code changed since the last judged night (or a
    week went by), and unjudged otherwise, which costs a hundredth of a cent; the current, time and as-of set
    (`evalbench.run_current`, on live Master) is always judged, for about half a dollar. The row ends as a
    baseline with the measures as its `before`, so the Improvements page and the morning brief read it as
    they read any night. `wait` runs it here instead of in a thread (`manage.py synapse_attempt measure`)."""
    import threading

    from . import improvements

    improvements.update(org, user, attempt["number"], {"mode": "baseline", "chosen": "measure only",
                                                         "why_chosen": CORE_ONLY})

    def night():
        from django.db import connection

        try:
            got = _measure(org, user, attempt)
            improvements.update(org, user, attempt["number"], got)
        except Exception as exc:  # noqa: BLE001 - the row says what stopped it
            log.exception("the nightly Synapse self-test failed")
            improvements.fail(org, user, attempt["number"], f"The self-test in Rouh's core stopped: "
                                                             f"{type(exc).__name__}: {exc}")
        finally:
            connection.close()

    if wait:
        night()
    else:
        threading.Thread(target=night, name=f"synapse-selftest-{attempt['number']}", daemon=True).start()
    return improvements.one(org, user, attempt["number"]) or attempt


def _judge_frozen(org: str, user: str, code: str) -> bool:
    """Whether tonight's frozen pass is judged: when the code it measures differs from the last judged night's,
    or the last judged night is a week old."""
    from ... import lean
    from .. import db

    if not lean.runs("memory_judge", org):
        return False
    last = db.row("SELECT before, started_at FROM synapse.attempt WHERE org_id = %s AND user_id = %s AND "
                  "outcome = 'baseline' AND (before->>'answer') IS NOT NULL ORDER BY number DESC LIMIT 1", (org, user))
    if not last:
        return True
    from datetime import datetime, timedelta, timezone

    old = last["started_at"] and datetime.now(timezone.utc) - last["started_at"] > timedelta(days=7)
    return bool(old) or str((last.get("before") or {}).get("_synapse_code") or "") != code


def _measure(org: str, user: str, attempt: dict) -> dict:
    from .. import evalbench

    code = evalbench.synapse_code()
    from .. import heldout

    try:
        # Answered as a chat answers (a model reading the handed pack) and judged, both on the owner's Claude
        # plan: realistic, and at no API cost, every night (task 85, item 3). Elsewhere, as before.
        heldout.plan_model(org)
        plan = True
    except heldout.Refused:
        plan = False
    judged = plan or _judge_frozen(org, user, code)
    frozen = evalbench.run(org, user, judge=judged, plan=plan)
    # Asked to be judged, but the judge could not answer tonight: run unjudged, with no answers paid for
    # (`evalbench._judge_tonight`, task 182), and said so.
    skipped = judged and not frozen.get("judged")
    judged = bool(frozen.get("judged"))
    before = evalbench.measures(frozen)
    spend = float(frozen.get("spend_usd") or 0)
    lines = [f"Frozen set ({'answered and judged on the Claude plan' if plan else 'judged' if judged else 'not judged'}): "
             + (f"wholly right {_pct(before.get('wholly_right'))}, " if before.get("wholly_right") is not None else "")
             + f"recall {_pct(before.get('recall'))}"
             + (f", answers {_pct(before.get('answer'))}, citations {_pct(before.get('citation'))}" if judged else "")
             + f", {before.get('leaks') or 0} leaks, pack p95 {before.get('p95_ms')} ms."]
    if skipped:
        lines.append(f"The judge could not answer tonight ({frozen.get('unjudged_why') or 'no reason given'}), "
                     "so no answers were asked or paid for.")
    by_group = {}
    if evalbench.current_available():
        cur = evalbench.run_current(org, user)
        spend += float(cur.get("spend_usd") or 0)
        for k, v in cur["summary"]["current"].items():
            if k not in ("errors",):
                before[f"current.{k}"] = v
        by_group = {k: v for k, v in cur["summary"].items() if k != "current"}
        c = cur["summary"]["current"]
        lines.append(f"Current, time and as-of set on live Master ({c['questions']} questions): recall "
                     f"{_pct(c.get('recall'))}, answers {_pct(c.get('answer'))}, {c.get('stale_shown')} packs "
                     "handed a replaced fact as current.")
    report = "Last night Synapse measured itself in Rouh's core. " + " ".join(lines)
    from .. import health

    bad = health.measured_badly(before)
    if bad:
        # Not a measurement: said as a failed night, never as a baseline (task 85, item 1).
        return {"outcome": "failed", "benchmark": before.get("_benchmark", ""), "before": before,
                "experience": {"current_by_group": by_group, "frozen_judged": judged}, "spend_usd": round(spend, 4),
                "conclusion": f"The self-test did not measure: {bad}.", "report": report}
    return {"outcome": "baseline", "benchmark": before.get("_benchmark", ""), "before": before,
            "experience": {"current_by_group": by_group, "frozen_judged": judged}, "spend_usd": round(spend, 4),
            "conclusion": CORE_ONLY, "report": report}


def _pct(v) -> str:
    return "n/a" if v is None else f"{100 * float(v):.1f}%"


def run_state(run_id: str) -> str:
    """A run's state in the run list's words, or "" when the register has no row."""
    from ... import runs

    row = runs.get(run_id)
    return runs.status_of(row) if row is not None else ""


def said_line(attempt: dict) -> str:
    """What the Reminders page says it did last time, after "Last time, ...:"."""
    if attempt.get("outcome") == "failed":
        return f"attempt {attempt['number']} could not start: {attempt.get('conclusion') or 'see the Improvements page'}"
    return (f"attempt {attempt['number']} is measuring what runs now"
            + ("" if attempt.get("mode") == "baseline" else ", and then tries one idea")
            + "; its result is on the Synapse lab's Improvements page")
