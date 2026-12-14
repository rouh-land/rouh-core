"""Eight genes for somebody's first hours with Rouh (night 72 of the ledger, 14 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." Most come from what testers tripped on (the trial problems): a press
that opened another tab and seemed to do nothing, a pasted key with a space round it, an
address only this computer can open, a long screen with no search and no way to its parts. Each
has its own switch, and each lives in the page (the night 72 part of `rouh/static/app/new_here.js`):

- **A press that opens another tab says so** (`new_tab_said`, invisible). A link or a button that
  opens another browser tab says beside it "Opened in a new tab: <site>", and if the browser
  blocked the tab, says that.
- **A pasted code or address loses the spaces around it** (`paste_trim`, invisible). A key, a
  token, a code or an address pasted into a one-line box on a screen beside the chat, with spaces
  or a new line around it, goes in without them.
- **An address only this computer can open says so** (`this_computer_only`, shows up by itself).
  An address on a screen beside the chat that starts with localhost or 127.0.0.1 gets one line
  under it: only this computer can open it, not a phone and not a service on the internet.
- **The quicker way to a screen, said once** (`quicker_way`, shows up by itself). The second time a
  screen that G and a letter reaches (`go_keys`, `rouh/first_bright.py`) is opened from the menu,
  on a computer, a line under its head says "Quicker next time: press G, then S", once a screen.
- **Find on this screen** (`find_on_screen`, you ask for it). Find in a screen's head opens a box
  that marks every match on the screen, says "2 of 7" and steps through them.
- **The parts of this screen, one press each** (`screen_parts`, you ask for it). Contents in the head
  of a screen with three or more headings lists them; one press goes to that part.
- **Text size for the screens beside the chat** (`screen_text_size`, changes how you work). Aa in a
  screen's head sets Normal, Bigger or Biggest for every screen beside the chat, on this device.
- **Type in the open menu to find a screen** (`menu_type_find`, changes how you work). With the
  menu open, letters typed narrow it to the screens whose names have them, from every group; Enter
  opens the first.

What they remember is kept in the browser of the device, never in the database. The page is told
which are on in `#rouhFirstSteady` (`for_page`) and reports each use through ``POST /api/first-steady``
(`rouh/web/first_steady.py`). No model is asked.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "new_tab_said": ("A press that opens another tab says so", ("told",)),
    "paste_trim": ("A pasted code or address loses the spaces around it", ("trimmed",)),
    "this_computer_only": ("An address only this computer can open says so", ("why",)),
    "quicker_way": ("The quicker way to a screen, said once", ("took",)),
    "find_on_screen": ("Find on this screen", ("found",)),
    "screen_parts": ("The parts of this screen, one press each", ("jumped",)),
    "screen_text_size": ("Text size for the screens beside the chat", ("changed",)),
    "menu_type_find": ("Type in the open menu to find a screen", ("opened",)),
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
    """What `#rouhFirstSteady` tells the page: which are on."""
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
    if switch == "new_tab_said":
        evolution.used("new_tab_said", "told", who=who, detail=detail)
    elif switch == "paste_trim":
        evolution.used("paste_trim", "trimmed", who=who, detail=detail)
    elif switch == "this_computer_only":
        evolution.used("this_computer_only", "why", who=who, detail=detail)
    elif switch == "quicker_way":
        evolution.used("quicker_way", "took", who=who, detail=detail)
    elif switch == "find_on_screen":
        evolution.used("find_on_screen", "found", who=who, detail=detail)
    elif switch == "screen_parts":
        evolution.used("screen_parts", "jumped", who=who, detail=detail)
    elif switch == "screen_text_size":
        evolution.used("screen_text_size", "changed", who=who, detail=detail)
    else:
        evolution.used("menu_type_find", "opened", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
