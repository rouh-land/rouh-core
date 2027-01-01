"""Items read without a fact, found and read again (Petar, 28 December 2026, task 182, step 182-44: "Yes, repair the
blank readings, and make sure it is fixed for everyone else's Rouh too").

Until 28 December 2026 a reading whose model thought its answer's room away was taken as one that found nothing
(`ai.Unanswered` says what happens now), so an item could be marked read and hold no gist and no fact: 8,119 of them
in one memory. They look like any other item, so nothing ever read them again. Each Rouh finds its own here, in its
owner's Synapse Master, together with the parts of long files left blank the same way and the items whose reading
failed, and reads them again:

- **on the owner's own plans by itself**, at $0 each: inside the day's ceiling of memory's readings
  (`ai.PLAN_CALLS_PER_DAY`), leaving new readings what they took a day over the last week (`_allowance`), and
  leaving off earlier than they do as a plan fills up (`SPARE`);
- **on a paid key only once its owner has said so** (`start`): the Memory page says how many there are and about
  what they cost, with one button. A call that would be paid for is never made before it (`ai.rereading`).

The newest and the most used come first (`_next`), a few at a time (`AT_ONCE`), at the lowest priority of the backfill
lane, and none while anything new waits. Nothing is remembered between them but the items themselves: one read well
is no longer blank, so a restart carries on where it was. An item that still cannot be read is tried `MOST` times,
hours apart, and then left as failed and counted. A reading that truly finds nothing says so on the item (`nothing`,
`ingest_xray.xray_call`), so it is never one of these.

Reading an item again makes its links, topics and claims as an edit does. A thread's summary is written again once,
when no blank item is left in the thread; the summaries of people and topics catch up when something new touches them.
"""
from __future__ import annotations

import json
import logging
import math
import threading
import time
from datetime import datetime, timezone

from . import ai, datasets, db
from .db import Json

log = logging.getLogger("rouh.synapse.reread")

KIND = "reread"
#: The word a call made here carries in the cost log (`feeds.NAMES`).
SOURCE = "reread"
#: How often the worker's loop asks for more, and how often the items left are counted, in seconds.
EVERY = 20.0
COUNT_EVERY = 600.0
#: Once none is left, how often a newly failed item is looked for.
IDLE_EVERY = 3600.0
#: How many are queued or being read at once.
AT_ONCE = 2
#: An item is read again at most this often for want of an answer, and this often when the asking itself failed (no
#: connection, the provider down), at least `AGAIN_H` hours apart.
MOST, MOST_FAULTS, AGAIN_H = 3, 10, 6
#: After the asking itself failed, none is begun for this long, so a provider that is down fails one or two, not all.
REST = 600.0
#: Of a plan's daily ceiling: what new readings are always left, at least and at most, and what is never used at all.
KEPT_LEAST, KEPT_MOST, NEVER = 0.10, 0.70, 0.10
#: How much earlier than a new reading these leave a plan alone as it fills up, in points of its window.
SPARE = 15.0
#: What one reading asks and answers on a key, in tokens, by how deeply its model thinks: measured on 16 real items and
#: 16 real parts of files (step 182-43), and only for saying about what they will cost.
ASKED, ANSWERED = 6800, {"low": 800, "medium": 4300, "": 1500, "none": 1500}

_BLANK = ("(i.status = 'ready' AND i.xray_by->>'purpose' = 'xray' AND coalesce(i.xray->>'gist', '') = '' "
          "AND coalesce(i.xray->'claims', '[]'::jsonb) = '[]'::jsonb AND NOT i.xray ? 'nothing' AND NOT i.xray ? 'rejected')")
_PARTS = ("(i.xray ? 'sections' AND jsonb_path_exists(i.xray, "
          "'$.sections[*] ? (@.gist == \"\" && @.claims.size() == 0 && !exists(@.nothing))'))")
_FAILED = "i.status = 'failed'"
#: Never a dream, which has a reading of its own (`sleepdreams.py`).
_WANTED = f"(i.kind <> 'dream' AND ({_BLANK} OR {_PARTS} OR {_FAILED}))"
_TRIED = "coalesce((i.meta->'reread'->>'n')::int, 0)"
_FAULTS = "coalesce((i.meta->'reread'->>'faults')::int, 0)"
_LEFT = f"({_TRIED} < {MOST} AND {_FAULTS} < {MOST_FAULTS})"
#: Not one whose own job is still to come: a new item being tried again is not a blank one yet.
_NO_JOB = ("NOT EXISTS (SELECT 1 FROM synapse.job j WHERE j.dataset_id = i.dataset_id AND j.item_id = i.id AND "
           "j.done_at IS NULL AND j.kind IN ('ingest', 'reingest', 'reread'))")

_ticked = 0.0
_running = threading.Lock()
_state_lock = threading.RLock()
_used: dict = {}


# --- what is kept: the owner's word, and the last count ----------------------------------------------

def _key(ds: dict) -> str:
    return f"synapse_reread:{ds['id']}"


def state(ds: dict) -> dict:
    from ..models.memory import AppState

    raw = AppState.objects.filter(key=_key(ds)).values_list("value", flat=True).first()
    try:
        got = json.loads(raw) if raw else {}
    except ValueError:
        got = {}
    return got if isinstance(got, dict) else {}


def _keep(ds: dict, **changes) -> dict:
    from ..models.memory import AppState

    with _state_lock:
        now = {**state(ds), **changes}
        AppState.objects.update_or_create(key=_key(ds), defaults={"value": json.dumps(now)})
        return now


# --- what there is to read ---------------------------------------------------------------------------

def count(ds: dict) -> dict:
    """How many items and parts of files are to be read again, and how many were given up on."""
    got = db.row(
        f"SELECT count(*) FILTER (WHERE {_BLANK} AND {_LEFT}) AS blank, "
        f"count(*) FILTER (WHERE {_FAILED} AND {_LEFT}) AS failed, "
        f"count(*) FILTER (WHERE {_PARTS} AND NOT {_BLANK} AND NOT {_FAILED} AND {_LEFT}) AS parts_of, "
        f"count(*) FILTER (WHERE NOT {_LEFT}) AS given_up, "
        f"coalesce(sum(jsonb_array_length(jsonb_path_query_array(i.xray, "
        "'$.sections[*] ? (@.gist == \"\" && @.claims.size() == 0 && !exists(@.nothing))'))) "
        f"FILTER (WHERE {_PARTS} AND {_LEFT}), 0) AS parts "
        f"FROM synapse.item i WHERE i.dataset_id = %s AND i.deleted_at IS NULL AND {_WANTED} AND {_NO_JOB}",
        (ds["id"],)) or {}
    out = {k: int(got.get(k) or 0) for k in ("blank", "failed", "parts_of", "given_up", "parts")}
    waiting = _outstanding(ds)
    out["left"] = out["blank"] + out["failed"] + out["parts_of"] + waiting
    out["calls"] = out["left"] + out["parts"]
    return out


def _outstanding(ds: dict) -> int:
    return int(db.value("SELECT count(*) FROM synapse.job WHERE dataset_id = %s AND kind = %s AND done_at IS NULL",
                        (ds["id"], KIND)) or 0)


def _next(ds: dict, most: int) -> list[str]:
    """The next items, the newest and the most used first: each time an item was shown for a question somebody asked
    puts it a week newer, up to twenty weeks."""
    rows = db.rows(
        "SELECT i.id FROM synapse.item i LEFT JOIN (SELECT u.item_id, count(*) AS n FROM synapse.use u "
        "WHERE u.dataset_id = %s AND u.engaged GROUP BY u.item_id) u ON u.item_id = i.id "
        f"WHERE i.dataset_id = %s AND i.deleted_at IS NULL AND {_WANTED} AND {_LEFT} AND {_NO_JOB} "
        "AND coalesce((i.meta->'reread'->>'at')::float, 0) < extract(epoch FROM now()) - %s "
        "ORDER BY least(coalesce(i.said_at, i.stored_at), now()) + least(coalesce(u.n, 0), 20) * interval '7 days' DESC, "
        "i.id LIMIT %s", (ds["id"], ds["id"], AGAIN_H * 3600, int(most)))
    return [str(r["id"]) for r in rows]


# --- where they may be read --------------------------------------------------------------------------

def _road(ds: dict) -> tuple[str, str, list[str]]:
    """How this Rouh reads now: `("plan" | "paid" | "none" | "off", the model, the plans)`."""
    from .. import modeldefaults

    use = "synapse_helper"
    if modeldefaults.use_model(use, str(ds.get("org_id") or "") or None) == modeldefaults.OFF:
        return "off", "", []
    model, ways = ai._reader(use, datasets.owner_of(ds), "")
    return ("plan" if ways else "paid" if model else "none"), model, ways


def _calls(way: str) -> dict:
    """Memory's calls on this plan: every one in the last day, these in the last day, and new ones a day over the
    last week, wherever they were asked."""
    seen = _used.get(way)
    if seen and time.time() - seen["at"] < 120:
        return seen
    now = time.time()
    day = now - 86400
    row = db.row(
        "SELECT count(*) FILTER (WHERE endpoint = %s AND started_at > %s) AS day, "
        "count(*) FILTER (WHERE endpoint = %s AND started_at > %s AND source = %s) AS ours, "
        "count(*) FILTER (WHERE source IS DISTINCT FROM %s) AS week, min(started_at) AS since "
        "FROM llm_requests WHERE started_at > %s AND (purpose IN ('synapse_xray', 'synapse_xray_section', "
        "'synapse_picture', 'synapse_dream') OR purpose LIKE 'synapse_layer%%')",
        (way, day, way, day, SOURCE, SOURCE, now - 7 * 86400)) or {}
    days = max(1.0, min(7.0, (now - float(row.get("since") or now)) / 86400))
    seen = {"at": now, "day": int(row.get("day") or 0), "ours": int(row.get("ours") or 0),
            "new": int(row.get("week") or 0) / days}
    _used[way] = seen
    return seen


def _allowance(way: str) -> int:
    """How many of these a day this plan has room for beside new readings."""
    ceiling = ai.PLAN_CALLS_PER_DAY[way]
    kept = min(max(_calls(way)["new"], ceiling * KEPT_LEAST), ceiling * KEPT_MOST)
    return max(0, int(min(ceiling - kept, ceiling * (1 - NEVER))))


def ways_now(ways: list[str]) -> list[str]:
    """The plans with room for one more of these now (`ai.generate`, while `ai.rereading`)."""
    from .. import plan_state

    out = []
    for way in ways:
        provider = plan_state.CODEX if way == ai.CODEX_BACKEND else plan_state.CLAUDE
        ai.run(plan_state.look(provider), 60)
        c = _calls(way)
        if plan_state.room(provider, spare=SPARE) or c["ours"] >= _allowance(way) \
                or c["day"] >= ai.PLAN_CALLS_PER_DAY[way] * (1 - NEVER):
            continue
        out.append(way)
    return out


def spent(way: str) -> None:
    """One more of these was asked of this plan."""
    c = _used.get(way)
    if c:
        c["day"] += 1
        c["ours"] += 1


def cost(model: str, calls: int) -> float:
    """About what that many readings cost on a key, at the model's list price."""
    from .. import modeldefaults

    out = ANSWERED.get(modeldefaults.reads_effort(model), ANSWERED["medium"])
    return calls * ai.price({"input_tokens": ASKED, "output_tokens": out}, model)


# --- the owner's word ----------------------------------------------------------------------------------

def start(ds: dict) -> dict:
    """The owner's button: read them. On a paid key this is what lets a call be paid for."""
    road, model, _ = _road(ds)
    _keep(ds, stopped=False, rest_until=0, **({"paid": True, "paid_at": time.time()} if road == "paid" else {}))
    kick()
    return status(ds)


def stop(ds: dict) -> dict:
    """The owner's button: leave them. One being read now is finished; no other is begun."""
    _keep(ds, stopped=True, paid=False)
    _drop(ds)
    return status(ds)


def _drop(ds: dict) -> None:
    db.run("DELETE FROM synapse.job WHERE dataset_id = %s AND kind = %s AND done_at IS NULL AND locked_by IS NULL",
           (ds["id"], KIND))


def allowed(ds: dict) -> bool:
    """Whether a call that is paid for may be made for these: its owner started them, or chose the key for all of
    memory's reading, inside whose daily limit they then stay (`_within`)."""
    s = state(ds)
    return (bool(s.get("paid")) or _within(ds)) and not s.get("stopped")


def _within(ds: dict) -> bool:
    from . import reads_road

    return not state(ds).get("paid") and reads_road.on_key(ds.get("org_id"))


# --- the worker's side -----------------------------------------------------------------------------------

def due() -> bool:
    return time.time() - _ticked > EVERY


def kick() -> None:
    """Look again at once."""
    global _ticked
    _ticked = 0.0
    from . import worker

    worker.poke()


def start_tick() -> None:
    """`tick` on a thread of its own, one at a time, so counting never holds the worker's loop."""
    global _ticked
    _ticked = time.time()
    if not _running.acquire(blocking=False):
        return

    def go():
        from django.db import connection

        try:
            tick()
        except Exception:  # noqa: BLE001 - next time
            log.exception("items to be read again could not be looked for")
        finally:
            connection.close()
            _running.release()

    threading.Thread(target=go, name="synapse-reread", daemon=True).start()


def tick() -> None:
    """Queue the next few, when there are any and there is room for them."""
    from . import ingest, master

    owner = master.owner_id()
    ds = db.row("SELECT * FROM synapse.dataset WHERE master AND NOT frozen AND user_id = %s LIMIT 1",
                (owner,)) if owner else None
    if ds is None:
        return
    s = state(ds)
    old = time.time() - float(s.get("counted_at") or 0)
    if old > (COUNT_EVERY if s.get("left") else IDLE_EVERY) or "left" not in s:
        road, model, ways = _road(ds)
        s = _keep(ds, **count(ds), counted_at=time.time(), road=road, model=model,
                  a_day=sum(_allowance(w) for w in ways))
        if s.get("paid") and not s["left"]:
            # The yes was for these: one that fails later is asked about again.
            s = _keep(ds, paid=False)
        _say_once(ds, s)
    if not s.get("left") or s.get("stopped") or float(s.get("rest_until") or 0) > time.time():
        return
    road, model, ways = _road(ds)
    if road != s.get("road") or model != s.get("model"):
        # A plan signed in or out since the last count: the page says so at once.
        s = _keep(ds, road=road, model=model, a_day=sum(_allowance(w) for w in ways))
        _say_once(ds, s)
    if road in ("none", "off") or (road == "paid" and not allowed(ds)):
        _drop(ds)
        return
    if road == "plan" and not ways_now(ways):
        return
    # Behind everything new: nothing is begun while a new item, or an import's, waits to be read,
    # or waits for a plan to have room again.
    if db.value("SELECT 1 FROM synapse.job WHERE dataset_id = %s AND done_at IS NULL AND kind IN ('ingest', 'reingest') "
                "LIMIT 1", (ds["id"],)):
        return
    room = AT_ONCE - _outstanding(ds)
    if room <= 0:
        return
    for item_id in _next(ds, room):
        ingest.enqueue(ds["id"], KIND, item_id=item_id, priority=9, lane="backfill")


def _say_once(ds: dict, s: dict) -> None:
    """On a Rouh that would pay for them, said once under the bell: how many, about what they cost, and where to
    start it."""
    if s.get("road") != "paid" or s.get("said") or not s.get("left") or allowed(ds):
        return
    from types import SimpleNamespace

    from .. import notices

    n = int(s["left"])
    try:
        ai.run(notices.notify(
            who=SimpleNamespace(user_id=str(ds["user_id"]), org_id=str(ds["org_id"])), key=f"synapse-reread-{ds['id']}",
            title=("1 item in memory was" if n == 1 else f"{n:,} items in memory were") + " saved without facts",
            body=f"Reading them again would cost about {_dollars(cost(s.get('model') or '', s['calls']))} on your own "
                 "key. Nothing is spent unless you start it, on the Memory page. New items are read correctly.",
            link="/synapse", link_label="Memory", kind="rouh", quiet=True), 60)
        _keep(ds, said=True)
    except Exception:  # noqa: BLE001 - the Memory page says it all the same
        log.warning("the items to be read again could not be said under the bell", exc_info=True)


def _dollars(usd: float) -> str:
    return "one cent" if usd < 0.01 else f"${usd:.2f}"


def work(ds: dict, item_id: str) -> dict:
    """One item read again (`worker._run_job`)."""
    from . import ingest

    item = ingest.get_item(ds["id"], item_id)
    if item is None or item.get("deleted_at") is not None or state(ds).get("stopped") or not db.value(
            f"SELECT 1 FROM synapse.item i WHERE i.id = %s AND {_WANTED} AND {_LEFT}", (item_id,)):
        return {"ok": False, "why": "nothing to read again"}
    before = item.get("xray") or {}
    good = bool(before.get("gist") or before.get("claims"))
    links = [{"id": l["id"], "type": l["type"], "dst": l["dst"], "strength": l["strength"],
              "dst_title": l.get("dst_title"), "dst_kind": l.get("dst_kind")}
             for l in ingest.link_rows(ds["id"], item_id) if l["src"] == item_id and l["origin"] in ("model", "decision")]
    with ai.rereading(paid=allowed(ds), within=_within(ds)):
        got = ingest.model_part(ds, item_id, None, editing={"links": links, "sections": before.get("sections") or [],
                                                            "reread": True})
    if got.get("ok"):
        db.run("UPDATE synapse.item SET meta = meta - 'reread' WHERE id = %s", (item_id,))
        with _state_lock:
            s = state(ds)
            _keep(ds, done=int(s.get("done") or 0) + 1, left=max(0, int(s.get("left") or 0) - 1),
                  calls=max(0, int(s.get("calls") or 0) - 1), last_at=time.time())
        kick()
        return got
    was = (item.get("meta") or {}).get("reread") or {}
    key = "n" if got.get("unanswered") else "faults"
    if key == "faults":
        _keep(ds, rest_until=time.time() + REST)
    tried = {**was, key: int(was.get(key) or 0) + 1, "at": time.time(), "why": str(got.get("why") or "")[:300]}
    # One that has facts already, with a part of it blank, keeps them and is ready as it was.
    db.run("UPDATE synapse.item SET meta = meta || %s::jsonb" + (", status = 'ready'" if good else "") + " WHERE id = %s",
           (Json({"reread": tried}), item_id))
    return got


def thread_layer(ds: dict, item_id: str, s) -> dict:
    """The item's thread's summary written again, once no blank item is left in the thread."""
    from . import ingest, layers

    thread = ((ingest.get_item(ds["id"], item_id) or {}).get("meta") or {}).get("thread")
    if not thread:
        return {"queued": [], "note": "no thread; what else is built from it catches up when something new touches it"}
    rows = db.row(f"SELECT count(*) AS n, count(*) FILTER (WHERE {_WANTED} AND {_LEFT} AND i.id <> %s) AS blank "
                  "FROM synapse.item i WHERE i.dataset_id = %s AND i.meta->>'thread' = %s AND i.deleted_at IS NULL "
                  "AND i.kind <> 'layer'", (item_id, ds["id"], thread)) or {}
    key = layers._layer_key("thread", thread)
    if int(rows.get("n") or 0) < int(s.layer_thread) or int(rows.get("blank") or 0) or layers._pending(ds["id"], key):
        return {"queued": [], "blank_left": int(rows.get("blank") or 0)}
    job = ingest.enqueue(ds["id"], "layer", priority=9, lane="backfill",
                         payload={"layer": "thread", "key": key, "subject": None, "thread": thread, KIND: True})
    return {"queued": [{"layer": "thread", "job": job}]}


# --- what the Memory page says ---------------------------------------------------------------------------

def status(ds: dict) -> dict:
    """How it stands, from the last count and the owner's word: read by the page, so it counts nothing."""
    from ..config import model_name

    if not ds.get("master"):
        return {}
    s = state(ds)
    if "left" not in s:
        return {}
    left, calls = int(s.get("left") or 0), int(s.get("calls") or 0)
    road = s.get("road") or "none"
    a_day = int(s.get("a_day") or 0)
    now = ("done" if not left else "stopped" if s.get("stopped") else "ask" if road == "paid" and not allowed(ds)
           else "off" if road == "off" else "waiting" if road == "none" else "reading")
    return {"state": now, "left": left, "done": int(s.get("done") or 0), "given_up": int(s.get("given_up") or 0),
            "road": road, "model": model_name(s["model"]) if s.get("model") else "",
            "cost": round(cost(s.get("model") or "", calls), 2) if road == "paid" else 0,
            "days": math.ceil(calls / a_day) if road == "plan" and a_day and left else None,
            "trouble": float(s.get("rest_until") or 0) > time.time(),
            "last_at": datetime.fromtimestamp(s["last_at"], timezone.utc).isoformat() if s.get("last_at") else None}


__all__ = ["KIND", "SOURCE", "allowed", "cost", "count", "due", "kick", "start", "start_tick", "status", "stop",
           "thread_layer", "tick", "ways_now", "work"]
