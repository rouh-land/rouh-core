"""The hosted Rouhs this Rouh made on rouh.land: listed, and deleted, by Rouh's own tool.

Petar, 8 December 2026: "please make sure you have the tools to delete servers, not only create
them". A job made a throwaway Rouh for the Chrome Web Store's reviewer (task 220, step 220-07) on
rouh.land's control plane, over SSH to rouh.land's server (``manage.py cells create``). The job
asked to take it down could not: a run reaches that server only while the owner has opened its
login for some hours, and none of Rouh's own tools reached the control plane, so the owner was
asked for an hour of access (Action 537) while the server went on costing money.

So the ``hosted_rouhs`` tool (`tools.Tools._hosted_rouhs`) reaches rouh.land the way this Rouh
already publishes its releases (`code_release.publish`): an HTTPS request signed by its daily key,
which rouh.land takes only from a Rouh its settings name as a release maker, the Creator Rouh
(rouh-land `hosted/keeper_api.py`). No login, no grant, nothing held in a run.

- ``list`` reads the cells rouh.land keeps that are not deleted.
- ``delete`` deletes one cell for good, by its name: its server, its disk and everything on it, and
  the spend rouh.land counted for it ends. rouh.land's web service has no network, so it queues the
  same press as Delete for good on its admin page, which its runner does with ``cells delete``. It
  carries who asked, in their words (`approved_by`), which rouh.land keeps. It is risky, so a job's
  call runs only on the owner's own words for that job (`his_word`) or their yes; and rouh.land
  never deletes a customer's Rouh this way (an owner, or a sign-up not over).
"""
from __future__ import annotations

import json
import logging
import os
import re

log = logging.getLogger("rouh.hosted_rouhs")

#: The tool's name, in `tools.py` and the policy tables.
TOOL = "hosted_rouhs"
#: Where rouh.land answers; a test world points it at a stand-in.
SETTING = "ROUH_HOSTED_KEEPER_URL"
_NAME = re.compile(r"^c-[0-9a-f]{6,32}$")
SECONDS = 120.0


class Refused(ValueError):
    """Said to whoever asked, as it is."""


def _base() -> str:
    from .site import url as site_url

    return (os.environ.get(SETTING) or "").rstrip("/") or site_url("/hosted/keeper")


def _post(path: str, body: dict) -> dict:
    """POST to rouh.land's keeper, signed with this Rouh's daily key; its JSON answer, or Refused."""
    import httpx

    from . import relay

    user = relay.owner()
    if user is None:
        raise Refused("This Rouh has no owner yet, so it has no key to sign with.")
    try:
        me, _row = relay._identity(user)
    except relay.Refused as exc:
        raise Refused(str(exc)) from None
    url = f"{_base()}/{path}"
    raw = json.dumps({"v": 1, "public_key": me["public"], **body}, separators=(",", ":"),
                     sort_keys=True).encode()
    try:
        got = httpx.post(url, content=raw, timeout=SECONDS, headers={
            "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Rouh hosted_rouhs",
            **relay._signed(me["seed"], "POST", url, raw)})
    except httpx.HTTPError as exc:
        raise Refused(f"rouh.land did not answer: {type(exc).__name__}: {exc}") from None
    try:
        answer = got.json() or {}
    except ValueError:
        answer = {}
    if got.status_code >= 400 or not answer.get("ok"):
        said = " ".join(str(answer.get("error") or f"rouh.land answered {got.status_code}").split())[:400]
        if got.status_code == 403:
            said += (" Only the Creator Rouh, the one rouh.land lists as making Rouh's releases, "
                     "manages hosted Rouhs.")
        raise Refused(said)
    return answer


def cells() -> list[dict]:
    return list(_post("cells", {}).get("cells") or [])


def delete(name: str, approved_by: str) -> dict:
    name = str(name or "").strip()
    approved_by = " ".join(str(approved_by or "").split())
    if not _NAME.match(name):
        raise Refused("Which hosted Rouh? Give its cell's name, such as c-323ff6fe76b3 (list shows them).")
    if not approved_by:
        raise Refused("Say who asked for it to be deleted, in their words, with the day (approved_by): "
                      "it is deleted for good.")
    got = _post("delete", {"cell": name, "approved_by": approved_by[:1000]})
    log.info("hosted Rouh %s deleted on rouh.land (%s)", name, approved_by[:120])
    return got


def _said_cell(c: dict) -> str:
    bits = [f"{c.get('name')}: {c.get('state')}"]
    if c.get("note"):
        bits.append(str(c["note"]))
    if c.get("made_at"):
        bits.append(f"made {c['made_at']}")
    if c.get("health_ok") is not None:
        bits.append(f"health {'ok' if c['health_ok'] else 'NOT ok'} at {c.get('health_at') or '?'}")
    bits.append(f"a customer's Rouh, never deleted from here: {c['customer']}" if c.get("customer")
                else "in nobody's account: can be deleted")
    return "; ".join(bits)


def tool(args: dict) -> str:
    """The ``hosted_rouhs`` tool's answer, as words."""
    action = str((args or {}).get("action") or "list").strip().lower()
    try:
        if action == "list":
            got = cells()
            if not got:
                return "rouh.land keeps no hosted Rouh that is not deleted."
            return "\n".join(_said_cell(c) for c in got)
        if action == "delete":
            got = delete(args.get("cell"), args.get("approved_by"))
            if got.get("already"):
                return f"{got.get('cell')} was already deleted; nothing more was done."
            if got.get("state") == "deleted":
                return f"{got.get('cell')} is deleted for good on rouh.land: its server is gone and its spend has ended."
            failed = (f" The last try had failed ({got['last_failed']}), so it is tried again."
                      if got.get("last_failed") else "")
            return (f"{got.get('cell')} is queued to be deleted for good on rouh.land (press {got.get('press')}, "
                    f"{got.get('press_state') or 'queued'}): its runner deletes the server and everything on it "
                    "and ends its spend, usually within a minute or two, as Delete for good on rouh.land's admin "
                    f"page does.{failed} Ask list again: once it is gone it is no longer listed. Asking delete "
                    "again says how the press stands and never deletes twice.")
    except Refused as exc:
        return f"Not done: {exc}"
    return "The actions are list and delete."


__all__ = ["Refused", "TOOL", "cells", "delete", "tool"]
