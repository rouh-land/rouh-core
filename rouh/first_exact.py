"""Twenty genes that make an answer checked and ready to use (night 83 of the ledger, 24 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." A model is bad at counting: its sums, totals, splits, lengths and lists are
worked out again on the page, and one that is wrong says so where it stands. Its formulas, notes,
tables and drafts are ready to read and to use, and what is typed into the box is quicker to finish.

The page is told which are on in `#rouhFirstExact` (`for_page`), and reports each use through
``POST /api/first-exact`` (`rouh/web/first_exact.py`). All of the work is the page's own
(app/new_here.js, app/cardblocks.js): nothing is read, kept or sent by the server for them.
"""
from __future__ import annotations

#: Each gene's switch: its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    # Invisible.
    "math_look": ("Formulas look like formulas", ("read",)),
    "note_marks": ("Footnotes in an answer lead to their notes", ("went",)),
    "table_align": ("Numbers line up in a table", ("read",)),
    "link_short": ("A long address takes one line", ("opened",)),
    "way_round": ("Arabic and Hebrew read from the right", ("read",)),
    # Shows up by itself.
    "sum_check": ("A sum in an answer that is wrong says so", ("seen", "asked",)),
    "total_check": ("A table's total that does not add up says so", ("seen", "asked",)),
    "share_check": ("Shares that do not make 100% say so", ("seen", "asked",)),
    "limit_check": ("The length you asked for, counted", ("seen", "asked",)),
    "count_check": ("Asked for ten, got nine: it says so", ("seen", "asked",)),
    # You ask for it.
    "blank_fill": ("Fill in a draft's blanks where they are", ("filled",)),
    "html_try": ("See a page or a picture Rouh wrote as code", ("opened",)),
    "table_chart": ("A table as bars", ("drawn",)),
    "table_turn": ("Swap a table's rows and columns", ("turned",)),
    "place_map": ("A street address opens on the map", ("opened",)),
    # Changes how you work.
    "blank_jump": ("Tab goes from blank to blank as you write", ("jumped",)),
    "day_typed": ("Next Friday, with its date", ("written",)),
    "line_move": ("Move a line up or down as you write", ("moved",)),
    "case_keys": ("Capitals or small letters with Shift+F3", ("changed",)),
    "paste_fence": ("Pasted code stays code", ("pasted",)),
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def for_page(who) -> dict:
    """What `#rouhFirstExact` tells the page: which are on for this person's organisation."""
    return {"on": [name for name in GENES if on(who, name)]}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the twenty used, as the page saw it: counted, nothing else. False for one not known, an
    event it does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "math_look":
        evolution.used("math_look", "read", who=who, detail=detail)
    elif switch == "note_marks":
        evolution.used("note_marks", "went", who=who, detail=detail)
    elif switch == "table_align":
        evolution.used("table_align", "read", who=who, detail=detail)
    elif switch == "link_short":
        evolution.used("link_short", "opened", who=who, detail=detail)
    elif switch == "way_round":
        evolution.used("way_round", "read", who=who, detail=detail)
    elif switch == "sum_check" and event == "seen":
        evolution.used("sum_check", "seen", who=who, detail=detail)
    elif switch == "sum_check" and event == "asked":
        evolution.used("sum_check", "asked", who=who, detail=detail)
    elif switch == "total_check" and event == "seen":
        evolution.used("total_check", "seen", who=who, detail=detail)
    elif switch == "total_check" and event == "asked":
        evolution.used("total_check", "asked", who=who, detail=detail)
    elif switch == "share_check" and event == "seen":
        evolution.used("share_check", "seen", who=who, detail=detail)
    elif switch == "share_check" and event == "asked":
        evolution.used("share_check", "asked", who=who, detail=detail)
    elif switch == "limit_check" and event == "seen":
        evolution.used("limit_check", "seen", who=who, detail=detail)
    elif switch == "limit_check" and event == "asked":
        evolution.used("limit_check", "asked", who=who, detail=detail)
    elif switch == "count_check" and event == "seen":
        evolution.used("count_check", "seen", who=who, detail=detail)
    elif switch == "count_check" and event == "asked":
        evolution.used("count_check", "asked", who=who, detail=detail)
    elif switch == "blank_fill":
        evolution.used("blank_fill", "filled", who=who, detail=detail)
    elif switch == "html_try":
        evolution.used("html_try", "opened", who=who, detail=detail)
    elif switch == "table_chart":
        evolution.used("table_chart", "drawn", who=who, detail=detail)
    elif switch == "table_turn":
        evolution.used("table_turn", "turned", who=who, detail=detail)
    elif switch == "place_map":
        evolution.used("place_map", "opened", who=who, detail=detail)
    elif switch == "blank_jump":
        evolution.used("blank_jump", "jumped", who=who, detail=detail)
    elif switch == "day_typed":
        evolution.used("day_typed", "written", who=who, detail=detail)
    elif switch == "line_move":
        evolution.used("line_move", "moved", who=who, detail=detail)
    elif switch == "case_keys":
        evolution.used("case_keys", "changed", who=who, detail=detail)
    elif switch == "paste_fence":
        evolution.used("paste_fence", "pasted", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on", "used"]
