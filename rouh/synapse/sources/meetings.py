"""Every meeting in the meeting library, kept in Synapse Master (9 October 2026).

Petar, by voice, "build it": Synapse Master keeps itself in step with the meeting library at
`MEETING_LIBRARY_URL` (task 67), his own edits to transcripts included. The library always holds the
original. Synapse keeps a copy it can search, never edits that copy, and replaces it from the library
whenever the library changes. Nothing here writes to the library, sends a recap or changes a meeting.

**What the library offers** (its half was built beside this one, to one contract): every meeting has a
whole-number `revision` that goes up by one on any change (transcript, speaker, summary, decisions,
action items, category, participants, readers, being withdrawn); `GET /api/v1/changes?since=&limit=`
lists the changes in order; `GET /api/v1/meetings/<id>` is one meeting whole; and a signed webhook,
`meeting.changed`, is posted to `/api/hooks/meeting-library` with `X-Library-Signature: sha256=<HMAC of
the raw body>` and a timestamp. It is read with the library's own key, `Authorization: Bearer ml_...`.

**Settings** are `MEETING_LIBRARY_URL`, `MEETING_LIBRARY_KEY` and `MEETING_LIBRARY_WEBHOOK_SECRET`, from
`/etc/rouh/meeting-library.env` or Rouh's environment, read again on every beat. Until the address and
the key are there no sync runs and nothing speaks of a library (`in_use`); once it was read, missing ones are said; without the secret every webhook is
refused and polling alone keeps it in step. In the containers they are the stack's settings file, and
`MEETING_LIBRARY_URL` is the library's public HTTPS address, which the core reaches directly (its `edge`
network). Rouh never reads the library's database, only this API, so the library can run on any server:
on 1 November 2026 it moved off the machine Rouh runs on, and only the address changed.

**When a meeting is read again.**
- A webhook is only a signal: it is checked (signature, a timestamp within five minutes, and a
  signature never seen before, or 401), and the meeting is queued. The meeting itself is always fetched.
- The revision guard: a revision at or below the one Synapse holds is never acted on.
- A meeting ready for the first time is read at once. One Synapse already holds is read only after ten
  minutes with no further change, so ten name fixes in a row are one update. A withdrawal is at once.
- Every ten minutes `/changes` is read from the last change seen, which catches a missed webhook.
- Every night at 03:30 on the owner's clock, after the 01:00 dream, every meeting's
  revision is compared with Synapse's, and any that differ are queued.
- The first time, every meeting the library holds is read (the backfill), on the queue's backfill lane.

**What is kept.** One item per meeting, kind `meeting`, key `meeting:<id>`. Its text is the title, the
date, who took part, the category, and the library's own summary, decisions and action items, as they
are: Synapse never extracts them again. That item gets the usual single X-ray call. The transcript is
passages of their own (`part` 'transcript', migration 0110), one or more speaker turns each, cut by the
time they cover and never by their words, so an edit moves no boundary; each keeps its segment ids,
first and last millisecond and speakers, and the sha256 of its words. They are embedded and found by
their words, Bulgarian word forms too, and never X-rayed one by one. On an edit only passages whose hash
changed are embedded again, and the ones gone are deleted. The X-ray runs again only when the meeting's
own text changed (summary, decisions, action items, participants, title, date or category).

**Links.** The meeting to its calendar event (`recorded`), by the event's id, or by the meeting link and
start time; to the people who took part (`attended`) or were invited (`invited`), by address; to a
speaker (`spoke`) only once the library says that speaker is confirmed, so a renamed speaker's old link
goes and the new one comes.

**Readers, the part that matters most.** The owner of Master reads every meeting. Anyone else
reads one only when their address is among the meeting's readers in the library; the library's own
administrator rights are never carried over. A change of readers changes the item, every passage (the
`can_read` they copy from it), the topics it named and the layers built from it, in the same update.
Sensitivity comes from the category: hiring is private, anything about health is special, and the rest
is normal unless the X-ray says higher.

**Withdrawn** means the item, its passages and everything derived from them are deleted the way
Synapse deletes (`ingest.delete`): X-ray, layers, links, indexes and logged prompts.

Rouh's chat reads meetings with two tools of its own, `meeting_search` and `meeting_read`, held to the
same readers; and the Synapse lab shows every update in Activity and the sync's state on its homepage.

**Where each part is.** This file is the sync's one entry: its settings, reaching the library, its rows, the
storing, updating and withdrawing of a meeting, the beat, and the health. Hearing that a meeting changed is
`meeting_intake.py`, reading one meeting out of what the library sends `meeting_content.py`, its readers and links
`meeting_people_links.py`, and the chat's two tools `meeting_search.py`. Every name of theirs is here too, which is
how the rest of Rouh calls it.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

from .. import db
from ..db import Json
from .meeting_content import (  # noqa: F401
    _clock, _email_of, _flag, _lines, _name_of, _participants, _readers, _said_when, _segments, _speakers,
    _summary, head_text, normalise, sensitivity_of, speaker_name, transcript_passages,
)
from .meeting_intake import (  # noqa: F401
    _first_time, _header, _moment_of, _stored, backfill, check, check_due, hear, owner_zone, poll, poll_due,
    queue_now, receive, verify,
)
from .meeting_people_links import (  # noqa: F401
    MADE_BY, MEETING_LINKS, _event_for, _met, _speaker_person, derived_readers, links_for, people_readers,
    reader_ids, relink,
)
from .meeting_search import (  # noqa: F401
    NOBODY, READ_CHARS, TOOLS, TSQUERY, _datasets_for, _find_meeting, _meeting_line, _visible_seen, _who,
    declare, principals_for, prompt_line, search_meetings, tool_read, tool_search, visible,
)

log = logging.getLogger("rouh.synapse.meetings")

SOURCE = "meeting-library"
#: The part a meeting's transcript passages are (migration 0110).
PART = "transcript"
NAMES = ("MEETING_LIBRARY_URL", "MEETING_LIBRARY_KEY", "MEETING_LIBRARY_WEBHOOK_SECRET")
ENV_FILE = "/etc/rouh/meeting-library.env"
#: How often `/changes` is read when nothing else wakes the sync (seconds).
POLL_SECONDS = float(os.environ.get("SYNAPSE_MEETINGS_POLL_SECONDS") or 600)
#: How long a meeting Synapse already holds must go unchanged before it is read again (seconds).
QUIET_SECONDS = float(os.environ.get("SYNAPSE_MEETINGS_QUIET_SECONDS") or 600)
#: How often the queue is looked at for meetings that are due (seconds).
BEAT_SECONDS = float(os.environ.get("SYNAPSE_MEETINGS_BEAT_SECONDS") or 20)
#: A webhook's timestamp may be this far from now, either way (seconds).
SKEW_SECONDS = 300
#: The signatures of webhooks taken are kept this long, so one sent again is refused.
HOOK_KEEP_DAYS = 30
#: The nightly check, on the owner's clock, after the 01:00 dream (`dreaming.AT`).
CHECK_AT = (3, 30)
#: Meetings are said in their text on one clock, the installation's own (`clock.DEFAULT`,
#: `ROUH_DEFAULT_ZONE`), which is also whose clock the nightly check is on when the owner's is not
#: known. It was Sofia, written here, until 20 October 2026; the live machine's setting says Sofia.


def _zone() -> ZoneInfo:
    from ... import clock

    return clock.DEFAULT


#: Which account's Master keeps the library: the installation's first account unless
#: `SYNAPSE_MEETINGS_USER` names another.
OWNER_USER = os.environ.get("SYNAPSE_MEETINGS_USER") or "1"
PAGE = 200
#: Meetings read again per pass, before the loop looks round again.
PER_BEAT = 25
#: A transcript passage covers about this much time; a speaker's turn longer than it is cut at a segment.
WINDOW_MS = 120_000
#: ... and never more than this many words, however fast they spoke.
MOST_WORDS = 450
#: How many lines of what happened lately the lab shows.
RECENT = 30

_started = False
_start_lock = threading.Lock()
_wake = threading.Event()


def key_of(meeting_id) -> str:
    return f"meeting:{meeting_id}"


# ---------------------------------------------------------------------------------------------
# settings: the file, or Rouh's environment
# ---------------------------------------------------------------------------------------------

def _env_file() -> str:
    return os.environ.get("MEETING_LIBRARY_ENV_FILE") or ENV_FILE


def _read_env_file(path: str) -> dict:
    out: dict = {}
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                name, value = line.split("=", 1)
                name = name.strip().removeprefix("export ").strip()
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                out[name] = value
    except OSError:
        return {}
    return out


def settings() -> dict:
    """The library's address, key and webhook secret, and which are missing. Never logged or shown."""
    path = _env_file()
    filed = _read_env_file(path)
    got = {n: (os.environ.get(n) or filed.get(n) or "").strip() for n in NAMES}
    url = got["MEETING_LIBRARY_URL"].rstrip("/")
    url = re.sub(r"/api/v1$", "", url)
    return {"url": url, "key": got["MEETING_LIBRARY_KEY"], "secret": got["MEETING_LIBRARY_WEBHOOK_SECRET"],
            "missing": [n for n in NAMES if not got[n]], "file": path, "file_exists": os.path.exists(path)}


def set_up(cfg: dict | None = None) -> bool:
    """Whether this Rouh has a meeting library: its address and key are there."""
    cfg = cfg or settings()
    return bool(cfg["url"] and cfg["key"])


def in_use(row: dict | None = None, cfg: dict | None = None) -> bool:
    """Whether a meeting library is part of this Rouh: set up now, or read before, by the Master's sync `row`, so
    settings that go missing are still said. A meeting library is its owner's own software and no part of Rouh
    (Petar, 22 December 2026): a Rouh without one never tries it, reports on it, or asks for it to be set up."""
    if row and (row.get("last_poll_ok_at") or row.get("backfill_state") == "done"):
        return True
    return set_up(cfg)


def off_words(cfg: dict | None = None) -> str:
    """Why the sync is waiting, in a sentence, or "" when it can run."""
    cfg = cfg or settings()
    if set_up(cfg):
        return ""
    where = (f"{cfg['file']} does not exist yet" if not cfg["file_exists"] else
             f"{cfg['file']} does not have {' or '.join(n for n in cfg['missing'] if n != NAMES[2])}")
    return (f"The meeting library is not set up: {where}, and Settings has none either. The owner sets its "
            "address and key in Anatomy, Connections, Keys, Meeting library; the sync is on and waiting and "
            "starts by itself once they are there.")


def where(cfg: dict | None = None) -> str:
    """The library's host, for the lab: never its key."""
    cfg = cfg or settings()
    return urlsplit(cfg["url"]).netloc if cfg["url"] else ""


# ---------------------------------------------------------------------------------------------
# reaching the library
# ---------------------------------------------------------------------------------------------

class NotSetUp(RuntimeError):
    """The library's address or key is not on this server yet."""


class NotFound(RuntimeError):
    """The library says there is no such meeting for this key (404)."""


class Gone(RuntimeError):
    """The library says the meeting is gone (410)."""


def _get(path: str, params: dict | None = None) -> dict:
    import httpx

    cfg = settings()
    if not cfg["url"] or not cfg["key"]:
        raise NotSetUp(off_words(cfg))
    r = httpx.get(cfg["url"] + path, params=params or None, timeout=30,
                  headers={"Authorization": f"Bearer {cfg['key']}", "Accept": "application/json"})
    if r.status_code == 404:
        raise NotFound(f"the library has no {path} for this key (404)")
    if r.status_code == 410:
        raise Gone(f"the library says {path} is gone (410)")
    if r.status_code >= 400:
        raise RuntimeError(f"the library answered {r.status_code} to {path}: {r.text[:200]}")
    got = r.json()
    if not isinstance(got, dict):
        raise RuntimeError(f"the library answered {path} with something that is not an object")
    return got


def read_changes(since: int, limit: int = PAGE) -> dict:
    return _get("/api/v1/changes", {"since": int(since), "limit": int(limit)})


def fetch(meeting_id) -> dict:
    return _get(f"/api/v1/meetings/{quote(str(meeting_id), safe='')}")


def listing(offset: int, limit: int = PAGE) -> dict:
    return _get("/api/v1/meetings", {"limit": int(limit), "offset": int(offset), "scope": "all"})


# ---------------------------------------------------------------------------------------------
# rows
# ---------------------------------------------------------------------------------------------

def ready() -> bool:
    return bool(db.value("SELECT to_regclass('synapse.meeting_sync') IS NOT NULL"))


def ensure() -> list[dict]:
    """The Masters that keep the library: the owner's (`OWNER_USER`), given its row once a library is set up.
    None on a Rouh with no library, whatever row an earlier version made there."""
    if not ready():
        return []
    cfg = settings()
    if set_up(cfg) and db.value("SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'synapse' "
                "AND table_name = 'dataset' AND column_name = 'master')"):
        db.run("INSERT INTO synapse.meeting_sync (dataset_id) SELECT id FROM synapse.dataset WHERE master "
               "AND user_id = %s ON CONFLICT DO NOTHING", (OWNER_USER,))
    return [r for r in db.rows("SELECT * FROM synapse.meeting_sync WHERE enabled ORDER BY added_at") if in_use(r, cfg)]


def row_of(ds_id: str) -> dict | None:
    return db.row("SELECT * FROM synapse.meeting_sync WHERE dataset_id = %s", (str(ds_id),))


def _set(ds_id: str, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = %s" for k in fields)
    db.run(f"UPDATE synapse.meeting_sync SET {cols}, updated_at = now() WHERE dataset_id = %s",
           [Json(v) if isinstance(v, (dict, list)) else v for v in fields.values()] + [str(ds_id)])


def _count(ds_id: str, what: str, n: int = 1) -> None:
    db.run("UPDATE synapse.meeting_sync SET counts = jsonb_set(counts, ARRAY[%s], to_jsonb(coalesce((counts->>%s)::int, "
           "0) + %s)) WHERE dataset_id = %s", (what, what, int(n), str(ds_id)))


def _said(ds_id: str, line: str, **data) -> None:
    """One line of what happened lately, newest first, for the lab."""
    entry = {"at": _now().isoformat(), "said": line, **data}
    db.run("UPDATE synapse.meeting_sync SET recent = (SELECT coalesce(jsonb_agg(e ORDER BY n), '[]'::jsonb) FROM "
           "jsonb_array_elements(jsonb_build_array(%s::jsonb) || recent) WITH ORDINALITY AS x(e, n) WHERE n <= %s) "
           "WHERE dataset_id = %s", (Json(entry), RECENT, str(ds_id)))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _when(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    with contextlib.suppress(ValueError, TypeError):
        got = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return got if got.tzinfo else got.replace(tzinfo=timezone.utc)
    return None


def _int(value) -> int | None:
    try:
        return int(value) if value is not None and str(value).strip() != "" else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------------------------
# a meeting's transcript, kept as passages
# ---------------------------------------------------------------------------------------------


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_transcript(ds: dict, item_id: str, mm: dict) -> dict:
    """The transcript's passages, by their hash: kept as they are when their words are the same (their
    vectors kept), written new when they changed, deleted when they are gone. Never their words in the
    record, which a deletion would have to find again."""
    from .. import text as tx

    new = transcript_passages(mm)
    names = " ".join(dict.fromkeys(speaker_name(mm, label) for label in mm["speakers"]))
    extra = " ".join(x for x in (tx.other_alphabet(names), tx.other_alphabet(mm["title"])) if x)
    old = db.rows("SELECT id, seq, sha256 FROM synapse.passage WHERE dataset_id = %s AND item_id = %s AND part = %s "
                  "ORDER BY seq", (str(ds["id"]), item_id, PART))
    by_sha: dict[str, list[dict]] = {}
    for r in old:
        by_sha.setdefault(r["sha256"], []).append(r)
    keep, add = [], []
    for n, p in enumerate(new, start=1):
        sha = _sha(p["text"])
        if by_sha.get(sha):
            keep.append((by_sha[sha].pop(0)["id"], n, p, sha))
        else:
            add.append((n, p, sha))
    gone = [r["id"] for rows in by_sha.values() for r in rows]
    meta = lambda p: {"segments": p["segments"], "start_ms": p["start_ms"], "end_ms": p["end_ms"],  # noqa: E731
                      "speakers": p["speakers"]}
    with db.atomic():
        if gone:
            db.run("DELETE FROM synapse.passage WHERE id = ANY(%s)", (gone,))
        if keep:
            # Out of the way first, so a kept passage's new number never meets another's old one.
            db.run("UPDATE synapse.passage SET seq = seq + 1000000 WHERE id = ANY(%s)", ([k[0] for k in keep],))
        if add:
            db.run("INSERT INTO synapse.passage (dataset_id, item_id, part, seq, text, sha256, meta, words) "
                   "SELECT %s, %s, %s, n, t, h, m::jsonb, to_tsvector('english', t) || to_tsvector('synapse.bg', t) || "
                   "to_tsvector('simple', t || ' ' || %s) FROM unnest(%s::int[], %s::text[], %s::text[], %s::text[]) "
                   "AS x(n, t, h, m)",
                   (str(ds["id"]), item_id, PART, extra, [a[0] for a in add], [a[1]["text"] for a in add],
                    [a[2] for a in add], [json.dumps(meta(a[1])) for a in add]))
        for pid, n, p, _sha_ in keep:
            db.run("UPDATE synapse.passage SET seq = %s, meta = %s::jsonb WHERE id = %s", (n, Json(meta(p)), pid))
    return {"passages": len(new), "kept": len(keep), "new": len(add), "deleted": len(gone),
            "segments": len(mm["segments"]),
            "changed_passages": [{"seq": a[0], "segments": a[1]["segments"][:6],
                                  "from": _clock(a[1]["start_ms"]), "to": _clock(a[1]["end_ms"])} for a in add][:40]}


# ---------------------------------------------------------------------------------------------
# storing, updating and withdrawing one meeting
# ---------------------------------------------------------------------------------------------

def _meta_of(mm: dict, cfg: dict) -> dict:
    keep = {k: v for k, v in mm.items() if k not in ("segments",)}
    keep["page"] = f"{cfg['url']}/meetings/{quote(mm['id'], safe='')}" if cfg.get("url") else ""
    keep["head_sha"] = _sha(head_text(mm))
    keep["segments"] = len(mm["segments"])
    # Stored last, once the whole update is in: an update cut off half way is read again.
    keep["revision"] = None
    return keep


def _payload(ds: dict, mm: dict, cfg: dict) -> tuple[dict, str]:
    sens, sens_why = sensitivity_of(mm["category"])
    start, end = _when(mm["started_at"]), _when(mm["ended_at"])
    out = {"kind": "meeting", "title": mm["title"][:300], "text": head_text(mm), "source": SOURCE,
           "source_key": key_of(mm["id"]), "said_at": start.isoformat() if start else None,
           "meeting": _meta_of(mm, cfg), "readers": reader_ids(ds, mm), "sensitivity": sens,
           "attendees": [p["email"] for p in mm["participants"] if p["took_part"] and p["email"]]}
    if start:
        out["start"] = start.isoformat()
    if end:
        out["end"] = end.isoformat()
    return out, sens_why


def _finish_meta(ds: dict, item_id: str, mm: dict) -> None:
    db.run("UPDATE synapse.item SET meta = jsonb_set(meta, '{meeting,revision}', to_jsonb(%s::int)) || "
           "jsonb_build_object('meeting_synced_at', now()) WHERE dataset_id = %s AND id = %s",
           (mm["revision"] or 0, str(ds["id"]), item_id))


def _step_meeting(st, mm: dict, readers: list[str], sens: str, sens_why: str, cfg: dict) -> None:
    from .. import people

    st.data.update({"meeting": mm["id"], "revision": mm["revision"], "state": mm["state"], "library": where(cfg),
                    "title": mm["title"], "started_at": mm["started_at"], "category": mm["category"],
                    "participants": [{k: p[k] for k in ("name", "email", "outside", "took_part")}
                                     for p in mm["participants"]],
                    "readers": [people.name_of(r) for r in readers], "reader_addresses": mm["readers"],
                    "library_admins_can_read": mm["admins_can_read"],
                    "sensitivity": sens, "sensitivity_why": sens_why,
                    "speakers": {k: v for k, v in mm["speakers"].items()},
                    "note": "Taken as the library has it: the summary, decisions and action items are the library's "
                            "own and are never extracted again. Readers are the owner of Master and the addresses the library "
                            "lists; the library's administrators are not readers here."})


def store_new(ds: dict, mm: dict, *, lane: str, cfg: dict) -> dict:
    from .. import ingest
    from ..trace import Trace

    payload, sens_why = _payload(ds, mm, cfg)
    got = ingest.store(ds, payload, by="meeting library", lane=lane, hold=True)
    if not got.get("ok"):
        raise RuntimeError(got.get("why") or "it could not be stored")
    item_id = str(got["item"])
    trace = Trace(str(ds["id"]), "store", "", trace_id=got["trace"])
    try:
        with trace.step("meeting", "The meeting, as the library has it") as st:
            _step_meeting(st, mm, payload["readers"], payload["sensitivity"], sens_why, cfg)
        with trace.step("transcript", "The transcript as passages, by speaker turn and time; embedded, never "
                                      "X-rayed one by one") as st:
            changed = write_transcript(ds, item_id, mm)
            st.data.update(changed)
        with trace.step("people", "The people it names, readable only by readers of the meetings naming them") as st:
            st.data["readers_set_for"] = people_readers(ds, _met(ds, item_id))
        _finish_meta(ds, item_id, mm)
        trace.set_title(f"Meeting {mm['id']}, revision {mm['revision']}: {mm['title']} "
                        f"({changed['new']} transcript passages)")
    finally:
        db.run("UPDATE synapse.trace SET status = 'queued' WHERE id = %s", (trace.id,))
        ingest.release(got.get("job"))
    _count(ds["id"], "stored")
    _said(ds["id"], f"Meeting {mm['id']}: revision {mm['revision']} stored, {changed['passages']} transcript passages.",
          meeting=mm["id"], revision=mm["revision"], kind="stored", trace=str(trace.id))
    return {"stored": item_id, "trace": str(trace.id), **{k: changed[k] for k in ("passages", "new")}}


def update(ds: dict, have: dict, mm: dict, *, cfg: dict) -> dict:
    """A meeting Synapse holds, made what the library has now. The X-ray again only when its own text changed;
    the transcript's passages by their hash; readers, sensitivity and links as the library says."""
    from .. import datasets, ingest
    from ..trace import Trace

    item_id = have["id"]
    item = ingest.get_item(str(ds["id"]), item_id)
    old = (item.get("meta") or {}).get("meeting") or {}
    payload, sens_why = _payload(ds, mm, cfg)
    readers_before = set(ingest.readers_of(str(ds["id"]), item_id))
    readers_now = set(payload["readers"])
    met_before = _met(ds, item_id)
    head_changed = (payload["text"] != item["raw"] or payload["title"] != item["title"]
                    or _when(payload["said_at"]) != _when(item.get("said_at")))
    sens_changed = (old.get("category") or "") != mm["category"]
    job = None
    if head_changed:
        changes = {k: payload[k] for k in ("text", "title", "said_at", "meeting", "start", "end", "attendees")
                   if k in payload}
        changes["readers"] = payload["readers"]
        if sens_changed:
            # Only a new category gives a new level: a level the X-ray raised it to is not taken back.
            changes["sensitivity"] = payload["sensitivity"]
        got = ingest.edit(ds, item_id, changes, by="meeting library", hold=True)
        if not got.get("ok"):
            raise RuntimeError(got.get("why") or "it could not be edited")
        trace = Trace(str(ds["id"]), "edit", "", trace_id=got["trace"])
        job = got.get("job")
    else:
        trace = Trace(str(ds["id"]), "edit", f"Meeting {mm['id']}", by="meeting library", item_id=item_id)
    try:
        with trace.step("meeting", "The meeting, as the library has it now" + (
                "; its own text changed, so its X-ray is made again" if head_changed else
                "; its own text is the same, so its X-ray is kept")) as st:
            _step_meeting(st, mm, payload["readers"], payload["sensitivity"], sens_why, cfg)
            st.data.update({"revision_before": old.get("revision"), "text_changed": head_changed,
                            "readers_changed": readers_before != readers_now,
                            "sensitivity_given": payload["sensitivity"] if (sens_changed or head_changed) else None})
            if not head_changed:
                # One update: the meta, the readers and the level together, so every passage follows at once.
                with db.atomic():
                    meta = dict(item.get("meta") or {})
                    meta["meeting"] = payload["meeting"]
                    meta["attendees"] = payload["attendees"]
                    db.run("UPDATE synapse.item SET meta = %s::jsonb, updated_at = now() WHERE id = %s",
                           (Json(meta), item_id))
                    if readers_before != readers_now:
                        ingest.set_readers(str(ds["id"]), item_id, payload["readers"])
                    if sens_changed:
                        why = dict(item.get("sensitivity_why") or {})
                        why.update({"given": payload["sensitivity"], "code": sens_why})
                        db.run("UPDATE synapse.item SET sensitivity = %s, sensitivity_why = %s::jsonb WHERE id = %s",
                               (payload["sensitivity"], Json(why), item_id))
        with trace.step("transcript", "The transcript's passages, by their hash: only changed ones written and "
                                      "embedded again") as st:
            changed = write_transcript(ds, item_id, mm)
            st.data.update(changed)
        with trace.step("meeting_links", "Its calendar event, who took part, and its confirmed speakers") as st:
            st.data.update(relink(ds, item_id))
            st.data["people_readers_set_for"] = people_readers(ds, met_before | _met(ds, item_id))
        if readers_before != readers_now or sens_changed:
            with trace.step("meeting_readers", "Readers changed: the item, every passage and what was made from it") as st:
                st.data.update({"added": len(readers_now - readers_before), "removed": len(readers_before - readers_now),
                                **derived_readers(ds, item_id, readers_before - readers_now)})
        if not head_changed and changed["new"]:
            with trace.step("embedding", "The new and changed passages embedded; the rest keep their vectors") as st:
                st.data.update(ingest.embed_item(ds, item_id, datasets.settings(ds), trace, datasets.owner_of(ds)))
        _finish_meta(ds, item_id, mm)
        title = (f"Meeting {mm['id']}, revision {mm['revision']}: {mm['title']} ({changed['new']} passages changed"
                 + (", X-ray again" if head_changed else "") + ")")
        trace.set_title(title)
    finally:
        if job:
            db.run("UPDATE synapse.trace SET status = 'queued' WHERE id = %s", (trace.id,))
            ingest.release(job)
    if not job:
        trace.finish("done", meeting=mm["id"], revision=mm["revision"], passages_changed=changed["new"],
                     passages_deleted=changed["deleted"])
    _count(ds["id"], "updated")
    _said(ds["id"], f"Meeting {mm['id']}: revision {mm['revision']} in, {changed['new']} passages changed, "
                    f"{changed['deleted']} gone" + (", X-ray again" if head_changed else "") +
                    (", readers changed" if readers_before != readers_now else "") + ".",
          meeting=mm["id"], revision=mm["revision"], kind="updated", trace=str(trace.id))
    return {"updated": item_id, "trace": str(trace.id), "xray_again": head_changed, **{
        k: changed[k] for k in ("passages", "new", "deleted", "kept")}}


def withdraw(ds: dict, have: dict, meeting_id: str, revision: int | None) -> dict:
    """Withdrawn in the library: deleted here with everything made from it (`ingest.delete`). Its key is freed,
    so a meeting the library brings back is stored again."""
    from .. import ingest
    from ..trace import Trace

    met = _met(ds, have["id"])
    got = ingest.delete(ds, have["id"], by="meeting library")
    # Its people: readable now only by readers of the meetings that still name them.
    people_now = people_readers(ds, met)
    db.run("UPDATE synapse.item SET source_key = source_key || '#gone-' || floor(extract(epoch FROM now())) "
           "WHERE dataset_id = %s AND id = %s", (str(ds["id"]), have["id"]))
    if got.get("trace"):
        trace = Trace(str(ds["id"]), "delete", "", trace_id=got["trace"])
        with trace.step("meeting", "Withdrawn in the library") as st:
            st.data.update({"meeting": meeting_id, "revision": revision, "people_readers_set_for": people_now,
                            "note": "Deleted the way Synapse deletes: the item, its transcript passages, X-ray, "
                                    "links, layers, indexes and logged prompts. Its key is freed."})
        trace.set_title(f"Meeting {meeting_id}, revision {revision}: withdrawn, deleted")
        trace.finish("done")
    _count(ds["id"], "withdrawn")
    _said(ds["id"], f"Meeting {meeting_id}: withdrawn in the library (revision {revision}), deleted here with "
                    "everything made from it.", meeting=meeting_id, revision=revision, kind="withdrawn",
          trace=str(got.get("trace") or ""))
    return {"withdrawn": have["id"], "trace": got.get("trace")}


def process_one(ds: dict, q: dict) -> dict:
    """One queued meeting: fetched, guarded by its revision, and stored, updated or deleted."""
    cfg = settings()
    mid = str(q["meeting_id"])
    try:
        raw = fetch(mid)
    except Gone:
        raw = {"id": mid, "state": "withdrawn", "revision": q.get("revision")}
    except NotFound:
        if q.get("state") not in ("withdrawn", "missing"):
            raise
        raw = {"id": mid, "state": "withdrawn", "revision": q.get("revision")}
    mm = normalise({**raw, "id": raw.get("id") or mid})
    mm["id"] = mid
    have = _stored(str(ds["id"]), mid)
    out: dict
    if have and have["kept_out"]:
        out = {"skipped": "kept out: deleted in Synapse by a person"}
    elif mm["revision"] is not None and have and have["revision"] is not None and mm["revision"] <= have["revision"]:
        _count(ds["id"], "old_ignored")
        out = {"skipped": f"revision {mm['revision']} is not newer than the {have['revision']} Synapse has"}
    elif mm["state"] == "withdrawn":
        out = withdraw(ds, have, mid, mm["revision"]) if have else {"skipped": "withdrawn, and never kept here"}
    elif mm["state"] != "ready":
        out = {"skipped": f"the library says it is {mm['state'] or 'not ready'}"}
    elif have is None:
        out = store_new(ds, mm, lane="backfill" if q.get("heard_by") == "backfill" else "live", cfg=cfg)
    else:
        out = update(ds, have, mm, cfg=cfg)
    # Done with what was heard up to this revision; a newer one heard meanwhile stays queued, with its own wait.
    left = db.value("DELETE FROM synapse.meeting_queue WHERE dataset_id = %s AND meeting_id = %s AND "
                    "(revision IS NULL OR %s::int IS NULL OR revision <= %s::int) RETURNING 1",
                    (str(ds["id"]), mid, mm["revision"], mm["revision"]))
    if not left:
        db.run("UPDATE synapse.meeting_queue SET due_at = greatest(due_at, now() + interval '1 minute'), "
               "tries = tries + 1, error = %s WHERE dataset_id = %s AND meeting_id = %s",
               (f"the library still gave revision {mm['revision']}", str(ds["id"]), mid))
    return out


def process_due(ds: dict, most: int = PER_BEAT) -> dict:
    done, failed = 0, 0
    for q in db.rows("SELECT * FROM synapse.meeting_queue WHERE dataset_id = %s AND due_at <= now() "
                     "ORDER BY due_at, meeting_id LIMIT %s", (str(ds["id"]), int(most))):
        try:
            process_one(ds, q)
            done += 1
        except NotSetUp:
            raise
        except Exception as exc:  # noqa: BLE001 - one meeting never stops the others; tried again later
            log.warning("Synapse meetings: meeting %s not read: %s", q["meeting_id"], exc)
            failed += 1
            tries = int(q.get("tries") or 0) + 1
            db.run("UPDATE synapse.meeting_queue SET tries = %s, error = %s, due_at = now() + make_interval(secs => %s) "
                   "WHERE dataset_id = %s AND meeting_id = %s",
                   (tries, f"{type(exc).__name__}: {exc}"[:500], min(3600, 60 * 2 ** min(tries, 6)),
                    str(ds["id"]), q["meeting_id"]))
            _said(ds["id"], f"Meeting {q['meeting_id']}: not read ({type(exc).__name__}: {str(exc)[:160]}); tried again "
                            "later.", meeting=q["meeting_id"], kind="failed")
    more = bool(db.value("SELECT 1 FROM synapse.meeting_queue WHERE dataset_id = %s AND due_at <= now() LIMIT 1",
                         (str(ds["id"]),)))
    return {"done": done, "failed": failed, "more": more}


# ---------------------------------------------------------------------------------------------
# the beat
# ---------------------------------------------------------------------------------------------

def beat_one(ds: dict, row: dict, *, force_poll: bool = False) -> dict:
    """One Master's turn: the backfill or a poll when due, the night's check, and the meetings due."""
    name = f"synapse.meetings:{ds['id']}"
    if not db.value("SELECT pg_try_advisory_lock(hashtext(%s))", (name,)):
        return {"busy": True}
    out: dict = {}
    try:
        cfg = settings()
        why = off_words(cfg)
        if why:
            if row.get("error") != why:
                _set(ds["id"], error=why)
            return {"off": why}
        try:
            if row.get("backfill_state") != "done":
                out["backfill"] = backfill(ds, row)
            elif force_poll or poll_due(row):
                out["poll"] = poll(ds, row)
            now_row = row_of(ds["id"]) or row
            if check_due(ds, now_row):
                out["check"] = check(ds)
            out["queue"] = process_due(ds)
            if out["queue"]:
                # A meeting takes its calendar event's silos, or the meetings' rule (`rouh/silos.py`).
                from ... import silos
                silos.fill(ds, ("meetings",))
        except Exception as exc:  # noqa: BLE001 - said in the lab, and tried again next beat
            log.warning("Synapse meetings: the library could not be read: %s", exc)
            db.run("UPDATE synapse.meeting_sync SET failures = failures + 1, error = %s, updated_at = now() "
                   "WHERE dataset_id = %s", (f"{type(exc).__name__}: {exc}"[:500], str(ds["id"])))
            out["error"] = str(exc)
        return out
    finally:
        db.run("SELECT pg_advisory_unlock(hashtext(%s))", (name,))


def beat() -> bool:
    """Every Master's turn; True when there is more due at once."""
    from .. import datasets

    more = False
    for row in ensure():
        ds = datasets.by_id(row["dataset_id"])
        if ds is None:
            continue
        got = beat_one(ds, row)
        more = more or bool((got.get("queue") or {}).get("more"))
    return more


def wake() -> None:
    _wake.set()


def _loop() -> None:
    from django.db import connection

    time.sleep(10)
    while True:
        more = False
        try:
            if db.ready():
                more = beat()
        except Exception:  # noqa: BLE001 - the loop never dies
            log.exception("the Synapse meeting sync stumbled")
        finally:
            connection.close()
        if not more:
            _wake.wait(BEAT_SECONDS)
            _wake.clear()


def start() -> None:
    """The beat, once per process, on a thread of its own (`worker.start` starts it)."""
    global _started
    with _start_lock:
        if _started or os.environ.get("SYNAPSE_MEETINGS_SYNC", "1") == "0":
            return
        _started = True
    threading.Thread(target=_loop, name="synapse-meetings", daemon=True).start()


# ---------------------------------------------------------------------------------------------
# health, for the lab and the command
# ---------------------------------------------------------------------------------------------

def health(ds_id: str) -> dict | None:
    """The sync's state for the lab's homepage and `manage.py synapse_meetings status`."""
    if not ready():
        return None
    row = row_of(ds_id)
    cfg = settings()
    if row is None or not in_use(row, cfg):
        return None
    kept = db.row("SELECT count(*) AS meetings, count(*) FILTER (WHERE xray IS NOT NULL) AS read FROM synapse.item "
                  "WHERE dataset_id = %s AND source = %s AND deleted_at IS NULL", (str(ds_id), SOURCE)) or {}
    passages = db.row("SELECT count(*) AS n, count(vec) AS embedded FROM synapse.passage WHERE dataset_id = %s "
                      "AND part = %s", (str(ds_id), PART)) or {}
    queue = db.rows("SELECT q.meeting_id, q.revision, q.state, q.heard_by, q.due_at, q.tries, q.error, "
                    "(SELECT 1 FROM synapse.item i WHERE i.dataset_id = q.dataset_id AND i.source = %s AND "
                    " i.source_key = 'meeting:' || q.meeting_id AND i.deleted_at IS NULL) IS NOT NULL AS held "
                    "FROM synapse.meeting_queue q WHERE q.dataset_id = %s ORDER BY q.due_at LIMIT 200",
                    (SOURCE, str(ds_id)))
    cost = db.row("SELECT count(*) FILTER (WHERE kind = 'store') AS stores, coalesce(sum(cost_usd) FILTER (WHERE kind = "
                  "'store'), 0) AS store_cost, count(*) FILTER (WHERE kind = 'edit') AS edits, coalesce(sum(cost_usd) "
                  "FILTER (WHERE kind = 'edit'), 0) AS edit_cost FROM synapse.trace WHERE dataset_id = %s AND by = "
                  "'meeting library' AND status = 'done'", (str(ds_id),)) or {}
    behind = [q for q in queue if q["held"]]
    return {"on": not off_words(cfg), "why_off": off_words(cfg), "missing": cfg["missing"], "file": cfg["file"],
            "library": where(cfg), "webhook": "on" if cfg["secret"] else "off: no MEETING_LIBRARY_WEBHOOK_SECRET",
            "since_seq": row["since_seq"], "backfill_state": row["backfill_state"] or "not started",
            "backfill": row["backfill"], "backfill_done_at": row["backfill_done_at"],
            "last_poll_at": row["last_poll_at"], "last_poll_ok_at": row["last_poll_ok_at"],
            "last_event_at": row["last_event_at"], "last_check_at": row["last_check_at"],
            "check": row["check_result"], "error": row["error"], "counts": row["counts"], "recent": row["recent"],
            "meetings": kept.get("meetings") or 0, "read_by_model": kept.get("read") or 0,
            "passages": passages.get("n") or 0, "passages_embedded": passages.get("embedded") or 0,
            "queued": len(queue), "behind": len(behind), "new_waiting": len(queue) - len(behind),
            "in_sync": max(0, int(kept.get("meetings") or 0) - len(behind)),
            "failing": [{"meeting": q["meeting_id"], "error": q["error"]} for q in queue if q["error"]][:10],
            "next_due": queue[0]["due_at"] if queue else None,
            "cost": {"stores": cost.get("stores") or 0, "per_meeting": (float(cost.get("store_cost") or 0) /
                                                                        max(1, int(cost.get("stores") or 0))),
                     "stores_usd": float(cost.get("store_cost") or 0), "edits": cost.get("edits") or 0,
                     "edits_usd": float(cost.get("edit_cost") or 0)},
            "poll_seconds": POLL_SECONDS, "quiet_seconds": QUIET_SECONDS, "check_at": "%02d:%02d" % CHECK_AT}


__all__ = ["SOURCE", "PART", "beat", "beat_one", "check", "declare", "fetch", "health", "hear", "key_of",
           "links_for", "normalise", "poll", "process_due", "process_one", "prompt_line", "receive", "relink",
           "set_up", "settings", "start", "in_use", "transcript_passages", "verify", "visible", "wake", "write_transcript"]
