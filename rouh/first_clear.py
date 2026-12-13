"""Eight genes for somebody's first hours with Rouh (night 71 of the ledger, 13 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." Most come from what testers tripped on (the trial problems): floating
buttons over a screen's last lines, a row that opened out of sight, words they did not know, a
screen they could not find again in the menu. Each has its own switch, and each lives in the page
(the night 71 part of `rouh/static/app/new_here.js`):

- **Nothing floats over a screen's last lines** (`clear_bottom`, invisible). A screen beside the
  chat gets room at its end as tall as the menu circle and the cost chip that float over it, so its
  last lines scroll clear of them.
- **A part you open comes into view** (`opened_in_view`, invisible). A toggle or a row opened on a
  screen beside the chat, whose new words fall below the screen's bottom, is scrolled into sight.
- **Words a newcomer may not know, explained where they are** (`plain_terms`, shows up by itself).
  The first time a word such as API key, token, MCP or OAuth is on a screen beside the chat it is
  lightly underlined; pressed, its meaning in plain words opens under it. A fixed list, no model.
- **Where a screen is in the menu, over it** (`where_menu`, shows up by itself). A screen opened from
  a link, Search or its address, not from the menu, says under its head where it lives in the menu;
  pressed, the menu opens at that group with the row lit. Once found from the menu, it stops saying.
- **Copy what went wrong, for whoever helps you** (`copy_error`, you ask for it). An error notice
  has Copy for help: its words, the screen, the time and Rouh's version, ready to paste.
- **Back to the screen before** (`screen_back`, you ask for it). A screen opened from another has
  Back to that one in its head, for half an hour, where the screen has no Back of its own.
- **Your kept screens, in the menu** (`kept_menu`, changes how you work). Screens kept with Keep
  (`keep_screen`, `rouh/first_bright.py`) are listed at the top of the menu, one press each.
- **Pull a screen down to go back to the chat, on a phone** (`swipe_close`, changes how you work).
  Pulling a screen's head down shows the chat again, as Back to the chat at the top right does.

What they remember is kept in the browser of the device, never in the database. The page is told
which are on in `#rouhFirstClear` (`for_page`) and reports each use through ``POST /api/first-clear``
(`rouh/web/first_clear.py`). No model is asked.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "clear_bottom": ("Nothing floats over a screen's last lines", ("read_end",)),
    "opened_in_view": ("A part you open comes into view", ("shown",)),
    "plain_terms": ("Words a newcomer may not know, explained where they are", ("meant",)),
    "where_menu": ("Where a screen is in the menu, over it", ("found",)),
    "copy_error": ("Copy what went wrong, for whoever helps you", ("copied",)),
    "screen_back": ("Back to the screen before", ("back",)),
    "kept_menu": ("Your kept screens, in the menu", ("opened",)),
    "swipe_close": ("Pull a screen down to go back to the chat, on a phone", ("closed",)),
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
    """What `#rouhFirstClear` tells the page: which are on."""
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
    if switch == "clear_bottom":
        evolution.used("clear_bottom", "read_end", who=who, detail=detail)
    elif switch == "opened_in_view":
        evolution.used("opened_in_view", "shown", who=who, detail=detail)
    elif switch == "plain_terms":
        evolution.used("plain_terms", "meant", who=who, detail=detail)
    elif switch == "where_menu":
        evolution.used("where_menu", "found", who=who, detail=detail)
    elif switch == "copy_error":
        evolution.used("copy_error", "copied", who=who, detail=detail)
    elif switch == "screen_back":
        evolution.used("screen_back", "back", who=who, detail=detail)
    elif switch == "kept_menu":
        evolution.used("kept_menu", "opened", who=who, detail=detail)
    else:
        evolution.used("swipe_close", "closed", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "used"]
