"""Twenty genes for reading, copying and writing in a chat (night 82 of the ledger, 23 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." An answer reads as it was meant, what is copied out of it keeps its look,
and what is pasted, typed or dropped in arrives whole. None adds a button to a screen's head, drops
a notice by itself or takes over a gesture the device already uses.

The page is told which are on in `#rouhFirstSmooth` (`for_page`), and reports each use through
``POST /api/first-smooth`` (`rouh/web/first_smooth.py`). All of the work is the page's own
(app/new_here.js, app/cardblocks.js): nothing is read, kept or sent by the server for them.
"""
from __future__ import annotations

#: Each gene's switch: its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    # Invisible.
    "quote_look": ("A quote in an answer looks like a quote", ("read",)),
    "marks_look": ("No stray signs in an answer", ("read",)),
    "code_prose": ("Words in a code box fit the screen", ("read",)),
    "paste_rich": ("Pasted words keep their links and lists", ("pasted",)),
    "paste_unwrap": ("Text pasted from a PDF loses its broken lines", ("pasted",)),
    # Shows up by itself.
    "stop_there": ("A stopped answer says so, with a way back", ("again",)),
    "your_time": ("A time in another zone says yours", ("read",)),
    "your_units": ("Miles, pounds and Fahrenheit in your measures", ("read",)),
    "colour_dot": ("A colour's code shows its colour", ("read",)),
    "day_float": ("The day you are reading, while you scroll back", ("seen",)),
    # You ask for it.
    "copy_rich": ("A copied answer keeps its look where you paste it", ("copied",)),
    "quote_copy": ("Copy a quote by itself", ("copied",)),
    "mail_open": ("Open a drafted email in your own mail", ("opened",)),
    "date_ics": ("Put a date from an answer in your calendar", ("saved",)),
    "csv_table": ("A spreadsheet file opens as a table", ("opened",)),
    # Changes how you work.
    "box_sum": ("Sums worked out in the message box", ("written",)),
    "wrap_pick": ("Brackets and quotes go round selected words", ("wrapped",)),
    "list_tab": ("Tab moves a list line in and out", ("moved",)),
    "folder_drop": ("Drop a whole folder on the chat", ("dropped",)),
    "drag_out": ("Drag a file out of the chat to your computer", ("dragged",)),
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def for_page(who) -> dict:
    """What `#rouhFirstSmooth` tells the page: which are on for this person's organisation."""
    return {"on": [name for name in GENES if on(who, name)]}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the twenty used, as the page saw it: counted, nothing else. False for one not known, an
    event it does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "quote_look":
        evolution.used("quote_look", "read", who=who, detail=detail)
    elif switch == "marks_look":
        evolution.used("marks_look", "read", who=who, detail=detail)
    elif switch == "code_prose":
        evolution.used("code_prose", "read", who=who, detail=detail)
    elif switch == "paste_rich":
        evolution.used("paste_rich", "pasted", who=who, detail=detail)
    elif switch == "paste_unwrap":
        evolution.used("paste_unwrap", "pasted", who=who, detail=detail)
    elif switch == "stop_there":
        evolution.used("stop_there", "again", who=who, detail=detail)
    elif switch == "your_time":
        evolution.used("your_time", "read", who=who, detail=detail)
    elif switch == "your_units":
        evolution.used("your_units", "read", who=who, detail=detail)
    elif switch == "colour_dot":
        evolution.used("colour_dot", "read", who=who, detail=detail)
    elif switch == "day_float":
        evolution.used("day_float", "seen", who=who, detail=detail)
    elif switch == "copy_rich":
        evolution.used("copy_rich", "copied", who=who, detail=detail)
    elif switch == "quote_copy":
        evolution.used("quote_copy", "copied", who=who, detail=detail)
    elif switch == "mail_open":
        evolution.used("mail_open", "opened", who=who, detail=detail)
    elif switch == "date_ics":
        evolution.used("date_ics", "saved", who=who, detail=detail)
    elif switch == "csv_table":
        evolution.used("csv_table", "opened", who=who, detail=detail)
    elif switch == "box_sum":
        evolution.used("box_sum", "written", who=who, detail=detail)
    elif switch == "wrap_pick":
        evolution.used("wrap_pick", "wrapped", who=who, detail=detail)
    elif switch == "list_tab":
        evolution.used("list_tab", "moved", who=who, detail=detail)
    elif switch == "folder_drop":
        evolution.used("folder_drop", "dropped", who=who, detail=detail)
    elif switch == "drag_out":
        evolution.used("drag_out", "dragged", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on", "used"]
