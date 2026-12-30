"""Speaking to the Gene Pool: its name, its address and its pinned key, a request signed with this
Rouh's key and the Pool's signed answer checked (`call`), and the small things every other part of
`rouh/genepool.py` uses: its refusal, this organisation's membership, the switch, the clock.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time

from . import site as _site

#: The place's working name, in one place so it is one change to rename (98-16, decision 1: Gene
#: Pool recommended; Gene Swap and Gene Marketplace were the other names said).
NAME = "Gene Pool"
SWITCH = "gene_pool"
KIND = "rouh-gene-pool"
#: rouh.land's registry and its signing key (98-14: key id f6283d53ebeabac7), pinned unless an
#: administrator pins another when joining.
#: Made from ROUH_SITE_URL, the one setting for Rouh's public site (`rouh/site.py`, task 165).
DEFAULT_URL = _site.url("/registry/pool/")
DEFAULT_KEY = ("-----BEGIN PUBLIC KEY-----\n"
               "MCowBQYDK2VwAyEAa5wap02Rg/R+dL5Bv479gDZ+EKMTsbC/pMOOUFGEHIg=\n"
               "-----END PUBLIC KEY-----\n")
TIMEOUT = 20.0


class Refused(ValueError):
    """Something the Pool or this Rouh will not do, with the reason in words."""


def _m():
    from . import models

    return models


def _now() -> float:
    return time.time()


def _cut(value, most: int = 300) -> str:
    return " ".join(str(value or "").split())[:most].replace("—", "-")


def on(org: str) -> bool:
    from . import switches

    return switches.on(SWITCH, org)


def _admin(who) -> None:
    if not getattr(who, "is_admin", False):
        raise Refused("Only an administrator of this Rouh does that.")


def membership(org: str):
    return _m().PoolMembership.objects.filter(org_id=org).first()


def lean_membership(org: str):
    """The membership without the Pool's catalogue, which is some 20 MB and takes a third of a second
    to read: for whoever asks only for a setting or where this Rouh stands."""
    return _m().PoolMembership.objects.filter(org_id=org).defer("catalogue").first()


def _box():
    from .config import config
    from .encryption import SecretBox

    return SecretBox(config.encryption_key, data_dir=config.data_dir)


def _when(at, who) -> str:
    from . import evolution

    return evolution.when_words(at, who) if at else ""


# --- talking to the Pool ---------------------------------------------------------------------------


def _sign(private_raw: bytes, method: str, path: str, body: bytes) -> dict:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    at = str(int(_now()))
    nonce = secrets.token_hex(16)
    msg = f"{method.upper()}\n{path}\n{at}\n{nonce}\n{hashlib.sha256(body).hexdigest()}".encode()
    sig = Ed25519PrivateKey.from_private_bytes(private_raw).sign(msg)
    return {"X-Rouh-Time": at, "X-Rouh-Nonce": nonce, "X-Rouh-Signature": base64.b64encode(sig).decode()}


def _address(base: str, rest: str) -> tuple[str, str]:
    from urllib.parse import urljoin, urlsplit

    from . import genelab

    url = urljoin(base if base.endswith("/") else base + "/", rest)
    genelab.url_ok(url)
    return url, urlsplit(url).path


def call(mem, method: str, rest: str, body: dict | None = None, *, private_raw: bytes | None = None,
         extra: dict | None = None, kind: str = KIND, raw: bytes | None = None,
         content_type: str = "application/json") -> dict:
    """One signed request to the Pool and its signed answer's payload. Refused, in words, for
    anything else: a sign-in page, a signature that does not hold, an error it said.

    `kind` and `raw` are for rouh.land's other services that a member speaks to the same way
    (`rouh/feedback.py`): the kind their answers are signed as, and a body of bytes sent as it is."""
    import httpx

    from . import genelab

    url, path = _address(mem.url or DEFAULT_URL, rest)
    sending = raw is not None or body is not None
    raw = raw if raw is not None else (json.dumps(body, ensure_ascii=False).encode() if body is not None else b"")
    if private_raw is None:
        if mem.private_key:
            private_raw = base64.b64decode(_box().open_(mem.private_key))
        else:
            # A Rouh that joined as born speaks with its birth's daily key (`rouh/birth.py`).
            from . import birth

            private_raw = birth.seed_for(mem.org_id, mem.public_key) if mem.public_key else None
            if private_raw is None:
                raise Refused(f"This Rouh has not joined the {NAME}.")
    headers = {"User-Agent": "Rouh gene pool", "Accept": "application/json",
               **_sign(private_raw, method, path, raw), **(extra or {})}
    if mem.rouh_id:
        headers["X-Rouh-Id"] = mem.rouh_id
    if sending:
        headers["Content-Type"] = content_type
    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
            r = client.request(method, url, content=raw if sending else None, headers=headers)
    except Exception as exc:  # noqa: BLE001 - said, not hidden
        raise Refused(f"The {NAME} could not be reached ({type(exc).__name__}).") from None
    if 300 <= r.status_code < 400:
        from . import birth

        born = birth.current(mem.org_id) if mem.org_id else None
        if born is not None and born.key_dead_at and mem.public_key == born.daily_public:
            raise Refused(f"The {NAME} no longer takes this Rouh: rouh.land doesn't recognise it any more.")
        raise Refused(f"The {NAME} answered with its sign-in page: it does not know this Rouh, or the "
                      "invitation was not right. It is closed to all but the Rouhs its staff invited "
                      "and those born on rouh.land.")
    try:
        doc = r.json()
    except ValueError:
        raise Refused(f"The {NAME} answered {r.status_code} with something that is not its signed answer.") from None
    key = genelab.load_key(mem.pool_key or DEFAULT_KEY)
    try:
        payload = genelab.verify(doc, key, kind)
    except genelab.Refused as exc:
        raise Refused(f"The {NAME}'s answer was refused: {exc}.") from None
    if payload.get("error"):
        raise Refused(f"The {NAME} said: {_cut(payload['error'], 300)}")
    return payload


def _fail(mem, why: str) -> None:
    _m().PoolMembership.objects.filter(id=mem.id).update(error=_cut(why, 500), error_at=_now(), updated_at=_now())
