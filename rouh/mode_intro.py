"""Asked twice: may Rouh act without asking (Unrestricted), or ask first (Restricted)? (task 232, T1)

History. From 25 November 2026 (task 98, G1 and G5) a new Rouh started Unrestricted and, at about the
owner's tenth message, one window over the page said once what that meant, with a press to switch.
Task 232 (problem T1, "A new Rouh acts without asking") changed it. The owner, 16 December 2026, on the
232-06 map: "I would love to sit if you could ask on like day 2 or day 3 or at 3rd chat again, besides
setup. Tell that it is an important decision and give link to guide for longer explanation." So:

1. **At setup**, `/setup/mode` (`rouh/web/firstrun.py`), right after the brain screen: the two ways,
   one line each, with **Ask first already picked**, and a line saying it changes any time in Settings.
   Its Continue is the owner's own POST through Django's CSRF check, so it is an `unrestricted.OwnerPress`
   and the answer is a real `unrestricted.flip`, either way.
2. **Again, once**, on the owner's second day after setup or at their third chat, whichever comes first:
   one card over the chat's box (`app/mode_intro.js`), never a window over the page (problem R2), that
   says it is an important decision, what each way means in a line, the way Rouh is in now, links to
   the Guide's lesson (`LESSON`) for the long form, and offers the other way with one press.

Neither is asked on the Creator Rouh (`creator_marks.here`): its owner's Rouh stays as it is. A Rouh set
up before this keeps its setting; its owner is only asked the second time, once.

**Who sees the second ask.** Only the installation's owner (`unrestricted._is_owner`), once.

**What is kept**, in `user_settings` (`NAME`), scoped to the person (AGENTS.md, "Whose data is it"):
`{"setup": {"at", "chose"}, "again": {"at", "chose"}}`. `seen`/`chose` at the top level are the old
window's answer, kept and no longer read.

**The switch itself** is the one Permissions has: `POST /api/permissions/intro {act}` is a signed-in POST
through Django's CSRF check, made into an `unrestricted.OwnerPress` and given to `unrestricted.flip`
(`rouh/web/permissions.py`), so nothing but the owner's press changes the mode.
"""
from __future__ import annotations

import json
import logging
import time

log = logging.getLogger("rouh.mode_intro")

#: Where the person's answers are kept, in `user_settings`.
NAME = "mode_intro"
#: The second ask comes this long after setup, at the latest: the owner's second day.
AFTER = 24 * 3600
#: ... or at the owner's third chat, if that is sooner.
CHATS = 3
#: What the person did with the second ask. "unrestricted" and "restricted" switch; "kept" keeps.
CHOICES = ("kept", "restricted", "unrestricted", "closed")
#: The Guide's lesson with the long form.
LESSON = "restricted"
#: Where the switch lives.
PERMISSIONS = "/anatomy/behaviour/permissions"

#: The setup screen's words (`firstrun.html`, screen "mode").
SETUP = {
    "title": "How freely may {name} act for you?",
    "lead": "This is an important choice. You can change it any time in Settings, Behaviour, Permissions.",
    "ask_name": "Ask first",
    "ask_also": "called Restricted in Settings",
    "ask_line": "Rouh asks for your yes, in Decisions (its list of what needs your answer), before it sends, "
                "shares, changes a connected service or runs a command on the computer it lives on. Safer; work "
                "waits for you at each of those steps.",
    "free_name": "Unrestricted",
    "free_line": "Rouh carries out what you ask straight through, without stopping for your yes. Faster; "
                 "a misleading email or web page could steer what it does with your accounts.",
    "still": "Either way, Rouh always asks before spending above your limits, deleting anything for good, "
             "or giving anyone outside access to your accounts.",
    "go": "Continue",
    "guide": "Read more about the two ways",
}

#: The second ask's words, in one place. The page draws them as they are.
AGAIN = {
    "head": "An important decision: how freely may Rouh act for you?",
    # One name for each way on this card (trial 1606: "(Restricted)" beside "Ask first" read as a third).
    "now": {"restricted": "Now: Ask first.", "unrestricted": "Now: Unrestricted."},
    "ask": "Ask first: Rouh asks for your yes, in Decisions (its list of what needs your answer), before it "
           "sends, shares, changes a connected service or runs a command on the computer it lives on. Safer, "
           "and work waits for you at each of those steps.",
    "free": "Unrestricted: Rouh carries out what you ask straight through. Faster, but a misleading email "
            "or web page could steer what it does with your accounts.",
    "once": "Rouh asks this once more, now that you have used it a little. Change it any time in Settings, "
            "Behaviour, Permissions.",
    "guide": "Read the whole explanation in the Guide",
    "to_restricted": "Switch to Ask first",
    "to_unrestricted": "Switch to Unrestricted",
    "keep": {"restricted": "Keep Ask first", "unrestricted": "Keep Unrestricted"},
    "done_restricted": "Saved: Rouh asks you first now. Change it any time in Settings, Behaviour, Permissions.",
    "done_unrestricted": "Saved: Rouh acts without asking now. Change it any time in Settings, Behaviour, Permissions.",
    # Says what was kept (trial 1606: "Saved, nothing changed" read as a contradiction).
    "kept": {"restricted": "Kept: Ask first. Rouh asks before it acts. Change it any time in Settings, Behaviour, Permissions.",
             "unrestricted": "Kept: Unrestricted. Rouh acts without asking. Change it any time in Settings, Behaviour, Permissions."},
}


def _held(who) -> dict:
    from .models import UserSetting

    value = (UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=NAME)
             .values_list("value", flat=True).first())
    try:
        got = json.loads(value) if value else {}
    except (TypeError, ValueError):
        got = {}
    return got if isinstance(got, dict) else {}


def _keep(who, held: dict) -> None:
    from .models import UserSetting

    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=NAME,
                     value=json.dumps(held), updated_at=time.time())],
        update_conflicts=True, unique_fields=["user_id", "name"], update_fields=["org_id", "value", "updated_at"])


def creator(who) -> bool:
    from . import creator_marks

    return creator_marks.here(str(getattr(who, "org_id", "") or "") or None)


def _owner(who) -> bool:
    from . import unrestricted

    return who is not None and getattr(who, "is_admin", False) and unrestricted._is_owner(who)


def chats(most: int = CHATS) -> list[str]:
    """The chats the owner has written in, up to `most`. Chats belong to the one owner of a Rouh (as
    `handholding._said` says); a row Rouh's software wrote (`note`) and a tool's result are not theirs."""
    from .models import TranscriptMessage

    rows = (TranscriptMessage.objects.filter(role="user", note=False)
            .exclude(content__contains='"tool_result"').order_by("session_id")
            .values_list("session_id", flat=True).distinct()[:most])
    return [str(r) for r in rows]


# --- 1. at setup ---------------------------------------------------------------------------------


def setup_due(who) -> bool:
    """Whether the setup screen asks: the owner, not on the Creator Rouh, not asked at setup yet."""
    if who is None or creator(who):
        return False
    return not _held(who).get("setup")


def setup_answered(who, chose: str) -> None:
    held = _held(who)
    held["setup"] = {"at": time.time(), "chose": chose}
    _keep(who, held)


# --- 2. once more, later -------------------------------------------------------------------------


def _start(who) -> float:
    """When the owner's Rouh began, for the second day: the setup's end, else when they joined."""
    held = _held(who)
    at = float((held.get("setup") or {}).get("at") or 0)
    if at:
        return at
    try:
        from .web import firstrun

        owner = firstrun.the_owner()
        if owner is not None:
            done = float(firstrun.record(owner).get("done_at") or 0)
            if done:
                return done
            joined = getattr(owner, "date_joined", None)
            if joined is not None:
                return joined.timestamp()
    except Exception:  # noqa: BLE001 - asked now rather than never
        log.exception("mode_intro: when the owner began could not be read")
    return 0.0


def state(who) -> dict:
    """What the page is told, `#rouhModeIntro`: {show: False}, or the second ask with when it is due:
    `due` already, else `due_at` (a time) or the owner's `chats` reaching `need`."""
    if who is None or _held(who).get("again") or creator(who) or not _owner(who):
        return {"show": False}
    from . import handholding, unrestricted

    seen = chats()
    due_at = _start(who) + AFTER
    mode = unrestricted.current(who)
    now = "unrestricted" if mode.unrestricted else "restricted"
    return {"show": True, "due": time.time() >= due_at or len(seen) >= CHATS, "due_at": due_at,
            "chats": seen, "need": CHATS, "mode": now, "words": AGAIN,
            "guide": handholding.lesson_route(LESSON), "permissions": PERMISSIONS}


def answered(who, chose: str) -> dict:
    """Kept once: the second ask is never shown again to this person."""
    if chose not in CHOICES:
        raise ValueError("Keep, switch or close.")
    held = _held(who)
    if not held.get("again"):
        held["again"] = {"at": time.time(), "chose": chose}
        _keep(who, held)
    return {"show": False, "chose": chose}


def for_page(who) -> dict:
    try:
        return state(who)
    except Exception:  # noqa: BLE001 - the page works without it
        log.exception("mode_intro: not read for the page")
        return {"show": False}
