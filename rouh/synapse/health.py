"""Memory's health: no silent maintenance failure (Petar, 20 December 2026, task 85).

Petar: "If a night is missed, Rouh should say so the next morning, not a month later." Until this day
the nightly self-test of Synapse had counted 96 of its 103 questions as failed for five nights in a
row (16 to 20 December 2026) and still ended each night as a measured baseline, and four re-reading
jobs had sat in the queue since 3 November with nothing saying so. So this checks, from what each part
left behind and never from whether it is scheduled:

- **Dreaming** (01:00): the newest scheduled night on Synapse Master finished, and did not fail or hang
  (`dream_record`, read after Clockwork's own row in `job_watch`).
- **The nightly measurement** (02:00): it measured, and measured enough: a pass in which more than a tenth
  of the questions failed is a failed night (`lab/nightly._measure` writes it so), and a measurement older
  than a day and a half means the nights stopped (`bench`). A night held off to leave the owner's plan to them
  is said as that, and is a failure only once nothing was measured for `HELD_DAYS`.
- **Benchmark drift**: recall or answers fell more than `DRIFT` from the median of the week before.
- **Ingestion lag**: each enabled Gmail inbox, calendar, the meeting library and the workspace's tasks
  read in the last few hours, with no growing run of errors.
- **Failed items**: more than `FAILED_JUMP` items failed since the day before.
- **The queue**: live work waiting longer than `LIVE_WAIT_H`, jobs stuck past their last try, and work
  that gave up in the last day.
- **Deletions**: one that cannot finish is said as that, by how many items, not by how many times it was
  tried, with what it was and when it was deleted; one still unfinished a day on is said too (`deletions`).
- **The model cost**: a day over twice the usual one, or reading past the limit its owner set on their paid key,
  with what it was spent on (`cost`).

Each is an entry of the same shape as `job_watch`'s, keyed `memory.*`, so the half-hourly check keeps it,
server_health says it, Clockwork's card shows it, the morning alarm on the phone says it once (and the
same failure again only a week on), and the morning brief's Report says it (`morning_brief._memory`).

**The gate** (`gate`): 60 days in a row with no silent failure. A day counts when it was checked and
every failure found that day was said, on the phone or in the brief. A day nobody checked (Rouh was
down) is not counted as clean, and starts the count again. The first day checked is kept as the day the
clock started (`days.json`'s `since`).
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import statistics
import time
from typing import Any

log = logging.getLogger("rouh.synapse.health")

#: Ingestion: how long each source may go without a good read.
MAIL_HOURS = 3
CALENDAR_HOURS = 6
MEETINGS_HOURS = 3
#: A task changed longer ago than this and still missing from Master is a lag.
TASK_HOURS = 2
#: Sync errors in a row that count as a failure even while reads still succeed between them.
ERRORS_IN_A_ROW = 5
#: More newly failed items than this in a day is a failure.
FAILED_JUMP = 10
#: Live work may wait this long before it is a failure.
LIVE_WAIT_H = 2
#: Jobs that gave up in the last day beyond this many are a failure.
GAVE_UP_DAY = 20
#: The scheduled job that takes the measurement: a night that failed is its failure, said here too.
NIGHT = "synapse_nightly"
#: A drop of recall or answers of more than this, from the median of the week before, is drift.
DRIFT = 0.03
#: A measurement older than this means the nightly measurement stopped.
MEASURE_HOURS = 36
#: Nights may be held off to leave the owner's plan to them (`lab/night._hold`) for this long with nothing measured:
#: a plan's longest window is a week, so longer means something is wrong.
HELD_DAYS = 8
#: The share of a pass's questions that may fail before the pass is not a measurement.
ERRORS_SHARE = 0.10
#: A scheduled dream still running after this long has hung.
DREAM_HOURS = 6
#: The gate: days in a row with no silent failure.
GATE_DAYS = 60


def _entry(job: str, title: str, ok: bool | None, why: str = "", *, last_at: float | None = None,
           said: str = "") -> dict:
    from rouh import job_watch

    return job_watch._entry(job, title, ok, why, last_at=last_at, said=said)


def _ts(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return value.timestamp()


def _ago(seconds: float) -> str:
    h = seconds / 3600
    if h < 1:
        return f"{int(seconds // 60)} minutes"
    if h < 48:
        return f"{h:.0f} hours"
    return f"{h / 24:.0f} days"


def _master(who) -> dict | None:
    from . import db, master

    if not db.ready():
        return None
    return master.of(str(who.org_id), str(who.user_id))


# --- dreaming -------------------------------------------------------------------------------------------

def dream_record(who, entry: dict, now: float | None = None) -> dict:
    """The newest scheduled night on Master, after Clockwork's row said it started: did it finish."""
    from . import db

    now = now or time.time()
    ds = _master(who)
    if ds is None:
        return entry
    row = db.row("SELECT number, status, started_at, finished_at, stopped_why, summary FROM synapse.dream "
                 "WHERE dataset_id = %s AND by = 'schedule' ORDER BY started_at DESC LIMIT 1", (ds["id"],))
    if not row:
        return entry
    started = _ts(row["started_at"]) or 0
    status = str(row["status"] or "")
    if status == "failed":
        return {**entry, "ok": False, "why": f"night {row['number']} failed: {row['stopped_why'] or 'no reason written'}"}
    if status in ("running", "queued") and now - started > DREAM_HOURS * 3600:
        return {**entry, "ok": False, "why": f"night {row['number']} has been {status} for {_ago(now - started)}: it hung"}
    if status == "done" and entry.get("ok") is not False:
        return {**entry, "why": "", "said": (f"night {row['number']} done" + (f": {row['summary']}" if row["summary"] else ""))[:400]}
    return entry


# --- the nightly measurement and drift ---------------------------------------------------------------------

def measured_badly(before: dict) -> str:
    """Why a pass is not a measurement, or "": too many of its questions failed, or nothing was measured."""
    qs = int(before.get("questions") or 0)
    errs = int(before.get("errors") or 0)
    if qs and errs > ERRORS_SHARE * qs:
        why = before.get("_errors") or []
        return (f"{errs} of {qs} questions failed"
                + (": " + "; ".join(f"{n} x {w}" for w, n in why[:3]) if why else ""))
    if qs and before.get("recall") is None:
        return f"no recall was measured on {qs} questions"
    return ""


def bench(who, now: float | None = None) -> list[dict]:
    """The newest measurement: there is one from the last day and a half, it measured, and it did not drift."""
    from . import db
    from .lab import night

    now = now or time.time()
    org, user = str(who.org_id), str(who.user_id)
    if not db.value("SELECT to_regclass('synapse.attempt') IS NOT NULL"):
        return []
    rows = db.rows("SELECT number, outcome, started_at, before, conclusion FROM synapse.attempt WHERE org_id = %s AND "
                   "user_id = %s AND source <> 'backfilled' ORDER BY number DESC LIMIT 30", (org, user))
    if not rows:
        return []
    out = []
    title = "Memory's nightly measurement"
    newest = rows[0]
    at = _ts(newest["started_at"]) or 0

    def worded(r: dict) -> str:
        return night.by_words({**r, "org_id": org, "user_id": user})

    def unfit(r: dict) -> str:
        return measured_badly(r.get("before") or {}) or worded(r)

    bad = measured_badly(newest.get("before") or {}) if newest["outcome"] != "running" else ""
    by_words = "" if bad or newest["outcome"] not in ("baseline", "kept", "discarded") else worded(newest)
    bad = bad or by_words
    if newest["outcome"] == "failed":
        out.append(_entry("memory.measure", title, False,
                          f"attempt {newest['number']} failed: {newest['conclusion'] or 'no reason written'}", last_at=at))
        out[-1]["part_of"] = NIGHT
    elif bad:
        out.append(_entry("memory.measure", title, False, f"attempt {newest['number']} did not measure: {bad}", last_at=at))
        if by_words:
            out[-1]["part_of"] = "memory.drift"
    elif newest["outcome"] == "held" and not newest.get("before") and now - at <= MEASURE_HOURS * 3600:
        done = [_ts(r["started_at"]) or 0 for r in rows if r["outcome"] not in ("failed", "running")
                and (r.get("before") or {}).get("recall") is not None and not unfit(r)]
        ago = _ago(now - max(done)) if done else ""
        long = not done or now - max(done) > HELD_DAYS * 86400
        why = f"attempt {newest['number']}: {newest['conclusion']}"
        out.append(_entry("memory.measure", title, not long,
                          (f"nothing was measured for {ago}; {why}" if ago else f"nothing was ever measured; {why}")
                          if long else f"{why} Last measured {ago} ago.", last_at=at))
    elif now - at > MEASURE_HOURS * 3600:
        out.append(_entry("memory.measure", title, False,
                          f"nothing was measured for {_ago(now - at)}: the last was attempt {newest['number']}", last_at=at))
        out[-1]["part_of"] = NIGHT
    else:
        b = newest.get("before") or {}
        out.append(_entry("memory.measure", title, True, last_at=at,
                          said=f"attempt {newest['number']}: recall {_pct(b.get('recall'))}, answers {_pct(b.get('answer'))}"
                               + (f"; its questions were asked with {b['_stand_in']}, on this machine, because "
                                  f"{b.get('_stand_in_why') or 'the usual one refused'}" if b.get("_stand_in") else "")))
    # Drift: the newest good measure against the median of the week of good ones before it.
    good = [r for r in rows if r["outcome"] in ("baseline", "kept", "discarded") and not unfit(r)]
    # Like with like: a night answered on the plan (task 85, item 3) is compared only with such nights, and one whose
    # questions another model stood in for (`vectors.stand_in`) with nights it stood in for too. Until there are three of
    # those, its recall is held to the nights before all the same: which of the two asks moved recall by 0.7 points on
    # these questions, and answers by 2.8 (20 December 2026), so recall can still be told from a fall and answers not.
    def how(r: dict) -> tuple:
        return tuple((r.get("before") or {}).get(k) or "" for k in ("_answered_on", "_stand_in"))

    told = (("wholly_right", "questions wholly right"), ("recall", "recall"), ("answer", "answers"))
    if good:
        good = [r for r in good if how(r)[0] == how(good[0])[0]]
        same = [r for r in good if how(r) == how(good[0])]
        if len(same) >= 3 or not how(good[0])[1]:
            good = same
        else:
            told = told[1:2]
    drift, judged = [], False
    for key, name in told:
        series = [(r["number"], float((r.get("before") or {})[key])) for r in good
                  if (r.get("before") or {}).get(key) is not None]
        if len(series) < 3:
            continue
        judged = True
        latest, past = series[0], [v for _, v in series[1:8]]
        mid = statistics.median(past)
        if mid - latest[1] > DRIFT:
            drift.append(f"{name} fell to {_pct(latest[1])} (attempt {latest[0]}) from a median of {_pct(mid)} the week before")
    if by_words:
        # Nothing says recall held, so this is no pass either: it stays failed until a night has measured.
        out.append(_entry("memory.drift", "Memory's benchmark drift", False,
                          f"not known: attempt {newest['number']} did not measure, {by_words}", last_at=at))
    elif drift:
        out.append(_entry("memory.drift", "Memory's benchmark drift", False, "; ".join(drift)))
    elif good:
        out.append(_entry("memory.drift", "Memory's benchmark drift", True, said="within 3 points of the week before" if judged
                          else "nothing to compare with yet: fewer than three nights were measured the way the newest was"))
    return out


def _pct(v) -> str:
    return "n/a" if v is None else f"{100 * float(v):.1f}%"


# --- ingestion -------------------------------------------------------------------------------------------

def ingestion(ds: dict, now: float | None = None) -> list[dict]:
    from . import db

    now = now or time.time()
    out = []
    for r in db.rows("SELECT inbox, last_history_ok_at, history_failures, history_error, added_at FROM synapse.mail_sync "
                     "WHERE dataset_id = %s AND enabled", (ds["id"],)):
        ok_at = _ts(r["last_history_ok_at"]) or _ts(r["added_at"]) or now
        lag = now - ok_at
        title = f"Memory reading mail ({r['inbox']})"
        if lag > MAIL_HOURS * 3600:
            out.append(_entry(f"memory.mail.{r['inbox']}", title, False,
                              f"no mail read for {_ago(lag)}" + (f": {r['history_error']}" if r["history_error"] else ""),
                              last_at=ok_at))
        elif int(r["history_failures"] or 0) >= ERRORS_IN_A_ROW:
            out.append(_entry(f"memory.mail.{r['inbox']}", title, False,
                              f"{r['history_failures']} reads in a row failed: {r['history_error']}", last_at=ok_at))
        else:
            out.append(_entry(f"memory.mail.{r['inbox']}", title, True, last_at=ok_at, said=f"read {_ago(lag)} ago"))
    cals = db.rows("SELECT calendar_id, name, last_ok_at, failures, error, added_at FROM synapse.calendar_sync "
                   "WHERE dataset_id = %s AND enabled AND on_list", (ds["id"],))
    if cals:
        late = []
        for r in cals:
            ok_at = _ts(r["last_ok_at"]) or _ts(r["added_at"]) or now
            if now - ok_at > CALENDAR_HOURS * 3600 or int(r["failures"] or 0) >= ERRORS_IN_A_ROW:
                late.append(f"{r['name'] or r['calendar_id']} not read for {_ago(now - ok_at)}"
                            + (f" ({r['error'][:120]})" if r["error"] else ""))
        oldest = min((_ts(r["last_ok_at"]) or now) for r in cals)
        out.append(_entry("memory.calendar", "Memory reading calendars", not late, "; ".join(late),
                          last_at=oldest, said=f"{len(cals)} calendars"))
    m = db.row("SELECT enabled, last_poll_ok_at, backfill_state, failures, error, added_at FROM synapse.meeting_sync WHERE dataset_id = %s",
               (ds["id"],))
    from .sources import meetings

    # Only where a meeting library is set up, or was read before: most Rouhs have none, and nothing is late there.
    if m and m["enabled"] and meetings.in_use(m):
        ok_at = _ts(m["last_poll_ok_at"]) or _ts(m["added_at"]) or now
        lag = now - ok_at
        bad = lag > MEETINGS_HOURS * 3600 or int(m["failures"] or 0) >= ERRORS_IN_A_ROW
        out.append(_entry("memory.meetings", "Memory reading meetings", not bad,
                          (f"the meeting library not read for {_ago(lag)}" + (f": {m['error']}" if m["error"] else "")) if bad else "",
                          last_at=ok_at, said="" if bad else f"read {_ago(lag)} ago"))
    if db.value("SELECT to_regclass('public.task') IS NOT NULL"):
        missing = db.value(
            "SELECT count(*) FROM task t WHERE t.updated_at < extract(epoch FROM now()) - %s * 3600 AND NOT EXISTS ("
            "SELECT 1 FROM synapse.item i WHERE i.dataset_id = %s AND i.source = 'rouh-task' "
            "AND i.source_key = 'task:' || t.id::text)", (TASK_HOURS, ds["id"])) or 0
        out.append(_entry("memory.tasks", "Memory reading tasks", not missing,
                          f"{missing} tasks are not in memory {TASK_HOURS} hours after they changed" if missing else "",
                          said="" if missing else "every task is in memory"))
    return out


# --- failed items and the queue -------------------------------------------------------------------------------

def items_and_queue(ds: dict, last_failed: int | None) -> list[dict]:
    from . import db, worker

    out = []
    failed = int(db.value("SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND status = 'failed' AND "
                          "deleted_at IS NULL", (ds["id"],)) or 0)
    grew = failed - last_failed if last_failed is not None else 0
    out.append(_entry("memory.failed", "Memory reading new items", grew <= FAILED_JUMP,
                      f"{grew} more items failed to be read since the day before ({failed} in all)" if grew > FAILED_JUMP else "",
                      said=f"{failed} failed in all"))
    from . import reread

    again = reread.status(ds)
    if again.get("left") or again.get("given_up"):
        said = {"reading": "being read again", "stopped": "reading them again is stopped", "waiting": "waiting for a "
                "signed-in plan or a key", "off": "memory's reading is switched off", "ask": f"reading them again costs about ${again['cost']:.2f} on the paid key "
                "and waits for its owner to start it on the Memory page"}.get(again["state"], "none left to read again")
        out.append(_entry("memory.reread", "Old items saved without facts", True,
                          said=f"{again['left']} left, {again['done']} read again: {said}"
                               + (f"; {again['given_up']} could not be read" if again.get("given_up") else "")))
    q = db.row(
        "SELECT count(*) FILTER (WHERE done_at IS NULL AND tries < %s) AS waiting, "
        "count(*) FILTER (WHERE done_at IS NULL AND tries < %s AND lane = 'live') AS live, "
        "min(not_before) FILTER (WHERE done_at IS NULL AND tries < %s AND lane = 'live' AND locked_by IS NULL) AS live_oldest, "
        # One on its last try now is running, not stuck.
        "count(*) FILTER (WHERE done_at IS NULL AND tries >= %s AND (locked_by IS NULL OR locked_at < now() - "
        "interval '20 minutes')) AS stuck, "
        "min(made_at) FILTER (WHERE done_at IS NULL AND tries >= %s AND (locked_by IS NULL OR locked_at < now() - "
        "interval '20 minutes')) AS stuck_oldest, "
        # A deletion's jobs are said by `deletions`, as the deletions they are.
        "count(*) FILTER (WHERE done_at > now() - interval '1 day' AND error <> '' AND kind <> 'finish_delete') AS gave_up "
        "FROM synapse.job WHERE dataset_id = %s",
        (worker.MAX_TRIES,) * 5 + (ds["id"],)) or {}
    why = []
    oldest = _ts(q.get("live_oldest"))
    if oldest and time.time() - oldest > LIVE_WAIT_H * 3600:
        why.append(f"live work has waited {_ago(time.time() - oldest)}")
    if q.get("stuck"):
        n = int(q["stuck"])
        why.append(("1 job is stuck after its last try" if n == 1 else f"{n} jobs are stuck after their last try")
                   + (f", the oldest since {q['stuck_oldest']:%d %b}" if q.get("stuck_oldest") else ""))
    if int(q.get("gave_up") or 0) > GAVE_UP_DAY:
        why.append(f"{q['gave_up']} jobs gave up in the last day")
    out.append(_entry("memory.queue", "Memory's work queue", not why, "; ".join(why),
                      said=f"{q.get('waiting') or 0} waiting ({q.get('live') or 0} live)"))
    out.append(deletions(ds))
    return out


#: What a deleted item is called to the person who deleted it, by its kind.
DELETED_AS = {"mail": "email", "event": "event", "person": "contact", "meeting": "meeting", "task": "task",
              "file": "file", "note": "note", "rule": "rule", "chat_turn": "chat message"}


def deletions(ds: dict) -> dict:
    """Whether every deletion finished. Every one unfinished in this dataset or another of the same person's is
    given a job to finish it (`finish_soon`), so an update that mends the erasing finishes the old ones with
    nobody doing anything. One that cannot finish is said by what it was and when it was deleted, never by its
    title, which is among the words to go."""
    from . import db, ingest

    others = [str(r["id"]) for r in db.rows("SELECT id FROM synapse.dataset WHERE org_id = %s AND user_id = %s AND "
                                            "NOT frozen AND id <> %s", (ds["org_id"], ds["user_id"], ds["id"]))]
    cannot: dict[str, str] = {}
    late = 0
    for ds_id in [str(ds["id"]), *others]:
        got = ingest.finish_soon(ds_id)
        cannot.update(got["cannot"])
        if got["left"]:
            late += len(set(ingest.unfinished_deletes(ds_id, 86400)) - set(got["cannot"]))
    why = []
    if cannot:
        n = len(cannot)
        rows = db.rows("SELECT source, kind, deleted_at FROM synapse.item WHERE id = ANY(%s::uuid[]) ORDER BY deleted_at",
                       (list(cannot),))
        names = {"file" if r["source"] == "rouh-file" else DELETED_AS.get(r["kind"], "item") for r in rows}
        name = names.pop() if len(names) == 1 else "item"
        first, last = (_day(f"{r['deleted_at']:%Y-%m-%d}") for r in (rows[0], rows[-1]))
        when = f"on {first}" if first == last else f"between {first} and {last}"
        why.append((f"1 deletion can't finish, of {'an' if name[0] in 'aei' else 'a'} {name} deleted {when}. It is" if n == 1
                    else f"{n} deletions can't finish, of {name}s deleted {when}. They are")
                   + " out of every search, but some of the words are still in this Rouh's own saved records. Rouh tries "
                     "again by itself every week, and after an update to how it erases")
    if late:
        why.append(f"{late} deletion{'s' if late != 1 else ''} asked for over a day ago still being finished")
    # Which errors stopped them, for whoever mends it: never their text, which can quote a record.
    said = f"stopped by {', '.join(sorted(set(cannot.values())))}" if cannot else "" if late else "every deletion finished"
    return _entry("memory.deletions", "Memory erasing what you deleted", not why, "; ".join(why), said=said)


def failed_count(ds: dict) -> int:
    from . import db

    return int(db.value("SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND status = 'failed' AND "
                        "deleted_at IS NULL", (ds["id"],)) or 0)


#: Memory's metered cost a day the gate asks for (task 85, item 4).
COST_GATE_USD = 0.50


def _dollars_by(field: str, since: float) -> list[tuple[str, float, int]]:
    """What memory's metered calls cost since then by one column of the cost log, the dearest first: its value, the
    dollars and the calls."""
    from . import db

    return [(str(r["k"] or ""), float(r["usd"] or 0), int(r["n"])) for r in db.rows(
        f"SELECT {field} AS k, sum(cost_usd) AS usd, count(*) AS n FROM llm_requests WHERE purpose LIKE 'synapse%%' "
        "AND started_at > %s AND cost_usd > 0 GROUP BY 1 ORDER BY 2 DESC LIMIT 4", (since,))]


def went_on(now: float) -> str:
    """Where the last day's metered dollars went: the dearest jobs, what fed them, and the one item asked about most,
    by its kind and never its name. A jump that says only its total cannot be told from a loop by whoever repairs it."""
    from . import db, feeds

    since = now - 86400
    uses = ", ".join(f"{k.removeprefix('synapse_').replace('_', ' ')} ${usd:.2f} in {n}"
                     for k, usd, n in _dollars_by("purpose", since))
    if not uses:
        return ""
    fed = ", ".join(f"{feeds.named(k).lower()} ${usd:.2f}" for k, usd, _ in _dollars_by("source", since))
    top = db.row("SELECT source, count(*) AS n, sum(cost_usd) AS usd FROM llm_requests WHERE purpose LIKE 'synapse%%' "
                 "AND started_at > %s AND cost_usd > 0 AND source_key <> '' GROUP BY source, source_key "
                 "ORDER BY 3 DESC LIMIT 1", (since,))
    one = (f"; the dearest single item, one of {feeds.named(top['source']).lower()}, took ${float(top['usd']):.2f} in "
           f"{top['n']} calls") if top else ""
    return f"most on {uses}; fed by {fed}{one}"


def _on_chosen_key(org_id, now: float) -> dict | None:
    """Memory's everyday reading on the paid key its owner chose for it (`reads_road`), or None when it reads on a
    plan: the limit in dollars a day, the last 24 hours, what each of the owner's own days cost since the choice or
    the limit last changed (oldest first, today so far last), and those of them that are whole.
    Old items read again are left out: their owner started those, and they are judged with the rest."""
    from rouh import clock

    from . import db, reads_road, reread

    if not reads_road.on_key(org_id):
        return None
    kept = reads_road.state(org_id)
    since = max(float(kept.get("since") or 0), float(kept.get("at") or 0), now - 8 * 86400)
    zone = clock.zone()
    mine = ("FROM llm_requests WHERE org_id = %s AND purpose = ANY(%s) AND source IS DISTINCT FROM %s "
            "AND started_at > %s AND started_at <= %s")
    whose = (reads_road._org(org_id), reads_road._purposes(), reread.SOURCE)
    days = [(str(r["day"]), float(r["usd"] or 0)) for r in db.rows(
        "SELECT (to_timestamp(started_at) AT TIME ZONE %s)::date AS day, sum(cost_usd) AS usd " + mine
        + " GROUP BY 1 ORDER BY 1", (str(zone), *whose, since, now))]
    first, today = (str(dt.datetime.fromtimestamp(t, zone).date()) for t in (since, now))
    return {"limit": reads_road.limit(org_id), "days": days, "whole": [d for d in days if first < d[0] < today],
            "usd": float(db.value("SELECT coalesce(sum(cost_usd), 0) " + mine, (*whose, now - 86400, now)) or 0),
            "recent": str(dt.datetime.fromtimestamp(now - 86400, zone).date())}


#: How far a day's reading may pass its owner's limit before the limit did not hold: the questions already on their
#: way when it is reached, and what it cost is read again only every half minute (`reads_road.today`).
OVER_LIMIT, OVER_LIMIT_USD = 0.10, 0.50


def _usual(key: dict, day: str) -> float | None:
    """The usual whole day of reading on the key, leaving out the one judged; None until there are three to say it."""
    others = [usd for d, usd in key["whole"] if d != day]
    return statistics.median(others) if len(others) >= 3 else None


def _over(usd: float, usual: float | None) -> bool:
    return usual is not None and usd > max(1.0, 2 * usual)


def cost(now: float | None = None, org_id=None) -> dict:
    """Memory's model calls in the last 24 hours: metered dollars, calls on the owner's Claude plan, and local. A
    failure only when the day cost more than twice the median day of the week before and over $1 (a jump: paid
    calls came back, or something looped); the level itself is said, against the gate.

    Where the owner chose their paid key for memory's reading, with a limit a day, that reading is judged by what they
    chose, by their own days: a failure when one passed the limit, which `reads_road.waits` should have held, or cost
    over twice the usual day since the choice. The days before the choice, when it ran on a plan or on another model, say nothing
    of it: on 31 December 2026, $6.81 of ordinary reading inside the limit was called a jump over them. Everything else
    memory pays for is still held to its own week before."""
    from . import db

    now = now or time.time()
    key = _on_chosen_key(org_id, now)
    r = db.row("SELECT coalesce(sum(cost_usd), 0) AS usd, count(*) FILTER (WHERE endpoint IN ('claude_code', 'codex')) AS plan, "
               "count(*) FILTER (WHERE provider = 'local') AS local, count(*) AS calls FROM llm_requests "
               "WHERE purpose LIKE 'synapse%%' AND started_at > %s", (now - 86400,)) or {}
    # The week before, by day: all of it, or all but the reading its owner put on their key.
    but, but_args = "", ()
    if key:
        from . import reads_road, reread

        but = " AND NOT (org_id = %s AND purpose = ANY(%s) AND source IS DISTINCT FROM %s)"
        but_args = (reads_road._org(org_id), reads_road._purposes(), reread.SOURCE)
    days = [float(d["usd"] or 0) for d in db.rows(
        "SELECT floor((%s - started_at) / 86400) AS d, sum(cost_usd) AS usd FROM llm_requests WHERE purpose LIKE "
        "'synapse%%' AND started_at > %s AND started_at <= %s" + but + " GROUP BY 1",
        (now, now - 8 * 86400, now - 86400, *but_args))]
    usd = float(r.get("usd") or 0)
    judged = max(0.0, usd - key["usd"]) if key else usd
    week = statistics.median(days) if days else None
    before = f"; the week before, ${week:.2f} a day" if week is not None else ""
    calls = (f"{r.get('plan') or 0} calls on the Claude or ChatGPT plan, {r.get('local') or 0} on this machine, "
             f"{r.get('calls') or 0} in all")
    why = []
    if key:
        by_day = ", ".join(f"{_day(d)} ${v:.2f}" for d, v in key["days"][-3:])
        said = (f"${usd:.2f} metered in a day: ${key['usd']:.2f} for its reading, on the paid key its owner chose, at most "
                f"${key['limit']:.2f} a day" + (f" ({by_day})" if by_day else "") + f", and ${judged:.2f} for the rest{before}; {calls}")
        most = max(key["limit"] * (1 + OVER_LIMIT), key["limit"] + OVER_LIMIT_USD)
        why += [f"its reading cost ${v:.2f} on {_day(d)}, past its owner's limit of ${key['limit']:.2f} a day"
                for d, v in key["days"] if d >= key["recent"] and v > most]
        why += [f"its reading cost ${v:.2f} on {_day(d)}, over twice the usual ${_usual(key, d):.2f} a day since its owner "
                "chose the paid key" for d, v in key["days"] if d >= key["recent"] and _over(v, _usual(key, d))]
        if _over(judged, week):
            why.append(f"${judged:.2f} metered in the last day beside its reading, over twice the week's ${week:.2f} a day")
    else:
        said = f"${usd:.2f} metered in a day (gate ${COST_GATE_USD:.2f}{before}); {calls}"
        if _over(usd, week):
            why.append(f"${usd:.2f} metered in the last day, over twice the week's ${week:.2f} a day")
    if why:
        went = went_on(now)
        why += [went] if went else []
    # A day inside what the owner chose is a pass, so a repair of this can close; the gate is for a memory on a plan.
    return _entry("memory.cost", "Memory's model cost", False if why else (True if key or usd <= COST_GATE_USD else None),
                  "; ".join(why), said=said)


# --- every check together ----------------------------------------------------------------------------------

def checks(who, now: float | None = None) -> list[dict]:
    """Every memory check but dreaming's and the measurement's Clockwork rows (`job_watch` reads those)."""
    from rouh import memory_lab

    now = now or time.time()
    ds = _master(who)
    if ds is None:
        return []
    out: list[dict] = []
    for name, part in (("ingestion", lambda: ingestion(ds, now)),
                       ("queue", lambda: items_and_queue(ds, failed_a_day_ago(now))),
                       ("measurement", lambda: bench(who, now) if memory_lab.nights(str(who.org_id)) else []),
                       ("cost", lambda: [cost(now, ds["org_id"])])):
        try:
            out += part()
        except Exception as exc:  # noqa: BLE001 - a check that cannot be read is said, not hidden
            log.exception("memory's %s could not be checked", name)
            out.append(_entry(f"memory.{name}", f"Memory's {name}", False,
                              f"it could not be checked: {type(exc).__name__}: {exc}"))
    return out


# --- the ledger of days, and the 60-day gate --------------------------------------------------------------------

def _path() -> str:
    from rouh.config import config

    return os.path.join(config.data_dir, "memory-health-days.json")


def ledger() -> dict:
    try:
        with open(_path(), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(doc: dict) -> None:
    path = _path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    os.replace(tmp, path)


def failed_a_day_ago(now: float) -> int | None:
    """Master's failed items as counted about a day ago (the newest count at least 20 hours old)."""
    marks = [m for m in ledger().get("failed_marks") or [] if now - float(m[0]) >= 20 * 3600]
    return int(marks[-1][1]) if marks else None


def is_memory(job: str) -> bool:
    return job.startswith("memory.") or job in ("synapse_dream", "synapse_nightly")


def note(result: dict, day: dt.date, *, said_jobs: list[str], now: float | None = None) -> dict:
    """Write the day's line (the owner's day): checked once more, what failed, and what was said. What is said
    this morning counts for yesterday too: a night that failed is said the next morning, which is the rule."""
    now = now or time.time()
    doc = ledger()
    key = day.isoformat()
    doc.setdefault("since", key)
    days = doc.setdefault("days", {})
    one = days.setdefault(key, {"checks": 0, "failing": [], "said": []})
    one["checks"] = int(one.get("checks") or 0) + 1
    failing = {j["job"] for j in result.get("jobs") or [] if j.get("ok") is False and is_memory(j["job"])}
    one["failing"] = sorted(set(one.get("failing") or []) | failing)
    said = {j for j in said_jobs if is_memory(j)}
    for k in (key, (day - dt.timedelta(days=1)).isoformat()):
        if k in days:
            days[k]["said"] = sorted(set(days[k].get("said") or []) | (said & set(days[k].get("failing") or [])))
    n = next((j for j in result.get("jobs") or [] if j.get("job") == "memory.failed"), None)
    if n is not None:
        try:
            count = int(str(n.get("said") or "").split()[0])
            marks = [m for m in doc.get("failed_marks") or [] if now - float(m[0]) < 3 * 86400]
            if not marks or now - float(marks[-1][0]) >= 3600:
                marks.append([now, count])
            doc["failed_marks"] = marks
        except (ValueError, IndexError):
            pass
    for old in sorted(days)[:-120]:
        days.pop(old, None)
    _save(doc)
    return doc


def unsaid(day: dt.date, failing_now: set[str]) -> list[str]:
    """Memory's failures of today and yesterday not said yet and not failing any more: a night that failed and
    came right by itself is still said the next morning."""
    days = ledger().get("days") or {}
    out = set()
    for k in (day.isoformat(), (day - dt.timedelta(days=1)).isoformat()):
        one = days.get(k) or {}
        out |= set(one.get("failing") or []) - set(one.get("said") or [])
    return sorted(out - failing_now)


def gate(today: dt.date | None = None) -> dict:
    """The 60-day gate: the run of clean days ending yesterday, and when it started."""
    doc = ledger()
    since = doc.get("since") or ""
    days = doc.get("days") or {}
    today = today or dt.datetime.now(dt.timezone.utc).date()
    streak, d, silent = 0, today - dt.timedelta(days=1), []
    while since and d.isoformat() >= since:
        one = days.get(d.isoformat())
        if not one or not one.get("checks"):
            silent.append(f"{d.isoformat()}: nobody checked")
            break
        unsaid = sorted(set(one.get("failing") or []) - set(one.get("said") or []))
        if unsaid:
            silent.append(f"{d.isoformat()}: not said: {', '.join(unsaid)}")
            break
        streak += 1
        d -= dt.timedelta(days=1)
    passed = streak >= GATE_DAYS
    first_pass = (dt.date.fromisoformat(since) + dt.timedelta(days=GATE_DAYS)).isoformat() if since else ""
    human = (f"Rouh is counting the days in a row on which nothing in memory failed without Rouh telling you: "
             f"{streak} so far, of the {GATE_DAYS} it aims for"
             + (f" (counting since {_day(since)}, so the earliest is {_day(first_pass)})" if since and not passed else "")
             + (f". The count started again after {_day(silent[0][:10])}" if silent and streak == 0 and silent[0][:10] >= since else "")
             + ".")
    return {"since": since, "streak": streak, "days": GATE_DAYS, "passed": passed, "broke": silent[:1],
            "earliest_pass": first_pass, "human": human}


def _day(iso: str) -> str:
    try:
        d = dt.date.fromisoformat(iso[:10])
    except ValueError:
        return iso
    return f"{d.day} {d:%B %Y}"


#: The plain names of memory's two Clockwork jobs, for a person reading the brief.
PLAIN_TITLES = {"synapse_dream": "Memory's night pass (dreaming: comparing what changed with what came before)",
                "synapse_nightly": "Memory's nightly self-test"}


def memory_failures(result: dict) -> list[dict]:
    return [j for j in result.get("jobs") or [] if j.get("ok") is False and is_memory(str(j.get("job") or ""))]


def describe(result: dict | None = None) -> dict[str, Any]:
    from rouh import job_watch

    result = result or job_watch.kept()
    bad = memory_failures(result)
    return {"failing": bad, "gate": gate(),
            "human": ("Memory's night jobs and syncs all worked last time." if not bad else
                      f"{len(bad)} of memory's checks failed: " + "; ".join(f"{j['title']} ({j['why']})" for j in bad))}
