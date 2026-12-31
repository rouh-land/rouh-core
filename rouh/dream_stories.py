"""The dream journal's dreams as stories: open and locked ones, their pictures and titles, and exploring them.

`dream_journal.py` keeps the lock. This is everything a dream has besides it, and one rule runs through it all: **what
a dream has is kept the way the dream is.**

‹owner›, 31 December 2026: "I think some dreams need to be locked away, and some can stay out in the open. Don't force
me to come up with a password before I have even started using this."

- **An open dream** needs no lock to exist. Its words, title, emoji, picture and chat are kept with this Rouh's own
  key (`encryption.box`), so a copy of the database alone says nothing, and Rouh can read them: that is how its
  picture and title come by themselves. They go to no other part of Rouh: not to memory, search, the chats or a log.
- **A locked dream** is sealed with the journal's public key, by the device that wrote it, and so is everything it
  has. Nothing is made of it by itself. When its owner asks for a picture or a question, with the journal open and
  after being told who reads it, their device sends the words along with the ask; they are in this process's memory
  while it is answered, and what comes of it is sealed (`seal`) before it is kept.
- **Locking an open dream** seals all it has in one step and writes over what could be read (`lock`). Copies of this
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

from . import dream_pictures, dream_talk
from .dream_journal import PAGE, SEALED, UID, Clash, Gone, Locked, _b64, _have, _journal, _opened

log = logging.getLogger("rouh.dreams")

#: The most words one dream may be, in characters.
MOST_WORDS = 100_000
#: What a dream has beside itself (`models.DreamPart`): its picture wide and small, what a locked one's picture said
#: its title and emoji are, and its chat with the conclusions.
PARTS = ("big", "small", "said", "talk")
#: The most a sealed part may be: a picture as wide as a page.
MOST_PART = 4_000_000
#: A picture not come after this long is not coming.
DRAWING = 20 * 60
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
            "drawn_at": d.drawn_at, "why": d.picture_why, "talked": d.talked}
    if d.open:
        return {**said, **json.loads(_read(d.open))}
    return {**said, "day": d.day, "sealed": d.sealed, "said": (parts or {}).get(d.id, "")}


def _shut(d) -> dict:
    """A locked dream while the journal is locked: that there is one, and its day."""
    return {"uid": d.uid, "locked": True, "shut": True, "day": d.day, "saved_at": d.saved_at}


def _state_of(d) -> str:
    if d.picture == "drawing" and _key(d) not in _tasks:
        # Begun by a process that is no more. An open one is begun again (`again`); a locked one's words are gone.
        return "drawing" if d.open and time.time() - d.picture_at < DRAWING else "failed"
    return d.picture


def page(who, proof: str = "", before: int = 0) -> dict:
    """A page of dreams, the newest kept first. Of a locked one there is only its day until the journal is open."""
    from .models import DreamPart

    j = _journal(who)
    if j is None:
        return {"dreams": [], "next": 0, "total": 0}
    rows = j.dreams.order_by("-id")
    if proof:
        _opened(who, proof)
    got = list((rows.filter(id__lt=before) if before else rows)[:PAGE + 1])
    now = got[:PAGE]
    sealed = [d.id for d in now if not d.open] if proof else []
    said = dict(DreamPart.objects.filter(dream_id__in=sealed, kind="said").values_list("dream_id", "body")) if sealed else {}  # bounded: one page of dreams
    return {"dreams": [shown(d, said) if d.open or proof else _shut(d) for d in now], "next": now[-1].id if len(got) > PAGE else 0, "total": rows.count()}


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
        row, made = Dream.objects.get_or_create(journal=j, uid=uid, defaults={"sealed": "", "open": kept, "saved_at": now, "changed_at": now})
        if not made and (not row.open or json.loads(_read(row.open))["words"] != d["words"]):
            raise Clash("Another dream has that number.")
        return {**shown(row), "new": made}
    if not j.dreams.filter(uid=uid, rev=rev).exclude(open="").update(open=kept, rev=rev + 1, changed_at=now):
        if j.dreams.filter(uid=uid).exists():
            raise Clash("This dream was changed on another device.")
        raise Gone("That dream is not here any more.")
    return shown(j.dreams.get(uid=uid))


def delete(who, proof: str, uid) -> dict:
    d = _dream(who, uid, proof)
    task = _tasks.pop(_key(d), None)
    if task is not None:
        task.get_loop().call_soon_threadsafe(task.cancel)
    d.delete()
    return {"ok": True}


# ---- locking and opening one ----

def lock(who, uid) -> dict:
    """Seal an open dream and all it has. Needs the journal to have a lock, and nothing opened."""
    from django.db import transaction

    with transaction.atomic():
        j = _have(who, lock=True)
        if not j.public_key:
            raise Clash("Choose a PIN first.")
        d = _dream(who, uid, change=True)
        if d.open:
            now = time.time()
            plain = json.loads(_read(d.open))
            d.sealed = seal(j.public_key, d.uid, json.dumps({"v": 1, **plain}, ensure_ascii=False))
            for part in d.parts.select_for_update():
                part.body, part.rev, part.changed_at = seal(j.public_key, f"{d.uid} {part.kind}", _read(part.body)), part.rev + 1, now
                part.save(update_fields=["body", "rev", "changed_at"])
            d.open, d.day, d.rev, d.changed_at = "", plain["date"], d.rev + 1, now
            d.save(update_fields=["open", "day", "sealed", "rev", "changed_at"])
    return {**shown(d), "copies": copies()}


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


def unlock(who, proof: str, uid, given, parts, rev) -> dict:
    """Keep a locked dream open from now on, from what its owner's device read of it."""
    from django.db import transaction

    from .models import DreamPart

    plain, now = clean(given), time.time()
    parts = parts if isinstance(parts, dict) else {}
    with transaction.atomic():
        _opened(who, proof)
        d = _dream(who, uid, proof, change=True)
        if d.open or d.rev != rev:
            raise Clash("This dream was changed on another device.")
        have = set(d.parts.values_list("kind", flat=True))
        d.parts.all().delete()
        for kind in PARTS:
            body = parts.get(kind)
            if kind == "said" or kind not in have:
                continue
            if not isinstance(body, str) or not body or len(body) > MOST_PART:
                raise ValueError("The dream did not arrive whole. Try again.")
            DreamPart.objects.create(dream=d, kind=kind, body=_keep(body), changed_at=now)
        d.open, d.sealed, d.day, d.rev, d.changed_at = _keep(json.dumps(plain, ensure_ascii=False)), "", "", d.rev + 1, now
        d.save(update_fields=["open", "sealed", "day", "rev", "changed_at"])
    return shown(d)


def _put(d, kind: str, plain: str) -> None:
    """Keep a part of a dream the way the dream is kept now, whatever it was when the work began."""
    from .models import DreamPart

    j = d.journal
    body = _keep(plain) if d.open else seal(j.public_key, f"{d.uid} {kind}", plain)
    row, made = DreamPart.objects.get_or_create(dream=d, kind=kind, defaults={"body": body, "changed_at": time.time()})
    if not made:
        DreamPart.objects.filter(pk=row.pk).update(body=body, rev=row.rev + 1, changed_at=time.time())


def part(who, proof: str, uid, kind: str) -> tuple[str, bool]:
    """A part of a dream, and whether it is sealed."""
    d = _dream(who, uid, proof)
    body = d.parts.filter(kind=kind if kind in PARTS else "").values_list("body", flat=True).first()
    if body is None:
        raise Gone("There is nothing there yet.")
    return (_read(body), False) if d.open else (body, True)


# ---- the picture ----

def _key(d) -> str:
    return f"{d.journal_id}:{d.uid}"


def _start(who, d, words: str, *, titled: bool) -> None:
    task = asyncio.get_running_loop().create_task(_draw(who, d.pk, words, titled))
    _tasks[_key(d)] = task
    task.add_done_callback(lambda t, k=_key(d): _tasks.pop(k, None) if _tasks.get(k) is t else None)


async def picture(who, proof: str, uid, words: str = "", *, by_itself: bool = False) -> dict:
    """Begin a dream's picture. A locked dream's words come with the ask; an open one's are read here."""

    def ready():
        j = _have(who)
        d = _dream(who, uid, proof)
        if by_itself and (not j.auto or not d.open or d.picture):
            return d, None, True
        if not dream_pictures.who_reads(str(who.org_id))["draws"]:
            if by_itself:
                return d, None, True
            raise ValueError("There is no picture server here. One is added on the Models page, under Providers.")
        if _key(d) in _tasks:
            return d, None, True
        if sum(k.startswith(f"{j.pk}:") for k in _tasks) >= MOST_DRAWING:
            raise ValueError("Many pictures are being drawn already. Ask for this one when they are done.")
        if d.open:
            plain = json.loads(_read(d.open))
            said, titled = plain["words"], bool(plain["title"])
        else:
            said, titled = str(words or "").strip()[:MOST_WORDS], False
            if not said:
                raise ValueError("The dream did not arrive whole. Try again.")
        d.picture, d.picture_at, d.picture_why = "drawing", time.time(), ""
        d.save(update_fields=["picture", "picture_at", "picture_why"])
        return d, said, titled

    d, said, titled = await asyncio.to_thread(ready)
    if said:
        _start(who, d, said, titled=titled)
    return await asyncio.to_thread(one, who, proof, uid)


async def again(who, page_: dict) -> None:
    """Begin again the open pictures a restart of Rouh cut short, when their page is looked at."""

    def cut():
        uids = [d["uid"] for d in page_["dreams"] if d.get("picture") == "drawing"]
        rows = _have(who).dreams.filter(uid__in=uids).exclude(open="") if uids else []
        return [(d, json.loads(_read(d.open))) for d in rows if _key(d) not in _tasks]  # bounded: a page's few being drawn

    if any(d.get("picture") == "drawing" for d in page_["dreams"]):
        for d, plain in await asyncio.to_thread(cut):
            _start(who, d, plain["words"], titled=bool(plain["title"]))


async def _draw(who, pk: int, words: str, titled: bool) -> None:
    from .models import Dream

    def named(said: dict) -> str:
        """Its title and emoji, before the picture is there. Gives back the journal's own style."""
        from django.db import transaction

        with transaction.atomic():
            d = Dream.objects.select_related("journal").select_for_update(of=("self",)).get(pk=pk)
            if d.open:
                plain = json.loads(_read(d.open))
                plain["emoji"] = said["emoji"] or plain["emoji"]
                plain["title"] = plain["title"] or said["title"]
                d.open = _keep(json.dumps(plain, ensure_ascii=False))
                d.rev += 1
                d.save(update_fields=["open", "rev"])
            else:
                _put(d, "said", json.dumps({"emoji": said["emoji"], "title": said["title"]}, ensure_ascii=False))
            return d.journal.style

    def drawn(big: bytes, small: bytes) -> None:
        from django.db import transaction

        with transaction.atomic():
            d = Dream.objects.select_related("journal").select_for_update(of=("self",)).get(pk=pk)
            _put(d, "big", base64.b64encode(big).decode())
            _put(d, "small", base64.b64encode(small).decode())
            now = time.time()
            Dream.objects.filter(pk=pk).update(picture="ready", drawn_at=now, picture_why="")

    def failed(why: str) -> None:
        Dream.objects.filter(pk=pk).update(picture="failed", picture_why=why)

    try:
        said = await dream_pictures.read(words, who=who)
        style = await asyncio.to_thread(named, said)
        big, small = await dream_pictures.draw(said["scene"], own_style=style, who=who)
        await asyncio.to_thread(drawn, big, small)
    except dream_pictures.NoPicture as exc:
        await asyncio.to_thread(failed, str(exc))
    except Dream.DoesNotExist:
        return
    except Exception as exc:  # noqa: BLE001 - said by its kind alone: its own words could hold the dream
        log.error("a dream's picture failed: %s", type(exc).__name__)
        await asyncio.to_thread(failed, "The picture did not come out. Try again.")


# ---- exploring it ----

def _fresh() -> dict:
    return {"turns": [], "conclusions": []}


def told(talk: dict, got: dict) -> dict:
    """The chat with what was just said added, and the conclusion if it changed: the earlier ones stay."""
    now = time.time()
    turn = {"by": "rouh", "said": got["say"], "at": now}
    if got["help"]:
        turn["help"] = got["help"]
    last = talk["conclusions"][-1]["said"] if talk["conclusions"] else ""
    if got["conclusion"] and got["conclusion"] != last:
        talk["conclusions"].append({"said": got["conclusion"], "at": now})
        turn["conclusion"] = got["conclusion"]
    talk["turns"].append(turn)
    return talk


async def say(who, uid, said: str) -> dict:
    """The next step of an open dream's chat: what the person said is kept first, then answered."""
    words = str(said or "").strip()[:dream_talk.MOST_SAID]

    def take():
        d = _dream(who, uid)
        if not d.open:
            raise Locked("Open the journal first.")
        body = d.parts.filter(kind="talk").values_list("body", flat=True).first()
        talk = json.loads(_read(body)) if body else _fresh()
        if words:
            if len(talk["turns"]) >= dream_talk.MOST_TURNS:
                raise ValueError("This chat is as long as it can be. Its conclusion stays.")
            talk["turns"].append({"by": "me", "said": words, "at": time.time()})
            _put(d, "talk", json.dumps(talk, ensure_ascii=False))
        return d, json.loads(_read(d.open)), talk

    def keep(pk, talk):
        from .models import Dream

        d = Dream.objects.select_related("journal").get(pk=pk)
        _put(d, "talk", json.dumps(talk, ensure_ascii=False))
        Dream.objects.filter(pk=pk).update(talked=True)

    d = await asyncio.to_thread(_dream, who, uid)
    async with _talking.setdefault(d.pk, asyncio.Lock()):
        d, dream, talk = await asyncio.to_thread(take)
        if talk["turns"] and talk["turns"][-1]["by"] == "rouh":
            return talk   # nothing new was said, so nothing more is asked
        now = talk["conclusions"][-1]["said"] if talk["conclusions"] else ""
        talk = told(talk, await dream_talk.next_message(dream, talk["turns"], now, who=who))
        await asyncio.to_thread(keep, d.pk, talk)
    return talk


def talk_of(who, proof: str, uid) -> dict:
    d = _dream(who, uid, proof)
    row = d.parts.filter(kind="talk").first()
    if d.open:
        return json.loads(_read(row.body)) if row else _fresh()
    return {"sealed": row.body if row else "", "rev": row.rev if row else 0}


async def ask(who, proof: str, uid, dream, talk) -> dict:
    """The next step of a locked dream's chat, from what its owner's device sent of it. Nothing is kept: the device
    seals the answer and sends it back (`keep_talk`)."""
    await asyncio.to_thread(_dream, who, uid, proof)
    dream = clean(dream)
    talk = talk if isinstance(talk, dict) else {}
    turns = dream_talk.heard(talk.get("turns"))
    return await dream_talk.next_message(dream, turns, str(talk.get("conclusion") or ""), who=who)


def keep_talk(who, proof: str, uid, sealed, rev) -> dict:
    from .models import DreamPart

    sealed = str(sealed or "")
    if len(sealed) > MOST_PART or not SEALED.fullmatch(sealed):
        raise ValueError("That chat did not arrive sealed, so it was not kept.")
    d, now = _dream(who, uid, proof), time.time()
    if d.open:
        raise Clash("This dream was opened on another device.")
    row = d.parts.filter(kind="talk").first()
    if (row.rev if row else 0) != rev:
        raise Clash("This chat went on, on another device.")
    if row is None:
        DreamPart.objects.create(dream=d, kind="talk", body=sealed, changed_at=now)
    elif not DreamPart.objects.filter(pk=row.pk, rev=rev).update(body=sealed, rev=rev + 1, changed_at=now):
        raise Clash("This chat went on, on another device.")
    type(d).objects.filter(pk=d.pk).update(talked=True)
    return {"rev": rev + 1}


# ---- the journal's own settings ----

def settings(who, body: dict) -> dict:
    j = begin(who)
    if "style" in body:
        own = str(body.get("style") or "").strip()[:dream_pictures.MOST_STYLE]
        j.style = "" if own == dream_pictures.STYLE else own
    if "auto" in body:
        j.auto = body.get("auto") is True
    j.save(update_fields=["style", "auto"])
    return about(who, j)


def about(who, j) -> dict:
    """What works here: hearing and drawing, and how dreams are drawn."""
    from .config import config

    return {"hears": bool(config.elevenlabs_api_key), "style": (j.style if j else "") or dream_pictures.STYLE, "original_style": dream_pictures.STYLE,
            "auto": j.auto if j else True, "draws": dream_pictures.who_reads(str(who.org_id))}
