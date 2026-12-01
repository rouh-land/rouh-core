"""The nightly feature run's own page in Evolution, at /evolution/nightly (`rouh/nightly_feature.py`).

    GET  /api/evolution/nightly        its schedule and switch, its nights and what each did, its settings
    POST /api/evolution/nightly        {"on": bool} switches it on or off; {"at": "HH:MM"} moves its time;
                                       {"start": true} starts tonight's night now
    GET  /api/evolution/nightly/first  the first night's explanation, once (`nightly_feature.first_run`):
                                       {"show": false} or {"show": true, "night", "started_at", "state",
                                       "spend", "at"}
    POST /api/evolution/nightly/first  {"seen": true} puts it away for good; {"pause": true} pauses the
                                       run and puts it away
    GET  /api/evolution/nightly/morning  the morning after one of a person's first nights, once: what
                                       each gene is, why it was built, where to find it (`morning`)
    POST /api/evolution/nightly/morning  {"seen": <night>} puts it away for good

Petar, 3 November 2026: the nightly run was a row on Clockwork, a reminder of Rouh's own; it is a
feature of its own now, beside the Incubator, which is where its ideas are read from and written to.
Its schedule is still kept in that same row (`nightly_feature.ensure`), so its time, its pauses and
its history carry over and the scheduler that has started every night so far starts every night now;
the row is shown here, and no longer on Clockwork (`rouh/web/clock.py`). Its caps and its rules are
the run's own constants and its lessons the task's `feedback.md`, read and never written here.
"""
from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path

from django.http import HttpRequest

from .common import answer, body_of, refuse, who

log = logging.getLogger(__name__)
NO_STORE = {"Cache-Control": "no-store"}


def _night(n) -> dict:
    from rouh import nightly_feature

    return {"number": n.number, "state": n.state, "why": n.why, "run_id": n.run_id,
            "run_state": nightly_feature.run_state(n.run_id) if n.state == "running" else "",
            "started_at": n.started_at, "feature": n.feature, "built": n.built, "report": n.report,
            "verdict": n.verdict, "words": n.words, "target": getattr(n, "target", None) or {}}


def _read(me) -> dict:
    """Everything the page shows, with its times on the person's own clock (`clock.person`)."""
    from rouh import clock

    with clock.person(me):
        return _read_now(me)


def _read_now(me) -> dict:
    from rouh import incubator, nightly_feature, nightly_ideas, reminders
    from rouh.config import config
    from rouh.models import NightlyFeatureNight

    row = nightly_feature.ensure(me)
    folder = nightly_feature.task_folder()
    lessons, lessons_path = "", ""
    if folder and config.assistant_repo:
        path = Path(config.assistant_repo) / folder / "feedback.md"
        if path.is_file():
            lessons, lessons_path = path.read_text(encoding="utf-8", errors="replace"), f"{folder}/feedback.md"
    nights = list(NightlyFeatureNight.objects.filter(org_id=str(me.org_id), user_id=str(me.user_id))
                  .order_by("-number")[:60])
    from_nightly = incubator.listing(me, source="nightly")
    return {
        "ok": True,
        "schedule": reminders.view(row) if row is not None else None,
        "task": folder,
        "caps": {"dollars": int(nightly_feature.NIGHT_CAP), "services": nightly_feature.MOST_SERVICES,
                 "hours": nightly_feature.NIGHT_HOURS, "at": nightly_feature.AT},
        # What it may really spend: the night's cap under the vault's card, or nothing without one.
        "spend": nightly_feature.spending_said(me),
        "lessons": lessons, "lessons_path": lessons_path,
        "lesson_count": len(re.findall(r"^#{2,4} ", lessons, re.M)),
        "nights": [_night(n) for n in nights],
        "ideas": {"all": len(from_nightly),
                  "new": sum(1 for v in from_nightly if v["status"] == "new"),
                  "built": sum(1 for v in from_nightly if v["status"] == "built"),
                  # What tonight may pick, by the rule the night is held to (`nightly_ideas`).
                  "pickable": len(nightly_ideas.pickable(me)), "rule": nightly_ideas.RULE},
    }


async def page(request: HttpRequest):
    from rouh import nightly_feature, reminders

    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if request.method == "POST":
        b = body_of(request)
        row = await asyncio.to_thread(nightly_feature.ensure, me)
        if row is None:
            return refuse("The nightly run is off on this Rouh (Anatomy, Meta, What Rouh keeps and runs), "
                          "so there is nothing to schedule.", 400)
        try:
            if "on" in b:
                from rouh import clock

                def switch():
                    with clock.person(me):
                        return reminders.change(me, row.id, state="on" if b.get("on") else "paused")

                await asyncio.to_thread(switch)
            if b.get("at"):
                at = str(b["at"]).strip()
                if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at):
                    return refuse("A time is HH:MM, such as 04:30.", 400)
                from rouh import clock

                def move():
                    with clock.person(me):
                        return reminders.change(me, row.id, first=reminders.moment_of(at))

                await asyncio.to_thread(move)
            if b.get("start"):
                said = await nightly_feature.start(me, trying=True)
                got = await asyncio.to_thread(_read, me)
                return answer({**got, "said": said}, headers=NO_STORE)
        except ValueError as exc:
            return refuse(str(exc), 400)
    elif request.method != "GET":
        return refuse("GET or POST.", 405)
    return answer(await asyncio.to_thread(_read, me), headers=NO_STORE)


async def first(request: HttpRequest):
    """The first night's explanation, once, for the main screen (`app/nightly_first.js`)."""
    from rouh import clock, nightly_feature, reminders

    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if request.method == "GET":
        got = await asyncio.to_thread(nightly_feature.first_run, me)
        return answer({"ok": True, "show": got is not None, **(got or {})}, headers=NO_STORE)
    if request.method != "POST":
        return refuse("GET or POST.", 405)
    b = body_of(request)
    paused = False
    if b.get("pause"):
        row = await asyncio.to_thread(reminders.server_row, me, nightly_feature.JOB)
        if row is not None:
            def pause():
                with clock.person(me):
                    return reminders.change(me, row.id, state="paused")

            await asyncio.to_thread(pause)
            paused = True
    if b.get("seen") or b.get("pause"):
        await asyncio.to_thread(nightly_feature.first_seen, me)
    return answer({"ok": True, "paused": paused}, headers=NO_STORE)


async def morning(request: HttpRequest):
    """The morning after one of a person's first nights, once, for the main screen (`app/nightly_first.js`):

    GET  {"show": false} or {"show": true, "night", "genes": [{"id", "name", "kind", "what", "why",
         "find", "state", "on", "kept", "address"}], "first", "state", "at", "spend"}
    POST {"seen": <night>} puts that morning, and the first night's explanation, away for good.
    Keep it and Turn it off are the gene's own answers (`POST /api/evolution/genes/<id>/answer`)."""
    from rouh import nightly_feature

    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    if request.method == "GET":
        got = await asyncio.to_thread(nightly_feature.morning, me)
        return answer({"ok": True, "show": got is not None, **(got or {})}, headers=NO_STORE)
    if request.method != "POST":
        return refuse("GET or POST.", 405)
    b = body_of(request)
    try:
        night = int(b.get("seen") or 0)
    except (TypeError, ValueError):
        return refuse("seen is the night's number.", 400)
    if night < 1:
        return refuse("seen is the night's number.", 400)
    await asyncio.to_thread(nightly_feature.morning_seen, me, night)
    return answer({"ok": True}, headers=NO_STORE)
