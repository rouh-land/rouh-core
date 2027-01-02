"""What a Google Doc has besides its words and tables: page breaks, pictures, and the header and the
footer. It is one part of `Plan` (`doc_plan.py`), which keeps the units they become; a header or a
footer the document does not have yet is made by `doc_edits.apply`, from what is left for it here.
"""
from __future__ import annotations

from .common import CannotDoThat
from .doc_positions import Body, _short, u16


class PlanPages:
    """Page breaks, pictures, the header and the footer."""

    # --- structure -------------------------------------------------------------

    def _op_page_break(self, edit: dict, order: int) -> None:
        index, _, _, where = self.spot(edit, own_paragraph=False)
        para = self.body.para_at(index) or self.body.para_at(index - 1)
        if para is not None and para.cell:
            raise CannotDoThat("A page break cannot go inside a table.")
        self._push(key=index, lo=index, hi=index, shifts=True,
                   requests=[{"insertPageBreak": {"location": self.loc(index)}}],
                   said=f"put in a page break {where}")

    def _op_image(self, edit: dict, order: int) -> None:
        address = str(edit.get("url") or "").strip()
        if not address.startswith("https://"):
            raise CannotDoThat("An image is put in from its https:// address, which Google must "
                               "be able to fetch without signing in (PNG, JPEG or GIF).")
        index, _, _, where = self.spot(edit, own_paragraph=False)
        request: dict = {"uri": address, "location": self.loc(index)}
        size: dict = {}
        for key, name in (("width", "width"), ("height", "height")):
            if edit.get(key) is not None:
                try:
                    size[name] = {"magnitude": float(edit[key]), "unit": "PT"}
                except (TypeError, ValueError):
                    raise CannotDoThat(f"{key} is a number of points.") from None
        if size:
            request["objectSize"] = size
        self._push(key=index, lo=index, hi=index, shifts=True,
                   requests=[{"insertInlineImage": request}],
                   said=f"put in the image {_short(address, 80)} {where}")

    def _op_header(self, edit: dict, order: int, kind: str = "header") -> None:
        text = str(edit.get("text") or "")
        doc_tab = self.raw_tab
        style = doc_tab.get("documentStyle") or {}
        existing_id = style.get("defaultHeaderId" if kind == "header" else "defaultFooterId")
        segments = doc_tab.get("headers" if kind == "header" else "footers") or {}
        if existing_id and existing_id in segments:
            content = segments[existing_id].get("content") or []
            seg = Body(content)
            a = int((content[0] if content else {}).get("startIndex") or 0)
            b = max(a, seg.end - 1)
            reqs: list = []
            if b > a:
                reqs.append({"deleteContentRange": {"range": self.rng(a, b, existing_id)}})
            if text:
                reqs.append({"insertText": {"location": self.loc(a, existing_id), "text": text}})
                styled, _ = self.style_requests(edit, a, a + u16(text), existing_id)
                reqs.extend(styled)
            was = seg.flat.strip()
            self._push(key=10 ** 9, lo=0, hi=0, shifts=True, segment=existing_id, requests=reqs,
                       said=(f"set the {kind} to «{_short(text, 60)}»" if text else
                             f"cleared the {kind}") + (f" (was «{_short(was, 50)}»)" if was else ""))
            return
        if not text:
            raise CannotDoThat(f"That document has no {kind}, so there is nothing to clear.")
        self._push(key=10 ** 9, lo=0, hi=0, shifts=True, segment="new", requests=[],
                   said=f"made a {kind}: «{_short(text, 60)}»", later=(kind, text, edit))

    def _op_footer(self, edit: dict, order: int) -> None:
        self._op_header(edit, order, kind="footer")
