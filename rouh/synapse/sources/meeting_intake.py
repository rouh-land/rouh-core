"""Hearing that a meeting changed: the webhook, the queue, polling, the backfill and the nightly check.

`receive` answers the library's webhook, which `verify` checks first. `hear` queues a meeting that changed, or
not, by its revision and the wait after edits. `poll` reads the library's changes from the last one seen,
`backfill` every meeting it holds, and `check` compares every revision with Synapse's. The meetings queued here
are fetched and stored by `meetings.process_due`.

Used by the beat in `meetings.py`, the webhook's route (`rouh/web/synapse.py`) and `manage.py synapse_meetings`,
each as `meetings.<name>`.

What a function here needs of the sync, its neighbours in this file included, it asks `meetings` for as it
runs. So a name put in place of one on `meetings` is the one used, and either module may be imported first.
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .. import db


# ---------------------------------------------------------------------------------------------
# the webhook: a signal, checked, and the meeting queued
# ---------------------------------------------------------------------------------------------

def _header(headers, *names) -> str:
    for n in names:
        v = headers.get(n) if hasattr(headers, "get") else None
        if v:
            return str(v).strip()
    return ""


def _moment_of(stamp: str) -> float | None:
    from .meetings import _when

    if not stamp:
        return None
    with contextlib.suppress(ValueError):
        n = float(stamp)
        return n / 1000.0 if n > 1e12 else n
    got = _when(stamp)
    return got.timestamp() if got else None


def verify(body: bytes, headers, secret: str, now: float | None = None) -> tuple[bool, str, str]:
    """(taken, why not, the digest to remember it by). A message is taken only when it is signed with the
    secret (the raw body, or the timestamp and the body, either way the library signs it), its timestamp is
    within five minutes, and its signature was never taken before."""
    from .meetings import SKEW_SECONDS, _header, _moment_of

    if not secret:
        return False, "the webhook secret is not on this server, so no webhook can be checked", ""
    given = _header(headers, "X-Library-Signature", "x-library-signature")
    stamp = _header(headers, "X-Library-Timestamp", "x-library-timestamp", "X-Library-Time", "X-Timestamp")
    if not given:
        return False, "no X-Library-Signature", ""
    if not stamp:
        return False, "no timestamp", ""
    at = _moment_of(stamp)
    now = time.time() if now is None else now
    if at is None:
        return False, "a timestamp that cannot be read", ""
    if abs(now - at) > SKEW_SECONDS:
        return False, "a timestamp more than five minutes from now: an old message sent again, or a wrong clock", ""
    sig = given.split("=", 1)[1] if given.lower().startswith("sha256=") else given
    key = secret.encode()
    wanted = [hmac.new(key, body, hashlib.sha256).hexdigest(),
              hmac.new(key, stamp.encode() + b"." + body, hashlib.sha256).hexdigest()]
    if not any(hmac.compare_digest(sig.strip().lower(), w) for w in wanted):
        return False, "a signature that does not match", ""
    return True, "", hashlib.sha256(sig.strip().lower().encode()).hexdigest()


def _first_time(digest: str) -> bool:
    """True the first time a signature is taken; False when it was taken before (a replay)."""
    from .meetings import HOOK_KEEP_DAYS

    db.run("DELETE FROM synapse.meeting_hook WHERE seen_at < now() - make_interval(days => %s)", (HOOK_KEEP_DAYS,))
    return bool(db.value("INSERT INTO synapse.meeting_hook (digest) VALUES (%s) ON CONFLICT DO NOTHING RETURNING 1",
                         (digest,)))


def receive(body: bytes, headers) -> tuple[int, dict]:
    """`POST /api/hooks/meeting-library`: (status, answer). 401 for anything forged or sent again."""
    from .meetings import _count, ensure, _first_time, hear, _int, log, _now, _said, _set, settings, verify, wake

    cfg = settings()
    rows = ensure()
    ok, why, digest = verify(body, headers, cfg["secret"])
    if ok and not _first_time(digest):
        ok, why = False, "a message already taken, sent again"
    if not ok:
        log.warning("meeting library webhook refused: %s", why)
        for r in rows:
            _count(r["dataset_id"], "webhooks_refused")
            _said(r["dataset_id"], f"A webhook was refused (401): {why}.", kind="refused")
        return 401, {"error": f"Refused: {why}."}
    try:
        data = json.loads(body.decode("utf-8"))
        mid = str(data["meeting_id"]).strip()
        revision = _int(data.get("revision"))
        state = str(data.get("state") or "").strip().lower()
        if not mid:
            raise ValueError("no meeting_id")
    except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        db.run("DELETE FROM synapse.meeting_hook WHERE digest = %s", (digest,))
        return 400, {"error": f"That message could not be read: {exc}."}
    done = []
    try:
        for r in rows:
            done.append(hear(str(r["dataset_id"]), mid, revision, state, by="webhook"))
            _set(r["dataset_id"], last_event_at=_now())
            _count(r["dataset_id"], "webhooks")
    except Exception:
        # Not taken after all: the library sends it again, and that one is not a replay.
        db.run("DELETE FROM synapse.meeting_hook WHERE digest = %s", (digest,))
        raise
    wake()
    return 200, {"ok": True, "meeting_id": mid, "revision": revision, "queued": done}


# ---------------------------------------------------------------------------------------------
# the queue: heard of, and due
# ---------------------------------------------------------------------------------------------

def _stored(ds_id: str, meeting_id: str) -> dict | None:
    """The item Synapse keeps of a meeting: {id, revision, kept_out}, or None. A meeting a person deleted
    in Synapse is kept out (D60): never stored again, never written back."""
    from .meetings import SOURCE, _int, key_of

    row = db.row("SELECT id, deleted_at, meta->'meeting'->>'revision' AS revision FROM synapse.item WHERE "
                 "dataset_id = %s AND source = %s AND source_key = %s", (str(ds_id), SOURCE, key_of(meeting_id)))
    if not row:
        return None
    return {"id": str(row["id"]), "revision": _int(row["revision"]), "kept_out": row["deleted_at"] is not None}


def hear(ds_id: str, meeting_id, revision: int | None, state: str, *, by: str,
         changed_at=None) -> str:
    """A meeting changed: queued, or not, by the revision guard and the wait after edits. Says what it did."""
    from .meetings import QUIET_SECONDS, _count, _now, _said, _stored, _when

    mid = str(meeting_id).strip()
    state = (state or "").strip().lower()
    if not mid:
        return "nothing"
    have = _stored(ds_id, mid)
    if have and have["kept_out"]:
        return "kept out: deleted in Synapse by a person"
    if revision is not None and have and have["revision"] is not None and revision <= have["revision"]:
        if revision < have["revision"] or by == "webhook":
            # Said when it is news: a poll or a check naming the revision already taken is the usual.
            _count(ds_id, "old_ignored")
            _said(ds_id, f"Meeting {mid}: revision {revision} ignored, Synapse has revision {have['revision']}.",
                  meeting=mid, revision=revision, kind="ignored", by=by)
        return f"ignored: revision {revision} is not newer than the {have['revision']} Synapse has"
    if state == "processing":
        # The library is still working on it; its ready revision comes with a change of its own.
        return "not queued: still being processed in the library"
    if state == "withdrawn" and not have:
        db.run("DELETE FROM synapse.meeting_queue WHERE dataset_id = %s AND meeting_id = %s", (str(ds_id), mid))
        return "nothing to delete: Synapse never had it"
    now = _now()
    first = have is None
    at_once = first or state == "withdrawn"
    since = _when(changed_at) or now
    due = now if at_once else max(now, since + timedelta(seconds=QUIET_SECONDS))
    with db.atomic():
        db.run("INSERT INTO synapse.meeting_queue (dataset_id, meeting_id, revision, state, heard_by, due_at, heard) "
               "VALUES (%s, %s, %s, %s, %s, %s, 0) ON CONFLICT DO NOTHING", (str(ds_id), mid, revision, state, by, due))
        q = db.row("SELECT * FROM synapse.meeting_queue WHERE dataset_id = %s AND meeting_id = %s FOR UPDATE",
                   (str(ds_id), mid))
        if q["heard"] and revision is not None and q["revision"] is not None and revision <= q["revision"]:
            db.run("UPDATE synapse.meeting_queue SET heard_at = now() WHERE dataset_id = %s AND meeting_id = %s",
                   (str(ds_id), mid))
            return f"already queued at revision {q['revision']}"
        # A meeting already queued to be read at once stays at once; one Synapse holds waits for the quiet.
        due = min(q["due_at"], due) if (at_once and q["heard"]) else due
        lane_by = "backfill" if (q["heard_by"] == "backfill" or by == "backfill") and first else by
        db.run("UPDATE synapse.meeting_queue SET revision = %s, state = %s, heard_by = %s, heard_at = now(), "
               "heard = heard + 1, due_at = %s, error = '', tries = 0 WHERE dataset_id = %s AND meeting_id = %s",
               (revision if revision is not None else q["revision"], state or q["state"], lane_by, due,
                str(ds_id), mid))
    wait = (due - now).total_seconds()
    _count(ds_id, "heard")
    if wait > 1:
        _said(ds_id, f"Meeting {mid}: revision {revision if revision is not None else '?'} heard ({by}); it is read "
                     f"after {int(round(wait / 60.0)) or 1} minutes with no further change.",
              meeting=mid, revision=revision, kind="waits", by=by)
        return f"queued: read at {due.isoformat()} unless it changes again"
    return "queued: read now"


def queue_now(ds_id: str, meeting_id, *, by: str = "by hand") -> None:
    """Read one meeting again now, whatever its revision (a command, or the lab)."""
    from .meetings import wake

    db.run("INSERT INTO synapse.meeting_queue (dataset_id, meeting_id, heard_by, due_at) VALUES (%s, %s, %s, now()) "
           "ON CONFLICT (dataset_id, meeting_id) DO UPDATE SET due_at = now(), heard_by = excluded.heard_by, "
           "error = '', tries = 0", (str(ds_id), str(meeting_id)))
    wake()


# ---------------------------------------------------------------------------------------------
# polling, the backfill and the nightly check
# ---------------------------------------------------------------------------------------------

def poll(ds: dict, row: dict, *, by: str = "poll") -> dict:
    """`/changes` read from the last change seen; each one heard; the place moved on after."""
    from .meetings import hear, _int, _now, read_changes, _said, _set

    since = int(row.get("since_seq") or 0)
    out = {"from": since, "changes": 0, "queued": 0}
    queued: set[str] = set()
    _set(ds["id"], last_poll_at=_now())
    while True:
        got = read_changes(since)
        changes = got.get("changes") or []
        for c in changes:
            said = hear(str(ds["id"]), c.get("meeting_id"), _int(c.get("revision")), str(c.get("state") or ""),
                        by=by, changed_at=c.get("changed_at"))
            if said.startswith("queued"):
                queued.add(str(c.get("meeting_id")))
            out["queued"] = len(queued)
        out["changes"] += len(changes)
        last = max([since] + [_int(c.get("seq")) or 0 for c in changes])
        nxt = _int(got.get("next_since"))
        nxt = max(last, nxt if nxt is not None else last)
        _set(ds["id"], since_seq=nxt)
        if not changes or nxt <= since:
            break
        since = nxt
    out["to"] = since
    _set(ds["id"], last_poll_ok_at=_now(), error="", failures=0)
    if out["changes"]:
        _said(ds["id"], f"Read {out['changes']} changes from the library ({by}); {out['queued']} meetings queued.",
              kind="poll", by=by)
    return out


def poll_due(row: dict) -> bool:
    from .meetings import POLL_SECONDS, _now

    last = row.get("last_poll_at")
    return last is None or (_now() - last).total_seconds() >= POLL_SECONDS


def backfill(ds: dict, row: dict) -> dict:
    """Every meeting the library holds now: its whole change list from the start, and its list of meetings
    for any that list does not name. Each one is read at once, on the queue's backfill lane."""
    from .meetings import PAGE, hear, _int, listing, _now, poll, _said, _set, _stored

    _set(ds["id"], backfill_state="listing", backfill_started_at=row.get("backfill_started_at") or _now())
    got = poll(ds, {**row, "since_seq": 0 if row.get("backfill_state") != "listing" else row.get("since_seq") or 0},
               by="backfill")
    listed, extra, offset, unread = 0, 0, int(row.get("backfill_offset") or 0), ""
    try:
        while True:
            page = listing(offset)
            meetings = page.get("meetings") or []
            for m in meetings:
                mid = str(m.get("id") or m.get("meeting_id") or "").strip()
                if not mid:
                    continue
                listed += 1
                state = str(m.get("state") or "").lower()
                if m.get("withdrawn") is True:
                    state = "withdrawn"
                if _stored(str(ds["id"]), mid) is None and not db.value(
                        "SELECT 1 FROM synapse.meeting_queue WHERE dataset_id = %s AND meeting_id = %s",
                        (str(ds["id"]), mid)):
                    extra += hear(str(ds["id"]), mid, _int(m.get("revision")), state or "ready",
                                  by="backfill").startswith("queued")
            offset += len(meetings)
            _set(ds["id"], backfill_offset=offset)
            if len(meetings) < PAGE:
                break
    except Exception as exc:  # noqa: BLE001 - the changes are the backfill; the list only adds to them
        unread = f"the list of meetings was not read ({type(exc).__name__}: {str(exc)[:200]}); the changes were"
    summary = {"changes": got["changes"], "queued_from_changes": got["queued"], "listed": listed,
               "queued_from_list": extra, "done_at": _now().isoformat(), **({"note": unread} if unread else {})}
    _set(ds["id"], backfill_state="done", backfill_done_at=_now(), backfill=summary)
    _said(ds["id"], f"Backfill listed: {got['changes']} changes and {listed} meetings in the library; "
                    f"{got['queued'] + extra} meetings queued to be read.", kind="backfill")
    return summary


def check_due(ds: dict, row: dict, now: datetime | None = None) -> bool:
    """Once a night at 03:30 on the owner's clock, after the backfill."""
    from .meetings import CHECK_AT, _now, owner_zone

    if row.get("backfill_state") != "done":
        return False
    zone = owner_zone(ds)
    local = (now or _now()).astimezone(zone)
    if (local.hour, local.minute) < CHECK_AT:
        return False
    last = row.get("last_check_at")
    return last is None or last.astimezone(zone).date() < local.date()


def owner_zone(ds: dict) -> ZoneInfo:
    from .meetings import _zone

    with contextlib.suppress(Exception):
        from ... import clock
        from ...tenancy import Tenancy

        who = Tenancy().identity_of(str(ds["user_id"]))
        if who is not None and clock.reported(who):
            return clock.zone_of(who)
    return _zone()


def check(ds: dict, *, by: str = "nightly") -> dict:
    """Every meeting's revision in the library against Synapse's; any that differ queued."""
    from .meetings import SOURCE, hear, _int, _now, read_changes, _said, _set

    latest: dict[str, dict] = {}
    since = 0
    while True:
        got = read_changes(since)
        changes = got.get("changes") or []
        for c in changes:
            mid = str(c.get("meeting_id") or "").strip()
            rev = _int(c.get("revision"))
            if mid and (mid not in latest or (rev or 0) >= (latest[mid]["revision"] or 0)):
                latest[mid] = {"revision": rev, "state": str(c.get("state") or "").lower(),
                               "changed_at": c.get("changed_at")}
        nxt = _int(got.get("next_since"))
        last = max([since] + [_int(c.get("seq")) or 0 for c in changes])
        nxt = max(last, nxt if nxt is not None else last)
        if not changes or nxt <= since:
            break
        since = nxt
    have = {r["key"].split(":", 1)[1]: _int(r["revision"]) for r in db.rows(
        "SELECT source_key AS key, meta->'meeting'->>'revision' AS revision FROM synapse.item WHERE dataset_id = %s "
        "AND source = %s AND deleted_at IS NULL AND strpos(source_key, '#gone-') = 0", (str(ds["id"]), SOURCE))}
    differ, gone, missing = [], [], []
    for mid, m in latest.items():
        if m["state"] == "withdrawn":
            if mid in have:
                gone.append(mid)
        elif m["state"] == "ready" and have.get(mid) != m["revision"]:
            differ.append(mid)
    if latest:
        missing = [mid for mid in have if mid not in latest]
    held_back = ""
    if missing and len(missing) > max(3, len(have) // 5):
        # So many held here and named nowhere there is more likely a key that sees less than a library that
        # lost them: nothing is fetched to be deleted on that, and the lab says so.
        held_back = (f"{len(missing)} meetings kept here are not in the library's changes; that is too many to be "
                     "real, so none was queued (is the key one that sees every meeting?)")
        missing = []
    for mid in differ + gone:
        hear(str(ds["id"]), mid, latest[mid]["revision"], latest[mid]["state"], by=f"check ({by})",
             changed_at=latest[mid]["changed_at"])
    for mid in missing:
        # Held here and named nowhere in the library's changes: fetched, and the library's answer decides.
        hear(str(ds["id"]), mid, None, "missing", by=f"check ({by})")
    out = {"by": by, "at": _now().isoformat(), "library": len(latest), "synapse": len(have),
           "behind": len(differ), "withdrawn_still_here": len(gone), "missing_from_library": len(missing),
           "in_sync": sum(1 for mid, m in latest.items() if m["state"] == "ready" and have.get(mid) == m["revision"]),
           **({"held_back": held_back} if held_back else {})}
    _set(ds["id"], last_check_at=_now(), check_result=out)
    _said(ds["id"], f"Checked every meeting ({by}): {out['in_sync']} in step, {len(differ)} behind, {len(gone)} "
                    f"withdrawn still here, {len(missing)} not in the library's changes; those are queued.",
          kind="check", by=by)
    return out
