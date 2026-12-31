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
  passkeys), the PIN or passphrase, and the recovery key shown once at setup.
- So the server, its database, its backups, its log, memory, search, jobs and models see sealed text. What
  can be seen of a journal is how many dreams it has, about how long each is, and when each was kept.

Any one way opens it. A lost phone is taken off the list and the rest still open it. With every way lost
nobody can open it, and nobody here can help: the only thing left is to erase it (`erase`), which waits
`WAIT` seconds, and which opening the journal stops.

**The limits, said plainly.** The page's own code comes from this Rouh. Somebody who changed that code could
have it read the dreams the next time the journal is opened. So the page runs only its own two scripts and may
talk only to its own addresses (`rouh/web/dream_journal.py`), and `rouh/selfcheck/own_dreams.py` stops a change
that loosens either before it goes live. And a short PIN is safe only while this machine is: see below.

**Where it is drawn.** ‹owner›, the same day: "We should keep the interface, and it should be part of the entire
program." So `/dream-journal` is a screen of Rouh's own page, and the journal runs in a frame on it, with a
document, a policy and scripts of its own. Everything in the frame is drawn in a closed shadow root: Rouh's other
scripts, which read what is on the screen, find an empty page there. The two exchange a few fixed words (`SAYS` in
`dreamjournal.js`), never anything typed. The frame is taken away, and the journal locked, whenever another screen
takes its place (`runs.js`, "the dream journal").

**The proof.** Reading, changing, deleting and the ways in ask for a value only the private half gives
(`proofOf` in `dreamcrypt.js`); a hash of it is all that is kept here. So a signed-in browser left open on a
desk cannot fetch the sealed dreams, delete them or add a way in of its own.

**The PIN.** ‹owner›, 31 December 2026: "Let it be a 4-digit PIN and onward, not a complicated password." Four
digits are 10,000 guesses, minutes of work for a computer that holds what the PIN opens. So nothing is handed out
to guess at:

- What the PIN opens is kept sealed with a key of its own, `PIN_KEY`, a file in the data directory that no backup
  takes along (`bundle.SKIP`), and once more with this Rouh's key. The database, or a whole backup, has nothing in
  it that a guess could be tried on. (The copy made by Keep my data, as Rouh is removed, is the machine's own
  folders whole, this file too: it is worth what the machine is.)
- The device stretches the PIN and sends a check worked out from that (`held` in `dreamcrypt.js`), never the PIN.
  Only the right check is given the envelope, and wrong ones are counted in the database (`try_pin`): after
  `FREE` of them each next try waits, a minute at first and a day at the end. Waiting concerns the PIN alone; a
  passkey and the recovery key open the journal all the while, and nothing is ever erased for a wrong PIN.
- Somebody who controls this whole machine has the key and the envelope, and could work a short PIN out. The page
  says so where a PIN is chosen. More digits, or words, are what help against that.
- A Rouh brought back from a copy on another machine has no `PIN_KEY`, so the PIN does not open it there: the
  recovery key does, and a new PIN is set.

A passphrase from before PINs (at least 12 characters, its envelope sealed once with this Rouh's key and handed to
the signed-in page) opens as it always did until it is changed. The passkeys' and the recovery key's envelopes
need no such help, their secrets being random, so they open the journal even if both keys were lost.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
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
#: The key what the PIN opens is sealed with: a file in the data directory, left out of every backup (`bundle.SKIP`).
PIN_KEY = "dream-pin.key"
#: Wrong tries at the PIN before the next one waits, and how many seconds after each one from then on.
FREE = 5
WAITS = (60, 5 * 60, 15 * 60, 3600, 3 * 3600, 24 * 3600)
#: How a passphrase's envelope that is held back starts, where it is kept. One from before PINs has no such start.
HELD = "2:"

_B64 = r"[A-Za-z0-9_-]"
#: A sealed dream, as `seal` in `dreamcrypt.js` writes it: its version, a public key made for it alone, a
#: nonce and the sealed bytes. Anything else, plain words above all, is refused.
SEALED = re.compile(rf"1\.{_B64}{{87}}\.{_B64}{{16}}\.{_B64}{{40,}}")
UID = re.compile(rf"{_B64}{{22}}")
PUBLIC = re.compile(rf"{_B64}{{87}}")
HASH = re.compile(rf"{_B64}{{43}}")


class Locked(Exception):
    """This needs the journal opened, and the proof that it is was not given."""


class Wrong(Exception):
    """Not the PIN. `wait_until`: when the next try is looked at, or 0 when that is now."""

    def __init__(self, words: str, wait_until: float = 0):
        super().__init__(words)
        self.wait_until = wait_until


class Wait(Wrong):
    """The PIN is not looked at yet: there were too many wrong ones."""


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
    if not hmac.compare_digest(_hashed(proof), j.proof_hash):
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

    said = {"id": w.id, "kind": w.kind, "name": w.name, "envelope": w.envelope, "credential": w.credential,
            "transports": w.transports, "synced": w.synced, "host": w.host, "made_at": w.made_at}
    if w.kind != "passphrase":
        return said
    if w.envelope.startswith(HELD):
        held = _held(w)
        if held is None:
            return {**said, "envelope": "", "held": True, "pin": False, "elsewhere": True}
        e = json.loads(held["envelope"])
        return {**said, "envelope": "", "held": True, "pin": held["pin"], "salt": e["salt"], "rounds": e["rounds"]}
    try:
        return {**said, "envelope": encryption.box().open_(w.envelope)}
    except encryption.CannotOpen:
        return None   # this Rouh's key is not the one it was kept with; the other ways still open it


# ---- the PIN ----

def _pin_box(make: bool = False):
    """The box what a PIN opens is sealed in, or None when this machine has no key for it. `make`: make one then."""
    from rouh import encryption
    from rouh.config import config

    path = os.path.join(config.data_dir, PIN_KEY)
    for again in (make, False):
        try:
            with open(path, encoding="ascii") as fh:
                return encryption.SecretBox(fh.read())
        except FileNotFoundError:
            if not again:
                return None
        # Written whole beside it, then put in place only where there is none: never half a key, never over one.
        new = f"{path}.{os.getpid()}.{time.monotonic_ns()}"
        fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="ascii") as fh:
                fh.write(encryption.new_key())
                fh.flush()
                os.fsync(fh.fileno())
            os.link(new, path)
        except FileExistsError:
            pass
        finally:
            os.unlink(new)
    return None


def _hold(envelope: str, check: str, pin: bool) -> str:
    from rouh import encryption

    kept = json.dumps({"envelope": envelope, "check": _hashed(check), "pin": pin})
    return HELD + encryption.box().seal(_pin_box(make=True).seal(kept))


def _held(w) -> dict | None:
    """What is held back for the PIN, or None where this machine's keys are not the ones it was kept with."""
    from rouh import encryption

    box = _pin_box()
    try:
        return json.loads(box.open_(encryption.box().open_(w.envelope[len(HELD):]))) if box else None
    except encryption.CannotOpen:
        return None


def _hashed(secret) -> str:
    return _b64(hashlib.sha256(str(secret or "").encode()).digest())


def _long(seconds: float) -> str:
    minutes = max(1, -(-int(seconds) // 60))
    if minutes < 60:
        return f"{minutes} minute{'' if minutes == 1 else 's'}"
    hours = -(-minutes // 60)
    return f"{hours} hour{'' if hours == 1 else 's'}"


def try_pin(who, check: str) -> dict:
    """The envelope, for the right check. A wrong one is counted before it is answered, and never costs a dream."""
    from django.db import transaction

    from rouh.models import DreamWay

    j, now, wrong = _have(who), time.time(), None
    with transaction.atomic():
        # Locked, so that many tries sent at once are counted one after another.
        w = DreamWay.objects.select_for_update().filter(journal=j, kind="passphrase").first()
        if w is None or not w.envelope.startswith(HELD):
            raise Clash("This journal's lock was changed on another device. Reload the page.")
        held = _held(w)
        if held is None:
            raise Gone("The PIN was set on another machine. Open the journal with the recovery key, then set a PIN again.")
        name = "PIN" if held["pin"] else "passphrase"
        if w.wait_until > now:
            wrong = Wait(f"Too many wrong tries. The {name} can be tried again in {_long(w.wait_until - now)}.",
                         w.wait_until)
        elif hmac.compare_digest(_hashed(check), held["check"]):
            w.tries, w.wait_until = 0, 0
        else:
            w.tries += 1
            over = w.tries - FREE
            w.wait_until = now + WAITS[min(over, len(WAITS) - 1)] if over >= 0 else 0
            words = f"That is not the {name}."
            if over >= 0:
                words += f" Wait {_long(w.wait_until - now)} before the next try."
            elif over >= -2:
                words += f" {'One more try' if over == -1 else 'Two more tries'} before you have to wait."
            wrong = Wrong(words, w.wait_until)
        w.save(update_fields=["tries", "wait_until"])
    if wrong is not None:   # said only now: raised inside, it would take the count back
        raise wrong
    return {"envelope": held["envelope"]}


# ---- making it ----

def _envelope(kind: str, given) -> str:
    """An envelope as `wrap` in `dreamcrypt.js` makes it, checked field by field."""
    try:
        e = json.loads(given if isinstance(given, str) and len(given) < 4000 else "")
    except ValueError:
        e = None
    if not isinstance(e, dict) or not all(isinstance(v, (str, int)) for v in e.values()) or not e.get("ct"):
        raise ValueError("That way in did not arrive whole. Try again.")
    if kind == "passphrase" and (e.get("v") != 2 or not isinstance(e.get("rounds"), int) or e["rounds"] < 600_000
                                 or not isinstance(e.get("salt"), str)):
        raise ValueError("That PIN did not arrive the way this Rouh keeps one. Reload the page and try again.")
    return json.dumps(e, separators=(",", ":"))


def _add_way(j, given) -> None:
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
        if kind == "passphrase":
            if not HASH.fullmatch(str(way.get("check") or "")):
                raise ValueError("That PIN did not arrive whole. Try again.")
            envelope = _hold(envelope, way["check"], way.get("pin") is True)
        j.ways.filter(kind=kind).delete()   # a new PIN or recovery key takes the old one's place, and its count
    DreamWay.objects.create(journal=j, kind=kind, envelope=envelope, made_at=time.time(), **more)


def start(who, body: dict) -> dict:
    """Make the journal. Never without a recovery key and a PIN or passphrase, which work on any device."""
    from django.db import IntegrityError, transaction

    from rouh.models import DreamJournal

    public, proof_hash = str(body.get("public_key") or ""), str(body.get("proof_hash") or "")
    if not PUBLIC.fullmatch(public) or not HASH.fullmatch(proof_hash):
        raise ValueError("The journal's lock did not arrive whole. Reload the page and try again.")
    ways = body.get("ways") if isinstance(body.get("ways"), list) else []
    kinds = [w.get("kind") for w in ways if isinstance(w, dict)]
    if sorted(map(str, kinds)) != ["passphrase", "recovery"]:
        raise ValueError("A journal starts with a PIN and a recovery key.")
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
    """Take a passkey off. The PIN and the recovery key are only ever replaced, so two ways always stay."""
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
