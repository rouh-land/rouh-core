"""One meeting of the meeting library, read out of what the library sends.

`normalise` turns the library's answer into the one shape the sync keeps (who took part, who may read it, its
speakers, summary, decisions, action items and segments), and makes nothing up. From that shape `head_text` is
the meeting item's own text, `sensitivity_of` its level by category, and `transcript_passages` its transcript cut
into passages by the clock. Nothing here reads or writes the database, or asks the library anything.

Used by the storing in `meetings.py`; everything here is also reached as `meetings.<name>`.

What a function here needs of the sync, its neighbours in this file included, it asks `meetings` for as it
runs. So a name put in place of one on `meetings` is the one used, and either module may be imported first.
"""
from __future__ import annotations

import re
from datetime import datetime


def _name_of(v) -> str:
    if isinstance(v, dict):
        return " ".join(str(v.get("name") or v.get("label") or v.get("email") or "").split())
    return " ".join(str(v or "").split())


def _email_of(v) -> str:
    if isinstance(v, dict):
        person = v.get("person") if isinstance(v.get("person"), dict) else {}
        v = v.get("email") or person.get("email") or ""
    v = str(v or "").strip().lower()
    return v if "@" in v else ""


def _flag(p: dict, yes: tuple, no: tuple, field: str, default: bool) -> bool:
    if isinstance(p.get(field), bool):
        return p[field]
    for k in yes:
        if isinstance(p.get(k), bool):
            return p[k]
    for k in no:
        if isinstance(p.get(k), bool):
            return not p[k]
    return default


def _participants(raw) -> list[dict]:
    from .meetings import _email_of, _flag, _name_of

    out = []
    for p in raw or []:
        if isinstance(p, str):
            p = {"name": p}
        if not isinstance(p, dict):
            continue
        role = str(p.get("attended") or p.get("role") or p.get("attendance") or "").lower().replace("_", " ")
        took = _flag(p, ("attended", "present"), ("invited_only",), "took_part",
                     not role or role in ("took part", "attended", "present", "speaker"))
        if role in ("invited", "invited only", "absent", "did not attend"):
            took = False
        kind = str(p.get("side") or p.get("kind") or "").lower()
        outside = _flag(p, ("external", "is_outside"), ("internal", "is_internal"), "outside", kind == "outside")
        name = _name_of(p) or _email_of(p)
        if not name:
            continue
        out.append({"name": name, "email": _email_of(p), "outside": bool(outside), "took_part": bool(took)})
    return out


def _readers(m: dict) -> tuple[list[str], bool]:
    from .meetings import _email_of

    raw = m.get("readers")
    admins = False
    emails: list = []
    if isinstance(raw, dict):
        emails = raw.get("emails") or raw.get("people") or raw.get("readers") or []
        admins = bool(raw.get("admins") or raw.get("administrators") or raw.get("admins_can_read")
                      or raw.get("administrators_can_see"))
    elif isinstance(raw, list):
        emails = raw
    for k in ("readers_admins", "admins_can_read", "administrators_can_see", "admins_can_see"):
        if isinstance(m.get(k), bool):
            admins = admins or m[k]
    out = sorted({e for e in (_email_of(x) for x in emails) if e})
    return out, admins


def _speakers(raw) -> dict:
    """label -> {name, email, confirmed}; a label the library has no confirmed person for is not confirmed."""
    from .meetings import _email_of, _name_of

    out: dict = {}
    items = list(raw.items()) if isinstance(raw, dict) else [
        (str(s.get("label") or s.get("speaker") or ""), s) for s in raw or [] if isinstance(s, dict)]
    for label, v in items:
        label = str(label or "").strip()
        if not label:
            continue
        if v is None or v == "" or v is False:
            out[label] = {"name": "", "email": "", "confirmed": False}
            continue
        if isinstance(v, str):
            out[label] = {"name": " ".join(v.split()), "email": _email_of(v), "confirmed": True}
            continue
        person = v.get("person") if isinstance(v.get("person"), dict) else v
        name = _name_of(person) if person is not v else " ".join(str(v.get("name") or v.get("person") or "").split())
        if isinstance(v.get("person"), str):
            name = " ".join(v["person"].split())
        confirmed = v.get("confirmed")
        confirmed = bool(confirmed) if isinstance(confirmed, bool) else bool(name or _email_of(person))
        if name == label and not _email_of(person) and not isinstance(v.get("confirmed"), bool):
            confirmed = False
        out[label] = {"name": name, "email": _email_of(person), "confirmed": confirmed}
    return out


def _lines(raw) -> list[str]:
    """Decisions or action items as the library wrote them, one line each."""
    from .meetings import _name_of

    out = []
    for d in raw or []:
        if isinstance(d, str):
            text = " ".join(d.split())
        elif isinstance(d, dict):
            text = " ".join(str(d.get("text") or d.get("title") or d.get("what") or d.get("decision") or "").split())
            who = d.get("owner") or d.get("owner_name") or d.get("who") or d.get("assignee")
            who = _name_of(who) if who else ""
            if who and d.get("by_outside"):
                who += " (outside)"
            due = str(d.get("due") or d.get("due_date") or d.get("due_on") or "").strip()
            # Said only when it is news: an open action item and a decision that stands are the usual.
            status = str(d.get("state") or d.get("status") or "").strip().replace("_", " ")
            status = "" if status in ("open", "standing") else status
            extra = ", ".join(x for x in (who, f"due {due}" if due else "", status) if x)
            text = f"{text} ({extra})" if text and extra else text
        else:
            continue
        if text:
            out.append(text)
    return out


def _summary(m: dict) -> str:
    """The library's short summary, and its long one after it when it says more."""
    summary = m.get("summary")
    if isinstance(summary, dict):
        short, long = summary.get("short") or summary.get("text") or "", summary.get("long") or ""
    else:
        short, long = summary or m.get("summary_short") or "", m.get("summary_long") or ""
    short, long = str(short).strip(), str(long).strip()
    return f"{short}\n\n{long}".strip() if long and long != short else short


def _segments(raw) -> list[dict]:
    from .meetings import _int

    out = []
    for i, s in enumerate(raw or []):
        if not isinstance(s, dict):
            continue
        text = " ".join(str(s.get("text") or "").split())
        if not text:
            continue
        out.append({"id": str(s.get("segment_id") or s.get("id") or f"n{i}"),
                    "speaker": str(s.get("speaker") or s.get("label") or "").strip() or "Speaker",
                    "start_ms": _int(s.get("start_ms")), "end_ms": _int(s.get("end_ms")), "text": text, "n": i})
    return out


def normalise(m: dict) -> dict:
    """What the library said about one meeting, in the shape this file keeps; nothing is made up."""
    from .meetings import _int, _lines, _name_of, _participants, _readers, _segments, _speakers, _summary

    cat = m.get("category")
    category = _name_of(cat) if isinstance(cat, dict) else " ".join(str(cat or "").split())
    lang = m.get("language") or m.get("languages") or ""
    lang = ", ".join(str(x) for x in lang) if isinstance(lang, list) else str(lang)
    readers, admins = _readers(m)
    link = m.get("meeting_link") or m.get("link") or m.get("meeting_url") or m.get("join_url") or ""
    if isinstance(link, dict):
        link = link.get("url") or link.get("href") or ""
    return {"id": str(m.get("id") or m.get("meeting_id") or "").strip(), "revision": _int(m.get("revision")),
            "state": str(m.get("state") or "ready").strip().lower(),
            "title": " ".join(str(m.get("title") or "").split()) or "A meeting with no title",
            "started_at": str(m.get("started_at") or ""), "ended_at": str(m.get("ended_at") or ""),
            "language": lang.strip(), "category": category,
            "calendar_event_id": str(m.get("calendar_event_id") or "").strip(), "link": str(link).strip(),
            "participants": _participants(m.get("participants")), "readers": readers, "admins_can_read": admins,
            "summary": _summary(m), "next_meeting": " ".join(str(m.get("next_meeting") or "").split()),
            "ical_uid": str(m.get("ical_uid") or "").strip(), "decisions": _lines(m.get("decisions")),
            "action_items": _lines(m.get("action_items")), "speakers": _speakers(m.get("speakers")),
            "segments": _segments(m.get("segments"))}


def _said_when(start: datetime | None, end: datetime | None) -> str:
    from .meetings import _zone

    if start is None:
        return "no time given"
    from ... import clock

    zone = _zone()
    a = start.astimezone(zone)
    text = a.strftime("%A %d %B %Y, %H:%M")
    if end is not None and end > start:
        b = end.astimezone(zone)
        text += " to " + (b.strftime("%H:%M") if b.date() == a.date() else b.strftime("%A %d %B %Y, %H:%M"))
    return text + f" ({clock.place(zone)} time)"


def head_text(mm: dict) -> str:
    """The meeting item's own text: what is X-rayed, as the library has it."""
    from .meetings import _said_when, _when

    start, end = _when(mm["started_at"]), _when(mm["ended_at"])
    who = lambda p: f"{p['name']} <{p['email']}>" if p["email"] and p["email"] != p["name"] else p["name"]  # noqa: E731
    took = [who(p) + (" (outside)" if p["outside"] else "") for p in mm["participants"] if p["took_part"]]
    invited = [who(p) + (" (outside)" if p["outside"] else "") for p in mm["participants"] if not p["took_part"]]
    lines = [f"Meeting: {mm['title']}", f"When: {_said_when(start, end)}"]
    if mm["category"]:
        lines.append(f"Category: {mm['category']}")
    if mm["language"]:
        lines.append(f"Language: {mm['language']}")
    if took:
        lines.append("Took part: " + "; ".join(took))
    if invited:
        lines.append("Invited, did not take part: " + "; ".join(invited))
    if mm["link"]:
        lines.append(f"Meeting link: {mm['link']}")
    if mm["summary"]:
        lines += ["", "Summary:", mm["summary"]]
    if mm.get("next_meeting"):
        lines.append(f"Next meeting: {mm['next_meeting']}")
    if mm["decisions"]:
        lines += ["", "Decisions:"] + [f"- {d}" for d in mm["decisions"]]
    if mm["action_items"]:
        lines += ["", "Action items:"] + [f"- {a}" for a in mm["action_items"]]
    return "\n".join(lines)


def sensitivity_of(category: str) -> tuple[str, str]:
    c = (category or "").lower()
    if re.search(r"health|medic|doctor|clinic|здрав|медиц|лекар|болни", c):
        return "special", f"the library's category is {category}: anything about health is special"
    if re.search(r"hir|recruit|interview|candidat|наем|подбор|интервю|кандидат", c):
        return "private", f"the library's category is {category}: hiring is private"
    return "normal", (f"the library's category is {category}" if category else "the library gave no category") + \
        ": normal unless the X-ray reads it higher"


def _clock(ms: int | None) -> str:
    if ms is None:
        return "?"
    s = max(0, int(ms) // 1000)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def speaker_name(mm: dict, label: str) -> str:
    sp = mm["speakers"].get(label) or {}
    return sp.get("name") if sp.get("confirmed") and sp.get("name") else label


def transcript_passages(mm: dict) -> list[dict]:
    """The transcript as passages: whole speaker turns, a passage closed at a turn once it covers
    `WINDOW_MS`, a long turn cut at a segment once it does. The cuts follow the clock alone (and a
    passage's words only past `MOST_WORDS`), so a corrected word or a renamed speaker moves no cut and
    changes only the passages it is in."""
    from .meetings import MOST_WORDS, WINDOW_MS, _clock, speaker_name

    segs = sorted(mm["segments"], key=lambda s: (s["start_ms"] if s["start_ms"] is not None else -1, s["n"]))
    out: list[dict] = []
    now: list[dict] = []

    def close():
        if not now:
            return
        turns: list[list[dict]] = []
        for s in now:
            if turns and turns[-1][-1]["speaker"] == s["speaker"]:
                turns[-1].append(s)
            else:
                turns.append([s])
        text = "\n".join(f"[{_clock(t[0]['start_ms'])}] {speaker_name(mm, t[0]['speaker'])}: "
                         + " ".join(s["text"] for s in t) for t in turns)
        starts = [s["start_ms"] for s in now if s["start_ms"] is not None]
        ends = [s["end_ms"] for s in now if s["end_ms"] is not None]
        out.append({"text": text, "segments": [s["id"] for s in now],
                    "start_ms": min(starts) if starts else None, "end_ms": max(ends) if ends else None,
                    "speakers": list(dict.fromkeys(s["speaker"] for s in now))})
        now.clear()

    words = 0
    for s in segs:
        if now:
            began = now[0]["start_ms"]
            turn_starts = s["speaker"] != now[-1]["speaker"]
            over_time = began is not None and s["start_ms"] is not None and s["start_ms"] - began >= WINDOW_MS
            if (over_time and (turn_starts or s["start_ms"] - began >= WINDOW_MS)) or words >= MOST_WORDS:
                close()
                words = 0
        now.append(s)
        words += len(s["text"].split())
    close()
    return out
