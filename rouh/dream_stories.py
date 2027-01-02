"""The dream journal's dreams as stories: open and locked ones, their pictures and titles, and exploring them.

`dream_journal.py` keeps the lock. This is everything a dream has besides it, and one rule runs through it all: **what
a dream has is kept the way the dream is.**

‹owner›, 31 December 2026: "I think some dreams need to be locked away, and some can stay out in the open. Don't force
me to come up with a password before I have even started using this."

- **An open dream** needs no lock to exist. Its words, title, emoji, picture and chat are kept with this Rouh's own
  key (`encryption.box`), so a copy of the database alone says nothing, and Rouh can read them: that is how its
  picture and title come by themselves. It is also in Rouh's memory, as a dream and for its owner alone
  (`rouh/synapse/sleepdreams.py`; ‹owner›, 1 January 2027: "Dreams that are not locked should go in the synapse, and
  dreams that are locked should stay out of the synapse"). A chat or a log never gets its words.
- **A locked dream** is sealed with the journal's public key, by the device that wrote it, and so is everything it
  has. Every dream gets a picture, locked or not (‹owner›, the same day), so its words come along once, when it is
  saved or when its owner opens the lock and it has none yet; they are in this process's memory while it is drawn, and
  what comes of it is sealed (`seal`) before it is kept. Its owner is told who reads it where they first lock one. A
  question about it is asked only when they ask, the same way.
- **Its picture** is the version its owner picked of all it ever had (`models.DreamPicture`). None goes but by their hand.
- **Locking an open dream** seals all it has in one step, writes over what could be read, and takes it and all that was
  made of it out of memory in the same step (`lock`). What could not be taken out is said (`leaving`) and tried again
  until it is. Opening it again for good puts it back; opening the lock to read does not. Copies of this
  Rouh made before that still hold it, sealed with this Rouh's key, until they are thrown away in their turn.
"""
from __future__ import annotations

import asyncio
import base64
import datetime as dt
import json
import logging
import os
import time
from dataclasses import dataclass

from . import dream_pictures, dream_sessions, dream_talk
from .dream_journal import PAGE, SEALED, UID, Clash, Gone, Locked, _b64, _have, _journal, _opened

log = logging.getLogger("rouh.dreams")

#: The most words one dream may be, in characters.
MOST_WORDS = 100_000
#: What a version of its picture has (`models.DreamPart`): the picture wide and small, and what its owner asked for.
#: Beside those a dream has `said`, the title and emoji found for a locked one, and `talk`, its chat.
VERSION = ("big", "small", "ask")
#: The most a sealed part may be: a picture as wide as a page.
MOST_PART = 4_000_000
#: A picture not come after this long is not coming.
DRAWING = 30 * 60
#: A picture that failed is not begun again by itself before this.
AGAIN = 6 * 3600
#: The most pictures waiting at once for one journal, and how many questions a dream may be asked in an hour.
MOST_DRAWING = 12

_tasks: dict[str, asyncio.Task] = {}
_talking: dict[int, asyncio.Lock] = {}


# ---- sealing here what only the journal's owner may open ----

def _unb64(t: str) -> bytes:
    return base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))


def seal(public_key: str, about: str, plain: str) -> str:
    """`plain` sealed for whoever opens the journal, exactly as `seal` in `dreamcrypt.js` does. Not even this can
    open it again: the key it is sealed with is made here, used once and forgotten."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    to = _unb64(public_key)
    once = ec.generate_private_key(ec.SECP256R1())
    eph = once.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    shared = once.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), to))
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=eph + to, info=b"rouh dream journal: dream").derive(shared)
    body = plain.encode()
    body += b" " * (-(len(body) + 1) % 512 + 1)   # its length says little: spaces, which JSON does not mind
    iv = os.urandom(12)
    return f"1.{_b64(eph)}.{_b64(iv)}.{_b64(AESGCM(key).encrypt(iv, body, f'dream {about}'.encode()))}"


def _keep(plain: str) -> str:
    from . import encryption

    return encryption.box().seal(plain)


def _read(kept: str) -> str:
    from . import encryption

    return encryption.box().open_(kept)


# ---- a dream's own words ----

def clean(given) -> dict:
    """An open dream as it is kept, checked."""
    d = given if isinstance(given, dict) else {}
    words = str(d.get("words") or "").strip()
    if not words:
        raise ValueError("There are no words in it yet.")
    if len(words) > MOST_WORDS:
        raise ValueError("That dream is too long to keep as one. Save it in two parts.")
    try:
        date = dt.date.fromisoformat(str(d.get("date") or "")).isoformat()
    except ValueError:
        raise ValueError("The dream has no day.") from None
    return {"date": date, "words": words, "title": " ".join(str(d.get("title") or "").split())[:160],
            "emoji": str(d.get("emoji") or "").strip()[:16]}


def _uid(uid) -> str:
    uid = str(uid or "")
    if not UID.fullmatch(uid):
        raise ValueError("That dream did not arrive whole. Try again.")
    return uid


def begin(who):
    """This person's journal, made with no lock the first time something is kept in it."""
    from .models import DreamJournal

    j = _journal(who)
    if j is None:
        j, _ = DreamJournal.objects.get_or_create(org_id=str(who.org_id), user_id=str(who.user_id),
                                                  defaults={"public_key": "", "proof_hash": "", "made_at": time.time()})
    return j


def _dream(who, uid, proof: str = "", *, change: bool = False):
    """One dream of this person's. A locked one only with the proof that the journal is open."""
    rows = _have(who).dreams
    d = (rows.select_for_update() if change else rows).filter(uid=_uid(uid)).first()
    if d is None:
        raise Gone("That dream is not here any more.")
    if not d.open:
        _opened(who, proof)
    return d


def shown(d, parts: dict | None = None) -> dict:
    """A dream as the page is given it: its words when it is open, its seal when it is locked."""
    said = {"uid": d.uid, "rev": d.rev, "saved_at": d.saved_at, "locked": not d.open, "picture": _state_of(d),
            "pic": d.chosen_id or 0, "why": d.picture_why, "talked": d.talked}
    if d.open:
        return {**said, **json.loads(_read(d.open))}
    return {**said, "day": d.day, "sealed": d.sealed, "said": (parts or {}).get(d.id, "")}


def _shut(d) -> dict:
    """A locked dream while the journal is locked: that there is one, and its day."""
    return {"uid": d.uid, "locked": True, "shut": True, "day": d.day, "saved_at": d.saved_at}


def _state_of(d) -> str:
    if d.picture == "drawing" and _key(d) not in _tasks:
        # Begun by a process that is no more. An open dream's first one is begun again (`again`), a locked one's when
        # its owner next opens the lock; what somebody asked to have changed is theirs to ask again.
        return "drawing" if d.open and not d.chosen_id and time.time() - d.picture_at < DRAWING else "failed"
    return d.picture


def _days(j) -> None:
    """The day of each dream kept before the list was in the order of the days: once, and then there are none."""
    for d in j.dreams.filter(day=""):  # bounded: once for each journal, the dreams of its first day
        day = json.loads(_read(d.open))["date"] if d.open else dt.date.fromtimestamp(d.saved_at).isoformat()
        type(d).objects.filter(pk=d.pk).update(day=day)


def _before(before) -> tuple[str, int]:
    """Where a page starts, as the one before it said: the day and the number of its last dream."""
    day, _, n = str(before or "").partition(".")
    try:
        return dt.date.fromisoformat(day).isoformat(), int(n)
    except ValueError:
        return "", 0


def page(who, proof: str = "", before="") -> dict:
    """A page of dreams, the last dreamt first. Of a locked one there is only its day until the journal is open."""
    from django.db.models import Q

    from .models import DreamPart

    j = _journal(who)
    if j is None:
        return {"dreams": [], "next": "", "total": 0}
    _days(j)
    rows = j.dreams.order_by("-day", "-id")
    if proof:
        _opened(who, proof)
    day, n = _before(before)
    got = list((rows.filter(Q(day__lt=day) | Q(day=day, id__lt=n)) if day else rows)[:PAGE + 1])
    now = got[:PAGE]
    sealed = [d.id for d in now if not d.open] if proof else []
    said = dict(DreamPart.objects.filter(dream_id__in=sealed, kind="said").values_list("dream_id", "body")) if sealed else {}  # bounded: one page of dreams
    return {"dreams": [shown(d, said) if d.open or proof else _shut(d) for d in now],
            "next": f"{now[-1].day}.{now[-1].id}" if len(got) > PAGE else "", "total": rows.count()}


def one(who, proof: str, uid) -> dict:
    d = _dream(who, uid, proof)
    said = d.parts.filter(kind="said").values_list("body", flat=True).first() if not d.open else ""
    return shown(d, {d.id: said or ""})


def write(who, uid, given, rev=0) -> dict:
    """Keep an open dream, new (`rev` 0) or changed. Sending the same new one twice keeps it once."""
    from .models import Dream

    uid, d, now = _uid(uid), clean(given), time.time()
    kept = _keep(json.dumps(d, ensure_ascii=False))
    j = begin(who)
    if not rev:
        row, made = Dream.objects.get_or_create(journal=j, uid=uid, defaults={"sealed": "", "open": kept, "day": d["date"], "saved_at": now, "changed_at": now})
        if not made and (not row.open or json.loads(_read(row.open))["words"] != d["words"]):
            raise Clash("Another dream has that number.")
        _remember()
        return {**shown(row), "new": made}
    if not j.dreams.filter(uid=uid, rev=rev).exclude(open="").update(open=kept, day=d["date"], rev=rev + 1, changed_at=now):
        if j.dreams.filter(uid=uid).exists():
            raise Clash("This dream was changed on another device.")
        raise Gone("That dream is not here any more.")
    _remember()
    return shown(j.dreams.get(uid=uid))


def _remember() -> None:
    """An open dream is new or changed: memory looks at the journal now (`sleepdreams.sync`)."""
    from .synapse import sleepdreams

    sleepdreams.kick()


def leaving(who) -> int:
    """How many dreams that are locked or deleted memory still has something of: none, but for a removal that failed."""
    from .synapse import sleepdreams

    left = sleepdreams.left(who)
    return len(left - set(_have(who).dreams.filter(uid__in=left).exclude(open="").values_list("uid", flat=True))) if left else 0


def delete(who, proof: str, uid) -> dict:
    from django.db import transaction

    from . import dreamshare, private_memory
    from .synapse import sleepdreams

    with transaction.atomic():
        d = _dream(who, uid, proof, change=True)
        dreamshare.end([d])   # nobody reads what was shared of it any more
        task = _tasks.pop(_key(d), None)
        if task is not None:
            task.get_loop().call_soon_threadsafe(task.cancel)
        private_memory.dream_locked(who, d.uid)   # what was said about it goes with it
        d.delete()
        out = sleepdreams.lock_out(who, uid)
    if not out:
        _remember()
    return {"ok": True, "left_memory": out}


# ---- locking and opening one ----

def lock(who, uid) -> dict:
    """Seal an open dream and all it has, and take it out of memory. Needs the journal to have a lock, and nothing opened."""
    from django.db import transaction

    from . import dreamshare, private_memory
    from .synapse import sleepdreams

    shared = 0
    with transaction.atomic():
        j = _have(who, lock=True)
        if not j.public_key:
            raise Clash("Choose a PIN first.")
        d = _dream(who, uid, change=True)
        if d.open:
            now = time.time()
            plain = json.loads(_read(d.open))
            d.sealed = seal(j.public_key, d.uid, json.dumps({"v": 1, **plain}, ensure_ascii=False))
            for part in d.parts.select_for_update():  # bounded: one dream
                # Every version of its picture too, and what was asked for each.
                part.body, part.rev, part.changed_at = seal(j.public_key, f"{d.uid} {part.kind}", _read(part.body)), part.rev + 1, now
                part.save(update_fields=["body", "rev", "changed_at"])
            d.open, d.day, d.rev, d.changed_at = "", plain["date"], d.rev + 1, now
            d.save(update_fields=["open", "day", "sealed", "rev", "changed_at"])
            private_memory.dream_locked(who, d.uid)
            shared = dreamshare.end([d])   # locked is out of everybody's reach: its owner is told, and may share it anew
        out = sleepdreams.lock_out(who, d.uid)
    if not out:
        _remember()
    return {**shown(d), "copies": copies(), "left_memory": out, "shared": shared}


def copies() -> str:
    """How long a copy of the database made before now is kept, in words: a dream just locked is still in those as it
    was."""
    from . import lean, offsite

    try:
        many = offsite._numbers() if offsite.set_up() else None
        if many:
            days = many["daily"] + 7 * many["weekly"] + 31 * many["monthly"]
        elif offsite.set_up():
            days = offsite.KEEP
        else:
            days = int(lean.choice("nightly_copies")["days"] or 1)
    except Exception:  # noqa: BLE001 - it cannot be told here, and is said so
        return ""
    return "a day" if days <= 1 else f"{days} days" if days <= 62 else f"{round(days / 30.4)} months"


#: What a device has read of a locked dream it is opening for good, until all of it is here: {dream: {part: (body, when)}}.
#: Only in memory, so that nothing of a dream that is still locked is ever readable in the database.
_coming: dict[str, dict[str, tuple[str, float]]] = {}


def bring(who, proof: str, uid, name, body) -> dict:
    """One part of a locked dream as its owner's device read it, on the way to `unlock`: a picture is too large for all
    of them to come at once."""
    d, now = _dream(who, uid, proof), time.time()
    if d.open:
        raise Clash("This dream was opened on another device.")
    if not isinstance(body, str) or not body or len(body) > MOST_PART:
        raise ValueError("The dream did not arrive whole. Try again.")
    for key in [k for k, parts in _coming.items() if all(now - at > 900 for _, at in parts.values())]:
        _coming.pop(key, None)
    _coming.setdefault(_key(d), {})[str(name)[:40]] = (body, now)
    return {"ok": True}


def unlock(who, proof: str, uid, given, rev) -> dict:
    """Keep a locked dream open from now on, from what its owner's device read of it (`bring`): its chat, and every
    version of its picture."""
    from django.db import transaction

    plain, now = clean(given), time.time()
    with transaction.atomic():
        _opened(who, proof)
        d = _dream(who, uid, proof, change=True)
        if d.open or d.rev != rev:
            raise Clash("This dream was changed on another device.")
        came = {k: body for k, (body, _) in _coming.pop(_key(d), {}).items()}
        for part in d.parts.select_for_update():  # bounded: one dream
            if part.kind == "said":
                part.delete()   # its title is with its words from here on
                continue
            body = came.get(f"{part.picture_id or 0}.{part.kind}")
            if body is None:
                raise ValueError("The dream did not arrive whole. Try again.")
            part.body, part.rev, part.changed_at = _keep(body), part.rev + 1, now
            part.save(update_fields=["body", "rev", "changed_at"])
        d.open, d.sealed, d.day, d.rev, d.changed_at = _keep(json.dumps(plain, ensure_ascii=False)), "", plain["date"], d.rev + 1, now
        d.save(update_fields=["open", "sealed", "day", "rev", "changed_at"])
    _remember()
    return shown(d)


def _put(d, kind: str, plain: str, version=None) -> None:
    """Keep a part of a dream, or of a version of its picture, the way the dream is kept now, whatever it was when the
    work began."""
    from .models import DreamPart

    j = d.journal
    body = _keep(plain) if d.open else seal(j.public_key, f"{d.uid} {kind}", plain)
    row, made = DreamPart.objects.get_or_create(dream=d, picture=version, kind=kind, defaults={"body": body, "changed_at": time.time()})
    if not made:
        DreamPart.objects.filter(pk=row.pk).update(body=body, rev=row.rev + 1, changed_at=time.time())


# ---- the picture, and every version of it ----

def _version(d, ident):
    got = d.pictures.filter(pk=ident).first() if isinstance(ident, int) else None
    if got is None:
        raise Gone("That picture is not here any more.")
    return got


def part(who, proof: str, uid, kind: str, ident=0) -> tuple[str, bool]:
    """A version of a dream's picture (the one at its head when none is named), wide or small, and whether it is sealed."""
    d = _dream(who, uid, proof)
    version = _version(d, ident or d.chosen_id)
    body = version.parts.filter(kind=kind if kind in VERSION else "").values_list("body", flat=True).first()
    if body is None:
        raise Gone("There is nothing there yet.")
    return (_read(body), False) if d.open else (body, True)


def versions(who, proof: str, uid) -> dict:
    """Every version of a dream's picture, the first one first: when and how each was drawn and what was asked for,
    but no picture."""
    from .models import DreamPart

    d = _dream(who, uid, proof)
    asks = dict(DreamPart.objects.filter(picture__dream=d, kind="ask").values_list("picture_id", "body"))  # bounded: one dream
    return {"chosen": d.chosen_id or 0, "picture": _state_of(d), "why": d.picture_why,
            "versions": [{"id": v.id, "how": v.how, "by": v.by, "made_at": v.made_at,
                          "ask": (_read(asks[v.id]) if d.open else asks[v.id]) if v.id in asks else ""}
                         for v in d.pictures.order_by("id")]}  # bounded: one dream


def choose(who, proof: str, uid, ident) -> dict:
    """Put a version at the dream's head. Nothing else changes, and no other version goes."""
    d = _dream(who, uid, proof)
    type(d).objects.filter(pk=d.pk).update(chosen=_version(d, ident))
    return versions(who, proof, uid)


def drop(who, proof: str, uid, ident) -> dict:
    """Delete one version for good, which only its owner ever does. The newest one left takes the head's place."""
    from django.db import transaction

    with transaction.atomic():
        d = _dream(who, uid, proof, change=True)
        version = _version(d, ident)
        was = d.chosen_id == version.id
        version.delete()
        if was:
            left = d.pictures.order_by("-id").first()
            type(d).objects.filter(pk=d.pk).update(chosen=left, **({} if left else {"picture": "none", "picture_why": ""}))
    return versions(who, proof, uid)


# ---- drawing ----

@dataclass
class Job:
    """What a picture is drawn from. Of a locked dream it is only ever here, in memory, until the picture is sealed."""

    words: str
    #: first, scratch, redraw, or change, which has `source`, the version it starts from.
    how: str = "first"
    #: What the person asked for in their own words.
    ask: str = ""
    source: bytes = b""


def _key(d) -> str:
    return f"{d.journal_id}:{d.uid}"


def _start(who, d, job: Job) -> None:
    task = asyncio.get_running_loop().create_task(_draw(who, d.pk, job))
    _tasks[_key(d)] = task
    task.add_done_callback(lambda t, k=_key(d): _tasks.pop(k, None) if _tasks.get(k) is t else None)


def _begun(d) -> None:
    d.picture, d.picture_at, d.picture_why = "drawing", time.time(), ""
    d.save(update_fields=["picture", "picture_at", "picture_why"])


def _wanted(d) -> bool:
    """Whether a dream with no picture gets one by itself now: not when its owner deleted the last one, and not again at
    once after it failed."""
    if d.chosen_id or _key(d) in _tasks or d.picture == "none":
        return False
    return d.picture != "failed" or time.time() - d.picture_at > AGAIN


async def picture(who, proof: str, uid, given: dict | None = None, *, by_itself: bool = False) -> dict:
    """Begin a dream's picture. `given`: {"how": first, scratch or change, "ask", "from": the version to change,
    "words" and "source"}. A locked dream's words, and the version to change, come with the ask, since only its owner's
    device can read them; an open one's are read here."""
    g = given if isinstance(given, dict) else {}
    how = g.get("how") if g.get("how") in ("scratch", "change", "redraw") else "first"
    asked = str(g.get("ask") or "").strip()[:dream_pictures.MOST_ASK]

    def ready():
        j = _have(who)
        d = _dream(who, uid, proof)
        if by_itself and not _wanted(d):
            return d, None
        if _key(d) in _tasks:
            if by_itself or how == "first":
                return d, None
            raise ValueError("A picture of this dream is being drawn already. Ask again when it is there.")
        if sum(k.startswith(f"{j.pk}:") for k in _tasks) >= MOST_DRAWING:
            if by_itself:
                return d, None
            raise ValueError("Many pictures are being drawn already. Ask for this one when they are done.")
        words = str(g.get("words") or "").strip()[:MOST_WORDS] or (json.loads(_read(d.open))["words"] if d.open else "")
        if not words:
            raise ValueError("The dream did not arrive whole. Try again.")
        job = Job(words=words, how=how, ask=asked)
        if how == "change":
            if not asked:
                raise ValueError("Say what should change.")
            version = _version(d, g.get("from") or d.chosen_id)
            body = _read(version.parts.get(kind="big").body) if d.open else str(g.get("source") or "")
            try:
                job.source = base64.b64decode(body, validate=True)
            except ValueError:
                job.source = b""
            if not job.source or len(body) > MOST_PART:
                raise ValueError("The picture did not arrive whole. Try again.")
        _begun(d)
        return d, job

    d, job = await asyncio.to_thread(ready)
    if job:
        _start(who, d, job)
    return await asyncio.to_thread(one, who, proof, uid)


async def first(who, uid, words: str) -> None:
    """The picture of a dream locked a moment ago, from the words that were in its owner's hands: the one time they are
    here, and only in memory. Told to nobody but the page that sent them, so it needs nothing opened."""
    words = str(words or "").strip()[:MOST_WORDS]

    def ready():
        d = _have(who).dreams.filter(uid=_uid(uid), open="").first()
        if d is None or not words or not _wanted(d) or d.picture or time.time() - d.saved_at > 120:
            return None
        _begun(d)
        return d

    d = await asyncio.to_thread(ready)
    if d is not None:
        _start(who, d, Job(words=words))


async def again(who, page_: dict) -> None:
    """Begin again the open pictures a restart of Rouh cut short, when their page is looked at."""

    def cut():
        uids = [d["uid"] for d in page_["dreams"] if d.get("picture") == "drawing"]
        rows = _have(who).dreams.filter(uid__in=uids, chosen=None).exclude(open="") if uids else []
        return [(d, json.loads(_read(d.open))) for d in rows if _key(d) not in _tasks]  # bounded: a page's few being drawn

    if any(d.get("picture") == "drawing" for d in page_["dreams"]):
        for d, plain in await asyncio.to_thread(cut):
            _start(who, d, Job(words=plain["words"]))


def _named(pk: int, said: dict) -> str:
    """The title and emoji a reading found, given to a dream whose owner wrote no title. Gives back the journal's own
    style. Its number (`rev`) stays: nobody's change is lost by it, and whoever is editing meanwhile can still save."""
    from django.db import transaction

    from .models import Dream

    with transaction.atomic():
        d = Dream.objects.select_related("journal").select_for_update(of=("self",)).get(pk=pk)
        if d.open:
            plain = json.loads(_read(d.open))
            plain["emoji"] = said["emoji"] or plain["emoji"]
            plain["title"] = plain["title"] or said["title"]
            d.open = _keep(json.dumps(plain, ensure_ascii=False))
            d.save(update_fields=["open"])
            _remember()
        else:
            _put(d, "said", json.dumps({"emoji": said["emoji"], "title": said["title"]}, ensure_ascii=False))
        return d.journal.style


async def name(who, proof: str, uid, words: str = "") -> dict:
    """A title for a dream whose owner left it empty while changing it."""

    def ready():
        d = _dream(who, uid, proof)
        return d, str(words or "").strip()[:MOST_WORDS] if not d.open else json.loads(_read(d.open))["words"]

    d, said = await asyncio.to_thread(ready)
    if said:
        try:
            await asyncio.to_thread(_named, d.pk, await dream_pictures.read(said, who=who))
        except dream_pictures.NoPicture:
            pass   # it opens with its own first words, as any dream with no title
    return await asyncio.to_thread(one, who, proof, uid)


async def _draw(who, pk: int, job: Job) -> None:
    from .models import Dream, DreamPicture

    def drawn(big: bytes, small: bytes, by: str) -> None:
        from django.db import transaction

        with transaction.atomic():
            d = Dream.objects.select_related("journal").select_for_update(of=("self",)).get(pk=pk)
            now = time.time()
            version = DreamPicture.objects.create(dream=d, how=job.how, by=by, made_at=now)
            _put(d, "big", base64.b64encode(big).decode(), version)
            _put(d, "small", base64.b64encode(small).decode(), version)
            if job.ask:
                _put(d, "ask", job.ask, version)
            Dream.objects.filter(pk=pk).update(chosen=version, picture="ready", drawn_at=now, picture_why="")

    def failed(why: str) -> None:
        Dream.objects.filter(pk=pk).update(picture="failed", picture_at=time.time(), picture_why=why)

    try:
        if job.how == "change":
            made = await dream_pictures.change(job.source, job.ask, who=who)
        else:
            words = job.words + (f"\n\nFor the picture the person says themselves: {job.ask}" if job.ask else "")
            said = await dream_pictures.read(words, who=who)
            style = await asyncio.to_thread(_named, pk, said)
            made = await dream_pictures.draw(said["plan"], own_style=style, who=who)
        await asyncio.to_thread(drawn, *made)
    except dream_pictures.NoPicture as exc:
        await asyncio.to_thread(failed, str(exc))
    except Dream.DoesNotExist:
        return
    except Exception as exc:  # noqa: BLE001 - said by its kind alone: its own words could hold the dream
        log.error("a dream's picture failed: %s", type(exc).__name__)
        await asyncio.to_thread(failed, "The picture did not come out. Try again.")


# ---- exploring it ----

async def say(who, proof: str, uid, said: str, act) -> dict:
    """The next step of an open dream's talk: what was said is kept first, then answered. A press is kept with its answer,
    or at once when nothing is to be answered."""
    from django.db import transaction

    words, act = str(said or "").strip()[:dream_talk.MOST_SAID], act if isinstance(act, dict) else None

    @transaction.atomic
    def take():
        d = _dream(who, uid, change=True)   # held, so that it is not locked between being read and being added to
        if not d.open:
            raise Locked("Open the journal first.")
        body = d.parts.filter(kind="talk").values_list("body", flat=True).first()
        talk = dream_talk.whole(json.loads(_read(body))) if body else dream_talk.fresh()
        if talk.get("private"):
            _opened(who, proof)
        if words:
            if len(talk["turns"]) >= dream_talk.MOST_TURNS:
                raise ValueError("This talk is as long as it can be. Bring it together, and it is kept.")
            talk["turns"].append({"by": "me", "said": words, "at": time.time()})
            talk.pop("forgotten", None)
            _put(d, "talk", json.dumps(talk, ensure_ascii=False))
            type(d).objects.filter(pk=d.pk).update(talked=True)
        return d, json.loads(_read(d.open)), talk

    @transaction.atomic
    def keep(pk, talk):
        from .models import Dream

        # Held, so that a lock turned meanwhile is seen, and what was said is sealed like the rest of it.
        d = Dream.objects.select_related("journal").select_for_update(of=("self",)).get(pk=pk)
        _put(d, "talk", json.dumps(talk, ensure_ascii=False))
        Dream.objects.filter(pk=pk).update(talked=True)

    async def work(pk):
        async with _talking.setdefault(pk, asyncio.Lock()):
            d, dream, talk = await asyncio.to_thread(take)
            waits = bool(talk["turns"]) and talk["turns"][-1]["by"] == "me"
            talk = await dream_sessions.step(who, proof, d.uid, dream, talk, said=waits, act=act)
            await asyncio.to_thread(keep, d.pk, talk)
            return dream_sessions.page(talk)

    d = await asyncio.to_thread(_dream, who, uid)
    return await dream_sessions.begin(who, d.uid, work(d.pk), bring=(act or {}).get("do") == "bring")


def talk_of(who, proof: str, uid) -> dict:
    d = _dream(who, uid, proof)
    row, now = d.parts.filter(kind="talk").first(), dream_sessions.running(who, d.uid) or {}
    if d.open:
        talk = dream_talk.whole(json.loads(_read(row.body))) if row else dream_talk.fresh()
        if talk.get("private"):   # the therapist was given earlier therapy for it
            _opened(who, proof)
        return {**dream_sessions.page(talk), **now}
    return {"sealed": row.body if row else "", "rev": row.rev if row else 0, **now}


async def ask(who, proof: str, uid, dream, talk, act, notes) -> dict:
    """The next step of a locked dream's talk, from what its owner's device sent of it. Nothing is kept: the device
    seals the answer and sends it back (`keep_talk`)."""
    d = await asyncio.to_thread(_dream, who, uid, proof)
    dream, talk, act = clean(dream), dream_talk.whole(talk), act if isinstance(act, dict) else None
    waits = bool(talk["turns"]) and talk["turns"][-1]["by"] == "me"
    return await dream_sessions.begin(who, d.uid, dream_sessions.step(
        who, proof, d.uid, dream, talk, said=waits, act=act, locked=notes if isinstance(notes, list) else []), bring=(act or {}).get("do") == "bring")


async def later(who, proof: str, uid, ident) -> dict:
    """What came of a step that took longer than one request may."""
    d = await asyncio.to_thread(_dream, who, uid, proof)
    return await dream_sessions.later(who, d.uid, ident)


def keep_talk(who, proof: str, uid, sealed, rev) -> dict:
    from .models import DreamPart

    sealed = str(sealed or "")
    if len(sealed) > MOST_PART or not SEALED.fullmatch(sealed):
        raise ValueError("That talk did not arrive sealed, so it was not kept.")
    d, now = _dream(who, uid, proof), time.time()
    if d.open:
        raise Clash("This dream was opened on another device.")
    row = d.parts.filter(kind="talk").first()
    if (row.rev if row else 0) != rev:
        raise Clash("This talk went on, on another device.")
    if row is None:
        DreamPart.objects.create(dream=d, kind="talk", body=sealed, changed_at=now)
    elif not DreamPart.objects.filter(pk=row.pk, rev=rev).update(body=sealed, rev=rev + 1, changed_at=now):
        raise Clash("This talk went on, on another device.")
    type(d).objects.filter(pk=d.pk).update(talked=True)
    return {"rev": rev + 1}


# ---- the journal's own settings ----

def settings(who, body: dict) -> dict:
    j = begin(who)
    if "style" in body:
        own = str(body.get("style") or "").strip()[:dream_pictures.MOST_STYLE]
        j.style = "" if own == dream_pictures.STYLE else own
    if body.get("told") is True and not j.told_at:
        j.told_at = time.time()
    if "model" in body:
        from . import media, modeldefaults

        if not modeldefaults.may_change(who):
            raise ValueError("Only an administrator of this Rouh picks what draws.")
        try:
            media.put(str(who.org_id), dream_pictures.ROLE, str(body.get("model") or ""), by="the dream journal")
        except media.Refused as exc:
            raise ValueError(str(exc)) from None
    j.save(update_fields=["style", "told_at"])
    return about(who, j)


def about(who, j) -> dict:
    """What works here: hearing and drawing, how dreams are drawn, and whether their owner knows who reads a locked one."""
    from .config import config

    return {"hears": bool(config.elevenlabs_api_key), "style": (j.style if j else "") or dream_pictures.STYLE, "original_style": dream_pictures.STYLE,
            "told": bool(j and j.told_at), "draws": dream_pictures.who_reads(who)}
