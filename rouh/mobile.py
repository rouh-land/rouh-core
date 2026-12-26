# SPDX-License-Identifier: Apache-2.0
"""Rouh Mobile: the person's phone as a device of their own Rouh, with keys of its own.

Petar, 5 December 2026 (task 218, "Rouh Mobile: Native App Spec"): a native iPhone app (Android
alongside) that shows Rouh's own web interface and adds what a page cannot do - push, Face ID
approvals, voice, the share sheet. "build that. go." This is Rouh's half of milestones 1 and 2; the
wire formats are the app's `PROTOCOL.md` (rouh-land/rouh-mobile), and every name below is from it.

- **A phone comes in by signing in** (Petar, 26 December 2026: "If I sign in on my phone, it's my phone.
  Signing in should be enough"). Somebody with an account here who signs in inside the app needs nothing
  more: the page asks for a secret of 32 random bytes that works once, for five minutes (`start_pairing`,
  `PAIR_S`), hands it to the app as ``rouh://pair?u=...&s=...&e=...&n=...``, and the app sends its three
  public keys with a proof made by its device key (`pair`). The phone is theirs at once, and the sign-in
  the secret was made in is the phone's from then on, so removing the phone ends that too. The QR that
  Add device shows on a computer is the same secret, made by the same sign-in. No guest gets one.
- **A Mac or a browser** still waits until the person confirms it on the Devices page (`confirm`), and one
  left unconfirmed for `PAIR_S` is forgotten.
- **Keys.** Rouh keeps each phone's device key (it signs every request: `check_request`) and its approval
  key (only usable after Face ID on the phone: `answer_decision`). It never holds a private key of the
  phone's. For each phone it makes a box key of its own, derives the push key with ECDH and HKDF, and keeps
  only that, sealed with the instance's key (`rouh/encryption.py`).
- **Pushes carry nothing readable.** A notification is sealed with AES-256-GCM for one phone (`seal`) and
  handed to the push relay (`rouh/mobile_relay.py`), which passes it to Apple or Google as it is. If no
  phone could be reached, the notice goes on to Telegram as before (`rouh/notices.py`).
- **Approvals cover what was seen.** The digest of a decision (`digest_of`) is fixed from what the phone
  shows; an answer whose digest is not the decision's as it is now is refused.
- **Grants.** What each phone may be asked for (location, contacts, calendar, camera, clipboard) is a grant
  per phone, all off until the person turns one on here (`set_grant`); the phone checks them again.
- **Revoking** ends the phone at its next request, its web session included (`session_ok`, read by the gate
  in `rouh/web/gate.py`), and stops its pushes.

Records live in `app_state`, as the robot's do (`rouh/devices.py`): ``mobile:device:<id>``, the list of a
person's phones ``mobile:devices:<org>:<user>``, and the pairing secrets ``mobile:pair:<sha256>``.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import threading
import time
from urllib.parse import quote

log = logging.getLogger("rouh.mobile")

#: How long a pairing secret works, and how long a paired-but-unconfirmed phone waits.
PAIR_S = 300
#: How far a signed request's time may be from ours.
SKEW_S = 300
#: How long a nonce is remembered, per phone.
NONCE_S = 600
#: How long the one-time address that signs the web view in works.
ENTER_S = 60
#: Seconds between two writes of "last seen".
SEEN_EVERY = 30
#: How long the gate trusts its last look at whether a phone's session may stay.
SESSION_CACHE_S = 5.0

PREFIX = "mobile:"
DEVICE = PREFIX + "device:"
LIST = PREFIX + "devices:"
PAIRING = PREFIX + "pair:"
ENTER = PREFIX + "enter:"

#: A phone is reached by a sealed push; a device that stays online (the Chrome extension, task
#: "Rouh in Your Browser") keeps a socket open instead (`rouh/device_socket.py`).
PHONES = ("ios", "android")
ONLINE_DEVICES = ("chrome", "macos")
PLATFORMS = PHONES + ONLINE_DEVICES
GRANTS = ("location", "contacts", "calendar", "camera", "clipboard")
GRANT_WORDS = {"location": "Location", "contacts": "Contacts", "calendar": "Calendar",
               "camera": "Camera and photos", "clipboard": "Clipboard"}
#: What a notification is about, as the app shows it.
KINDS = ("approval", "job", "message", "reminder", "needs_you", "command")

WAITING, PAIRED, REFUSED, REVOKED = "waiting", "paired", "refused", "revoked"

NAME_MOST = 60
PUSH_TOKEN_MOST = 4096
PLAIN_MOST = 2800
SALT = b"rouh-mobile-v1"


class Refused(Exception):
    """A request a phone made that is not done, with the status and the words to answer.

    `code` says why in a word a device reads (`CODES`, PROTOCOL.md): only `removed` means the person
    took the device off, so only that may end a pairing on the device's side."""

    def __init__(self, words: str, status: int = 400, code: str = ""):
        super().__init__(words)
        self.words = words
        self.status = status
        self.code = code


#: Why a signed request was refused. Everything but `removed` and `refused` passes: a late request, one
#: sent twice, a clock that is off. A Mac that took one of those for a removal lost its Rouh until it was
#: paired again (24 December 2026).
CODES = ("removed", "refused", "waiting", "clock", "used", "unsigned", "unknown", "signature")


def noun(rec: dict | None) -> str:
    """What to call this device in words the person reads: a Mac and a browser are not phones."""
    return {"macos": "Mac", "chrome": "browser", "ios": "phone", "android": "phone"}.get(
        str((rec or {}).get("platform") or ""), "device")


# --- encodings -----------------------------------------------------------------------------------


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def unb64u(text) -> bytes:
    text = str(text or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]*", text):
        raise ValueError("not base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def canonical(obj) -> bytes:
    """The one way an object is turned into bytes to be hashed: keys sorted, no spaces, UTF-8."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_b64u(raw: bytes) -> str:
    return b64u(hashlib.sha256(raw).digest())


# --- keys ----------------------------------------------------------------------------------------


def public_key(text):
    """A P-256 public key from its uncompressed point, or ValueError."""
    from cryptography.hazmat.primitives.asymmetric import ec

    raw = unb64u(text)
    if len(raw) != 65 or raw[0] != 4:
        raise ValueError("a public key is an uncompressed P-256 point, 65 bytes")
    return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)


def _public_raw(key) -> bytes:
    from cryptography.hazmat.primitives import serialization

    return key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def verify(key_text: str, signature: str, message: bytes) -> bool:
    """Whether `signature` (raw r||s or DER, base64url) is the key's ECDSA P-256 SHA-256 over `message`."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

    try:
        key = public_key(key_text)
        sig = unb64u(signature)
        if len(sig) == 64:
            sig = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
        elif not (8 <= len(sig) <= 72):
            return False
        key.verify(sig, message, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def push_key(own_private, other_public_text: str, device_id: str) -> bytes:
    """The AES-256-GCM key both sides derive: ECDH, then HKDF-SHA256 (PROTOCOL.md, section 5)."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    shared = own_private.exchange(ec.ECDH(), public_key(other_public_text))
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=SALT,
                info=f"push:{device_id}".encode("utf-8")).derive(shared)


def seal(key: bytes, device_id: str, notification_id: str, plain: dict) -> dict:
    """The envelope a notification travels in: only the phone it is for can open it."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    body = canonical(plain)
    if len(body) > PLAIN_MOST:
        raise ValueError("a notification's words are too long to push")
    iv = secrets.token_bytes(12)
    aad = f"rouh-push-v1:{device_id}:{notification_id}".encode("utf-8")
    return {"v": 1, "d": device_id, "n": notification_id, "iv": b64u(iv),
            "ct": b64u(AESGCM(key).encrypt(iv, body, aad))}


def open_envelope(key: bytes, envelope: dict) -> dict:
    """The other way round, for checking what was sealed (the phone does this, not Rouh)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    aad = f"rouh-push-v1:{envelope['d']}:{envelope['n']}".encode("utf-8")
    return json.loads(AESGCM(key).decrypt(unb64u(envelope["iv"]), unb64u(envelope["ct"]), aad))


# --- the records ---------------------------------------------------------------------------------


def _get(key: str):
    from .models.memory import AppState

    raw = AppState.objects.filter(key=key).values_list("value", flat=True).first()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


def _put(key: str, value) -> None:
    from .models.memory import AppState

    AppState.objects.update_or_create(key=key, defaults={"value": json.dumps(value)})


def _drop(key: str) -> None:
    from .models.memory import AppState

    AppState.objects.filter(key=key).delete()


def _list_key(user_id: str, org_id: str) -> str:
    return f"{LIST}{org_id}:{user_id}"


def _sealed(text: str) -> str:
    from .encryption import box

    return box().seal(text) if text else ""


def _opened(text: str) -> str:
    from .encryption import box

    return box().open_(text) if text else ""


def _ids(user_id: str, org_id: str) -> list[str]:
    return [str(x) for x in (_get(_list_key(user_id, org_id)) or [])]


def _device(device_id: str) -> dict | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", str(device_id or "")):
        return None
    rec = _get(DEVICE + device_id)
    return rec if isinstance(rec, dict) else None


def note_app_version(device_id: str, version) -> None:
    """The app version a device says in its socket's hello, kept on its record when it changed: the
    extension's abilities follow its version (`your_browser.can_navigate`), and Chrome updates it by
    itself, long after the version it paired with."""
    version = _short(version, 20)
    if not version:
        return
    rec = _device(device_id)
    if rec and rec.get("app_version") != version:
        rec["app_version"] = version
        _save(rec)


def note_os(device_id: str, said) -> None:
    """The system a device says it runs in its answer to device.status, kept when it changed."""
    said = _short(said, 40)
    rec = _device(device_id) if said else None
    if rec and rec.get("os") != said:
        rec["os"] = said
        _save(rec)


def _save(rec: dict) -> None:
    _put(DEVICE + rec["id"], rec)


def _expire(rec: dict, now: float) -> dict:
    """A phone that was never confirmed in time is refused, and says so."""
    if rec.get("state") == WAITING and now - float(rec.get("created_at") or 0) > PAIR_S:
        rec["state"] = REFUSED
        rec["refused_why"] = "expired"
        _save(rec)
    return rec


def shown(rec: dict, now: float | None = None) -> dict:
    """A phone as the Devices page draws it: never a key, a token or a secret."""
    now = now or time.time()
    return {
        "id": rec["id"], "name": rec.get("name") or "Phone", "platform": rec.get("platform") or "",
        "model": rec.get("model") or "", "app_version": rec.get("app_version") or "",
        "state": rec.get("state"), "created_at": rec.get("created_at"), "paired_at": rec.get("paired_at"),
        "last_seen_at": rec.get("last_seen_at"), "revoked_at": rec.get("revoked_at"),
        "push": bool(rec.get("push_token")) and not rec.get("push_off"),
        "push_off_why": rec.get("push_off_why") or "",
        "last_push_at": rec.get("last_push_at"), "last_push_ok": rec.get("last_push_ok"),
        "grants": {g: bool((rec.get("grants") or {}).get(g)) for g in GRANTS},
        "key_print": sha256_b64u(unb64u(rec["device_key"]))[:10] if rec.get("device_key") else "",
        "expires_at": float(rec.get("created_at") or 0) + PAIR_S if rec.get("state") == WAITING else None,
        **_online_extras(rec),
    }


def _online_extras(rec: dict) -> dict:
    """For a device that keeps a socket open: whether it is connected now. (A browser has no list of
    sites since 8 December 2026: `rouh/your_browser.py`.)"""
    if rec.get("platform") not in ONLINE_DEVICES:
        return {}
    from . import device_socket

    return {"online": device_socket.online(rec.get("id") or "")}


def listed(user_id: str, org_id: str) -> dict:
    """One person's phones, newest first, and the pairing they have open, if any."""
    now = time.time()
    phones = []
    for i in _ids(user_id, org_id):
        rec = _device(i)
        if rec is None or rec.get("user_id") != str(user_id) or rec.get("org_id") != str(org_id):
            continue
        rec = _expire(rec, now)
        if rec.get("state") == REFUSED and now - float(rec.get("created_at") or 0) > 3600:
            continue  # a refused or expired pairing is shown for an hour, then only in the log
        phones.append(shown(rec, now))
    phones.sort(key=lambda p: -(p.get("created_at") or 0))
    from . import mobile_relay

    return {"phones": phones, "grants": [{"id": g, "words": GRANT_WORDS[g]} for g in GRANTS],
            "relay": mobile_relay.state()}


# --- pairing -------------------------------------------------------------------------------------


def start_pairing(user_id: str, org_id: str, base_url: str, rouh_name: str, session_key: str = "") -> dict:
    """A new pairing secret for this person, and the link the QR holds. Any older open one ends.

    `session_key` is the sign-in inside the app that asked for its own phone: it becomes the phone's
    (`_tie_session`)."""
    if not user_id or not org_id:
        raise ValueError("A phone belongs to one person in one organisation.")
    now = time.time()
    mine = f"{PREFIX}pair-open:{org_id}:{user_id}"
    old = _get(mine)
    if isinstance(old, str):
        _drop(PAIRING + old)
    secret = b64u(secrets.token_bytes(32))
    h = hashlib.sha256(secret.encode()).hexdigest()
    expires = int(now + PAIR_S)
    _put(PAIRING + h, {"user_id": str(user_id), "org_id": str(org_id), "made_at": now,
                       "expires_at": expires, "used_at": None, "session": str(session_key or "")})
    _put(mine, h)
    base = str(base_url or "").rstrip("/")
    link = (f"rouh://pair?u={quote(base, safe='')}&s={secret}&e={expires}"
            f"&n={quote(rouh_name or 'Rouh', safe='')}")
    return {"link": link, "expires_at": expires, "seconds": PAIR_S}


def qr_svg(text: str) -> str:
    """The QR the Devices page shows, as SVG in the page's own ink (`currentColor`)."""
    import io

    import segno

    out = io.BytesIO()
    # A viewBox and no fixed size (omitsize), so the code scales whole into its box rather than
    # being clipped at segno's own pixel size; a quiet zone of 4 modules on every side, the
    # standard's minimum, drawn inside the SVG so it is always even.
    # segno takes only hex colours: a marker colour, then the page's own ink in its place.
    segno.make(text, error="m").save(out, kind="svg", scale=1, border=4, omitsize=True,
                                     dark="#010203", light=None, xmldecl=False, svgns=True, nl=False)
    return out.getvalue().decode("utf-8").replace("#010203", "currentColor")


def _short(text, most: int) -> str:
    return re.sub(r"[\x00-\x1f\x7f]", "", str(text or "")).strip()[:most]


def pair(body: dict) -> dict:
    """A phone's pairing request (PROTOCOL.md, section 2). The secret is spent here, good or bad."""
    from cryptography.hazmat.primitives.asymmetric import ec

    if not isinstance(body, dict) or body.get("v") != 1:
        raise Refused("This app speaks a different version. Update the Rouh app.", 400)
    secret = str(body.get("secret") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", secret):
        raise Refused("That is not a code from Rouh.", 400)
    h = hashlib.sha256(secret.encode()).hexdigest()
    now = time.time()
    rec = _get(PAIRING + h)
    if not isinstance(rec, dict):
        raise Refused("That code is not known here. Press Add device again for a new one.", 404)
    if rec.get("used_at"):
        raise Refused("That code was already used. Press Add device again for a new one.", 409)
    rec["used_at"] = now
    _put(PAIRING + h, rec)
    if now > float(rec.get("expires_at") or 0):
        raise Refused("That code ran out after 5 minutes. Press Add device again for a new one.", 410)

    platform = str(body.get("platform") or "")
    if platform not in PLATFORMS:
        raise Refused("A device is an iPhone, an Android phone, the Chrome extension or Rouh for Mac.", 400)
    keys = {}
    for name in ("device_key", "approval_key", "box_key"):
        try:
            public_key(body.get(name))
        except (ValueError, TypeError):
            raise Refused(f"The phone sent no usable {name.replace('_', ' ')}.", 400) from None
        keys[name] = str(body[name])
    if len({keys["device_key"], keys["approval_key"], keys["box_key"]}) != 3:
        raise Refused("The phone's three keys must be different keys.", 400)
    proof = "\n".join(["rouh-pair-v1", secret, keys["device_key"], keys["approval_key"], keys["box_key"]])
    if not verify(keys["device_key"], str(body.get("proof") or ""), proof.encode("utf-8")):
        raise Refused("The phone's proof of its key did not check out.", 401)
    push_token = _short(body.get("push_token"), PUSH_TOKEN_MOST)

    device_id = b64u(secrets.token_bytes(12))
    own = ec.generate_private_key(ec.SECP256R1())
    key = push_key(own, keys["box_key"], device_id)
    name = _short(body.get("name"), NAME_MOST) or {"ios": "iPhone", "android": "Android phone",
                                                    "chrome": "Chrome", "macos": "Mac"}.get(platform, "Device")
    dev = {
        "id": device_id, "user_id": rec["user_id"], "org_id": rec["org_id"], "name": name,
        "platform": platform, "model": _short(body.get("model"), 40),
        "app_version": _short(body.get("app_version"), 20), **keys,
        "push_key": _sealed(b64u(key)), "push_token": _sealed(push_token) if push_token else "",
        "state": WAITING, "created_at": now, "paired_at": None, "last_seen_at": now, "revoked_at": None,
        "grants": {g: False for g in GRANTS},
    }
    if platform in PHONES:
        # The secret came from a sign-in here, so the phone is theirs: nothing more to press.
        dev["state"], dev["paired_at"] = PAIRED, now
    _save(dev)
    ids = [i for i in _ids(rec["user_id"], rec["org_id"]) if i != device_id] + [device_id]
    _put(_list_key(rec["user_id"], rec["org_id"]), ids[-50:])
    log.info("device %s (%s) %s user %s", device_id, platform,
             "signed in as" if dev["state"] == PAIRED else "asked to pair with", rec["user_id"])
    if dev["state"] == PAIRED:
        from . import mobile_relay

        _tie_session(str(rec.get("session") or ""), dev)
        if push_token:
            mobile_relay.tie_later(dev)
    from . import config as _config

    from . import mobile_commands

    return {"state": dev["state"], "device_id": device_id, "rouh_box_key": b64u(_public_raw(own.public_key())),
            "rouh_name": _rouh_name(_config),
            "words": "This phone is signed in." if dev["state"] == PAIRED else "Confirm it on the Devices page.",
            # The key Rouh signs this phone's commands and grants with (PROTOCOL.md section 8): pinned now.
            "rouh_cmd_key": mobile_commands.rouh_key(dev)}


def _tie_session(session_key: str, dev: dict) -> None:
    """The sign-in in the app's web view that brought this phone in is the phone's own from now on: the gate
    ends it when the phone is removed (`session_ok`), so a removed phone never comes back by itself."""
    if not session_key:
        return
    from importlib import import_module

    from django.conf import settings
    from django.contrib.auth import SESSION_KEY as USER_KEY

    try:
        store = import_module(settings.SESSION_ENGINE).SessionStore(session_key=session_key)
        if str(store.get(USER_KEY) or "") != dev["user_id"]:
            return
        store["mobile_device"] = dev["id"]
        store.save()
    except Exception:  # noqa: BLE001 - signed out meanwhile: there is no sign-in to tie
        log.warning("phone %s: the sign-in it came from could not be tied to it", dev["id"], exc_info=True)


def seen_before(user_id: str, org_id: str) -> bool:
    """Whether this person ever had a phone or a tablet here, removed ones too."""
    return any((_device(i) or {}).get("platform") in PHONES for i in _ids(user_id, org_id))


def _rouh_name(_config=None) -> str:
    try:
        from .config import config

        return getattr(config, "assistant_name", "") or "Rouh"
    except Exception:  # noqa: BLE001
        return "Rouh"


def _mine(user_id: str, org_id: str, device_id: str) -> dict:
    rec = _device(device_id)
    if rec is None or rec.get("user_id") != str(user_id) or rec.get("org_id") != str(org_id):
        raise Refused("There is no such phone.", 404)
    return rec


def confirm(user_id: str, org_id: str, device_id: str) -> dict:
    """The person says yes, on the computer: the phone is theirs now."""
    now = time.time()
    rec = _expire(_mine(user_id, org_id, device_id), now)
    if rec.get("state") == PAIRED:
        return shown(rec, now)
    if rec.get("state") != WAITING:
        raise Refused("That code ran out. Press Add device for a new one.", 410)
    rec["state"] = PAIRED
    rec["paired_at"] = now
    _save(rec)
    log.info("phone %s paired for user %s", device_id, user_id)
    from . import mobile_relay

    mobile_relay.tie_later(rec)
    return shown(rec, now)


def refuse(user_id: str, org_id: str, device_id: str) -> dict:
    rec = _mine(user_id, org_id, device_id)
    if rec.get("state") == WAITING:
        rec["state"] = REFUSED
        rec["refused_why"] = "refused"
        _save(rec)
    return shown(rec)


def revoke(user_id: str, org_id: str, device_id: str) -> dict:
    """The phone ends now: its next request is refused, its web session ended, its pushes stop."""
    rec = _mine(user_id, org_id, device_id)
    if rec.get("state") != REVOKED:
        token = _opened(rec.get("push_token") or "")
        rec["state"] = REVOKED
        rec["revoked_at"] = time.time()
        rec["push_token"] = ""
        rec["push_key"] = ""
        _save(rec)
        _forget_session(device_id)
        from . import device_socket

        device_socket.drop(device_id)
        log.info("phone %s revoked for user %s", device_id, user_id)
        if token:
            from . import mobile_relay

            mobile_relay.untie_later(rec.get("platform") or "", token)
    return shown(rec)


def rename(user_id: str, org_id: str, device_id: str, name: str) -> dict:
    rec = _mine(user_id, org_id, device_id)
    name = _short(name, NAME_MOST)
    if not name:
        raise Refused("Give the phone a name.", 400)
    rec["name"] = name
    _save(rec)
    return shown(rec)


def set_grant(user_id: str, org_id: str, device_id: str, grant: str, on: bool) -> dict:
    if grant not in GRANTS:
        raise Refused("There is no such permission.", 400)
    rec = _mine(user_id, org_id, device_id)
    if rec.get("state") != PAIRED:
        raise Refused("Only a phone that is signed in has permissions.", 409)
    rec.setdefault("grants", {})[grant] = bool(on)
    _save(rec)
    return shown(rec)


def may(device_id: str, grant: str) -> bool:
    """Whether Rouh may ask this phone for `grant` now. The phone checks again on its side."""
    rec = _device(device_id)
    return bool(rec and rec.get("state") == PAIRED and (rec.get("grants") or {}).get(grant))


# --- signed requests -----------------------------------------------------------------------------

_NONCES: dict[str, dict[str, float]] = {}
_NONCE_LOCK = threading.Lock()


def _fresh_nonce(device_id: str, nonce: str, now: float) -> bool:
    with _NONCE_LOCK:
        seen = _NONCES.setdefault(device_id, {})
        for n, at in list(seen.items()):
            if now - at > NONCE_S:
                del seen[n]
        if nonce in seen:
            return False
        seen[nonce] = now
        return True


def request_text(method: str, path: str, when: str, nonce: str, body: bytes) -> bytes:
    return "\n".join(["rouh-req-v1", method.upper(), path, when, nonce,
                      sha256_b64u(body or b"")]).encode("utf-8")


def check_request(method: str, path: str, headers, body: bytes, *, waiting_ok: bool = False,
                  now: float | None = None) -> dict:
    """The phone that signed this request, or Refused (PROTOCOL.md, section 3)."""
    now = now or time.time()
    device_id = str(headers.get("Rouh-Device") or "")
    when = str(headers.get("Rouh-Time") or "")
    nonce = str(headers.get("Rouh-Nonce") or "")
    signature = str(headers.get("Rouh-Signature") or "")
    if not (device_id and when and nonce and signature):
        raise Refused("This request is not signed by a paired device.", 401, "unsigned")
    if not re.fullmatch(r"\d{9,11}", when) or abs(now - int(when)) > SKEW_S:
        raise Refused("This request came too late, or the device's clock is far from Rouh's. Check its date and time "
                      "if this keeps happening.", 401, "clock")
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", nonce):
        raise Refused("This request is not signed by a paired device.", 401, "unsigned")
    rec = _device(device_id)
    if rec is None:
        raise Refused("This device is not paired with this Rouh.", 401, "unknown")
    if not verify(rec.get("device_key") or "", signature, request_text(method, path, when, nonce, body)):
        raise Refused(f"This {noun(rec)}'s signature did not check out.", 401, "signature")
    rec = _expire(rec, now)
    state = rec.get("state")
    if state == REVOKED:
        raise Refused(f"This {noun(rec)} was removed from Rouh. " + (
            "Sign in on it again to use it." if rec.get("platform") in PHONES
            else "Pair it again on the Devices page."), 403, "removed")
    if state == REFUSED:
        raise Refused("This pairing was refused or ran out. Pair again on the Devices page.", 403, "refused")
    if state == WAITING and not waiting_ok:
        raise Refused(f"Confirm this {noun(rec)} on the Devices page first.", 403, "waiting")
    if not _fresh_nonce(device_id, nonce, now):
        raise Refused("This request was already used.", 401, "used")
    # The app's version and build, which Rouh Mobile says on every signed request (`Rouh-App`, not
    # signed: only shown), so the Devices page and the log say which build a phone really runs.
    app = _short(headers.get("Rouh-App"), 20)
    app = app if re.fullmatch(r"[0-9][0-9A-Za-z .()_-]{0,19}", app or "") else ""
    # Its system, such as "iOS 26.1", from an app new enough to say it (`Rouh-OS`), for `rouh/apps_report.py`.
    runs = _short(headers.get("Rouh-OS"), 40)
    changed = (bool(app) and rec.get("app_version") != app) or (bool(runs) and rec.get("os") != runs)
    if changed:
        rec["app_version"] = app or rec.get("app_version") or ""
        rec["os"] = runs or rec.get("os") or ""
    if changed or now - float(rec.get("last_seen_at") or 0) >= SEEN_EVERY:
        rec["last_seen_at"] = now
        _save(rec)
    return rec


def pair_state(rec: dict) -> dict:
    out = {"state": rec.get("state")}
    if rec.get("state") == REFUSED and rec.get("refused_why") == "expired":
        out["state"] = "expired"
    return out


def set_push_token(rec: dict, token: str) -> None:
    token = _short(token, PUSH_TOKEN_MOST)
    old = _opened(rec.get("push_token") or "")
    rec["push_token"] = _sealed(token) if token else ""
    rec.pop("push_off", None)
    rec.pop("push_off_why", None)
    _save(rec)
    from . import mobile_relay

    if old and old != token:
        mobile_relay.untie_later(rec.get("platform") or "", old)
    if token and rec.get("state") == PAIRED:
        mobile_relay.tie_later(rec)


def unpair(rec: dict) -> None:
    revoke(rec["user_id"], rec["org_id"], rec["id"])


def me(rec: dict) -> dict:
    from . import mobile_commands

    return {"device": shown(rec), "grants": shown(rec)["grants"], "rouh_name": _rouh_name(),
            "commands": mobile_commands.grants_doc(rec)}


# --- the web view's sign-in ----------------------------------------------------------------------


def enter_token(rec: dict, next_path: str) -> str:
    """A one-time token, good for `ENTER_S`, that signs the app's web view in as this phone."""
    token = b64u(secrets.token_bytes(24))
    _put(ENTER + hashlib.sha256(token.encode()).hexdigest(),
         {"device_id": rec["id"], "next": safe_path(next_path), "expires_at": time.time() + ENTER_S})
    return token


def take_enter(token: str) -> dict | None:
    """The phone and the page a one-time token is for, once; None for anything else."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{32}", str(token or "")):
        return None
    key = ENTER + hashlib.sha256(token.encode()).hexdigest()
    got = _get(key)
    _drop(key)
    if not isinstance(got, dict) or time.time() > float(got.get("expires_at") or 0):
        return None
    rec = _device(got.get("device_id") or "")
    if rec is None or rec.get("state") != PAIRED:
        return None
    return {"device": rec, "next": got.get("next") or "/"}


def safe_path(path) -> str:
    """A path inside this Rouh, or "/" (PROTOCOL.md, section 4): the same rule as the app's."""
    p = str(path or "")
    if (not p.startswith("/") or p.startswith("//") or "\\" in p or len(p) > 512
            or re.search(r"[\x00-\x1f\x7f]", p) or re.match(r"^/+[a-z][a-z0-9+.-]*:", p, re.I)
            or "%2f%2f" in p.lower() or "%5c" in p.lower()):
        return "/"
    return p


_SESSION_CACHE: dict[str, tuple[float, bool]] = {}


def session_ok(device_id: str) -> bool:
    """Whether a web session bound to this phone may stay (the gate asks on every request)."""
    now = time.monotonic()
    hit = _SESSION_CACHE.get(device_id)
    if hit and now - hit[0] < SESSION_CACHE_S:
        return hit[1]
    rec = _device(device_id)
    ok = bool(rec and rec.get("state") == PAIRED)
    _SESSION_CACHE[device_id] = (now, ok)
    return ok


def _forget_session(device_id: str) -> None:
    _SESSION_CACHE.pop(device_id, None)


# --- approvals -----------------------------------------------------------------------------------


def digest_of(d: dict) -> str:
    """What the person saw of a decision, fixed (PROTOCOL.md, section 6)."""
    return sha256_b64u(canonical({
        "v": 1, "id": d.get("id"), "number": d.get("number"),
        "title": d.get("title") or "", "question": d.get("question") or "",
        "risk": d.get("risk") or "", "risk_note": d.get("risk_note") or "",
        "options": [[str(o.get("id")), str(o.get("label") or "")] for o in d.get("options") or []],
    }))


def decision_for_phone(d: dict) -> dict:
    return {"id": d["id"], "number": d.get("number"), "title": d.get("title") or "",
            "question": d.get("question") or "", "risk": d.get("risk") or "",
            "risk_note": d.get("risk_note") or "", "why": d.get("why") or "", "status": d.get("status"),
            "options": [{"id": str(o.get("id")), "label": str(o.get("label") or "")}
                        for o in d.get("options") or []],
            "digest": digest_of(d), "path": _decision_path(d)}


def _decision_path(d: dict) -> str:
    """Where a tap on a decision's notification goes. A write to a phone is approved on that phone only, so its
    path says ``on=phone``: the app opens its own Face ID sheet for it, and an older app the page."""
    try:
        from . import decisions

        if d.get("source") == "phone":
            return safe_path(f"/decisions/{int(d['id'])}?on=phone")
        return safe_path(decisions.page_of(d))
    except Exception:  # noqa: BLE001
        return "/decisions"


def decision_ref(ident):
    """A decision as the phone names it: its own id (PROTOCOL.md, `decision.id`), never its number."""
    text = str(ident or "")
    return int(text) if text.isdigit() and len(text) < 19 else None


def approval_text(device_id: str, decision_id, choice: str, digest: str, when, nonce: str) -> bytes:
    return "\n".join(["rouh-approve-v1", device_id, str(decision_id), choice, digest, str(when),
                      nonce]).encode("utf-8")


_APPROVALS: dict[str, float] = {}


def check_approval(rec: dict, d: dict, body: dict, now: float | None = None) -> str:
    """The choice a Face ID signed answer makes, or Refused. Nothing is answered here."""
    now = now or time.time()
    choice = str(body.get("choice") or "")
    digest = str(body.get("digest") or "")
    when = body.get("time")
    nonce = str(body.get("nonce") or "")
    if not isinstance(when, int) or abs(now - when) > SKEW_S:
        raise Refused("The approval is too old. Open it again on the phone.", 401)
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", nonce):
        raise Refused("The approval is not signed.", 401)
    if not verify(rec.get("approval_key") or "", str(body.get("approval") or ""),
                  approval_text(rec["id"], d["id"], choice, digest, when, nonce)):
        raise Refused("The approval's Face ID signature did not check out.", 401)
    with _NONCE_LOCK:
        for k, at in list(_APPROVALS.items()):
            if now - at > NONCE_S:
                del _APPROVALS[k]
        if f"{rec['id']}:{nonce}" in _APPROVALS:
            raise Refused("This approval was already used.", 401)
        _APPROVALS[f"{rec['id']}:{nonce}"] = now
    if choice not in {str(o.get("id")) for o in d.get("options") or []}:
        raise Refused("That is not one of this question's answers.", 400)
    if not hmac.compare_digest(digest, digest_of(d)):
        raise Refused("This changed since your phone showed it. Open it again to see it as it is now.", 409)
    return choice


def answer_decision(rec: dict, decision_id: str, body: dict) -> dict:
    """A decision answered from the phone, after its Face ID signature is checked."""
    from . import decisions

    who = type("Who", (), {"user_id": rec["user_id"], "org_id": rec["org_id"]})()
    ref = decision_ref(decision_id)
    d = decisions.get(who, ref) if ref is not None else None
    if d is None:
        raise Refused("There is no such question.", 404)
    choice = check_approval(rec, d, body)
    if d.get("source") == "phone":
        # A write to the phone: keep the very signature made here, so the write carries it.
        from . import mobile_commands

        mobile_commands.approved_on_phone(rec, d, body)
    try:
        # The Face ID signature covers the digest, and the digest covers the risk and its note: it is
        # the person's confirmation of a gated risk, as typing the risk's word is on the screen.
        got = decisions.answer(who, d["id"], choice=[choice], channel="phone", by=f"phone:{rec['id']}",
                               confirm=d.get("risk") or "")
    except decisions.Refused as exc:
        raise Refused(str(exc), 409) from None
    try:
        from . import computer_use

        # A computer-use commit keeps the signed answer itself, for the Mac to check (task 219).
        computer_use.keep_signed(rec, d, body)
    except Exception:  # noqa: BLE001
        log.exception("computer use: the signed approval could not be kept")
    log.info("decision %s answered from phone %s", d["id"], rec["id"])
    return {"ok": True, "said": got.get("said") or "Answered."}


# --- pushes --------------------------------------------------------------------------------------


def paired_phones(user_id: str, org_id: str) -> list[dict]:
    out = []
    for i in _ids(user_id, org_id):
        rec = _device(i)
        if (rec and rec.get("user_id") == str(user_id) and rec.get("org_id") == str(org_id)
                and rec.get("state") == PAIRED and rec.get("push_token") and not rec.get("push_off")):
            out.append(rec)
    return out


def plain_of(kind: str, title: str, body: str, path: str, *, decision: dict | None = None,
             notification_id: str = "") -> dict:
    kind = kind if kind in KINDS else "needs_you"
    out = {"v": 1, "id": notification_id or b64u(secrets.token_bytes(9)), "kind": kind,
           "title": _short(title, 200) or "Rouh",
           "body": re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", "", str(body or "")).strip()[:1200], "path": safe_path(path),
           "at": int(time.time())}
    if decision:
        # Everything the digest covers travels with it, so the phone's lock screen can show it whole and
        # check the digest without reaching Rouh first (PROTOCOL.md, section 5).
        out["decision"] = {"id": decision["id"], "number": decision.get("number"),
                           "title": decision.get("title") or "", "question": decision.get("question") or "",
                           "risk": decision.get("risk") or "", "risk_note": decision.get("risk_note") or "",
                           "digest": digest_of(decision),
                           "options": [{"id": str(o.get("id")), "label": str(o.get("label") or "")}
                                       for o in decision.get("options") or []]}
    return out


def envelope_for(rec: dict, plain: dict) -> dict:
    return seal(unb64u(_opened(rec["push_key"])), rec["id"], plain["id"], plain)


def pushed(rec_id: str, ok: bool, gone: bool = False) -> None:
    """What became of a push to this phone, for the Devices page."""
    rec = _device(rec_id)
    if rec is None:
        return
    rec["last_push_at"] = time.time()
    rec["last_push_ok"] = bool(ok)
    if gone:
        rec["push_off"] = True
        rec["push_off_why"] = "The phone's push address ran out. Opening Rouh on the phone renews it."
    _save(rec)


def push_token_of(rec: dict) -> str:
    return _opened(rec.get("push_token") or "")


def as_said(question: str) -> str:
    """A phone write's lines as people write them: "Sun 27 Dec 2026, 10:00" for the time the signed words
    carry, no line that says nothing, and not the title, which stands above it. For showing only; what is signed stays as it is."""
    from datetime import datetime

    def when(m):
        try:
            at = datetime.fromisoformat(m[0])
        except ValueError:
            return m[0]
        return f"{at:%a} {at.day} {at:%b %Y, %H:%M}"
    kept = [line for line in str(question or "").split("\n")
            if not re.fullmatch(r"\s*[\w ]+:\s*|Title: .*|All day: no|Calendar: default|List: default", line)]
    return "\n".join(re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?([+-]\d\d:\d\d|Z)?", when, line) for line in kept)


def decision_words(d: dict) -> tuple[str, str]:
    """The title and the body a decision's notification shows: the amount and the recipient in full,
    because an approval never covers anything the person did not see."""
    from . import decisions

    title = f"{decisions.name_of(d)}: {d.get('title') or d.get('question') or 'Rouh needs your answer'}"
    asked = d.get("question") if d.get("title") else ""
    if d.get("source") == "phone":
        asked = as_said(asked)
    parts = [asked, d.get("risk_note") or "", d.get("why") or ""]
    return title, "\n".join(p for p in parts if p)


__all__ = ["GRANTS", "PAIR_S", "Refused", "answer_decision", "check_request", "confirm", "digest_of",
           "listed", "pair", "qr_svg", "refuse", "rename", "revoke", "seal", "session_ok", "set_grant",
           "start_pairing"]
