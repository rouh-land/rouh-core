"""Four genes for somebody new to Rouh (night 58 of the ledger, 29 November 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for a first-time user, technical or not. Each has its own switch:

- **The password sign-in in plain words** (`signin_plain`, invisible). The page after Continue said
  "This Rouh cannot send email, so sign in with your password", which tells a newcomer about mail
  they never asked about and not which password. Now it says which password it is (the one chosen
  when Rouh was set up, or when an invitation was opened), and Forgot your password? says plainly
  what to do for the owner and for somebody invited.
- **Did you mean gmail.com?** (`email_typo`, shows up by itself). An email typed with a slip in a
  common address (gmial.com, outlok.com, gmail.con) was simply not known, with no clue why. Now the
  sign-in pages say "Did you mean ...?" under the box while it looks like one, with Use it.
- **Read it full screen** (`answer_reader`, you ask for it). A long answer in the chat's narrow
  column is hard to follow on a phone. Each of Rouh's longer answers has Read it full screen under
  it: the answer alone, in large type, with Close.
- **Tick off the steps** (`step_ticks`, changes how you work). When Rouh answers with numbered
  steps, each has a box to tick as it is done, kept on this device, so a newcomer following a setup
  knows where they are.

The main page is told which are on in `#rouhFirstDoor` (`for_page`); the pages in front of the
sign-in through `{% new_here_signin %}` (`for_signin`), because nobody is signed in there yet, and
a use there is kept in the browser's session and sent by the main page once the person is in. Uses
reach ``POST /api/first-door`` (`rouh/web/first_door.py`). No model is asked.
"""
from __future__ import annotations

import logging

log = logging.getLogger("rouh.first_door")

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "signin_plain": ("The password sign-in in plain words", ("signed_in",)),
    "email_typo": ("Did you mean gmail.com?", ("fixed",)),
    "answer_reader": ("Read it full screen", ("opened",)),
    "step_ticks": ("Tick off the steps", ("ticked",)),
}

#: The two that work on the pages in front of the sign-in.
SIGNIN = ("signin_plain", "email_typo")


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who) -> dict:
    """What `#rouhFirstDoor` tells the page: which are on."""
    return {"on": on_for(who)}


def on_signin(name: str) -> bool:
    """One of the sign-in genes, by the install's own switches (nobody is in yet)."""
    from . import switches

    if name not in SIGNIN:
        return False
    try:
        return bool(switches.on(name))
    except Exception:  # noqa: BLE001 - a sign-in page is never held back for this
        log.warning("first_door: the switch %s could not be read for a sign-in page", name, exc_info=True)
        return False


def for_signin() -> list[str]:
    """Which of the two sign-in genes are on."""
    return [name for name in SIGNIN if on_signin(name)]


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the four used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "signin_plain":
        evolution.used("signin_plain", "signed_in", who=who, detail=detail)
    elif switch == "email_typo":
        evolution.used("email_typo", "fixed", who=who, detail=detail)
    elif switch == "answer_reader":
        evolution.used("answer_reader", "opened", who=who, detail=detail)
    else:
        evolution.used("step_ticks", "ticked", who=who, detail=detail)
    return True


__all__ = ["GENES", "SIGNIN", "for_page", "for_signin", "on_for", "on_signin", "used"]
