# SPDX-License-Identifier: Apache-2.0
"""Rouh in Your Browser: the person's three protections, each a switch, on by default.

Petar, 8 December 2026 (task 219, step 219-08): "now all of those three rules that you have for
protection I want them to be in my settings with a toggle. By default, let's have them ON and then I
can turn them off for unlimited experience of my extension."

* ``secrets``  - never type passwords, one-time codes or card numbers;
* ``approve``  - wait for the person's Approve in the browser before anything that sends, pays,
  submits or deletes (a committing button, a download);
* ``money``    - banks, brokers and exchanges are read only (`your_browser.money_site`).

**Where.** One row per person in ``app_state`` (``browser:protections:<org>:<user>``); none means all
on. Switched only on Anatomy, Behaviour, Permissions, by the owner's own press (the same
`unrestricted.OwnerPress` as the mode: never a tool, a model turn or a job), with no second step.

**Both sides.** Rouh reads them in `your_browser.check` and `answer_of`; the extension enforces them in
its own code, and learns them only inside Rouh's signed grants (``rouh-grants-v1``, key
``protections``, with ``protections_at`` so an older copy never wins), sent to every paired browser of
the person as soon as one changes. A page can never switch one.

**What Rouh did.** Each change is a row there (`unrestricted.record`) with Undo, which puts the switch
back as it was (`put_back`, kind ``browser_protection``) and tells the browsers again.
"""
from __future__ import annotations

import logging
import time

log = logging.getLogger("rouh.browser_protections")

KEY = "browser:protections:"
#: name -> (the switch's words, what turning it off means, in one plain line)
PROTECTIONS = {
    "secrets": ("Never type passwords or card numbers",
                "Off: Rouh may type passwords, one-time codes and card numbers into pages in your browser."),
    "approve": ("Wait for my Approve before it sends, pays, submits or deletes",
                "Off: Rouh presses submit, send, book, pay and delete, and downloads, without asking you first."),
    "money": ("Banks and brokers are read only",
              "Off: Rouh may click, type and submit on bank, broker and exchange sites too."),
}
ORDER = ("secrets", "approve", "money")


def _key(user_id: str, org_id: str) -> str:
    return f"{KEY}{org_id}:{user_id}"


def current(user_id: str, org_id: str) -> dict:
    """{"secrets": bool, "approve": bool, "money": bool, "at": float}: all on unless switched off."""
    from . import mobile

    got = mobile._get(_key(str(user_id), str(org_id)))
    got = got if isinstance(got, dict) else {}
    out = {name: got.get(name) is not False for name in ORDER}
    out["at"] = float(got.get("at") or 0)
    return out


def for_page(user_id: str, org_id: str) -> list[dict]:
    now = current(user_id, org_id)
    return [{"name": n, "on": now[n], "words": PROTECTIONS[n][0], "off_means": PROTECTIONS[n][1]}
            for n in ORDER]


def _save(user_id: str, org_id: str, name: str, on: bool) -> dict:
    from . import mobile

    now = current(user_id, org_id)
    now[name] = bool(on)
    # Strictly later than the last change, so the browser takes this copy over any older one.
    now["at"] = max(time.time(), now["at"] + 0.001)
    mobile._put(_key(str(user_id), str(org_id)), now)
    tell_browsers(user_id, org_id)
    return now


def tell_browsers(user_id: str, org_id: str) -> None:
    """Every paired browser of the person gets Rouh's signed grants again, with the protections."""
    from . import your_browser

    for rec in your_browser.browsers(str(user_id), str(org_id)):
        try:
            your_browser.send_grants(rec)
        except Exception:  # noqa: BLE001 - it gets them again when it next connects
            log.warning("browser %s was not told its protections now", rec.get("id"), exc_info=True)


def switch(press, name: str, on: bool) -> dict:
    """The owner's press on Permissions: one protection on or off, written into What Rouh did with
    its Undo. `press` is an `unrestricted.OwnerPress`, which only a signed-in owner's POST makes."""
    from . import unrestricted

    if not isinstance(press, unrestricted.OwnerPress):
        raise unrestricted.NotAPress("Only your own press on the Permissions page switches a protection.")
    if name not in PROTECTIONS:
        raise ValueError("There is no such protection.")
    who = press.who
    was = current(who.user_id, who.org_id)[name]
    on = bool(on)
    if was == on:
        return current(who.user_id, who.org_id)
    now = _save(who.user_id, who.org_id, name, on)
    words = PROTECTIONS[name][0]
    unrestricted.record(
        who, via="chat", where="permissions", title=f"{words}: {'on' if on else 'off'}",
        tool="browser_protection", args={"protection": name, "on": on},
        what=f"Rouh in Your Browser: \"{words}\" switched {'on' if on else 'off'}"
             + ("" if on else f". {PROTECTIONS[name][1][5:]}"),
        why="You switched it on Anatomy, Behaviour, Permissions.",
        result="Saved, and your paired browsers were told (signed by Rouh).", ok=True,
        undo=[{"kind": "browser_protection", "name": name, "on": was}])
    return now


def put_back(who, step: dict) -> list[str]:
    """Undo of a switch: the protection as it was, and the browsers told again."""
    name = str(step.get("name") or "")
    if name not in PROTECTIONS:
        raise RuntimeError("that protection is not known any more")
    on = bool(step.get("on"))
    _save(who.user_id, who.org_id, name, on)
    return [f"\"{PROTECTIONS[name][0]}\" is {'on' if on else 'off'} again"]


__all__ = ["ORDER", "PROTECTIONS", "current", "for_page", "put_back", "switch", "tell_browsers"]
