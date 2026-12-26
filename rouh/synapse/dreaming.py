"""Dreaming: a nightly pass that compares Synapse's items over time (Petar, 5 October 2026; D86 to D92).

Synapse keeps every item and works out what matters when a question is asked, so OpenClaw's dreaming, which
promotes memories from a short-term tier to a long-term one, has nothing to do here, and nothing rewrites the
memory every night either. What Synapse lacked was a pass that compares items written at different times:
old facts won over new ones (the oldest code given as the latest, a landing time read from a deleted event),
open asks never closed, import mistakes piled up (a receipt stored four times, facts X-rayed as rules,
sensitivity inconsistent inside a thread), and usage feedback had to be run by hand.

**A night** (`run`), on Synapse Master at 01:00 (Clockwork) on the backfill lane, or any dataset from the lab's Dream now:

1. **Gather** (code): the items made or changed since the last night, the oldest items no night has read yet
   (`dream_backfill_items`), and each one's neighbours: the same thread, the same person, the same task, the
   same topic, links one hop out, and the closest by words and meaning. Each item with its neighbours is a
   group; a group is never a subset of one already taken. Code also finds a thread whose items disagree on
   sensitivity, which needs no model.
2. **Judge** (the model, Dreaming's on the Models page, structured output): each group returns proposals only, each with
   its kind, the item and claim numbers, a one-sentence reason and quotes. Code checks every quote against
   the stored text, exactly as an X-ray's quotes are checked, and drops a proposal whose quotes fail, and
   one that breaks a rule of its kind (an older "new" item, a closed ask closed again).
3. **Learn**: the usage feedback (`learning.plan`, D57), each move a change of its own.
4. **Guard** (D89): a night that would change more than `dream_guard_share` of any area's claims or of its
   scope applies none of it and keeps every change waiting, and says so.
5. **Apply** (code): the only stage that writes. Replaced claims, closed asks, kept promises and link moves
   apply by themselves (`dream_auto_*`); merges, kind changes and sensitivity wait for Petar's Approve or
   Reject; contradictions are only shown. Before anything is applied, the previous state of every touched
   claim, link and item field is saved on the change (`before`), so one change or a whole night is undone
   exactly. Nothing edits or deletes an item's text: a replaced or closed claim is a `claim_note` beside it.

**A night survives a restart** (15 November 2026). Its gather is saved as its `plan` (the seeds and groups),
each judged group's seed is marked read and its finds kept as it goes, a thread beats on its job's lock and its
own row the whole night, and a night picked up again while marked running carries on from its plan (`run`),
the same night, unless a live process still holds it; only after `TRIES` starts is it called failed, with the
reason, and what it found is kept waiting. "Changed" is capped at `dream_changed_items` a night, newest first,
so a backlog drains over nights (`scope_of`, `_since`).

**The rules, in code (D88 to D92).** The model decides and code applies; the model never writes. Only Apply
writes. A night's spend stops at `dream_cap_usd`, cleanly. Dreaming never learns from its own output: the
judge reads items without any dream note, a quote must be in an item's own stored text, and nothing a night
asked counts as usage. A change is visible only to someone who can read every item it names (`readers`, the
intersection); a special item never meets an item its readers cannot all read in one judge call; deleting an
item removes every change and note that depends on it (`forget_item`).

**Retrieval** reads the notes (`notes_for`, `annotate`): a replaced claim is left to a marker when the claim
that replaced it is in the pack ("FACT (replaced 3 Oct by [n])"), and the newer item is brought into the pack
when the asker may read it; a closed ask is never under OPEN ASKS AND PROMISES; an item whose claims were
replaced ranks lower, and a duplicate kept as an alias gives way to its canonical item. Answers still cite
the items, never a note.

**Where it is written.** This module is how a night runs: queued, started, held, carried on after a restart or
given up, with the list of nights, the schedule and the tool, and the one place that knows which nights this
process holds (`_here`) and the orb's hook (`orb`). What a night reads is `dream_gathering.py`, its stages with
the judge `dream_stages.py`, the rules a proposal is held to `dream_rules.py`, the changes with their Undo
`dream_changes.py`, and what is read from them `dream_views.py`; every name of theirs that others use is here
too.
"""
from __future__ import annotations

import logging
import threading

from . import datasets, db, search
# Dreaming's own names, wherever they are written: everything outside asks `dreaming` for them.
from .dream_changes import (  # noqa: F401
    ALIKE_SHARE, ALIKE_SHARED, BACKLOG_APPLY, BY_BACKLOG, BY_DATES, BY_FILES, REPLACEABLE, _counts, _dedupe,
    _insert, _refresh_counts, _save, _settled_before, _visible, apply_change, change_row, clear_backlog, decide,
    decide_group, forget_item, guard_check, health, kinds_may_replace, note_from_reading, readers_of, ready,
    replaced_pairs, separate_dated_duplicates, separate_file_duplicates, touched, undo_change, undo_night,
)
from .dream_gathering import (  # noqa: F401
    CHANGED_AT, _eligible_ids, _linked_near, _near, _plan_groups, _since, groups_of, neighbours, scope_of,
)
from .dream_rules import (  # noqa: F401
    AUTO_SETTING, DATED_KINDS, ELIGIBLE, INSTRUCTIONS, ITEM_COLS, KINDS, KIND_WORDS, LEVEL, MODEL_KINDS,
    NEW_KINDS, NOT_DREAMED, SCHEMA, STATES, _checked, _day, _group_text, _items, _now, _ts, _when, apart,
    apart_in_time, auto, check, claims_of, contents_apart, duplicate_pairs, exact_duplicate, file_hash,
    fingerprint, keep_apart, not_a_replacement, render, sensitivity_groups,
)
from .dream_stages import (  # noqa: F401
    BATCH_WAIT, PRUNE_MOST, SAVE_EVERY, Night, _finish, _judge_batch, _judge_in_thread, _key, _progress, _Shared,
    _written, batch_why, batched, judge, prune_versions,
)
from .dream_views import (  # noqa: F401
    _change_line, _n, _night_brief, _plural, _took, annotate, change_view, diary, for_item, night, notes_for,
    summary_text, waiting,
)
from .trace import Trace

log = logging.getLogger("rouh.synapse.dreaming")

#: A night that has said nothing this long (no beat) and that nothing carried on is called failed.
STALE_HOURS = 6
#: The benchmark's frozen copy of Master (`snapshot.py`) is never dreamed over: nothing may change it.
FROZEN = ("This dataset is the benchmark's frozen copy of Synapse Master: nothing changes it, so it is never "
          "dreamed over.")
#: Draws a night on the orb (`runtime.OwnWork.note`), set by Rouh at start-up; None in a script.
orb = None


# --- settings and rows -------------------------------------------------------------------------

def running(ds_id: str) -> dict | None:
    """The night of this dataset still running or queued, or None.

    A night marked running whose beat has stopped and that no job will pick up again (it was started by the
    command or a job that ran out of tries, and Rouh stopped under it) is handed to the worker, which carries
    it on (`run`). One that has said nothing for `STALE_HOURS` all the same is called failed, saying so."""
    from . import ingest, worker

    for n in db.rows("SELECT d.id FROM synapse.dream d WHERE d.dataset_id = %s AND d.status = 'running' AND "
                     "coalesce((d.progress->>'beat')::timestamptz, d.started_at) < now() - make_interval(secs => %s) "
                     "AND NOT EXISTS (SELECT 1 FROM synapse.job j WHERE j.dataset_id = d.dataset_id AND j.kind = 'dream' "
                     "AND j.done_at IS NULL AND j.payload->>'dream' = d.id::text)", (ds_id, BEAT_LOST_SECONDS)):
        with _here_lock:
            if n["id"] in _here:
                continue
        ingest.enqueue(ds_id, "dream", payload={"dream": n["id"], "by": "carry-on"}, priority=1, lane="backfill")
        worker.poke()
        log.info("night %s of dreaming had stopped with nothing to carry it on; handed to the worker", n["id"])
    db.run("UPDATE synapse.dream SET status = 'failed', finished_at = now(), plan = '{}'::jsonb, "
           "stopped_why = 'It stopped saying it was alive for ' || %s || ' hours and nothing carried it on, so it "
           "never finished.' WHERE dataset_id = %s AND status IN ('running', 'queued') AND "
           "coalesce((progress->>'beat')::timestamptz, started_at) < now() - make_interval(hours => %s)",
           (str(STALE_HOURS), ds_id, STALE_HOURS))
    return db.row("SELECT * FROM synapse.dream WHERE dataset_id = %s AND status IN ('running', 'queued') "
                  "ORDER BY number DESC LIMIT 1", (ds_id,))


def queue(ds: dict, *, by: str = "page") -> dict:
    """A night, asked for now: its row at once (so the page can show it waiting) and its job on the
    backfill lane, ahead of the backfill's own items. One at a time per dataset."""
    from . import ingest, worker

    if ds.get("frozen"):
        return {"ok": False, "why": FROZEN}
    busy = running(ds["id"])
    if busy:
        return {"ok": False, "dream": busy["id"], "number": busy["number"],
                "why": f"Night {busy['number']} is still {'waiting to start' if busy['status'] == 'queued' else 'running'}."}
    s = datasets.settings(ds)
    row = _new_row(ds, by, s, status="queued")
    ingest.enqueue(ds["id"], "dream", payload={"dream": row["id"], "by": by}, priority=1, lane="backfill")
    worker.poke()
    return {"ok": True, "dream": row["id"], "number": row["number"]}


def _new_row(ds: dict, by: str, s, status: str = "running") -> dict:
    with db.atomic():
        db.run("SELECT pg_advisory_xact_lock(hashtext(%s))", ("dream:" + str(ds["id"]),))
        number = int(db.value("SELECT coalesce(max(number), 0) + 1 FROM synapse.dream WHERE dataset_id = %s",
                              (ds["id"],)) or 1)
        return db.row("INSERT INTO synapse.dream (dataset_id, number, by, status, cap_usd) VALUES (%s, %s, %s, %s, %s) "
                      "RETURNING *", (ds["id"], number, by, status, float(s.dream_cap_usd)))


def _orb(kind: str, dream: dict, ds: dict, what: str = "") -> None:
    if orb is None:
        return
    try:
        orb({"type": kind, "where": "rouh", "id": f"dream-{dream['id']}", "name": "synapse_dream", "ok": True,
             "what": f"Dreaming over {ds['name']}", "detail": what})
    except Exception:  # noqa: BLE001 - the orb is never a reason a night fails
        log.debug("could not draw the night on the orb", exc_info=True)


# --- the night ------------------------------------------------------------------------------------

#: A night run with `hold`: nothing applies by itself, every change waits for Petar (`manage.py synapse_dream run
#: --hold`), for a night to look at before anything of it reaches an answer.
HOLD = {key: False for key in set(AUTO_SETTING.values())}


#: How many times one night is started, counting the first, before a night Rouh keeps stopping under is called
#: failed. A deploy restarts Rouh; a night carries on from its plan after one rather than dying with it.
TRIES = 3
#: How often a running night says it is alive, on its job's lock and on its own row, whatever stage it is in.
BEAT_SECONDS = 60
#: A night whose beat is older than this is no longer held by anybody (three beats missed).
BEAT_LOST_SECONDS = 3 * BEAT_SECONDS
#: The nights this process is running now, so a night it holds is never taken for one a dead process left.
_here: set = set()
_here_lock = threading.Lock()


class _Beat:
    """A night's heartbeat, on a thread of its own for the night's whole length: the job's lock (so no other
    worker takes a live night after ten minutes) and the night's own `progress.beat` (so a night picked up
    again can tell a holder that is gone from one that is busy). It stops when the process does."""

    def __init__(self, ds_id: str, dream_id: str):
        self.ds_id, self.dream_id = ds_id, dream_id
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="synapse-dream-beat", daemon=True)

    def beat(self) -> None:
        from . import worker

        worker.heartbeat(self.ds_id, "dream")
        db.run("UPDATE synapse.dream SET progress = progress || jsonb_build_object('beat', now()) "
               "WHERE id = %s AND status = 'running'", (self.dream_id,))

    def _loop(self) -> None:
        from django.db import connection

        try:
            while not self._stop.wait(BEAT_SECONDS):
                try:
                    self.beat()
                except Exception:  # noqa: BLE001 - the next beat tries again
                    log.debug("a night's heartbeat failed", exc_info=True)
        finally:
            connection.close()

    def __enter__(self):
        self.beat()
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join(timeout=5)
        return False


def _held_elsewhere(night: dict) -> bool:
    """Whether a night marked running is still being run by a live process: its beat is fresh, and its holder
    is not a process of this machine that is gone, nor this process's own earlier self."""
    import os
    import socket

    from . import worker

    with _here_lock:
        if night["id"] in _here:
            return True
    pr = night.get("progress") or {}
    fresh = db.value("SELECT (%s::timestamptz > now() - make_interval(secs => %s))",
                     (pr.get("beat") or "epoch", BEAT_LOST_SECONDS))
    if not fresh:
        return False
    holder = str(pr.get("holder") or "")
    if holder == worker._me:
        return False  # this process's own pid and host, and not in `_here`: a container restart reused the pid
    host, _, pid = holder.partition(":")
    if host == socket.gethostname():
        try:
            os.kill(int(pid.split(":")[0]), 0)
        except (ValueError, ProcessLookupError):
            return False
        except PermissionError:
            return True
    return True


def _cut_why(again: str) -> str:
    if again.startswith("given back"):
        return "Rouh restarted while it was running"
    return "it stopped saying it was alive, most likely because Rouh restarted under it"


def _give_up(ds: dict, night: dict, cuts: list[dict]) -> dict:
    """A night Rouh stopped under every time it was tried: failed, with the real reason, and what it had found
    kept waiting for the owner (nothing of it applies), so its judging is not thrown away."""
    plan = night.get("plan") or {}
    written = _written(night["id"])
    kept = 0
    for ch in plan.get("kept") or []:
        if _key(ch) not in written:
            _insert(ds, night["id"], ch, "shown" if ch["kind"] == "contradiction" else "waiting")
            kept += 1
    last = cuts[-1] if cuts else {}
    why = (f"It was started {len(cuts)} times and stopped every time before it finished, the last time in its "
           f"{last.get('stage') or 'first'} stage because {last.get('why') or 'Rouh stopped'}.")
    if kept:
        why += f" The {_plural(kept, 'change')} it had found wait for you; none was applied."
    _progress(night["id"], cuts=cuts)
    _save(night["id"], status="failed", finished_at=_now(), stopped_why=why[:500], plan={},
          ms=int((_now() - night["started_at"]).total_seconds() * 1000), counts=_counts(night["id"]))
    if night.get("trace_id"):
        try:
            Trace(ds["id"], "dream", "", trace_id=night["trace_id"]).finish("failed", error=why[:300])
        except Exception:  # noqa: BLE001
            log.debug("could not close the trace of a night given up", exc_info=True)
    log.warning("the night of dreaming %s was given up: %s", night["id"], why)
    return db.row("SELECT * FROM synapse.dream WHERE id = %s", (night["id"],)) or {}


def run(ds: dict, *, by: str = "page", dream_id: str | None = None, hold: bool = False, again: str = "") -> dict:
    """One night, start to end. Returns its row. Never raises for a model's failure: the row says it.

    A night picked up again while it is marked running (Rouh restarted under it, or its job's lock went stale)
    carries on from its plan, the same night, unless a live process still holds it; after `TRIES` starts it
    is called failed with the reason. `again` is the job's last error, which says how it came back."""
    from . import worker

    if ds.get("frozen"):
        log.warning("refused to dream over the frozen dataset %s", ds["id"])
        return {}
    s = datasets.settings(ds, HOLD if hold else None)
    resumed = False
    if dream_id:
        night = db.row("SELECT * FROM synapse.dream WHERE dataset_id = %s AND id = %s", (ds["id"], dream_id))
        if night is None:
            return {}
        if night["status"] == "running":
            if _held_elsewhere(night):
                log.info("night %s of dreaming is still held by %s; left to it", night["number"],
                         (night.get("progress") or {}).get("holder"))
                return night
            pr = night.get("progress") or {}
            cuts = list(pr.get("cuts") or []) + [{"at": _now().isoformat(), "stage": night.get("stage") or "",
                                                  "why": _cut_why(again)}]
            if int(pr.get("tries") or 1) >= TRIES:
                return _give_up(ds, night, cuts)
            _progress(night["id"], tries=int(pr.get("tries") or 1) + 1, cuts=cuts)
            log.info("night %s of dreaming carries on from %s (%s)", night["number"], night.get("stage"), cuts[-1]["why"])
            resumed = True
        elif night["status"] != "queued":
            return night
        else:
            _save(night["id"], status="running", started_at=_now(), cap_usd=float(s.dream_cap_usd))
            _progress(night["id"], tries=1)
        night = db.row("SELECT * FROM synapse.dream WHERE id = %s", (night["id"],))
    else:
        busy = running(ds["id"])
        if busy:
            return busy
        night = _new_row(ds, by, s)
        _progress(night["id"], tries=1)
    with _here_lock:
        _here.add(night["id"])
    try:
        _progress(night["id"], holder=worker._me)
        with _Beat(ds["id"], night["id"]):
            return _night(ds, night, s, by=by, resumed=resumed)
    finally:
        with _here_lock:
            _here.discard(night["id"])


def _night(ds: dict, night: dict, s, *, by: str, resumed: bool) -> dict:
    return Night(ds, night, s, by=by, resumed=resumed, draw=_orb).run()


# --- the page's list of nights ------------------------------------------------------------------

def listing(ds: dict, viewer: list[str], s=None) -> dict:
    """The strip of nights, newest first, with what waits on each for the viewer, and the health chart."""
    s = s or datasets.settings(ds)
    running(ds["id"])
    nights = db.rows("SELECT * FROM synapse.dream WHERE dataset_id = %s ORDER BY number DESC LIMIT 60", (ds["id"],))
    waits = {r["dream_id"]: int(r["n"]) for r in db.rows(
        f"SELECT c.dream_id, count(*) AS n FROM synapse.dream_change c WHERE c.dataset_id = %s AND c.state = 'waiting' "
        f"AND {_visible(viewer)} GROUP BY 1", (ds["id"], viewer))}
    seen = {}
    for r in db.rows(f"SELECT c.dream_id, c.kind, c.state, count(*) AS n FROM synapse.dream_change c WHERE c.dataset_id = %s "
                     f"AND {_visible(viewer)} GROUP BY 1, 2, 3", (ds["id"], viewer)):
        seen.setdefault(r["dream_id"], {}).setdefault(r["kind"], {})[r["state"]] = int(r["n"])
    out = []
    for n in nights:
        b = _night_brief(n)
        if n["status"] in ("done", "stopped"):
            b["summary"] = summary_text(n)
        b["counts"] = seen.get(n["id"], {})
        b["waiting"] = waits.get(n["id"], 0)
        out.append(b)
    return {"nights": out, "waiting": sum(waits.values()), "health_now": health(ds),
            "settings": {**{k: s.get(k) for k in ("dream_cap_usd", "dream_guard_share", "dream_backfill_items",
                                                  *sorted(set(AUTO_SETTING.values())))},
                         # The Models page's, now (`numbers.MODEL_USES`).
                         "dream_model": s.dream_model,
                         # Whether the nights go through OpenAI's Batch API at half the price (`batched`).
                         "dream_batch": batched(s), "dream_batch_why": batch_why(s)},
            "kinds": [{"kind": k, "words": KIND_WORDS[k]} for k in KINDS]}


# --- the schedule: a row of Rouh's own server work at 01:00 ----------------------------------------------

JOB = "synapse_dream"
WHAT = "Compare what changed in Synapse with what came before, and mark what is replaced or closed"
#: Its line on the Reminders page and in the morning brief (`reminders.title_of`).
TITLE = "Synapse nightly dreaming"
#: 01:00, as Clockwork runs it: before the 02:00 feature run and the 03:00 refactoring run, which deploy and
#: restart Rouh. A night that is cut off by one carries on after it (`run`).
AT = "01:00"


def ensure(who, *, on: bool = False):
    """The person's row for the nightly dream on Synapse Master, made once (daily at 01:00 on their clock, before
    the 02:00 feature run and the 03:00 refactoring run). It was made paused until the evaluation gate turned it on
    (D86); it has been on, nightly at 01:00, since 17 October 2026. A row the owner paused, resumed or moved stays as
    they left it."""
    from .. import clock, reminders
    from . import master

    if not db.ready() or not ready() or not master.of(str(who.org_id), str(who.user_id)):
        return None
    got = reminders.server_row(who, JOB)
    if got is not None:
        return got
    with clock.person(who):
        first = reminders.moment_of(AT)
    row = reminders.add_server(who, job=JOB, title=TITLE, what=WHAT, first=first, repeat="daily")
    if not on:
        reminders.change(who, row.id, state="paused")
    log.info("the nightly dream is scheduled for %s/%s at %s on their clock (reminder %s, %s)", who.org_id,
             who.user_id, AT, row.id, "on" if on else "paused")
    return reminders.server_row(who, JOB)


def schedule(who) -> dict | None:
    from .. import clock, reminders

    row = reminders.server_row(who, JOB)
    if row is None:
        return None
    with clock.person(who):
        v = reminders.view(row)
    return {"id": row.id, "state": v["state"], "when": v["when"], "repeats": v["repeats"],
            "last_said": v["last_said"], "last_day": v["last_day"], "last_time": v["last_time"]}


def start_scheduled(who) -> str:
    """At 01:00 (Clockwork): tonight's dream on the person's Synapse Master, queued on the backfill lane."""
    from . import master

    ds = master.of(str(who.org_id), str(who.user_id))
    if ds is None:
        return "not started: there is no Synapse Master"
    got = queue(ds, by="schedule")
    if not got.get("ok"):
        return f"not started: {got['why']}"
    return f"started night {got['number']}; it is on the Synapse lab's Dreams page"


# --- the tool: synapse_dream ---------------------------------------------------------------------------

def tool(ds: dict, args: dict, *, by: str = "chat") -> str:
    """`synapse_dream`: run a night now, or read the latest or a given night, or what waits."""
    me = datasets.me(ds)
    viewer = search.readers_for(me)
    action = str(args.get("action") or "read")
    if action == "run":
        got = queue(ds, by=by)
        if not got.get("ok"):
            return got["why"] + " Read it with action read when it is done."
        return (f"Night {got['number']} of {ds['name']} is queued on the backfill lane and starts in a moment. It "
                "applies replaced claims, closed asks and link moves by itself and keeps merges, kind changes and "
                "sensitivity waiting; read it with action read, night latest, when it is done. Every step is in "
                "the lab's Dreams page.")
    if action == "waiting":
        rows = waiting(ds, viewer)["changes"]
        if not rows:
            return "Nothing waits for the person from any night."
        return f"{len(rows)} changes wait for the person:\n" + "\n".join(_change_line(v) for v in rows[:40])
    which = str(args.get("night") or "latest").strip().lower()
    if which in ("latest", "last", ""):
        number = db.value("SELECT max(number) FROM synapse.dream WHERE dataset_id = %s", (ds["id"],))
    else:
        number = which.lstrip("#")
    if not number:
        return f"{ds['name']} has never been dreamed over. Action run starts a night now."
    got = night(ds, number, viewer)
    if got is None:
        return f"There is no night {number}."
    lines = [f"Night {got['number']} of {ds['name']}, {got['status']}, started {_day(got['started_at'])} "
             f"(by {got['by']}), cost ${float(got['cost_usd'] or 0):.4f}, took {_took(got['ms'] or 0)}.",
             got.get("summary") or ""]
    if got["status"] in ("running", "queued"):
        pr = got.get("progress") or {}
        lines.append(f"Still {got['status']}: {pr.get('stage', '')} {pr.get('done', '')} of {pr.get('groups', '')}.")
    for d in got.get("diary") or []:
        lines.append("- " + d["text"])
    if got.get("stopped_why"):
        lines.append("Stopped: " + got["stopped_why"])
    for v in got["changes"][:30]:
        lines.append(_change_line(v))
    if len(got["changes"]) > 30:
        lines.append(f"... and {len(got['changes']) - 30} more on the Dreams page.")
    return "\n".join(l for l in lines if l)
