"""Eight genes for somebody's first hours with Rouh (night 70 of the ledger, 12 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." None of them shows anything by itself: each is quiet, or waits for a
press. Each has its own switch, and each lives in the page (the night 70 part of
`rouh/static/app/new_here.js`):

- **The screen you had open comes back** (`canvas_back`, invisible). Rouh opened again at its plain
  address, with nothing beside the chat, opens the screen that was beside it last time on this
  device, if that was within 12 hours. A link that names a screen always wins.
- **Back to your place on a long screen** (`read_spot`, invisible). A long screen beside the chat
  (the Guide's path, a part of Settings) opens again where it was read to, on this device, for a day.
- **Words typed in a setting and not saved are kept** (`unsaved_kept`, invisible). What was typed in a
  card of Settings and not saved is put back when the card is seen again, with a line under its Save
  saying so. Never a key, a token, a secret or a password.
- **Put a saved setting back** (`setting_undo`, you ask for it). For a minute after a card's Save
  changed something, Put it back under it saves what was there before.
- **Keep this screen, for Search** (`keep_screen`, you ask for it). Keep in a screen's own head; the
  kept screens head Search before anything is typed.
- **Copy a link to this screen** (`screen_link`, you ask for it). Link in a screen's own head copies
  its address, to send to whoever set Rouh up.
- **Places you opened lately, in Search** (`recent_places`, changes how you work). Search, before
  anything is typed, lists the screens opened lately on this device under the latest chats.
- **G then a letter goes to a screen** (`go_keys`, changes how you work). G then G the Guide, S
  Settings, T the task browser, D Decisions, H Today, C the chat box; listed under ?.

What they remember is kept in the browser of the device, never in the database. The page is told
which are on in `#rouhFirstBright` (`for_page`) and reports each use through ``POST /api/first-bright``
(`rouh/web/first_bright.py`). No model is asked.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "canvas_back": ("The screen you had open comes back", ("stayed",)),
    "read_spot": ("Back to your place on a long screen", ("read_on",)),
    "unsaved_kept": ("Words typed in a setting and not saved are kept", ("saved",)),
    "setting_undo": ("Put a saved setting back", ("put_back",)),
    "keep_screen": ("Keep this screen, for Search", ("kept", "opened")),
    "screen_link": ("Copy a link to this screen", ("copied",)),
    "recent_places": ("Places you opened lately, in Search", ("opened",)),
    "go_keys": ("G then a letter goes to a screen", ("went",)),
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the eight that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who) -> dict:
    """What `#rouhFirstBright` tells the page: which are on."""
    return {"on": on_for(who)}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the eight used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "canvas_back":
        evolution.used("canvas_back", "stayed", who=who, detail=detail)
    elif switch == "read_spot":
        evolution.used("read_spot", "read_on", who=who, detail=detail)
    elif switch == "unsaved_kept":
        evolution.used("unsaved_kept", "saved", who=who, detail=detail)
    elif switch == "setting_undo":
        evolution.used("setting_undo", "put_back", who=who, detail=detail)
    elif switch == "keep_screen" and event == "kept":
        evolution.used("keep_screen", "kept", who=who, detail=detail)
    elif switch == "keep_screen":
        evolution.used("keep_screen", "opened", who=who, detail=detail)
    elif switch == "screen_link":
        evolution.used("screen_link", "copied", who=who, detail=detail)
    elif switch == "recent_places":
        evolution.used("recent_places", "opened", who=who, detail=detail)
    else:
        evolution.used("go_keys", "went", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
