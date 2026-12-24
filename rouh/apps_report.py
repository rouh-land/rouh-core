"""What a Connected Rouh tells rouh.land of what it runs on and of its owner's paired apps, so that
somebody who writes in with a problem can be helped.

The owner, 24 December 2026: "add a column for the Rouh installations and apps. Would that be too
intrusive? I want to be able to debug when someone complains about something."

**What is sent, and no more** (`facts`): the kind of machine this Rouh runs on (Linux, Rouh for Mac or
a hosted server) and its system; and for each app its owner has paired on Devices, its kind, its
version, its system and the day it was last used. Never a device's name or model, a place, an address,
anything in the app, a device that was removed, or a device of anybody else on this Rouh. It goes with
the check-in this Rouh already makes (`birth.check`), in a header of its own (`HEADER`), so a rouh.land
that does not know it ignores it. **Not anonymous**, as the version beside it is not.

**A switch of its own** on Your Rouh, under the one for the version (`version_report`), kept as the item
`ITEM` of What Rouh keeps and runs (`lean.py`). It is only ever sent beside the version: with that
switched off, this is off too. Off, rouh.land empties what it had at the next check-in.

**Nobody's apps are sent before they were told.** Until 24 December 2026 a Connected Rouh said its version
"and nothing else". So a Rouh connected before this code tells its owner first, in one notice, and starts
`NOTICE_S` later (`headers`). One connected by this code was told as it connected (`told`), and the
owner's own press of the switch starts it at once (`switch`).
"""
from __future__ import annotations

import json
import logging
import platform
import re
import sys
import time

log = logging.getLogger("rouh.apps_report")

ITEM = "apps_report"
HEADER = "X-Rouh-Apps"
#: How long after the notice the first report goes.
NOTICE_S = 3 * 86400
#: The newest this many apps: a header has to stay small.
MOST = 10

#: When this Rouh may begin, in `app_state`: this, then the organisation.
FROM = "apps_report:"
#: The notice that tells the owner first: its kind, and where it leads. The switch settles it
#: (`rouh/web/birth.py`), since the owner has answered there.
NOTICE, NOTICE_LINK = "apps-report", "/anatomy/your-rouh/this-rouh"

APPS = {"ios": "Rouh Mobile", "android": "Rouh Mobile", "chrome": "Rouh in Your Browser", "macos": "Rouh for Mac"}
SYSTEMS = {"ios": "iOS", "android": "Android", "macos": "macOS"}
#: What the browser extension says of the computer it is on ("Chrome on Mac"), as the system's own name.
COMPUTERS = {"Mac": "macOS", "Windows": "Windows", "ChromeOS": "ChromeOS", "Linux": "Linux"}
HERE = {"linux": "Linux", "mac": "Rouh for Mac", "hosted": "a hosted server"}

_NUMBER = re.compile(r"\d+(?:\.\d+){0,3}", re.ASCII)
_VERSION = re.compile(r"[0-9][0-9A-Za-z .()_-]{0,19}", re.ASCII)


def system(name: str, said="") -> str:
    """ "iOS 26.1" from a system's name and whatever a device says of its version ("Version 26.1 (Build
    25B78)"): the name alone when it says none."""
    number = _NUMBER.search(str(said or ""))
    return f"{name} {number.group()}" if name and number else name


# --- the switch, and when it may begin ---------------------------------------------------------------


def on(org: str) -> bool:
    """Whether the owner lets this be sent. Off when it cannot be read, and with the version's switch off."""
    from . import version_report
    from .models import LeanChoice

    if not version_report.on(org):
        return False
    try:
        row = LeanChoice.objects.filter(org_id=str(org), item=ITEM).first()
    except Exception:  # noqa: BLE001 - not sent, and said in the log
        log.exception("whether to tell rouh.land this Rouh's apps could not be read; not sent")
        return False
    return row is None or row.mode == "on"


def begins(org: str) -> float | None:
    """From when it may be sent, or None while the owner has not been told."""
    from .models.memory import AppState

    row = AppState.objects.filter(key=FROM + str(org)).first()
    try:
        return float(json.loads(row.value)["from"]) if row is not None else None
    except (TypeError, ValueError, KeyError):
        return None


def _begin(org: str, at: float) -> None:
    from .models.memory import AppState

    AppState.objects.update_or_create(key=FROM + str(org), defaults={"value": json.dumps({"from": at})})


def told(org: str) -> None:
    """The owner was just told of this where they connected this Rouh, so it may be sent now. Never a
    reason for a birth to fail: then the notice tells them instead."""
    try:
        _begin(org, time.time())
    except Exception:  # noqa: BLE001 - `headers` tells them with a notice
        log.exception("that the owner was told of the apps report could not be kept")


def switch(who, want: bool) -> dict:
    """The owner's switch, from Your Rouh."""
    from . import lean
    from .birth import Refused

    if not getattr(who, "is_admin", False):
        raise Refused("Only an administrator of this Rouh changes that.")
    org = str(who.org_id)
    # Written straight, as the version's is (`version_report.switch`): switching off always works.
    lean._write_choice(lean.BY_ID[ITEM], org, "on" if want else "off", None, getattr(who, "name", "") or "the owner")
    if want:
        _begin(org, time.time())
    return {"ok": True, "on": on(org)}


def _tell(org: str) -> bool:
    """The notice to the owner, once. False when there was nobody to tell or it could not be written."""
    from . import birth, notices
    from .models import User
    from .runtime import tenancy

    owner_id = birth._owner_of(org)["user_id"]
    user = User.objects.filter(pk=owner_id).first() if owner_id else None
    if user is None:
        return False
    # None is a notice this owner already has: they were told.
    notices.post(tenancy.current(user), title="In three days, rouh.land is told your Rouh apps",
                 body="Their versions and the day you last used each, to help when something breaks. Say no on Your Rouh.",
                 details="Only the Rouh apps you paired, such as Rouh Mobile, and the machine your Rouh runs on: each "
                         "one's version and system. Never your other apps, your chats, a device's name or a place.",
                 link=NOTICE_LINK, link_label="Open Your Rouh", kind=NOTICE,
                 key=f"{NOTICE}:{org}")
    return True


# --- what is sent -------------------------------------------------------------------------------------


def _here() -> list[str]:
    """What this Rouh runs on: [kind, Rouh for Mac's version or "", the system]."""
    from . import hosted, mac_host

    release = system("Linux", platform.release())
    if hosted.enabled():
        return ["hosted", "", release]
    mac = mac_host.state()
    if mac is not None:
        return ["mac", _version(mac.get("app")), "macOS"]
    return ["mac", "", "macOS"] if sys.platform == "darwin" else ["linux", "", release]


def _version(said) -> str:
    said = str(said or "").strip()
    return said if _VERSION.fullmatch(said) else ""


def _app(rec: dict, now: float) -> list[str]:
    """One paired app: [kind, version, system, the day it was last used, in UTC]."""
    from . import device_socket, mobile

    kind = rec["platform"]
    name = SYSTEMS.get(kind) or COMPUTERS.get(str(rec.get("model") or "").rpartition(" on ")[2], "")
    seen = now if kind in mobile.ONLINE_DEVICES and device_socket.online(rec["id"]) else float(rec.get("last_seen_at") or 0)
    return [kind, _version(rec.get("app_version")), system(name, rec.get("os")),
            time.strftime("%Y-%m-%d", time.gmtime(seen)) if seen else ""]


def facts(org: str) -> dict:
    """{"here": [...], "apps": [[...], ...]}, as it is sent, the app used last first."""
    from . import birth, mobile

    now = time.time()
    owner_id = birth._owner_of(org)["user_id"]
    recs = [mobile._device(i) for i in mobile._ids(owner_id, org)] if owner_id else []
    apps = [_app(r, now) for r in recs if r and r.get("state") == mobile.PAIRED and r.get("platform") in APPS]
    return {"here": _here(), "apps": sorted(apps, key=lambda a: a[3], reverse=True)[:MOST]}


def headers(org: str) -> dict:
    """What `birth.check` adds to its request: the header, or nothing when it is switched off or the
    owner has not known of it for `NOTICE_S`. Never a reason for the check-in to fail."""
    try:
        if not on(org):
            return {}
        start = begins(org)
        if start is None:
            if _tell(org):
                _begin(org, time.time() + NOTICE_S)
            return {}
        if time.time() < start:
            return {}
        return {HEADER: json.dumps(facts(org), separators=(",", ":"))}
    except Exception:  # noqa: BLE001 - the check-in goes on without it
        log.exception("this Rouh's apps could not be read for rouh.land; not sent")
        return {}


def _day_words(day: str) -> str:
    """ "24 Dec" from "2026-12-24"."""
    at = time.strptime(day, "%Y-%m-%d")
    return f"{at.tm_mday} {time.strftime('%b', at)}"


def page(org: str, who) -> dict:
    """For Your Rouh: the switch, and exactly what is sent, in words."""
    from . import evolution

    got = facts(org)
    kind, version, where = got["here"]
    here = " ".join(x for x in (HERE[kind], version) if x)
    if where and where != HERE[kind]:
        here = where if kind == "linux" else f"{here}, {where}"
    apps = [", ".join(x for x in (f"{APPS[k]} {v}".strip(), s, day and "used " + _day_words(day)) if x)
            for k, v, s, day in got["apps"]]
    start = begins(org)
    waiting = start is None or start > time.time()
    later = start if waiting else None
    return {"on": on(org), "here": here, "apps": apps, "begun": not waiting,
            "starts_words": evolution.when_words(later, who).partition(",")[0] if later else ""}
