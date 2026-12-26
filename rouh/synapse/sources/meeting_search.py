"""Finding and reading a meeting from a chat: the two tools, and who may use them on what.

`principals_for` says whose questions these are: the owner reads every meeting, anybody else only those whose
readers hold their own address, and never across organisations. `search_meetings` finds meetings those people may
read, and `tool_search` and `tool_read` are what `meeting_search` and `meeting_read` answer. `declare` puts the
two tools in the registry, `visible` keeps them from a Rouh with no library, and `prompt_line` is their line in
the prompt.

Used by the tool registry (`rouh/tools.py`), `rouh/brain.py`, `rouh/meeting_brief.py` and `synapse/chat.py`, each
as `meetings.<name>`.

What a function here needs of the sync, its neighbours in this file included, it asks `meetings` for as it
runs. So a name put in place of one on `meetings` is the one used, and either module may be imported first.
"""
from __future__ import annotations

import contextlib
import re
import time

from .. import db


def _who():
    from ... import tenancy

    who = tenancy.speaker()
    if who is None:
        with contextlib.suppress(Exception):
            who = tenancy.Tenancy().only_person()
    return who


def _datasets_for(who) -> list[dict]:
    """The Masters keeping the library, in the asker's own organisation."""
    from .meetings import in_use, ready, settings

    if who is None or not ready():
        return []
    cfg = settings()
    rows = db.rows("SELECT s.last_poll_ok_at, s.backfill_state, d.* FROM synapse.meeting_sync s JOIN synapse.dataset d "
                   "ON d.id = s.dataset_id WHERE s.enabled AND d.org_id = %s ORDER BY s.added_at", (str(who.org_id),))
    return [r for r in rows if in_use(r, cfg)]


#: The library's two tools, offered only to somebody whose organisation keeps one (`visible`).
TOOLS = ("meeting_search", "meeting_read")
_visible_seen: dict[str, tuple[float, bool]] = {}


def visible(name: str) -> bool:
    """Whether a turn is offered this tool: always, unless it is one of the library's where there is none.
    Looked up at most every 30 s."""
    from .meetings import TOOLS, _datasets_for, log, _visible_seen, _who

    if name not in TOOLS:
        return True
    who = _who()
    org = str(getattr(who, "org_id", "") or "")
    seen = _visible_seen.get(org)
    if seen and time.time() - seen[0] < 30:
        return seen[1]
    try:
        got = bool(_datasets_for(who))
    except Exception:  # noqa: BLE001 - offered as before; the tool itself says when there is nothing to read
        log.exception("whether this Rouh has a meeting library could not be told")
        return True
    _visible_seen[org] = (time.time(), got)
    return got


def principals_for(ds: dict, who) -> list[str]:
    """Whose questions these are, as Master's people: the owner reads every meeting; anyone else only those
    whose readers hold their own address. Never 'everyone', and nothing for anyone not known by address."""
    from .. import datasets, people

    if who is None or str(who.org_id) != str(ds["org_id"]):
        return []
    if str(who.user_id) == str(ds["user_id"]):
        return [datasets.me(ds)]
    emails = {people.norm_email(who.email)} if getattr(who, "email", "") else set()
    with contextlib.suppress(Exception):
        from ...models.accounts import User

        u = User.objects.filter(id=who.user_id).first()
        if u is not None and u.email:
            emails.add(people.norm_email(u.email))
    out = []
    for e in sorted(x for x in emails if x):
        pid = people.find(people.home_id(ds), "email", e)
        if pid and pid not in out:
            out.append(str(pid))
    return out


#: Words of a question as a tsquery any of whose words may match: English, Bulgarian word forms and as written.
TSQUERY = ("(SELECT CASE WHEN numnode(plainto_tsquery('english', %s) || plainto_tsquery('synapse.bg', %s) || "
           "plainto_tsquery('simple', %s)) > 0 THEN replace((plainto_tsquery('english', %s) || "
           "plainto_tsquery('synapse.bg', %s) || plainto_tsquery('simple', %s))::text, '&', '|')::tsquery END AS w)")


def _meeting_line(it: dict) -> str:
    from .meetings import _when, _zone

    mm = (it.get("meta") or {}).get("meeting") or {}
    when = _when(mm.get("started_at") or it.get("said_at"))
    took = [p["name"] for p in mm.get("participants") or [] if p.get("took_part")]
    return (f"Meeting {mm.get('id')}: {it['title']}, {when.astimezone(_zone()).strftime('%a %d %b %Y %H:%M') if when else 'no date'}"
            + (f", {mm['category']}" if mm.get("category") else "")
            + (f"; took part: {', '.join(took[:8])}" if took else "")
            + (f"; {len(mm.get('decisions') or [])} decisions, {len(mm.get('action_items') or [])} action items"))


def search_meetings(ds: dict, principals: list[str], query: str, *, since=None, until=None, person: str = "",
                    limit: int = 8) -> list[dict]:
    """Meetings the asker may read, best match first: by their words, Bulgarian word forms too, in the
    meeting's own text and its transcript; with no words, the newest."""
    from .meetings import SOURCE, TSQUERY, _when

    if not principals:
        return []
    like = f"%{person.strip().lower()}%" if person and person.strip() else None
    since, until = _when(since), _when(until)
    cond = ("i.dataset_id = %s AND i.kind = 'meeting' AND i.source = %s AND i.deleted_at IS NULL "
            "AND i.can_read && %s::text[] AND (%s::timestamptz IS NULL OR i.said_at >= %s::timestamptz) "
            "AND (%s::timestamptz IS NULL OR i.said_at < %s::timestamptz) AND (%s::text IS NULL OR "
            "lower((i.meta->'meeting'->'participants')::text) LIKE %s OR lower((i.meta->'meeting'->'speakers')::text) "
            "LIKE %s)")
    cp = [str(ds["id"]), SOURCE, principals, since, since, until, until, like, like, like]
    if not (query or "").strip():
        return db.rows(f"SELECT i.id, i.title, i.said_at, i.meta, NULL::text AS best, 0 AS score FROM synapse.item i "
                       f"WHERE {cond} ORDER BY i.said_at DESC NULLS LAST LIMIT %s", cp + [int(limit)])
    return db.rows(
        f"WITH q AS {TSQUERY}, hits AS ("
        " SELECT p.item_id, p.part, p.seq, p.text, ts_rank_cd(p.words, q.w) AS r FROM synapse.passage p, q "
        " WHERE q.w IS NOT NULL AND p.dataset_id = %s AND p.kind = 'meeting' AND NOT p.from_xray "
        " AND p.can_read && %s::text[] AND p.words @@ q.w), "
        "best AS (SELECT DISTINCT ON (item_id) item_id, part, seq, text, r, sum(r) OVER (PARTITION BY item_id) AS "
        " total FROM hits ORDER BY item_id, r DESC) "
        f"SELECT i.id, i.title, i.said_at, i.meta, b.text AS best, b.part, b.seq, b.total AS score FROM best b JOIN "
        f"synapse.item i ON i.id = b.item_id WHERE {cond} ORDER BY b.total DESC, i.said_at DESC LIMIT %s",
        [query] * 6 + [str(ds["id"]), principals] + cp + [int(limit)])


def _find_meeting(ds: dict, principals: list[str], ref: str) -> dict | None:
    from .meetings import key_of, search_meetings

    ref = (ref or "").strip()
    if not ref or not principals:
        return None
    mid = re.sub(r"(?i)^meeting[: ]*", "", ref).strip()
    got = db.row("SELECT * FROM synapse.item i WHERE i.dataset_id = %s AND i.kind = 'meeting' AND i.deleted_at IS NULL "
                 "AND i.can_read && %s::text[] AND (i.source_key = %s OR i.id::text = %s OR i.id::text LIKE %s) LIMIT 1",
                 (str(ds["id"]), principals, key_of(mid), ref, ref + "%"))
    if got:
        return got
    if re.fullmatch(r"(?i)(meeting[: ]*)?\d+", ref):
        # Asked for by its number: that meeting, or none the asker may read; never another found by its words.
        return None
    found = search_meetings(ds, principals, ref, limit=1)
    if not found:
        found = db.rows("SELECT i.id FROM synapse.item i WHERE i.dataset_id = %s AND i.kind = 'meeting' AND "
                        "i.deleted_at IS NULL AND i.can_read && %s::text[] AND similarity(i.title, %s) > 0.2 "
                        "ORDER BY similarity(i.title, %s) DESC LIMIT 1", (str(ds["id"]), principals, ref, ref))
    if not found:
        return None
    return db.row("SELECT * FROM synapse.item WHERE dataset_id = %s AND id = %s", (str(ds["id"]), found[0]["id"]))


NOBODY = ("There is no meeting you can read here: the meeting library is not kept in a Synapse Master of your "
          "organisation, or none of its meetings lists your address among its readers.")


def tool_search(args, emit=None) -> str:
    """`meeting_search`: meetings the person may read, by what was said, decided or who was there."""
    from .meetings import NOBODY, PART, _datasets_for, _meeting_line, principals_for, search_meetings, _who

    who = _who()
    lines = []
    for ds in _datasets_for(who):
        principals = principals_for(ds, who)
        rows = search_meetings(ds, principals, str((args or {}).get("query") or ""), since=(args or {}).get("since"),
                               until=(args or {}).get("until"), person=str((args or {}).get("person") or ""),
                               limit=max(1, min(20, int((args or {}).get("limit") or 8))))
        for r in rows:
            line = "- " + _meeting_line(r)
            if r.get("best"):
                where_ = "transcript" if r.get("part") == PART else "summary"
                line += f"\n  best match ({where_}): " + " ".join(str(r["best"]).split())[:400]
            lines.append(line)
    if not lines:
        if not any(principals_for(ds, who) for ds in _datasets_for(who)):
            return NOBODY
        return "No meeting you can read matches that."
    return ("Meetings from the meeting library (read one whole with meeting_read and its number):\n"
            + "\n".join(lines))


#: What one meeting_read hands back of a transcript, at most (characters); `from` reads on.
READ_CHARS = 14_000


def tool_read(args, emit=None) -> str:
    """`meeting_read`: one meeting's summary, decisions, action items and transcript, by its number or by words."""
    from .meetings import (NOBODY, PART, READ_CHARS, _datasets_for, _find_meeting, _meeting_line, principals_for,
                           _who)

    args = args or {}
    who = _who()
    ref = str(args.get("meeting") or args.get("query") or "").strip()
    if not ref:
        return "Say which meeting: its number, or words to find it by."
    for ds in _datasets_for(who):
        principals = principals_for(ds, who)
        it = _find_meeting(ds, principals, ref)
        if not it:
            continue
        mm = (it.get("meta") or {}).get("meeting") or {}
        out = [_meeting_line(it)]
        if mm.get("page"):
            out.append(f"In the library: {mm['page']}")
        out.append("")
        out.append(it.get("raw") or "")
        what = str(args.get("part") or "all").lower()
        if what in ("all", "transcript"):
            start = max(1, int(args.get("from") or 1))
            rows = db.rows("SELECT seq, text FROM synapse.passage WHERE dataset_id = %s AND item_id = %s AND part = %s "
                           "AND seq >= %s AND can_read && %s::text[] ORDER BY seq",
                           (str(ds["id"]), it["id"], PART, start, principals))
            total = db.value("SELECT count(*) FROM synapse.passage WHERE dataset_id = %s AND item_id = %s AND part = %s",
                             (str(ds["id"]), it["id"], PART))
            out += ["", f"Transcript (passages {start} to {total}):" if rows else "Transcript: none kept."]
            used = 0
            for r in rows:
                if used + len(r["text"]) > READ_CHARS and used:
                    out.append(f"[... {total - r['seq'] + 1} more passages: meeting_read with from {r['seq']}]")
                    break
                out.append(r["text"])
                used += len(r["text"])
        return "\n".join(out)
    if not any(principals_for(ds, who) for ds in _datasets_for(who)):
        return NOBODY
    return "No meeting you can read matches that."


def declare(registry) -> None:
    from .meetings import tool_read, tool_search

    registry._own(
        "meeting_search",
        "Find meetings from the meeting library that the person may read: by what was said in "
        "them (the transcript, Bulgarian or English), what was decided or agreed, their title, or who was there. "
        "Gives each meeting's number, title, date, who took part, and the best matching passage. With no query, "
        "the newest. Read only: nothing here changes a meeting or sends a recap.",
        {"type": "object", "properties": {
            "query": {"type": "string", "description": "Words to find, as they might have been said or written."},
            "person": {"type": "string", "description": "Only meetings with this person, by name or address."},
            "since": {"type": "string", "description": "Only meetings from this date on, YYYY-MM-DD."},
            "until": {"type": "string", "description": "Only meetings before this date, YYYY-MM-DD."},
            "limit": {"type": "integer", "description": "How many, at most (8)."}}},
        tool_search, area="calendar",
        brief="Find meetings in the meeting library, by what was said or who was there")
    registry._own(
        "meeting_read",
        "Read one meeting from the meeting library: its summary, decisions and action items as the library has "
        "them, who took part, and its transcript with times and speakers. meeting is its number (from "
        "meeting_search) or words to find it by; part is all (the default), summary or transcript; from reads a "
        "long transcript on from that passage. Read only.",
        {"type": "object", "properties": {
            "meeting": {"type": "string"},
            "part": {"type": "string", "enum": ["all", "summary", "transcript"]},
            "from": {"type": "integer"}}, "required": ["meeting"]},
        tool_read, area="calendar",
        brief="One meeting: summary, decisions, action items, who took part")


def prompt_line() -> str:
    """One line for the prompt, when the person may read any meeting."""
    from .meetings import _datasets_for, principals_for, _who

    with contextlib.suppress(Exception):
        who = _who()
        if any(principals_for(ds, who) for ds in _datasets_for(who)):
            return ("Meetings: every meeting in the meeting library (recorded and transcribed) "
                    "that the person may read is kept in step. For anything about a meeting itself, what was said, "
                    "who said it, what was decided or who took on what, use meeting_search to find it and "
                    "meeting_read to read its transcript, decisions and action items, and quote them; use "
                    "synapse_query for questions that cross meetings with mail, tasks, calendar and notes. Both are "
                    "read only: never offer to change a meeting or send a recap from here.")
    return ""
