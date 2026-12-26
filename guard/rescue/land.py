"""What the recovery page asks of rouh.land by itself: one sign-in letter, and one problem report.

Part of the protected core (guard/README.md, "The recovery page"). Signed with this Rouh's own key, as
Rouh signs (``rouh/birth.py``, ``rouh/genepool.py``), and the answer believed only when rouh.land's
key, pinned with the connection, signed it. It never asks rouh.land who may come in, and rouh.land
cannot ask anything of the recovery page.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.request
from urllib.parse import urljoin, urlsplit

from rouh_guard import geneverify

from . import people


class Refused(ValueError):
    """Not done, with the reason as a sentence."""


def _box_key() -> bytes:
    """The key Rouh's credentials are sealed with, however it was written (``rouh/encryption.py``)."""
    raw = (os.environ.get("ROUH_ENCRYPTION_KEY") or "").strip()
    if not raw:
        try:
            raw = (people.DATA / "secret.key").read_text().strip()
        except OSError:
            raw = ""
    for decode in (base64.urlsafe_b64decode, base64.b64decode, bytes.fromhex):
        try:
            got = decode(raw if decode is bytes.fromhex else raw + "=" * (-len(raw) % 4))
        except ValueError:
            continue
        if len(got) == 32:
            return base64.urlsafe_b64encode(got)
    raise Refused("This Rouh's own key could not be read.")


def unseal(sealed: str) -> str:
    if not sealed:
        return ""
    from cryptography.fernet import Fernet, InvalidToken

    try:
        return Fernet(_box_key()).decrypt(sealed.encode()).decode()
    except InvalidToken:
        raise Refused("This Rouh's own key could not be read.") from None


def born(c, org: str = "") -> dict | None:
    """This Rouh as rouh.land knows it: its name, its id there and its key; None when it is not connected."""
    import psycopg

    try:
        row = c.execute("SELECT name, registry_url, registry_key, registry_id, daily_public, daily_private, key_dead_at, org_id "
                        "FROM rouh_birth WHERE state = 'born' ORDER BY (org_id = %s) DESC, id LIMIT 1", (org,)).fetchone()
    except psycopg.Error:
        return None
    if row is None:
        return None
    return dict(zip(("name", "url", "key", "id", "public", "private", "dead", "org"), row))


def _call(url: str, pem: str, rest: str, body: dict, *, seed: bytes, kind: str, headers: dict) -> dict:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    full = urljoin(url if url.endswith("/") else url + "/", rest)
    try:
        geneverify.url_ok(full)
    except geneverify.Refused as exc:
        raise Refused(str(exc)) from None
    raw = json.dumps(body, ensure_ascii=False).encode()
    at, nonce = str(int(time.time())), secrets.token_hex(16)
    said = f"POST\n{urlsplit(full).path}\n{at}\n{nonce}\n{hashlib.sha256(raw).hexdigest()}".encode()
    req = urllib.request.Request(full, data=raw, method="POST", headers={
        "User-Agent": "Rouh rescue", "Accept": "application/json", "Content-Type": "application/json", "X-Rouh-Time": at,
        "X-Rouh-Nonce": nonce, "X-Rouh-Signature": base64.b64encode(Ed25519PrivateKey.from_private_bytes(seed).sign(said)).decode(), **headers})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            data = r.read(1 << 20)
    except urllib.error.HTTPError as exc:
        data = exc.read(1 << 20)
    except (urllib.error.URLError, OSError):
        raise Refused("rouh.land could not be reached just now.") from None
    try:
        got = geneverify.verify_pem(document=json.loads(data), pem=pem, kind=kind)
    except (ValueError, geneverify.Refused):
        raise Refused("rouh.land's answer could not be checked.") from None
    if got.get("error"):
        raise Refused(f"rouh.land said: {str(got['error'])[:300]}")
    return got


def can_send(org: str = "") -> bool:
    with people.database() as c:
        b = born(c, org)
    return bool(b and b["id"] and b["url"] and not b["dead"])


def letter(email: str, code: str) -> None:
    """One sign-in letter from rouh.land, with the code alone: a link would open Rouh's own page."""
    with people.database() as c:
        b = born(c)
    if not b or not b["id"]:
        raise Refused("This Rouh is not connected to rouh.land.")
    _call(b["url"], b["key"], "api/sign-in-letter", {"to": email, "link": "", "code": code}, kind="rouh-birth",
          seed=base64.b64decode(unseal(b["private"])), headers={"X-Rouh-Id": b["id"], "X-Rouh-Key": b["public"]})


def report(who: dict, text: str, version: str) -> bool:
    """One problem report, kept in this Rouh's outbox and sent now when rouh.land answers. True when it
    is there; False when Rouh sends it by itself once it runs (``rouh/feedback.py``, send_due)."""
    now, rid = time.time(), "fb_" + secrets.token_hex(8)
    with people.database() as c:
        c.execute("INSERT INTO feedback_outbox (id, org_id, user_id, author, email, body, page, files, version, state, remote_id, "
                  "remote_status, created_at, tries, next_try_at, error) VALUES (%s, %s, %s, '', %s, %s, '/recover', '[]', %s, 'queued', '', '', %s, 0, %s, '')",
                  (rid, who["org"], str(who["id"]), (who["emails"] or [""])[0], text, version[:40], now, now + 120))
        row = c.execute("SELECT url, pool_key, rouh_id, public_key, private_key FROM pool_membership "
                        "WHERE org_id = %s AND status = 'member'", (who["org"],)).fetchone()
        b = born(c, who["org"])
    if row is None:
        return False
    try:
        sealed = row[4] or (b["private"] if b and b["public"] == row[3] else "")
        if not sealed:
            return False
        got = _call(row[0], row[1], "../feedback/api/send", {
            "local_id": rid, "text": text, "sender": {"id": str(who["id"]), "name": "", "email": (who["emails"] or [""])[0]},
            "page": "/recover", "version": version[:40], "at": now, "files": []}, kind="rouh-feedback",
            seed=base64.b64decode(unseal(sealed)), headers={"X-Rouh-Id": row[2]} if row[2] else {})
    except Refused as exc:
        print(f"rescue: the report waits in this Rouh's outbox: {exc}", flush=True)
        return False
    with people.database() as c:
        c.execute("UPDATE feedback_outbox SET state = 'sent', remote_id = %s, remote_status = 'received', sent_at = %s, status_at = %s WHERE id = %s",
                  (str(got.get("id") or ""), now, now, rid))
    return True
