"""Text put into a Google Doc, replaced and taken out: the append, insert, insert_at_heading, replace
and delete edits. It is one part of `Plan` (`doc_plan.py`), which keeps the units they become;
where each one works is found in `doc_plan_places.py`.
"""
from __future__ import annotations

from .common import CannotDoThat
from .doc_positions import _short, u16


class PlanText:
    """Writing words into a document, over others, or taking them out."""

    def _insert_unit(self, edit: dict, index: int, lead: str, trail: str, text: str,
                     where: str, segment: str = "") -> None:
        if not text and not lead and not trail:
            raise CannotDoThat("Say the words to put in.")
        reqs = [{"insertText": {"location": self.loc(index, segment), "text": lead + text + trail}}]
        start = index + u16(lead)
        styled, words = self.style_requests(edit, start, start + u16(text), segment)
        reqs.extend(styled)
        said = f"put «{_short(text, 80)}» {where}"
        if words:
            said += ", " + " and ".join(words)
        self._push(key=index, lo=index, hi=index, shifts=True, requests=reqs, said=said,
                   segment=segment)

    def _op_append(self, edit: dict, order: int) -> None:
        index, lead, trail, where = self.spot({"at": "end"})
        self._insert_unit(edit, index, lead, trail, edit.get("text") or "", "at the end")

    def _op_insert_at_heading(self, edit: dict, order: int) -> None:
        para = self.heading_para(edit.get("heading") or "")
        index, lead, trail = self._after_para(para)
        self._insert_unit(edit, index, lead, trail, (edit.get("text") or "").rstrip("\n"),
                          f'under the heading "{_short(para.words, 50)}"')

    def _op_insert(self, edit: dict, order: int) -> None:
        index, lead, trail, where = self.spot(edit)
        text = edit.get("text") or ""
        if trail == "\n":
            text = text.rstrip("\n")
        self._insert_unit(edit, index, lead, trail, text, where)

    def _op_replace(self, edit: dict, order: int) -> None:
        needle = edit.get("find") or ""
        put = edit.get("text") or ""
        found = self.one_match(edit, needle, what="replace", allow_all=edit.get("occurrence") is None)
        for a, b in sorted(found, reverse=True):
            reqs = [{"deleteContentRange": {"range": self.rng(a, b)}}]
            if put:
                reqs.append({"insertText": {"location": self.loc(a), "text": put}})
                styled, _ = self.style_requests(edit, a, a + u16(put))
                reqs.extend(styled)
            self._push(key=a, lo=a, hi=b, shifts=True, requests=reqs,
                       said="", tie=(a,))
        count = len(found)
        which = ""
        occurrence = edit.get("occurrence")
        if occurrence is not None and str(occurrence).lower() != "all":
            which = f" (number {occurrence} of them)" if str(occurrence).isdigit() else f" ({occurrence})"
        where = f" {self.body.where(found[0][0])}" if count == 1 else ""
        self.units[-1].said = (f"replaced {count} occurrence{'s' if count != 1 else ''} of "
                               f"«{_short(needle, 60)}»{which}{where} with «{_short(put, 60)}»")

    def _op_delete(self, edit: dict, order: int) -> None:
        needle = edit.get("find") or ""
        found = self.one_match(edit, needle, what="take out",
                               allow_all=str(edit.get("occurrence") or "").lower() == "all")
        through = edit.get("through")
        ranges = []
        for a, b in found:
            if through:
                ends = [r for r in self.body.matches(through, match_case=edit.get("match_case")
                                                     is not False) if r[0] >= a]
                if not ends:
                    raise CannotDoThat(f"«{_short(through, 80)}» is not after «{_short(needle, 60)}» "
                                       "in the document, so there is nothing to take out up to it.")
                b = ends[0][1]
            if edit.get("whole_paragraphs"):
                first, last = self.body.para_at(a), self.body.para_at(b - 1)
                a, b = first.start, last.end
            ranges.append(self._deletable(a, b))
        for a, b in sorted(ranges, reverse=True):
            self._push(key=a, lo=a, hi=b, shifts=True,
                       requests=[{"deleteContentRange": {"range": self.rng(a, b)}}], said="")
        what = f"«{_short(needle, 60)}»" + (f" through «{_short(through, 60)}»" if through else "")
        self.units[-1].said = (f"took out {what}"
                               + (" (whole paragraphs)" if edit.get("whole_paragraphs") else "")
                               + (f", {len(ranges)} times" if len(ranges) > 1 else
                                  f" {self.body.where(ranges[0][0])}"))

    def _deletable(self, a: int, b: int) -> tuple[int, int]:
        """A range the Docs API will take out: never across a table's edge, never the last newline."""
        first, last = self.body.para_at(a), self.body.para_at(max(a, b - 1))
        if first is None or last is None or first.cell != last.cell:
            raise CannotDoThat("That passage runs into or out of a table. Take out a table with "
                               "delete_table, or its rows with delete_row.")
        if first.cell is None:
            for table in self.body.tables:
                if a < table.start < b:
                    raise CannotDoThat(f"That passage has {table.named} inside it. Take the table "
                                       "out with delete_table, then the words around it.")
        if last.last and b >= last.end:
            # The last newline of the body or of a cell cannot go. When the whole of the last
            # paragraph goes, the newline before it goes instead, so no empty line is left.
            b = last.end - 1
            if a == first.start:
                before = [p for p in self.body.paras if p.end == a and p.cell == first.cell]
                if before:
                    a -= 1
        if b <= a:
            raise CannotDoThat("There is nothing there that can be taken out: a cell or a document "
                               "always keeps its last line.")
        return a, b
