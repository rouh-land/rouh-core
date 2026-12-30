"""Asking rouh.land: every request to the relay's service, signed with this Rouh's daily key.

The claim that gives a Rouh its address and its pass (`claim`, at birth in a thread of its own by
`claim_soon`), moving an address off a domain the relay served before (`move_over`), any other signed
request (`_signed_post`), what rouh.land holds for this Rouh now, and the month's traffic (`usage`).
`PROTOCOL.md`, "The relay: a Rouh's phone address", is the wire.
"""
from __future__ import annotations

import json
import logging
import secrets
import threading
import time
from urllib.parse import urljoin, urlsplit

log = logging.getLogger("rouh.relay")

TIMEOUT = 20.0


def _identity(user):
    from . import birth

    me = birth.identity(str(user.org_id))
    if me is None:
        raise _relay.Refused("This Rouh is not born yet, so it has no name to ask an address for.")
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


def _signed_post(rest: str, payload: dict, user=None, timeout: float = TIMEOUT):
    """A request to the relay's service signed with this Rouh's daily key, as the claim is."""
    import httpx

    user = user or _relay.owner()
    if user is None:
        raise _relay.Refused("This Rouh has no owner yet.")
    if _relay.chose_connected(user) is not True:
        raise _relay.Refused("This Rouh is on its own: it asks nobody for anything.")
    me, _row = _relay._identity(user)
    url = urljoin(_relay.service_url(), rest)
    body = json.dumps({"v": 1, "public_key": me["public"], **payload}, separators=(",", ":"),
                      sort_keys=True).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Rouh relay",
               **_relay._signed(me["seed"], "POST", url, body)}
    try:
        got = httpx.post(url, content=body, headers=headers, timeout=timeout)
    except httpx.HTTPError as exc:
        raise _relay.Unreached(f"{urlsplit(url).hostname} could not be reached ({type(exc).__name__}). Try again in a moment.") from None
    try:
        answer = got.json() or {}
    except ValueError:
        answer = {}
    if isinstance(answer, dict):
        _relay._keep_land_changes(answer, refused=got.status_code >= 400 and _relay._too_many(_relay._said(got)))
    if got.status_code >= 400:
        raise (_relay.NotThere if got.status_code in (404, 405) else _relay.Refused)(
            _relay._said(got) or f"{urlsplit(url).hostname} answered {got.status_code}.")
    return answer if isinstance(answer, dict) else {}


def claim(user=None, *, rotate: bool = False) -> dict:
    """Ask the relay for this Rouh's address and its credentials; kept here, the secrets sealed."""
    import httpx

    if not _relay.enabled():
        raise _relay.Refused("This installation has no relay (ROUH_RELAY=0).")
    user = user or _relay.owner()
    if user is None:
        from . import hosted

        # A hosted Rouh asks for its address before its owner is made: it is how they reach it.
        if not hosted.before_owner():
            raise _relay.Refused("This Rouh has no owner yet.")
        user = hosted.stand_in()
    if not getattr(user, "hosted_stand_in", False) and _relay.chose_connected(user) is False:
        raise _relay.Refused("This Rouh is on its own: it asks nobody for an address.")
    from . import version_report

    me, row = _relay._identity(user)
    chosen_before = _relay.read().get("chosen_at")
    url = urljoin(_relay.service_url(), "claim")
    payload = {"v": 1, "public_key": me["public"], "name": me["name"], "tag": me["tag"],
               "birth": row.birth_statement, "changes": row.key_changes or [],
               "owner_email": (user.email or "").strip(), "rouh_version": _relay._version() if version_report.on(str(user.org_id)) else ""}
    if rotate:
        payload["rotate"] = True
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Rouh relay",
               **_relay._signed(me["seed"], "POST", url, body)}
    try:
        got = httpx.post(url, content=body, headers=headers, timeout=_relay.TIMEOUT)
    except httpx.HTTPError as exc:
        _relay._change(claim_error=f"{urlsplit(url).hostname} could not be reached ({type(exc).__name__}).",
                       claim_tried_at=time.time())
        raise _relay.Refused(f"The relay at {urlsplit(url).hostname} could not be reached. It is asked again by itself.") from None
    if got.status_code >= 400:
        said = _relay._said(got) or f"it answered {got.status_code}"
        _relay._change(claim_error=said, claim_tried_at=time.time())
        raise _relay.Refused(f"The relay said no: {said}")
    try:
        answer = got.json()
    except ValueError:
        answer = {}
    state = answer.get("state")
    if state == "pending":
        said = " ".join(str(answer.get("said") or "The relay has not given the address yet.").split())[:300]
        _relay._change(pending={"said": said, "retry_after": int(answer.get("retry_after") or 60), "at": time.time()},
                       claim_error=None, claim_tried_at=time.time())
        return {"state": "pending", "said": said}
    relay = answer.get("relay") or {}
    host = str(answer.get("hostname") or "").strip().lower().rstrip(".")
    user_name = str(relay.get("user") or relay.get("label") or "")
    # The pass frps's Login and NewProxy checks hold this Rouh to (metadatas.token).
    token = str(relay.get("token") or relay.get("pass") or relay.get("secret") or "")
    needed = (host, relay.get("server_addr"), relay.get("server_port"), user_name, token)
    if state != "granted" or not all(needed):
        _relay._change(claim_error="the relay's answer was not one this Rouh understands", claim_tried_at=time.time())
        raise _relay.Refused("The relay's answer was not one this Rouh understands, so nothing was kept.")
    _relay._keep_land_changes(answer)
    chosen = str(answer.get("chosen") or "").strip().lower().rstrip(".")
    aliases = [str(a).strip().lower().rstrip(".") for a in answer.get("aliases") or [] if str(a).strip()]
    with _relay._LOCK:
        names = {"chosen": chosen or None, "aliases": [a for a in aliases if a != host] or None}
        if _relay.read().get("chosen_at") != chosen_before:
            # A name was chosen here while this claim was on its way: its answer may be from before that.
            names = {}
        held = _relay._change(
            hostname=host, https_port=int(answer.get("https_port") or 443), **names,
            server_addr=str(relay["server_addr"]), server_port=int(relay["server_port"]), user=user_name,
            server_name=str(relay.get("server_name") or "") or None, ca=str(relay.get("ca") or "") or None,
            auth_token=_relay._box().seal(str(relay.get("auth_token") or "")), secret=_relay._box().seal(token),
            limit_bytes=int(answer.get("limit_bytes") or 0) or None, usage_url=str(answer.get("usage_url") or "") or None,
            public_key=me["public"], claimed_at=time.time(), pending=None, claim_error=None,
            mark=_relay.read().get("mark") or secrets.token_urlsafe(24))
    _relay.allow_host()
    log.info("relay: %s claimed %s", me["name"], host)
    try:
        _relay.open_by_itself(user)
    except Exception:  # noqa: BLE001 - opened again at the next start
        log.exception("relay: the address could not be opened after the claim")
    return {"state": "granted", "address": _relay.address(held)}


def on_old_domain(held: dict | None = None) -> bool:
    """Whether this Rouh's born address is on a domain other than the relay's: rouh.page, from before
    11 December 2026."""
    held = _relay.read() if held is None else held
    host = str(held.get("hostname") or "")
    return bool(host) and not host.endswith("." + _relay.domain())


def move_over(user=None) -> bool:
    """Move this Rouh's address onto the relay's domain (rouh.page to rouh.is, 11 December 2026): ask
    rouh.land again, which answers with the same label and chosen name on the new domain. True when it
    moved; then frpc is to start again with the new names, and a certificate for them is got, as for a
    newborn address. Nothing changes while rouh.land still answers with the old domain, or while a change
    of name is on its way. The Rouhs it is linked with are looked for on the new domain too
    (`_repoint_peers`), as every Rouh moves the same way, and the owner is told the new address once."""
    held = _relay.read()
    if not _relay.on_old_domain(held) or (held.get("rename") or {}).get("state") == "working":
        return False
    was, was_host = _relay.hostnames(held), str(held.get("hostname") or "")
    _relay._change(move_tried_at=time.time())
    try:
        _relay.claim(user)
    except _relay.Refused as exc:
        log.info("relay: could not move off %s yet: %s", was_host, exc)
        return False
    now = _relay.read()
    if now.get("hostname") == was_host or _relay.on_old_domain(now):
        return False
    _relay._change(moved_from=was, moved_at=time.time())
    log.warning("relay: the address moved from %s to %s", ", ".join(was), ", ".join(_relay.hostnames(now)))
    try:
        _relay._repoint_peers()
    except Exception:  # noqa: BLE001 - a peer's address is found again when it next says hello
        log.exception("relay: the linked Rouhs' addresses could not be moved over")
    # The address to use first, then what to do about old links. The page it opens lists the backup address.
    born, chosen = str(now.get("hostname") or ""), str(now.get("chosen") or "")
    old_domain = was_host.split(".", 1)[1] if "." in was_host else "old"
    _relay._tell_owner("Your Rouh has a new address",
                       f"{chosen or born} is the one to use from now on. Links on its old {old_domain} address no longer "
                       f"work: send a new one to anyone who still needs it.",
                       key=f"relay-moved:{now.get('hostname')}", phone=True)
    return True


def _repoint_peers() -> int:
    """The Rouhs this one is linked with, found at their addresses on the relay's domain: every Rouh
    on the relay moves off the old domains the same way, so an address there is where it is now."""
    from rouh.models import LinkPeer, LinkSpace

    new = _relay.domain()
    old = [d for d in _relay.domains() if d != new]
    moved = 0
    for model, field in ((LinkPeer, "address"), (LinkSpace, "holder_address")):
        # bounded: a row for each Rouh this one is linked with, and one for each space they share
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


def claim_soon(user) -> None:
    """The claim at birth, in a thread of its own, so the first run's screens never wait for it;
    then the address is opened, granted or not (the supervisor asks again until it is)."""
    def go():
        try:
            _relay.claim(user)
        except _relay.Refused as exc:
            log.info("relay: no address at birth yet: %s", exc)
        except Exception:  # noqa: BLE001 - asked again by the supervisor or the Settings page
            log.exception("relay: the claim at birth failed")
        try:
            _relay.open_by_itself(user)
        except Exception:  # noqa: BLE001 - tried again at the next start
            log.exception("relay: the address could not be opened at birth")
        finally:
            from django.db import connection

            connection.close()

    _relay._CLAIMING = threading.Thread(target=go, name="relay-claim", daemon=True)
    _relay._CLAIMING.start()


def claim_waited(most: float) -> None:
    """Wait up to ``most`` seconds for the claim at birth, if one is on its way."""
    thread = _relay._CLAIMING
    if thread is not None and thread.is_alive():
        thread.join(most)


def _what_land_holds(user=None) -> dict | None:
    """What rouh.land holds for this Rouh now ({chosen, aliases, ...}, as a claim answers), kept
    here; None when it could not be asked."""
    try:
        _relay.claim(user)
    except _relay.Refused as exc:
        log.info("relay: could not ask rouh.land which name it holds: %s", exc)
        return None
    held = _relay.read()
    return {"chosen": held.get("chosen") or "", "aliases": held.get("aliases") or [], "hostname": held.get("hostname")}


def usage() -> dict | None:
    """This month's traffic as the relay counts it, or None when it says nothing."""
    import httpx

    held = _relay.read()
    url = held.get("usage_url") or ""
    user = _relay.owner()
    if not url or user is None:
        return None
    try:
        me, _ = _relay._identity(user)
    except _relay.Refused:
        return None
    headers = {"Accept": "application/json", "User-Agent": "Rouh relay", "X-Rouh-Key": me["public"],
               **_relay._signed(me["seed"], "GET", url, b"")}
    try:
        got = httpx.get(url, headers=headers, timeout=_relay.TIMEOUT)
        answer = got.json() if got.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        answer = None
    if not isinstance(answer, dict) or "bytes" not in answer:
        return None
    out = {"month": str(answer.get("month") or ""), "bytes": int(answer.get("bytes") or 0),
           "limit_bytes": int(answer.get("limit_bytes") or held.get("limit_bytes") or 0),
           "slowed": bool(answer.get("slowed")), "at": time.time()}
    _relay._change(usage=out)
    return out


# Imported last: `relay` imports this module at its own bottom, so either loads first. Every name of the
# relay's is read there at the moment of use, so one set on `relay` is the one used here.
from . import relay as _relay  # noqa: E402
