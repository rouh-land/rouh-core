"""Reaching a Rouh from a phone: its own address on the relay's domain, locked end to end.

A Rouh runs on its owner's computer, where a phone outside the house cannot reach it. A
Connected Rouh (the first run's "Connected · free · recommended", `rouh/web/firstrun.py`) is
given an address of its own, ``<its-name>.<the relay's domain>``, by the birth service's relay:

1. **The claim, at birth.** Right after the owner chooses Connected, the Rouh asks the claim
   endpoint (``ROUH_RELAY_URL`` + ``claim``) for its name's address, signed with its daily key
   the way the Gene Pool's requests are (`genepool._sign`), with its birth statement so the
   service can work its name out of its birth key (`rouh/names`). It gets back its hostname and
   its credentials for the relay. An "On its own" Rouh claims nothing and opens nothing.
2. **Open from birth.** Petar, 8 November 2026: "the relay should be working immediately at the
   registration." So the moment the claim is granted the address is on (`open_by_itself`): the
   Rouh starts frp's client, ``frpc``, which keeps one line open to the relay and reconnects by
   itself whenever the relay or the network goes away, and gets its certificate. Until 8 November
   it waited for the owner to press "Reach me from my phone", so a newborn Rouh showed an address
   that answered nothing (ERR_SSL_UNRECOGNIZED_NAME_ALERT: the relay had no route for the name).
   The owner can still turn it off (Settings, Connections, Phone), and off stays off.
3. **The relay never sees plain text.** Two ways in come through that line, both for this name
   only: HTTPS, which the relay routes by the name in the TLS hello and passes on still locked,
   unlocked here by frpc with this Rouh's own certificate and handed to Rouh's web server; and
   plain HTTP on port 80, which answers Let's Encrypt's HTTP-01 check and sends everything else
   to HTTPS. The certificate is Let's Encrypt's, got and renewed by this Rouh (`rouh/acme.py`).
4. **What is never reachable from outside.** frpc marks every request it hands over (a header it
   sets over anything the visitor sent, `MARK_HEADER`, and the visitor's address in the
   forwarding headers), so a request that came through the relay is never "from this machine"
   (`common.from_this_machine`), and the first-run pages and their setup code (`/setup...`) and
   the internal addresses answer 404 to it (`local_only`), except a hosted Rouh's first-run screens
   (`rouh/hosted.py`, task 214), whose customer is never on its machine. The owner, who has no password, signs
   in on the phone with a one-time code shown as a QR code on the computer (`signin_link`).

Everything that names a service is a setting, so an installation can have a relay of its own:
``ROUH_RELAY_URL`` (the claim endpoint's folder), ``ROUH_RELAY_DOMAIN`` (the relay's domain, rouh.is
by default: what a name is put on before the claim answers, and the domain a Rouh moves onto, below;
the claim's hostname is the truth), ``ROUH_RELAY_OLD_DOMAINS`` (domains the relay served before,
rouh.page: nothing answers there, and a Rouh still on one moves off it), ``ROUH_RELAY=0`` (no relay at all),
``ROUH_FRPC`` (the frpc binary), ``ROUH_ACME_DIRECTORY`` and, for tests, ``ROUH_ACME_CA_BUNDLE``
``ROUH_RELAY_CHECK_CA`` and ``ROUH_RELAY_HTTP_PORT`` (the relay's plain-HTTP port, 80).

The relay's own side (frps, its Login and NewProxy checks, the claim endpoint, the traffic
counts) is the service's and not in this repository; `PROTOCOL.md`, "The relay: a Rouh's phone
address", is the wire between the two.
"""
from __future__ import annotations

from . import site as _site

import asyncio
import base64
import contextlib
import hashlib
import hmac
import io
import json
import logging
import os
import platform
import re
import secrets
import shutil
import socket
import tarfile
import tempfile
import threading
import time
from urllib.parse import urljoin, urlsplit

log = logging.getLogger("rouh.relay")

#: Made from ROUH_SITE_URL, the one setting for Rouh's public site (`rouh/site.py`, task 165).
DEFAULT_URL = _site.url("/relay/")
#: rouh.is since 11 December 2026 (Petar: "I don't really need rouh.page. the important one is that
#: rouh.is becomes available as the relay"); rouh.page until then.
DEFAULT_DOMAIN = "rouh.is"
#: Domains the relay served before. Nothing is served on them since 25 December 2026 (Petar: "rouh.page to
#: stop working, and all rouh.is to work"), and no address is given on one. They are kept here for a Rouh
#: that was off or on old code since before the move: the relay still lets it in, and it asks rouh.land
#: again and moves onto the relay's domain by itself (`move_over`). A name typed with one is read as the name.
DEFAULT_OLD_DOMAINS = ("rouh.page",)
#: How often a Rouh still on an old domain asks rouh.land again when that did not move it. It has no
#: working address until it does, so minutes, not the hour it was while the old one still answered.
MOVE_GAP = 300.0
#: The frp release this Rouh runs, and each build's tarball by its sha256 (the release's own
#: frp_sha256_checksums.txt). Dockerfile.base installs the same one.
FRP_VERSION = "0.71.1"
FRP_SHA256 = {
    "linux_amd64": "1d9875210972a5d1a62b2dc4c48df45ab0af05d3ca1b5e494a014428259df803",
    "linux_arm64": "8edf590b0c396fa42f9c147121a76af83cfc2002b08f5aef0ea1008c43482019",
    "darwin_amd64": "8acb59b6fb998cc8d209d1373d90bf70fa5ec3efeb4dfbc7bda6ce3abd78cb45",
    "darwin_arm64": "d15d0324b99e14619c9aa46e37f6db588c06a09be4bc6f7948890b6b61077842",
}
FRP_DOWNLOAD = "https://github.com/fatedier/frp/releases/download/v{v}/frp_{v}_{build}.tar.gz"
#: The header frpc sets on every request it hands to Rouh, over anything a visitor sent.
MARK_HEADER = "x-rouh-relay"
#: Addresses a request through the relay never reaches.
LOCAL_ONLY = ("/setup", "/internal/")
TIMEOUT = 20.0
#: A name taken on rouh.land is waited for longer than other requests: on 21 December 2026 a Rouh gave
#: up on one that rouh.land went on to take, and never learned it had (`choose_name`).
NAME_TIMEOUT = 45.0
#: How long a sign-in code shown as a QR code lasts.
SIGNIN_SECONDS = 600
SIGNIN_PATH = "/phone/in"
CHALLENGE_PATH = "/.well-known/acme-challenge/"
#: How often the supervisor looks at frpc, and checks the address from outside.
LOOK_EVERY = 3.0
#: Every minute since 10 December 2026 (was 10 minutes): the night every rouh.page address failed, a
#: Rouh said "connected" for hours while nobody could open it (`docs/relay-outage-2026-12-10.md`).
CHECK_EVERY = 60.0
#: How many checks from outside in a row the address people are sent may miss before Rouh stops saying
#: it can be reached (`reachable`): two, so one lost packet never does.
UNREACHABLE_AFTER = 2
#: Misses in a row after which this Rouh heals its side by itself: frpc, its line to the relay, is
#: started again (`watch_address`), at most once every HEAL_GAP.
HEAL_AFTER = 3
HEAL_GAP = 600.0
#: How many checks from outside in a row the address people are sent may miss before its owner is
#: told, once (`watch_address`): five, about five minutes, so a landing's restart of a minute never is.
ADDRESS_MISSES = 5
USAGE_EVERY = 1800.0
RENEW_LOOK_EVERY = 6 * 3600.0


class Refused(ValueError):
    """Something the relay, or this Rouh, will not do, with the reason in words."""


class NotThere(Refused):
    """The service has no such address: a rouh.land from before it."""


class Unreached(Refused):
    """rouh.land did not answer in time, or could not be reached: whether it did the thing is not known."""


# --- settings ------------------------------------------------------------------------------------


def enabled() -> bool:
    return os.environ.get("ROUH_RELAY", "").strip().lower() not in ("0", "false", "no", "off")


def service_url() -> str:
    url = os.environ.get("ROUH_RELAY_URL", "").strip() or DEFAULT_URL
    return url if url.endswith("/") else url + "/"


def domain() -> str:
    return (os.environ.get("ROUH_RELAY_DOMAIN", "").strip().lower() or DEFAULT_DOMAIN).strip(".")


def domains() -> list[str]:
    """The relay's domain, then each it served before: what a relay address is recognised by."""
    raw = os.environ.get("ROUH_RELAY_OLD_DOMAINS")
    old = [d.strip().lower().strip(".") for d in raw.split(",")] if raw is not None else list(DEFAULT_OLD_DOMAINS)
    out = [domain()]
    return out + [d for d in old if d and d not in out]


def on_relay_domain(host: str) -> bool:
    """Whether ``host`` is a name on the relay's domain, or on one it served before."""
    host = str(host or "").split(":")[0].strip().lower().rstrip(".")
    return any(host.endswith("." + d) for d in domains())


def is_address(host: str) -> bool:
    """Whether ``host`` is a name on the relay's domain as it is now: one that can be opened."""
    host = str(host or "").split(":")[0].strip().lower().rstrip(".")
    return host.endswith("." + domain())


def label_for(name: str) -> str:
    """The address's first part, as the relay gives it by default: "Still Heron" -> still-heron."""
    return "-".join("".join(c for c in w.lower() if c.isalnum()) for w in str(name).split() if w)


# --- the state, kept in the data folder ----------------------------------------------------------

_LOCK = threading.RLock()


def folder() -> str:
    from .config import config

    path = os.path.join(config.data_dir, "relay")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def _state_file() -> str:
    return os.path.join(folder(), "state.json")


_READ: dict = {"at": None, "held": {}}


def _stamp(st: os.stat_result) -> tuple:
    return st.st_ino, st.st_mtime_ns, st.st_size


def read() -> dict:
    """The state, read again only when the file changed: every request asks `through`.

    The time alone does not say so. Before Linux 6.13 (Rouh for Mac's own Linux is 6.8) two writes
    a few milliseconds apart get the same time, so the second was not seen here, and the next
    `_change` wrote the older state back over it. On 23 December 2026 that lost a Mac's name just
    chosen: rouh.land had given it, and the Rouh waited for nothing. So this process keeps what it
    wrote itself (`_write`), and tells files apart by their inode and size too."""
    path = _state_file()
    try:
        if _READ["at"] == _stamp(os.stat(path)):
            return dict(_READ["held"])
        # Under the lock, so an older state is never kept here over one just written.
        with _LOCK:
            with open(path, encoding="utf-8") as fh:
                at = _stamp(os.fstat(fh.fileno()))
                held = json.load(fh)
            held = held if isinstance(held, dict) else {}
            _READ.update(at=at, held=held)
            return dict(held)
    except (OSError, ValueError):
        return {}


def _write(held: dict) -> None:
    path = _state_file()
    fd, tmp = tempfile.mkstemp(prefix=".state.", dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(held, fh, indent=1, sort_keys=True)
    os.chmod(tmp, 0o600)
    at = _stamp(os.stat(tmp))
    os.replace(tmp, path)
    _READ.update(at=at, held=dict(held))


def _change(**changes) -> dict:
    with _LOCK:
        held = read()
        for k, v in changes.items():
            if v is None:
                held.pop(k, None)
            else:
                held[k] = v
        _write(held)
        return held


def _box():
    from .encryption import box

    return box()


def _open(held: dict, key: str) -> str:
    sealed = held.get(key) or ""
    return _box().open_(sealed) if sealed else ""


def hostname() -> str:
    return str(read().get("hostname") or "")


def hostnames(held: dict | None = None) -> list[str]:
    """Every name this Rouh answers on: its born one, then the one its owner chose, if any (task 140,
    step 140-13). The born name is kept for good, so links and phones signed in on it never break."""
    held = read() if held is None else held
    names = [str(held.get("hostname") or "")] + [str(a) for a in held.get("aliases") or []]
    return [n for i, n in enumerate(names) if n and n not in names[:i]]


def origin(host: str, held: dict | None = None) -> str:
    """One of this Rouh's relay names as a whole address: https, and the port when it is not 443.

    ``ROUH_RELAY_SCHEME=http`` is for a test world only, whose stand-in names (``*.localhost``) are
    served plainly on the world's own port: the relay itself always answers on https."""
    if not host:
        return ""
    held = read() if held is None else held
    scheme = "http" if os.environ.get("ROUH_RELAY_SCHEME", "").strip().lower() == "http" else "https"
    port = int(held.get("https_port") or 443)
    return f"{scheme}://{host}" + ("" if port == 443 and scheme == "https" else f":{port}")


def preferred_address(held: dict | None = None) -> str:
    """The address to show and open: the chosen one once its certificate covers it, else the born one."""
    held = read() if held is None else held
    base = address(held)
    chosen = str(held.get("chosen") or "")
    if not base or not chosen or chosen not in _cert_names(held):
        return base
    return origin(chosen, held)


def share_address(held: dict | None = None) -> str:
    """Where every link this Rouh makes points: its current address, the name its owner chose.

    Petar, 7 December 2026: "we should not have two links and we should always use only the new one.
    For everything - sharing, co-working, live etc. The dignified cumulus can stay as access for
    backup and emergency but not for sharing and daily work." So a share, a connect link, a letter
    and a copy button all use the chosen name once it works (`preferred_address`), and the born name
    until one is chosen. A rename moves them all: the path of a link never changes, only its name,
    and the old chosen name stops answering at once (`retired_host`), so links sent on it are sent
    again. This replaced 19 November 2026's rule, when every shared link was on the born name.

    A link already sent on the born name still opens there (it is backup access, for good), and
    everything Rouh draws or copies says it on this address from now on."""
    return preferred_address(held)


def backup_address(held: dict | None = None) -> str:
    """The born address while a chosen name is the Rouh's address: "backup and emergency access, not
    for sharing" (Petar, 7 December 2026). "" when the born name is the address itself."""
    held = read() if held is None else held
    born = address(held)
    return born if born and share_address(held) != born else ""


def address(held: dict | None = None) -> str:
    """The born address, whole: https and the port when it is not 443; "" before the claim."""
    held = read() if held is None else held
    return origin(str(held.get("hostname") or ""), held)


def retired_host(host: str, held: dict | None = None) -> bool:
    """Whether ``host`` is a name on the relay's domain that is not this Rouh's any more: a chosen name
    it gave up. Petar, 7 December 2026: "their old links will immediately stop working with old name
    and work with new name." The relay drops the name's route once frpc starts again without it; this
    makes it stop at once, here, in the seconds before that (`gate.SignInRequired`), and never redirects."""
    host = str(host or "").split(":")[0].strip().lower().rstrip(".")
    if not host or not on_relay_domain(host):
        return False
    held = read() if held is None else held
    if not held.get("hostname"):
        return False
    return host not in hostnames(held)


def allow_host(host: str = "") -> None:
    """Let Django answer on the claimed name. ALLOWED_HOSTS is one list, which the socket's origin
    check holds too (`project/asgi.py`), so it is added to in place."""
    from django.conf import settings

    allowed = settings.ALLOWED_HOSTS
    for name in ([host] if host else hostnames()):
        name = name.lower()
        if name and isinstance(allowed, list) and name not in allowed:
            allowed.append(name)


# --- requests through the relay ------------------------------------------------------------------


def through(request) -> bool:
    """Whether this request came in through the relay: frpc's mark, or the claimed name."""
    held = read()
    mark = held.get("mark") or ""
    given = request.headers.get(MARK_HEADER, "")
    if given and mark and hmac.compare_digest(given.encode(), mark.encode()):
        return True
    names = hostnames(held)
    if not names:
        return False
    asked = (request.headers.get("host") or "").split(":")[0].strip().lower()
    return asked in names


def local_only(path: str) -> bool:
    if not (path == "/setup" or any(path.startswith(p) for p in LOCAL_ONLY)):
        return False
    # A hosted Rouh's customer is never on its machine: its first-run screens answer through the
    # relay, still on the setup code or the owner's sign-in (`rouh/hosted.py`, task 214).
    from . import hosted

    return not hosted.open_from_outside(path)


# --- who the Rouh is ----------------------------------------------------------------------------


def owner():
    from .web import firstrun

    return firstrun.the_owner()


def chose_connected(user=None) -> bool | None:
    """The owner's choice on the first run: True Connected, False On its own, None never asked."""
    from .web import firstrun

    user = user or owner()
    if user is None:
        return None
    held = firstrun.record(user)
    if "connected" not in held:
        return None
    return bool(held.get("connected"))


def linked_later(user=None, *, claim: bool = True) -> None:
    """A Rouh born before its first run asked, now linked to its owner's rouh.land account with the
    code rouh.land gave them (Birthday, `/api/birth/connect`): that is its owner choosing Connected,
    so the choice is kept and its address asked for, as the first run does (`firstrun._choose`).
    Its name stays the one it was born with; an On its own choice is left as it is."""
    from .web import firstrun

    if not enabled():
        return
    user = user or owner()
    if user is None:
        return
    choice = chose_connected(user)
    if choice is False:
        return
    if choice is None:
        # An owner who never had a first run is kept as one who finished it: a record with no
        # done_at is a first run part way through, which sends them back to its screens.
        never = not firstrun.record(user)
        firstrun._save(user, connected=True, chose_at=time.time(), chose_later=True,
                       **({"done_at": time.time()} if never else {}))
        log.info("relay: linked to rouh.land after birth, so Connected")
    if claim and not hostname():
        claim_soon(user)
    else:
        open_by_itself(user)


def in_account() -> bool:
    """Whether this Rouh's registration on rouh.land is in its owner's account there."""
    from . import birth

    user = owner()
    row = birth.current(str(user.org_id)) if user is not None else None
    return bool(row is not None and row.registry_id and birth._in_account(row))


def _identity(user):
    from . import birth

    me = birth.identity(str(user.org_id))
    if me is None:
        raise Refused("This Rouh is not born yet, so it has no name to ask an address for.")
    row = birth.current(str(user.org_id))
    return me, row


def _version() -> str:
    try:
        from .version import BUILD

        return str(BUILD)
    except Exception:  # noqa: BLE001 - only a label
        return ""


def _signed(seed: bytes, method: str, url: str, body: bytes) -> dict:
    from . import genepool

    return genepool._sign(seed, method, urlsplit(url).path, body)


def _said(got) -> str:
    try:
        said = (got.json() or {}).get("error") or ""
    except ValueError:
        said = ""
    return " ".join(str(said).split())[:300]


# --- 1. the claim --------------------------------------------------------------------------------


def claim(user=None, *, rotate: bool = False) -> dict:
    """Ask the relay for this Rouh's address and its credentials; kept here, the secrets sealed."""
    import httpx

    if not enabled():
        raise Refused("This installation has no relay (ROUH_RELAY=0).")
    user = user or owner()
    if user is None:
        from . import hosted

        # A hosted Rouh asks for its address before its owner is made: it is how they reach it.
        if not hosted.before_owner():
            raise Refused("This Rouh has no owner yet.")
        user = hosted.stand_in()
    if not getattr(user, "hosted_stand_in", False) and chose_connected(user) is False:
        raise Refused("This Rouh is on its own: it asks nobody for an address.")
    from . import version_report

    me, row = _identity(user)
    chosen_before = read().get("chosen_at")
    url = urljoin(service_url(), "claim")
    payload = {"v": 1, "public_key": me["public"], "name": me["name"], "tag": me["tag"],
               "birth": row.birth_statement, "changes": row.key_changes or [],
               "owner_email": (user.email or "").strip(), "rouh_version": _version() if version_report.on(str(user.org_id)) else ""}
    if rotate:
        payload["rotate"] = True
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Rouh relay",
               **_signed(me["seed"], "POST", url, body)}
    try:
        got = httpx.post(url, content=body, headers=headers, timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        _change(claim_error=f"{urlsplit(url).hostname} could not be reached ({type(exc).__name__}).",
                claim_tried_at=time.time())
        raise Refused(f"The relay at {urlsplit(url).hostname} could not be reached. It is asked again by itself.") from None
    if got.status_code >= 400:
        said = _said(got) or f"it answered {got.status_code}"
        _change(claim_error=said, claim_tried_at=time.time())
        raise Refused(f"The relay said no: {said}")
    try:
        answer = got.json()
    except ValueError:
        answer = {}
    state = answer.get("state")
    if state == "pending":
        said = " ".join(str(answer.get("said") or "The relay has not given the address yet.").split())[:300]
        _change(pending={"said": said, "retry_after": int(answer.get("retry_after") or 60), "at": time.time()},
                claim_error=None, claim_tried_at=time.time())
        return {"state": "pending", "said": said}
    relay = answer.get("relay") or {}
    host = str(answer.get("hostname") or "").strip().lower().rstrip(".")
    user_name = str(relay.get("user") or relay.get("label") or "")
    # The pass frps's Login and NewProxy checks hold this Rouh to (metadatas.token).
    token = str(relay.get("token") or relay.get("pass") or relay.get("secret") or "")
    needed = (host, relay.get("server_addr"), relay.get("server_port"), user_name, token)
    if state != "granted" or not all(needed):
        _change(claim_error="the relay's answer was not one this Rouh understands", claim_tried_at=time.time())
        raise Refused("The relay's answer was not one this Rouh understands, so nothing was kept.")
    _keep_land_changes(answer)
    chosen = str(answer.get("chosen") or "").strip().lower().rstrip(".")
    aliases = [str(a).strip().lower().rstrip(".") for a in answer.get("aliases") or [] if str(a).strip()]
    with _LOCK:
        names = {"chosen": chosen or None, "aliases": [a for a in aliases if a != host] or None}
        if read().get("chosen_at") != chosen_before:
            # A name was chosen here while this claim was on its way: its answer may be from before that.
            names = {}
        held = _change(
            hostname=host, https_port=int(answer.get("https_port") or 443), **names,
            server_addr=str(relay["server_addr"]), server_port=int(relay["server_port"]), user=user_name,
            server_name=str(relay.get("server_name") or "") or None, ca=str(relay.get("ca") or "") or None,
            auth_token=_box().seal(str(relay.get("auth_token") or "")), secret=_box().seal(token),
            limit_bytes=int(answer.get("limit_bytes") or 0) or None, usage_url=str(answer.get("usage_url") or "") or None,
            public_key=me["public"], claimed_at=time.time(), pending=None, claim_error=None,
            mark=read().get("mark") or secrets.token_urlsafe(24))
    allow_host()
    log.info("relay: %s claimed %s", me["name"], host)
    try:
        open_by_itself(user)
    except Exception:  # noqa: BLE001 - opened again at the next start
        log.exception("relay: the address could not be opened after the claim")
    return {"state": "granted", "address": address(held)}


def on_old_domain(held: dict | None = None) -> bool:
    """Whether this Rouh's born address is on a domain other than the relay's: rouh.page, from before
    11 December 2026."""
    held = read() if held is None else held
    host = str(held.get("hostname") or "")
    return bool(host) and not host.endswith("." + domain())


def move_over(user=None) -> bool:
    """Move this Rouh's address onto the relay's domain (rouh.page to rouh.is, 11 December 2026): ask
    rouh.land again, which answers with the same label and chosen name on the new domain. True when it
    moved; then frpc is to start again with the new names, and a certificate for them is got, as for a
    newborn address. Nothing changes while rouh.land still answers with the old domain, or while a change
    of name is on its way. The Rouhs it is linked with are looked for on the new domain too
    (`_repoint_peers`), as every Rouh moves the same way, and the owner is told the new address once."""
    held = read()
    if not on_old_domain(held) or (held.get("rename") or {}).get("state") == "working":
        return False
    was, was_host = hostnames(held), str(held.get("hostname") or "")
    _change(move_tried_at=time.time())
    try:
        claim(user)
    except Refused as exc:
        log.info("relay: could not move off %s yet: %s", was_host, exc)
        return False
    now = read()
    if now.get("hostname") == was_host or on_old_domain(now):
        return False
    _change(moved_from=was, moved_at=time.time())
    log.warning("relay: the address moved from %s to %s", ", ".join(was), ", ".join(hostnames(now)))
    try:
        _repoint_peers()
    except Exception:  # noqa: BLE001 - a peer's address is found again when it next says hello
        log.exception("relay: the linked Rouhs' addresses could not be moved over")
    # The address to use first, then what to do about old links, then the born name, which some pages show.
    born, chosen = str(now.get("hostname") or ""), str(now.get("chosen") or "")
    old_domain = was_host.split(".", 1)[1] if "." in was_host else "old"
    backup = f" {born} is its backup address." if chosen and chosen != born else ""
    _tell_owner("Your Rouh has a new address",
                f"{chosen or born} is the one to use from now on. Links on its old {old_domain} address no longer "
                f"work: send a new one to anyone who still needs it.{backup}",
                key=f"relay-moved:{now.get('hostname')}", phone=True)
    return True


def _repoint_peers() -> int:
    """The Rouhs this one is linked with, found at their addresses on the relay's domain: every Rouh
    on the relay moves off the old domains the same way, so an address there is where it is now."""
    from rouh.models import LinkPeer, LinkSpace

    new = domain()
    old = [d for d in domains() if d != new]
    moved = 0
    for model, field in ((LinkPeer, "address"), (LinkSpace, "holder_address")):
        for row in model.objects.exclude(**{field: ""}).only("pk", field):
            url = getattr(row, field)
            p = urlsplit(url)
            host = (p.hostname or "").lower()
            d = next((d for d in old if host.endswith("." + d)), "")
            if not d:
                continue
            netloc = host[: -len(d)] + new + (f":{p.port}" if p.port else "")
            model.objects.filter(pk=row.pk).update(**{field: url.replace(p.netloc, netloc, 1)})
            moved += 1
    if moved:
        log.info("relay: %s linked Rouh addresses moved onto %s", moved, new)
    return moved


# --- 1b. a name of the owner's own (task 140, step 140-13) -----------------------------------------

#: The shape rouh.land takes; rouh.land is the judge of everything else (taken, kept, brand names).
NAME_SHAPE = "Use 3 to 30 letters, digits or dashes."


def plain_name(text: str) -> str:
    """What the owner typed, as an address's first part: "Petar P" -> petar-p; a whole address
    typed (petar.rouh.is, or on a domain the relay served before) is cut to its first part."""
    text = str(text or "").strip().lower()
    for d in domains():
        if text.endswith("." + d):
            text = text[: -len(d) - 1]
            break
    text = text.replace("_", "-").replace(" ", "-")
    return "".join(c for c in text if c.isalnum() or c == "-")[:40]


def _shape_problem(name: str) -> str:
    import re

    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{1,28}[a-z0-9])", name or "") or "--" in name or name.isdigit():
        return NAME_SHAPE
    return ""


def name_free(text: str) -> dict:
    """Whether a name is free on the relay's domain, as rouh.land says; this Rouh's own chosen
    name is "yours". Only a Connected Rouh asks (the API checks before calling).

    Asked signed, so rouh.land knows whose account asks: a name another of the owner's own Rouhs
    has comes with ``held_by`` ({name, tag, seen, address, move}), and `move` is the page there that
    moves it here. From then on rouh.land is asked often for a while (`Supervisor.move_soon`), so
    the name is set up here soon after it is moved."""
    import httpx

    name = plain_name(text)
    held = read()
    out = {"name": name, "address": f"{name}.{domain()}" if name else ""}
    bad = _shape_problem(name)
    if bad:
        return {**out, "available": False, "why": bad}
    if f"{name}.{domain()}" in (held.get("chosen") or "", held.get("hostname") or ""):
        return {**out, "available": True, "yours": True, "why": ""}
    try:
        answer = _signed_post("name/look", {"name": name})
    except Unreached:
        raise
    except NotThere:
        answer = None
    if answer is not None:
        if answer.get("yours"):
            # Moved here on rouh.land a moment ago: set up now, not at the next look.
            SUPERVISOR.move_soon(name)
            if resync_name():
                SUPERVISOR.restart_wanted = SUPERVISOR.cert_now = True
            return {**out, "available": True, "yours": True, "why": ""}
        who = _held_by(answer.get("held_by"))
        if who:
            SUPERVISOR.move_soon(name)
        return {**out, "available": bool(answer.get("available")), "why": str(answer.get("why") or ""),
                **({"held_by": who} if who else {})}
    url = urljoin(service_url(), "name")
    try:
        got = httpx.get(url, params={"name": name}, timeout=TIMEOUT,
                        headers={"Accept": "application/json", "User-Agent": "Rouh relay"})
    except httpx.HTTPError as exc:
        raise Refused(f"{urlsplit(url).hostname} could not be reached ({type(exc).__name__}). Try again in a moment.") from None
    if got.status_code >= 400:
        raise Refused(_said(got) or f"{urlsplit(url).hostname} answered {got.status_code}.")
    try:
        answer = got.json() or {}
    except ValueError:
        answer = {}
    return {**out, "available": bool(answer.get("available")), "why": str(answer.get("why") or "")}


def names_elsewhere() -> list[dict]:
    """The names the owner's other Rouhs have, for the address step of setup, where one may be moved here:
    [{name, host, rouh, tag, seen, address, move}], `move` the page of rouh.land that does it. [] when there
    is none, when this Rouh has a name of its own already, and when rouh.land can't say: it is an extra,
    never a reason to hold the setup up."""
    if read().get("chosen"):
        return []
    try:
        got = _signed_post("names", {}).get("names")
    except Refused:
        return []
    out = []
    for n in got if isinstance(got, list) else []:
        name = plain_name(str(n.get("name") or "")) if isinstance(n, dict) else ""
        who = _held_by({**n, "name": n.get("rouh")}) if name else {}
        if who and who["move"]:
            out.append({**who, "rouh": who["name"], "name": name, "host": f"{name}.{domain()}"})
    return out[:20]


def _held_by(got) -> dict:
    """Which of the owner's own Rouhs has a name, as rouh.land says it; {} for anything else. The link
    is kept only when it goes to rouh.land itself."""
    if not isinstance(got, dict) or not got.get("name"):
        return {}
    move, land = urlsplit(str(got.get("move") or "")), urlsplit(service_url())
    return {"name": str(got["name"])[:80], "tag": str(got.get("tag") or "")[:8], "seen": int(got.get("seen") or 0),
            "address": str(got.get("address") or "")[:120],
            "move": move.geturl() if (move.scheme, move.netloc) == (land.scheme, land.netloc) else ""}


def _signed_post(rest: str, payload: dict, user=None, timeout: float = TIMEOUT):
    """A request to the relay's service signed with this Rouh's daily key, as the claim is."""
    import httpx

    user = user or owner()
    if user is None:
        raise Refused("This Rouh has no owner yet.")
    if chose_connected(user) is not True:
        raise Refused("This Rouh is on its own: it asks nobody for anything.")
    me, _row = _identity(user)
    url = urljoin(service_url(), rest)
    body = json.dumps({"v": 1, "public_key": me["public"], **payload}, separators=(",", ":"),
                      sort_keys=True).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Rouh relay",
               **_signed(me["seed"], "POST", url, body)}
    try:
        got = httpx.post(url, content=body, headers=headers, timeout=timeout)
    except httpx.HTTPError as exc:
        raise Unreached(f"{urlsplit(url).hostname} could not be reached ({type(exc).__name__}). Try again in a moment.") from None
    try:
        answer = got.json() or {}
    except ValueError:
        answer = {}
    if isinstance(answer, dict):
        _keep_land_changes(answer, refused=got.status_code >= 400 and _too_many(_said(got)))
    if got.status_code >= 400:
        raise (NotThere if got.status_code in (404, 405) else Refused)(
            _said(got) or f"{urlsplit(url).hostname} answered {got.status_code}.")
    return answer if isinstance(answer, dict) else {}


#: Choosing a name is one claim at a time: a second press while one is on its way is not a second
#: claim fighting the first (Petar, 12 November 2026: "nothing happens ... we should remove the old
#: url on submit and make a loading circle").
_NAME_LOCK = threading.Lock()
#: How long a newly chosen name may take to answer before the screen says so and offers Try again.
#: The supervisor goes on trying after it, more slowly.
NAME_PATIENCE = 180.0
#: ... and after this long the screen says what it is still waiting for.
NAME_SLOW = 60.0
#: How soon the certificate of a newly chosen name is asked for again after a try that failed:
#: 10 s, 20 s, 40 s, then every minute while the name is fresh (`NAME_FRESH`), never 15 minutes.
NAME_RETRY = (10.0, 20.0, 40.0, 60.0)
NAME_FRESH = 15 * 60.0
#: Looks through the relay's port 80 (5 s apart) before Let's Encrypt is asked anyway.
PROBE_MISSES = 12


class Busy(Refused):
    """A name is already being chosen: the press is not a second claim."""


def choose_name(text: str, user=None) -> dict:
    """Take a name of the owner's own (petar.rouh.is) beside the born one, or give it back with
    "". rouh.land checks and keeps it; this Rouh then answers on both, gets one certificate for
    both, and opens the chosen one from then on. The born name keeps working for good.

    The name it already has is not asked of rouh.land again: that is Try again, which starts the
    setting up over at once (`retry_name`). `name_progress` says how far it has got."""
    name = plain_name(text)
    if name:
        bad = _shape_problem(name)
        if bad:
            raise Refused(bad)
    if not _NAME_LOCK.acquire(blocking=False):
        raise Busy("Your address is already being set up.")
    try:
        held = read()
        if name and str(held.get("chosen") or "") == f"{name}.{domain()}":
            return retry_name()
        had = str(held.get("chosen") or "")
        try:
            answer = _signed_post("name", {"name": name}, user, timeout=NAME_TIMEOUT)
        except Unreached:
            # rouh.land may have taken it all the same, after this Rouh stopped waiting (21 December
            # 2026: a name taken there and never here, so it never came up, and counted). What rouh.land
            # holds is read back with a claim, whose answer names the chosen name, and kept.
            answer = _what_land_holds(user)
            if answer is None:
                raise Refused("rouh.land did not answer in time, and Rouh could not ask it again. "
                              "Rouh checks by itself in a few minutes which name rouh.land holds; "
                              "you can try again then.") from None
            if str(answer.get("chosen") or "").split(".")[0] != name:
                raise Refused("rouh.land did not answer in time, and it has not taken the name. "
                              "Nothing changed: try again.") from None
            log.warning("relay: rouh.land took %s although its answer did not arrive in time", name or "the born name")
        chosen = str(answer.get("chosen") or "").strip().lower().rstrip(".")
        aliases = [str(a).strip().lower().rstrip(".") for a in answer.get("aliases") or [] if str(a).strip()]
        host = read().get("hostname") or str(answer.get("hostname") or "").strip().lower()
        now = time.time()
        _change(chosen=chosen or None, aliases=[a for a in aliases if a != host] or None, chosen_at=now,
                chosen_claimed_at=now if chosen else None, chosen_ok_at=None, name_said=None)
        if not chosen and had:
            # Back to the born name only: that works at once, so it is a change made now.
            _count_change(now, "")
        allow_host()
        SUPERVISOR.restart_wanted = True
        SUPERVISOR.cert_now = True
        log.info("relay: the owner's own address is now %s", chosen or "none (the born one only)")
        with contextlib.suppress(Exception):
            open_by_itself(user)
        return {"chosen": chosen, "addresses": hostnames()}
    finally:
        _NAME_LOCK.release()


def retry_name() -> dict:
    """Try again: the chosen name's setting up starts over now (frpc again, its certificate asked
    for at once), and the screen's three minutes start again."""
    held = read()
    if not held.get("chosen"):
        # The screen waits on a name this Rouh does not hold (23 December 2026): rouh.land knows it.
        if _what_land_holds() is None:
            raise Refused("rouh.land could not be asked which name is yours just now. Try again in a moment.")
        held = read()
        if not held.get("chosen"):
            raise Refused("rouh.land has no name for this Rouh yet, so there is nothing to set up. Choose it again.")
        _change(chosen_claimed_at=time.time())
    _change(chosen_at=time.time(), chosen_ok_at=None, name_said=None)
    SUPERVISOR.restart_wanted = True
    SUPERVISOR.cert_now = True
    log.info("relay: setting up %s again, as asked", held["chosen"])
    with contextlib.suppress(Exception):
        open_by_itself()
    return {"chosen": str(held["chosen"]), "addresses": hostnames()}


def name_progress(held: dict | None = None, now: float | None = None) -> dict:
    """How far the owner's own name has got, for the screen that waits on it (Rouh for Mac's
    address page): ``none``, ``working`` (with one plain line), ``ready`` (its certificate covers it
    and it answered from outside as this Rouh) or ``failed`` (not ready after `NAME_PATIENCE`;
    the supervisor still goes on trying). ``detail`` is the technical part, for Show details only."""
    held = read() if held is None else held
    now = time.time() if now is None else now
    chosen = str(held.get("chosen") or "")
    if not chosen:
        return {"state": "none", "name": "", "said": "", "detail": ""}
    since = float(held.get("chosen_at") or 0)
    url = origin(chosen, held)
    out = {"name": chosen, "address": url, "since": since, "until": since + NAME_PATIENCE,
           "detail": _name_detail(held)}
    if chosen in _cert_names(held) and float(held.get("chosen_ok_at") or 0) >= since:
        return {**out, "state": "ready", "said": f"{chosen} is ready.", "detail": ""}
    if held.get("on") is False:  # turned off by its owner; missing only means nobody chose yet
        return {**out, "state": "failed",
                "said": f"{chosen} is yours, but this Rouh's address is turned off, so it can't open yet. "
                        "Turn it on in Rouh, under Your Rouh."}
    if now - since > NAME_PATIENCE:
        return {**out, "state": "failed",
                "said": f"{chosen} is yours, but it isn't working yet: {_name_waits_on(held)}. "
                        "Rouh keeps trying; press Try Again to start over."}
    if now - since > NAME_SLOW:
        return {**out, "state": "working",
                "said": f"This is taking longer than usual: {_name_waits_on(held)}. Rouh keeps trying."}
    return {**out, "state": "working", "said": "Setting up your address… this can take a minute."}


def _name_waits_on(held: dict) -> str:
    """The one thing a chosen name is still waiting for, in plain words."""
    if held.get("chosen") in _cert_names(held):
        return "it doesn't open from the internet yet"
    if not SUPERVISOR.carried_up:
        return f"this Rouh has no connection to {domain()} right now"
    if float(held.get("name_routed_at") or 0) >= float(held.get("chosen_at") or 0):
        return "its security certificate hasn't come yet"
    return f"{domain()} doesn't send it to this Rouh yet"


def _name_detail(held: dict) -> str:
    """The technical account of a chosen name's setting up: what the supervisor is doing and the
    last thing that went wrong."""
    parts = []
    if held.get("name_said"):
        parts.append(str(held["name_said"]))
    snap = SUPERVISOR.snapshot()
    if held.get("on") and snap.get("said"):
        parts.append(f"Relay: {snap['state']}, {snap['said']}")
    elif not held.get("on"):
        parts.append("The address is turned off on this Rouh.")
    if held.get("cert_error"):
        parts.append(f"Last certificate try: {held['cert_error']}")
    return " ".join(" ".join(parts).split())[:600]


def address_letter(user=None, welcome: dict | None = None) -> dict:
    """Email it to me: rouh.land emails the owner's account this Rouh's addresses. With `welcome`
    ({nickname, birthday}), the born screen's letter instead (Petar, 8 December 2026): the name,
    nickname, ID, birthday and access URL. A rouh.land from before it sends the plain address letter."""
    answer = _signed_post("address-letter", {"welcome": welcome} if welcome is not None else {}, user)
    return {"sent_to": str(answer.get("sent_to") or "")}


# --- 1c. Change, on Your Rouh's URL card (19 November 2026) ---------------------------------------
#
# Petar: "make sure people can change their rouh.page link through their rouh settings ... there
# should be a "Change/update" link next to my current link." The address shown is the chosen one
# once it works, else the born one; Change takes a new chosen name the way `choose_name` does
# (rouh.land checks it, keeps it for this Rouh only, and lets the old chosen name rest for
# `NAME_HELD_DAYS` days before anyone else may take it), then watches the relay route, the
# certificate and the check from outside. When the new name is not working after `NAME_PATIENCE`,
# the old name is taken back, so the person is never left without the address they had. The born
# name is rouh.land's for good and keeps answering throughout: it is the floor under all of this.

#: How many changes of the name a Rouh may make in any `CHANGES_DAYS` days, a rolling window (Petar,
#: 19 November 2026: at most 2 name changes, "so it is not 24h it is 15 days"). Going back to the born
#: name is a change too. Only a change that worked counts: a name counts once it answers from outside,
#: never when it is asked for (Petar, 21 December 2026, `_count_change`). rouh.land keeps the count that
#: refuses; when it sends it, it is the one shown (`_keep_land_changes`).
CHANGES_ALLOWED = 2
CHANGES_DAYS = 15
CHANGES_WINDOW = CHANGES_DAYS * 24 * 3600.0
#: How long a chosen name that was given up is kept for this Rouh before anyone else may take it.
#: rouh.land's rule (rouh-land/rouh-land, `birth/relay.py`, `QUARANTINE_DAYS`); this is what Rouh says.
#: 30 days, 15 from 19 November 2026, 30 again from 7 December 2026, when every link moved onto the
#: chosen name, so a renamed Rouh's old links never land on a stranger's Rouh for a month.
NAME_HELD_DAYS = 30
#: How often the change is looked at while it is on its way.
RENAME_LOOK = 3.0
#: How long the result of a change stays on the card unless the person closes it.
RENAME_SHOWN = 15 * 60.0


def current_host(held: dict | None = None) -> str:
    """The name the card shows: the chosen one once its certificate covers it, else the born one."""
    held = read() if held is None else held
    return urlsplit(preferred_address(held)).hostname or ""


def changes_made(held: dict | None = None, now: float | None = None) -> list[float]:
    """When each change of the name in the last `CHANGES_WINDOW` was made, oldest first."""
    held = read() if held is None else held
    now = time.time() if now is None else now
    out = []
    # rouh.land's count, when it sent one, is the one that refuses; else this Rouh's own.
    kept = held.get("land_changes") if held.get("land_changes") is not None else held.get("name_changes")
    for at in kept or []:
        try:
            at = float(at)
        except (TypeError, ValueError):
            continue
        if now - CHANGES_WINDOW < at <= now + 60:
            out.append(at)
    return sorted(out)


#: How long a refusal for too many changes, from a rouh.land that sends no count, holds the card at none left.
LAND_REFUSED_FOR = 3600.0


def changes_left(held: dict | None = None, now: float | None = None) -> dict:
    """{left, limit, days, next_at, back_at}: how many changes may still be made now; when the next
    one is allowed once none are left (0 while one is); and when the oldest change counted stops
    counting, which gives one back (0 when none is counted)."""
    held = read() if held is None else held
    now = time.time() if now is None else now
    made = changes_made(held, now)
    left = max(0, CHANGES_ALLOWED - len(made))
    next_at = 0.0 if left else made[len(made) - CHANGES_ALLOWED] + CHANGES_WINDOW
    refused_at = float(held.get("land_refused_at") or 0)
    if left and held.get("land_changes") is None and now - refused_at < LAND_REFUSED_FOR:
        # rouh.land said no change is left and sent no count: the card says the same, never "Both are left".
        left, next_at = 0, refused_at + LAND_REFUSED_FOR
    return {"left": left, "limit": CHANGES_ALLOWED, "days": CHANGES_DAYS, "next_at": next_at,
            "back_at": made[0] + CHANGES_WINDOW if made else 0.0, "held_days": NAME_HELD_DAYS}


def _when(at: float, zone=None) -> str:
    """A date and time as the person reads it on their own clock: "today at 14:05", "tomorrow at
    09:30", "on Friday 4 December at 19:32"."""
    from datetime import datetime

    if zone is None:
        with contextlib.suppress(Exception):
            from . import clock

            zone = clock.zone()
    then = datetime.fromtimestamp(at, zone)
    today = datetime.now(zone).date()
    day = ("today" if then.date() == today else "tomorrow" if (then.date() - today).days == 1
           else "on " + then.strftime("%A %-d %B"))
    return f"{day} at {then.strftime('%H:%M')}"


def _count_change(at: float, name: str) -> None:
    """Write a change down as made, once it works: the chosen name answering from outside, or the
    born name alone again (Petar, 21 December 2026: an attempt that never worked counted). rouh.land
    is told the same, so its count is of names that went live too (`_tell_land_live`)."""
    with _LOCK:
        held = read()
        kept = [a for a in changes_made(held) if a != at] + [at]
        _change(name_changes=kept[-(CHANGES_ALLOWED * 4):], land_refused_at=None)
    _tell_land_live(name)


def _tell_land_live(name: str) -> None:
    """Tell rouh.land that ``name`` ("" for the born one alone) works now, so it counts that change
    and only changes that went live. A rouh.land from before it answers 404, and is let be."""
    def tell():
        try:
            _signed_post("name/live", {"name": name})
        except Exception as exc:  # noqa: BLE001 - only rouh.land's count is behind until it can be told
            log.info("relay: rouh.land was not told %s works: %s", name or "the born name", exc)

    threading.Thread(target=tell, name="relay-name-live", daemon=True).start()


def _too_many(said: str) -> bool:
    """Whether rouh.land refused a name because this Rouh changed it too often."""
    return "changed its name" in said and "days" in said


def removed_words(held: dict | None = None) -> str:
    """rouh.land's sentence when this Rouh's owner removed it from their account there, else "" (its
    address is off at the relay until they bring it back)."""
    said = str((read() if held is None else held).get("claim_error") or "")
    return said if "was removed from its rouh.land account" in said else ""


def _keep_land_changes(answer: dict, refused: bool = False) -> None:
    """rouh.land's own count of this Rouh's name changes, from any answer that carries it
    (``changes``: {"made": [unix times]}), is the one the card shows: rouh.land is what refuses.
    A refusal for too many changes from a rouh.land that sends no count is kept as such, for an hour."""
    got = answer.get("changes")
    if isinstance(got, dict) and isinstance(got.get("made"), list):
        made = []
        for at in got["made"]:
            with contextlib.suppress(TypeError, ValueError):
                made.append(float(at))
        _change(land_changes=sorted(made), land_changes_at=time.time(), land_refused_at=None)
    elif refused:
        _change(land_refused_at=time.time())


def _what_land_holds(user=None) -> dict | None:
    """What rouh.land holds for this Rouh now ({chosen, aliases, ...}, as a claim answers), kept
    here; None when it could not be asked."""
    try:
        claim(user)
    except Refused as exc:
        log.info("relay: could not ask rouh.land which name it holds: %s", exc)
        return None
    held = read()
    return {"chosen": held.get("chosen") or "", "aliases": held.get("aliases") or [], "hostname": held.get("hostname")}


#: How often a Rouh asks rouh.land which name it holds, so a name taken there and not here is found:
#: every half hour, and every five minutes while the chosen name is not working.
RESYNC_EVERY = 30 * 60.0
RESYNC_FAILING = 5 * 60.0
#: ... and this often, for this long, after its owner was shown that another of their Rouhs has the
#: name they want: they are likely moving it here on rouh.land now (21 December 2026).
RESYNC_MOVING = 20.0
MOVING_FOR = 15 * 60.0


def resync_name(user=None) -> bool:
    """Ask rouh.land which chosen name it holds for this Rouh; when it is not the one held here, take
    it and set it up from now. True when it changed."""
    held = read()
    if (held.get("rename") or {}).get("state") == "working" or _NAME_LOCK.locked():
        return False
    was = str(held.get("chosen") or "")
    got = _what_land_holds(user)
    if got is None:
        return False
    now_chosen = str(got.get("chosen") or "")
    if now_chosen == was:
        return False
    now = time.time()
    before = current_host(held)
    _change(chosen_at=now, chosen_claimed_at=now if now_chosen else None, chosen_ok_at=None, name_said=None)
    if now_chosen and SUPERVISOR.moving_name(now) == now_chosen.split(".")[0] and held.get("on"):
        # The owner moved it here from another of their Rouhs: followed on the card like a change made there.
        _change(rename={"from": before, "to": now_chosen, "back_to": was, "at": now, "state": "working", "said": ""})
        _watch_rename_soon()
    allow_host()
    log.warning("relay: rouh.land holds %s as this Rouh's name, not %s: set up now",
                now_chosen or "none", was or "none")
    return True


def change_name(text: str, user=None, zone=None) -> dict:
    """Change the address to ``text`` (the part before the relay's domain). The born name typed
    back gives up the chosen one. Answers at once; `rename_status` says how it goes.

    At most `CHANGES_ALLOWED` changes in any `CHANGES_WINDOW`: one more is refused before anything
    is touched, saying when the next is allowed on the person's clock (``zone``)."""
    name = plain_name(text)
    bad = _shape_problem(name) if name else NAME_SHAPE
    if bad:
        raise Refused(bad)
    with _LOCK:  # one change at a time: a second press is not a second claim
        held = read()
        room = changes_left(held)
        if not room["left"]:
            raise Refused(f"You have changed your address {CHANGES_ALLOWED} times in the last {CHANGES_DAYS} days, "
                          f"which is the most there may be. You can change it again "
                          f"{_when(room['next_at'], zone)}.")
        host = str(held.get("hostname") or "")
        if not host:
            raise Refused("This Rouh has no address yet.")
        if not held.get("on"):
            raise Refused("Turn the URL on first: a new address is set up through it.")
        if (held.get("rename") or {}).get("state") == "working":
            raise Busy("Your address is already being changed.")
        old_chosen = str(held.get("chosen") or "")
        new_host = f"{name}.{domain()}"
        to_born = new_host == host
        if (to_born and not old_chosen) or (not to_born and new_host == old_chosen):
            raise Refused("That is already your address.")
        at = time.time()
        _change(rename={"from": current_host(held) or host, "to": new_host, "back_to": old_chosen,
                        "at": at, "state": "working", "said": ""})
    try:
        choose_name("" if to_born else name, user)
    except Refused as exc:
        _change(rename=None)
        raise Refused(str(exc)) from None
    # Counted only once it works (`_count_change`, from `check_chosen_from_outside`), never at the claim.
    if to_born:
        _rename_end("done", f"{host} is your address again.")
    else:
        _watch_rename_soon()
    return rename_status()


def _rename_end(state: str, said: str) -> None:
    with _LOCK:
        r = dict(read().get("rename") or {})
        if r:
            _change(rename={**r, "state": state, "said": said, "ended_at": time.time()})


def rename_seen() -> None:
    """Close the result of a change on the card; one still on its way is left alone."""
    with _LOCK:
        if (read().get("rename") or {}).get("state") != "working":
            _change(rename=None)


def _roll_back(r: dict, why: str) -> None:
    """The new name did not come up: take the old chosen name back (or none, for the born one).
    rouh.land lets a Rouh take back a name it gave up, at once. If even that is refused, the
    chosen name is given up, which leaves the born name, which always answers."""
    back = str(r.get("back_to") or "")
    label = back[: -len(domain()) - 1] if back.endswith("." + domain()) else ""
    born = str(read().get("hostname") or "")
    log.warning("relay: %s did not come up (%s); going back to %s", r.get("to"), why, back or born)
    try:
        choose_name(label)
        _rename_end("rolled_back", f"{r.get('to')} did not start working, so {back or born} is your address "
                                   f"again." + (f" What Rouh saw: {why}" if why else ""))
        return
    except Refused as exc:
        first = str(exc)
    try:
        choose_name("")
        _rename_end("rolled_back", f"{r.get('to')} did not start working, and rouh.land would not give "
                                   f"{back} back ({first}), so {born} is your address again."
                                   + (f" What Rouh saw: {why}" if why else ""))
    except Refused as exc:
        _rename_end("failed", f"{r.get('to')} did not start working and could not be undone ({exc}). "
                              f"{born} still works." + (f" What Rouh saw: {why}" if why else ""))


def _watch_rename() -> None:
    """Follows a change until the new name answers from outside, or puts the old one back."""
    while True:
        try:
            held = read()
            r = held.get("rename") or {}
            if r.get("state") != "working":
                return
            to = str(r.get("to") or "")
            if str(held.get("chosen") or "") != to:
                # Chosen again somewhere else (Rouh for Mac's address page): that one is followed there.
                _rename_end("done", f"Your address was changed again, to {held.get('chosen') or held.get('hostname')}.")
                return
            progress = name_progress(held)
            if progress["state"] == "ready":
                _rename_end("done", f"{to} is your address now.")
                return
            if progress["state"] == "failed" or not held.get("on"):
                why = _name_detail(held) if held.get("on") else "The URL was turned off while it was being set up."
                _roll_back(r, why)
                return
        except Exception:  # noqa: BLE001 - looked at again; the supervisor goes on either way
            log.exception("relay: following the address change tripped")
        time.sleep(RENAME_LOOK)


_RENAME_THREAD: threading.Thread | None = None


def _watch_rename_soon() -> None:
    global _RENAME_THREAD
    with _LOCK:
        if _RENAME_THREAD is not None and _RENAME_THREAD.is_alive():
            return
        _RENAME_THREAD = threading.Thread(target=_watch_rename, name="relay-rename", daemon=True)
        _RENAME_THREAD.start()


def rename_status(held: dict | None = None, now: float | None = None) -> dict | None:
    """The change on its way, or its result for a while after: what the card draws under the
    address. Its steps: rouh.land, the relay's route, the certificate, the check from outside."""
    held = read() if held is None else held
    now = time.time() if now is None else now
    r = held.get("rename") or {}
    if not r:
        return None
    state = str(r.get("state") or "")
    if state != "working" and now - float(r.get("ended_at") or 0) > RENAME_SHOWN:
        return None
    to = str(r.get("to") or "")
    since = float(r.get("at") or 0)
    certified = to in _cert_names(held)
    routed = certified or float(held.get("name_routed_at") or 0) >= since
    checked = certified and float(held.get("chosen_ok_at") or 0) >= since and held.get("chosen") == to
    steps = [("land", "The new name is yours on rouh.land", True),
             ("route", "The relay routes it here", routed),
             ("cert", "Its own certificate, from Let's Encrypt", certified),
             ("check", "It answers from outside", checked or state == "done")]
    out, current = [], True
    for key, words, done in steps:
        step = "done" if done or state == "done" else ("working" if current and state == "working" else "waiting")
        if step != "done":
            current = False
        out.append({"key": key, "words": words, "state": step})
    if state in ("rolled_back", "failed"):
        for s in out:
            if s["state"] != "done":
                s["state"] = "failed"
                break
    return {"state": state, "from": str(r.get("from") or ""), "to": to, "back_to": str(r.get("back_to") or ""),
            "since": since, "until": since + NAME_PATIENCE, "said": str(r.get("said") or ""), "steps": out,
            "detail": _name_detail(held) if state == "working" else ""}


def open_by_itself(user=None) -> bool:
    """A Connected Rouh's address is on from birth, unless its owner turned it off: on, and frpc
    started (the supervisor claims again by itself if the claim at birth did not get through).
    "on" missing means nobody ever chose; Turn off writes False, which is kept."""
    if not enabled():
        return False
    held = read()
    if "on" not in held:
        from . import hosted

        # A hosted Rouh is Connected from its first start, before it has an owner to choose.
        if chose_connected(user) is not True and not hosted.may_open_before_owner():
            return False
        held = _change(on=True, on_at=time.time(), on_by="birth",
                       mark=held.get("mark") or secrets.token_urlsafe(24))
        log.info("relay: the address is on from birth")
    if held.get("on"):
        _wake()
    return bool(held.get("on"))


#: Rouh's own event loop, kept by `start`, so a thread (the claim at birth) can start the supervisor.
_LOOP: asyncio.AbstractEventLoop | None = None


def _wake() -> None:
    loop = _LOOP
    if loop is None or loop.is_closed():
        return
    try:
        if asyncio.get_running_loop() is loop:
            SUPERVISOR.start()
            return
    except RuntimeError:
        pass
    loop.call_soon_threadsafe(SUPERVISOR.start)


def claim_soon(user) -> None:
    """The claim at birth, in a thread of its own, so the first run's screens never wait for it;
    then the address is opened, granted or not (the supervisor asks again until it is)."""
    def go():
        try:
            claim(user)
        except Refused as exc:
            log.info("relay: no address at birth yet: %s", exc)
        except Exception:  # noqa: BLE001 - asked again by the supervisor or the Settings page
            log.exception("relay: the claim at birth failed")
        try:
            open_by_itself(user)
        except Exception:  # noqa: BLE001 - tried again at the next start
            log.exception("relay: the address could not be opened at birth")
        finally:
            from django.db import connection

            connection.close()

    global _CLAIMING
    _CLAIMING = threading.Thread(target=go, name="relay-claim", daemon=True)
    _CLAIMING.start()


_CLAIMING: threading.Thread | None = None


def claim_waited(most: float) -> None:
    """Wait up to ``most`` seconds for the claim at birth, if one is on its way."""
    thread = _CLAIMING
    if thread is not None and thread.is_alive():
        thread.join(most)


def usage() -> dict | None:
    """This month's traffic as the relay counts it, or None when it says nothing."""
    import httpx

    held = read()
    url = held.get("usage_url") or ""
    user = owner()
    if not url or user is None:
        return None
    try:
        me, _ = _identity(user)
    except Refused:
        return None
    headers = {"Accept": "application/json", "User-Agent": "Rouh relay", "X-Rouh-Key": me["public"],
               **_signed(me["seed"], "GET", url, b"")}
    try:
        got = httpx.get(url, headers=headers, timeout=TIMEOUT)
        answer = got.json() if got.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        answer = None
    if not isinstance(answer, dict) or "bytes" not in answer:
        return None
    out = {"month": str(answer.get("month") or ""), "bytes": int(answer.get("bytes") or 0),
           "limit_bytes": int(answer.get("limit_bytes") or held.get("limit_bytes") or 0),
           "slowed": bool(answer.get("slowed")), "at": time.time()}
    _change(usage=out)
    return out


# --- the client, frpc ----------------------------------------------------------------------------


def _build() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(machine, machine)
    return f"{system}_{arch}"


def frpc_path() -> str:
    """frpc: the setting, the one on the PATH (the base image has it), or the pinned release
    fetched once into the data folder and checked against its sha256."""
    named = os.environ.get("ROUH_FRPC", "").strip()
    if named:
        return named
    found = shutil.which("frpc")
    if found:
        return found
    build = _build()
    want = FRP_SHA256.get(build)
    if not want:
        raise Refused(f"There is no frp client for this machine ({build}).")
    target = os.path.join(folder(), "bin", f"frpc-{FRP_VERSION}")
    if os.path.exists(target):
        return target
    import httpx

    url = FRP_DOWNLOAD.format(v=FRP_VERSION, build=build)
    try:
        got = httpx.get(url, follow_redirects=True, timeout=120.0)
        got.raise_for_status()
    except httpx.HTTPError as exc:
        raise Refused(f"The frp client could not be fetched ({type(exc).__name__}).") from None
    if hashlib.sha256(got.content).hexdigest() != want:
        raise Refused("The frp client that came was not the one this Rouh pins, so it was not used.")
    with tarfile.open(fileobj=io.BytesIO(got.content), mode="r:gz") as tar:
        member = next((m for m in tar.getmembers() if m.isfile() and m.name.endswith("/frpc")), None)
        if member is None:
            raise Refused("The frp release had no client in it.")
        data = tar.extractfile(member).read()
    os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target))
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    os.chmod(tmp, 0o700)
    os.replace(tmp, target)
    log.info("relay: frpc %s fetched for %s", FRP_VERSION, build)
    return target


def _tls_dir() -> str:
    path = os.path.join(folder(), "tls")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def cert_paths() -> tuple[str, str]:
    d = _tls_dir()
    return os.path.join(d, "cert.pem"), os.path.join(d, "key.pem")


def _cert_names(held: dict) -> list[str]:
    """The names the certificate on disk was got for ("a,b" since step 140-13, one name before)."""
    return [n for n in str(held.get("cert_for") or "").split(",") if n]


def has_cert(held: dict | None = None) -> bool:
    """A certificate for the born name is here (the chosen one may still be on its way)."""
    held = read() if held is None else held
    cert, key = cert_paths()
    return bool(held.get("hostname") and held.get("hostname") in _cert_names(held)
                and os.path.exists(cert) and os.path.exists(key))


def cert_covers_all(held: dict | None = None) -> bool:
    held = read() if held is None else held
    return has_cert(held) and set(hostnames(held)) <= set(_cert_names(held))


def _toml(value: str) -> str:
    return json.dumps(str(value))


def frpc_config(held: dict, admin_port: int, local: str) -> str:
    """frpc's settings for this Rouh. The token, the secret and the admin password are read from
    frpc's own environment, so none of them is ever written to a file."""
    names = hostnames(held)
    mark = held["mark"]
    # The https side only for names the certificate covers; port 80 for all, for the HTTP-01 check.
    locked = [n for n in names if n in _cert_names(held)]
    lines = [
        f"serverAddr = {_toml(held['server_addr'])}",
        f"serverPort = {int(held['server_port'])}",
        f"user = {_toml(held['user'])}",
        "loginFailExit = false",
        'auth.method = "token"',
        'auth.token = "{{ .Envs.ROUH_FRP_TOKEN }}"',
        'metadatas.token = "{{ .Envs.ROUH_FRP_SECRET }}"',
        "transport.tls.enable = true",
        "transport.heartbeatInterval = 30",
        "transport.heartbeatTimeout = 90",
        'webServer.addr = "127.0.0.1"',
        f"webServer.port = {admin_port}",
        'webServer.user = "rouh"',
        'webServer.password = "{{ .Envs.ROUH_FRP_ADMIN }}"',
        'log.to = "console"',
        # Warnings only: Rouh asks frpc's own status page every few seconds, and at info every
        # one of those asks would be a line.
        'log.level = "warn"',
        "",
        "[[proxies]]",
        'name = "http"',
        'type = "http"',
        f"customDomains = [{', '.join(_toml(n) for n in names)}]",
        f"localIP = {_toml(local.split(':')[0])}",
        f"localPort = {int(local.split(':')[1])}",
        f"requestHeaders.set.{MARK_HEADER} = {_toml(mark)}",
        'requestHeaders.set.x-forwarded-proto = "http"',
    ]
    if held.get("ca"):
        # The relay's own certificate authority, from the claim: frpc trusts only it, so nobody in
        # between can pose as the relay and take this Rouh's pass.
        ca = os.path.join(_tls_dir(), "relay-ca.pem")
        with open(ca, "w", encoding="utf-8") as fh:
            fh.write(held["ca"])
        at = lines.index("transport.tls.enable = true") + 1
        lines[at:at] = [f"transport.tls.trustedCaFile = {_toml(ca)}",
                        f"transport.tls.serverName = {_toml(held.get('server_name') or held['server_addr'])}"]
    if has_cert(held):
        cert, key = cert_paths()
        lines += [
            "",
            "[[proxies]]",
            'name = "https"',
            'type = "https"',
            f"customDomains = [{', '.join(_toml(n) for n in locked)}]",
            "[proxies.plugin]",
            'type = "https2http"',
            f"localAddr = {_toml(local)}",
            f"crtPath = {_toml(cert)}",
            f"keyPath = {_toml(key)}",
            f"requestHeaders.set.{MARK_HEADER} = {_toml(mark)}",
            'requestHeaders.set.x-forwarded-proto = "https"',
        ]
    return "\n".join(lines) + "\n"


def _ends_with_rouh() -> list[str]:
    """What frpc is started under so that it never outlives Rouh, now that it is not in Rouh's process
    group: Linux ends it when Rouh is gone, however Rouh went. Nothing where there is no such tool (a
    Mac's own shell), where the machine's own service manager ends it."""
    tool = shutil.which("setpriv")
    return [tool, "--pdeathsig", "TERM", "--"] if tool and platform.system() == "Linux" else []


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# --- the certificate -----------------------------------------------------------------------------

#: The HTTP-01 answers being asked for right now, by token.
CHALLENGES: dict[str, str] = {}


def challenge_answer(token: str) -> str:
    return CHALLENGES.get(token, "")


def _renew_at(cert_pem: str) -> float:
    from . import acme

    start, end = acme.not_before(cert_pem), acme.not_after(cert_pem)
    return start + (end - start) * 2 / 3


def needs_cert(held: dict | None = None) -> bool:
    held = read() if held is None else held
    if not cert_covers_all(held):
        return True
    cert, _ = cert_paths()
    try:
        with open(cert, encoding="utf-8") as fh:
            return time.time() >= _renew_at(fh.read())
    except (OSError, ValueError):
        return True


def get_cert(names: list[str] | None = None) -> dict:
    """A certificate for the claimed name, from Let's Encrypt (or ``ROUH_ACME_DIRECTORY``), its
    HTTP-01 check answered through the relay's port 80. Blocking: run it in a thread.

    ``names``: the ones the relay was just seen to carry here; all of this Rouh's unless said. A name
    chosen since then is not asked for yet: Let's Encrypt would find nothing there and count a failed
    check, of which it allows only a few an hour (a fresh Rouh, 23 December 2026)."""
    from . import acme

    held = read()
    host = held.get("hostname") or ""
    if not host:
        raise Refused("There is no address to get a certificate for yet.")
    account = _open(held, "acme_account") or acme.new_key_pem()
    directory = acme.directory_url()
    kid = held.get("acme_kid") if held.get("acme_directory") == directory else ""
    # No contact address: Let's Encrypt sends no expiry mail any more, and it refuses an account
    # whose address it cannot check, which would leave the phone without a certificate.
    client = acme.Client(account, directory=directory, kid=kid or "")
    try:
        kid = client.account()
        _change(acme_account=_box().seal(account), acme_kid=kid, acme_directory=directory)
        key_pem = acme.new_key_pem()
        names = [n for n in names or hostnames(held) if n in hostnames(held)] or [host]
        chain = client.certificate(names, key_pem, publish=CHALLENGES.__setitem__,
                                   unpublish=lambda t: CHALLENGES.pop(t, None))
    except acme.AcmeError as exc:
        if "accountDoesNotExist" in str(exc):
            # The certificate service no longer knows the account: a new one on the next try,
            # rather than the same refusal for ever.
            _change(acme_account=None, acme_kid=None)
        raise
    finally:
        client.close()
    cert, key = cert_paths()
    for path, text in ((key, key_pem), (cert, chain)):
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    until = acme.not_after(chain)
    _change(cert_for=",".join(names), cert_at=time.time(), cert_until=until, cert_error=None, cert_tried_at=time.time())
    log.info("relay: a certificate for %s, good until %s", ", ".join(names), time.strftime("%Y-%m-%d", time.gmtime(until)))
    return {"until": until}


# --- the check from outside ----------------------------------------------------------------------


def check_from_outside() -> bool:
    """Whether the address answers as this Rouh, over the internet and through the relay, locked
    with a certificate a phone trusts."""
    import httpx

    held = read()
    url = address(held)
    if not url or not has_cert(held):
        return False
    verify = os.environ.get("ROUH_RELAY_CHECK_CA", "").strip() or True
    try:
        got = httpx.get(url + "/healthz", timeout=TIMEOUT, verify=verify)
        ok = got.status_code == 200 and b'"ok"' in got.content
        said = "" if ok else f"the address answered {got.status_code}"
    except httpx.HTTPError as exc:
        ok, said = False, f"the address did not answer from outside ({type(exc).__name__})"
    _change(checked_at=time.time(), checked_ok=ok, check_error=said or None)
    return ok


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
    CHALLENGES[token] = said
    port = _http_port()
    url = f"http://{name}" + ("" if port == 80 else f":{port}") + CHALLENGE_PATH + token
    try:
        got = httpx.get(url, timeout=8.0, follow_redirects=False)
        if got.status_code == 200 and got.text.strip() == said:
            return ""
        return f"{name} on port {port} answered {got.status_code}, not as this Rouh"
    except httpx.HTTPError as exc:
        return f"{name} on port {port} did not answer ({type(exc).__name__})"
    finally:
        CHALLENGES.pop(token, None)


def check_chosen_from_outside(held: dict | None = None) -> bool:
    """Whether the owner's own name answers as this Rouh over https from outside, with a certificate
    a phone trusts; kept as ``chosen_ok_at`` (`name_progress` reads it)."""
    import httpx

    held = read() if held is None else held
    chosen = str(held.get("chosen") or "")
    if not chosen or chosen not in _cert_names(held):
        return False
    port = int(held.get("https_port") or 443)
    url = f"https://{chosen}" + ("" if port == 443 else f":{port}") + "/healthz"
    verify = os.environ.get("ROUH_RELAY_CHECK_CA", "").strip() or True
    try:
        got = httpx.get(url, timeout=10.0, verify=verify)
        ok = got.status_code == 200 and b'"ok"' in got.content
        said = "" if ok else f"https://{chosen} answered {got.status_code}"
    except httpx.HTTPError as exc:
        ok, said = False, f"https://{chosen} did not answer from outside ({type(exc).__name__}: {str(exc)[:120]})"
    if ok:
        _change(chosen_ok_at=time.time(), name_said=None)
        log.info("relay: %s answers from outside", chosen)
        claimed = float(held.get("chosen_claimed_at") or 0)
        if claimed and float(read().get("chosen_counted_at") or 0) != claimed:
            # The first time this choice works: now it is a change (`_count_change`).
            _change(chosen_counted_at=claimed)
            _count_change(time.time(), chosen.split(".")[0])
    else:
        _change(name_said=said)
    return ok


def watch_address(born_ok: bool, held: dict | None = None, now: float | None = None) -> str:
    """Keep checking the address this Rouh's links are sent on, heal this Rouh's side when it keeps
    failing, and tell its owner once when it stops answering from outside, and once when it answers
    again: "missed", "heal", "told", "back", "ok" or "".

    Task 189, 10 December 2026: the chosen name was checked from outside only while it was being set
    up (`check_chosen_from_outside`), and the born name every `CHECK_EVERY` (`check_from_outside`),
    so a chosen name that stopped answering later would have gone unseen while every connect link,
    share and live space on it failed. ``born_ok`` is the born name's check just made; the chosen
    name, when it is the address, is checked here. A change of the name on its way is its own
    watch (`_watch_rename`), so it is left to that.

    The same day Maria's Rouh for Mac said "All good" for hours while its address answered nothing:
    after `HEAL_AFTER` misses "heal" asks the supervisor to start frpc again (at most once every
    `HEAL_GAP`), and `reachable` is false after `UNREACHABLE_AFTER`, so nothing says "connected"."""
    held = read() if held is None else held
    now = time.time() if now is None else now
    host = current_host(held)
    if not host or (held.get("rename") or {}).get("state") == "working":
        return ""
    if host == str(held.get("hostname") or ""):
        ok = born_ok
        said = "" if ok else str(read().get("check_error") or "")
    else:
        ok = check_chosen_from_outside(held)
        said = "" if ok else str(read().get("name_said") or "")
        if not ok:
            # Your Rouh's URL card says the check it reads (`status`, "checked"): the address that
            # was sent, not the born one behind it, which may still answer.
            _change(checked_at=now, checked_ok=False, check_error=f"https://{host} did not answer from outside")
    told = str(held.get("address_told") or "")
    if ok:
        if held.get("address_misses") or told:
            _change(address_misses=None, address_down_since=None, address_told=None, relay_fault=None)
        if told == host:
            healed = float(held.get("healed_at") or 0)
            _tell_owner(f"Your Rouh's address answers again: https://{host}",
                        "Links you sent on it open again."
                        + (" Rouh restarted its line to the relay to get there." if healed > float(held.get("address_down_since") or now) else ""),
                        key=f"relay-address-back:{host}:{int(now)}", phone=True)
            return "back"
        return "ok"
    misses = int(held.get("address_misses") or 0) + 1
    since = float(held.get("address_down_since") or now)
    # Whether the relay itself is down for everyone: then it is plainly nobody's fault here.
    fault = ""
    with contextlib.suppress(Exception):
        from . import relay_watch

        fault = relay_watch.relay_down_for_everyone()
    _change(address_misses=misses, address_down_since=since, relay_fault=fault or None)
    # Healed even when the relay's own address fails too: from inside, that can as well be this
    # computer's way out (Maria's Mac, 10 December 2026: the Linux machine lost its network).
    heal = misses >= HEAL_AFTER and now - float(held.get("healed_at") or 0) >= HEAL_GAP
    if misses < ADDRESS_MISSES or told == host:
        return "heal" if heal else "missed"
    _change(address_told=host)
    why = (f"From here the relay's own address does not answer either ({fault}): either the relay is "
           f"down, or this computer's way to the internet is. Neither is something you did."
           if fault else
           "Rouh is running; it is the way in from outside that fails, and that is not something you did.")
    body = (f"https://{host} has not answered from outside since {_when(since).removeprefix('on ')}, so connect links, shares "
            f"and live spaces on it do not open. {why} You need not do anything: Rouh keeps trying, restarts "
            f"its line to the relay by itself, and tells you when it answers again.")
    _tell_owner("Your Rouh's address can't be reached right now", body,
                key=f"relay-address-down:{host}:{int(since)}", details=said, phone=True)
    log.warning("relay: %s has not answered from outside %s times (%s)", host, misses, said)
    return "heal" if heal else "told"


def reachable(held: dict | None = None, now: float | None = None) -> bool:
    """Whether this Rouh's address can be opened from outside right now, as far as the checks from
    outside know: on, connected, with a certificate, and the address people are sent not missed
    `UNREACHABLE_AFTER` times in a row. Before the first check after a start it is the line's word."""
    held = read() if held is None else held
    if not held.get("on") or not has_cert(held) or SUPERVISOR.snapshot()["state"] != "connected":
        return False
    return int(held.get("address_misses") or 0) < UNREACHABLE_AFTER


def unreachable_words(held: dict | None = None) -> str:
    """What a person is told while the address can't be reached: plain, and never their fault."""
    held = read() if held is None else held
    if held.get("relay_fault"):
        return ("Can't be reached from outside right now: from here the relay doesn't answer either, so "
                "either the relay or this computer's way to the internet is down. It's not something you did. "
                "Rouh keeps trying by itself.")
    return ("Can't be reached from outside right now. Rouh is running here; it's the way in from outside that "
            "fails, and it's not something you did. Rouh keeps trying by itself.")


def _tell_owner(title: str, body: str, *, key: str, details: str = "", phone: bool = False) -> None:
    """One notice to this Rouh's owner, with Your Rouh to open, and on the phone too when ``phone``;
    never a reason for the watch to stop."""
    try:
        from . import notices, runtime

        user = owner()
        who = runtime.tenancy.current(user) if user is not None else None
        if who is not None:
            notices.post(who, title=title, body=body, details=details, link="/anatomy/your-rouh/this-rouh",
                         link_label="Open Your Rouh", kind="rouh", key=key,
                         phone_text=f"{title}. {body}" if phone else "")
    except Exception:  # noqa: BLE001 - the watch goes on; the log keeps what happened
        log.exception("relay: could not tell the owner about the address")


def _fresh_choice(held: dict, now: float) -> bool:
    """A name chosen a moment ago whose certificate has not come yet: asked for again soon."""
    chosen = str(held.get("chosen") or "")
    return bool(chosen) and chosen not in _cert_names(held) and now - float(held.get("chosen_at") or 0) < NAME_FRESH


# --- the supervisor ------------------------------------------------------------------------------


_ANSI = re.compile(r"\x1b\[[0-9;]*m")
# frpc's own lines: "2026-11-22 20:24:07.336 [W] [client/service.go:346] [1180aae5e3cea775] connect to
# server error: dial tcp 169.58.54.187:7000: i/o timeout". The source file and the run id are dropped.
_FRPC_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:\.\d+)? \[([WE])\] (?:\[[^\]]*\.go:\d+\] )?(?:\[[0-9a-f]{8,}\] )?(.*)$")


def _span(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds} s" if seconds < 120 else f"{seconds // 60} min"


def frpc_problems(since: float, path: str | None = None, most: int = 4) -> str:
    """frpc's warnings and errors from `since` on, each kind once with how often, newest kinds
    last: "dial tcp 169.58.54.187:7000: i/o timeout (x12); connection write timeout (x9)".
    Only the end of the file is read. Empty when it said nothing, or there is no log."""
    path = path or os.path.join(folder(), "frpc.log")
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - 256_000))
            text = fh.read().decode("utf-8", "replace")
    except OSError:
        return ""
    counts: dict[str, int] = {}
    for raw in text.splitlines():
        m = _FRPC_LINE.match(_ANSI.sub("", raw).strip())
        if not m:
            continue
        try:
            # frpc writes its own clock's local time, which is this process's too.
            at = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
        except (ValueError, OverflowError):
            continue
        if at < since:
            continue
        what = m.group(3).strip()[:160]
        # Answers to a request that this Rouh broke off itself are not the relay's doing.
        if not what or "context canceled" in what:
            continue
        counts[what] = counts.pop(what, 0) + 1
    if not counts:
        return ""
    kinds = list(counts.items())[-most:]
    return "; ".join(f"{what} (x{n})" if n > 1 else what for what, n in kinds)


class Supervisor:
    """Keeps frpc running while the owner has the address on: claims first if need be, gets and
    renews the certificate, starts frpc again when it ends, and says what is happening."""

    def __init__(self):
        #: (name, until): `move_soon`.
        self._moving = ("", 0.0)
        self.task: asyncio.Task | None = None
        self.proc: asyncio.subprocess.Process | None = None
        self.admin_port = 0
        self.admin_password = ""
        self.state = "off"
        self.said = ""
        self.ever_connected = False
        self.since = 0.0
        self.restart_wanted = False
        # A name was just chosen: its certificate is asked for now, not after a backoff.
        self.cert_now = False
        # The names frpc was started with on its https side (`frpc_config`: only those the certificate
        # covered then), so a name the certificate covers since is never left off it.
        self.locked: list[str] = []
        # Every name frpc was started with, and whether its line to the relay was up at the last look.
        self.carried: list[str] = []
        self.carried_up = False

    # what the page sees

    def snapshot(self) -> dict:
        return {"state": self.state, "said": self.said, "since": self.since}

    def _set(self, state: str, said: str = "") -> None:
        if state != self.state:
            was, was_since = self.state, self.since
            log.info("relay: %s%s", state, f" ({said})" if said else "")
            self.since = time.time()
            # What frpc itself said goes into Rouh's log too: "Waiting for the relay to answer"
            # alone left the night of 22 November 2026 without a cause (frpc's dials were timing
            # out the whole time, in a file nobody reads).
            if state == "reconnecting":
                said_by_frpc = frpc_problems(self.since - 60)
                if said_by_frpc:
                    log.info("relay: frpc said in the last minute: %s", said_by_frpc)
            elif state == "connected" and was in ("reconnecting", "connecting") and was_since:
                said_by_frpc = frpc_problems(was_since - 60)
                if said_by_frpc:
                    log.info("relay: back after %s; frpc said meanwhile: %s",
                             _span(self.since - was_since), said_by_frpc)
        self.state, self.said = state, said

    def move_soon(self, name: str) -> None:
        """Its owner wants ``name``, which another of their Rouhs has: look often for it to be moved here."""
        self._moving = (name, time.time() + MOVING_FOR)

    def moving_name(self, now: float | None = None) -> str:
        """The name being waited for, or ""."""
        name, until = self._moving
        return name if (time.time() if now is None else now) < until else ""

    def _heal(self, why: str) -> None:
        """This Rouh's side of the line healed: frpc started again, and written down for the owner."""
        log.warning("relay: starting frpc again to heal the address: %s", why)
        _change(healed_at=time.time(), healed_why=why)
        self.restart_wanted = True

    # running

    def start(self) -> None:
        if self.task is None or self.task.done():
            self.task = asyncio.get_running_loop().create_task(self._run(), name="relay")

    async def stop(self) -> None:
        task, self.task = self.task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        await self._end()
        self._set("off")

    async def _end(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None and proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()

    async def _spawn(self, held: dict) -> None:
        from .config import config

        binary = await asyncio.to_thread(frpc_path)
        self.admin_port = _free_port()
        self.admin_password = secrets.token_urlsafe(18)
        local = f"127.0.0.1:{config.port}"
        cfg = os.path.join(folder(), "frpc.toml")
        text = frpc_config(held, self.admin_port, local)
        self.locked = [n for n in hostnames(held) if n in _cert_names(held)]
        self.carried = hostnames(held)
        with open(cfg, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(cfg, 0o600)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": folder(),
               "ROUH_FRP_TOKEN": _open(held, "auth_token"), "ROUH_FRP_SECRET": _open(held, "secret"),
               "ROUH_FRP_ADMIN": self.admin_password}
        # frpc reaches the relay through the proxy this Rouh is behind, if it is behind one
        # (frp reads http_proxy for transport.proxyURL).
        proxy = os.environ.get("http_proxy") or os.environ.get("HTTP_PROXY") or ""
        if proxy:
            env["http_proxy"] = proxy
        logfile = os.path.join(folder(), "frpc.log")
        with contextlib.suppress(OSError):
            if os.path.getsize(logfile) > 2_000_000:
                os.replace(logfile, logfile + ".1")
        out = open(logfile, "ab")  # noqa: SIM115 - handed to the child, closed below
        try:
            # In a session of its own: a deploy stops Rouh by a signal to its whole process group
            # (guard/bin/rouh-guard-run), and with frpc in that group the line to every open page was cut
            # in the same instant as Rouh was asked to stop. No page then heard the close that says it is
            # starting again, and each said Reconnecting for what was an update (25 December 2026,
            # `rouh/restarts.py`). Rouh ends it itself, last (`runtime.shutdown`).
            self.proc = await asyncio.create_subprocess_exec(*_ends_with_rouh(), binary, "-c", cfg,
                                                             stdin=asyncio.subprocess.DEVNULL,
                                                             stdout=out, stderr=out, env=env,
                                                             start_new_session=True)
        finally:
            out.close()
        log.info("relay: frpc started (pid %s) for %s", self.proc.pid, held["hostname"])

    async def _proxies(self) -> dict:
        """frpc's own account of its proxies: {"http": "running", ...}; {} while it is not logged in."""
        import httpx

        auth = base64.b64encode(f"rouh:{self.admin_password}".encode()).decode()
        try:
            async with httpx.AsyncClient(timeout=3.0) as http:
                got = await http.get(f"http://127.0.0.1:{self.admin_port}/api/status",
                                     headers={"Authorization": f"Basic {auth}"})
            data = got.json() if got.status_code == 200 else {}
        except (httpx.HTTPError, ValueError):
            return {}
        out = {}
        for rows in (data or {}).values():
            for row in rows or []:
                out[str(row.get("name") or "").split(".")[-1]] = str(row.get("status") or "")
        return out

    async def _run(self) -> None:
        wait = 2.0
        checked = usage_at = renew_look = 0.0
        cert_wait_until = 0.0
        cert_backoff = 900.0
        name_tries = probe_misses = 0
        chosen_look = down_look = move_look = 0.0
        # rouh.land is asked which name it holds a minute after the start, then every `RESYNC_EVERY`.
        resync_look = time.time() - RESYNC_EVERY + 60.0
        while True:
            try:
                held = read()
                if not held.get("on"):
                    await self._end()
                    self._set("off")
                    return
                if not held.get("hostname"):
                    self._set("connecting", "Asking the relay for this Rouh's address.")
                    # The claim at birth may still be on its way: one claim at a time.
                    await asyncio.to_thread(claim_waited, TIMEOUT + 5)
                    held = read()
                if not held.get("hostname"):
                    try:
                        await asyncio.to_thread(claim)
                    except Refused as exc:
                        self._set("reconnecting" if self.ever_connected else "connecting", str(exc))
                        await asyncio.sleep(min(wait, 300))
                        wait = min(wait * 2, 300)
                        continue
                    held = read()
                    if not held.get("hostname"):
                        await asyncio.sleep(max(30, int((held.get("pending") or {}).get("retry_after") or 60)))
                        continue
                if on_old_domain(held) and time.time() - move_look >= MOVE_GAP:
                    # An address from before rouh.is (11 December 2026): moved by itself, then
                    # frpc starts again with the new names and their certificate is got.
                    move_look = time.time()
                    if await asyncio.to_thread(move_over):
                        self.restart_wanted = True
                        cert_wait_until = 0.0
                        cert_backoff = 900.0
                        held = read()
                failing = bool(held.get("chosen")) and name_progress(held)["state"] == "failed"
                # Down, or removed on rouh.land and off at the relay: asked every few minutes, so the card
                # says so soon, and the address is back soon after the owner brings it back there.
                failing = failing or self.state != "connected"
                every = RESYNC_MOVING if self.moving_name() else RESYNC_FAILING if failing else RESYNC_EVERY
                if time.time() - resync_look >= every:
                    resync_look = time.time()
                    if await asyncio.to_thread(resync_name):
                        self.restart_wanted = self.cert_now = True
                        held = read()
                if (self.proc is not None and self.proc.returncode is None and not self.restart_wanted
                        and any(n in _cert_names(held) and n not in self.locked for n in hostnames(held))):
                    # The certificate covers a name frpc's https side does not carry: on 21 December 2026
                    # a Mac's chosen name got its certificate and then no restart, so it never answered
                    # from outside. Whatever the cause, frpc is started again with it.
                    log.warning("relay: the certificate covers %s, which frpc does not carry yet: starting it again",
                                ", ".join(n for n in hostnames(held) if n in _cert_names(held) and n not in self.locked))
                    self.restart_wanted = True
                if (self.proc is not None and self.proc.returncode is None and not self.restart_wanted
                        and set(hostnames(held)) - set(self.carried)):
                    log.warning("relay: frpc does not carry %s yet: starting it again",
                                ", ".join(n for n in hostnames(held) if n not in self.carried))
                    self.restart_wanted = True
                if self.proc is None or self.proc.returncode is not None or self.restart_wanted:
                    if self.proc is not None and self.proc.returncode is not None:
                        log.warning("relay: frpc ended (%s); starting it again", self.proc.returncode)
                    self.restart_wanted = False
                    await self._end()
                    # Read after the wish is taken: a name chosen since the top of this look goes with it.
                    held = read()
                    await self._spawn(held)
                    await asyncio.sleep(1.5)
                proxies = await self._proxies()
                self.carried_up = proxies.get("http") == "running"
                now = time.time()
                if self.cert_now:
                    self.cert_now = False
                    cert_wait_until = 0.0
                    name_tries = probe_misses = 0
                    chosen_look = 0.0
                if proxies.get("http") == "running":
                    wait = 2.0
                    if needs_cert(held) and now >= cert_wait_until:
                        self._set("connected" if self.ever_connected and has_cert(held) else "connecting",
                                  "Getting this address's certificate from Let's Encrypt.")
                        # A name not on the certificate yet is first asked for through the relay
                        # here: until the relay routes it, Let's Encrypt is not asked (step 176-29).
                        new = [n for n in hostnames(held) if n not in _cert_names(held)]
                        unrouted = ""
                        for n in new:
                            unrouted = await asyncio.to_thread(answers_on_port_80, n)
                            if unrouted:
                                break
                        if new and not unrouted:
                            # The relay routes the new name here: the card's second step (Change).
                            _change(name_routed_at=now)
                        if unrouted and probe_misses < PROBE_MISSES:
                            # Asked again in 5 s; after a minute of that Let's Encrypt is asked
                            # anyway, in case only this computer cannot see its own address.
                            probe_misses += 1
                            _change(name_said=f"Waiting for the relay to route the new name: {unrouted}.")
                            cert_wait_until = now + 5.0
                        else:
                            probe_misses = 0
                            try:
                                await asyncio.to_thread(get_cert, hostnames(held))
                                cert_backoff = 900.0
                                name_tries = 0
                                self.restart_wanted = True
                                continue
                            except Exception as exc:  # noqa: BLE001 - said, and tried again later
                                said = str(exc) or type(exc).__name__
                                log.warning("relay: no certificate for %s: %s", held.get("hostname"), said)
                                _change(cert_error=said[:300], cert_tried_at=now)
                                if _fresh_choice(held, now):
                                    # A name chosen a moment ago: again in seconds, not in 15 minutes.
                                    cert_wait_until = now + NAME_RETRY[min(name_tries, len(NAME_RETRY) - 1)]
                                    name_tries += 1
                                else:
                                    cert_wait_until = now + cert_backoff
                                    cert_backoff = min(cert_backoff * 2, 6 * 3600)
                    if has_cert(held) and proxies.get("https") == "running":
                        self.ever_connected = True
                        self._set("connected")
                        chosen = str(held.get("chosen") or "")
                        if (chosen in _cert_names(held) and float(held.get("chosen_ok_at") or 0) < float(held.get("chosen_at") or 0)
                                and now - chosen_look >= 5.0):
                            chosen_look = now
                            await asyncio.to_thread(check_chosen_from_outside, held)
                        if now - checked > CHECK_EVERY:
                            checked = now
                            born_ok = await asyncio.to_thread(check_from_outside)
                            if await asyncio.to_thread(watch_address, born_ok) == "heal":
                                self._heal("frpc says its line is up, but the address has not answered from outside")
                        if now - usage_at > USAGE_EVERY:
                            usage_at = now
                            await asyncio.to_thread(usage)
                        if now - renew_look > RENEW_LOOK_EVERY:
                            renew_look = now
                    elif not has_cert(held):
                        error = read().get("cert_error") or ""
                        self._set("connecting", f"No certificate yet: {error}" if error
                                  else "Getting this address's certificate from Let's Encrypt.")
                else:
                    self._set("reconnecting" if self.ever_connected else "connecting",
                              "Waiting for the relay to answer.")
                    # A line that stays down counts as misses too, so its owner is told and it is
                    # started again, rather than "reconnecting" for ever (10 December 2026).
                    if self.ever_connected and now - down_look > CHECK_EVERY:
                        down_look = now
                        if await asyncio.to_thread(watch_address, False) == "heal":
                            self._heal("frpc has not got its line to the relay back")
                    checked = 0.0
                await asyncio.sleep(LOOK_EVERY)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - never ends by itself while the address is on
                log.exception("relay: the supervisor tripped")
                self._set("reconnecting" if self.ever_connected else "connecting", str(exc)[:200])
                await asyncio.sleep(min(wait, 60))
                wait = min(wait * 2, 60)


SUPERVISOR = Supervisor()


async def start() -> None:
    """At Rouh's start: the claimed name allowed, and frpc started again if the address is on."""
    global _LOOP
    if not enabled():
        return
    _LOOP = asyncio.get_running_loop()
    # A hosted Rouh with no owner yet: born and its address asked for now, so its customer can
    # reach its first run (`rouh/hosted.py`).
    from . import hosted

    if await asyncio.to_thread(hosted.before_owner):
        hosted.prepare_soon()
    held = await asyncio.to_thread(read)
    if held.get("hostname"):
        allow_host()
    # A Connected Rouh never turned on or off (born before 8 November 2026, or its claim at birth
    # never got through) is opened now, as one born today is.
    try:
        await asyncio.to_thread(open_by_itself)
    except Exception:  # noqa: BLE001 - never in the way of Rouh starting
        log.exception("relay: the address could not be opened by itself")
    if (await asyncio.to_thread(read)).get("on"):
        SUPERVISOR.start()
    # A change of address that was on its way when Rouh stopped is followed again (and put back
    # if its new name never comes up).
    if ((await asyncio.to_thread(read)).get("rename") or {}).get("state") == "working":
        _watch_rename_soon()


async def stop() -> None:
    await SUPERVISOR.stop()


async def turn_on() -> dict:
    if not enabled():
        raise Refused("This installation has no relay (ROUH_RELAY=0).")
    if await asyncio.to_thread(chose_connected) is not True:
        raise Refused("This Rouh is on its own, so it opens no address to the internet.")
    await asyncio.to_thread(lambda: _change(on=True, on_at=time.time(), off_at=None, off_by=None, off_from=None,
                                            mark=read().get("mark") or secrets.token_urlsafe(24)))
    SUPERVISOR.start()
    return await asyncio.to_thread(status)


async def turn_off(by: str = "", where: str = "") -> dict:
    """The address closed, by the owner's press: never silently. Who, when and from where are kept and
    shown, and the owner is told at once, on the phone too, with how to turn it on again.

    10 December 2026: Maria's Rouh had "on": false from 15:21 UTC, nothing anywhere said so, Rouh for
    Mac said "All good", and hours went into looking at the relay and the Mac instead
    (`docs/relay-outage-2026-12-10.md`). This press is the only thing in Rouh that switches it off."""
    now = time.time()
    held = await asyncio.to_thread(lambda: _change(on=False, off_at=now, off_by=by or "someone",
                                                   off_from=where or None))
    await SUPERVISOR.stop()
    host = current_host(held) or str(held.get("hostname") or "")
    log.warning("relay: the address %s was turned off by %s%s", host, by or "someone",
                f" ({where})" if where else "")
    if host:
        await asyncio.to_thread(
            _tell_owner, f"Your Rouh's address was turned off: https://{host}",
            f"{by or 'Someone'} turned it off {_when(now)}{' (' + where + ')' if where else ''}. Until it is "
            f"turned on again, your phone and the links you sent can't reach Rouh. To turn it on again: "
            f"Your Rouh, Your Rouh's URL, Turn on URL.",
            key=f"relay-off:{int(now)}", phone=True)
    return await asyncio.to_thread(status)


def off_words(held: dict | None = None) -> str:
    """What is said while the owner's address is turned off, plainly: by whom, when, and the way back."""
    held = read() if held is None else held
    if held.get("on") or not held.get("hostname"):
        return ""
    who, at = str(held.get("off_by") or ""), float(held.get("off_at") or 0)
    when = f" {_when(at)}" if at else ""
    by = f" by {who}" if who else ""
    return (f"Your Rouh's URL is turned off{by}{when}, so your phone and the links you sent can't reach it. "
            f"Turn it on again in Your Rouh, Your Rouh's URL.")


def _safe(fn) -> bool:
    try:
        return bool(fn())
    except Exception:  # noqa: BLE001 - only what the page shows
        return False


def _link_url() -> str:
    try:
        from . import birth

        return birth.defaults()[0]
    except Exception:  # noqa: BLE001 - only a link
        return ""


def _independent() -> str:
    from .birth import INDEPENDENT

    return INDEPENDENT


def status() -> dict:
    """What Settings and the born screen show: the real state, the address, the traffic."""
    held = read()
    on = bool(held.get("on"))
    snap = SUPERVISOR.snapshot()
    state = snap["state"] if on else "off"
    if on and state == "off":
        state = "connecting"
    usage_held = held.get("usage") or None
    said = snap["said"] if on else ""
    can_reach = reachable(held)
    if state == "connected" and not can_reach:
        # The line is up as far as frpc knows, but the address does not open from outside: never
        # "connected" then (Maria's Mac, 10 December 2026).
        state, said = "unreachable", unreachable_words(held)
    return {
        "relay": enabled(),
        "connected_choice": chose_connected(),
        "independent": _independent(),
        "address": address(held),
        "hostname": held.get("hostname") or "",
        "chosen": held.get("chosen") or "",
        "addresses": hostnames(held),
        "preferred": preferred_address(held),
        "current": current_host(held),
        "rename": rename_status(held),
        # Where every link this Rouh makes points: its current address (`share_address`), and the born
        # one, kept for backup and emergency access only, while a chosen name is the address.
        "share": share_address(held),
        "backup": backup_address(held),
        "changes": changes_left(held),
        "domain": domain(),
        "service": urlsplit(service_url()).hostname or "",
        # Where the owner of a Rouh never asked signs in to link it (Rouh profile's own link).
        "account_url": _link_url(),
        "account": _safe(in_account),
        "on": on,
        "state": state,
        "said": said,
        "since": snap["since"] if on else 0,
        "reachable": can_reach,
        "off": {"at": held.get("off_at") or 0, "by": held.get("off_by") or "", "where": held.get("off_from") or "",
                "said": off_words(held)} if not on and held.get("hostname") else None,
        "relay_fault": held.get("relay_fault") or "",
        "healed": {"at": held.get("healed_at") or 0, "why": held.get("healed_why") or ""}
        if held.get("healed_at") else None,
        "pending": (held.get("pending") or {}).get("said") or "",
        "claim_error": held.get("claim_error") or "",
        "removed": removed_words(held),
        "certificate": {"until": held.get("cert_until") or 0, "error": held.get("cert_error") or ""}
        if held.get("hostname") else None,
        "checked": {"at": held.get("checked_at") or 0, "ok": bool(held.get("checked_ok")),
                    "error": held.get("check_error") or ""} if held.get("checked_at") else None,
        "usage": usage_held,
        "limit_bytes": (usage_held or {}).get("limit_bytes") or held.get("limit_bytes") or 0,
    }


# --- signing in on the phone ---------------------------------------------------------------------

_CODES: dict[str, tuple[str, float, str]] = {}


def signin_link(user, purpose: str = "phone", base: str = "") -> dict:
    """A one-time sign-in link to the phone address, for the owner signed in on the computer:
    shown as a QR code, good once, for ten minutes; a new one ends the one before of the same
    purpose ("phone" for the QR code, "open" for Rouh for Mac's Open Rouh, step 140-13). It goes to
    the chosen address once its certificate covers it, else the born one; or to ``base``, the
    owner's own domain on a Linux server (``rouh domain``, task 176, step 176-25)."""
    from . import birth

    url = base.rstrip("/") or preferred_address()
    if not url:
        raise Refused("This Rouh has no address yet.")
    code = secrets.token_urlsafe(24)
    digest = hashlib.sha256(code.encode()).hexdigest()
    with _LOCK:
        for k, (uid, _, why) in list(_CODES.items()):
            if uid == str(user.pk) and why == purpose:
                _CODES.pop(k, None)
        _CODES[digest] = (str(user.pk), time.time() + SIGNIN_SECONDS, purpose)
    link = f"{url}{SIGNIN_PATH}?code={code}"
    return {"link": link, "address": url, "qr": birth_qr(link), "until": time.time() + SIGNIN_SECONDS,
            "seconds": SIGNIN_SECONDS, "name": getattr(birth.current(str(user.org_id)), "name", "")}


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

    held = read() if held is None else held
    out: list[str] = []
    on = bool(held.get("on") and held.get("hostname"))
    if on:
        out.append(share_address(held))
    public = str(getattr(config, "public_url", "") or "").strip().rstrip("/")
    if public.startswith(("http://", "https://")):
        out.append(public)
    edge = os.environ.get("ROUH_DOMAIN", "").strip().lower().rstrip(".")
    if edge:
        out.append(f"https://{edge}")
    if on:
        out += [origin(n, held) for n in hostnames(held) if n in _cert_names(held)]
    seen, kept = set(), []
    for a in out:
        h = _host_of(a)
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
    return next((a for a in own_addresses() if a.lower() == mine), "")


def here_origin(request) -> str:
    """The own address a request came in on, by its host, else ""."""
    try:
        asked = (request.get_host() or "").split(":")[0].strip().lower()
    except Exception:  # noqa: BLE001 - a host Django would refuse
        return ""
    return next((a for a in own_addresses() if _host_of(a) == asked), "") if asked else ""


def hop_chain(back: str) -> list[str]:
    """The other addresses to ask, in order, for a link opened on ``back``. An address that opens only
    on one computer is asked only when ``back`` is one too (a test world): a stranger's browser is
    never sent to its own computer."""
    from .outside_links import is_local

    here = _host_of(back)
    local = is_local(back)
    return [a for a in own_addresses() if _host_of(a) != here and (local or not is_local(a))]


def hop_code(user) -> str:
    """A one-time code that signs ``user`` in on another of this Rouh's own addresses, for a minute."""
    code = secrets.token_urlsafe(24)
    digest = hashlib.sha256(code.encode()).hexdigest()
    now = time.time()
    with _LOCK:
        for k, (_, until, _why) in list(_CODES.items()):
            if until <= now:
                _CODES.pop(k, None)
        _CODES[digest] = (str(user.pk), now + HOP_SECONDS, "hop")
    return code


def take_signin(code: str) -> str:
    """The account a sign-in code was made for, once; "" for a wrong, used or old one."""
    digest = hashlib.sha256(str(code or "").encode()).hexdigest()
    with _LOCK:
        uid, until, _ = _CODES.pop(digest, ("", 0.0, ""))
    return uid if uid and until > time.time() else ""


def birth_qr(text: str) -> str:
    """A QR code of ``text`` as SVG markup, the way the recovery words' one is drawn."""
    import segno

    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="svg", xmldecl=False, svgns=True, nl=False, scale=5, border=2,
                                     dark="#000", light="#fff")
    return buf.getvalue().decode()
