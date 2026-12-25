"""The nightly whole install of Rouh, read by the Creator Rouh and told to the launch room.

Petar, 25 December 2026, on the room's line "A full test install: it only checks the pieces an install downloads": make
it a repeating check, with when it last ran, how long it took, and the step that failed; "a check that did not run must
show as not run, never as passing" (task 196). The install itself is `tests/install/full_install.py`, run by GitHub on a
machine of its own (.github/workflows/full-install.yml: every night, and at each new release), which leaves its result
in ``latest.json`` on the branch install-checks of the public repository. It is read here every ten minutes, no model:

- it failed: one item in the room's queue, a notice, and the room's own run that looks into a fault (`launch_room.fault`);
- there is no result, or the newest is older than `STALE`: the same, said as "not run";
- it passed after that: the item is closed.

A result that cannot be read just now changes nothing until it is `STALE`.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os
import re

log = logging.getLogger("rouh.launch_install")

SETTING = "ROUH_FULL_INSTALL_URL"
URL = "https://raw.githubusercontent.com/rouh-land/rouh-core/install-checks/latest.json"
KEY = "full-install"
EVERY = 10 * 60.0
#: GitHub starts a nightly run up to a few hours late, so a day and six hours is "not run".
STALE = 30 * 3600.0


def fetch() -> dict | None:
    """The newest result, {} when there is none yet, or None when it could not be read."""
    import httpx

    try:
        got = httpx.get(os.environ.get(SETTING) or URL, timeout=20)
        if got.status_code == 404:
            return {}
        got.raise_for_status()
        doc = got.json()
        return doc if isinstance(doc, dict) else {}
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("the whole install's result could not be read: %s", type(exc).__name__)
        return None


def _when(text) -> float:
    try:
        return dt.datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _minutes(seconds) -> str:
    try:
        n = max(1, round(float(seconds) / 60))
    except (TypeError, ValueError):
        return ""
    return f"{n} minute{'s' if n != 1 else ''}"


def judge(doc: dict | None, now: float, since: float = 0.0) -> dict:
    """What the newest result says: state "pass", "fail" or "not run", with its words. Pure. `since`: when this Rouh
    first looked, so that a check that has just been put in is not called missed before its first night."""
    doc = doc or {}
    at = _when(doc.get("at"))
    out = {"state": "not run", "at": doc.get("at") or "", "minutes": _minutes(doc.get("install_seconds") or doc.get("seconds")) if doc else "",
           "failed_step": "", "run": str(doc.get("run") or ""), "stops_at": str(doc.get("stops_at") or ""), "installer": str(doc.get("installer") or ""), "due": False}
    if not at or now - at > STALE or at > now + 3600:
        out["said"] = f"It has not run since {str(doc['at'])[:16].replace('T', ' ')} UTC." if at else "It has not run yet."
        out["due"] = bool(at) or bool(since and now - since > STALE)
        return out
    where = f"Rouh {doc.get('release')}, " if doc.get("release") else ""
    if doc.get("ok") is True:
        return {**out, "state": "pass", "said": f"The whole install worked on {doc.get('os') or 'Linux'}, {where}in {out['minutes']}."}
    step = str(doc.get("failed_step") or "a step it did not name")[:80]
    why = " ".join(re.sub(r"[^\w\s.,:;()/'%+-]", " ", str(doc.get("said") or "")).split())[:240]
    return {**out, "state": "fail", "failed_step": step, "due": True, "said": f"It stopped at: {step}. {why}".strip()}


def words(got: dict, looking: bool) -> dict:
    """The owner's notice, for somebody who has not followed the work: what this is, whether it touches the Rouh they
    use, and whether they have to do anything (Petar, 25 December 2026: "I don't understand why test install failed").
    Pure. `looking`: a run was started to find out why."""
    what = "Every night a brand-new Rouh is installed on an empty computer, to check that new people can install it."
    first = "Nothing for you to do: your own Rouh is not affected, and " + (
        "Rouh is already looking into why." if looking else "Rouh takes this up from the launch room's list.")
    if got["state"] == "fail":
        return {"title": "A test install of a new Rouh failed",
                "body": f"{first} {what} This time it did not pass, so new people may meet the same problem.",
                "details": f"**What the check said**\n\n{got['said']}"}
    return {"title": "The nightly test install of a new Rouh did not run", "body": f"{first} {what} {got['said']}", "details": ""}


async def look(who, now: float, st: dict) -> dict:
    """One look, at most every ten minutes: the room told what changed. Gives back what to keep in the room's state."""
    from . import launch_room as room, notices

    if now - float(st.get("install_at") or 0) < EVERY:
        return {}
    doc = await asyncio.to_thread(fetch)
    keep = {"install_at": now, "install_since": st.get("install_since") or now}
    if doc is None:
        doc = st.get("install_doc") or {}
    keep["install_doc"] = doc
    got = judge(doc, now, float(keep["install_since"]))
    mark = f"{got['state']}:{got['at']}"
    if got["due"] and st.get("install_told") != mark:
        title = "The test install failed" if got["state"] == "fail" else "The nightly test install did not run"
        links = [{"label": "What it said, on GitHub", "href": got["run"]}] if got["run"].startswith("https://github.com/") else []
        made = await asyncio.to_thread(lambda: room.ask("raise", key=KEY, area="health", title=title, level=1 if got["state"] == "fail" else 2,
                                                        what=got["said"], links=links))
        ident = int(made.get("id") or 0)
        keep.update(install_told=mark, install_item=ident)
        looking = False
        if got["state"] == "fail":
            try:
                looking = bool(await room.fault(who, {"id": ident, "title": title, "what": f"{got['said']} The run: {got['run']}", "at": got["at"]}))
            except room.Refused as exc:
                log.warning("nobody looks into the failed install yet: %s", exc)
        told = words(got, looking)
        await notices.notify(who=who, link=room.page_url(f"item/{ident}/"), link_label="Open the launch room", kind="rouh",
                             key=f"launch-install-{mark}"[:120], phone_text=f"{told['title']}. {told['body']}"[:600], at_once=False, quiet=True, **told)
    elif got["state"] == "pass" and st.get("install_item"):
        ident = int(st["install_item"])
        await asyncio.to_thread(lambda: room.ask("move", id=ident, state="done", note=f"It passed again. {got['said']}"))
        keep.update(install_item=0, install_told="")
    return keep


__all__ = ["EVERY", "KEY", "STALE", "fetch", "judge", "look", "words"]
