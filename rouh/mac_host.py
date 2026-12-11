# SPDX-License-Identifier: Apache-2.0
"""Your runs may use this Mac: the switch of a Rouh that runs on Rouh for Mac, as Permissions shows it.

Petar, 11 December 2026 (task 191): "can we bake that in for mac too? a person should be able to
choose what they want during the installation. a toggle somewhere. also we should be able to do it
post-factum. you update rouh for mac, and it allows you to turn it on." And, to the design: "sounds
reasonable". A Linux Rouh's host login (`deploy/linux/standing.py`) is ssh to the machine; a Mac is not
reached over ssh, which would open it to its network. Rouh for Mac is the door instead (rouh-mac's
``HostDoor``): it listens on the Mac's own loopback only, which Rouh's Linux machine reaches as
192.168.5.2, and runs what it is sent as the person's own user, never as an administrator unless macOS
asks the person for their password there and then. A run reaches it with ``bin/rouh-host``, through the
key proxy's "host" item, so only the owner's own live runs and only while Permissions is Unrestricted.

The switch is the Mac's (``host-access.json`` there, chosen at setup and in Rouh for Mac's Settings).
Rouh for Mac keeps three files of the keys volume in step while it is open, every 30 seconds while the
switch is on and every minute while it is off (rouh-mac's ``HostAccess.syncScript``):

- ``standing_access.json``: the "host" entry, ``kind: mac``, with the door's address and port, put in
  while the switch is on and the door is reached, taken out otherwise;
- ``mac_host.json``: what the switch says now, which app, when it was last seen (``seen``), whether the
  key proxy reaches the door, and the last thing a job did through it. Never the door's secret;
- ``mac_host_wish.json``: written here, the owner's own press on Permissions (`wish`), which Rouh for
  Mac takes when it is newer than the last press on the Mac.

A Mac that has not been seen for `STALE` seconds (Rouh for Mac quit, the Mac asleep) has its entry
taken out by `tidy`, so the key proxy never lets a run at a port nothing of Rouh's holds.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import time

log = logging.getLogger("rouh.mac_host")

STATE_FILE = "mac_host.json"
WISH_FILE = "mac_host_wish.json"
STANDING_FILE = "standing_access.json"
#: Seen within this long is open now: Rouh for Mac writes every 30 seconds while the switch is on.
STALE = 150.0
#: How long a press on Permissions may wait for Rouh for Mac (which looks every minute while off)
#: before the page says it has not been taken.
PATIENCE = 90.0
#: The keys volume's group, which the key proxy reads it as (deploy/stack/compose.yml).
KEYS_GROUP = 10002

NAME = "This Mac"
RESTRICTED = "No run reaches this Mac, even with the switch below on."
UNRESTRICTED = ("Commands on your Mac as your own user, through Rouh for Mac: restart Rouh, fix a stuck "
                "update, install software, read your files. An administrator's password is asked of you "
                "each time; none is stored.")
SWITCH = "Your runs may use this Mac"
MEANS = ("Only your own jobs, and only while Permissions is Unrestricted. Good for a Mac that is just for "
         "Rouh; on a Mac with other work or other people's data, a job misled by an email or web page could "
         "touch those too.")
NOT_THE_NETWORK = ("Works only while Rouh for Mac is open on your Mac. Nothing is opened to your network: "
                   "no ssh and no Remote Login; Rouh reaches your Mac only through Rouh for Mac.")


def _keys_dir() -> str:
    return os.environ.get("ROUH_KEYS_DIR", "/keys")


def _read(name: str) -> dict:
    try:
        with open(os.path.join(_keys_dir(), name), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(name: str, data: dict) -> None:
    path = os.path.join(_keys_dir(), name)
    tmp = f"{path}.core.new"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    try:
        os.chown(tmp, -1, KEYS_GROUP)
    except OSError:
        pass
    os.chmod(tmp, 0o640)
    os.replace(tmp, path)


def state(now: float | None = None) -> dict | None:
    """What Rouh for Mac last said of its switch, or None on a Rouh that no Rouh for Mac with the switch
    looks after (a Linux Rouh, or a Mac whose app is older than the switch). Adds ``fresh``: whether the
    app was seen just now, so the door is open as it says."""
    got = _read(STATE_FILE)
    if not got.get("format"):
        return None
    moment = time.time() if now is None else now
    try:
        seen = float(got.get("seen") or 0)
    except (TypeError, ValueError):
        seen = 0.0
    got["fresh"] = moment - seen < STALE
    return got


def wish() -> dict:
    """The owner's last press on Permissions, waiting for Rouh for Mac, or {}."""
    return _read(WISH_FILE)


def pending(st: dict | None = None) -> dict | None:
    """The press Rouh for Mac has not taken yet, or None."""
    st = state() if st is None else st
    w = wish()
    if not st or not w.get("id") or w.get("id") == st.get("applied_wish"):
        return None
    return w


def press(press_proof, on: bool) -> dict:
    """The owner's own press of the switch on Permissions: written for Rouh for Mac, which takes it at its
    next look. `press_proof` is an `unrestricted.OwnerPress`, which only a signed-in owner's POST makes."""
    from . import unrestricted

    if not isinstance(press_proof, unrestricted.OwnerPress):
        raise unrestricted.NotAPress("Only your own press on the Permissions page switches this.")
    if state() is None:
        raise ValueError("No Rouh for Mac with this switch looks after this Rouh.")
    who = press_proof.who
    entry = {"id": secrets.token_hex(8), "on": bool(on), "at": time.time(),
             "by": str(getattr(who, "name", "") or "the owner")[:80]}
    _write(WISH_FILE, entry)
    log.info("your runs may use this Mac: %s asked from Permissions", "on" if on else "off")
    if not on:
        # Off is taken here at once as well: the key proxy stops letting runs at the door now, not at the
        # Mac's next look. Rouh for Mac then shuts the door itself and takes its copy out of the worker.
        _take_out_entry()
    return entry


def _take_out_entry() -> bool:
    data = _read(STANDING_FILE)
    servers = [e for e in data.get("servers") or [] if isinstance(e, dict)]
    keep = [e for e in servers if not (e.get("item") == "host" and e.get("kind") == "mac")]
    if len(keep) == len(servers):
        return False
    data.update(written=int(time.time()), servers=keep)
    _write(STANDING_FILE, data)
    return True


def tidy(now: float | None = None) -> None:
    """A Mac not seen for `STALE` seconds keeps no entry for the key proxy. Never raises."""
    try:
        st = state(now)
        if st is not None and not st["fresh"] and _take_out_entry():
            log.info("your runs may use this Mac: Rouh for Mac was not seen for %.0f seconds, so its door's "
                     "entry for the key proxy is out until it is", STALE)
    except Exception:  # noqa: BLE001 - tried again at the next look
        log.exception("the Mac's door entry could not be tidied")


def for_page(st: dict | None = None) -> dict | None:
    """The switch, for the host item on Permissions: {on, pending, open, said}. None when there is none."""
    st = state() if st is None else st
    if st is None:
        return None
    on = bool(st.get("on"))
    waiting = pending(st)
    if waiting is not None:
        on_wanted = bool(waiting.get("on"))
        try:
            overdue = time.time() - float(waiting.get("at") or 0) > PATIENCE
        except (TypeError, ValueError):
            overdue = True
        if not st["fresh"]:
            said = ("Waiting for your Mac: Rouh for Mac is not open there now. It takes this as soon as it "
                    "opens; until then nothing changes on your Mac.")
        elif overdue:
            said = ("Your Mac has not taken this yet. Open Rouh for Mac on your Mac and look at Settings, "
                    "General, under Your runs may use this Mac: it says what stops it.")
        else:
            said = "Waiting for your Mac: Rouh for Mac takes this within a minute. This page updates by itself."
        return {"name": SWITCH, "on": on_wanted, "pending": True, "open": False, "said": said,
                "means": MEANS, "network": NOT_THE_NETWORK}
    if not on:
        said = "Off: no job reaches this Mac."
        is_open = False
    elif not st["fresh"]:
        said = "On, but Rouh for Mac is not open, so the door is shut. It opens with the app."
        is_open = False
    elif st.get("reachable") is False:
        said = "On, but Rouh's Linux does not reach the door yet. Rouh for Mac's Settings say why."
        is_open = False
    elif st.get("reachable") is True:
        said = "On. Rouh reaches this Mac's door; your own jobs may use it while Permissions is Unrestricted."
        is_open = True
    else:
        said = "On. Rouh for Mac is checking that Rouh reaches its door."
        is_open = False
    out = {"name": SWITCH, "on": on, "pending": False, "open": is_open, "said": said, "means": MEANS,
           "network": NOT_THE_NETWORK}
    if on and st.get("last_used") and st.get("last_used_at"):
        out["last_used"] = {"what": str(st["last_used"])[:200], "at": st["last_used_at"]}
    return out
