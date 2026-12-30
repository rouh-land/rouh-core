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

Where it is: this file has the settings, the owner's choice, and opening and closing the address, and is
where the rest of Rouh finds every name. Beside it: the state in the data folder (`relay_state.py`), the
addresses (`relay_addresses.py`), asking rouh.land (`relay_claim.py`), a name of the owner's own
(`relay_names.py`) and changing it (`relay_renaming.py`), frpc (`relay_frpc.py`), the certificate
(`relay_certs.py`), the checks from outside (`relay_checks.py`), the supervisor (`relay_supervisor.py`),
the one-time sign-in codes (`relay_signin.py`) and what the page reads (`relay_status.py`). The relay as a
whole, watched for its operator, is `relay_watch.py`.
"""
from __future__ import annotations

from . import site as _site

import asyncio
import logging
import os
import secrets
import threading
import time

log = logging.getLogger("rouh.relay")

#: Made from ROUH_SITE_URL, the one setting for Rouh's public site (`rouh/site.py`, task 165).
DEFAULT_URL = _site.url("/relay/")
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


class Refused(ValueError):
    """Something the relay, or this Rouh, will not do, with the reason in words."""


class NotThere(Refused):
    """The service has no such address: a rouh.land from before it."""


class Unreached(Refused):
    """rouh.land did not answer in time, or could not be reached: whether it did the thing is not known."""


class Busy(Refused):
    """A name is already being chosen: the press is not a second claim."""


# --- settings ------------------------------------------------------------------------------------


def enabled() -> bool:
    return os.environ.get("ROUH_RELAY", "").strip().lower() not in ("0", "false", "no", "off")


def service_url() -> str:
    url = os.environ.get("ROUH_RELAY_URL", "").strip() or DEFAULT_URL
    return url if url.endswith("/") else url + "/"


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


# --- on and off ----------------------------------------------------------------------------------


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
#: The claim at birth while it is on its way (`relay_claim.claim_soon`).
_CLAIMING: threading.Thread | None = None
#: The thread following a change of the name (`relay_renaming._watch_rename_soon`).
_RENAME_THREAD: threading.Thread | None = None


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


# The parts are modules of their own. Each reads what it needs of this one, and of the others, here and at
# the moment of use, so a name set on `relay` is the one every part goes by. They are imported at the
# bottom, once everything above is defined.
from .relay_addresses import (  # noqa: E402, F401
    DEFAULT_DOMAIN, DEFAULT_OLD_DOMAINS, MARK_HEADER, LOCAL_ONLY, domain, domains, on_relay_domain,
    is_address, label_for, hostname, hostnames, origin, preferred_address, share_address, backup_address,
    address, current_host, retired_host, allow_host, through, local_only)
from .relay_certs import (  # noqa: E402, F401
    CHALLENGE_PATH, _tls_dir, cert_paths, _cert_names, has_cert, cert_covers_all, CHALLENGES,
    challenge_answer, _renew_at, needs_cert, get_cert, _http_port, answers_on_port_80)
from .relay_checks import (  # noqa: E402, F401
    UNREACHABLE_AFTER, HEAL_AFTER, HEAL_GAP, ADDRESS_MISSES, check_from_outside,
    check_chosen_from_outside, watch_address, reachable, unreachable_words, _tell_owner)
from .relay_claim import (  # noqa: E402, F401
    TIMEOUT, _identity, _version, _signed, _said, _signed_post, claim, on_old_domain, move_over,
    _repoint_peers, claim_soon, claim_waited, _what_land_holds, usage)
from .relay_frpc import (  # noqa: E402, F401
    _build, frpc_path, _toml, frpc_config, _ends_with_rouh, _free_port, _ANSI, _FRPC_LINE, _span,
    frpc_problems)
from .relay_names import (  # noqa: E402, F401
    NAME_TIMEOUT, NAME_SHAPE, plain_name, _shape_problem, name_free, names_elsewhere, _held_by,
    _NAME_LOCK, NAME_PATIENCE, NAME_SLOW, NAME_RETRY, NAME_FRESH, PROBE_MISSES, choose_name, retry_name,
    name_progress, _name_waits_on, _name_detail, _fresh_choice, address_letter, RESYNC_EVERY,
    RESYNC_FAILING, RESYNC_MOVING, MOVING_FOR, resync_name)
from .relay_renaming import (  # noqa: E402, F401
    CHANGES_ALLOWED, CHANGES_DAYS, CHANGES_WINDOW, NAME_HELD_DAYS, RENAME_LOOK, RENAME_SHOWN,
    changes_made, LAND_REFUSED_FOR, changes_left, _when, _count_change, _tell_land_live, _too_many,
    _keep_land_changes, change_name, _rename_end, rename_seen, _roll_back, _watch_rename,
    _watch_rename_soon, rename_status)
from .relay_signin import (  # noqa: E402, F401
    SIGNIN_SECONDS, SIGNIN_PATH, _CODES, signin_link, HOP_PATH, HOP_SECONDS, HOP_COOKIE, HOP_AGAIN,
    _host_of, own_addresses, own_origin, here_origin, hop_chain, hop_code, take_signin, birth_qr)
from .relay_state import (  # noqa: E402, F401
    _LOCK, folder, _state_file, _READ, _stamp, read, _write, _change, _box, _open)
from .relay_status import (  # noqa: E402, F401
    removed_words, off_words, _safe, _link_url, _independent, status)
from .relay_supervisor import (  # noqa: E402, F401
    MOVE_GAP, LOOK_EVERY, CHECK_EVERY, USAGE_EVERY, RENEW_LOOK_EVERY, Supervisor)

#: The one supervisor of this process.
SUPERVISOR = Supervisor()
