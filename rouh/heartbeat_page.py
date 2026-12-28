"""What the Heartbeat page draws: everything it shows (`view`), and the last days' beats as the
day picture has them (`days_of`). Read from the rows and changed nowhere here.
"""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from . import clock, quests
from .heartbeat_rows import (_dollars, _midnight, _models, _spent_between, _whose, approval_line, beat_address,
                             beat_reserve, cap_reached, decision_numbers_of, ensure, spend)
from .heartbeat_settings import TELL_WHY, config_of, duty_label

log = logging.getLogger("rouh.heartbeat")


def view(who, beats: int = 60) -> dict:
    """Everything the Heartbeat page shows, for this person: the heartbeat and nothing else,
    and the quests it carries by name."""
    from . import lean

    m = _models()
    row = ensure(who)
    cfg = config_of(row)
    now = time.time()
    setting = lean.setting("heartbeat", str(getattr(who, "org_id", "") or "") or None)
    off = not setting["on"]
    spent_today = spend(row, _midnight())
    timer_at = (row.last_beat_at or row.created_at or now) + (row.interval_minutes or 30) * 60
    nxt = min([t for t in (timer_at, row.due_at) if t] or [timer_at])
    works = quests.all_of(who)
    titles = {w.id: (f"Quest {w.task_number} “{w.title}”" if w.task_number else w.title)
              for w in works}
    hrefs = {w.id: quests.address(w) for w in works}
    rows = list(m.HeartbeatBeat.objects.filter(**_whose(who)).order_by("-id")[:beats])
    asks = list(m.HeartbeatApproval.objects.filter(**_whose(who)).order_by("-id")[:60])
    asks.sort(key=lambda a: (a.state != "waiting", -a.id))
    decided = decision_numbers_of(asks)

    def raised(work_id, duties) -> dict:
        if work_id is not None:
            return {"work": work_id, "label": titles.get(work_id, "A deleted quest"),
                    "href": hrefs.get(work_id, quests.address())}
        names = [duty_label(cfg, d) for d in (duties or [])]
        return {"duties": list(duties or []), "label": "; ".join(names) or "Its duties"}

    return {
        "state": {
            "paused": row.state == "paused", "off": off, "setting": setting,
            "interval_minutes": row.interval_minutes,
            "daily_cap": _dollars(row.daily_cap), "daily_cap_value": str(row.daily_cap),
            "spent_today": _dollars(spent_today), "chat": row.chat_id or "",
            "capped": cap_reached(row, cfg, spent_today, beat_reserve(row)),
            "last_full": (clock.clock(row.last_full_at) + f", {_ago(now - row.last_full_at)} ago"
                          if row.last_full_at else ""),
            "next": "" if row.state == "paused" or off else (
                clock.clock(nxt) + (f" ({row.due_what})" if row.due_at and nxt == row.due_at
                                    and row.due_what else "")),
            "pending": len(row.pending or []),
            "held": len(row.held or []),
            "notes": [{"at": clock.clock(n.get("at")), "text": n.get("text") or "",
                       "seen": bool(n.get("seen"))} for n in (row.notes or [])][-8:],
            # The update that made beats jobs turned it off here, and says so (migration 0261).
            "turned_off": (str(((row.own or {}).get("turned_off") or {}).get("said") or "")
                           if off else ""),
            "last_look": _look_said((row.own or {}).get("last_look"), now),
            "dear": _dear_said(who),
            "dear_href": _dear_href(who),
            "agent": _agent_said(who),
        },
        "config": cfg,
        "worth": TELL_WHY,
        "works": [{**quests.summary(w), "line": quests.line(w), "tally": quests.tally(w)}
                  for w in works],
        "beats": [{
            "id": b.id, "trigger": b.trigger, "status": b.status, "reason": b.reason,
            "outcome": b.outcome, "said": b.said, "tools": b.tools or [],
            "events": [e.get("what") or e.get("kind") for e in (b.events or [])][:8],
            "cost": _dollars(b.cost) if b.cost is not None else "",
            "kind": b.kind, "run": b.run_id, "subjects": list(b.subjects or []),
            "when": _when(b.started_at, now),
            "took": _ago((b.finished_at or now) - b.started_at) if b.status != "skipped" else "",
            "by": raised(b.work_id, b.duties), "raised": raised(b.work_id, b.duties)["label"],
        } for b in rows],
        "approvals": [{
            "id": a.id, "tool": a.tool, "what": a.what, "to_whom": a.to_whom, "why": a.why,
            "cost": a.cost, "blocking": a.blocking, "state": a.state, "on": a.answered_on,
            "result": a.result[:600], "line": approval_line(a, decided.get(a.id)),
            "decision": decided.get(a.id),
            "asked": _when(a.asked_at, now),
            "answered": _when(a.answered_at, now) if a.answered_at else "",
            "by": raised(a.work_id, [a.duty] if a.duty else []),
        } for a in asks],
        "days": days_of(who, row, cfg, now, off=off),
        "carried": _cards(who, row, works),
    }


#: How a beat ended, as the day picture on the Heartbeat page draws it, in the order its
#: legend lists them: skipped in code, let sleep by the wake-up check, decided nothing,
#: left a note, messaged, asked for a yes, failed, still running.
ENDS = {"skipped": "Skipped in code", "slept": "Check let it sleep", "nothing": "Did nothing",
        "note": "Left a note", "message": "Messaged you", "asked": "Asked for your yes",
        "failed": "Failed", "running": "Running"}
#: How many days the day picture can step back through, today included.
DAYS_BACK = 7


def asked_in(b) -> bool:
    """Whether a beat asked for the owner's yes, from its own record: it called heartbeat_ask, or
    a call of its was held back for a yes. Never from the queue alone, so deleting what it
    queued does not rewrite what the beat did."""
    return any(t.get("name") == "heartbeat_ask" or t.get("held") for t in (b.tools or []))


def end_of(b, asked: bool) -> str:
    """One word for how a beat ended (`ENDS`), as the day picture marks it."""
    if b.status in ("running", "queued"):
        return "running"
    if b.status == "skipped":
        return "slept" if (b.reason or "").startswith("The wake-up check") else "skipped"
    if b.status == "failed":
        return "failed"
    # A message first, so the day's messages here are the Beats page's (`beatlog`).
    if b.outcome == "telegram":
        return "message"
    if asked:
        return "asked"
    return "note" if b.outcome == "note" else "nothing"


def days_of(who, row, cfg: dict, now: float, *, off: bool = False) -> dict:
    """The last `DAYS_BACK` days on the owner's clock, each with every beat of it placed by its
    minute of the day, its lane (its own duties, or a quest) and how it ended, and the day's
    spend from the log of every model request, so the page's day picture, its tiles and its
    week of bars are one set of numbers. Today's spend is `spend` since midnight, the very
    number the cap is held to."""
    m = _models()
    today = clock.moment(now).replace(hour=0, minute=0, second=0, microsecond=0)
    starts = [(today - timedelta(days=i)) for i in range(DAYS_BACK - 1, -1, -1)]
    first = starts[0].timestamp()
    rows = list(m.HeartbeatBeat.objects.filter(**_whose(who), started_at__gte=first)
                .order_by("started_at")[:3000])
    # bounded: only what the beats already read above asked, at most 3,000 of one week, one column
    asked = set(m.HeartbeatApproval.objects.filter(**_whose(who), beat_id__in=[b.id for b in rows])
                .values_list("beat_id", flat=True))
    out = []
    for i, start in enumerate(starts):
        a = start.timestamp()
        b_end = starts[i + 1].timestamp() if i + 1 < len(starts) else now + 1
        beats = []
        for b in rows:
            if not (a <= b.started_at < b_end):
                continue
            at = clock.moment(b.started_at)
            end = end_of(b, b.id in asked or asked_in(b))
            beats.append({"id": b.id, "min": at.hour * 60 + at.minute, "at": at.strftime("%H:%M"),
                          "lane": b.work_id, "end": end, "woke": b.trigger,
                          "why": (b.reason or "")[:300] if end in ("skipped", "slept", "failed") else "",
                          "said": (b.said or "")[:300] if b.status != "skipped" else "",
                          "cost": _dollars(b.cost) if b.cost is not None else ""})
        counts = {k: 0 for k in ENDS}
        for x in beats:
            counts[x["end"]] += 1
        spent = spend(row, a) if i + 1 == len(starts) else _spent_between(row, a, b_end)
        out.append({"day": start.strftime("%Y-%m-%d"),
                    "label": "Today" if i + 1 == len(starts) else
                    "Yesterday" if i + 2 == len(starts) else start.strftime("%a %-d %b"),
                    "short": start.strftime("%a"),
                    "spent": _dollars(spent), "spent_value": float(spent),
                    "beats": beats, "counts": counts})
    local = clock.moment(now)
    nxt = None
    if row.state != "paused" and not off:
        timer_at = (row.last_beat_at or row.created_at or now) + (row.interval_minutes or 30) * 60
        at = min([t for t in (timer_at, row.due_at) if t] or [timer_at])
        when = clock.moment(at)
        if when.date() == local.date():
            nxt = when.hour * 60 + when.minute
    return {"list": out, "now_min": local.hour * 60 + local.minute, "next_min": nxt,
            "ends": ENDS, "cap_value": float(row.daily_cap or 0),
            "per_day": int(cfg["messages"]["per_day"])}


def _look_said(look, now: float) -> str:
    if not isinstance(look, dict) or not look.get("at"):
        return ""
    return f"{clock.clock(look['at'])} ({_ago(now - float(look['at']))} ago): {look.get('said') or ''}"


def _ago(seconds: float) -> str:
    seconds = max(0, int(seconds))
    if seconds < 90:
        return f"{seconds} s"
    minutes = seconds // 60
    if minutes < 90:
        return f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if minutes else f"{hours} h"


def _dear_said(who) -> str:
    """A warning when a beat cost at least twice its usual in the last day, or ""."""
    from . import heartbeat_jobs

    try:
        dear = heartbeat_jobs.dear_beat(str(who.user_id), str(who.org_id))
    except Exception:  # noqa: BLE001 - no warning
        log.exception("the heartbeat's dear beats could not be read")
        return ""
    if not dear:
        return ""
    return (f"Beat {dear['beat']} cost {_dollars(dear['cost'])}, at least twice what a beat "
            f"usually costs ({_dollars(dear['usual'])}).")


def _dear_href(who) -> str:
    """The dear beat's own place on the Beats page, or ""."""
    from . import heartbeat_jobs

    try:
        dear = heartbeat_jobs.dear_beat(str(who.user_id), str(who.org_id))
    except Exception:  # noqa: BLE001 - no link
        return ""
    return beat_address(dear["beat"]) if dear else ""


def _agent_said(who) -> str:
    """Which agent and model a beat's job runs on, as the Models page has it."""
    from . import heartbeat_jobs
    from .config import model_name

    try:
        agent, model = heartbeat_jobs.engine(who)
    except Exception:  # noqa: BLE001 - said plainly
        return "Claude Code"
    name = "Codex" if agent == "codex" else "Claude Code"
    return f"{name} on {model_name(model)}" if model else name


def _cards(who, row, works: list) -> list:
    """Each quest as the Heartbeat page's list of what it carries draws it: its card from the
    Quests page (`quests.card`), with what it last cost and what waits on the owner."""
    heart = (int(row.interval_minutes or 30), row.state == "paused")
    out = []
    for w in works:
        try:
            out.append(quests.card(who, w, heart=heart))
        except Exception:  # a quest that cannot be read is still listed, by its summary
            log.exception("heartbeat: quest %s could not be read for its card", w.id)
            out.append(quests.summary(w))
    return out


def _when(ts: float | None, now: float) -> str:
    if not ts:
        return ""
    moment = clock.moment(ts)
    today = clock.moment(now)
    if moment.date() == today.date():
        return moment.strftime("%H:%M")
    if moment.date() == (today - timedelta(days=1)).date():
        return "Yesterday " + moment.strftime("%H:%M")
    return moment.strftime("%d %b %H:%M")
