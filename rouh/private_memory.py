"""Private sections of memory: what somebody keeps for one purpose, which ordinary memory never reads.

‹owner›, 1 January 2027: "the memory needs to have segregation. The therapy data can't be locked from memory and
excluded, it still needs to be in there but should be excluded on the daily calls and accessing them should be behind a
passphrase so to say." There is one section, `therapy`: what was said about his dreams and concluded, the therapist's
notes, and his earlier therapy material. Another one would be a name more in `SECTIONS`.

**One way only.** Nothing of it is in the `synapse` schema, where every search, look-up, tool, brief, nightly dream,
copy and export reads, so none of them can meet it: there is no rule to forget. The therapist reads ordinary memory
(`life`), and nothing of what it asked is written down there.

**Who can read it.** A section has a key pair of its own. Everything is sealed with the public half, so a note is
kept with the journal shut. The private half is sealed for the lock of the dream journal (`rouh/dream_journal.py`):
only the owner's device opens it, after Face ID, a fingerprint or the PIN, and hands it over for as long as the
journal is open (`open_`). It is then in this process's memory and nowhere else, until the journal is locked, nobody
has read for `IDLE` seconds, or Rouh starts again. Every reading also asks for the journal's proof, which no code here
has. What it does not stop: whoever controls the whole machine can use the journal's spare key
(`rouh/dream_recovery.py`) or read this process's memory while the section is open.

**No lock yet.** Notes are kept all the same, with the private half under this Rouh's own key until there is a lock,
and then sealed for it and the other copy gone. Reading back asks for a lock first (`NoLock`).

**A locked dream.** What was said about it leaves with it, in the transaction that locks it (`dream_locked`), and notes
tied to it are not read until it is open again; deleted, they go.

**His earlier material** is found and moved by `rouh/private_moving.py`.

Nothing here logs, traces or counts aloud.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import math
import re
import secrets
import struct
import threading
import time
from collections import Counter

log = logging.getLogger("rouh.private_memory")

THERAPY = "therapy"
SECTIONS = (THERAPY,)
#: What a note can be. `exploration` is what was said about one dream, `moved` came out of ordinary memory, and
#: `doubtful` is only a pointer to something still there, for its owner to sort.
NOTES = ("note", "insight", "theme", "association", "thread")
#: How long a section stays open with nobody reading it.
IDLE = 20 * 60
#: The most one thing may be, in characters, and how much of it a finding hands over.
MOST = 400_000
GIVEN = 1_600
#: What the seal of a section's own key is about (`dream_stories.seal`), and what an item's is.
KEY_ABOUT = "private section"


class Closed(Exception):
    """The section is not open now: the journal is locked, or Rouh has started again since."""


class NoLock(Exception):
    """There is no lock yet, so nothing is read back."""


class Kept(Exception):
    """The dream this is about is locked, so nothing about it is kept in memory."""


class _Opened:
    """One section, open: its key and what is in it, in this process only."""

    def __init__(self, key: str):
        self.key, self.touched = key, time.time()
        self.things: dict[str, dict] = {}   # uid -> what was sealed, with its `pieces`
        self.lock = threading.RLock()


_open: dict[int, _Opened] = {}
_sweeper: threading.Timer | None = None
_guard = threading.Lock()


# ---- sealing and opening ----

def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(t: str) -> bytes:
    return base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))


def _pair() -> tuple[str, str]:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return _b64(public), _b64(key.private_numbers().private_value.to_bytes(32, "big"))


def _private(key: str):
    from cryptography.hazmat.primitives.asymmetric import ec

    return ec.derive_private_key(int.from_bytes(_unb64(key), "big"), ec.SECP256R1())


def _fits(key: str, public_key: str) -> bool:
    from cryptography.hazmat.primitives import serialization

    try:
        raw = _private(key).public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(_b64(raw), public_key)


def _unseal(private, public_key: str, about: str, sealed: str) -> str:
    """What `dream_stories.seal` sealed."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    _, eph, iv, ct = sealed.split(".")
    point = _unb64(eph)
    shared = private.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point))
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=point + _unb64(public_key), info=b"rouh dream journal: dream").derive(shared)
    return AESGCM(key).decrypt(_unb64(iv), _unb64(ct), f"dream {about}".encode()).decode()


# ---- the section ----

def _name(section: str) -> str:
    if section not in SECTIONS:
        raise ValueError("There is no such section.")
    return section


def section_of(who, section: str = THERAPY, *, make: bool = False):
    """This person's section, in step with their journal's lock, or None."""
    from django.db import transaction

    from . import dream_stories, encryption
    from .dream_journal import _journal
    from .models import PrivateSection

    j = dream_stories.begin(who) if make else _journal(who)
    if j is None:
        return None
    row = PrivateSection.objects.filter(journal=j, name=_name(section)).first()
    if row is not None and row.for_lock != j.public_key:
        with transaction.atomic():
            row = PrivateSection.objects.select_for_update().get(pk=row.pk)
            if row.for_lock and row.for_lock != j.public_key:
                # Its lock was erased by its owner, with every way to open it: nothing in it can be read by anybody.
                _open.pop(row.pk, None)
                row.delete()
                row = None
            elif j.public_key:
                key = encryption.box().open_(row.private_key_sealed)
                row.private_key_sealed, row.for_lock = dream_stories.seal(j.public_key, KEY_ABOUT, key), j.public_key
                row.save(update_fields=["private_key_sealed", "for_lock"])
    if row is None and make:
        public, key = _pair()
        kept = dream_stories.seal(j.public_key, KEY_ABOUT, key) if j.public_key else encryption.box().seal(key)
        row, _ = PrivateSection.objects.get_or_create(journal=j, name=section, defaults={
            "public_key": public, "private_key_sealed": kept, "for_lock": j.public_key, "made_at": time.time(),
            "salt_sealed": encryption.box().seal(secrets.token_hex(32))})
    return row


def lock_made(who) -> None:
    """The journal was just given a lock: what had none is sealed for it now, in the same transaction."""
    for name in SECTIONS:
        section_of(who, name)


def state(who, proof: str = "", section: str = THERAPY) -> dict:
    """What the journal's page needs to open it. Without the proof: only whether there is a lock."""
    from .dream_journal import _journal, _opened
    from .private_moving import busy

    j = _journal(who)
    lock = bool(j and j.public_key)
    if not lock or not proof:
        return {"lock": lock, "open": False}
    _opened(who, proof)
    row = section_of(who, section)
    if row is None:
        return {"lock": True, "open": False, "empty": True}
    return {"lock": True, "open": row.pk in _open, "empty": False, "sealed_key": row.private_key_sealed, "about": KEY_ABOUT,
            "asked": bool(row.asked_at), "looking": busy(row)}


def open_(who, proof: str, key: str, section: str = THERAPY) -> dict:
    """Open it, with the private half as the owner's device unsealed it."""
    from .dream_journal import _opened
    from .private_moving import busy

    _opened(who, proof)
    row = section_of(who, section)
    if row is None:
        return {"open": False, "empty": True}
    key = str(key or "").strip()   # a seal pads what is in it with spaces
    if not _fits(key, row.public_key):
        raise ValueError("That does not open it. Lock the journal and open it again.")
    _talks(who, row)
    here = _Opened(key)
    _unsealed(row, here, row.items.all())
    _open[row.pk] = here
    _watch()
    threading.Thread(target=_fill, args=(who, row, here), name="private-meaning", daemon=True).start()
    return {"open": True, "empty": False, "asked": bool(row.asked_at), "looking": busy(row)}


def close(who, section: str = THERAPY) -> dict:
    """Shut it. Asks for nothing: shutting is always allowed."""
    row = section_of(who, section)
    if row is not None:
        _open.pop(row.pk, None)
    return {"open": False}


def _watch() -> None:
    global _sweeper

    def look():
        global _sweeper
        now = time.time()
        for pk in [pk for pk, o in list(_open.items()) if now - o.touched > IDLE]:
            _open.pop(pk, None)
        with _guard:
            _sweeper = None
        if _open:
            _watch()

    with _guard:
        if _sweeper is None:
            _sweeper = threading.Timer(30, look)
            _sweeper.daemon = True
            _sweeper.start()


def _reading(who, proof: str, section: str):
    """The section and what is open of it, for somebody who can show the journal is open."""
    from .dream_journal import _journal, _opened

    j = _journal(who)
    if j is None or not j.public_key:
        raise NoLock("Set a PIN for the dream journal first. Then your earlier therapy can be read back.")
    _opened(who, proof)
    row = section_of(who, section)
    here = row and _open.get(row.pk)
    if row is not None and here is None:
        raise Closed("The therapy memory is closed.")
    if here is not None:
        here.touched = time.time()
    return row, here


def _readable(row, here) -> dict[str, dict]:
    """What may be read now: nothing about a dream that is locked, or that was deleted meanwhile."""
    from django.db.models import Q

    live = set(row.items.filter(Q(dream=None) | ~Q(dream__open="")).values_list("uid", flat=True))  # bounded: one person's own therapy
    with here.lock:
        new = live - here.things.keys()
    if new:   # put in by another process since it was opened
        _unsealed(row, here, row.items.filter(uid__in=new))
    with here.lock:
        return {uid: t for uid, t in here.things.items() if uid in live}


def _unsealed(row, here, items) -> None:
    """What these items say, into what is open."""
    private = _private(here.key)
    for uid, sealed in items.values_list("uid", "sealed"):  # bounded: one person's own therapy, opened once
        try:
            thing = _ready(json.loads(_unseal(private, row.public_key, uid, sealed)))
            with here.lock:
                here.things.setdefault(uid, thing)
        except Exception as exc:  # noqa: BLE001 - one that does not open never hides the others
            log.error("a private item did not open: %s", type(exc).__name__)


# ---- putting in ----

def _put(who, section: str, uid: str, thing: dict, dream=None):
    """Seal one thing into a section, in place of the one with its uid."""
    from . import dream_stories
    from .models import PrivateItem

    row = section_of(who, section, make=True)
    sealed = dream_stories.seal(row.public_key, uid, json.dumps(thing, ensure_ascii=False))
    PrivateItem.objects.update_or_create(section=row, uid=uid, defaults={"sealed": sealed, "dream": dream, "stored_at": time.time()})
    here = _open.get(row.pk)
    if here is not None:
        with here.lock:
            here.things[uid] = _ready(dict(thing))
    return row


def _clean(text) -> str:
    return str(text or "").replace("\x00", "").strip()[:MOST]


def _dream_of(who, uid: str):
    """The open dream this is about, held so it cannot be locked meanwhile; None for none."""
    from .dream_journal import Gone, _journal

    if not uid:
        return None
    j = _journal(who)
    d = j and j.dreams.select_for_update().filter(uid=str(uid)).first()
    if not d:
        raise Gone("That dream is not here any more.")
    if not d.open:
        raise Kept("That dream is locked, so nothing about it is kept in memory.")
    return d


def save(who, what: str, *, kind: str = "note", title: str = "", dream: str = "", when: str = "", section: str = THERAPY) -> str:
    """Keep a note. Works with the journal shut, and with no lock at all. Gives back its id."""
    from django.db import transaction

    what = _clean(what)
    if not what:
        raise ValueError("There is nothing to keep.")
    if kind not in NOTES:
        raise ValueError("That is not a kind of note.")
    thing = {"kind": kind, "title": " ".join(str(title or "").split())[:200], "what": what, "when": str(when or _today())[:10],
             "from": "the therapist", "dream": str(dream or "")}
    if kind == "thread":
        thing["open"] = True
    _meaning(who, thing)   # before anything is held: it can take a moment
    uid = _b64(secrets.token_bytes(12))
    with transaction.atomic():
        _put(who, section, uid, thing, _dream_of(who, dream))
    return uid


def exploration(who, dream_uid: str, text: str, *, section: str = THERAPY) -> None:
    """What was said about one open dream, and concluded: whole, in place of what was kept of it before."""
    from django.db import transaction

    from . import dream_stories

    uid = f"explored-{dream_uid}"
    what = _clean(text)
    with transaction.atomic():
        d = _dream_of(who, dream_uid)
        said = json.loads(dream_stories._read(d.open))
    thing = {"kind": "exploration", "title": said.get("title") or "", "what": what, "when": said.get("date") or "",
             "from": "talking a dream over", "dream": dream_uid}
    if what:
        _meaning(who, thing)
    with transaction.atomic():
        d = _dream_of(who, dream_uid)
        if what:
            _put(who, section, uid, thing, d)
        else:
            _take(who, section, uid)


def _talks(who, row) -> None:
    """Conversations about open dreams that are newer than what is kept of them here, brought in. One that will not
    come never keeps the section shut."""
    from . import dream_stories
    from .models import DreamPart

    have = dict(row.items.filter(uid__startswith="explored-").values_list("uid", "stored_at"))  # bounded: one for each dream
    for part in DreamPart.objects.filter(dream__journal_id=row.journal_id, kind="talk", picture=None).exclude(  # bounded: one person's open dreams
            dream__open="").select_related("dream"):
        if part.changed_at <= have.get(f"explored-{part.dream.uid}", 0):
            continue
        try:
            exploration(who, part.dream.uid, told(json.loads(dream_stories._read(part.body))))
        except Exception as exc:  # noqa: BLE001
            log.error("a conversation about a dream could not be kept: %s", type(exc).__name__)


def told(talk: dict) -> str:
    """A conversation about a dream as words: who said what, what was found in each theme, and the closing reading."""
    lines = [f"{'Rouh asked' if t.get('by') == 'rouh' else 'I said'}: {t.get('said')}" for t in talk.get("turns") or [] if t.get("said")]
    ends = [c for c in talk.get("conclusions") or [] if c.get("said")]
    found = [f"{t['name']}: {t['found']}" for t in talk.get("themes") or [] if t.get("found")]
    read = (talk.get("readings") or [{}])[-1]
    said = [read["head"], *(c["said"] + {True: " (I said this fits.)", False: " (I said this does not fit.)"}.get(c.get("fits"), "") + (f" {c['his']}" if c.get("his") else "")
                            for c in read["claims"]), read.get("open") or ""] if read.get("head") else []
    return "\n\n".join(lines + ([f"Concluded: {ends[-1]['said']}"] if ends else []) + found + [s for s in said if s])


def dream_locked(who, dream_uid: str) -> None:
    """A dream is being locked: what was said about it goes, in the same transaction. Its notes stay sealed and unread."""
    for name in SECTIONS:
        _take(who, name, f"explored-{dream_uid}")


def _take(who, section: str, uid: str) -> bool:
    row = section_of(who, section)
    if row is None:
        return False
    here = _open.get(row.pk)
    if here is not None:
        with here.lock:
            here.things.pop(uid, None)
    return bool(row.items.filter(uid=uid).delete()[0])


# ---- finding: words and meaning, over what is open ----

_WORD = re.compile(r"\w+", re.UNICODE)


def _today() -> str:
    from . import clock

    return clock.now().date().isoformat()


def _stem(w: str) -> str:
    """A word without its ending, roughly, in Bulgarian and in English alike."""
    return w if len(w) < 5 else w[:max(4, len(w) - 3)]


def _words(text: str) -> list[str]:
    return [_stem(w) for w in _WORD.findall(text.lower()) if len(w) > 2]


def _pieces(thing: dict) -> list[str]:
    from .synapse import text as tx

    body = tx.passages(thing["what"], 400, 50) or [thing["what"]]
    return [(f"{thing.get('title') or ''}\n" if thing.get("title") else "") + b for b in body]


def _ready(thing: dict) -> dict:
    """A thing with what searching it needs."""
    pieces = _pieces(thing)
    vecs = [_unpack(v) for v in thing.get("vecs") or []]
    if len(vecs) != len(pieces):
        vecs = []
    thing["pieces"] = [{"text": t, "words": Counter(_words(t)), "vec": vecs[n] if vecs else None} for n, t in enumerate(pieces)]
    return thing


def _pack(vec) -> str:
    return _b64(struct.pack(f"<{len(vec)}e", *vec))


def _unpack(t: str) -> tuple:
    raw = _unb64(t)
    return struct.unpack(f"<{len(raw) // 2}e", raw)


def _memory(who) -> dict | None:
    from .synapse import db, master

    return master.of(who.org_id, who.user_id) if db.ready() else None


def _meaning(who, thing: dict) -> bool:
    """Its vectors, made as ordinary memory makes its own and sealed with it. Without them it is found by its words."""
    from . import llmlog
    from .synapse import ai, datasets, vectors

    try:
        ds = _memory(who)
        if ds is None:
            return False
        space, by = vectors.maker(ds["id"], "document")
        if not ai.can_embed(by):
            return False
        with llmlog.about(private=True, source="private"):
            got = ai.embed(_pieces(thing), model=by, purpose="embed_passages", owner=datasets.owner_of(ds))
        thing["vecs"], thing["space"] = [_pack(v) for v in got], space
        return True
    except Exception as exc:  # noqa: BLE001 - by its kind alone: an error's words can quote what it was about
        log.warning("a private note waits for its meaning: %s", type(exc).__name__)
        return False


def _fill(who, row, here: _Opened) -> None:
    """What was kept without vectors, or with those of another model, given them while the section is open."""
    from django.db import connection

    from . import dream_stories
    from .synapse import vectors

    try:
        ds = _memory(who)
        space = vectors.maker(ds["id"], "document")[0] if ds else ""
        for uid, t in list(here.things.items()):
            if _open.get(row.pk) is not here or not space:
                return
            if t.get("space") == space and t["pieces"][0]["vec"] is not None:
                continue
            new = {k: v for k, v in t.items() if k != "pieces"}
            if not _meaning(who, new):
                return
            sealed = dream_stories.seal(row.public_key, uid, json.dumps(new, ensure_ascii=False))
            with here.lock:
                if here.things.get(uid) is t and row.items.filter(uid=uid).update(sealed=sealed):
                    here.things[uid] = _ready(new)
    except Exception as exc:  # noqa: BLE001
        log.warning("private notes wait for their meaning: %s", type(exc).__name__)
    finally:
        connection.close()


def _near(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) or 1.0)


def _nearest(q, pieces: list[dict]) -> list[float]:
    try:
        import numpy as np
    except ImportError:
        return [_near(q, p["vec"]) if p["vec"] and len(p["vec"]) == len(q) else 0.0 for p in pieces]
    out = [0.0] * len(pieces)
    with_ = [n for n, p in enumerate(pieces) if p["vec"] and len(p["vec"]) == len(q)]
    if with_:
        m = np.asarray([pieces[n]["vec"] for n in with_], dtype="float32")
        v = np.asarray(q, dtype="float32")
        got = (m @ v) / (np.linalg.norm(m, axis=1) * np.linalg.norm(v) + 1e-9)
        for n, x in zip(with_, got):
            out[n] = float(x)
    return out


def _search(who, things: dict[str, dict], about: str) -> list[tuple[str, str]]:
    """(uid, the passage that fits best), best first."""
    from . import llmlog
    from .synapse import datasets, sleepdreams, vectors

    flat = [(uid, p) for uid, t in things.items() for p in t["pieces"]]
    asked = list(dict.fromkeys(_words(about)))
    if not flat or not about.strip():
        return []
    # By words, as BM25 weighs them.
    many, mean = len(flat), sum(sum(p["words"].values()) for _, p in flat) / len(flat) or 1.0
    df = {w: sum(1 for _, p in flat if p["words"][w]) for w in asked}
    said = []
    for _, p in flat:
        long = 1.2 * (0.25 + 0.75 * sum(p["words"].values()) / mean)
        said.append(sum(math.log(1 + (many - df[w] + 0.5) / (df[w] + 0.5)) * p["words"][w] * 2.2 / (p["words"][w] + long) for w in asked if p["words"][w]))
    near = [0.0] * many
    ds = _memory(who)
    if ds is not None and any(p["vec"] for _, p in flat):
        with llmlog.about(private=True, source="private"):
            v = vectors.query(ds, about[:2000], owner=datasets.owner_of(ds))
        if v["vec"]:
            near = _nearest(v["vec"], [p for _, p in flat])
    score: dict[int, float] = {}
    for values, least in ((said, 0.0), (near, sleepdreams.NEAR)):
        for rank, n in enumerate(sorted((n for n in range(many) if values[n] > least), key=lambda n: -values[n])[:80]):
            score[n] = score.get(n, 0.0) + 1 / (60 + rank)
    out: dict[str, str] = {}
    for n in sorted(score, key=lambda n: -score[n]):
        out.setdefault(flat[n][0], flat[n][1]["text"])
    return list(out.items())


def _said(uid: str, t: dict, piece: str = "") -> dict:
    what = t["what"] if len(t["what"]) <= GIVEN else (piece or t["what"])[:GIVEN]
    return {"id": uid, "kind": t["kind"], "title": t.get("title") or "", "what": what, "when": t.get("when") or "",
            "dream": t.get("dream") or "", "from": t.get("from") or "", "open": bool(t.get("open"))}


def find(who, proof: str, about: str, most: int = 8, *, section: str = THERAPY) -> list[dict]:
    """What the section has on something, best first. Only while it is open."""
    row, here = _reading(who, proof, section)
    if here is None:
        return []
    things = {u: t for u, t in _readable(row, here).items() if t["kind"] not in ("doubtful", "left")}
    return [_said(u, things[u], piece) for u, piece in _search(who, things, str(about or ""))[:max(1, min(40, int(most)))]]


def threads(who, proof: str, *, section: str = THERAPY) -> list[dict]:
    """What was left open, the newest first."""
    row, here = _reading(who, proof, section)
    got = [_said(u, t) for u, t in _readable(row, here).items() if t.get("open")] if here else []
    return sorted(got, key=lambda t: t["when"], reverse=True)


def settle(who, proof: str, uid: str, *, section: str = THERAPY) -> dict:
    """A thread that is done with."""
    row, here, t = _one(who, proof, uid, section)
    return _again(row, here, uid, {**t, "open": False})


def _again(row, here, uid: str, t: dict) -> dict:
    from . import dream_stories

    new = {k: v for k, v in t.items() if k != "pieces"}
    with here.lock:
        row.items.filter(uid=uid).update(sealed=dream_stories.seal(row.public_key, uid, json.dumps(new, ensure_ascii=False)))
        here.things[uid] = _ready(new)
    return {"ok": True}


def _one(who, proof: str, uid: str, section: str):
    from .dream_journal import Gone

    row, here = _reading(who, proof, section)
    t = _readable(row, here).get(str(uid or "")) if here else None
    if t is None:
        raise Gone("That is not here any more.")
    return row, here, t


def life(who, about: str, most: int = 8) -> list[dict]:
    """What ordinary memory knows of something, for the therapist. The question is written down nowhere: no record of
    it as a question, no trace, and nothing of it in the model log."""
    from . import llmlog
    from .synapse import datasets, search, vectors

    ds = _memory(who)
    about = " ".join(str(about or "").split())[:1000]
    if ds is None or not about:
        return []
    with llmlog.about(private=True, source="private"):
        v = vectors.query(ds, about, owner=datasets.owner_of(ds))
    got = search.hybrid(ds["id"], about, v["vec"], asker=datasets.me(ds), settings=datasets.settings(ds), model=v["model"])
    ids = [str(r["item_id"]) for r in got["items"]][:max(1, min(30, int(most)))]
    items = search.items_by_id(ds["id"], ids)
    out = []
    for i in ids:
        r = items.get(i)
        if r is None or r.get("deleted_at") is not None:
            continue
        x = r.get("xray") or {}
        gist = " ".join([x.get("gist") or "", *(c.get("c") or "" for c in (x.get("claims") or [])[:6])]).strip()
        out.append({"kind": r["kind"], "title": r["title"], "what": (gist or r["body"] or "")[:GIVEN], "when": str(r.get("said_at") or "")[:10]})
    return out


# ---- what its owner sees of it, in the journal ----

PAGE = 40


def listing(who, proof: str, *, about: str = "", before: int = 0, section: str = THERAPY) -> dict:
    """What is in it, the newest first, or what is about something; and what is waiting to be sorted. What was said
    about a dream is read on the dream's own page, so it is not said again here."""
    row, here = _reading(who, proof, section)
    if here is None:
        return {"items": [], "total": 0, "next": 0, "doubtful": []}
    things = _readable(row, here)
    doubtful = [_said(u, t) for u, t in things.items() if t["kind"] == "doubtful"]
    kept = {u: t for u, t in things.items() if t["kind"] not in ("doubtful", "left", "exploration")}
    if about.strip():
        got = [_said(u, kept[u], piece) for u, piece in _search(who, kept, about)[:PAGE]]
        return {"items": _short(got), "total": len(got), "next": 0, "doubtful": []}
    at = max(0, int(before or 0))
    every = sorted(kept.items(), key=lambda p: p[1].get("when") or "", reverse=True)
    return {"items": _short([_said(u, t) for u, t in every[at:at + PAGE]]), "total": len(every),
            "next": at + PAGE if len(every) > at + PAGE else 0, "doubtful": _short(doubtful[:PAGE]), "unsorted": len(doubtful)}


def _short(got: list[dict]) -> list[dict]:
    return [{**g, "what": " ".join(g["what"].split())[:220]} for g in got]


def whole(who, proof: str, uid: str, *, section: str = THERAPY) -> dict:
    """One thing, all of it."""
    _, _, t = _one(who, proof, uid, section)
    return {**_said(uid, t), "what": t["what"], "can_go_back": t["kind"] == "moved"}


def forget(who, proof: str, uid: str, *, section: str = THERAPY) -> dict:
    """Delete one for good. What came out of ordinary memory stays out of it."""
    _one(who, proof, uid, section)
    _take(who, section, uid)
    return {"ok": True}
