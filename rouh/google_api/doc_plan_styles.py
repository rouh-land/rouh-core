"""How words and paragraphs of a Google Doc are made to look: bold, sizes, fonts, colours and links,
headings, alignment and lists, as Docs API requests, and the style edit itself. It is one part of
`Plan` (`doc_plan.py`); the edits that write text or cells style what they write with it too. What a
model may call each style, list, alignment and colour is here.
"""
from __future__ import annotations

import re

from .common import CannotDoThat
from .doc_positions import _norm, _short

#: What a model may write for a paragraph's style, and the Docs API's own name for it.
PARAGRAPH_STYLES = {
    "normal": "NORMAL_TEXT", "normal text": "NORMAL_TEXT", "text": "NORMAL_TEXT",
    "title": "TITLE", "subtitle": "SUBTITLE",
    **{f"heading {n}": f"HEADING_{n}" for n in range(1, 7)},
    **{f"heading{n}": f"HEADING_{n}" for n in range(1, 7)},
    **{f"h{n}": f"HEADING_{n}" for n in range(1, 7)},
    **{str(n): f"HEADING_{n}" for n in range(1, 7)},
}

ALIGNMENTS = {"left": "START", "start": "START", "center": "CENTER", "centre": "CENTER",
              "middle": "CENTER", "right": "END", "end": "END", "justify": "JUSTIFIED",
              "justified": "JUSTIFIED"}

LISTS = {"bullet": "BULLET_DISC_CIRCLE_SQUARE", "bullets": "BULLET_DISC_CIRCLE_SQUARE",
         "bulleted": "BULLET_DISC_CIRCLE_SQUARE",
         "numbered": "NUMBERED_DECIMAL_ALPHA_ROMAN", "numbers": "NUMBERED_DECIMAL_ALPHA_ROMAN",
         "number": "NUMBERED_DECIMAL_ALPHA_ROMAN",
         "checkbox": "BULLET_CHECKBOX", "checklist": "BULLET_CHECKBOX", "checkboxes": "BULLET_CHECKBOX"}
NO_LIST = ("none", "off", "no", "remove", "plain")

COLOURS = {"black": "000000", "white": "ffffff", "red": "d93025", "green": "188038",
           "blue": "1a73e8", "yellow": "fbbc04", "orange": "fa7b17", "purple": "9334e6",
           "gray": "5f6368", "grey": "5f6368"}

TEXT_STYLE_KEYS = ("bold", "italic", "underline", "strikethrough", "font_size", "font",
                   "color", "highlight", "link")
PARAGRAPH_KEYS = ("paragraph_style", "align", "list")


class PlanStyles:
    """Styling a range of a document, and the edit that only styles."""

    # --- styles ---------------------------------------------------------------

    def text_style(self, edit: dict) -> tuple[dict, list[str]]:
        style: dict = {}
        fields: list[str] = []
        for key, name in (("bold", "bold"), ("italic", "italic"), ("underline", "underline"),
                          ("strikethrough", "strikethrough")):
            if edit.get(key) is not None:
                style[name] = bool(edit[key])
                fields.append(name)
        if edit.get("font_size") is not None:
            try:
                size = float(edit["font_size"])
            except (TypeError, ValueError):
                raise CannotDoThat(f"font_size is a number of points, not {edit['font_size']!r}.") from None
            style["fontSize"] = {"magnitude": size, "unit": "PT"}
            fields.append("fontSize")
        if edit.get("font"):
            style["weightedFontFamily"] = {"fontFamily": str(edit["font"])}
            fields.append("weightedFontFamily")
        for key, name in (("color", "foregroundColor"), ("highlight", "backgroundColor")):
            if key in edit and edit[key] is not None:
                rgb = _rgb(edit[key])
                if rgb is not None:
                    style[name] = {"color": {"rgbColor": rgb}}
                fields.append(name)
        if "link" in edit and edit["link"] is not None:
            address = str(edit["link"]).strip()
            if address:
                if not re.match(r"^(https?://|mailto:|#)", address):
                    address = "https://" + address
                style["link"] = {"url": address}
            fields.append("link")
        return style, fields

    def style_requests(self, edit: dict, start: int, end: int, segment: str = "") -> tuple[list, list]:
        """The requests that style a range, and what they did, in words."""
        out: list = []
        said: list[str] = []
        if end <= start:
            return out, said
        style, fields = self.text_style(edit)
        if fields:
            out.append({"updateTextStyle": {"range": self.rng(start, end, segment),
                                            "textStyle": style, "fields": ",".join(fields)}})
            said.extend(_style_words(edit))
        paragraph: dict = {}
        pfields: list[str] = []
        if edit.get("paragraph_style"):
            name = PARAGRAPH_STYLES.get(_norm(str(edit["paragraph_style"])))
            if not name:
                raise CannotDoThat(f"paragraph_style is normal, title, subtitle or heading 1 to "
                                   f"heading 6, not {edit['paragraph_style']!r}.")
            paragraph["namedStyleType"] = name
            pfields.append("namedStyleType")
            said.append("made " + name.lower().replace("_", " ").replace("normal text", "normal text"))
        if edit.get("align"):
            name = ALIGNMENTS.get(_norm(str(edit["align"])))
            if not name:
                raise CannotDoThat(f"align is left, center, right or justify, not {edit['align']!r}.")
            paragraph["alignment"] = name
            pfields.append("alignment")
            said.append(f"aligned {str(edit['align']).lower()}")
        if pfields:
            out.append({"updateParagraphStyle": {"range": self.rng(start, end, segment),
                                                 "paragraphStyle": paragraph,
                                                 "fields": ",".join(pfields)}})
        if edit.get("list"):
            kind = _norm(str(edit["list"]))
            if kind in NO_LIST:
                out.append({"deleteParagraphBullets": {"range": self.rng(start, end, segment)}})
                said.append("taken out of its list")
            elif kind in LISTS:
                out.append({"createParagraphBullets": {"range": self.rng(start, end, segment),
                                                       "bulletPreset": LISTS[kind]}})
                said.append(f"made a {kind.rstrip('s') if kind != 'bullets' else 'bullet'} list"
                            .replace("bulleted list", "bullet list"))
            else:
                raise CannotDoThat(f"list is bullet, numbered, checkbox or none, not {edit['list']!r}.")
        return out, said

    def _op_style(self, edit: dict, order: int) -> None:
        targets: list[tuple[int, int]] = []
        if edit.get("find"):
            found = self.one_match(edit, edit["find"], what="style",
                                   allow_all=str(edit.get("occurrence") or "").lower() == "all")
            for a, b in found:
                if edit.get("through"):
                    ends = [r for r in self.body.matches(edit["through"]) if r[0] >= a]
                    if not ends:
                        raise CannotDoThat(f"«{_short(edit['through'], 80)}» is not after "
                                           f"«{_short(edit['find'], 60)}» in the document.")
                    b = ends[0][1]
                targets.append((a, b))
            what = f"«{_short(edit['find'], 60)}»" + (
                f" through «{_short(edit['through'], 60)}»" if edit.get("through") else "")
        elif edit.get("heading"):
            para = self.heading_para(edit["heading"])
            targets.append((para.start, para.end - 1 if para.end - 1 > para.start else para.end))
            what = f'the heading "{_short(para.words, 50)}"'
        elif edit.get("table") is not None:
            table = self.table(edit.get("table"))
            if edit.get("row") is not None and edit.get("column") is not None:
                cell = self.cell(table, edit.get("row"), edit.get("column"))
                targets.append((cell.content_start, max(cell.content_start + 1, cell.content_end - 1)))
                what = f"row {cell.row}, column {cell.column} of {table.named}"
            elif edit.get("row") is not None:
                row = self.row(table, edit.get("row"))
                targets.extend((c.content_start, max(c.content_start + 1, c.content_end - 1))
                               for c in row.cells)
                what = f"row {row.number} of {table.named}"
            elif edit.get("column") is not None:
                col = self.column(table, edit.get("column"))
                targets.extend((r.cells[col - 1].content_start,
                                max(r.cells[col - 1].content_start + 1, r.cells[col - 1].content_end - 1))
                               for r in table.rows if len(r.cells) >= col)
                what = f"column {col} of {table.named}"
            else:
                targets.extend((c.content_start, max(c.content_start + 1, c.content_end - 1))
                               for r in table.rows for c in r.cells)
                what = table.named
        else:
            raise CannotDoThat("Say what to style: words with find, a heading, or a table's row, "
                               "column or cell.")
        words: list[str] = []
        for a, b in targets:
            reqs, words = self.style_requests(edit, a, b)
            if not reqs:
                raise CannotDoThat("Say how to style it: bold, italic, underline, strikethrough, "
                                   "font_size, font, color, highlight, link, paragraph_style, "
                                   "align or list.")
            self._push(key=b, lo=a, hi=b, shifts=False, requests=reqs, said="")
        self.units[-1].said = f"{what}: " + ", ".join(words) + (
            f" ({len(targets)} places)" if len(targets) > 1 and edit.get("find") else "")


def _rgb(value) -> dict | None:
    said = str(value or "").strip().lower()
    if said in ("", "none", "no", "off", "clear", "remove"):
        return None
    said = COLOURS.get(said, said).lstrip("#")
    if len(said) == 3:
        said = "".join(ch * 2 for ch in said)
    if not re.fullmatch(r"[0-9a-f]{6}", said):
        raise CannotDoThat(f"A colour is written like #1a73e8 or a plain name (red, blue, green, "
                           f"yellow, orange, purple, gray, black, white), not {value!r}.")
    return {"red": int(said[0:2], 16) / 255, "green": int(said[2:4], 16) / 255,
            "blue": int(said[4:6], 16) / 255}


def _style_words(edit: dict) -> list[str]:
    words = []
    for key in ("bold", "italic", "underline", "strikethrough"):
        if edit.get(key) is not None:
            words.append(key if edit[key] else f"not {key}")
    if edit.get("font_size") is not None:
        words.append(f"{edit['font_size']} pt")
    if edit.get("font"):
        words.append(f"in {edit['font']}")
    if edit.get("color") is not None:
        words.append(f"coloured {edit['color']}" if _rgb_or_none(edit["color"]) else "colour taken off")
    if edit.get("highlight") is not None:
        words.append(f"highlighted {edit['highlight']}" if _rgb_or_none(edit["highlight"])
                     else "highlight taken off")
    if "link" in edit and edit["link"] is not None:
        words.append(f"linked to {edit['link']}" if str(edit["link"]).strip() else "link taken off")
    return words


def _rgb_or_none(value) -> bool:
    try:
        return _rgb(value) is not None
    except CannotDoThat:
        return False
