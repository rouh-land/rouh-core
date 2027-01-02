"""Every edit of one edit_doc call, found in one reading of a document and made into requests.

`Plan` finds what each edit names, by its words, a heading, or a table and a row and a column,
in the document's positions (`doc_positions.Body`), and turns it into a `Unit` of Docs API
requests. `Plan.requests` checks that no two edits work on the same words and puts the units in
order, from the end of the document backwards. Nothing here asks Google for anything:
`doc_edits.apply` reads the document and sends the batch.

This file is the door: the reading, the units and their order. Finding places is
`doc_plan_places.py`, text is `doc_plan_text.py`, styles are `doc_plan_styles.py`, tables are
`doc_plan_tables.py`, and page breaks, pictures, the header and the footer are `doc_plan_pages.py`;
what `doc_edits.py` uses of theirs is importable from here.
"""
from __future__ import annotations

from dataclasses import dataclass

from .common import CannotDoThat
from .doc_plan_pages import PlanPages
from .doc_plan_places import PlanPlaces
from .doc_plan_styles import (ALIGNMENTS, COLOURS, LISTS, NO_LIST, PARAGRAPH_KEYS,
                              PARAGRAPH_STYLES, PlanStyles, TEXT_STYLE_KEYS, _rgb, _rgb_or_none,
                              _style_words)
from .doc_plan_tables import PlanTables
from .doc_plan_text import PlanText
from .doc_positions import Body

#: Every edit edit_doc takes, in the words its schema uses.
OPS = ("append", "replace", "insert_at_heading", "insert", "delete", "style",
       "insert_row", "delete_row", "insert_column", "delete_column", "write_cell",
       "clear_cell", "merge_cells", "unmerge_cells", "insert_table", "delete_table",
       "page_break", "image", "header", "footer")


# --- One edit, as requests --------------------------------------------------------------


@dataclass
class Unit:
    """One edit's requests, with what it touches, so a batch can be ordered and checked.

    `key` is where it is: units go from the highest key down. An edit that moves what
    comes after it (`shifts`) is keyed by where it starts; one that only styles is keyed
    by where it ends, so it is sent before anything inside its range moves. `lo` and
    `hi` are what a shifting unit reads and writes, for the check that no two edits in
    one call touch the same words. A `stable` unit names its table only by where the
    table starts and by row and column numbers, which nothing inside the table moves.
    """

    key: int
    lo: int
    hi: int
    shifts: bool
    requests: list
    said: str
    order: int = 0
    stable: bool = False
    tie: tuple = ()
    segment: str = ""
    edit_no: int = 0
    #: For a header or footer that has to be made first: (kind, text, styles).
    later: tuple | None = None


class Plan(PlanPlaces, PlanStyles, PlanText, PlanTables, PlanPages):
    """Every edit of one call, found in one reading of one tab."""

    def __init__(self, document: dict, tab: str = "") -> None:
        from .docs import pick_tab, tabs_of

        self.document = document
        self.revision = document.get("revisionId") or ""
        tabs = tabs_of(document)
        self.all_tabs = tabs
        self.tab = pick_tab(tabs, tab) if (tab or "").strip() else tabs[0]
        self.tab_id = self.tab.id
        self.raw_tab = _raw_tab(document, self.tab_id)
        self.body = Body((self.tab.body or {}).get("content"))
        self.units: list[Unit] = []

    # --- positions with the tab -----------------------------------------------

    def loc(self, index: int, segment: str = "") -> dict:
        out: dict = {"index": index}
        if segment:
            out["segmentId"] = segment
        if self.tab_id:
            out["tabId"] = self.tab_id
        return out

    def rng(self, start: int, end: int, segment: str = "") -> dict:
        out: dict = {"startIndex": start, "endIndex": end}
        if segment:
            out["segmentId"] = segment
        if self.tab_id:
            out["tabId"] = self.tab_id
        return out

    # --- the edits ------------------------------------------------------------

    def add(self, edit: dict, order: int) -> None:
        op = str(edit.get("op") or "").strip().lower()
        if op in ("horizontal_rule", "horizontal_line", "rule", "line"):
            raise CannotDoThat("The Google Docs API has no way to put in a horizontal line, so "
                               "that cannot be done from here. A page_break, or a line of "
                               "underscores, are the nearest.")
        handler = getattr(self, "_op_" + op, None)
        if handler is None or op not in OPS:
            raise CannotDoThat(f"{op!r} is not something I can do to a document. It is one of: "
                               + ", ".join(OPS) + ".")
        before = len(self.units)
        handler(edit, order)
        for unit in self.units[before:]:
            unit.order = order
            unit.edit_no = order

    def _push(self, **kwargs) -> Unit:
        unit = Unit(**kwargs)
        self.units.append(unit)
        return unit

    # --- the batch -------------------------------------------------------------

    def ordered(self) -> list[Unit]:
        """The units, from the end of the document backwards, checked for any two on the same words."""
        body = [u for u in self.units if not u.segment]
        movers = [u for u in body if u.shifts and not u.stable]
        for i, one in enumerate(movers):
            for two in movers[i + 1:]:
                if one.edit_no == two.edit_no:
                    continue
                if _overlap(one, two):
                    raise CannotDoThat(
                        f"Edits {one.edit_no + 1} and {two.edit_no + 1} work on the same part of the "
                        f"document ({one.said or 'one'}; {two.said or 'the other'}), so they cannot "
                        "go in one call: make the second in a call of its own, after this one. "
                        "Nothing was changed.")

        def sort_key(u: Unit):
            return (-u.key, 1 if u.shifts else 0, u.tie, -u.order if u.shifts else u.order)

        return sorted(self.units, key=sort_key)

    def requests(self) -> list:
        out: list = []
        for unit in self.ordered():
            out.extend(unit.requests)
        return out


def _overlap(one: Unit, two: Unit) -> bool:
    if one.lo == one.hi and two.lo == two.hi:
        return False
    if one.lo == one.hi:
        return two.lo < one.lo < two.hi
    if two.lo == two.hi:
        return one.lo < two.lo < one.hi
    return max(one.lo, two.lo) < min(one.hi, two.hi)


def _raw_tab(document: dict, tab_id: str) -> dict:
    """The tab's own documentTab as Google sent it, with its headers and footers."""
    def walk(tabs):
        for one in tabs or ():
            if (one.get("tabProperties") or {}).get("tabId") == tab_id:
                return one.get("documentTab") or {}
            found = walk(one.get("childTabs"))
            if found is not None:
                return found
        return None

    found = walk(document.get("tabs")) if tab_id else None
    if found is None:
        tabs = document.get("tabs") or []
        if tabs and not tab_id:
            return tabs[0].get("documentTab") or {}
        return document
    return found
