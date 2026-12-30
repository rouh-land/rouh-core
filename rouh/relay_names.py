"""A name of the owner's own beside the born one (task 140, step 140-13): whether it is free, taking it
(`choose_name`), trying again, how far its setting up has got (`name_progress`), and finding a name
rouh.land holds for this Rouh that is not held here (`resync_name`).

Changing it later from Your Rouh's card, with the count of changes, is `rouh/relay_renaming.py`.
"""
from __future__ import annotations

import contextlib
import logging
import threading
import time
from urllib.parse import urljoin, urlsplit

log = logging.getLogger("rouh.relay")

#: A name taken on rouh.land is waited for longer than other requests: on 21 December 2026 a Rouh gave
#: up on one that rouh.land went on to take, and never learned it had (`choose_name`).
NAME_TIMEOUT = 45.0
#: The shape rouh.land takes; rouh.land is the judge of everything else (taken, kept, brand names).
NAME_SHAPE = "Use 3 to 30 letters, digits or dashes."


def plain_name(text: str) -> str:
    """What the owner typed, as an address's first part: "Petar P" -> petar-p; a whole address
    typed (petar.rouh.is, or on a domain the relay served before) is cut to its first part."""
    text = str(text or "").strip().lower()
    for d in relay.domains():
        if text.endswith("." + d):
            text = text[: -len(d) - 1]
            break
    text = text.replace("_", "-").replace(" ", "-")
    return "".join(c for c in text if c.isalnum() or c == "-")[:40]


def _shape_problem(name: str) -> str:
    import re

    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{1,28}[a-z0-9])", name or "") or "--" in name or name.isdigit():
        return relay.NAME_SHAPE
    return ""


def name_free(text: str) -> dict:
    """Whether a name is free on the relay's domain, as rouh.land says; this Rouh's own chosen
    name is "yours". Only a Connected Rouh asks (the API checks before calling).

    Asked signed, so rouh.land knows whose account asks: a name another of the owner's own Rouhs
    has comes with ``held_by`` ({name, tag, seen, address, move}), and `move` is the page there that
    moves it here. From then on rouh.land is asked often for a while (`Supervisor.move_soon`), so
    the name is set up here soon after it is moved."""
    import httpx

    name = relay.plain_name(text)
    held = relay.read()
    out = {"name": name, "address": f"{name}.{relay.domain()}" if name else ""}
    bad = relay._shape_problem(name)
    if bad:
        return {**out, "available": False, "why": bad}
    if f"{name}.{relay.domain()}" in (held.get("chosen") or "", held.get("hostname") or ""):
        return {**out, "available": True, "yours": True, "why": ""}
    try:
        answer = relay._signed_post("name/look", {"name": name})
    except relay.Unreached:
        raise
    except relay.NotThere:
        answer = None
    if answer is not None:
        if answer.get("yours"):
            # Moved here on rouh.land a moment ago: set up now, not at the next look.
            relay.SUPERVISOR.move_soon(name)
            if relay.resync_name():
                relay.SUPERVISOR.restart_wanted = relay.SUPERVISOR.cert_now = True
            return {**out, "available": True, "yours": True, "why": ""}
        who = relay._held_by(answer.get("held_by"))
        if who:
            relay.SUPERVISOR.move_soon(name)
        return {**out, "available": bool(answer.get("available")), "why": str(answer.get("why") or ""),
                **({"held_by": who} if who else {})}
    url = urljoin(relay.service_url(), "name")
    try:
        got = httpx.get(url, params={"name": name}, timeout=relay.TIMEOUT,
                        headers={"Accept": "application/json", "User-Agent": "Rouh relay"})
    except httpx.HTTPError as exc:
        raise relay.Refused(f"{urlsplit(url).hostname} could not be reached ({type(exc).__name__}). Try again in a moment.") from None
    if got.status_code >= 400:
        raise relay.Refused(relay._said(got) or f"{urlsplit(url).hostname} answered {got.status_code}.")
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
    if relay.read().get("chosen"):
        return []
    try:
        got = relay._signed_post("names", {}).get("names")
    except relay.Refused:
        return []
    out = []
    for n in got if isinstance(got, list) else []:
        name = relay.plain_name(str(n.get("name") or "")) if isinstance(n, dict) else ""
        who = relay._held_by({**n, "name": n.get("rouh")}) if name else {}
        if who and who["move"]:
            out.append({**who, "rouh": who["name"], "name": name, "host": f"{name}.{relay.domain()}"})
    return out[:20]


def _held_by(got) -> dict:
    """Which of the owner's own Rouhs has a name, as rouh.land says it; {} for anything else. The link
    is kept only when it goes to rouh.land itself."""
    if not isinstance(got, dict) or not got.get("name"):
        return {}
    move, land = urlsplit(str(got.get("move") or "")), urlsplit(relay.service_url())
    return {"name": str(got["name"])[:80], "tag": str(got.get("tag") or "")[:8], "seen": int(got.get("seen") or 0),
            "address": str(got.get("address") or "")[:120],
            "move": move.geturl() if (move.scheme, move.netloc) == (land.scheme, land.netloc) else ""}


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


def choose_name(text: str, user=None) -> dict:
    """Take a name of the owner's own (petar.rouh.is) beside the born one, or give it back with
    "". rouh.land checks and keeps it; this Rouh then answers on both, gets one certificate for
    both, and opens the chosen one from then on. The born name keeps working for good.

    The name it already has is not asked of rouh.land again: that is Try again, which starts the
    setting up over at once (`retry_name`). `name_progress` says how far it has got."""
    name = relay.plain_name(text)
    if name:
        bad = relay._shape_problem(name)
        if bad:
            raise relay.Refused(bad)
    if not relay._NAME_LOCK.acquire(blocking=False):
        raise relay.Busy("Your address is already being set up.")
    try:
        held = relay.read()
        if name and str(held.get("chosen") or "") == f"{name}.{relay.domain()}":
            return relay.retry_name()
        had = str(held.get("chosen") or "")
        try:
            answer = relay._signed_post("name", {"name": name}, user, timeout=relay.NAME_TIMEOUT)
        except relay.Unreached:
            # rouh.land may have taken it all the same, after this Rouh stopped waiting (21 December
            # 2026: a name taken there and never here, so it never came up, and counted). What rouh.land
            # holds is read back with a claim, whose answer names the chosen name, and kept.
            answer = relay._what_land_holds(user)
            if answer is None:
                raise relay.Refused("rouh.land did not answer in time, and Rouh could not ask it again. "
                                    "Rouh checks by itself in a few minutes which name rouh.land holds; "
                                    "you can try again then.") from None
            if str(answer.get("chosen") or "").split(".")[0] != name:
                raise relay.Refused("rouh.land did not answer in time, and it has not taken the name. "
                                    "Nothing changed: try again.") from None
            log.warning("relay: rouh.land took %s although its answer did not arrive in time", name or "the born name")
        chosen = str(answer.get("chosen") or "").strip().lower().rstrip(".")
        aliases = [str(a).strip().lower().rstrip(".") for a in answer.get("aliases") or [] if str(a).strip()]
        host = relay.read().get("hostname") or str(answer.get("hostname") or "").strip().lower()
        now = time.time()
        relay._change(chosen=chosen or None, aliases=[a for a in aliases if a != host] or None, chosen_at=now,
                      chosen_claimed_at=now if chosen else None, chosen_ok_at=None, name_said=None)
        if not chosen and had:
            # Back to the born name only: that works at once, so it is a change made now.
            relay._count_change(now, "")
        relay.allow_host()
        relay.SUPERVISOR.restart_wanted = True
        relay.SUPERVISOR.cert_now = True
        log.info("relay: the owner's own address is now %s", chosen or "none (the born one only)")
        with contextlib.suppress(Exception):
            relay.open_by_itself(user)
        return {"chosen": chosen, "addresses": relay.hostnames()}
    finally:
        relay._NAME_LOCK.release()


def retry_name() -> dict:
    """Try again: the chosen name's setting up starts over now (frpc again, its certificate asked
    for at once), and the screen's three minutes start again."""
    held = relay.read()
    if not held.get("chosen"):
        # The screen waits on a name this Rouh does not hold (23 December 2026): rouh.land knows it.
        if relay._what_land_holds() is None:
            raise relay.Refused("rouh.land could not be asked which name is yours just now. Try again in a moment.")
        held = relay.read()
        if not held.get("chosen"):
            raise relay.Refused("rouh.land has no name for this Rouh yet, so there is nothing to set up. Choose it again.")
        relay._change(chosen_claimed_at=time.time())
    relay._change(chosen_at=time.time(), chosen_ok_at=None, name_said=None)
    relay.SUPERVISOR.restart_wanted = True
    relay.SUPERVISOR.cert_now = True
    log.info("relay: setting up %s again, as asked", held["chosen"])
    with contextlib.suppress(Exception):
        relay.open_by_itself()
    return {"chosen": str(held["chosen"]), "addresses": relay.hostnames()}


def name_progress(held: dict | None = None, now: float | None = None) -> dict:
    """How far the owner's own name has got, for the screen that waits on it (Rouh for Mac's
    address page): ``none``, ``working`` (with one plain line), ``ready`` (its certificate covers it
    and it answered from outside as this Rouh) or ``failed`` (not ready after `NAME_PATIENCE`;
    the supervisor still goes on trying). ``detail`` is the technical part, for Show details only."""
    held = relay.read() if held is None else held
    now = time.time() if now is None else now
    chosen = str(held.get("chosen") or "")
    if not chosen:
        return {"state": "none", "name": "", "said": "", "detail": ""}
    since = float(held.get("chosen_at") or 0)
    url = relay.origin(chosen, held)
    out = {"name": chosen, "address": url, "since": since, "until": since + relay.NAME_PATIENCE,
           "detail": relay._name_detail(held)}
    if chosen in relay._cert_names(held) and float(held.get("chosen_ok_at") or 0) >= since:
        return {**out, "state": "ready", "said": f"{chosen} is ready.", "detail": ""}
    if held.get("on") is False:  # turned off by its owner; missing only means nobody chose yet
        return {**out, "state": "failed",
                "said": f"{chosen} is yours, but this Rouh's address is turned off, so it can't open yet. "
                        "Turn it on in Rouh, under Your Rouh."}
    if now - since > relay.NAME_PATIENCE:
        return {**out, "state": "failed",
                "said": f"{chosen} is yours, but it isn't working yet: {relay._name_waits_on(held)}. "
                        "Rouh keeps trying; press Try Again to start over."}
    if now - since > relay.NAME_SLOW:
        return {**out, "state": "working",
                "said": f"This is taking longer than usual: {relay._name_waits_on(held)}. Rouh keeps trying."}
    return {**out, "state": "working", "said": "Setting up your address… this can take a minute."}


def _name_waits_on(held: dict) -> str:
    """The one thing a chosen name is still waiting for, in plain words."""
    if held.get("chosen") in relay._cert_names(held):
        return "it doesn't open from the internet yet"
    if not relay.SUPERVISOR.carried_up:
        return f"this Rouh has no connection to {relay.domain()} right now"
    if float(held.get("name_routed_at") or 0) >= float(held.get("chosen_at") or 0):
        return "its security certificate hasn't come yet"
    return f"{relay.domain()} doesn't send it to this Rouh yet"


def _name_detail(held: dict) -> str:
    """The technical account of a chosen name's setting up: what the supervisor is doing and the
    last thing that went wrong."""
    parts = []
    if held.get("name_said"):
        parts.append(str(held["name_said"]))
    snap = relay.SUPERVISOR.snapshot()
    if held.get("on") and snap.get("said"):
        parts.append(f"Relay: {snap['state']}, {snap['said']}")
    elif not held.get("on"):
        parts.append("The address is turned off on this Rouh.")
    if held.get("cert_error"):
        parts.append(f"Last certificate try: {held['cert_error']}")
    return " ".join(" ".join(parts).split())[:600]


def _fresh_choice(held: dict, now: float) -> bool:
    """A name chosen a moment ago whose certificate has not come yet: asked for again soon."""
    chosen = str(held.get("chosen") or "")
    return bool(chosen) and chosen not in relay._cert_names(held) and now - float(held.get("chosen_at") or 0) < relay.NAME_FRESH


def address_letter(user=None, welcome: dict | None = None) -> dict:
    """Email it to me: rouh.land emails the owner's account this Rouh's addresses. With `welcome`
    ({nickname, birthday}), the born screen's letter instead (Petar, 8 December 2026): the name,
    nickname, ID, birthday and access URL. A rouh.land from before it sends the plain address letter."""
    answer = relay._signed_post("address-letter", {"welcome": welcome} if welcome is not None else {}, user)
    return {"sent_to": str(answer.get("sent_to") or "")}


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
    held = relay.read()
    if (held.get("rename") or {}).get("state") == "working" or relay._NAME_LOCK.locked():
        return False
    was = str(held.get("chosen") or "")
    got = relay._what_land_holds(user)
    if got is None:
        return False
    now_chosen = str(got.get("chosen") or "")
    if now_chosen == was:
        return False
    now = time.time()
    before = relay.current_host(held)
    relay._change(chosen_at=now, chosen_claimed_at=now if now_chosen else None, chosen_ok_at=None, name_said=None)
    if now_chosen and relay.SUPERVISOR.moving_name(now) == now_chosen.split(".")[0] and held.get("on"):
        # The owner moved it here from another of their Rouhs: followed on the card like a change made there.
        relay._change(rename={"from": before, "to": now_chosen, "back_to": was, "at": now, "state": "working", "said": ""})
        relay._watch_rename_soon()
    relay.allow_host()
    log.warning("relay: rouh.land holds %s as this Rouh's name, not %s: set up now",
                now_chosen or "none", was or "none")
    return True


# Imported last: `relay` imports this module at its own bottom, so either loads first. Every name of the
# relay's is read there at the moment of use, so one set on `relay` is the one used here.
from . import relay  # noqa: E402
