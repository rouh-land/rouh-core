"""The mail recovery key of a Rouh's own address: what opens its locked mail at rouh.land.

Petar, 24 December 2026: "Build the three fixes", so that a dead machine can get its recent mail back.
With the upgrade rouh.land keeps each email a Rouh collected for 90 days more, locked to this key's public half
(rouh-land's `rouhmail/locked.py`); the key itself never leaves the Rouh but as the text its owner saves
somewhere else. PROTOCOL.md, "The mail recovery key", is the format.

The key is 20 random bytes, written as `RMAIL-` and nine groups of four letters and digits, the last of
them a check, so a mistyped letter is caught here and never sent. It is not the twelve recovery words of
the Rouh's birth, which give the Rouh its name back.

    key = Key.new(); key.text; Key.read("rmail-...")     made, written, typed back
    key.proof("open", <daily public key>)                rouh.land's proof that this Rouh holds it
    key.open(<message id>, <locked bytes>)               (the facts, the whole message)
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # no I, L, O or U: a 1, a 0 and a V are never in doubt
PREFIX = "RMAIL"
SIZE = 20
MAGIC = b"RMC1"
INFO = b"rouhmail locked copy v1"


class BadKey(ValueError):
    """What was typed is not a mail recovery key, in a sentence for the owner."""


class WontOpen(ValueError):
    """A locked message this key does not open."""


def _letters(n: int, count: int) -> str:
    return "".join(ALPHABET[(n >> (5 * i)) & 31] for i in reversed(range(count)))


def _check(secret: bytes) -> str:
    return _letters(int.from_bytes(hashlib.sha256(b"rouhmail key check\n" + secret).digest()[:4], "big") >> 12, 4)


class Key:
    def __init__(self, secret: bytes) -> None:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        if len(secret) != SIZE:
            raise BadKey("That is not a mail recovery key.")

        def part(what: bytes) -> bytes:
            return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"rouhmail recovery key v1", info=what).derive(secret)

        raw = (serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self._secret = secret
        self._open = X25519PrivateKey.from_private_bytes(part(b"seal"))
        self._sign = Ed25519PrivateKey.from_private_bytes(part(b"sign"))
        self.seal = base64.b64encode(self._open.public_key().public_bytes(*raw)).decode()
        self.sign = base64.b64encode(self._sign.public_key().public_bytes(*raw)).decode()

    def __repr__(self) -> str:
        return "Key(...)"

    @classmethod
    def new(cls) -> "Key":
        return cls(secrets.token_bytes(SIZE))

    @classmethod
    def read(cls, typed) -> "Key":
        """The key somebody typed or pasted: capitals, spaces and dashes do not matter."""
        t = re.sub(r"[^A-Z0-9]", "", str(typed or "").upper())
        if not t:
            raise BadKey("Enter the mail recovery key first.")
        t = t[len(PREFIX):] if t.startswith(PREFIX) else t
        t = t.replace("O", "0").replace("I", "1").replace("L", "1")
        if len(str(typed).split()) == 12 and re.fullmatch(r"[A-Za-z\s]+", str(typed)):
            raise BadKey("Those look like Rouh's twelve recovery words, which are another key. The mail recovery key "
                         "starts with RMAIL.")
        if len(t) != 36 or any(c not in ALPHABET for c in t):
            raise BadKey("That is not a whole mail recovery key: it is RMAIL and nine groups of four letters and digits.")
        n = 0
        for c in t[:32]:
            n = n << 5 | ALPHABET.index(c)
        secret = n.to_bytes(SIZE, "big")
        if _check(secret) != t[32:]:
            raise BadKey("A letter or digit in that key is wrong.")
        return cls(secret)

    @property
    def text(self) -> str:
        t = _letters(int.from_bytes(self._secret, "big"), 32) + _check(self._secret)
        return "-".join([PREFIX, *(t[i:i + 4] for i in range(0, 36, 4))])

    def proof(self, what: str, public_key: str) -> dict:
        """The public halves, and a signature that this Rouh holds the key, good for that ask, that daily
        key and five minutes. `what` is "key" (these are mine), "open" (give me what they lock) or "forget" (delete it)."""
        at = str(int(time.time()))
        said = f"rouhmail-{what}\n{public_key}\n{self.seal}\n{self.sign}\n{at}".encode()
        return {"seal": self.seal, "sign": self.sign, "at": at,
                "proof": base64.b64encode(self._sign.sign(said)).decode()}

    def open(self, mid: str, locked: bytes) -> tuple[dict, bytes]:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
        from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        if locked[:4] != MAGIC or len(locked) < 68:
            raise WontOpen("not a locked email")
        once, nonce, body = locked[4:36], locked[36:48], locked[48:]
        try:
            shared = self._open.exchange(X25519PublicKey.from_public_bytes(once))
            key = HKDF(algorithm=hashes.SHA256(), length=32, salt=once + base64.b64decode(self.seal), info=INFO).derive(shared)
            plain = ChaCha20Poly1305(key).decrypt(nonce, body, mid.encode())
            n = int.from_bytes(plain[:4], "big")
            facts = json.loads(plain[4:4 + n])
        except (InvalidTag, ValueError) as exc:
            raise WontOpen(type(exc).__name__) from None
        return facts if isinstance(facts, dict) else {}, plain[4 + n:]
