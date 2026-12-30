"""What Settings, Your Rouh's card and the born screen read of the phone address (`status`): the real
state, the addresses, the change on its way, the certificate, the last check and the traffic, with the
sentences said while the address is off or the Rouh was removed from its rouh.land account.
"""
from __future__ import annotations

from urllib.parse import urlsplit


def removed_words(held: dict | None = None) -> str:
    """rouh.land's sentence when this Rouh's owner removed it from their account there, else "" (its
    address is off at the relay until they bring it back)."""
    said = str((relay.read() if held is None else held).get("claim_error") or "")
    return said if "was removed from its rouh.land account" in said else ""


def off_words(held: dict | None = None) -> str:
    """What is said while the owner's address is turned off, plainly: by whom, when, and the way back."""
    held = relay.read() if held is None else held
    if held.get("on") or not held.get("hostname"):
        return ""
    who, at = str(held.get("off_by") or ""), float(held.get("off_at") or 0)
    when = f" {relay._when(at)}" if at else ""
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
    held = relay.read()
    on = bool(held.get("on"))
    snap = relay.SUPERVISOR.snapshot()
    state = snap["state"] if on else "off"
    if on and state == "off":
        state = "connecting"
    usage_held = held.get("usage") or None
    said = snap["said"] if on else ""
    can_reach = relay.reachable(held)
    if state == "connected" and not can_reach:
        # The line is up as far as frpc knows, but the address does not open from outside: never
        # "connected" then (Maria's Mac, 10 December 2026).
        state, said = "unreachable", relay.unreachable_words(held)
    return {
        "relay": relay.enabled(),
        "connected_choice": relay.chose_connected(),
        "independent": relay._independent(),
        "address": relay.address(held),
        "hostname": held.get("hostname") or "",
        "chosen": held.get("chosen") or "",
        "addresses": relay.hostnames(held),
        "preferred": relay.preferred_address(held),
        "current": relay.current_host(held),
        "rename": relay.rename_status(held),
        # Where every link this Rouh makes points: its current address (`share_address`), and the born
        # one, kept for backup and emergency access only, while a chosen name is the address.
        "share": relay.share_address(held),
        "backup": relay.backup_address(held),
        "changes": relay.changes_left(held),
        "domain": relay.domain(),
        "service": urlsplit(relay.service_url()).hostname or "",
        # Where the owner of a Rouh never asked signs in to link it (Rouh profile's own link).
        "account_url": relay._link_url(),
        "account": relay._safe(relay.in_account),
        "on": on,
        "state": state,
        "said": said,
        "since": snap["since"] if on else 0,
        "reachable": can_reach,
        "off": {"at": held.get("off_at") or 0, "by": held.get("off_by") or "", "where": held.get("off_from") or "",
                "said": relay.off_words(held)} if not on and held.get("hostname") else None,
        "relay_fault": held.get("relay_fault") or "",
        "healed": {"at": held.get("healed_at") or 0, "why": held.get("healed_why") or ""}
        if held.get("healed_at") else None,
        "pending": (held.get("pending") or {}).get("said") or "",
        "claim_error": held.get("claim_error") or "",
        "removed": relay.removed_words(held),
        "certificate": {"until": held.get("cert_until") or 0, "error": held.get("cert_error") or ""}
        if held.get("hostname") else None,
        "checked": {"at": held.get("checked_at") or 0, "ok": bool(held.get("checked_ok")),
                    "error": held.get("check_error") or ""} if held.get("checked_at") else None,
        "usage": usage_held,
        "limit_bytes": (usage_held or {}).get("limit_bytes") or held.get("limit_bytes") or 0,
    }


# Imported last: `relay` imports this module at its own bottom, so either loads first. Every name of the
# relay's is read there at the moment of use, so one set on `relay` is the one used here.
from . import relay  # noqa: E402
