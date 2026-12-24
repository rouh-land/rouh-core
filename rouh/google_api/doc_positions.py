"""A Google Doc's body as positions: its paragraphs, tables, rows and cells, and what is where.

Read once out of the document Google sent (`Body`), and never changed: the edits of a call are
found in it (`doc_plan.Plan`), so they all stand on the same reading.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .common import CannotDoThat


def u16(text: str) -> int:
    """How many positions some text takes in a document: Google counts UTF-16 units."""
    return len((text or "").encode("utf-16-le")) // 2


def _norm(text: str) -> str:
    return " ".join((text or "").split()).lower()


def _short(text: str, most: int = 60) -> str:
    text = " ".join((text or "").replace("\n", " / ").split())
    return text if len(text) <= most else text[:most - 3].rstrip() + "..."


@dataclass
class Para:
    """One paragraph: where it is, its words with each one's position, and what it is."""

    start: int
    end: int
    text: str
    starts: list[int]
    sizes: list[int]
    style: str
    #: The cell it is in, (table number, row, column), counted from 1, or None.
    cell: tuple | None
    #: Whether it is the last paragraph of the body or of its cell, whose newline
    #: cannot be written after or taken out.
    last: bool = False
    bullet: bool = False

    @property
    def words(self) -> str:
        return self.text.rstrip("\n")


@dataclass
class Cell:
    start: int
    end: int
    content_start: int
    content_end: int
    row: int
    column: int
    paras: list[Para] = field(default_factory=list)
    row_span: int = 1
    column_span: int = 1

    @property
    def text(self) -> str:
        return " / ".join(p.words.replace("￼", "").strip() for p in self.paras
                          if p.words.strip()) or ""

    @property
    def empty(self) -> bool:
        return self.content_end - self.content_start <= 1


@dataclass
class Row:
    start: int
    end: int
    number: int
    cells: list[Cell] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " | ".join(c.text for c in self.cells)


@dataclass
class Table:
    number: int
    start: int
    end: int
    rows: list[Row] = field(default_factory=list)
    columns: int = 0
    in_cell: bool = False

    @property
    def named(self) -> str:
        head = self.rows[0].text if self.rows else ""
        return f'table {self.number} ("{_short(head, 70)}")' if head.strip(" |") else \
            f"table {self.number}"

    @property
    def merged(self) -> bool:
        return any(c.row_span > 1 or c.column_span > 1 for r in self.rows for c in r.cells)


class Body:
    """One body or header of one tab, read into paragraphs, tables and positions.

    Positions are Google's own: UTF-16 units from the start of the segment. Each
    character of the text is kept with the position it starts at, so a passage found
    in the words is a range in the document, wherever runs, chips and pictures fall.
    """

    def __init__(self, content: list | None) -> None:
        self.paras: list[Para] = []
        self.tables: list[Table] = []
        content = content or []
        self.end = int((content[-1].get("endIndex") if content else 1) or 1)
        self._walk(content, cell=None)
        if self.paras:
            # The very last paragraph of the body: its newline is the body's own end.
            self._mark_last(content)
        self.flat = "".join(p.text for p in self.paras)
        self.starts: list[int] = [s for p in self.paras for s in p.starts]
        self.sizes: list[int] = [s for p in self.paras for s in p.sizes]

    def _mark_last(self, content: list) -> None:
        for element in reversed(content):
            if element.get("paragraph") is not None:
                at = int(element.get("startIndex") or 0)
                for one in self.paras:
                    if one.start == at and one.cell is None:
                        one.last = True
                return

    def _walk(self, content: list, cell: tuple | None) -> list[Para]:
        made: list[Para] = []
        for element in content or ():
            paragraph = element.get("paragraph")
            if paragraph is not None:
                para = self._paragraph(element, paragraph, cell)
                self.paras.append(para)
                made.append(para)
            table = element.get("table")
            if table is not None:
                self._table(element, table, inside=cell is not None)
        return made

    def _paragraph(self, element: dict, paragraph: dict, cell: tuple | None) -> Para:
        start = int(element.get("startIndex") or 0)
        text: list[str] = []
        starts: list[int] = []
        sizes: list[int] = []
        for piece in paragraph.get("elements") or ():
            at = int(piece.get("startIndex") or 0)
            run = piece.get("textRun")
            if run is not None:
                for ch in run.get("content") or "":
                    size = 2 if ord(ch) > 0xFFFF else 1
                    text.append(ch)
                    starts.append(at)
                    sizes.append(size)
                    at += size
            else:
                # A chip, a picture, a page break: one mark standing for it.
                text.append("￼")
                starts.append(at)
                sizes.append(max(1, int(piece.get("endIndex") or at + 1) - at))
        style = (paragraph.get("paragraphStyle") or {}).get("namedStyleType") or "NORMAL_TEXT"
        return Para(start=start, end=int(element.get("endIndex") or start + len(text)),
                    text="".join(text), starts=starts, sizes=sizes, style=style, cell=cell,
                    bullet=bool(paragraph.get("bullet")))

    def _table(self, element: dict, table: dict, inside: bool) -> None:
        made = Table(number=len(self.tables) + 1, start=int(element.get("startIndex") or 0),
                     end=int(element.get("endIndex") or 0), columns=int(table.get("columns") or 0),
                     in_cell=inside)
        self.tables.append(made)
        for r, row in enumerate(table.get("tableRows") or (), start=1):
            got = Row(start=int(row.get("startIndex") or 0), end=int(row.get("endIndex") or 0),
                      number=r)
            made.rows.append(got)
            for c, cell in enumerate(row.get("tableCells") or (), start=1):
                content = cell.get("content") or []
                style = cell.get("tableCellStyle") or {}
                one = Cell(start=int(cell.get("startIndex") or 0),
                           end=int(cell.get("endIndex") or 0),
                           content_start=int((content[0] if content else cell).get("startIndex") or 0),
                           content_end=int((content[-1] if content else cell).get("endIndex") or 0),
                           row=r, column=c, row_span=int(style.get("rowSpan") or 1),
                           column_span=int(style.get("columnSpan") or 1))
                got.cells.append(one)
                one.paras = self._walk(content, (made.number, r, c))
                for element_ in reversed(content):
                    if element_.get("paragraph") is not None:
                        at = int(element_.get("startIndex") or 0)
                        for p in one.paras:
                            if p.start == at:
                                p.last = True
                        break
        if not made.columns and made.rows:
            made.columns = max(len(r.cells) for r in made.rows)

    # --- finding ---------------------------------------------------------------

    def matches(self, needle: str, *, match_case: bool = True, lo: int | None = None,
                hi: int | None = None) -> list[tuple[int, int]]:
        """Every place some words are, as (start, end) positions, inside lo..hi if given."""
        if not needle:
            return []
        flags = 0 if match_case else re.IGNORECASE
        found = [(m.start(), m.end()) for m in re.finditer(re.escape(needle), self.flat, flags)]
        if not found and needle.split():
            # The same words with their spacing written differently, a common slip.
            loose = r"\s+".join(re.escape(w) for w in needle.split())
            found = [(m.start(), m.end()) for m in re.finditer(loose, self.flat, flags)]
        out = []
        for a, b in found:
            if b <= a:
                continue
            start, end = self.starts[a], self.starts[b - 1] + self.sizes[b - 1]
            if lo is not None and start < lo:
                continue
            if hi is not None and end > hi:
                continue
            out.append((start, end))
        return out

    def context(self, start: int, end: int) -> str:
        """Some words either side of a range, to tell one match from another."""
        a = next((i for i, s in enumerate(self.starts) if s >= start), len(self.flat))
        b = next((i for i, s in enumerate(self.starts) if s >= end), len(self.flat))
        def plain(text: str) -> str:
            return text.replace("\n", " / ")

        return ("..." + plain(self.flat[max(0, a - 30):a]) + "[" + plain(self.flat[a:b]) + "]"
                + plain(self.flat[b:b + 30]) + "...")

    def para_at(self, index: int) -> Para | None:
        for one in self.paras:
            if one.start <= index < one.end:
                return one
        return None

    def where(self, index: int) -> str:
        """Where a position is, in words: a table's cell, or the heading it is under."""
        para = self.para_at(index)
        if para and para.cell:
            t, r, c = para.cell
            return f"in table {t}, row {r}, column {c}"
        heading = ""
        for one in self.paras:
            if one.start > index:
                break
            if one.cell is None and _is_heading(one.style):
                heading = one.words
        return f'under "{_short(heading, 40)}"' if heading else "at the top"

    def first_para(self) -> Para:
        for one in self.paras:
            if one.cell is None:
                return one
        raise CannotDoThat("That document has no paragraph to write in.")


def _is_heading(style: str) -> bool:
    return style.startswith("HEADING_") or style in ("TITLE", "SUBTITLE")


def _level(style: str) -> int:
    if style == "TITLE":
        return 0
    if style == "SUBTITLE":
        return 1
    if style.startswith("HEADING_"):
        return int(style.split("_")[1])
    return 99
