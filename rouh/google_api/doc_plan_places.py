"""Finding what an edit of a Google Doc names: words, a heading and its section, a table, a row, a
column or a cell, and the spot where something new is put. It is one part of `Plan` (`doc_plan.py`),
which holds the reading and says how a position is written for its tab; nothing here makes a change,
and what cannot be found, or is found more than once, is refused in words that say what is there.
"""
from __future__ import annotations

import re

from .common import CannotDoThat
from .doc_positions import (Body, Cell, Para, Row, Table, _is_heading, _level, _norm, _short)


class PlanPlaces:
    """Where an edit works: the words, heading, table or cell it names, and where it puts things."""

    # --- the anchors ----------------------------------------------------------

    def one_match(self, edit: dict, needle: str, *, lo=None, hi=None, what: str = "find",
                  allow_all: bool = False) -> list[tuple[int, int]]:
        """The place, or with occurrence all every place, the words of an edit are."""
        if not needle:
            raise CannotDoThat(f"Say the words to {what}.")
        match_case = edit.get("match_case")
        match_case = True if match_case is None else bool(match_case)
        if lo is None and hi is None:
            lo, hi = self.scope(edit)
        found = self.body.matches(needle, match_case=match_case, lo=lo, hi=hi)
        scope = self.scope_named(edit)
        if not found:
            hint = ""
            if match_case and self.body.matches(needle, match_case=False, lo=lo, hi=hi):
                hint = " It is there with different capitals: give match_case false."
            elif scope and self.body.matches(needle, match_case=match_case):
                hint = " It is elsewhere in the document, outside that part."
            else:
                elsewhere = self._other_tabs_with(needle)
                if elsewhere:
                    hint = (f" It is in the tab {elsewhere}: give tab to edit that tab.")
            raise CannotDoThat(f"«{_short(needle, 120)}» is not in the document"
                               + (f" {scope}" if scope else "") + "." + hint)
        wanted = edit.get("occurrence")
        if wanted is None or str(wanted).strip() == "":
            if len(found) == 1:
                return found
            if allow_all:
                return found
            listed = "; ".join(f"{n}. {self.body.context(a, b)} ({self.body.where(a)})"
                               for n, (a, b) in enumerate(found[:12], start=1))
            raise CannotDoThat(
                f"«{_short(needle, 80)}» is in the document {len(found)} times"
                + (f" {scope}" if scope else "") + f": {listed}"
                + ("; ..." if len(found) > 12 else "")
                + f". Say which with occurrence (1 to {len(found)}, last, or all).")
        said = str(wanted).strip().lower()
        if said == "all":
            return found
        if said in ("last", "-1"):
            return [found[-1]]
        if said in ("first",):
            return [found[0]]
        try:
            n = int(said)
        except ValueError:
            raise CannotDoThat(f"occurrence is a number, last or all, not {wanted!r}.") from None
        if not 1 <= n <= len(found):
            raise CannotDoThat(f"«{_short(needle, 80)}» is in the document only {len(found)} "
                               f"time{'s' if len(found) != 1 else ''}"
                               + (f" {scope}" if scope else "") + f", so there is no number {n}.")
        return [found[n - 1]]

    def _other_tabs_with(self, needle: str) -> str:
        if len(self.all_tabs) < 2:
            return ""
        for one in self.all_tabs:
            if one is self.tab:
                continue
            body = Body((one.body or {}).get("content"))
            if body.matches(needle, match_case=False):
                return one.named
        return ""

    def scope(self, edit: dict) -> tuple[int | None, int | None]:
        within = edit.get("within")
        if not within:
            return None, None
        if isinstance(within, str):
            within = {"heading": within}
        if not isinstance(within, dict):
            raise CannotDoThat("within is a heading's words, or a table with a row and a column.")
        if within.get("heading"):
            return self.section(within["heading"])
        if within.get("table") is not None or within.get("row") is not None:
            table = self.table(within.get("table"))
            if within.get("row") is not None and within.get("column") is not None:
                cell = self.cell(table, within.get("row"), within.get("column"))
                return cell.content_start, cell.content_end
            if within.get("row") is not None:
                row = self.row(table, within.get("row"))
                return row.start, row.end
            return table.start, table.end
        raise CannotDoThat("within is a heading's words, or a table with a row and a column.")

    def scope_named(self, edit: dict) -> str:
        within = edit.get("within")
        if not within:
            return ""
        if isinstance(within, str):
            return f'under the heading "{within}"'
        if isinstance(within, dict) and within.get("heading"):
            return f'under the heading "{within["heading"]}"'
        if isinstance(within, dict):
            parts = [f"{k} {within[k]}" for k in ("table", "row", "column")
                     if within.get(k) is not None]
            return "in " + ", ".join(parts)
        return ""

    def heading_para(self, heading: str) -> Para:
        wanted = _norm(heading)
        if not wanted:
            raise CannotDoThat("Say which heading.")
        fits = [p for p in self.body.paras if p.cell is None and _norm(p.words) == wanted]
        if len(fits) > 1:
            styled = [p for p in fits if _is_heading(p.style)]
            fits = styled or fits
        if not fits:
            near = [p.words for p in self.body.paras if p.cell is None and _is_heading(p.style)]
            raise CannotDoThat(f"There is no heading called {heading!r} in that document."
                               + (" Its headings are: " + "; ".join(
                                   f'"{_short(w, 50)}"' for w in near[:20]) + "." if near else ""))
        return fits[0]

    def section(self, heading: str) -> tuple[int, int]:
        """From just after a heading to the next heading as big or bigger."""
        para = self.heading_para(heading)
        level = _level(para.style)
        end = self.body.end
        seen = False
        for one in self.body.paras:
            if one is para:
                seen = True
                continue
            if seen and one.cell is None and _is_heading(one.style) and _level(one.style) <= level:
                end = one.start
                break
        return para.end, end

    # --- tables ---------------------------------------------------------------

    def table(self, ref) -> Table:
        tables = self.body.tables
        if not tables:
            raise CannotDoThat("That document has no table" + (
                f" in the tab {self.tab.named}" if len(self.all_tabs) > 1 else "") + ".")
        listed = "; ".join(t.named for t in tables[:20])
        if ref is None or str(ref).strip() == "":
            if len(tables) == 1:
                return tables[0]
            raise CannotDoThat(f"Say which table: there are {len(tables)}: {listed}.")
        said = str(ref).strip()
        if said.lower() == "last":
            return tables[-1]
        if said.lower() == "first":
            return tables[0]
        if re.fullmatch(r"-?\d+", said):
            n = int(said)
            if n < 0:
                n = len(tables) + 1 + n
            if 1 <= n <= len(tables):
                return tables[n - 1]
            raise CannotDoThat(f"There is no table {said}: there are {len(tables)}: {listed}.")
        wanted = _norm(said)
        fits = [t for t in tables if any(wanted in _norm(c.text) for r in t.rows for c in r.cells)]
        if len(fits) > 1:
            head = [t for t in fits if t.rows and any(wanted in _norm(c.text) for c in t.rows[0].cells)]
            fits = head if len(head) == 1 else fits
        if len(fits) == 1:
            return fits[0]
        if not fits:
            raise CannotDoThat(f"No table has «{said}» in it. The tables are: {listed}.")
        raise CannotDoThat(f"More than one table has «{said}» in it: "
                           + "; ".join(t.named for t in fits) + ". Say which by its number.")

    def row(self, table: Table, ref, *, default_last: bool = False) -> Row:
        rows = table.rows
        if ref is None or str(ref).strip() == "":
            if default_last:
                return rows[-1]
            raise CannotDoThat(f"Say which row of {table.named}: a number from 1 to "
                               f"{len(rows)}, or words in it.")
        said = str(ref).strip()
        if said.lower() == "last":
            return rows[-1]
        if said.lower() in ("first", "header"):
            return rows[0]
        if re.fullmatch(r"-?\d+", said):
            n = int(said)
            if n < 0:
                n = len(rows) + 1 + n
            if 1 <= n <= len(rows):
                return rows[n - 1]
            raise CannotDoThat(f"{table.named} has {len(rows)} rows, so there is no row {said}.")
        wanted = _norm(said)
        exact = [r for r in rows if any(_norm(c.text) == wanted for c in r.cells)]
        fits = exact or [r for r in rows if any(wanted in _norm(c.text) for c in r.cells)]
        if len(fits) == 1:
            return fits[0]
        if not fits:
            raise CannotDoThat(f"No row of {table.named} has «{said}» in it. Its rows are: "
                               + "; ".join(f"{r.number}. {_short(r.text, 60)}" for r in rows[:30])
                               + ".")
        raise CannotDoThat(f"More than one row of {table.named} has «{said}» in it: "
                           + "; ".join(f"row {r.number}: {_short(r.text, 60)}" for r in fits)
                           + ". Say which by its number.")

    def column(self, table: Table, ref, *, default_last: bool = False) -> int:
        """A column's number, counted from 1, by number or by the words in its header."""
        count = table.columns
        if ref is None or str(ref).strip() == "":
            if default_last:
                return count
            raise CannotDoThat(f"Say which column of {table.named}: a number from 1 to {count}, "
                               "or the words at its top.")
        said = str(ref).strip()
        if said.lower() == "last":
            return count
        if said.lower() == "first":
            return 1
        if re.fullmatch(r"-?\d+", said):
            n = int(said)
            if n < 0:
                n = count + 1 + n
            if 1 <= n <= count:
                return n
            raise CannotDoThat(f"{table.named} has {count} columns, so there is no column {said}.")
        wanted = _norm(said)
        head = table.rows[0].cells if table.rows else []
        exact = [c.column for c in head if _norm(c.text) == wanted]
        fits = exact or [c.column for c in head if wanted in _norm(c.text)]
        if len(fits) == 1:
            return fits[0]
        heads = "; ".join(f"{c.column}. {_short(c.text, 30)}" for c in head)
        if not fits:
            raise CannotDoThat(f"No column of {table.named} has «{said}» at its top. Its "
                               f"columns are: {heads}.")
        raise CannotDoThat(f"More than one column of {table.named} has «{said}» at its top: "
                           f"{heads}. Say which by its number.")

    def cell(self, table: Table, row_ref, column_ref) -> Cell:
        row = self.row(table, row_ref)
        column = self.column(table, column_ref)
        if column > len(row.cells):
            raise CannotDoThat(f"Row {row.number} of {table.named} has only {len(row.cells)} cells.")
        return row.cells[column - 1]

    def table_start(self, table: Table) -> dict:
        return {"tableStartLocation": self.loc(table.start)}

    # --- where something goes -------------------------------------------------

    def spot(self, edit: dict, *, own_paragraph: bool | None = None,
             for_table: bool = False) -> tuple[int, str, str, str]:
        """Where an edit puts something: (position, text before, text after, in words).

        The text before and after are the newlines that make it a paragraph of its own
        when it is meant to be one.
        """
        new_para = edit.get("new_paragraph")
        new_para = own_paragraph if new_para is None else bool(new_para)
        if edit.get("before") or edit.get("after"):
            after = bool(edit.get("after"))
            needle = edit.get("after") if after else edit.get("before")
            (a, b), = self.one_match(edit, needle, what="put it " + ("after" if after else "before"))
            where = f'{"after" if after else "before"} «{_short(needle, 50)}»'
            if for_table:
                para = self.body.para_at(b - 1 if after else a)
                if after:
                    return para.end - 1, "", "", where
                return para.start, "", "", where
            if not new_para:
                return (b if after else a), "", "", where
            para = self.body.para_at(b - 1 if after else a)
            if not after:
                return para.start, "", "\n", where
            return self._after_para(para) + (where,)
        if edit.get("heading"):
            para = self.heading_para(edit["heading"])
            where = f'under the heading "{_short(para.words, 50)}"'
            if for_table:
                return para.end - 1, "", "", where
            return self._after_para(para) + (where,)
        if edit.get("table") is not None and edit.get("row") is not None \
                and edit.get("column") is not None:
            table = self.table(edit.get("table"))
            cell = self.cell(table, edit.get("row"), edit.get("column"))
            where = f"in {table.named}, row {cell.row}, column {cell.column}"
            lead = "\n" if (new_para and not cell.empty) else ""
            return cell.content_end - 1, lead, "", where
        at = str(edit.get("at") or "end").strip().lower()
        if at in ("start", "top", "beginning"):
            first = self.body.first_para()
            if for_table:
                return first.start, "", "", "at the start"
            empty = len(self.body.paras) == 1 and not first.words
            if new_para is False or empty:
                return first.start, "", "", "at the start"
            return first.start, "", "\n", "at the start"
        if at in ("end", "bottom"):
            at_index = max(1, self.body.end - 1)
            if for_table:
                return at_index, "", "", "at the end"
            lead = "" if (at_index <= 1 or new_para is False) else "\n"
            last = self.body.paras[-1] if self.body.paras else None
            if last is not None and not last.words and last.cell is None and new_para is not False:
                lead = ""  # an empty last line is written in rather than left above it
            return at_index, lead, "", "at the end"
        raise CannotDoThat("Say where: before or after some words, under a heading, in a table "
                           "cell, or at the start or the end.")

    def _after_para(self, para: Para) -> tuple[int, str, str]:
        if para.last:
            return para.end - 1, "\n", ""
        return para.end, "", "\n"
