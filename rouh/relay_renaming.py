"""Change, on Your Rouh's URL card (19 November 2026): how many changes are left and when the next is
allowed, the change itself (`change_name`), the thread that follows it until the new name answers from
outside or puts the old one back, and what the card draws meanwhile (`rename_status`).

Taking a name at all is `rouh/relay_names.py`.
"""
from __future__ import annotations

import contextlib
import logging
import threading
import time

log = logging.getLogger("rouh.relay")

# Petar: "make sure people can change their rouh.page link through their rouh settings ... there
# should be a "Change/update" link next to my current link." The address shown is the chosen one
# once it works, else the born one; Change takes a new chosen name the way `choose_name` does
# (rouh.land checks it, keeps it for this Rouh only, and lets the old chosen name rest for
# `NAME_HELD_DAYS` days before anyone else may take it), then watches the relay route, the
# certificate and the check from outside. When the new name is not working after `NAME_PATIENCE`,
# the old name is taken back, so the person is never left without the address they had. The born
# name is rouh.land's for good and keeps answering throughout: it is the floor under all of this.

#: How many changes of the name a Rouh may make in any `CHANGES_DAYS` days, a rolling window (Petar,
#: 19 November 2026: at most 2 name changes, "so it is not 24h it is 15 days"). Going back to the born
#: name is a change too. Only a change that worked counts: a name counts once it answers from outside,
#: never when it is asked for (Petar, 21 December 2026, `_count_change`). rouh.land keeps the count that
#: refuses; when it sends it, it is the one shown (`_keep_land_changes`).
CHANGES_ALLOWED = 2
CHANGES_DAYS = 15
CHANGES_WINDOW = CHANGES_DAYS * 24 * 3600.0
#: How long a chosen name that was given up is kept for this Rouh before anyone else may take it.
#: rouh.land's rule (rouh-land/rouh-land, `birth/relay.py`, `QUARANTINE_DAYS`); this is what Rouh says.
#: 30 days, 15 from 19 November 2026, 30 again from 7 December 2026, when every link moved onto the
#: chosen name, so a renamed Rouh's old links never land on a stranger's Rouh for a month.
NAME_HELD_DAYS = 30
#: How often the change is looked at while it is on its way.
RENAME_LOOK = 3.0
#: How long the result of a change stays on the card unless the person closes it.
RENAME_SHOWN = 15 * 60.0


def changes_made(held: dict | None = None, now: float | None = None) -> list[float]:
    """When each change of the name in the last `CHANGES_WINDOW` was made, oldest first."""
    held = relay.read() if held is None else held
    now = time.time() if now is None else now
    out = []
    # rouh.land's count, when it sent one, is the one that refuses; else this Rouh's own.
    kept = held.get("land_changes") if held.get("land_changes") is not None else held.get("name_changes")
    for at in kept or []:
        try:
            at = float(at)
        except (TypeError, ValueError):
            continue
        if now - relay.CHANGES_WINDOW < at <= now + 60:
            out.append(at)
    return sorted(out)


#: How long a refusal for too many changes, from a rouh.land that sends no count, holds the card at none left.
LAND_REFUSED_FOR = 3600.0


def changes_left(held: dict | None = None, now: float | None = None) -> dict:
    """{left, limit, days, next_at, back_at}: how many changes may still be made now; when the next
    one is allowed once none are left (0 while one is); and when the oldest change counted stops
    counting, which gives one back (0 when none is counted)."""
    held = relay.read() if held is None else held
    now = time.time() if now is None else now
    made = relay.changes_made(held, now)
    left = max(0, relay.CHANGES_ALLOWED - len(made))
    next_at = 0.0 if left else made[len(made) - relay.CHANGES_ALLOWED] + relay.CHANGES_WINDOW
    refused_at = float(held.get("land_refused_at") or 0)
    if left and held.get("land_changes") is None and now - refused_at < relay.LAND_REFUSED_FOR:
        # rouh.land said no change is left and sent no count: the card says the same, never "Both are left".
        left, next_at = 0, refused_at + relay.LAND_REFUSED_FOR
    return {"left": left, "limit": relay.CHANGES_ALLOWED, "days": relay.CHANGES_DAYS, "next_at": next_at,
            "back_at": made[0] + relay.CHANGES_WINDOW if made else 0.0, "held_days": relay.NAME_HELD_DAYS}


def _when(at: float, zone=None) -> str:
    """A date and time as the person reads it on their own clock: "today at 14:05", "tomorrow at
    09:30", "on Friday 4 December at 19:32"."""
    from datetime import datetime

    if zone is None:
        with contextlib.suppress(Exception):
            from . import clock

            zone = clock.zone()
    then = datetime.fromtimestamp(at, zone)
    today = datetime.now(zone).date()
    day = ("today" if then.date() == today else "tomorrow" if (then.date() - today).days == 1
           else "on " + then.strftime("%A %-d %B"))
    return f"{day} at {then.strftime('%H:%M')}"


def _count_change(at: float, name: str) -> None:
    """Write a change down as made, once it works: the chosen name answering from outside, or the
    born name alone again (Petar, 21 December 2026: an attempt that never worked counted). rouh.land
    is told the same, so its count is of names that went live too (`_tell_land_live`)."""
    with relay._LOCK:
        held = relay.read()
        kept = [a for a in relay.changes_made(held) if a != at] + [at]
        relay._change(name_changes=kept[-(relay.CHANGES_ALLOWED * 4):], land_refused_at=None)
    relay._tell_land_live(name)


def _tell_land_live(name: str) -> None:
    """Tell rouh.land that ``name`` ("" for the born one alone) works now, so it counts that change
    and only changes that went live. A rouh.land from before it answers 404, and is let be."""
    def tell():
        try:
            relay._signed_post("name/live", {"name": name})
        except Exception as exc:  # noqa: BLE001 - only rouh.land's count is behind until it can be told
            log.info("relay: rouh.land was not told %s works: %s", name or "the born name", exc)

    threading.Thread(target=tell, name="relay-name-live", daemon=True).start()


def _too_many(said: str) -> bool:
    """Whether rouh.land refused a name because this Rouh changed it too often."""
    return "changed its name" in said and "days" in said


def _keep_land_changes(answer: dict, refused: bool = False) -> None:
    """rouh.land's own count of this Rouh's name changes, from any answer that carries it
    (``changes``: {"made": [unix times]}), is the one the card shows: rouh.land is what refuses.
    A refusal for too many changes from a rouh.land that sends no count is kept as such, for an hour."""
    got = answer.get("changes")
    if isinstance(got, dict) and isinstance(got.get("made"), list):
        made = []
        for at in got["made"]:
            with contextlib.suppress(TypeError, ValueError):
                made.append(float(at))
        relay._change(land_changes=sorted(made), land_changes_at=time.time(), land_refused_at=None)
    elif refused:
        relay._change(land_refused_at=time.time())


def change_name(text: str, user=None, zone=None) -> dict:
    """Change the address to ``text`` (the part before the relay's domain). The born name typed
    back gives up the chosen one. Answers at once; `rename_status` says how it goes.

    At most `CHANGES_ALLOWED` changes in any `CHANGES_WINDOW`: one more is refused before anything
    is touched, saying when the next is allowed on the person's clock (``zone``)."""
    name = relay.plain_name(text)
    bad = relay._shape_problem(name) if name else relay.NAME_SHAPE
    if bad:
        raise relay.Refused(bad)
    with relay._LOCK:  # one change at a time: a second press is not a second claim
        held = relay.read()
        room = relay.changes_left(held)
        if not room["left"]:
            raise relay.Refused(f"You have changed your address {relay.CHANGES_ALLOWED} times in the last {relay.CHANGES_DAYS} days, "
                                f"which is the most there may be. You can change it again "
                                f"{relay._when(room['next_at'], zone)}.")
        host = str(held.get("hostname") or "")
        if not host:
            raise relay.Refused("This Rouh has no address yet.")
        if not held.get("on"):
            raise relay.Refused("Turn the URL on first: a new address is set up through it.")
        if (held.get("rename") or {}).get("state") == "working":
            raise relay.Busy("Your address is already being changed.")
        old_chosen = str(held.get("chosen") or "")
        new_host = f"{name}.{relay.domain()}"
        to_born = new_host == host
        if (to_born and not old_chosen) or (not to_born and new_host == old_chosen):
            raise relay.Refused("That is already your address.")
        at = time.time()
        relay._change(rename={"from": relay.current_host(held) or host, "to": new_host, "back_to": old_chosen,
                              "at": at, "state": "working", "said": ""})
    try:
        relay.choose_name("" if to_born else name, user)
    except relay.Refused as exc:
        relay._change(rename=None)
        raise relay.Refused(str(exc)) from None
    # Counted only once it works (`_count_change`, from `check_chosen_from_outside`), never at the claim.
    if to_born:
        relay._rename_end("done", f"{host} is your address again.")
    else:
        relay._watch_rename_soon()
    return relay.rename_status()


def _rename_end(state: str, said: str) -> None:
    with relay._LOCK:
        r = dict(relay.read().get("rename") or {})
        if r:
            relay._change(rename={**r, "state": state, "said": said, "ended_at": time.time()})


def rename_seen() -> None:
    """Close the result of a change on the card; one still on its way is left alone."""
    with relay._LOCK:
        if (relay.read().get("rename") or {}).get("state") != "working":
            relay._change(rename=None)


def _roll_back(r: dict, why: str) -> None:
    """The new name did not come up: take the old chosen name back (or none, for the born one).
    rouh.land lets a Rouh take back a name it gave up, at once. If even that is refused, the
    chosen name is given up, which leaves the born name, which always answers."""
    back = str(r.get("back_to") or "")
    label = back[: -len(relay.domain()) - 1] if back.endswith("." + relay.domain()) else ""
    born = str(relay.read().get("hostname") or "")
    log.warning("relay: %s did not come up (%s); going back to %s", r.get("to"), why, back or born)
    try:
        relay.choose_name(label)
        relay._rename_end("rolled_back", f"{r.get('to')} did not start working, so {back or born} is your address "
                                   f"again." + (f" What Rouh saw: {why}" if why else ""))
        return
    except relay.Refused as exc:
        first = str(exc)
    try:
        relay.choose_name("")
        relay._rename_end("rolled_back", f"{r.get('to')} did not start working, and rouh.land would not give "
                                   f"{back} back ({first}), so {born} is your address again."
                                   + (f" What Rouh saw: {why}" if why else ""))
    except relay.Refused as exc:
        relay._rename_end("failed", f"{r.get('to')} did not start working and could not be undone ({exc}). "
                              f"{born} still works." + (f" What Rouh saw: {why}" if why else ""))


def _watch_rename() -> None:
    """Follows a change until the new name answers from outside, or puts the old one back."""
    while True:
        try:
            held = relay.read()
            r = held.get("rename") or {}
            if r.get("state") != "working":
                return
            to = str(r.get("to") or "")
            if str(held.get("chosen") or "") != to:
                # Chosen again somewhere else (Rouh for Mac's address page): that one is followed there.
                relay._rename_end("done", f"Your address was changed again, to {held.get('chosen') or held.get('hostname')}.")
                return
            progress = relay.name_progress(held)
            if progress["state"] == "ready":
                relay._rename_end("done", f"{to} is your address now.")
                return
            if progress["state"] == "failed" or not held.get("on"):
                why = relay._name_detail(held) if held.get("on") else "The URL was turned off while it was being set up."
                relay._roll_back(r, why)
                return
        except Exception:  # noqa: BLE001 - looked at again; the supervisor goes on either way
            log.exception("relay: following the address change tripped")
        time.sleep(relay.RENAME_LOOK)


def _watch_rename_soon() -> None:
    with relay._LOCK:
        if relay._RENAME_THREAD is not None and relay._RENAME_THREAD.is_alive():
            return
        relay._RENAME_THREAD = threading.Thread(target=relay._watch_rename, name="relay-rename", daemon=True)
        relay._RENAME_THREAD.start()


def rename_status(held: dict | None = None, now: float | None = None) -> dict | None:
    """The change on its way, or its result for a while after: what the card draws under the
    address. Its steps: rouh.land, the relay's route, the certificate, the check from outside."""
    held = relay.read() if held is None else held
    now = time.time() if now is None else now
    r = held.get("rename") or {}
    if not r:
        return None
    state = str(r.get("state") or "")
    if state != "working" and now - float(r.get("ended_at") or 0) > relay.RENAME_SHOWN:
        return None
    to = str(r.get("to") or "")
    since = float(r.get("at") or 0)
    certified = to in relay._cert_names(held)
    routed = certified or float(held.get("name_routed_at") or 0) >= since
    checked = certified and float(held.get("chosen_ok_at") or 0) >= since and held.get("chosen") == to
    steps = [("land", "The new name is yours on rouh.land", True),
             ("route", "The relay routes it here", routed),
             ("cert", "Its own certificate, from Let's Encrypt", certified),
             ("check", "It answers from outside", checked or state == "done")]
    out, current = [], True
    for key, words, done in steps:
        step = "done" if done or state == "done" else ("working" if current and state == "working" else "waiting")
        if step != "done":
            current = False
        out.append({"key": key, "words": words, "state": step})
    if state in ("rolled_back", "failed"):
        for s in out:
            if s["state"] != "done":
                s["state"] = "failed"
                break
    return {"state": state, "from": str(r.get("from") or ""), "to": to, "back_to": str(r.get("back_to") or ""),
            "since": since, "until": since + relay.NAME_PATIENCE, "said": str(r.get("said") or ""), "steps": out,
            "detail": relay._name_detail(held) if state == "working" else ""}


# Imported last: `relay` imports this module at its own bottom, so either loads first. Every name of the
# relay's is read there at the moment of use, so one set on `relay` is the one used here.
from . import relay  # noqa: E402
