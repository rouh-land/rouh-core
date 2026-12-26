"""Who may read a meeting, and what a meeting is linked to.

`reader_ids` says who reads a meeting: the owner of Master, and the addresses the library lists, never its
administrators. `people_readers` keeps the people a meeting made readable only by readers of the meetings naming
them, and `derived_readers` carries a change of readers to the topics and layers made from it. `links_for` gives
a meeting's links from what the library said (its calendar event, who took part or was invited, its confirmed
speakers), and `relink` makes them again after a change.

Used by the storing in `meetings.py`, by `ingest.py` when an item's links are made and by `aka.py`; everything
here is also reached as `meetings.<name>`.

What a function here needs of the sync, its neighbours in this file included, it asks `meetings` for as it
runs. So a name put in place of one on `meetings` is the one used, and either module may be imported first.
"""
from __future__ import annotations

import contextlib
import re
from datetime import timedelta

from .. import db


def reader_ids(ds: dict, mm: dict) -> list[str]:
    """The owner, always; and each address among the meeting's readers, as Master's person for it. The library's
    administrators are not carried over: nobody reads a meeting here for being an administrator there."""
    from .. import datasets, people
    from .meetings import MADE_BY

    out = [datasets.me(ds)]
    named = {p["email"]: p["name"] for p in mm["participants"] if p["email"] and p["name"] != p["email"]}
    named.update({sp["email"]: sp["name"] for sp in mm["speakers"].values() if sp["email"] and sp["name"]
                  and sp["confirmed"]})
    for e in mm["readers"]:
        # With its name when the meeting says it, so a reader met here first is a person with a name; made
        # readable by the owner alone until `people_readers` works out who else may (the meetings' own readers).
        person = people.resolve(ds, f"{named[e]} <{e}>" if named.get(e) else e, readers=[out[0]],
                                made_by=MADE_BY)[0]
        if person and str(person["id"]) not in out:
            out.append(str(person["id"]))
    return out


#: What the people this sync meets first say made them (`people.create`'s made_by).
MADE_BY = "meeting library"


def _met(ds: dict, item_id: str) -> set[str]:
    """The people a meeting names: those it links to and its readers."""
    from .meetings import MEETING_LINKS

    return {str(r["id"]) for r in db.rows(
        "SELECT dst AS id FROM synapse.link WHERE dataset_id = %s AND src = %s AND type = ANY(%s) "
        "UNION SELECT principal::uuid FROM synapse.reader WHERE dataset_id = %s AND item_id = %s AND principal ~ "
        "'^[0-9a-f-]{36}$'", (str(ds["id"]), item_id, list(MEETING_LINKS), str(ds["id"]), item_id))}


def people_readers(ds: dict, pids) -> list[str]:
    """Who may read a person this sync made: the owner, and the readers of every meeting kept here that still names
    them. A meeting's people are words of the meeting, so nobody who may not read one of those meetings finds
    them, and when a meeting's readers change or it is withdrawn, its people change with it. A person met
    anywhere else first is not touched."""
    from .. import datasets, ingest, people
    from .meetings import MADE_BY, SOURCE

    me = datasets.me(ds)
    changed = []
    for pid in sorted({str(p) for p in pids if p}):
        person = db.row("SELECT id, title, meta FROM synapse.item WHERE dataset_id = %s AND id = %s AND kind = 'person' "
                        "AND deleted_at IS NULL", (people.home_id(ds), pid))
        if not person or (person.get("meta") or {}).get("made_by") != MADE_BY:
            continue
        want = {me} | {r["principal"] for r in db.rows(
            "SELECT DISTINCT r.principal FROM synapse.item i JOIN synapse.reader r ON r.dataset_id = i.dataset_id AND "
            "r.item_id = i.id WHERE i.dataset_id = %s AND i.source = %s AND i.deleted_at IS NULL AND (EXISTS ("
            "SELECT 1 FROM synapse.link l WHERE l.dataset_id = i.dataset_id AND l.src = i.id AND l.dst = %s) OR "
            "EXISTS (SELECT 1 FROM synapse.reader x WHERE x.dataset_id = i.dataset_id AND x.item_id = i.id AND "
            "x.principal = %s))", (str(ds["id"]), SOURCE, pid, pid))}
        if want != set(ingest.readers_of(people.home_id(ds), pid)):
            ingest.set_readers(people.home_id(ds), pid, sorted(want))
            changed.append(person["title"])
    return changed


def _event_for(ds: dict, mm: dict) -> tuple[dict | None, str]:
    from .meetings import _when

    ds_id = str(ds["id"])
    eid = mm.get("calendar_event_id") or ""
    if eid:
        got = db.row("SELECT * FROM synapse.item WHERE dataset_id = %s AND kind = 'event' AND source = 'gcal' AND "
                     "deleted_at IS NULL AND meta->'gcal'->>'event_id' = %s ORDER BY stored_at LIMIT 1", (ds_id, eid))
        if got:
            return got, f"the calendar event {eid}, by its id"
    uid = mm.get("ical_uid") or ""
    if uid:
        got = db.row("SELECT * FROM synapse.item WHERE dataset_id = %s AND kind = 'event' AND source = 'gcal' AND "
                     "deleted_at IS NULL AND meta->'gcal'->>'ical_uid' = %s ORDER BY stored_at LIMIT 1", (ds_id, uid))
        if got:
            return got, "the calendar event with its iCalendar UID"
    start = _when(mm.get("started_at"))
    link = (mm.get("link") or "").strip()
    if link and start is not None:
        code = re.sub(r"^https?://", "", link).split("?")[0].rstrip("/")
        got = db.row("SELECT * FROM synapse.item WHERE dataset_id = %s AND kind = 'event' AND source = 'gcal' AND "
                     "deleted_at IS NULL AND said_at BETWEEN %s AND %s AND (meta->'gcal'->>'meet' ILIKE %s OR raw "
                     "ILIKE %s) ORDER BY abs(extract(epoch FROM said_at - %s)) LIMIT 1",
                     (ds_id, start - timedelta(hours=2), start + timedelta(hours=2), f"%{code}%", f"%{code}%", start))
        if got:
            return got, f"the calendar event with the meeting link {code} near its start"
    return None, ""


def _speaker_person(ds: dict, sp: dict, item: dict) -> dict | None:
    from .. import ingest, people
    from .meetings import MADE_BY

    if sp.get("email"):
        return ingest.person_for(ds, f"{sp['name']} <{sp['email']}>" if sp.get("name") else sp["email"], item,
                                 readers=[item["owner"]], made_by=MADE_BY)[0]
    if sp.get("name"):
        pid = people.reader_id(ds, sp["name"], create_new=False)
        if pid and pid != people.EVERYONE:
            return people.get(people.home_id(ds), pid)
    return None


def links_for(ds: dict, item: dict) -> list[tuple[dict, str, str]]:
    """(the item linked to, the link's type, why) for a meeting, from what the library said (`ingest.code_links`)."""
    from .. import ingest
    from .meetings import MADE_BY, _event_for, _speaker_person

    mm = (item.get("meta") or {}).get("meeting") or {}
    out: list = []
    event, how = _event_for(ds, mm)
    if event:
        out.append((event, "recorded", f"the meeting recorded {how}"))
    for p in mm.get("participants") or []:
        if not p.get("email"):
            continue
        person = ingest.person_for(ds, f"{p['name']} <{p['email']}>" if p["name"] != p["email"] else p["email"],
                                   item, readers=[item["owner"]], made_by=MADE_BY)[0]
        if person:
            out.append((person, "attended" if p.get("took_part") else "invited",
                        "took part, by the library" if p.get("took_part") else "invited, by the library"))
    for label, sp in sorted((mm.get("speakers") or {}).items()):
        if not sp.get("confirmed"):
            continue
        person = _speaker_person(ds, sp, item)
        if person:
            out.append((person, "spoke", f"speaker {label}, confirmed in the library as {sp.get('name') or sp.get('email')}"))
    return out


MEETING_LINKS = ("recorded", "attended", "invited", "spoke")


def relink(ds: dict, item_id: str) -> dict:
    """A meeting's own links made again from what the library says now: a renamed speaker's old link goes
    and the new one comes. Only these four types; every other link is left as it is."""
    from .. import datasets, ingest, people
    from .meetings import MEETING_LINKS, links_for

    s = datasets.settings(ds)
    item = ingest.get_item(str(ds["id"]), item_id)
    before = {(r["type"], str(r["dst"])) for r in db.rows(
        "SELECT type, dst FROM synapse.link WHERE dataset_id = %s AND src = %s AND type = ANY(%s)",
        (str(ds["id"]), item_id, list(MEETING_LINKS)))}
    want = {}
    for dst, t, why in links_for(ds, item):
        want[(t, str(dst["id"]))] = (dst, why)
    for t, dst in before - set(want):
        db.run("DELETE FROM synapse.link WHERE dataset_id = %s AND src = %s AND dst = %s AND type = %s",
               (str(ds["id"]), item_id, dst, t))
    for (t, dst_id), (dst, why) in want.items():
        ingest.add_link(str(ds["id"]), item_id, dst_id, t, s.code_strength(t), origin="code", made_by="code", why=why)
    touched = {d for _t, d in before ^ set(want)}
    if touched:
        people.linked(ds, [d for d in touched if d])
    names = people.names([d for _t, d in set(want) | before])
    return {"links": [{"type": t, "to": names.get(d, d)} for t, d in sorted(want)],
            "added": [f"{t} {names.get(d, d)}" for t, d in sorted(set(want) - before)],
            "removed": [f"{t} {names.get(d, d)}" for t, d in sorted(before - set(want))]}


def derived_readers(ds: dict, item_id: str, removed: set[str]) -> dict:
    """After a meeting's readers changed: its passages follow by themselves (`can_read`, migration 0071),
    the topics it named lose whoever lost the meeting, and the layers built from it are made again,
    which works their readers out again (D55)."""
    from .. import datasets, ingest, layers, mapping

    out = {"passages": db.value("SELECT count(*) FROM synapse.passage WHERE dataset_id = %s AND item_id = %s",
                                (str(ds["id"]), item_id)),
           "passages_not_following": db.value(
               "SELECT count(*) FROM synapse.passage p JOIN synapse.item i ON i.dataset_id = p.dataset_id AND i.id = "
               "p.item_id WHERE p.dataset_id = %s AND p.item_id = %s AND p.can_read IS DISTINCT FROM i.can_read",
               (str(ds["id"]), item_id))}
    topics = []
    if removed:
        for t in db.rows("SELECT DISTINCT t.id, t.title FROM synapse.link l JOIN synapse.item t ON t.dataset_id = "
                         "l.dataset_id AND t.id = l.dst WHERE l.dataset_id = %s AND l.src = %s AND l.type = 'about' "
                         "AND t.kind = 'topic' AND t.deleted_at IS NULL", (str(ds["id"]), item_id)):
            had = set(ingest.readers_of(str(ds["id"]), t["id"]))
            left = sorted(had - removed) or [datasets.me(ds)]
            if set(left) != had:
                ingest.set_readers(str(ds["id"]), t["id"], left)
                topics.append(t["title"])
    out["topics"] = topics
    jobs = []
    for r in db.rows("SELECT DISTINCT l.src AS id FROM synapse.link l JOIN synapse.item i ON i.dataset_id = l.dataset_id "
                     "AND i.id = l.src WHERE l.dataset_id = %s AND l.dst = %s AND l.type = 'built_from' "
                     "AND i.deleted_at IS NULL", (str(ds["id"]), item_id)):
        jobs.append(layers.queue_rebuild(ds, r["id"], "the readers of a meeting it was built from changed"))
    out["layers"] = len(jobs)
    with contextlib.suppress(Exception):
        out["map"] = mapping.queue(ds, datasets.settings(ds), force=True)
    return out
