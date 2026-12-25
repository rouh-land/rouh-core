"""Twenty genes for answers easier to trust and words quicker to write (night 84 of the ledger, 25 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." What a model writes as code (a warning, a key, a fold, a diagram) is drawn
as what it means; what it is known to get wrong (a percentage, a count of days, a repeat, a link)
is worked out again; a table, a recipe and a rewritten text answer the next question themselves;
and the message box works out measures and times, and changes a word everywhere.

The page is told which are on in `#rouhFirstTrue` (`for_page`), and reports each use through
``POST /api/first-true`` (`rouh/web/first_true.py`). The work is the page's own (app/new_here.js,
app/cardblocks.js), but for two chats with one name: `rouh/chathome.py` gives what was last written
in each (`tell_apart`). No model is asked, and nothing is kept or sent.
"""
from __future__ import annotations

#: Each gene's switch: its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    # Invisible.
    "note_box": ("Notes and warnings stand out", ("read",)),
    "key_caps": ("Keys look like keys", ("read",)),
    "code_colour": ("Code in colours, and what a change adds and takes out", ("read",)),
    "fold_drawn": ("A folded part of an answer folds", ("opened",)),
    "same_name": ("Two chats with one name are told apart", ("opened",)),
    # Shows up by itself.
    "change_check": ("A wrong percentage of change says so", ("seen", "asked",)),
    "span_check": ("A wrong count of days or hours says so", ("seen", "asked",)),
    "twice_check": ("The same thing twice in a list says so", ("seen", "asked",)),
    "link_truth": ("A link that leads somewhere else says where", ("seen",)),
    "iban_check": ("A mistyped bank account number says so", ("seen", "asked",)),
    # You ask for it.
    "flow_draw": ("See a diagram Rouh wrote as code", ("drawn",)),
    "draft_diff": ("What changed in a rewritten text", ("opened",)),
    "serves_scale": ("A recipe for as many as you are", ("scaled",)),
    "rows_differ": ("Only the rows that differ", ("kept",)),
    "col_copy": ("Copy one column of a table", ("copied",)),
    # Changes how you work.
    "unit_typed": ("Type 5 miles in km", ("written",)),
    "zone_typed": ("Type 3pm in New York", ("written",)),
    "lines_list": ("Selected lines become a list", ("listed",)),
    "word_all": ("Change a word everywhere", ("changed",)),
    "up_older": ("Up again for the message before", ("recalled",)),
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def for_page(who) -> dict:
    """What `#rouhFirstTrue` tells the page: which are on for this person's organisation."""
    return {"on": [name for name in GENES if on(who, name)]}


#: How much of what was last written a chat's row holds.
SAID = 90


def tell_apart(who, rows: list[dict]) -> None:
    """same_name: puts `last_said` on each row of the Chats list whose name another row has too: what the
    person last wrote there. One read, of only those rows' chats."""
    if not on(who, "same_name"):
        return
    from .models.memory import TranscriptMessage

    named: dict[str, list[dict]] = {}
    for r in rows:
        named.setdefault(" ".join(str(r.get("title") or "").split()).casefold(), []).append(r)
    same = {r["id"]: r for group in named.values() if len(group) > 1 for r in group}
    if not same:
        return
    last = (TranscriptMessage.objects.filter(session_id__in=list(same), role="user", note=False, live=True)
            .order_by("session_id", "-id").distinct("session_id").values_list("session_id", "content"))
    for chat, content in last[: len(same)]:
        said = _words(content)
        if said:
            same[chat]["last_said"] = said


def _words(content: str) -> str:
    """The first words of a message, out of its content blocks."""
    import json

    try:
        blocks = json.loads(content)
    except (TypeError, ValueError):
        return ""
    if isinstance(blocks, str):
        words = blocks
    elif isinstance(blocks, list):
        words = " ".join(str(b.get("text") or "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")
    else:
        return ""
    words = " ".join(words.split())
    return words if len(words) <= SAID else words[:SAID].rsplit(" ", 1)[0] + "…"


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the twenty used, as the page saw it: counted, nothing else. False for one not known, an
    event it does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "note_box":
        evolution.used("note_box", "read", who=who, detail=detail)
    elif switch == "key_caps":
        evolution.used("key_caps", "read", who=who, detail=detail)
    elif switch == "code_colour":
        evolution.used("code_colour", "read", who=who, detail=detail)
    elif switch == "fold_drawn":
        evolution.used("fold_drawn", "opened", who=who, detail=detail)
    elif switch == "same_name":
        evolution.used("same_name", "opened", who=who, detail=detail)
    elif switch == "change_check" and event == "seen":
        evolution.used("change_check", "seen", who=who, detail=detail)
    elif switch == "change_check" and event == "asked":
        evolution.used("change_check", "asked", who=who, detail=detail)
    elif switch == "span_check" and event == "seen":
        evolution.used("span_check", "seen", who=who, detail=detail)
    elif switch == "span_check" and event == "asked":
        evolution.used("span_check", "asked", who=who, detail=detail)
    elif switch == "twice_check" and event == "seen":
        evolution.used("twice_check", "seen", who=who, detail=detail)
    elif switch == "twice_check" and event == "asked":
        evolution.used("twice_check", "asked", who=who, detail=detail)
    elif switch == "link_truth":
        evolution.used("link_truth", "seen", who=who, detail=detail)
    elif switch == "iban_check" and event == "seen":
        evolution.used("iban_check", "seen", who=who, detail=detail)
    elif switch == "iban_check" and event == "asked":
        evolution.used("iban_check", "asked", who=who, detail=detail)
    elif switch == "flow_draw":
        evolution.used("flow_draw", "drawn", who=who, detail=detail)
    elif switch == "draft_diff":
        evolution.used("draft_diff", "opened", who=who, detail=detail)
    elif switch == "serves_scale":
        evolution.used("serves_scale", "scaled", who=who, detail=detail)
    elif switch == "rows_differ":
        evolution.used("rows_differ", "kept", who=who, detail=detail)
    elif switch == "col_copy":
        evolution.used("col_copy", "copied", who=who, detail=detail)
    elif switch == "unit_typed":
        evolution.used("unit_typed", "written", who=who, detail=detail)
    elif switch == "zone_typed":
        evolution.used("zone_typed", "written", who=who, detail=detail)
    elif switch == "lines_list":
        evolution.used("lines_list", "listed", who=who, detail=detail)
    elif switch == "word_all":
        evolution.used("word_all", "changed", who=who, detail=detail)
    elif switch == "up_older":
        evolution.used("up_older", "recalled", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on", "tell_apart", "used"]
