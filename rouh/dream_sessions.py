"""One person's talks with their therapist about their dreams: what is kept, what the therapist is told, and who waits.

`dream_talk` knows how to lead a talk and keeps nothing. `therapist` is who leads it. This is what stands between them
and the journal (`dream_stories.py`).

**What the therapist knows** (`known`): who the person is, and what ordinary memory holds on what they just said, looked
up before every answer (`dream_knows.py`, where nothing of it is written down), earlier therapy when its owner has opened it, the other open dreams, and
what was found in earlier talks. What was said to be wrong about a line is never used again.

**What a talk leaves behind** (`notes`) is not kept a second time: it is read from the talks themselves, in the words
they hold. So a dream that is locked or deleted takes it along at once. Of a locked dream it is only ever in the
owner's device, which sends it with another locked dream's talk.

**Waiting.** A plan takes half a minute and a reading one or two. They are worked out in this process whether or not
somebody waits (`begin`, `later`), and an open dream's is kept when it is done. A locked dream's answer is held in
memory for the device that seals it, for `HELD` seconds, and nowhere else.
"""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time

from . import dream_knows, dream_talk, therapist

log = logging.getLogger("rouh.dream_sessions")

#: The most of each thing the therapist is given: lines remembered, talks before this one, dreams beside it.
LINES, EARLIER_LINES, TALKS, DREAMS = 22, 8, 6, 12
#: How long the plan of a talk waits for the first page on who the person is, in seconds. Later steps never wait for one.
FIRST = 75
#: How long one request waits for an answer before the page asks again, under what every proxy on the way allows.
PATIENCE = 20
HELD = 15 * 60

_jobs: dict[str, dict] = {}


# ---- what the therapist is told ----

#: What a line says of itself when it comes from the private section.
EARLIER = ", from earlier therapy"


def _line(text, most: int) -> str:
    return " ".join(str(text or "").split())[:most]


def notes(talk: dict) -> list[dict]:
    """What a talk left: what was found in each theme, what its owner said fits, and what is open."""
    if talk.get("forgotten"):
        return []
    out = [{"is": "found", "said": f"{t['name']}: {t['found']}"} for t in talk.get("themes") or [] if t["found"] and t["state"] != dream_talk.OUT]
    readings = talk.get("readings") or []
    if readings:
        # What was said to fit, or not to, of any version: one written again begins with no marks.
        last, marked = readings[-1], [c for r in readings for c in r["claims"] if c["fits"] is not None]
        for c in marked[-10:]:
            out.append({"is": "fits" if c["fits"] else "not", "said": c["said"] + (f" ({c['his']})" if c["his"] else "")})
        if last["open"]:
            out.append({"is": "open", "said": last["open"]})
    elif not out and talk.get("conclusions"):
        out.append({"is": "found", "said": talk["conclusions"][-1]["said"]})
    return out


#: The same, said to the person themselves on the therapist's page.
TO_THEM = {"found": "", "fits": "You said this fits: ", "not": "You said this does not fit: ", "open": "Left open: "}
SAYS = {"found": "", "fits": "They said this fits: ", "not": "They said this does not fit: ", "open": "Left open: "}


def _session(date: str, title: str, talk: dict) -> str:
    got = "; ".join(SAYS[n["is"]] + _line(n["said"], 300) for n in notes(talk))
    return f"- {date}, \"{_line(title, 80)}\": {got[:1200]}" if got else ""


def _unlocked(who, proof: str) -> bool:
    from .dream_journal import Gone, Locked, _opened

    try:
        return bool(proof and _opened(who, proof))
    except (Gone, Locked):
        return False


def _open_talks(who, proof: str = "", but: str = "") -> list[tuple]:
    """The open dreams with a talk, newest talk first: (dream, its words, the talk). One that was given earlier therapy
    (`private`) only while the journal is open."""
    from .dream_stories import _read
    from .models import DreamPart

    out, may = [], _unlocked(who, proof)
    for part in (DreamPart.objects.filter(dream__journal__org_id=str(who.org_id), dream__journal__user_id=str(who.user_id), kind="talk", picture=None)
                 .exclude(dream__open="").exclude(dream__uid=but).select_related("dream").order_by("-changed_at")[:40]):
        try:
            talk = dream_talk.whole(json.loads(_read(part.body)))
            if may or not talk.get("private"):
                out.append((part.dream, json.loads(_read(part.dream.open)), talk))
        except Exception as exc:  # noqa: BLE001 - one that cannot be read never stops a talk about another
            log.error("a talk about a dream could not be read: %s", type(exc).__name__)
    return out


def _others(who, but: str) -> list[str]:
    from .dream_stories import _read
    from .models import Dream

    out = []
    for d in (Dream.objects.filter(journal__org_id=str(who.org_id), journal__user_id=str(who.user_id)).exclude(open="")
              .exclude(uid=but).order_by("-day", "-id")[:DREAMS]):
        try:
            words = json.loads(_read(d.open))
        except Exception:  # noqa: BLE001
            continue
        out.append(f"- {words['date']}, \"{_line(words.get('title'), 80)}\": {_line(words['words'], 320)}")
    return out


def _earlier(who, proof: str, asked: list[str]) -> list[dict]:
    """Lines from earlier therapy on the same things, while the journal is open."""
    from . import private_memory

    out = []
    for about in asked if proof else []:
        try:
            found = private_memory.find(who, proof, about, 4)
        except (private_memory.Closed, private_memory.NoLock):
            break
        except Exception as exc:  # noqa: BLE001 - a talk goes on without it
            log.warning("earlier therapy did not answer the therapist: %s", type(exc).__name__)
            break
        out += [{"what": f["what"] or f["title"], "when": f["when"] + EARLIER} for f in found if f["kind"] != "exploration"]   # those are `notes`
    return out


def _numbered(lines: list[dict], wrong: set[str], sign: str, most: int) -> list[dict]:
    """Each line once, without what was said to be wrong, and as long as what is kept of it in the talk: so what is shown,
    and said to be wrong, is this very line."""
    got: dict[str, dict] = {}
    for m in lines:
        what = _line(m["what"], 400)
        if what and what not in wrong:
            got.setdefault(what, {**m, "what": what, "when": _line(m.get("when"), 40)})
    return [{"id": f"{sign}{n}", **m} for n, m in enumerate(list(got.values())[:most], start=1)]


def wrong_lines(talks) -> set[str]:
    return {r["what"] for t in talks for x in t["turns"] for r in x.get("recalls") or [] if r.get("wrong")}


def _told(who, proof: str, uid: str, dream: dict, talk: dict, locked: list | None) -> dict:
    """What earlier talks, other dreams and earlier therapy say."""
    mine = _open_talks(who, proof, uid)
    told = [(str(x.get("date") or "")[:10], x.get("title"), dream_talk.whole(x.get("talk"))) for x in (locked or [])[:TALKS] if isinstance(x, dict)]
    told += [(w["date"], w.get("title"), t) for _, w, t in mine]
    last = next((t["said"][:900] for t in reversed(talk["turns"]) if t["by"] == "me"), "")
    asked = [x for x in (last, *(talk.get("look") or [])[-4:], f"{dream.get('title') or ''} {dream['words']}"[:900]) if x]
    earlier = _earlier(who, proof, asked)
    return {"earlier": earlier[:EARLIER_LINES], "private": bool(earlier) or any(t.get("private") for _, _, t in mine), "wrong": wrong_lines([talk, *(t for _, _, t in mine)]),
            "sessions": [s for s in (_session(*x) for x in told) if s][:TALKS], "dreams": _others(who, uid)}


async def known(who, proof: str, uid: str, dream: dict, talk: dict, locked: list | None = None) -> dict:
    """What the therapist is given to know for this step: who the person is, and what memory holds on what was just said.
    `locked`: the talks about other locked dreams, from the device. What was looked up by name is kept with the talk, so
    that the next message still knows what it is about."""
    it, (lines, names), person = await asyncio.gather(
        asyncio.to_thread(_told, who, proof, uid, dream, talk, locked), dream_knows.found(who, dream, talk),
        dream_knows.portrait(who, wait=0 if talk.get("themes") else FIRST))
    if names:
        talk["named"] = list(dict.fromkeys([*names, *(talk.get("named") or [])]))[:12]
    wrong = it.pop("wrong")
    return {**it, "person": _numbered(person, wrong, "p", dream_knows.PORTRAIT),
            "lines": _numbered([*it.pop("earlier"), *lines], wrong, "m", LINES)}


# ---- one step ----

async def step(who, proof: str, uid: str, dream: dict, talk: dict, *, said: bool, act: dict | None, locked: list | None = None) -> dict:
    """The talk after what was just said (`said`: it is its last turn) or pressed (`act`)."""
    planned = bool(talk.get("themes"))
    note = dream_talk.do(talk, act) if act and planned and act.get("do") != "bring" else None
    bring = bool(act and planned and act.get("do") == "bring")
    if planned and not (said or note or bring):
        return talk   # nothing was said and nothing waits for an answer
    who_ = await asyncio.to_thread(therapist.ready, who)
    if said and not who_["met"]:
        await asyncio.to_thread(therapist.met, who)
    it = await known(who, proof, uid, dream, talk, locked)
    if it["private"]:
        talk["private"] = True   # from now on its words may hold earlier therapy, so it is read only with the lock open
    if not planned:
        return await dream_talk.plan(dream, talk, who_, it, who=who)
    if bring:
        return await dream_talk.reading(dream, talk, who_, it, who=who)
    return await dream_talk.next_message(dream, talk, who_, it, who=who, note=note or "")


# ---- waiting for it ----

def _whose(who, uid: str) -> str:
    return f"{who.org_id} {who.user_id} {uid}"


def _tidy() -> None:
    now = time.time()
    for k in [k for k, j in _jobs.items() if j["task"].done() and now - j["at"] > HELD]:
        del _jobs[k]


def running(who, uid: str) -> dict | None:
    """What is being worked out about a dream now, for a page that comes back to it."""
    return next(({"working": k, "bring": j["bring"]} for k, j in _jobs.items() if j["whose"] == _whose(who, uid) and not j["task"].done()), None)


async def begin(who, uid: str, coro, *, bring: bool = False) -> dict:
    """Work it out, and wait for it as long as one request may."""
    _tidy()
    ident = secrets.token_urlsafe(12)
    _jobs[ident] = {"task": asyncio.create_task(coro), "whose": _whose(who, uid), "at": time.time(), "bring": bring}
    return await later(who, uid, ident)


async def later(who, uid: str, ident: str) -> dict:
    """What came of it, or `working` when it still is."""
    from .dream_journal import Gone

    job = _jobs.get(str(ident or ""))
    if job is None or job["whose"] != _whose(who, uid):
        raise Gone("That did not finish, because Rouh started again meanwhile. What you wrote is kept.")
    done, _ = await asyncio.wait({job["task"]}, timeout=PATIENCE)
    if not done:
        return {"working": str(ident), "bring": job["bring"]}
    job["at"] = time.time()   # held for a page whose connection broke just as it came
    return job["task"].result()


# ---- what is kept in mind, for its owner ----

def kept(who, proof: str = "") -> dict:
    """What earlier talks about open dreams left, for the therapist's page."""
    return {"notes": [{"uid": d.uid, "title": w.get("title") or "", "date": w["date"], "lines": [TO_THEM[x["is"]] + x["said"] for x in n]}
                      for d, w, t in _open_talks(who, proof) if (n := notes(t))]}


def forget(who, uid: str) -> dict:
    """What one talk left is not used again. The talk itself stays with its dream."""
    from django.db import transaction

    from .dream_stories import _dream, _put, _read

    with transaction.atomic():
        d = _dream(who, uid, change=True)
        body = d.parts.filter(kind="talk").values_list("body", flat=True).first() if d.open else None
        if body:
            _put(d, "talk", json.dumps({**dream_talk.whole(json.loads(_read(body))), "forgotten": True}, ensure_ascii=False))
    return {"ok": True}


def page(talk: dict) -> dict:
    """An open dream's talk as its page gets it: without what the therapist means to find out."""
    out = {k: v for k, v in talk.items() if k not in ("look", "named")}
    if "themes" in out:
        out["themes"] = [{k: v for k, v in t.items() if k != "seek"} for t in out["themes"]]
    return out
