"""The dream journal: the dreams a person writes down, sealed on their own device (/dream-journal).

‹owner›, 31 December 2026: "I need dreams storage. But it needs to be locked away behind faceid. Or
additional password. Or fingerprint." These are the dreams of a night's sleep. They have nothing to do
with Dreams, the nightly pass over Rouh's memory (`rouh/synapse/`), and nothing of them goes there.

**Rouh keeps them and cannot read them.** That is the difference from Boxes (`rouh/boxes.py`), which are
sealed with this Rouh's own key and which Rouh opens when asked. Here:

- The device makes a pair of keys. The public half is kept here and only seals. So a dream is written half
  awake, with nothing to unlock.
- The private half is kept here only sealed, once for each way in, each time with a secret that never
  comes here: what the device's passkey gives after Face ID, Touch ID or Windows Hello (the PRF extension of
  passkeys), the passphrase, and the recovery key shown once at setup.
- So the server, its database, its backups, its log, memory, search, jobs and models see sealed text. What
  can be seen of a journal is how many dreams it has, about how long each is, and when each was kept.

Any one way opens it. A lost phone is taken off the list and the rest still open it. With every way lost
nobody can open it, and nobody here can help: the only thing left is to erase it (`erase`), which waits
`WAIT` seconds, and which opening the journal stops.

**The limit, said plainly.** The page's own code comes from this Rouh. Somebody who changed that code could
have it read the dreams the next time the journal is opened. So the page runs only its own two scripts and may
talk only to its own addresses (`rouh/web/dream_journal.py`), and `rouh/selfcheck/own_dreams.py` stops a change
that loosens either before it goes live.

**The proof.** Reading, changing, deleting and the ways in ask for a value only the private half gives
(`proofOf` in `dreamcrypt.js`); a hash of it is all that is kept here. So a signed-in browser left open on a
desk cannot fetch the sealed dreams, delete them or add a way in of its own.

**The passphrase's envelope is sealed once more with this Rouh's key** where it is kept: a passphrase is the
one secret a person makes up, and a copy of the database alone must not be something to guess at. The other two
are random and need no help, so they open the journal even if this Rouh's key were lost.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import time

#: The ways in.
KINDS = ("passkey", "passphrase", "recovery")
#: Seconds an erase waits after it is asked for.
WAIT = 7 * 24 * 3600
#: How many dreams a page of them has.
PAGE = 40
#: The most sealed text one dream may be: about 100,000 characters of words.
MOST = 600_000
#: The most passkeys a journal may have.
MOST_WAYS = 20

_B64 = r"[A-Za-z0-9_-]"
#: A sealed dream, as `seal` in `dreamcrypt.js` writes it: its version, a public key made for it alone, a
#: nonce and the sealed bytes. Anything else, plain words above all, is refused.
SEALED = re.compile(rf"1\.{_B64}{{87}}\.{_B64}{{16}}\.{_B64}{{40,}}")
UID = re.compile(rf"{_B64}{{22}}")
PUBLIC = re.compile(rf"{_B64}{{87}}")
HASH = re.compile(rf"{_B64}{{43}}")


class Locked(Exception):
    """This needs the journal opened, and the proof that it is was not given."""


class Clash(ValueError):
    """What is kept is not what the caller thought it was."""


class Gone(LookupError):
    """There is no such journal, dream or way in for this person."""


def _journal(who, *, lock: bool = False):
    from rouh.models import DreamJournal

    rows = DreamJournal.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id))
    j = (rows.select_for_update() if lock else rows).first()
    if j is not None and j.erase_at and j.erase_at <= time.time():
        j.delete()
        j = None
    return j


def _have(who, *, lock: bool = False):
    j = _journal(who, lock=lock)
    if j is None:
        raise Gone("There is no dream journal yet.")
    return j


def _opened(who, proof: str, *, lock: bool = False):
    """The journal, for somebody who has just shown they can open it."""
    j = _have(who, lock=lock)
    given = hashlib.sha256(str(proof or "").encode()).digest()
    if not hmac.compare_digest(_b64(given), j.proof_hash):
        raise Locked("Open the journal first.")
    if j.erase_at:
        j.erase_at = None
        j.save(update_fields=["erase_at"])
    return j


def _b64(raw: bytes) -> str:
    import base64

    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


# ---- what the page is told ----

def state(who) -> dict:
    """What the page needs before anything is opened: nothing in it says a word of any dream."""
    j = _journal(who)
    if j is None:
        return {"exists": False, "count": 0, "public_key": "", "ways": [], "erase_at": 0}
    ways = [v for v in (_way(w) for w in j.ways.order_by("id")[:MOST_WAYS + 2]) if v]
    return {"exists": True, "count": j.dreams.count(), "public_key": j.public_key,
            "ways": ways, "erase_at": j.erase_at or 0}


def _way(w) -> dict | None:
    from rouh import encryption

    envelope = w.envelope
    if w.kind == "passphrase":
        try:
            envelope = encryption.box().open_(envelope)
        except encryption.CannotOpen:
            return None   # this Rouh's key is not the one it was kept with; the other ways still open it
    return {"id": w.id, "kind": w.kind, "name": w.name, "envelope": envelope, "credential": w.credential,
            "transports": w.transports, "synced": w.synced, "host": w.host, "made_at": w.made_at}


# ---- making it ----

def _envelope(kind: str, given) -> str:
    """An envelope as `wrap` in `dreamcrypt.js` makes it, checked field by field."""
    try:
        e = json.loads(given if isinstance(given, str) and len(given) < 4000 else "")
    except ValueError:
        e = None
    if not isinstance(e, dict) or not all(isinstance(v, (str, int)) for v in e.values()) or not e.get("ct"):
        raise ValueError("That way in did not arrive whole. Try again.")
    if kind == "passphrase" and int(e.get("rounds") or 0) < 600_000:
        raise ValueError("That passphrase was not strengthened enough. Reload the page and try again.")
    return json.dumps(e, separators=(",", ":"))


def _add_way(j, given) -> None:
    from rouh import encryption
    from rouh.models import DreamWay

    way = given if isinstance(given, dict) else {}
    kind = way.get("kind")
    if kind not in KINDS:
        raise ValueError("There is no such way in.")
    envelope = _envelope(kind, way.get("envelope"))
    more = {}
    if kind == "passkey":
        credential, host = str(way.get("credential") or ""), str(way.get("host") or "")
        if not re.fullmatch(rf"{_B64}{{8,1400}}", credential) or not re.fullmatch(r"[a-z0-9.-]{1,253}", host):
            raise ValueError("That passkey did not arrive whole. Try again.")
        if j.ways.filter(kind="passkey").count() >= MOST_WAYS:
            raise ValueError("That is as many passkeys as a journal can have. Remove one first.")
        j.ways.filter(credential=credential).delete()
        more = {"credential": credential, "host": host, "synced": way.get("synced") is True,
                "name": re.sub(r"\s+", " ", str(way.get("name") or "")).strip()[:60] or "Passkey",
                "transports": [t for t in way.get("transports") or [] if isinstance(t, str) and t.isascii()][:8]}
    else:
        j.ways.filter(kind=kind).delete()   # a new passphrase or recovery key takes the old one's place
        if kind == "passphrase":
            envelope = encryption.box().seal(envelope)
    DreamWay.objects.create(journal=j, kind=kind, envelope=envelope, made_at=time.time(), **more)


def start(who, body: dict) -> dict:
    """Make the journal. Never without a recovery key and a passphrase, which work on any device."""
    from django.db import IntegrityError, transaction

    from rouh.models import DreamJournal

    public, proof_hash = str(body.get("public_key") or ""), str(body.get("proof_hash") or "")
    if not PUBLIC.fullmatch(public) or not HASH.fullmatch(proof_hash):
        raise ValueError("The journal's lock did not arrive whole. Reload the page and try again.")
    ways = body.get("ways") if isinstance(body.get("ways"), list) else []
    kinds = [w.get("kind") for w in ways if isinstance(w, dict)]
    if sorted(map(str, kinds)) != ["passphrase", "recovery"]:
        raise ValueError("A journal starts with a passphrase and a recovery key.")
    try:
        with transaction.atomic():
            if _journal(who, lock=True) is not None:
                raise Clash("You have a dream journal already. Reload the page.")
            j = DreamJournal.objects.create(org_id=str(who.org_id), user_id=str(who.user_id), public_key=public,
                                            proof_hash=proof_hash, made_at=time.time())
            for w in ways:
                _add_way(j, w)
    except IntegrityError as exc:
        raise Clash("You have a dream journal already. Reload the page.") from exc
    return state(who)


# ---- dreams ----

def _sealed(uid, sealed) -> tuple[str, str]:
    uid, sealed = str(uid or ""), str(sealed or "")
    if len(sealed) > MOST:
        raise ValueError("That dream is too long to keep as one. Save it in two parts.")
    if not UID.fullmatch(uid) or not SEALED.fullmatch(sealed):
        raise ValueError("That dream did not arrive sealed, so it was not kept.")
    return uid, sealed


def add(who, uid, sealed) -> dict:
    """Keep one sealed dream. Needs nothing opened; sending the same one twice keeps it once."""
    from rouh.models import Dream

    uid, sealed = _sealed(uid, sealed)
    j, now = _have(who), time.time()
    d, made = Dream.objects.get_or_create(journal=j, uid=uid, defaults={"sealed": sealed, "saved_at": now, "changed_at": now})
    if not made and d.sealed != sealed:
        raise Clash("Another dream has that number.")
    return {"ok": True}


def dreams(who, proof: str, before: int = 0) -> dict:
    """A page of sealed dreams, the newest kept first, for an opened journal."""
    rows = _opened(who, proof).dreams.order_by("-id")
    got = list((rows.filter(id__lt=before) if before else rows)[:PAGE + 1])
    page = got[:PAGE]
    return {"dreams": [{"uid": d.uid, "sealed": d.sealed, "rev": d.rev, "saved_at": d.saved_at} for d in page],
            "next": page[-1].id if len(got) > PAGE else 0, "total": rows.count()}


def change(who, proof: str, uid, sealed, rev) -> dict:
    uid, sealed = _sealed(uid, sealed)
    rev = rev if isinstance(rev, int) else 0
    j = _opened(who, proof)
    if j.dreams.filter(uid=uid, rev=rev).update(sealed=sealed, rev=rev + 1, changed_at=time.time()):
        return {"ok": True, "rev": rev + 1}
    if j.dreams.filter(uid=uid).exists():
        raise Clash("This dream was changed on another device.")
    raise Gone("That dream is not here any more.")


def delete(who, proof: str, uid) -> dict:
    _opened(who, proof).dreams.filter(uid=str(uid or "")).delete()
    return {"ok": True}


# ---- the ways in ----

def add_way(who, proof: str, way) -> dict:
    from django.db import transaction

    with transaction.atomic():
        _add_way(_opened(who, proof, lock=True), way)
    return state(who)


def remove_way(who, proof: str, ident) -> dict:
    """Take a passkey off. The passphrase and the recovery key are only ever replaced, so two ways always stay."""
    j = _opened(who, proof)
    if not isinstance(ident, int) or not j.ways.filter(id=ident, kind="passkey").delete()[0]:
        raise Gone("That way in is not here any more.")
    return state(who)


def erase(who) -> dict:
    """Every way in is lost: erase the journal, in seven days. Asking again does not start the days again."""
    j = _have(who)
    if not j.erase_at:
        j.erase_at = time.time() + WAIT
        j.save(update_fields=["erase_at"])
    return state(who)
