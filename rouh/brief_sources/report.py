"""The Report in the morning brief: what ran while the person slept. Last night's Synapse
attempt, everything else scheduled, what was decided for them, and memory's failures."""
from __future__ import annotations

import logging
import re
import time
from datetime import date, datetime

from .. import clock

log = logging.getLogger("rouh.morning_brief")

#: How long before the last brief a Synapse attempt may have started and still be last night's.
REPORT_SLACK = 6 * 3600


def _report_since(who, today: date) -> float:
    """Where the Report starts: the last brief made before today, or a day ago when there is none."""
    from ..models import MorningBrief

    last = (MorningBrief.objects
            .filter(user_id=str(who.user_id), org_id=who.org_id or "", day__lt=today.isoformat())
            .order_by("-day").values_list("made_at", flat=True).first())
    return float(last) if last else time.time() - 24 * 3600


def _synapse_report(who, since: float) -> dict | None:
    """Last night's Synapse attempt in one plain paragraph, or why there was none. None where there is no loop."""
    from .. import memory_lab, reminders
    from ..synapse import db as synapse_db, improvements, nightly

    if not memory_lab.allowed_for(who):
        return None  # the memory lab is for the Creator Rouh and contributors (`rouh/memory_lab.py`)
    if not synapse_db.ready() or not improvements.ready():
        return None
    org, user = str(who.org_id), str(who.user_id)
    improvements.settle(org, user, run_state=nightly.run_state)
    scheduled = reminders.server_row(who, nightly.JOB)
    rows = [r for r in improvements.listing(org, user, 10)
            if r.get("source") != "backfilled" and (improvements.epoch(r.get("started_at")) or 0) >= since - REPORT_SLACK]
    if rows:
        row = rows[0]
        d = row.get("decision") or {}
        return {"number": row["number"], "outcome": row["outcome"],
                "outcome_words": improvements.OUTCOMES.get(row["outcome"], row["outcome"]),
                "idea": row.get("chosen") or "", "paragraph": improvements.paragraph(row),
                "decision": d if d.get("question") and not d.get("answer") else None,
                "address": f"/synapse/improvements/{row['number']}"}
    if scheduled is None:
        return None
    if scheduled.state == "paused":
        words = "The nightly Synapse run is paused, so nothing ran last night. Resume it in Clockwork (Schedule)."
    elif (scheduled.created_at or 0) > since:
        words = ("The nightly Synapse run is new: its first night is tonight at "
                 f"{reminders.Rule.of(scheduled).at_time or nightly.AT}.")
    elif scheduled.last_at and scheduled.last_at >= since and scheduled.last_said:
        words = f"The nightly Synapse run did not start last night: {scheduled.last_said}."
    else:
        words = "The nightly Synapse run did not start last night: Rouh was not running at its time."
    return {"number": None, "outcome": "none", "outcome_words": "Did not run", "idea": "", "paragraph": words,
            "decision": None, "address": "/synapse/improvements"}


def _memory(who, zone=None) -> dict | None:
    """Memory's failures, from the newest half-hourly check (`job_watch`, `synapse/health.py`): what is failing
    now, and what failed in the night and came right by itself. None when everything worked, so a good
    morning says nothing (Petar, 20 December 2026: "If a night is missed, Rouh should say so the next
    morning, not a month later")."""
    from .. import job_watch
    from ..synapse import health

    result = job_watch.kept()
    if not result:
        return None
    bad = [{"title": health.PLAIN_TITLES.get(j["job"], j["title"]), "why": job_watch._plain_why(j)}
           for j in health.memory_failures(result)]
    titles = {j["job"]: health.PLAIN_TITLES.get(j["job"], j["title"]) for j in result.get("jobs") or []}
    today = datetime.now(zone or clock.zone_of(who)).date()
    recovered = [titles[j] for j in health.unsaid(today, {j["job"] for j in health.memory_failures(result)})
                 if j in titles]
    if not bad and not recovered:
        return None
    worked = [health.PLAIN_TITLES.get(j["job"], j["title"]) for j in result.get("jobs") or []
              if j.get("ok") is True and health.is_memory(str(j.get("job") or ""))]
    return {"failing": bad, "recovered": recovered, "worked": worked, "gate": health.gate()["human"],
            "address": "/clockwork"}


def _checks(who, since: float, zone) -> dict | None:
    """What the background checks (the heartbeat) said they did the day before, once a day: the newest daily
    summary since the last brief. It was a notification every evening until 31 December 2026, and 19 of 21
    were never read (task 257)."""
    from .. import notice_push
    from ..models import HeartbeatBeat

    row = (HeartbeatBeat.objects.filter(user_id=str(who.user_id), org_id=who.org_id or "", trigger="summary",
                                        status="done", outcome__in=("note", "telegram"), started_at__gte=since)
           .exclude(said="").order_by("-id").first())
    if row is None:
        return None
    # One sent as a message before that day carries its heading and its beat's address.
    said = re.sub(r"\A\S+ Heartbeat \(Background checks\)[^\n]*\n+|\n+https?://\S+/anatomy/behaviour/beats\S*\s*\Z", "", row.said).strip()
    said = notice_push.plain_words(said)
    at = datetime.fromtimestamp(row.finished_at or row.started_at, zone)
    return {"said": said, "time": at.strftime("%H:%M"),
            "day": "Yesterday" if at.date() < datetime.now(zone).date() else "Today"} if said else None


def _report(who, since: float, zone=None) -> dict:
    """The Report: last night's Synapse attempt, then everything else scheduled that ran since the last brief.

    What came of a Clockwork item that is about Rouh and repeats is not here, the Synapse
    attempt included (`reminders.in_brief`). Petar, 18 October 2026: "The report with Rouh
    regular changes should also be removed from the morning brief. I can see those in
    notifications, so they don't need to be in the brief." What the people he gave authority
    decided for him, and Mutations' questions, stay.
    """
    from .. import decisions, nightly_feature, nightly_refactor, reminders
    from ..synapse import nightly

    zone = zone or clock.zone_of(who)
    try:
        loop = reminders.server_row(who, nightly.JOB)
        synapse = _synapse_report(who, since) if loop is None or reminders.in_brief(loop) else None
    except Exception:
        log.exception("the Report's Synapse part could not be read")
        synapse = {"number": None, "outcome": "none", "outcome_words": "Unknown", "idea": "", "decision": None,
                   "paragraph": "Last night's Synapse attempt could not be read just now.", "address": ""}
    ran = []
    for row in reminders.rows(who):
        if (not row.last_at or row.last_at < since or (row.kind == reminders.SERVER and row.job == nightly.JOB)
                or not reminders.in_brief(row)):
            continue
        at = datetime.fromtimestamp(row.last_at, zone)
        one = {"at": row.last_at, "time": at.strftime("%H:%M"),
               "day": "Yesterday" if at.date() < datetime.now(zone).date() else "Today",
               "what": reminders.title_of(row), "kind": row.kind, "said": (row.last_said or "")[:400]}
        if row.kind == reminders.SERVER and row.job == nightly_feature.JOB:
            # The night's one question, Accept or Reject and undo, drawn with its handle
            # under the line, while it waits (`decision_sources.NightlySource`).
            try:
                decisions.sync(who, kinds={"nightly", "genes"})
                # A night whose genes Mutations keeps is asked in its one line.
                one["decision"] = (decisions.newest_waiting(who, "genes")
                                   or decisions.newest_waiting(who, "nightly"))
            except Exception:
                log.exception("the Report's nightly feature decision could not be read")
        if row.kind == reminders.SERVER and row.job == nightly_refactor.JOB:
            # What the night refactored, with an Undo that reverts its commits (Petar, 15 October 2026).
            try:
                one["refactor"] = nightly_refactor.report_of(who, since)
            except Exception:
                log.exception("the Report's refactoring night could not be read")
        ran.append(one)
    ran.sort(key=lambda one: one["at"])
    # What the people he gave authority decided for him since the last brief, what they
    # tried that was not theirs, and what was held for him (`rouh/delegation.py`).
    delegated = []
    try:
        from .. import delegation

        for a in delegation.digest(who.user_id, who.org_id, since):
            at = datetime.fromtimestamp(a["at"], zone)
            delegated.append({"time": at.strftime("%H:%M"),
                              "day": "Yesterday" if at.date() < datetime.now(zone).date()
                              else "Today", "name": a["name"], "outcome": a["outcome"],
                              "said": a["said"] or a["why"], "words": a["words"][:400],
                              "why": a["why"] if a["outcome"] != "done" else ""})
    except Exception:
        log.exception("the Report's delegated decisions could not be read")
    # Mutations had a part here, the morning deck's size and the shelf, until the deck was taken
    # out on 19 October 2026 (fr_650809f11685). A trial's result is never brought here (N1).
    try:
        memory = _memory(who, zone)
    except Exception:
        log.exception("the Report's memory part could not be read")
        memory = None
    try:
        checks = _checks(who, since, zone)
    except Exception:
        log.exception("the Report's background checks could not be read")
        checks = None
    return {"ok": True, "since": since, "checks": checks, "synapse": synapse, "ran": ran[:20],
            "delegated": delegated, "memory": memory}
