"""The way back into locked dreams when the PIN is forgotten (`rouh/dream_journal.py` keeps the lock itself).

‹owner›, 31 December 2026: "Definitely don't have recovery codes. This is crazy to save them somewhere. More like you're
going to have to go through another account password or something like this, or check mail or a phone number on something
that is natural and people won't lose."

**What it takes.** Both of these, in one browser, one after the other:

1. a fresh proof of who is asking: their Rouh password, or a sign-in passkey used now with a face, a finger or the
   device's code (`prove`). Being signed in already is not one.
2. the code mailed to the address that signs them in (`new_code`, `release`).

Rouh may be able to read that mailbox, so the code alone is worth nothing against Rouh, its jobs or anybody in the mail.
And a password can be set again by a letter to the same mailbox, and a passkey added by whoever is signed in. So a
password or passkey newer than this way back in is believed only after `HOLD`, and its owner is told on their phone the
moment that wait begins. Opening the locked dreams stops it. The same wait stands in for the code on a Rouh that can
send no mail. No tool, job or chat of Rouh's has a way to do any of this: there are only the page's own addresses, and
none of them says or takes what the first step needs from anywhere but the person's hands.

**The spare key.** For this Rouh keeps what opens the journal, sealed with a key of its own, `SPARE_KEY`: a file in the
data directory, left out of the database and of every backup (`bundle.SKIP`), and used for nothing else. So locked
dreams are not beyond somebody who controls this whole machine, and the page says so where a PIN is chosen. A Rouh put
back from a backup on another machine has neither this key nor the PIN's: a passkey opens the journal there, and the
page then makes this way and asks for a new PIN.

**From a recovery key.** A journal from before this has one. It is taken away only in the step that puts this way in
its place, after `hold` has opened the journal's own key with what it keeps, and only for an account that can prove
itself; until then it goes on working.
"""
from __future__ import annotations

import base64
import hmac
import json
import time

#: The key the spare is sealed with: a file in the data directory, in no backup (`bundle.SKIP`).
SPARE_KEY = "dream-spare.key"
#: How long a mailed code works, how long until another may be sent, and the wrong tries before the next one waits.
CODE_FOR, CODE_GAP, TRIES = 15 * 60, 60, 5
#: How long after the first proof the rest may take.
PROVEN_FOR = 20 * 60
#: How long a password or passkey newer than this way is not believed, and how long after that it is.
HOLD, HELD_FOR = 3 * 24 * 3600, 7 * 24 * 3600


def _box(make: bool = False):
    from . import dream_journal as dj

    return dj.own_box(SPARE_KEY, make=make)


def _unb64(t: str) -> bytes:
    return base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))


def _opens(envelope: str, secret: str, public_key: str) -> bool:
    """Whether this envelope and secret really hold the journal's private half (`wrap` in `dreamcrypt.js`)."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    try:
        e = json.loads(envelope)
        key = HKDF(algorithm=hashes.SHA256(), length=32, salt=_unb64(e["salt"]),
                   info=b"rouh dream journal: account").derive(_unb64(secret))
        raw = AESGCM(key).decrypt(_unb64(e["iv"]), _unb64(e["ct"]), f"account {public_key}".encode())
        own = serialization.load_der_private_key(raw, None).public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    except (InvalidTag, ValueError, KeyError, TypeError, AttributeError):
        return False
    return hmac.compare_digest(own, _unb64(public_key))


# ---- who can prove themselves, and with what ----

def _person(user_id):
    from .models import User

    return User.objects.filter(pk=user_id, is_active=True).first()


def _password_mark(user) -> str:
    """Changes when the password does, and says nothing of it."""
    from . import dream_journal as dj

    return dj._hashed(f"{user.pk}:{user.password}") if user is not None and user.has_usable_password() else ""


def can_prove(user) -> bool:
    return user is not None and (user.has_usable_password() or user.passkeys.exists())


def _mail_to(user, org) -> str:
    from . import signin

    return signin.primary(user) if user is not None and signin.can_send(str(org)) else ""


def ways(who) -> dict:
    """What the page may ask for: the address a code would go to, hidden but for its ends, and the proofs there are."""
    user = _person(who.user_id)
    name, _, host = _mail_to(user, who.org_id).partition("@")
    return {"mail": f"{name[:1]}•••@{host}" if host else "",
            "password": bool(user is not None and user.has_usable_password()),
            "passkey": bool(user is not None and user.passkeys.exists())}


# ---- the spare ----

def hold(j, envelope: str, secret: str) -> str:
    """The spare as it is kept, after seeing that it opens this journal, and that what is kept can be read again."""
    if not _opens(envelope, secret, j.public_key):
        raise ValueError("The way back in did not arrive whole. Try again.")
    plain = json.dumps({"envelope": envelope, "secret": secret, "password": _password_mark(_person(j.user_id)), "at": time.time()})
    kept = _box(make=True).seal(plain)
    if _box().open_(kept) != plain:
        raise ValueError("The way back in could not be kept. Try again.")
    return kept


def _kept(w) -> dict | None:
    """The spare, or None on a machine that has not its key."""
    from . import encryption

    box = _box()
    try:
        return json.loads(box.open_(w.envelope)) if box else None
    except encryption.CannotOpen:
        return None


def said(w) -> dict:
    """What the page is told of it: never what is kept, only whether it works here and whether somebody waits for it."""
    return {"envelope": "", "elsewhere": _kept(w) is None, "opens_at": w.free_at}


def stop_wait(j) -> None:
    """The journal was opened by its owner, so whoever waited to be believed starts again."""
    j.ways.filter(kind="account", free_at__gt=0).update(free_at=0, code_hash="")


def _way(who):
    """The way back in, locked for this step. Inside a transaction."""
    from . import dream_journal as dj
    from .models import DreamWay

    w = DreamWay.objects.select_for_update().filter(journal=dj._have(who), kind="account").first()
    if w is None:
        raise dj.Gone("This journal has no way back in through your account yet.")
    if w.wait_until > time.time():
        raise dj.Wait(f"Too many wrong tries. Try again in {dj._long(w.wait_until - time.time())}.", w.wait_until)
    return w


def _count(w, words: str):
    """One more wrong try, written down; the refusal to raise once that is committed."""
    from . import dream_journal as dj

    w.tries += 1
    over = w.tries - TRIES
    if over >= 0:
        w.code_hash, w.wait_until = "", time.time() + dj.WAITS[min(over, len(dj.WAITS) - 1)]
        words += f" Wait {dj._long(w.wait_until - time.time())} before the next try."
    w.save(update_fields=["tries", "wait_until", "code_hash"])
    return dj.Wrong(words, w.wait_until)


def _tell(who, title: str, body: str) -> None:
    """On the bell, the paired phones and Telegram."""
    from . import notices
    from .notice_weight import LOUD

    notices.post(who, title=title, body=body, link="/dream-journal", kind="dream-lock", key=f"dream-lock:{time.time_ns()}",
                 phone_text=f"{title}. {body}", weight=LOUD)


# ---- the steps ----

def prove(who, *, password: str = "", passkey=None) -> tuple[dict, dict | None]:
    """The first step. `passkey`: the sign-in passkey's row, checked by the caller a moment ago, or None.

    What the page is told, and what the browser's session keeps for the next step (None: not believed yet)."""
    from django.db import transaction

    from . import dream_journal as dj

    wrong, now = None, time.time()
    with transaction.atomic():
        w, user = _way(who), _person(who.user_id)
        kept = _kept(w)
        if kept is None:
            raise dj.Gone("This was set up on another machine, so it does not work here.")
        if passkey is not None:
            right, known = user is not None and passkey.user_id == user.pk, passkey.created_at <= kept["at"]
        else:
            known = hmac.compare_digest(_password_mark(user), kept["password"])   # before the check, which may hash it anew
            right = bool(password and user is not None and user.has_usable_password() and user.check_password(password))
        mail = bool(_mail_to(user, who.org_id))
        if not right:
            wrong = _count(w, "That passkey is not yours here." if passkey is not None else "That is not your Rouh password.")
        elif not (known and mail) and not w.free_at < now < w.free_at + HELD_FOR:
            if w.free_at <= now:   # none asked for yet, or one long past
                w.free_at = now + HOLD
                w.save(update_fields=["free_at"])
                _tell(who, "Somebody asked to reset the lock on your dreams",
                      "They signed in as you. It opens in three days. If it was not you, open your locked dreams, which stops it, "
                      "and change your Rouh password.")
            return {"opens_at": w.free_at, "new": not known}, None
    if wrong is not None:   # said only now: raised inside, it would take the count back
        raise wrong
    return {"opens_at": 0, "code": mail}, {"way": w.pk, "free": w.free_at, "at": now}


def _believed(w, proof) -> bool:
    return (isinstance(proof, dict) and proof.get("way") == w.pk and proof.get("free") == w.free_at
            and 0 <= time.time() - float(proof.get("at") or 0) < PROVEN_FOR)


def new_code(who, proof) -> tuple[str, str]:
    """The second step: a code, and the address it goes to. The one before stops working."""
    from django.db import transaction

    from . import dream_journal as dj
    from . import signin

    with transaction.atomic():
        w, now = _way(who), time.time()
        if not _believed(w, proof):
            raise dj.Locked("Show that it is you first.")
        if now - w.code_at < CODE_GAP:
            raise ValueError("A code went out a moment ago. Look for it before asking for another.")
        to, code = _mail_to(_person(who.user_id), who.org_id), signin.new_code()
        if not to:
            raise ValueError("Rouh has no way to email you a code.")
        w.code_hash, w.code_at = dj._hashed(f"{w.pk}:{code}"), now
        w.save(update_fields=["code_hash", "code_at"])
    return to, code


def no_code(who) -> None:
    """The code did not go out, so another may be asked for at once."""
    from . import dream_journal as dj

    dj._have(who).ways.filter(kind="account").update(code_hash="", code_at=0)


def release(who, proof, code: str = "") -> dict:
    """The last step: what opens the journal, once, for the code. Its owner is told in the same moment, or it is not given."""
    from django.db import transaction

    from . import dream_journal as dj
    from . import signin

    wrong, now = None, time.time()
    with transaction.atomic():
        w = _way(who)
        if not _believed(w, proof):
            raise dj.Locked("Show that it is you first.")
        if _mail_to(_person(who.user_id), who.org_id):
            fresh = bool(w.code_hash) and now - w.code_at < CODE_FOR
            if not (fresh and hmac.compare_digest(dj._hashed(f"{w.pk}:{signin.code_in(code)}"), w.code_hash)):
                wrong = _count(w, "That is not the code." if fresh else "That code does not work any more. Ask for a new one.")
        elif not w.free_at:   # mail went away since the first step, so this one was never waited for
            raise dj.Locked("Show that it is you first.")
        if wrong is None:
            kept = _kept(w)
            if kept is None:
                raise dj.Gone("This was set up on another machine, so it does not work here.")
            w.tries, w.wait_until, w.code_hash, w.free_at = 0, 0, "", 0
            w.save(update_fields=["tries", "wait_until", "code_hash", "free_at"])
            _tell(who, "The lock on your dreams was opened without the PIN",
                  "Somebody used your Rouh sign-in and, where there is email, a code sent to you. If it was not you, change "
                  "your Rouh password and choose a new PIN now.")
    if wrong is not None:
        raise wrong
    return {"envelope": kept["envelope"], "secret": kept["secret"]}
