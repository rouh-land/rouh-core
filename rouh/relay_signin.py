"""Signing in on another of this Rouh's addresses with a one-time code: the QR code for the phone
(`signin_link`), and a link opened on one address by somebody signed in on another (`hop_chain`,
`hop_code`). The codes are held in memory only (`_CODES`), and each works once (`take_signin`).
"""
from __future__ import annotations

import hashlib
import io
import os
import secrets
import time
from urllib.parse import urlsplit

#: How long a sign-in code shown as a QR code lasts.
SIGNIN_SECONDS = 600
SIGNIN_PATH = "/phone/in"
_CODES: dict[str, tuple[str, float, str]] = {}


def signin_link(user, purpose: str = "phone", base: str = "") -> dict:
    """A one-time sign-in link to the phone address, for the owner signed in on the computer:
    shown as a QR code, good once, for ten minutes; a new one ends the one before of the same
    purpose ("phone" for the QR code, "open" for Rouh for Mac's Open Rouh, step 140-13). It goes to
    the chosen address once its certificate covers it, else the born one; or to ``base``, the
    owner's own domain on a Linux server (``rouh domain``, task 176, step 176-25)."""
    from . import birth

    url = base.rstrip("/") or relay.preferred_address()
    if not url:
        raise relay.Refused("This Rouh has no address yet.")
    code = secrets.token_urlsafe(24)
    digest = hashlib.sha256(code.encode()).hexdigest()
    with relay._LOCK:
        for k, (uid, _, why) in list(relay._CODES.items()):
            if uid == str(user.pk) and why == purpose:
                relay._CODES.pop(k, None)
        relay._CODES[digest] = (str(user.pk), time.time() + relay.SIGNIN_SECONDS, purpose)
    link = f"{url}{relay.SIGNIN_PATH}?code={code}"
    return {"link": link, "address": url, "qr": relay.birth_qr(link), "until": time.time() + relay.SIGNIN_SECONDS,
            "seconds": relay.SIGNIN_SECONDS, "name": getattr(birth.current(str(user.org_id)), "name", "")}


# --- the owner's own links, wherever they are signed in (7 December 2026) --------------------------
#
# Petar, 7 December 2026: "I can't open and verify what I shared because I am not logged in there."
# A sign-in lives on the name it was made on, and a Rouh answers on several: its address on the relay
# (the chosen name), the born name kept for backup, and an installation's own public address (Petar's
# Rouh is signed in on rouh.is). So a link opened on one of them by somebody not signed in there first
# asks this Rouh's other addresses, in the same browser, whether they are signed in there (`hop`): the
# first that is gives a one-time code back to the address the link was opened on, which signs them in
# there too (`/phone/in`), and on they go to the link. Signed in nowhere, they come back to the link as
# before. A code only ever goes to one of this Rouh's own addresses, works once, for a minute.

HOP_PATH = "/phone/hop"
HOP_SECONDS = 60
#: The cookie that says, on the address a link was opened on, that the other addresses were asked
#: already: a person signed in nowhere is not sent round them again for `HOP_AGAIN` seconds, which
#: is the round trip and no more, so somebody who signs in elsewhere is not kept waiting after it.
HOP_COOKIE = "rouh_hop"
HOP_AGAIN = 60


def _host_of(url: str) -> str:
    try:
        return (urlsplit(str(url or "")).hostname or "").lower()
    except ValueError:
        return ""


def own_addresses(held: dict | None = None) -> list[str]:
    """Every address this Rouh answers its own people on, as whole origins, each once: the current
    one on the relay, the installation's public address, its own domain (``rouh domain``), then the
    relay's other names. A relay name is listed only once its certificate covers it."""
    from .config import config

    held = relay.read() if held is None else held
    out: list[str] = []
    on = bool(held.get("on") and held.get("hostname"))
    if on:
        out.append(relay.share_address(held))
    public = str(getattr(config, "public_url", "") or "").strip().rstrip("/")
    if public.startswith(("http://", "https://")):
        out.append(public)
    edge = os.environ.get("ROUH_DOMAIN", "").strip().lower().rstrip(".")
    if edge:
        out.append(f"https://{edge}")
    if on:
        out += [relay.origin(n, held) for n in relay.hostnames(held) if n in relay._cert_names(held)]
    seen, kept = set(), []
    for a in out:
        h = relay._host_of(a)
        if a and h and h not in seen:
            seen.add(h)
            kept.append(a.rstrip("/"))
    return kept


def own_origin(url: str) -> str:
    """``url``'s origin when it is exactly one of this Rouh's own addresses, else ""."""
    try:
        p = urlsplit(str(url or "").strip())
    except ValueError:
        return ""
    if p.scheme not in ("http", "https") or not p.hostname:
        return ""
    mine = f"{p.scheme}://{p.netloc}".lower()
    return next((a for a in relay.own_addresses() if a.lower() == mine), "")


def here_origin(request) -> str:
    """The own address a request came in on, by its host, else ""."""
    try:
        asked = (request.get_host() or "").split(":")[0].strip().lower()
    except Exception:  # noqa: BLE001 - a host Django would refuse
        return ""
    return next((a for a in relay.own_addresses() if relay._host_of(a) == asked), "") if asked else ""


def hop_chain(back: str) -> list[str]:
    """The other addresses to ask, in order, for a link opened on ``back``. An address that opens only
    on one computer is asked only when ``back`` is one too (a test world): a stranger's browser is
    never sent to its own computer."""
    from .outside_links import is_local

    here = relay._host_of(back)
    local = is_local(back)
    return [a for a in relay.own_addresses() if relay._host_of(a) != here and (local or not is_local(a))]


def hop_code(user) -> str:
    """A one-time code that signs ``user`` in on another of this Rouh's own addresses, for a minute."""
    code = secrets.token_urlsafe(24)
    digest = hashlib.sha256(code.encode()).hexdigest()
    now = time.time()
    with relay._LOCK:
        for k, (_, until, _why) in list(relay._CODES.items()):
            if until <= now:
                relay._CODES.pop(k, None)
        relay._CODES[digest] = (str(user.pk), now + relay.HOP_SECONDS, "hop")
    return code


def take_signin(code: str) -> str:
    """The account a sign-in code was made for, once; "" for a wrong, used or old one."""
    digest = hashlib.sha256(str(code or "").encode()).hexdigest()
    with relay._LOCK:
        uid, until, _ = relay._CODES.pop(digest, ("", 0.0, ""))
    return uid if uid and until > time.time() else ""


def birth_qr(text: str) -> str:
    """A QR code of ``text`` as SVG markup, the way the recovery words' one is drawn."""
    import segno

    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="svg", xmldecl=False, svgns=True, nl=False, scale=5, border=2,
                                     dark="#000", light="#fff")
    return buf.getvalue().decode()


# Imported last: `relay` imports this module at its own bottom, so either loads first. Every name of the
# relay's is read there at the moment of use, so one set on `relay` is the one used here.
from . import relay  # noqa: E402
