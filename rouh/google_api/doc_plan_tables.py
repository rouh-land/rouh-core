"""The tables of a Google Doc changed: rows and columns put in and taken out, cells written, cleared,
merged and unmerged, and a whole table put in or taken out. It is one part of `Plan` (`doc_plan.py`),
which keeps the units they become; the table, row, column or cell an edit names is found in
`doc_plan_places.py`.
"""
from __future__ import annotations

from .common import CannotDoThat
from .doc_positions import _norm, _short, u16


class PlanTables:
    """Every edit of a table, its rows, its columns and its cells."""

    # --- tables ---------------------------------------------------------------

    def _op_insert_row(self, edit: dict, order: int) -> None:
        table = self.table(edit.get("table"))
        side = _norm(str(edit.get("side") or ("above" if edit.get("above") else "below")))
        above = side in ("above", "before", "up")
        row = self.row(table, edit.get("row"), default_last=True)
        cells = list(edit.get("cells") or [])
        if len(cells) > len(row.cells):
            raise CannotDoThat(f"{table.named} has {len(row.cells)} cells in a row, and "
                               f"{len(cells)} were given.")
        reqs: list = [{"insertTableRow": {"tableCellLocation": {
            **self.table_start(table), "rowIndex": row.number - 1, "columnIndex": 0},
            "insertBelow": not above}}]
        new_start = row.start if above else row.end
        if cells and any(str(c or "") for c in cells):
            if table.merged:
                raise CannotDoThat(f"{table.named} has merged cells, so a new row cannot be filled "
                                   "in the same call. Add the row empty, then write its cells "
                                   "with write_cell in a second call.")
            first = row.cells[0]
            lead_row = first.start - row.start
            lead_cell = first.content_start - first.start
            at = new_start + lead_row + lead_cell
            step = lead_cell + 1
            for j in range(len(cells) - 1, -1, -1):
                text = str(cells[j] if cells[j] is not None else "")
                if text:
                    here = at + j * step
                    reqs.append({"insertText": {"location": self.loc(here), "text": text}})
                    styled, _ = self.style_requests(edit, here, here + u16(text))
                    reqs.extend(styled)
        filled = " | ".join(str(c or "") for c in cells)
        said = (f"added a row {'above' if above else 'below'} row {row.number} "
                f"(«{_short(row.text, 50)}») in {table.named}"
                + (f": {filled}" if filled.strip(" |") else ", empty"))
        self._push(key=new_start, lo=new_start, hi=new_start, shifts=True, requests=reqs, said=said)

    def _op_delete_row(self, edit: dict, order: int) -> None:
        table = self.table(edit.get("table"))
        row = self.row(table, edit.get("row"))
        if len(table.rows) == 1:
            raise CannotDoThat(f"{table.named} has only that one row: take the table out with "
                               "delete_table instead.")
        self._push(key=row.start, lo=row.start, hi=row.end, shifts=True, requests=[
            {"deleteTableRow": {"tableCellLocation": {
                **self.table_start(table), "rowIndex": row.number - 1, "columnIndex": 0}}}],
            said=f"took out row {row.number} of {table.named} («{_short(row.text, 70)}»)")

    def _op_insert_column(self, edit: dict, order: int) -> None:
        table = self.table(edit.get("table"))
        side = _norm(str(edit.get("side") or ("left" if edit.get("left") else "right")))
        left = side in ("left", "before")
        col = self.column(table, edit.get("column"), default_last=True)
        cells = list(edit.get("cells") or [])
        if len(cells) > len(table.rows):
            raise CannotDoThat(f"{table.named} has {len(table.rows)} rows, and {len(cells)} cells "
                               "were given for the new column.")
        reqs: list = [{"insertTableColumn": {"tableCellLocation": {
            **self.table_start(table), "rowIndex": 0, "columnIndex": col - 1},
            "insertRight": not left}}]
        filled = any(str(c or "") for c in cells)
        if filled:
            if table.merged:
                raise CannotDoThat(f"{table.named} has merged cells, so a new column cannot be "
                                   "filled in the same call. Add it empty, then write its cells "
                                   "with write_cell in a second call.")
            spots = []
            for k, row in enumerate(table.rows):
                ref = row.cells[col - 1]
                lead_cell = ref.content_start - ref.start
                point = ref.start if left else ref.end
                spots.append(point + k * (lead_cell + 1) + lead_cell)
            for k in range(len(cells) - 1, -1, -1):
                text = str(cells[k] if cells[k] is not None else "")
                if text:
                    reqs.append({"insertText": {"location": self.loc(spots[k]), "text": text}})
                    styled, _ = self.style_requests(edit, spots[k], spots[k] + u16(text))
                    reqs.extend(styled)
        head = table.rows[0].cells[col - 1].text if table.rows else ""
        said = (f"added a column {'left' if left else 'right'} of column {col} "
                f"(«{_short(head, 40)}») in {table.named}"
                + (": " + " | ".join(str(c or "") for c in cells) if filled else ", empty"))
        if filled:
            self._push(key=table.start, lo=table.start, hi=table.end, shifts=True,
                       requests=reqs, said=said)
        else:
            self._push(key=table.start, lo=table.start, hi=table.start, shifts=True,
                       requests=reqs, said=said, stable=True,
                       tie=(-(col + (0 if left else 1)),))

    def _op_delete_column(self, edit: dict, order: int) -> None:
        table = self.table(edit.get("table"))
        col = self.column(table, edit.get("column"))
        if table.columns == 1:
            raise CannotDoThat(f"{table.named} has only that one column: take the table out with "
                               "delete_table instead.")
        head = table.rows[0].cells[col - 1].text if table.rows else ""
        self._push(key=table.start, lo=table.start, hi=table.start, shifts=True, stable=True,
                   tie=(-col,), requests=[{"deleteTableColumn": {"tableCellLocation": {
                       **self.table_start(table), "rowIndex": 0, "columnIndex": col - 1}}}],
                   said=f"took out column {col} («{_short(head, 40)}») of {table.named}")

    def _op_write_cell(self, edit: dict, order: int, *, clear: bool = False) -> None:
        table = self.table(edit.get("table"))
        cell = self.cell(table, edit.get("row"), edit.get("column"))
        text = "" if clear else str(edit.get("text") or "")
        a, b = cell.content_start, cell.content_end - 1
        reqs: list = []
        if b > a:
            reqs.append({"deleteContentRange": {"range": self.rng(a, b)}})
        if text:
            reqs.append({"insertText": {"location": self.loc(a), "text": text}})
            styled, _ = self.style_requests(edit, a, a + u16(text))
            reqs.extend(styled)
        if not reqs:
            raise CannotDoThat(f"Row {cell.row}, column {cell.column} of {table.named} is already "
                               "empty." if clear else "Say the words to write in the cell.")
        was = cell.text
        said = (f"cleared row {cell.row}, column {cell.column} of {table.named} (was «{_short(was, 50)}»)"
                if clear else
                f"wrote «{_short(text, 60)}» in row {cell.row}, column {cell.column} of {table.named}"
                + (f" (was «{_short(was, 50)}»)" if was else ""))
        self._push(key=a, lo=a, hi=max(a, b), shifts=True, requests=reqs, said=said)

    def _op_clear_cell(self, edit: dict, order: int) -> None:
        self._op_write_cell(edit, order, clear=True)

    def _merge(self, edit: dict, merge: bool) -> None:
        table = self.table(edit.get("table"))
        first = self.cell(table, edit.get("row"), edit.get("column"))
        last_row = self.row(table, edit.get("to_row")) if edit.get("to_row") is not None else \
            table.rows[first.row - 1]
        last_col = self.column(table, edit.get("to_column")) if edit.get("to_column") is not None \
            else first.column
        rows = last_row.number - first.row + 1
        cols = last_col - first.column + 1
        if rows < 1 or cols < 1:
            raise CannotDoThat("to_row and to_column are the last row and column, below and right "
                               "of the first.")
        if merge and rows * cols < 2:
            raise CannotDoThat("Merging needs more than one cell: give to_row or to_column.")
        name = "mergeTableCells" if merge else "unmergeTableCells"
        span_end = last_row.end
        self._push(key=table.rows[first.row - 1].start, lo=table.rows[first.row - 1].start,
                   hi=span_end, shifts=True, requests=[{name: {"tableRange": {
                       "tableCellLocation": {**self.table_start(table), "rowIndex": first.row - 1,
                                             "columnIndex": first.column - 1},
                       "rowSpan": rows, "columnSpan": cols}}}],
                   said=(f"{'merged' if merge else 'unmerged'} rows {first.row} to {last_row.number}, "
                         f"columns {first.column} to {last_col} of {table.named}"))

    def _op_merge_cells(self, edit: dict, order: int) -> None:
        self._merge(edit, True)

    def _op_unmerge_cells(self, edit: dict, order: int) -> None:
        self._merge(edit, False)

    def _op_insert_table(self, edit: dict, order: int) -> None:
        rows = edit.get("rows")
        if not isinstance(rows, list) or not rows or not all(isinstance(r, list) for r in rows):
            raise CannotDoThat("rows is the table's rows, each a list of its cells' words, the "
                               "top row first: [[\"Name\", \"Amount\"], [\"Acme\", \"100\"]].")
        columns = max(len(r) for r in rows)
        if not columns:
            raise CannotDoThat("Each row needs at least one cell.")
        index, _, _, where = self.spot(edit, for_table=True)
        reqs: list = [{"insertTable": {"rows": len(rows), "columns": columns,
                                       "location": self.loc(index)}}]
        # The table starts one past where it is put, after the newline Google adds before it;
        # then a row's mark, a cell's mark, and the cell's own empty line.
        first = index + 4
        fill = []
        for r, row in enumerate(rows):
            for c in range(columns):
                text = str(row[c]) if c < len(row) and row[c] is not None else ""
                if text:
                    fill.append((first + r * (2 * columns + 1) + 2 * c, text))
        for at, text in sorted(fill, reverse=True):
            reqs.append({"insertText": {"location": self.loc(at), "text": text}})
        self._push(key=index, lo=index, hi=index, shifts=True, requests=reqs,
                   said=(f"put in a table of {len(rows)} row{'s' if len(rows) != 1 else ''} and "
                         f"{columns} column{'s' if columns != 1 else ''} {where}, top row: "
                         + " | ".join(str(c or "") for c in rows[0])))

    def _op_delete_table(self, edit: dict, order: int) -> None:
        table = self.table(edit.get("table"))
        self._push(key=table.start, lo=table.start, hi=table.end, shifts=True, requests=[
            {"deleteContentRange": {"range": self.rng(table.start, table.end)}}],
            said=f"took out {table.named}, {len(table.rows)} rows")
