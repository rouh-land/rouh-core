"""What a Connected Rouh tells rouh.land when an update of its code did not go in, so that the makers
repair the cause without anybody having to write to them.

‹owner›, 30 December 2026, after learning of a failed update from the person whose Rouh it was: "When an
update doesn't go in on anyone's Rouh, you should notice it yourself, fix it right away and tell me ...
Is it possible without intruding people's privacy?"

**Three facts and no more** (`facts`), beside the version (`version_report`), in a header of their own
(`HEADER`): the number of the release it tried; which of Rouh's own published changes it stopped at, by
that change's public id; and why, as one word of the fixed list `WHY`. Never the words of the reason,
which may name a file or a change of the owner's, never an error, a file, the owner's own code or changes, a chat, a
name, or how anything is used. The word is picked here by code from what the update wrote down
(`reason`), and what fits none of them is "other".

**At once.** An update that fails makes the check-in there and then (`owner_line`, as its owner is told), and the fifteen-minute beat makes it if that could not (`moved`). The older fact,
whether an update is stuck, goes at once in the same way.

**The version's switch covers it.** There is no switch of its own: with "Tell rouh.land its version" off
(`version_report.on`), nothing of this is sent and rouh.land empties what it had. An Independent Rouh makes
no check-in, so it sends nothing. rouh.land keeps the latest answer only.

**Nobody's is sent before they were told**, as with the apps (`apps_report`): a Rouh connected before this
code tells its owner first and starts `NOTICE_S` later; one connected by this code was told as it connected.

**Who reads it.** Only the Rouh that makes the releases, as data checked again against the same forms
(`fleet_updates`). And where a Rouh sends nothing, its owner can send the details themselves (`details`,
`send`): every word is shown first, theirs to change, and goes only on their press.
"""
from __future__ import annotations

import json
import logging
import re
import time

log = logging.getLogger("rouh.update_report")

HEADER = "X-Rouh-Update"
#: How long after the notice the first report goes.
NOTICE_S = 3 * 86400
FROM = "update_report:"
TOLD = "update_report:told:"
#: The notice that tells the owner first: its kind, and where it leads. The version's switch settles it.
NOTICE, NOTICE_LINK = "update-report", "/anatomy/your-rouh/this-rouh"
CHANGES = "/anatomy/meta/changes"
#: What a person writes to when their Rouh cannot send for them.
WRITE_TO = "hello@rouh.land"

#: Every reason there is, in the words a person reads. rouh.land and the Rouh that makes the releases take
#: these and nothing else (rouh-land `birth/update_said.py` holds the same list).
WHY = {
    "fit": "a change could not be fitted to that Rouh's own changes",
    "checks": "the new version did not pass its checks there",
    "database": "the new version's change to the database did not work there",
    "time": "getting the new version ready took too long",
    "put-back": "the new version came in and Rouh did not work on it, so it went back",
    "screen": "the new version came in and its screen did not open, so it went back",
    "core": "the part of Rouh that checks changes was too old, or did not answer",
    "download": "the new version could not be fetched or read",
    "own-work": "there was unfinished work in that Rouh's own code",
    "cut-off": "the update ended before it was finished",
    "other": "for a reason that is not on the list",
    # These are the owner's own choice or plan: nothing of Rouh's is broken.
    "plan": "it waits for its owner's own Claude or ChatGPT plan",
    "undone": "its owner took the new version out again",
}
#: The words of `WHY` that are no fault of Rouh's.
OWNERS = ("plan", "undone")

_NUMBER = re.compile(r"\d{1,5}\.\d{1,5}\.\d{1,5}", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}", re.ASCII)

#: From what the update wrote down to one word. The first that fits; read only here, never sent.
_REASONS = [(word, re.compile(rx, re.I)) for word, rx in (
    ("plan", r"needs a frontier model|Claude or ChatGPT plan|plan here is used up|own plan cannot answer|no owner whose agent rule|agent rule is missing"),
    ("own-work", r"uncommitted work"),
    ("time", r"took longer than|needs more time"),
    ("database", r"rehearsal did|protected rehearsal|the migration lost|did not pass the protected|database, and its newest copy"),
    ("checks", r"^The release did not pass its checks"),
    ("fit", r"adapting job|asked \d+ times to fit|its own version of|no change of its own|own commits could not|could not merge|larger adaptation|copied exactly"),
    ("core", r"needs the protected core|core never|core did not say|another update holds"),
    ("checks", r"did not pass|protected core refused|What failed"),
    ("download", r"git fetch failed|could not be (?:reached|read|downloaded)|not a continuation|no record of its installed|libraries"),
    ("cut-off", r"\bended \(|before it finished|did not say why"),
)]


def reason(said: str) -> str:
    """One word of `WHY` for what the update wrote down of why it stopped."""
    return next((word for word, rx in _REASONS if rx.search(str(said or ""))), "other")


# --- what is sent -------------------------------------------------------------------------------------


def _doctor() -> bool:
    """Whether Rouh itself put the running code back, rather than its owner. Unknown counts as Rouh."""
    from . import guardface

    try:
        return bool(guardface.ask("status", timeout=10).get("notice"))
    except (guardface.Refused, guardface.Unavailable):
        return True


def facts() -> dict:
    """{"tried", "change", "why"}, as it is sent: all empty when nothing failed or an update is on its way."""
    from . import code_evolution, code_update as u

    nothing = {"tried": "", "change": "", "why": ""}
    s = u.state()
    if u._updating(s):
        return nothing
    last = s.get("last") or {}
    where = code_evolution.shown().get("stuck") or {}
    release = str(last.get("release") or "")
    tried = u.number_of(u.current(release)) or u.number_of(release)
    held = (s.get("screen_hold") or {}).get("releases") or []
    if release and release in held:
        why, change = "screen", ""
    elif where:
        change = str(where.get("master") or "")
        why = ("put-back" if _doctor() else "undone") if where.get("put_back") else \
            "plan" if where.get("plan_wait") else reason(where.get("reason"))
    elif back := getattr(code_evolution, "stepped_back", dict)():
        # It runs an earlier release, in the place of one that did not pass there: that one still needs a repair.
        tried, change, why = str(back.get("number") or ""), str(back.get("change") or ""), reason(back.get("reason"))
    elif last and not last.get("ok") and (not tried or tried != u.number_here()):
        why, change = reason(last.get("said")), ""
    else:
        return nothing
    # Only ever a published change and a published number, whatever the records say.
    return {"tried": tried if _NUMBER.fullmatch(tried) else "", "change": change if _COMMIT.fullmatch(change) else "", "why": why}


def failing(got: dict) -> bool:
    return bool(got.get("why")) and got["why"] not in OWNERS


# --- when it may be sent ------------------------------------------------------------------------------


def _get(key: str) -> str | None:
    from .models.memory import AppState

    row = AppState.objects.filter(key=key).first()
    return None if row is None else row.value


def _put(key: str, value: str) -> None:
    from .models.memory import AppState

    AppState.objects.update_or_create(key=key, defaults={"value": value})


def begins(org: str) -> float | None:
    """From when it may be sent, or None while the owner has not been told."""
    try:
        return float(_get(FROM + str(org)) or "")
    except ValueError:
        return None


def begun(org: str) -> bool:
    start = begins(org)
    return start is not None and start <= time.time()


def starts_words(org: str, who) -> str:
    """For Your Rouh: the day it begins, or "" once it has."""
    from . import evolution

    start = begins(org)
    if start is not None and start <= time.time():
        return ""
    return evolution.when_words(start, who).partition(",")[0] if start else "three days after a notice here"


def told(org: str) -> None:
    """The owner was just told of this: where they connected this Rouh, or by their own press of the switch
    that says it. Never a reason for either to fail: then the notice tells them."""
    try:
        _put(FROM + str(org), str(time.time()))
    except Exception:  # noqa: BLE001 - `headers` tells them with a notice
        log.exception("that the owner was told of the update report could not be kept")


def _tell(org: str) -> bool:
    """The notice to the owner, once. False when there was nobody to tell."""
    from . import birth, notices
    from .models import User
    from .runtime import tenancy

    owner_id = birth._owner_of(org)["user_id"]
    user = User.objects.filter(pk=owner_id).first() if owner_id else None
    if user is None:
        return False
    # None is a notice this owner already has: they were told.
    notices.post(tenancy.current(user), title="In three days, rouh.land is told when an update of your Rouh fails",
                 body="So Rouh's makers can repair it without you having to write. Say no on Your Rouh.",
                 details="Three things, only when an update does not go in: which version it tried, which of Rouh's own published "
                         "changes it stopped at, and why, as one reason from a fixed list. Never your own changes, an error's words, a file, "
                         "a chat or a name. It goes with your Rouh's version, and the same switch turns both off.",
                 link=NOTICE_LINK, link_label="Open Your Rouh", kind=NOTICE, key=f"{NOTICE}:{org}")
    return True


def on(org: str) -> bool:
    """Whether it may be sent at all. The Rouh that makes the releases has nobody to tell."""
    from . import code_update, version_report

    return version_report.on(org) and not code_update.makes_releases()


def headers(org: str) -> dict:
    """What `birth.check` adds to its request: the header, or nothing when no update failed, it is switched off, or
    the owner has not known of it for `NOTICE_S`. Never a reason for the check-in to fail."""
    try:
        if not on(org):
            return {}
        start = begins(org)
        if start is None:
            if _tell(org):
                _put(FROM + str(org), str(time.time() + NOTICE_S))
            return {}
        if time.time() < start:
            return {}
        got = facts()
        return {HEADER: json.dumps(got, separators=(",", ":"))} if got["why"] else {}
    except Exception:  # noqa: BLE001 - the check-in goes on without it
        log.exception("whether this Rouh's update failed could not be read for rouh.land; not sent")
        return {}


# --- at once ------------------------------------------------------------------------------------------


def kept(org: str, sent: dict) -> None:
    """rouh.land answered a check-in that carried these headers: what it was told of a failure."""
    from . import version_report

    stuck = json.loads(sent[version_report.HEADER]).get("stuck") if sent.get(version_report.HEADER) else None
    _put(TOLD + str(org), json.dumps({"stuck": stuck, "update": json.loads(sent[HEADER]) if sent.get(HEADER) else None}))


def _was(org: str) -> dict:
    try:
        got = json.loads(_get(TOLD + str(org)) or "{}")
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


def moved(org: str) -> bool:
    """Whether an update has failed that rouh.land was not told of, so the check-in is made now and not up
    to six hours later. An update that is on its way again is no news: the version says when it is in."""
    from . import version_report

    if not on(org):
        return False
    was = _was(org)
    if version_report._stuck() and was.get("stuck") is not True:
        return True
    if not begun(org):
        return False
    now = facts()
    return failing(now) and now != was.get("update")


def _org() -> str:
    from . import relay

    return str(getattr(relay.owner(), "org_id", "") or "")


def tell_land() -> bool:
    """An update has just failed: rouh.land is told now, where this Rouh tells it. Never raises."""
    from . import birth

    try:
        org = _org()
        return bool(org) and bool(birth.check(org).get("checked"))
    except Exception:  # noqa: BLE001 - the beat tries again within fifteen minutes
        log.exception("rouh.land could not be told of the failed update now")
        return False


# --- what the owner can do ----------------------------------------------------------------------------


def makers_know(org: str) -> bool:
    """Whether rouh.land has been told of the failure that stands now."""
    from . import birth, version_report

    row = birth.current(org)
    if row is None or not row.registry_id or not version_report.on(org):
        return False
    was = _was(org)
    return was.get("stuck") is True or failing(was.get("update") or {})


def owner_line(org: str = "") -> str:
    """The last words of the notice that an update failed: what its owner can do. rouh.land is told at the
    same moment, where this Rouh tells it."""
    if facts()["why"] in OWNERS:
        return ""           # what stopped it is theirs, and the reason before this says so
    org = org or _org()
    if moved(org):
        tell_land()         # said first, so that what the owner reads is so
    if makers_know(org):
        return ("Nothing for you to do: Rouh tries again by itself, and Rouh’s makers have been told that it did not go in, "
                "with nothing of yours in what was sent.")
    return ("Rouh tries again by itself. Rouh’s makers do not know of this, because your Rouh has not told them. If it keeps failing, "
            "you can tell them yourself: open Changes (Anatomy, Meta) and press See the details. You read every word before anything is sent.")


def card(who) -> dict | None:
    """For Meta, Changes: {"known"} when an update has failed, else None. Never a reason for the page to fail."""
    try:
        return {"known": makers_know(str(who.org_id))} if failing(facts()) else None
    except Exception:  # noqa: BLE001 - the page says the rest without it
        log.exception("whether an update failed could not be read for Changes")
        return None


def details(who) -> dict:
    """What the owner could send of the failure that stands now, every word of it, and what goes with it.
    {"there": False} when nothing failed."""
    from . import code_evolution, code_update as u, feedback, genepool, version_report

    got, s = facts(), u.state()
    if not failing(got):
        return {"there": False}
    last, where = s.get("last") or {}, code_evolution.shown().get("stuck") or {}
    row = next((r for r in code_evolution.ledger().get("changes", []) if where and r.get("master") == where.get("master")), {})
    lines = ["An update of my Rouh did not go in.", "",
             f"It runs: Rouh {version_report._version().partition('+')[0]}",
             f"It tried: {('Rouh ' + got['tried']) if got['tried'] else last.get('label') or 'the newest version'}"]
    if where:
        lines += [f"It stopped at Rouh’s change: {where.get('purpose')} ({str(where.get('master'))[:12]})",
                  f"Tried: {where.get('tries') or 1} times"]
        if row.get("files"):
            lines.append("Files that change is in: " + ", ".join(row["files"][:12]) + (" and more" if len(row["files"]) > 12 else ""))
    said = str(where.get("reason") or last.get("said") or WHY[got["why"]])
    lines += ["Why, in my Rouh’s words:", said[:3000]]
    mem = genepool.membership(str(who.org_id))
    can = mem is not None and mem.status == "member" and feedback.on(str(who.org_id))
    email = feedback._sender_email(who.user_id)
    return {"there": True, "text": "\n".join(lines), "can_send": can, "write_to": WRITE_TO,
            "with": ", ".join(x for x in ("your name" + (f" ({who.name})" if getattr(who, "name", "") else ""),
                                          f"your email ({email})" if email else "", "this Rouh’s name") if x)}


def send(who, text: str) -> dict:
    """The owner's press: these words, as they left them, to Rouh's makers by the way Feedback goes."""
    from . import feedback
    from .code_update import Refused

    text = str(text or "").strip()
    if not text:
        raise Refused("There is nothing to send.")
    try:
        got = feedback.add(who, body=text, page=CHANGES)
    except feedback.Refused as exc:
        raise Refused(str(exc)) from None
    feedback.send_due(str(who.org_id), only=got["id"], wait=feedback.SEND_NOW)
    now = feedback.one(who, got["id"]) or {}
    return {"sent": bool(now.get("status")), "said": "Sent to Rouh’s makers" if now.get("status") else
            "Kept, and sent to Rouh’s makers as soon as rouh.land can be reached"}
