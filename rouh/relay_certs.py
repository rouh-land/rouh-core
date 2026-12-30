"""The address's certificate: where it is kept, the names it covers, when it is due, and getting one from
Let's Encrypt (`get_cert`, over `rouh/acme.py`), whose HTTP-01 check is answered here (`CHALLENGES`)
after the relay's port 80 was seen to lead to this Rouh (`answers_on_port_80`).
"""
from __future__ import annotations

import logging
import os
import secrets
import tempfile
import time

log = logging.getLogger("rouh.relay")

CHALLENGE_PATH = "/.well-known/acme-challenge/"


def _tls_dir() -> str:
    path = os.path.join(relay.folder(), "tls")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def cert_paths() -> tuple[str, str]:
    d = relay._tls_dir()
    return os.path.join(d, "cert.pem"), os.path.join(d, "key.pem")


def _cert_names(held: dict) -> list[str]:
    """The names the certificate on disk was got for ("a,b" since step 140-13, one name before)."""
    return [n for n in str(held.get("cert_for") or "").split(",") if n]


def has_cert(held: dict | None = None) -> bool:
    """A certificate for the born name is here (the chosen one may still be on its way)."""
    held = relay.read() if held is None else held
    cert, key = relay.cert_paths()
    return bool(held.get("hostname") and held.get("hostname") in relay._cert_names(held)
                and os.path.exists(cert) and os.path.exists(key))


def cert_covers_all(held: dict | None = None) -> bool:
    held = relay.read() if held is None else held
    return relay.has_cert(held) and set(relay.hostnames(held)) <= set(relay._cert_names(held))


#: The HTTP-01 answers being asked for right now, by token.
CHALLENGES: dict[str, str] = {}


def challenge_answer(token: str) -> str:
    return relay.CHALLENGES.get(token, "")


def _renew_at(cert_pem: str) -> float:
    from . import acme

    start, end = acme.not_before(cert_pem), acme.not_after(cert_pem)
    return start + (end - start) * 2 / 3


def needs_cert(held: dict | None = None) -> bool:
    held = relay.read() if held is None else held
    if not relay.cert_covers_all(held):
        return True
    cert, _ = relay.cert_paths()
    try:
        with open(cert, encoding="utf-8") as fh:
            return time.time() >= relay._renew_at(fh.read())
    except (OSError, ValueError):
        return True


def get_cert(names: list[str] | None = None) -> dict:
    """A certificate for the claimed name, from Let's Encrypt (or ``ROUH_ACME_DIRECTORY``), its
    HTTP-01 check answered through the relay's port 80. Blocking: run it in a thread.

    ``names``: the ones the relay was just seen to carry here; all of this Rouh's unless said. A name
    chosen since then is not asked for yet: Let's Encrypt would find nothing there and count a failed
    check, of which it allows only a few an hour (a fresh Rouh, 23 December 2026)."""
    from . import acme

    held = relay.read()
    host = held.get("hostname") or ""
    if not host:
        raise relay.Refused("There is no address to get a certificate for yet.")
    account = relay._open(held, "acme_account") or acme.new_key_pem()
    directory = acme.directory_url()
    kid = held.get("acme_kid") if held.get("acme_directory") == directory else ""
    # No contact address: Let's Encrypt sends no expiry mail any more, and it refuses an account
    # whose address it cannot check, which would leave the phone without a certificate.
    client = acme.Client(account, directory=directory, kid=kid or "")
    try:
        kid = client.account()
        relay._change(acme_account=relay._box().seal(account), acme_kid=kid, acme_directory=directory)
        key_pem = acme.new_key_pem()
        names = [n for n in names or relay.hostnames(held) if n in relay.hostnames(held)] or [host]
        chain = client.certificate(names, key_pem, publish=relay.CHALLENGES.__setitem__,
                                   unpublish=lambda t: relay.CHALLENGES.pop(t, None))
    except acme.AcmeError as exc:
        if "accountDoesNotExist" in str(exc):
            # The certificate service no longer knows the account: a new one on the next try,
            # rather than the same refusal for ever.
            relay._change(acme_account=None, acme_kid=None)
        raise
    finally:
        client.close()
    cert, key = relay.cert_paths()
    for path, text in ((key, key_pem), (cert, chain)):
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    until = acme.not_after(chain)
    relay._change(cert_for=",".join(names), cert_at=time.time(), cert_until=until, cert_error=None, cert_tried_at=time.time())
    log.info("relay: a certificate for %s, good until %s", ", ".join(names), time.strftime("%Y-%m-%d", time.gmtime(until)))
    return {"until": until}


def _http_port() -> int:
    """The relay's plain-HTTP port, which Let's Encrypt checks on: 80, another only in a test rig."""
    try:
        return int(os.environ.get("ROUH_RELAY_HTTP_PORT", "") or 80)
    except ValueError:
        return 80


def answers_on_port_80(name: str) -> str:
    """Whether ``name`` reaches this Rouh through the relay's port 80, the way Let's Encrypt's check
    will come: "" when it does, else what came back. Asked before Let's Encrypt is, so a name the
    relay or DNS does not route yet costs no failed check there (it allows only a few an hour)."""
    import httpx

    token = "rouh-probe-" + secrets.token_urlsafe(12)
    said = secrets.token_urlsafe(16)
    relay.CHALLENGES[token] = said
    port = relay._http_port()
    url = f"http://{name}" + ("" if port == 80 else f":{port}") + relay.CHALLENGE_PATH + token
    try:
        got = httpx.get(url, timeout=8.0, follow_redirects=False)
        if got.status_code == 200 and got.text.strip() == said:
            return ""
        return f"{name} on port {port} answered {got.status_code}, not as this Rouh"
    except httpx.HTTPError as exc:
        return f"{name} on port {port} did not answer ({type(exc).__name__})"
    finally:
        relay.CHALLENGES.pop(token, None)


# Imported last: `relay` imports this module at its own bottom, so either loads first. Every name of the
# relay's is read there at the moment of use, so one set on `relay` is the one used here.
from . import relay  # noqa: E402
