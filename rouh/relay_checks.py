"""The address looked at from outside, the way a visitor comes: the born name's check, the chosen name's,
and the watch on the one people are sent (`watch_address`), which has this Rouh heal its side and tells
its owner when the address stops answering and when it answers again. `reachable` and
`unreachable_words` are what the rest of Rouh says of it.
"""
from __future__ import annotations

import contextlib
import logging
import os
import time

log = logging.getLogger("rouh.relay")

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
#: How long the address must have been away, with this Rouh trying to mend its line all the while, before its
#: owner is told: Rouh repairing something of its own calls nobody until it cannot (31 December 2026).
TOLD_AFTER = 3600.0


def check_from_outside() -> bool:
    """Whether the address answers as this Rouh, over the internet and through the relay, locked
    with a certificate a phone trusts."""
    import httpx

    held = relay.read()
    url = relay.address(held)
    if not url or not relay.has_cert(held):
        return False
    verify = os.environ.get("ROUH_RELAY_CHECK_CA", "").strip() or True
    try:
        got = httpx.get(url + "/healthz", timeout=relay.TIMEOUT, verify=verify)
        ok = got.status_code == 200 and b'"ok"' in got.content
        said = "" if ok else f"the address answered {got.status_code}"
    except httpx.HTTPError as exc:
        ok, said = False, f"the address did not answer from outside ({type(exc).__name__})"
    relay._change(checked_at=time.time(), checked_ok=ok, check_error=said or None)
    return ok


def check_chosen_from_outside(held: dict | None = None) -> bool:
    """Whether the owner's own name answers as this Rouh over https from outside, with a certificate
    a phone trusts; kept as ``chosen_ok_at`` (`name_progress` reads it)."""
    import httpx

    held = relay.read() if held is None else held
    chosen = str(held.get("chosen") or "")
    if not chosen or chosen not in relay._cert_names(held):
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
        relay._change(chosen_ok_at=time.time(), name_said=None)
        log.info("relay: %s answers from outside", chosen)
        claimed = float(held.get("chosen_claimed_at") or 0)
        if claimed and float(relay.read().get("chosen_counted_at") or 0) != claimed:
            # The first time this choice works: now it is a change (`_count_change`).
            relay._change(chosen_counted_at=claimed)
            relay._count_change(time.time(), chosen.split(".")[0])
    else:
        relay._change(name_said=said)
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
    held = relay.read() if held is None else held
    now = time.time() if now is None else now
    host = relay.current_host(held)
    if not host or (held.get("rename") or {}).get("state") == "working":
        return ""
    if host == str(held.get("hostname") or ""):
        ok = born_ok
        said = "" if ok else str(relay.read().get("check_error") or "")
    else:
        ok = relay.check_chosen_from_outside(held)
        said = "" if ok else str(relay.read().get("name_said") or "")
        if not ok:
            # Your Rouh's URL card says the check it reads (`status`, "checked"): the address that
            # was sent, not the born one behind it, which may still answer.
            relay._change(checked_at=now, checked_ok=False, check_error=f"https://{host} did not answer from outside")
    told = str(held.get("address_told") or "")
    if ok:
        if held.get("address_misses") or told:
            relay._change(address_misses=None, address_down_since=None, address_told=None, relay_fault=None)
        if told == host:
            healed = float(held.get("healed_at") or 0)
            relay._tell_owner(f"Your Rouh's address answers again: https://{host}",
                              "Links you sent on it open again."
                              + (" Rouh restarted its line to the relay to get there." if healed > float(held.get("address_down_since") or now) else ""),
                              key=f"relay-address-back:{host}:{int(now)}", over=f"relay-address-down:{host}:")
            return "back"
        return "ok"
    misses = int(held.get("address_misses") or 0) + 1
    since = float(held.get("address_down_since") or now)
    # Whether the relay itself is down for everyone: then it is plainly nobody's fault here.
    fault = ""
    with contextlib.suppress(Exception):
        from . import relay_watch

        fault = relay_watch.relay_down_for_everyone()
    relay._change(address_misses=misses, address_down_since=since, relay_fault=fault or None)
    # Healed even when the relay's own address fails too: from inside, that can as well be this
    # computer's way out (Maria's Mac, 10 December 2026: the Linux machine lost its network).
    heal = misses >= relay.HEAL_AFTER and now - float(held.get("healed_at") or 0) >= relay.HEAL_GAP
    if misses < relay.ADDRESS_MISSES or told == host or now - since < TOLD_AFTER:
        return "heal" if heal else "missed"
    relay._change(address_told=host)
    why = (f"From here the relay's own address does not answer either ({fault}): either the relay is "
           f"down, or this computer's way to the internet is. Neither is something you did."
           if fault else
           "Rouh is running; it is the way in from outside that fails, and that is not something you did.")
    body = (f"https://{host} has not answered from outside since {relay._when(since).removeprefix('on ')}, so connect links, shares "
            f"and live spaces on it do not open. {why} You need not do anything: Rouh keeps trying, restarts "
            f"its line to the relay by itself, and this notification clears when it answers again.")
    relay._tell_owner("Your Rouh's address can't be reached right now", body,
                      key=f"relay-address-down:{host}:{int(since)}", details=said, phone=True)
    log.warning("relay: %s has not answered from outside %s times (%s)", host, misses, said)
    return "heal" if heal else "told"


def reachable(held: dict | None = None, now: float | None = None) -> bool:
    """Whether this Rouh's address can be opened from outside right now, as far as the checks from
    outside know: on, connected, with a certificate, and the address people are sent not missed
    `UNREACHABLE_AFTER` times in a row. Before the first check after a start it is the line's word."""
    held = relay.read() if held is None else held
    if not held.get("on") or not relay.has_cert(held) or relay.SUPERVISOR.snapshot()["state"] != "connected":
        return False
    return int(held.get("address_misses") or 0) < relay.UNREACHABLE_AFTER


def unreachable_words(held: dict | None = None) -> str:
    """What a person is told while the address can't be reached: plain, and never their fault."""
    held = relay.read() if held is None else held
    if held.get("relay_fault"):
        return ("Can't be reached from outside right now: from here the relay doesn't answer either, so "
                "either the relay or this computer's way to the internet is down. It's not something you did. "
                "Rouh keeps trying by itself.")
    return ("Can't be reached from outside right now. Rouh is running here; it's the way in from outside that "
            "fails, and it's not something you did. Rouh keeps trying by itself.")


def _tell_owner(title: str, body: str, *, key: str, details: str = "", phone: bool = False,
                over: str = "") -> None:
    """One notice to this Rouh's owner, with Your Rouh to open, and on the phone too when ``phone``;
    never a reason for the watch to stop. ``over`` starts the key of the ones this one ends: they are read,
    and this one is kept as read."""
    try:
        from . import notice_weight, notices, runtime

        user = relay.owner()
        who = runtime.tenancy.current(user) if user is not None else None
        if who is not None:
            if over:
                notice_weight.settle_keys(who, over)
            notices.post(who, title=title, body=body, details=details, link="/anatomy/your-rouh/this-rouh",
                         link_label="Open Your Rouh", kind="rouh", key=key,
                         phone_text=f"{title}. {body}" if phone else "",
                         weight=notice_weight.ACTIVITY if over else "")
    except Exception:  # noqa: BLE001 - the watch goes on; the log keeps what happened
        log.exception("relay: could not tell the owner about the address")


# Imported last: `relay` imports this module at its own bottom, so either loads first. Every name of the
# relay's is read there at the moment of use, so one set on `relay` is the one used here.
from . import relay  # noqa: E402
