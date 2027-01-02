"""The person's own file, changed as they asked and given back as a new one (night 90 of the ledger, 2 January 2027).

- `word_edit`: words replaced, added or taken out in a Word or PowerPoint file, and nothing else of it touched.
- `excel_edit`: cells changed and rows added in an Excel file, its formulas and its look kept.
- `pdf_arrange`: PDFs joined, split, their pages put in order, left out or turned.
- `picture_change`: a picture made smaller, cropped, turned or saved as another kind, without where it was taken.

Their own file is never written to. A Word and an Excel file are changed as the text they are inside, a few letters
at a time: a library that reads and writes one again loses what it does not know. It all happens in a process of its
own (`ask`), as anything that opens somebody else's file does.
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import subprocess
import sys
import zipfile
from html import unescape

SECONDS = 100
#: The most one file may come to once it is opened up.
MOST_INSIDE = 400 * 1024 * 1024
MOST_FILES, MOST_CHANGES = 20, 200
MOST_CELLS = 2_000_000


class Cannot(Exception):
    """It was not changed, with why."""


def _x(text: str) -> str:
    plain = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]", "", str(text))
    return plain.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Package:
    """An Office file's parts, read when asked for and written back as they were but for the ones changed."""

    def __init__(self, path: str) -> None:
        try:
            self.zip = zipfile.ZipFile(path)
        except zipfile.BadZipFile:
            raise Cannot("It could not be opened. If it has a password, ask for a copy without one.") from None
        if sum(one.file_size for one in self.zip.infolist()) > MOST_INSIDE:
            raise Cannot("It is too big to change here.")
        self.names = self.zip.namelist()
        self.new: dict[str, str | None] = {}
        if any(n.startswith("_xmlsignatures/") for n in self.names):
            raise Cannot("It is signed, and any change would break the signature. Ask for a copy that is not.")

    def text(self, name: str) -> str:
        got = self.new.get(name)
        if got is not None:
            return got
        raw = self.zip.read(name)
        return raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace")

    def put(self, name: str, text: str | None) -> None:
        self.new[name] = text

    def data(self) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
            for one in self.zip.infolist():
                if one.filename not in self.new:
                    zf.writestr(one, self.zip.read(one), compress_type=one.compress_type if one.compress_type in (0, 8) else 8)
                elif self.new[one.filename] is not None:
                    text = re.sub(r'(<\?xml[^>]*encoding=")[^"]+', r"\1UTF-8", str(self.new[one.filename]), count=1)
                    zf.writestr(one.filename, text.encode("utf-8"), compress_type=8)
        return out.getvalue()


# --- words ------------------------------------------------------------------------------------------

#: Marks that look the same to whoever reads them, one for one.
_SAME = str.maketrans({" ": " ", " ": " ", " ": " ", "’": "'", "‘": "'", "ʼ": "'", "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
                       "–": "-", "—": "-", "‑": "-", "−": "-", "\t": " ", "\n": " "})


class Paragraph:
    """One paragraph of a part: where it is, its words, and where each piece of them is in the XML."""

    __slots__ = ("start", "end", "pieces", "text")

    def __init__(self, start: int) -> None:
        self.start, self.end = start, 0
        #: [where the words of a piece begin in the XML, where they end, the words, where its tag begins]
        self.pieces: list[list] = []
        self.text = ""


def _paragraphs(xml: str, p: str) -> list[Paragraph]:
    """Every paragraph of a part, `p` being w in Word and a in PowerPoint, one inside another (a text box) apart."""
    out: list[Paragraph] = []
    open_: list[Paragraph] = []
    for m in re.finditer(rf"<{p}:p(?=[\s>/])[^>]*?(/?)>|</{p}:p>|<{p}:t(?=[\s>/])[^>]*?(/?)>|<{p}:(?:tab|br|cr)(?:\s[^>]*)?/>", xml):
        tag = m[0]
        if tag.startswith(f"</{p}:p>"):
            if open_:
                one = open_.pop()
                one.end = m.end()
                one.text = "".join(x[2] for x in one.pieces)
                out.append(one)
        elif tag.startswith(f"<{p}:p"):
            if not m[1]:
                open_.append(Paragraph(m.start()))
        elif open_:
            if tag.startswith(f"<{p}:t") and not tag.startswith(f"<{p}:tab"):
                if not m[2]:
                    end = xml.find(f"</{p}:t>", m.end())
                    if end < 0:
                        continue
                    open_[-1].pieces.append([m.end(), end, unescape(xml[m.end():end]), m.start()])
            else:
                open_[-1].pieces.append([-1, -1, "\t" if "tab" in tag else "\n", -1])
    return sorted(out, key=lambda o: o.start)


def _written(text: str, p: str) -> str:
    """Words as they go between two tags of a piece of text, a new line as a break."""
    lines = [_x(line) for line in str(text).split("\n")]
    if p == "a":
        return " ".join(lines)
    return '</w:t><w:br/><w:t xml:space="preserve">'.join(lines)


def _put(xml: str, one: Paragraph, start: int, end: int, new: str, p: str) -> str:
    """The letters from `start` to `end` of a paragraph's words made into `new`, in the look of the first of them."""
    edits, at, given = [], 0, False
    for begins, ends, words, tag in one.pieces:
        a, b = max(start, at), min(end, at + len(words))
        inside = a < b or start == end == at + len(words) and not given
        if inside and begins >= 0:
            left = words[:max(0, a - at)] if a < b else words
            right = words[b - at:] if a < b else ""
            edits.append((tag, begins, ends, _x(left) + ("" if given else _written(new, p)) + _x(right)))
            given = True
        at += len(words)
    if not given:
        raise Cannot("Those words are only a tab or a line break.")
    for tag, begins, ends, words in reversed(edits):
        head = xml[tag:begins]
        if p == "w" and "xml:space" not in head:
            head = head[:-1] + ' xml:space="preserve">'
        xml = xml[:tag] + head + words + xml[ends:]
    return xml


def _around(text: str, at: int, size: int) -> str:
    return " ".join(text[max(0, at - 30):at + size + 30].split())


def words(path: str, ending: str, changes: list[dict]) -> tuple[bytes, dict]:
    """A Word or a PowerPoint file with its words changed: {find, replace, all} and {after, add}."""
    pack = Package(path)
    if ending in (".pptx", ".ppsx"):
        p, parts = "a", [n for n in pack.names if re.fullmatch(r"ppt/(?:slides/slide|notesSlides/notesSlide)\d+\.xml", n)]
        parts.sort(key=lambda n: ("notes" in n, int(re.sub(r"\D", "", n) or 0)))
    else:
        p, parts = "w", [n for n in pack.names if re.fullmatch(r"word/(?:document\d*|header\d*|footer\d*|footnotes|endnotes)\.xml", n)]
        parts.sort(key=lambda n: (not n.startswith("word/document"), n))
    if not parts:
        raise Cannot("It has no words to change.")
    done, wrong = [], []
    for change in changes[:MOST_CHANGES]:
        if not isinstance(change, dict):
            continue
        wanted = str(change.get("find") or change.get("after") or "").strip("\n")
        plain = wanted.translate(_SAME)
        if not plain.strip():
            wrong.append("a change without the words to look for")
            continue
        found = []
        for part in parts:
            if p == "w" and "</w:p>" not in pack.text(part):
                continue
            for one in _paragraphs(pack.text(part), p):
                text, at = one.text.translate(_SAME), 0
                while (at := text.find(plain, at)) >= 0:
                    whole = not (at and plain[0].isalnum() and text[at - 1].isalnum()
                                 or plain[-1].isalnum() and text[at + len(plain):at + len(plain) + 1].isalnum())
                    found.append((part, one.start, at, _around(one.text, at, len(plain)), whole))
                    at += len(plain)
        # A whole word before a part of one: "the" is not in "other".
        found = [f for f in found if f[4]] or found
        if not found:
            low = [o.text for part in parts for o in _paragraphs(pack.text(part), p) if plain.lower() in o.text.translate(_SAME).lower()]
            wrong.append(f'"{wanted[:80]}" is nowhere in it' + (f', but this is: "{_around(low[0], low[0].translate(_SAME).lower().find(plain.lower()), len(plain))}"' if low else
                         " as one piece: give words that stand in one paragraph"))
            continue
        adding = not change.get("find")
        if len(found) > 1 and (adding or not change.get("all")):
            wrong.append(f'"{wanted[:80]}" is in {len(found)} places ({"; ".join(f[3] for f in found[:4])}): give more of the words around the one meant'
                         + ("" if adding else ", or all: true for every one"))
            continue
        for part, start, at, _said, _whole in reversed(found):
            xml = pack.text(part)
            one = next(o for o in _paragraphs(xml, p) if o.start == start)
            if adding:
                new = str(change.get("add") or "")
                xml = xml[:one.end] + "".join(_like(xml[one.start:one.end], line, p) for line in new.split("\n") if line.strip()) + xml[one.end:]
            else:
                new = str(change.get("replace") or "")
                alone = not new and at == 0 and len(plain) >= len(one.text.strip())
                if alone and _may_go(xml, one, p):
                    xml = xml[:one.start] + xml[one.end:]
                else:
                    xml = _put(xml, one, at, at + len(plain), new, p)
            pack.put(part, xml)
        done.append({"was": "" if adding else wanted[:120], "now": str(change.get("add" if adding else "replace") or "")[:120], "times": len(found)})
    if not done:
        raise Cannot("Nothing was changed: " + "; ".join(wrong) + ".")
    return pack.data(), {"done": done, "wrong": wrong, "tracked": p == "w" and bool(re.search(r"<w:(?:ins|del) ", pack.text(parts[0])))}


def _may_go(xml: str, one: Paragraph, p: str) -> bool:
    """Whether an emptied paragraph can go whole: not one that ends a part, nor the only one of a cell or a box."""
    inside = xml[one.start:one.end]
    if f"<{p}:sectPr" in inside or "<w:drawing" in inside or "<w:pict" in inside:
        return False
    before, after = xml[:one.start].rstrip(), xml[one.end:].lstrip()
    return before.endswith(f"</{p}:p>") or after.startswith((f"<{p}:p>", f"<{p}:p "))


def _like(paragraph: str, text: str, p: str) -> str:
    """A new paragraph in the look of another one."""
    look = re.search(rf"<{p}:pPr(?:\s[^>]*)?(?:/>|>.*?</{p}:pPr>)", paragraph, re.S)
    first = re.search(rf"<{p}:r(?:\s[^>]*)?>\s*(<{p}:rPr(?:\s[^>]*)?(?:/>|>.*?</{p}:rPr>))?", paragraph, re.S)
    ppr = re.sub(r"<w:sectPr.*?</w:sectPr>|<w:sectPr[^>]*/>|<w:rPr>\s*<w:(?:ins|del) .*?</w:rPr>", "", look[0], flags=re.S) if look else ""
    return f"<{p}:p>{ppr}<{p}:r>{(first[1] if first else '') or ''}<{p}:t{' xml:space=\"preserve\"' if p == 'w' else ''}>{_x(text)}</{p}:t></{p}:r></{p}:p>"


# --- cells ------------------------------------------------------------------------------------------

_ROW = re.compile(r"<row(?=[\s>/])([^>]*?)(?:/>|>(.*?)</row>)", re.S)
_CELL = re.compile(r"<c(?=[\s>/])([^>]*?)(?:/>|>(.*?)</c>)", re.S)
_AT = re.compile(r"(?<![\w.$:!'])((?:'(?:[^']|'')+'|[A-Za-z_\u0080-￿][\w.\u0080-￿]*)!)?(\$?)([A-Z]{1,3})(\$?)(\d{1,7})(?::(\$?)([A-Z]{1,3})(\$?)(\d{1,7}))?(?![\w(!.])")
_TOTAL = re.compile(r"^(?:grand |sub)?[- ]?totals?\b|^sum$|^общо|^всичко|^сума$|^gesamt|^summe$|^razem|^suma$", re.I)


def _attr(attrs: str, name: str) -> str:
    m = re.search(rf'(?<![\w:]){name}="([^"]*)"', attrs)
    return m[1] if m else ""


def _each_ref(formula: str, change) -> str:
    """A formula with each of its references put through `change(sheet, match)`; words in quotes are left alone."""
    out = []
    for n, part in enumerate(re.split(r'("(?:[^"]|"")*")', formula)):
        out.append(part if n % 2 else _AT.sub(lambda m: change((m[1] or "")[:-1].strip("'").replace("''", "'"), m), part))
    return "".join(out)


def _moved(formula: str, rows: int, columns: int) -> str:
    """A formula as it is when copied so many rows down and columns across."""
    from .office_files import column, letters

    def one(_sheet, m) -> str:
        def corner(c_fixed, c, r_fixed, r) -> str:
            col = c if c_fixed else letters(max(0, column(c) + columns))
            return f"{c_fixed}{col}{r_fixed}{r if r_fixed else max(1, int(r) + rows)}"

        return (m[1] or "") + corner(m[2], m[3], m[4], m[5]) + (":" + corner(m[6], m[7], m[8], m[9]) if m[7] else "")

    return _each_ref(formula, one)


class Sheet:
    def __init__(self, pack: Package, name: str, part: str) -> None:
        self.pack, self.name, self.part = pack, name, part
        xml = pack.text(part)
        m = re.search(r"<sheetData(?:\s[^>]*)?(?:/>|>(.*)</sheetData>)", xml, re.S)
        if not m:
            raise Cannot(f"The sheet {name} is written in a way that cannot be changed here.")
        self.head, self.tail = xml[:m.start()], xml[m.end():]
        #: row number -> [its attributes, {column: [style, type, formula or None, formula's attributes, value as XML]}]
        self.rows: dict[int, list] = {}
        self.touched = False
        at, shared = 0, {}
        for row in _ROW.finditer(m[1] or ""):
            at = int(_attr(row[1], "r") or at + 1)
            cells: dict[int, list] = {}
            col = -1
            for cell in _CELL.finditer(row[2] or ""):
                from .office_files import column

                ref = re.match(r"[A-Z]+", _attr(cell[1], "r"))
                col = column(ref[0]) if ref else col + 1
                body = cell[2] or ""
                f = re.search(r"<f(?=[\s>/])([^>]*?)(?:/>|>(.*?)</f>)", body, re.S)
                formula, how = (unescape(f[2] or ""), f[1]) if f else (None, "")
                if f and _attr(how, "t") == "shared":
                    ident = _attr(how, "si")
                    if formula:
                        shared[ident] = (formula, at, col)
                    elif ident in shared:
                        master = shared[ident]
                        formula = _moved(master[0], at - master[1], col - master[2])
                    how = ""
                value = body[:f.start()] + body[f.end():] if f else body
                cells[col] = [_attr(cell[1], "s"), _attr(cell[1], "t"), formula, how, value]
            self.rows[at] = [re.sub(r'\s*\br="\d+"', "", row[1]), cells]

    def xml(self) -> str:
        from .office_files import letters

        out = []
        wide = 0
        for r in sorted(self.rows):
            attrs, cells = self.rows[r]
            said = []
            for c in sorted(cells):
                style, kind, formula, how, value = cells[c]
                wide = max(wide, c)
                f = "" if formula is None else f"<f{' ' + how.strip() if how.strip() else ''}>{_x(formula)}</f>"
                said.append(f'<c r="{letters(c)}{r}"' + (f' s="{style}"' if style else "") + (f' t="{kind}"' if kind else "")
                            + (f">{f}{value}</c>" if f or value else "/>"))
            attrs = re.sub(r'\s*spans="[^"]*"', "", attrs).rstrip()
            out.append(f'<row r="{r}"{attrs}>' + "".join(said) + "</row>")
        head = re.sub(r'(<dimension ref=")[^"]*', rf"\g<1>A1:{letters(wide)}{max(self.rows or [1])}", self.head)
        return head + "<sheetData>" + "".join(out) + "</sheetData>" + self.tail


class Workbook:
    def __init__(self, path: str) -> None:
        from .extracting import _shared_strings, _sheets

        self.pack = Package(path)
        names = set(self.pack.names)
        self.shared = _shared_strings(self.pack.zip) if "xl/sharedStrings.xml" in names else []
        self.sheets = [Sheet(self.pack, title, part) for title, part in _sheets(self.pack.zip, names) if part in names and "/worksheets/" in part]
        if not self.sheets:
            raise Cannot("It has no sheet to change.")
        if sum(len(row[1]) for s in self.sheets for row in s.rows.values()) > MOST_CELLS:
            raise Cannot("It is too big to change here.")
        self.looks: dict[str, str] = {}

    def sheet(self, name) -> Sheet:
        wanted = " ".join(str(name or "").split()).lower()
        if not wanted:
            if len(self.sheets) == 1:
                return self.sheets[0]
            raise Cannot("Say which sheet: " + ", ".join(s.name for s in self.sheets) + ".")
        for s in self.sheets:
            if " ".join(s.name.split()).lower() == wanted:
                return s
        raise Cannot(f"There is no sheet {name}. It has: " + ", ".join(s.name for s in self.sheets) + ".")

    def seen(self, cell: list | None):
        """What a cell holds: a number, words, True or False, or None."""
        if not cell:
            return None
        _style, kind, _formula, _how, value = cell
        v = re.search(r"<v(?:\s[^>]*)?>(.*?)</v>", value, re.S)
        if kind == "inlineStr":
            return "".join(unescape(t) for t in re.findall(r"<t(?:\s[^>]*)?>(.*?)</t>", value, re.S))
        if not v:
            return None
        text = unescape(v[1])
        if kind == "s":
            return self.shared[int(text)] if text.isdigit() and int(text) < len(self.shared) else None
        if kind == "b":
            return text == "1"
        if kind in ("str", "e", "d"):
            return text
        try:
            return float(text)
        except ValueError:
            return text

    def book(self):
        """The workbook as `office_files.Book` works it out, or None for one too big for it."""
        from .office_files import Book

        grids = {}
        for s in self.sheets:
            most = max(s.rows, default=0)
            if most > 100_000 or sum(c[2] is not None for row in s.rows.values() for c in row[1].values()) > 20_000:
                return None
            grid: list[list] = [[] for _ in range(most)]
            for r, (_attrs, cells) in s.rows.items():
                line: list = [None] * (max(cells, default=-1) + 1)
                for c, cell in cells.items():
                    line[c] = "=" + cell[2] if cell[2] is not None else self.seen(cell)
                grid[r - 1] = line
            grids[s.name] = grid
        return Book(grids)

    def style(self, base: str, fmt: str) -> str:
        """A style like `base` that shows its number as `fmt`, added to the workbook."""
        key = f"{base or 0}|{fmt}"
        if key in self.looks:
            return self.looks[key]
        part = "xl/styles.xml"
        if part not in self.pack.names:
            return base
        xml = self.pack.text(part)
        block = re.search(r"<cellXfs[^>]*>(.*?)</cellXfs>", xml, re.S)
        if not block:
            return base
        styles = re.findall(r"<xf(?=[\s/>])[^>]*?/>|<xf(?=[\s>])[^>]*>.*?</xf>", block[1], re.S)
        was = styles[int(base or 0)] if int(base or 0) < len(styles) else '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        ident = max([163, *(int(n) for n in re.findall(r'<numFmt\s[^>]*numFmtId="(\d+)"', xml))]) + 1
        new = re.sub(r'\s(?:numFmtId|applyNumberFormat)="[^"]*"', "", was).replace("<xf", f'<xf numFmtId="{ident}" applyNumberFormat="1"', 1)
        xml = xml.replace(block[0], f'<cellXfs count="{len(styles) + 1}">{block[1]}{new}</cellXfs>', 1)
        own = f'<numFmt numFmtId="{ident}" formatCode="{_x(fmt).replace(chr(34), "&quot;")}"/>'
        if "</numFmts>" in xml:
            xml = re.sub(r'<numFmts[^>]*>', f'<numFmts count="{len(re.findall("<numFmt ", xml)) + 1}">', xml, count=1).replace("</numFmts>", own + "</numFmts>", 1)
        else:
            xml = re.sub(r"(<styleSheet[^>]*>)", lambda m: m[1] + f'<numFmts count="1">{own}</numFmts>', xml, count=1)
        self.pack.put(part, xml)
        self.looks[key] = str(len(styles))
        return self.looks[key]

    def set(self, s: Sheet, r: int, c: int, value, like: list | None = None) -> None:
        """One cell given a value: a number, words, a day as 2026-05-03, TRUE or FALSE, =a formula, or None to empty it."""
        from .office_files import typed

        cells = s.rows.setdefault(r, ["", {}])[1]
        was = cells.get(c)
        if was and _attr(was[3], "t") == "array":
            raise Cannot("That cell is part of a formula over many cells, which cannot be changed here.")
        style = (was or like or [""])[0]
        s.touched = True
        if isinstance(value, str) and value.startswith("=") and len(value) > 1:
            cells[c] = [style, "", value[1:].replace(";", ",") if '"' not in value else value[1:], "", ""]
            return
        got, fmt = typed(value)
        if got is None:
            if style:
                cells[c] = [style, "", None, "", ""]
            else:
                cells.pop(c, None)
        elif isinstance(got, bool):
            cells[c] = [style, "b", None, "", f"<v>{int(got)}</v>"]
        elif isinstance(got, float):
            # A day or a percentage keeps a look that already says so, and is given one where there is none.
            if ("yy" in fmt or "%" in fmt) and not self._says(style, "%" if "%" in fmt else "d"):
                style = self.style(style, fmt)
            cells[c] = [style, "", None, "", f"<v>{got:.15g}</v>"]
        else:
            cells[c] = [style, "inlineStr", None, "", f'<is><t xml:space="preserve">{_x(got)}</t></is>']

    def _says(self, style: str, what: str) -> bool:
        from .extracting import sheet_looks

        if not hasattr(self, "_kinds"):
            self._kinds = sheet_looks(self.pack.zip, set(self.pack.names))[0]
        n = int(style or 0)
        return n < len(self._kinds) and what in self._kinds[n]

    # rows

    def _full(self, s: Sheet, r: int) -> bool:
        return any(c[2] is not None or self.seen(c) not in (None, "") for c in s.rows.get(r, ["", {}])[1].values())

    def _is_total(self, s: Sheet, r: int) -> bool:
        cells = s.rows[r][1]
        words_ = [self.seen(cells[c]) for c in sorted(cells)[:4]]
        if any(isinstance(w, str) and _TOTAL.match(w.strip()) for w in words_):
            return True
        sums = [c[2] for c in cells.values() if c[2] is not None]
        return bool(sums) and all(re.match(r"(?:SUM|SUBTOTAL|AVERAGE)\(", f, re.I) for f in sums) and \
            any(int(m[9]) - int(m[5]) >= 1 and int(m[9]) in (r - 1, r - 2) for f in sums for m in _AT.finditer(f) if m[9])

    def add(self, s: Sheet, rows: list) -> tuple[int, int]:
        """Rows put after the last one of the sheet and above its total. (the first new row, how many)."""
        from .table_ask import _head

        full = [r for r in sorted(s.rows) if self._full(s, r)]
        if not full:
            last, first_column, heads = 0, 0, {}
        else:
            grid = [(r, [self.seen(s.rows[r][1].get(c)) for c in range(max(s.rows[r][1], default=-1) + 1)]) for r in full[:12]]
            at = _head(grid)
            top = grid[at][1] if at >= 0 else []
            heads = {" ".join(str(t).split()).lower(): i for i, t in reversed(list(enumerate(top))) if isinstance(t, str) and t.strip()}
            first_column = min(heads.values(), default=0)
            low = grid[at][0] if at >= 0 else 0
            n = len(full) - 1
            while n > 0 and full[n] > low and self._is_total(s, full[n]):
                n -= 1
            last = full[n]
        under = [r for r in full if r > last]
        if under:
            self._make_room(s, last, len(rows))
        self._grow(s, last, len(rows))
        pattern = s.rows.get(last, ["", {}])
        is_head = bool(heads) and last == grid[at][0] if full else False
        for i, given in enumerate(rows):
            r = last + 1 + i
            values: dict[int, object] = {}
            if isinstance(given, dict):
                for key, value in given.items():
                    where = heads.get(" ".join(str(key).split()).lower())
                    if where is None:
                        raise Cannot(f"The sheet {s.name} has no column {key}. It has: " + ", ".join(h for h in heads) + ".")
                    values[where] = value
            elif isinstance(given, list):
                values = {first_column + n: v for n, v in enumerate(given)}
            s.rows[r] = [pattern[0] if not is_head else "", {}]
            for c in sorted(set(values) | (set() if is_head else set(pattern[1]))):
                like = None if is_head else pattern[1].get(c)
                if values.get(c) is None and like:
                    formula = like[2]
                    s.rows[r][1][c] = [like[0], "", _moved(formula, r - last, 0), "", ""] if formula is not None and not _attr(like[3], "t") else [like[0], "", None, "", ""]
                elif values.get(c) is not None:
                    self.set(s, r, c, values[c], like)
        s.touched = True
        return last + 1, len(rows)

    def _shift(self, text: str, sheet: str, home: str, last: int, n: int, move: bool, own_row: int = 0) -> str:
        """A formula after `n` rows came under row `last` of `sheet`: what is lower moves down, and a range that ended
        in that row takes the new ones in, but for a running total in that very row."""
        def one(named, m) -> str:
            if (named or home).lower() != sheet.lower():
                return m[0]
            a, b = int(m[5]), int(m[9]) if m[9] else 0
            new_a = a + n if move and a > last else a
            new_b = b + n if b and (move and b > last or b == last and a < b and not (home.lower() == sheet.lower() and own_row == last)) else b
            return (m[1] or "") + f"{m[2]}{m[3]}{m[4]}{new_a}" + (f":{m[6]}{m[7]}{m[8]}{new_b}" if m[7] else "")

        return _each_ref(text, one)

    def _make_room(self, s: Sheet, last: int, n: int) -> None:
        if re.search(r"<legacyDrawing ", s.tail) and any(
                "comments" in name and re.search(rf'<comment ref="[A-Z]+(?:{"|".join(str(r) for r in s.rows if r > last)})"', self.pack.text(name))
                for name in self.pack.names if name.startswith("xl/comments")):
            raise Cannot("There is a comment under the last row, and rows cannot be put above it here.")
        for r in sorted((r for r in s.rows if r > last), reverse=True):
            s.rows[r + n] = s.rows.pop(r)
        self._fix(s, last, n, True)

    def _grow(self, s: Sheet, last: int, n: int) -> None:
        full_below = any(r > last + n for r in s.rows)
        if not full_below:
            self._fix(s, last, n, False)

    def _fix(self, s: Sheet, last: int, n: int, move: bool) -> None:
        """Every reference to the sheet's rows, all over the workbook, after rows came under `last`."""
        for other in self.sheets:
            for r, (_attrs, cells) in other.rows.items():
                for cell in cells.values():
                    if cell[2]:
                        new = self._shift(cell[2], s.name, other.name, last, n, move, r)
                        if new != cell[2]:
                            cell[2], other.touched = new, True
        def area(m) -> str:
            return m[1] + " ".join(self._shift(a, s.name, s.name, last, n, move) for a in m[2].split()) + '"'

        for attr in ("ref", "sqref"):
            s.head = re.sub(rf'((?<![\w:]){attr}=")([^"]*)"', area, s.head) if attr != "ref" else s.head
            s.tail = re.sub(rf'((?<![\w:]){attr}=")([^"]*)"', area, s.tail)
        s.tail = re.sub(r"(<formula[12]?>)(.*?)(</formula[12]?>)", lambda m: m[1] + _x(self._shift(unescape(m[2]), s.name, s.name, last, n, move)) + m[3], s.tail, flags=re.S)
        book = self.pack.text("xl/workbook.xml")
        new = re.sub(r"(<definedName[^>]*>)(.*?)(</definedName>)", lambda m: m[1] + _x(self._shift(unescape(m[2]), s.name, "", last, n, move)) + m[3], book, flags=re.S)
        if new != book:
            self.pack.put("xl/workbook.xml", new)
        for name in self.pack.names:
            if re.fullmatch(r"xl/charts/chart[\w]*\.xml", name):
                was = self.pack.text(name)
                now = re.sub(r"(<c:f>)(.*?)(</c:f>)", lambda m: m[1] + _x(self._shift(unescape(m[2]), s.name, "", last, n, move)) + m[3], was, flags=re.S)
                if now != was:
                    self.pack.put(name, now)
        rels = re.sub(r"([^/]+)$", r"_rels/\1.rels", s.part)
        for target in re.findall(r'Target="([^"]*tables/table\d+\.xml)"', self.pack.text(rels)) if rels in self.pack.names else []:
            name = "xl/tables/" + target.rsplit("/", 1)[1]
            if name in self.pack.names:
                self.pack.put(name, re.sub(r'((?<![\w:])ref=")([^"]*)"', area, self.pack.text(name)))

    def finish(self, before) -> list[dict]:
        """The results of the formulas put right, and which of them came out different: {cell, was, now}."""
        from .office_files import letters, words_of

        after, changed = self.book(), []
        olds = before or {}
        for s in self.sheets:
            for r in sorted(s.rows):
                for c, cell in s.rows[r][1].items():
                    if cell[2] is None or _attr(cell[3], "t"):
                        continue
                    was, known = self.seen(cell), olds.get(id(cell), (None, True))
                    try:
                        if after is None or not known[1]:
                            raise Cannot("")
                        now = after.value(s.name, r - 1, c)
                    except Exception:  # noqa: BLE001 - what is not worked out here, Excel works out as it opens the file
                        if "<v" in cell[4]:
                            cell[1], cell[4], s.touched = "", "", True
                        continue
                    if _alike(was, now):
                        continue
                    s.touched = True
                    if isinstance(now, bool):
                        cell[1], cell[4] = "b", f"<v>{int(now)}</v>"
                    elif isinstance(now, (int, float)):
                        cell[1], cell[4] = "", f"<v>{now:.15g}</v>"
                    else:
                        cell[1], cell[4] = "str", f"<v>{_x(words_of(now))}</v>"
                    if was is not None:
                        changed.append({"cell": f"{s.name}!{letters(c)}{r}", "was": words_of(was), "now": words_of(now)})
        return changed

    def known(self) -> dict:
        """For each formula, whether it is worked out here to what Excel had: {id of its cell: (its value, whether)}."""
        book, out = self.book(), {}
        for s in self.sheets:
            for r, (_attrs, cells) in s.rows.items():
                for c, cell in cells.items():
                    if cell[2] is None:
                        continue
                    was = self.seen(cell)
                    try:
                        out[id(cell)] = was, book is not None and (was is None or _alike(was, book.value(s.name, r - 1, c)))
                    except Exception:  # noqa: BLE001
                        out[id(cell)] = was, False
        return out

    def data(self) -> bytes:
        for s in self.sheets:
            if s.touched:
                self.pack.put(s.part, s.xml())
        if "xl/calcChain.xml" in self.pack.names:
            # The order Excel last worked things out in. It makes its own again.
            self.pack.put("xl/calcChain.xml", None)
            self.pack.put("[Content_Types].xml", re.sub(r"<Override[^>]*calcChain[^>]*/>", "", self.pack.text("[Content_Types].xml")))
            self.pack.put("xl/_rels/workbook.xml.rels", re.sub(r"<Relationship\s[^>]*calcChain[^>]*/>", "", self.pack.text("xl/_rels/workbook.xml.rels")))
        book = self.pack.text("xl/workbook.xml")
        if "<calcPr" in book:
            book = re.sub(r"<calcPr([^>]*?)(/?)>", lambda m: "<calcPr" + re.sub(r'\s*fullCalcOnLoad="[^"]*"', "", m[1]) + ' fullCalcOnLoad="1"' + m[2] + ">", book, count=1)
        else:
            book = re.sub(r"(</definedNames>|</sheets>)(?!.*(?:</definedNames>))", r'\1<calcPr calcId="0" fullCalcOnLoad="1"/>', book, count=1, flags=re.S)
        self.pack.put("xl/workbook.xml", book)
        return self.pack.data()


def _alike(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
    return (a if a is not None else "") == (b if b is not None else "")


def cells(path: str, changes: list[dict], more: list[dict]) -> tuple[bytes, dict]:
    """An Excel file with cells changed ({sheet, cell, value}) and rows added ({sheet, rows})."""
    from .office_files import column, words_of

    book = Workbook(path)
    known = book.known()
    done, wrong, added = [], [], []
    for change in changes[:MOST_CHANGES]:
        ref = str(change.get("cell") or "").replace("$", "").upper().strip()
        sheet = change.get("sheet")
        if "!" in ref:
            sheet, ref = str(change.get("cell")).replace("$", "").rpartition("!")[::2]
            sheet, ref = sheet.strip("'"), ref.upper().strip()
        m = re.fullmatch(r"([A-Z]{1,3})([1-9]\d{0,6})", ref)
        try:
            if not m:
                raise Cannot(f"{change.get('cell')} is not a cell: give one such as B7")
            s = book.sheet(sheet)
            r, c = int(m[2]), column(m[1])
            was = s.rows.get(r, ["", {}])[1].get(c)
            before = ("=" + was[2] if was[2] is not None else words_of(book.seen(was))) if was else ""
            value = change.get("value")
            book.set(s, r, c, value)
            done.append({"cell": f"{s.name}!{m[0]}", "was": before[:80], "now": words_of(value)[:80] if value is not None else ""})
        except Cannot as exc:
            wrong.append(str(exc))
    for one in more[:20]:
        rows = [r for r in one.get("rows") or [] if isinstance(r, (list, dict)) and r][:500]
        if not rows:
            continue
        try:
            s = book.sheet(one.get("sheet"))
            first, n = book.add(s, rows)
            added.append({"sheet": s.name, "first": first, "rows": n})
        except Cannot as exc:
            wrong.append(str(exc))
    if not done and not added:
        raise Cannot("Nothing was changed: " + "; ".join(wrong or ["say which cells to change or which rows to add"]) + ".")
    worked = book.finish(known)
    return book.data(), {"done": done, "added": added, "wrong": wrong, "worked": worked[:14], "worked_all": len(worked)}


# --- pages ------------------------------------------------------------------------------------------


def _pages(said, most: int) -> list[int]:
    """Which pages "1-3, 7, 9-" means, counted from 0; "last" and "-1" are the last one."""
    text = str(said or "all").lower().replace("–", "-").replace("last", str(most)).strip()
    if text in ("all", "every", "*", ""):
        return list(range(most))
    out: list[int] = []
    for part in re.split(r"[,;\s]+(?!-)", re.sub(r"\s*-\s*", "-", text)):
        m = re.fullmatch(r"(\d*)-(\d*)|(\d+)", part)
        if not m or part == "-":
            raise Cannot(f"\"{said}\" does not say which pages. Write them as 1-3, 7.")
        a, b = (int(m[3]), int(m[3])) if m[3] else (int(m[1] or 1), int(m[2] or most))
        if min(a, b) < 1 or max(a, b) > most:
            raise Cannot(f"There is no page {max(a, b) if max(a, b) > most else min(a, b)}: it has {most}.")
        out += range(a - 1, b) if a <= b else range(a - 1, b - 2, -1)
    return out


def pdfs(files: list[dict]) -> tuple[list[bytes], list[dict]]:
    """Each PDF to make of pages of others: {name, parts: [{path, name, pages, turn}]}."""
    import logging

    from pypdf import PdfReader, PdfWriter

    logging.disable(logging.CRITICAL)
    held: dict[str, PdfReader] = {}
    out, said = [], []
    for one in files[:MOST_FILES]:
        writer, count, signed = PdfWriter(), 0, False
        for part in one["parts"]:
            reader = held.get(part["path"])
            if reader is None:
                reader = held[part["path"]] = PdfReader(part["path"])
                if reader.is_encrypted and not reader.decrypt(""):
                    raise Cannot(f"{part['name']} is locked with a password. Ask for a copy without one.")
            wanted = _pages(part.get("pages"), len(reader.pages))
            if not wanted:
                raise Cannot(f"No page of {part['name']} was asked for.")
            signed = signed or any(f.get("/FT") == "/Sig" and f.get("/V") is not None for f in (reader.get_fields() or {}).values())
            before = len(writer.pages)
            writer.append(reader, pages=wanted, import_outline=len(wanted) == len(reader.pages))
            turn = part.get("turn")
            if isinstance(turn, (int, float)) and int(turn) % 360:
                if int(turn) % 90:
                    raise Cannot("A page is turned by 90, 180 or 270.")
                for n in range(before, len(writer.pages)):
                    writer.pages[n].rotate(int(turn) % 360)
            count += len(wanted)
        if not count:
            raise Cannot("Say which files and which pages go in it.")
        made = io.BytesIO()
        writer.write(made)
        out.append(made.getvalue())
        said.append({"name": one["name"], "pages": count, "signed": signed})
    if not out:
        raise Cannot("Say which PDFs to make and of which pages.")
    return out, said


# --- pictures ---------------------------------------------------------------------------------------

_KINDS = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP"}


def picture(path: str, want: dict) -> tuple[bytes, dict]:
    """A picture at another size, kind or weight, cut or turned, and never with where it was taken."""
    from PIL import Image, ImageOps

    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    Image.MAX_IMAGE_PIXELS = 120_000_000
    with Image.open(path) as img:
        kind = _KINDS.get(str(want.get("format") or "").lower().lstrip("."))
        if want.get("format") and not kind:
            raise Cannot("It can be a JPG, a PNG or a WebP.")
        kind = kind or (img.format if img.format in ("JPEG", "PNG", "WEBP") else "JPEG")
        profile = img.info.get("icc_profile")
        placed = bool(img.getexif().get_ifd(0x8825)) if hasattr(img, "getexif") else False
        img = ImageOps.exif_transpose(img)
        first = img.size
        clear = img.mode in ("RGBA", "LA", "PA") or img.mode == "P" and "transparency" in img.info
        img = img.convert("RGBA" if clear else "L" if img.mode == "L" else "RGB")
    turn = want.get("turn")
    if isinstance(turn, (int, float)) and int(turn) % 360:
        img = img.rotate(-int(turn), expand=True)

    def whole(name: str) -> int:
        value = want.get(name)
        if value in (None, "", 0):
            return 0
        if not isinstance(value, (int, float)) or not 1 <= value <= 12_000:
            raise Cannot(f"{name} is a number of pixels from 1 to 12000.")
        return int(value)

    wide, high = whole("width"), whole("height")
    crop, grown = want.get("crop"), False
    if isinstance(crop, str) and (m := re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[:x/]\s*(\d+(?:\.\d+)?)\s*", crop)) and float(m[1]) and float(m[2]):
        share = float(m[1]) / float(m[2])
        size = (min(img.width, round(img.height * share)), min(img.height, round(img.width / share)))
        img = ImageOps.fit(img, size, Image.Resampling.LANCZOS, centering=(0.5, 0.4))
    if wide and high:
        grown = wide > img.width or high > img.height
        # Both given is that very size: cut to its shape from the middle, never squeezed.
        img = ImageOps.fit(img, (wide, high), Image.Resampling.LANCZOS, centering=(0.5, 0.4))
    elif wide or high:
        scale = wide / img.width if wide else high / img.height
        grown = scale > 1
        img = img.resize((wide or max(1, round(img.width * scale)), high or max(1, round(img.height * scale))), Image.Resampling.LANCZOS)
    if kind == "JPEG" and img.mode == "RGBA":
        under = Image.new("RGB", img.size, "white")
        under.paste(img, mask=img.getchannel("A"))
        img = under

    def saved(one, quality: int) -> bytes:
        out = io.BytesIO()
        more = {"icc_profile": profile} if profile and one.mode != "L" else {}
        if kind == "PNG":
            one.save(out, kind, optimize=True, **more)
        else:
            one.save(out, kind, quality=quality, **({"optimize": True, "progressive": True} if kind == "JPEG" else {"method": 5}), **more)
        return out.getvalue()

    most = want.get("max_kb")
    most = int(float(most) * 1000) if isinstance(most, (int, float)) and most > 0 else 0
    data, shrunk = saved(img, 90), False
    if most and len(data) > most:
        if most < 2000:
            raise Cannot("No picture is worth looking at under 2 KB.")
        one = img
        for _try in range(14):
            if kind == "PNG":
                data = saved(one, 0)
            else:
                low, top, data = 35, 90, b""
                while low <= top:
                    middle = (low + top) // 2
                    got = saved(one, middle)
                    if len(got) <= most:
                        data, low = got, middle + 1
                    else:
                        top = middle - 1
                data = data or saved(one, 35)
            if len(data) <= most:
                break
            if wide and high and kind == "PNG" and not want.get("format"):
                raise Cannot(f"At {wide} by {high} as a PNG it cannot be that light. Ask for a JPG.")
            shrunk = True
            ratio = max(0.5, min(0.92, math.sqrt(most / len(data))))
            one = one.resize((max(1, round(one.width * ratio)), max(1, round(one.height * ratio))), Image.Resampling.LANCZOS)
        if len(data) > most:
            raise Cannot("It could not be made that light.")
        img = one
    return data, {"wide": img.width, "high": img.height, "was": list(first), "kind": {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[kind],
                  "placed": placed, "grown": grown, "shrunk": shrunk}


# --- asked ------------------------------------------------------------------------------------------


def ask(what: str, given: dict, folder: str) -> dict:
    """One of them, in a process of its own that writes what it made into `folder` as 0, 1 ... Raises Cannot."""
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG", "LC_ALL", "TMPDIR")}
    env.update(PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    try:
        done = subprocess.run([sys.executable, "-m", "rouh.changed_files", what, folder], input=json.dumps(given).encode(), env=env,
                              cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), capture_output=True, timeout=SECONDS, check=False)
        got = json.loads(done.stdout.decode("utf-8") or "{}")
    except (subprocess.TimeoutExpired, OSError, ValueError):
        raise Cannot("It took too long, or could not be opened.") from None
    if not got or "no" in got:
        raise Cannot(got.get("no") or "It could not be opened.")
    return got


def main(argv: list[str]) -> int:
    from .extracting import _hold_back

    _hold_back()
    what, folder = argv[:2]
    given = json.loads(sys.stdin.read())
    try:
        if what == "words":
            made, said = words(given["path"], given["ending"], given["changes"])
            made = [made]
        elif what == "cells":
            made, said = cells(given["path"], given["changes"], given["rows"])
            made = [made]
        elif what == "pdfs":
            made, files = pdfs(given["files"])
            said = {"files": files}
        else:
            made, said = picture(given["path"], given["want"])
            made = [made]
        for n, data in enumerate(made):
            with open(os.path.join(folder, str(n)), "wb") as fh:
                fh.write(data)
    except Cannot as exc:
        said = {"no": str(exc)}
    except Exception as exc:  # noqa: BLE001 - somebody else's file, broken in any way there is
        said = {"no": f"It could not be opened and changed ({type(exc).__name__})."}
    sys.stdout.write(json.dumps(said, ensure_ascii=False))
    return 0


__all__ = ["Cannot", "ask", "cells", "pdfs", "picture", "words"]

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
