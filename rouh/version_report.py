"""What a Connected Rouh tells rouh.land of its own code: its version, when it last updated, and
whether an update is stuck.

The owner, 21 December 2026: "when a rouh updates, can it report which rouh it is and what is its
current version? so we have a statistics of how many apps are behind with updates?"

**Three facts and no more** in this header, never a chat, a task's name or how anything is used. They go with the
check-in this Rouh already makes (`birth.check`, every six hours, and soon after its version changes,
`moved`), in one header (`HEADER`), and on every one of them rather than only after an update, so a Rouh whose updates stopped is seen too. A
header, because a rouh.land that does not know it yet ignores it and the check-in works as before.

**Not anonymous**, and Rouh says so wherever it says this: the check-in is signed by this Rouh, which
is in its owner's rouh.land account.

**On for a Connected Rouh, with a switch** on Your Rouh, kept as the item `ITEM` of What Rouh keeps
and runs (`lean.py`), where it can be changed too. Off, the header is not sent, rouh.land empties what
it had at the next check-in, and the relay's claim leaves the version out as well (`relay.claim`). A
switch that cannot be read counts as off. What this Rouh runs on and its apps go beside it in a header
of their own, with a switch of their own (`apps_report`); why an update failed goes in another, under this
same switch (`update_report`). An Independent Rouh makes no check-in, so it sends nothing.
"""
from __future__ import annotations

import json
import logging
import time

log = logging.getLogger("rouh.version_report")

ITEM = "version_report"
HEADER = "X-Rouh-Report"


def on(org: str) -> bool:
    """Whether the owner lets this be sent. Off when it cannot be read: never sent by mistake."""
    from .models import LeanChoice

    try:
        row = LeanChoice.objects.filter(org_id=str(org), item=ITEM).first()
    except Exception:  # noqa: BLE001 - not sent, and said in the log
        log.exception("whether to tell rouh.land this Rouh's version could not be read; not sent")
        return False
    return row is None or row.mode == "on"


def switch(who, want: bool) -> dict:
    """The owner's switch, from Your Rouh."""
    from . import lean
    from .birth import Refused

    if not getattr(who, "is_admin", False):
        raise Refused("Only an administrator of this Rouh changes that.")
    org = str(who.org_id)
    # Written straight, not through `lean.set_choice`, which refuses while the kind of Rouh is not
    # known yet: switching this off always works.
    lean._write_choice(lean.BY_ID[ITEM], org, "on" if want else "off", None, getattr(who, "name", "") or "the owner")
    if want:
        # The switch says what else goes with the version, so its owner's own yes starts that at once.
        from . import update_report

        update_report.told(org)
    return {"ok": True, "on": on(org)}


def _version() -> str:
    """The release this Rouh's code is on, such as "1.16.4". Between two releases, the last one it has
    taken. When this Rouh has not read the releases, so knows no number for its code, what the code says
    of itself, which may be a release or two old, with the public commit of rouh-core it came from after
    a plus ("1.16.1+0123456789ab"), so rouh.land can say which release that is."""
    from . import code_evolution, code_update, version

    found = code_update.number_here()
    if found:
        return found
    rel = code_update.state().get("release") or {}
    numbers = {r.get("commit"): str(r["number"]) for r in [*(rel.get("recent") or []), rel] if r.get("number")}
    doc = code_evolution.ledger()
    for row in doc.get("changes", []):
        if row.get("status") not in code_evolution.TAKEN:
            break
        found = numbers.get(row.get("master")) or found
    if found:
        return found
    b = code_update.base()
    commit = str(doc.get("through") or b.get("release") or "") if b.get("how") in ("install", "update") else ""
    return version.VERSION + (f"+{commit[:12]}" if commit else "")


def _updated_at() -> float | None:
    """When this Rouh's code last took a release: the commit that brought it, never a change of its own.
    A whole copy of Rouh's history (the Creator Rouh, a server) is as new as its newest commit."""
    from . import code_update as u

    code, how = u.code_dir(), u.base().get("how")
    took = ["--grep=^Rouh-release:", "--grep=^Rouh-master-change:"] if how in ("install", "update") else []
    said = u._git("log", "-1", "--format=%ct", *took, "HEAD", cwd=code, timeout=20).stdout.strip()
    if not said and how == "install":
        root = u._git("rev-list", "--max-parents=0", "HEAD", cwd=code, timeout=20).stdout.split()
        said = u._git("log", "-1", "--format=%ct", root[0], cwd=code, timeout=20).stdout.strip() if root else ""
    return float(said) if said.isdigit() else None


def _stuck() -> bool:
    """The same "stuck" as the sign on Changes: never while an update is on its way, nor while it only waits
    for the owner's own plan."""
    from . import code_evolution, code_update

    where = code_evolution.shown().get("stuck") or {}
    return bool(where) and not where.get("plan_wait") and not code_update._updating(code_update.state())


def facts() -> dict:
    """{version, updated_at, stuck}, as it is sent. A fact that cannot be read is left empty."""
    out: dict = {"version": "", "updated_at": "", "stuck": None}
    for key, read in (("version", _version), ("updated_at", _updated_at), ("stuck", _stuck)):
        try:
            got = read()
        except Exception:  # noqa: BLE001 - the check-in goes on without it
            log.exception("this Rouh's %s could not be read for rouh.land", key)
            continue
        if key == "updated_at":
            got = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(got)) if got else ""
        out[key] = got
    return out


def headers(org: str) -> dict:
    """What `birth.check` adds to its request: the header, or nothing when it is switched off."""
    if not on(org):
        return {}
    return {HEADER: json.dumps(facts(), separators=(",", ":"))}


#: What rouh.land was last told, in `app_state`: this, then the organisation.
TOLD = "version_report:told:"


def told(org: str, header: str | None) -> None:
    """rouh.land answered a check-in that said this (`headers`), or said nothing (None)."""
    from .models.memory import AppState

    if header:
        AppState.objects.update_or_create(key=TOLD + str(org), defaults={"value": json.loads(header).get("version") or ""})


def moved(org: str) -> bool:
    """Whether this Rouh's version is not the one rouh.land was last told, so the check-in is made now
    and not up to six hours later: on 25 December 2026 rouh.land still showed 1.18.9 for a Rouh that had
    been on 1.21.0 for an hour and a half."""
    from .models.memory import AppState

    if not on(org):
        return False
    row = AppState.objects.filter(key=TOLD + str(org)).first()
    now = _version()
    return bool(now) and (row is None or row.value != now)


def page(org: str, who) -> dict:
    """For Your Rouh: the switch, and exactly what is sent, in words."""
    got = facts()
    at = None
    if got["updated_at"]:
        import calendar

        at = calendar.timegm(time.strptime(got["updated_at"], "%Y-%m-%dT%H:%M:%SZ"))
    from . import evolution

    return {"on": on(org), "version": got["version"].partition("+")[0], "stuck": bool(got["stuck"]),
            "updated_words": evolution.when_words(at, who) if at else ""}
