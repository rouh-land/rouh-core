"""Rouh for Windows, checked every Monday from its public download, read by the Creator Rouh and told to the launch room.

Until 27 December 2026 nobody was told when the Monday Windows check failed (task 186, step 186-13). GitHub runs it on its
own Windows machines (.github/workflows/windows-release-check.yml) and always writes ``latest.json`` on the branch
windows-checks of the public repository. As the nightly install is (`launch_install`, whose words and times it uses), it is
read every ten minutes, no model: a failure, or more than a week without a result, is one item in the room and a notice,
a failure starts the room's own look into it, and a pass after that closes the item.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re

from .launch_install import EVERY, _minutes, _when, fetch as _fetch

log = logging.getLogger("rouh.launch_windows")

SETTING = "ROUH_WINDOWS_CHECK_URL"
URL = "https://raw.githubusercontent.com/rouh-land/rouh-core/windows-checks/latest.json"
KEY = "windows-install"
#: It runs on Mondays; GitHub starts it up to a few hours late.
STALE = 7 * 86400.0 + 12 * 3600.0


def fetch() -> dict | None:
    return _fetch(os.environ.get(SETTING) or URL)


def _plain(text, most: int) -> str:
    return " ".join(re.sub(r"[^\w\s.,:;()/'%+-]", " ", str(text or "")).split())[:most]


def judge(doc: dict | None, now: float, since: float = 0.0) -> dict:
    """What the newest result says: state "pass", "fail" or "not run", with its words. Pure. `since`: as in launch_install."""
    doc = doc or {}
    at = _when(doc.get("at"))
    out = {"state": "not run", "at": doc.get("at") or "", "version": _plain(doc.get("version"), 20), "run": str(doc.get("run") or ""), "failed_step": "", "due": False}
    if not at or now - at > STALE or at > now + 3600:
        out["said"] = f"It has not run since {str(doc['at'])[:16].replace('T', ' ')} UTC." if at else "It has not run yet."
        out["due"] = bool(at) or bool(since and now - since > STALE)
        return out
    if doc.get("ok") is True:
        took = _minutes(doc["setup_seconds"]) if doc.get("setup_seconds") else ""
        return {**out, "state": "pass", "said": f"Rouh for Windows {out['version']} went from rouh.land's download to its setup page by itself{f' in {took}' if took else ''}."}
    step = _plain(doc.get("failed_step"), 200) or "a step it did not name"
    return {**out, "state": "fail", "failed_step": step, "due": True, "said": f"It stopped at: {step}. {_plain(doc.get('said'), 240)}".strip()}


async def look(who, now: float, st: dict) -> dict:
    """One look, at most every ten minutes: the room told what changed. Gives back what to keep in the room's state."""
    from . import launch_room as room, notices, self_repair

    if now - float(st.get("windows_at") or 0) < EVERY:
        return {}
    doc = await asyncio.to_thread(fetch)
    keep = {"windows_at": now, "windows_since": st.get("windows_since") or now}
    if doc is None:
        doc = st.get("windows_doc") or {}
    keep["windows_doc"] = doc
    got = judge(doc, now, float(keep["windows_since"]))
    mark = f"{got['state']}:{got['at']}"
    if got["due"] and st.get("windows_told") != mark:
        failed = got["state"] == "fail"
        title = "The Windows test failed" if failed else "The weekly Windows test did not run"
        links = [{"label": "What it said, on GitHub", "href": got["run"]}] if got["run"].startswith("https://github.com/") else []
        made = await asyncio.to_thread(lambda: room.ask("raise", key=KEY, area="health", title=title, level=1 if failed else 2, what=got["said"], links=links))
        ident = int(made.get("id") or 0)
        keep.update(windows_told=mark, windows_item=ident)
        looking = False
        if failed:
            try:
                # Where Rouh repairs itself (`rouh/self_repair.py`) the failed workflow starts a repair job by itself;
                # elsewhere the room's own run looks into why, and changes nothing.
                looking = await asyncio.to_thread(self_repair.on) or bool(await room.fault(who, {"id": ident, "title": title, "what": f"{got['said']} The run: {got['run']}", "at": got["at"]}))
            except room.Refused as exc:
                log.warning("nobody looks into the failed Windows test yet: %s", exc)
        first = "Nothing for you to do: your own Rouh is not affected, and " + ("Rouh is already looking into why." if looking else "Rouh takes this up from the launch room's list.")
        what = "Every Monday Rouh for Windows is downloaded from rouh.land and set up on an empty Windows computer, to check that new people can."
        await notices.notify(who=who, link=room.page_url(f"item/{ident}/"), link_label="Open the launch room", kind="rouh",
                             key=f"launch-windows-{mark}"[:120], phone_text=f"{title}. {first} {what}"[:600], at_once=False, quiet=True, title=title,
                             body=f"{first} {what} " + ("This time it did not pass, so new people on Windows may meet the same problem." if failed else got["said"]),
                             details=f"**What the check said**\n\n{got['said']}" if failed else "")
    elif got["state"] == "pass" and st.get("windows_item"):
        ident = int(st["windows_item"])
        await asyncio.to_thread(lambda: room.ask("move", id=ident, state="done", note=f"It passed again. {got['said']}"))
        keep.update(windows_item=0, windows_told="")
    return keep


__all__ = ["KEY", "STALE", "fetch", "judge", "look"]
