"""Word, Excel and PowerPoint files written from a chat (night 89, `rouh/made_files.py`).

Each is a zip of XML parts, written here by hand with the standard library alone: `word` from Markdown, `excel`
from rows, with formulas that stay formulas and carry their worked out value too (a phone's preview shows the
value it is given and works nothing out), and `slides` from titles and points. What comes out is plain and even:
one typeface, one accent colour, a table with its heading row marked.
"""
from __future__ import annotations

import datetime as dt
import io
import math
import re
import zipfile
from xml.sax.saxutils import escape, quoteattr

INK, QUIET, ACCENT, PALE = "1F2430", "5B6472", "2F5D8C", "E9EFF5"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


class Refused(Exception):
    """It cannot be made from what was given, with why in words the model can act on."""


def clean(text) -> str:
    """Text without what XML cannot hold."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿\ud800-\udfff]", "", str(text if text is not None else ""))


def _x(text) -> str:
    return escape(clean(text))


def _q(text) -> str:
    return quoteattr(clean(text))


def _zip(parts: dict[str, str | bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, body in parts.items():
            zf.writestr(name, body)
    return out.getvalue()


def _rels(rows: list[tuple[str, str, str]], outside: frozenset = frozenset()) -> str:
    return (HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(f'<Relationship Id="{i}" Type="{t}" Target={_q(to)}' + (' TargetMode="External"' if i in outside else "") + "/>"
                      for i, t, to in rows) + "</Relationships>")


def _types(parts: list[tuple[str, str]]) -> str:
    return (HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            + "".join(f'<Override PartName="/{n}" ContentType="{t}"/>' for n, t in parts) + "</Types>")


CORE_TYPE = "application/vnd.openxmlformats-package.core-properties+xml"
CORE_REL = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"


def _core(title: str) -> str:
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (HEAD + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{_x(title)}</dc:title><dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
            f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified></cp:coreProperties>')


# --- Markdown, read into blocks ------------------------------------------------------------------

_INLINE = re.compile(
    r"(?P<code>`+)(?P<coded>.+?)(?P=code)"
    r"|!?\[(?P<label>[^\]]*)\]\((?P<to>[^()\s]*(?:\([^()\s]*\)[^()\s]*)*)(?:\s+\"[^\"]*\")?\)"
    r"|(?P<b3>\*\*\*)(?=\S)(?P<bi>.+?)(?<=\S)\*\*\*"
    r"|(?P<b2>\*\*|__)(?=\S)(?P<bold>.+?)(?<=\S)(?P=b2)"
    r"|(?<![\w*])\*(?=[^\s*])(?P<it>.+?)(?<=[^\s*])\*(?![\w*])"
    r"|(?<![\w_])_(?=[^\s_])(?P<it2>.+?)(?<=[^\s_])_(?![\w_])"
    r"|~~(?=\S)(?P<gone>.+?)(?<=\S)~~"
    r"|\\(?P<raw>[\\`*_{}\[\]()#+\-.!|~>])", re.S)


def runs(text: str, look: frozenset = frozenset(), link: str = "") -> list[tuple[str, frozenset, str]]:
    """(words, how they look, where they lead) for each piece of a line of Markdown."""
    out, at = [], 0
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    for m in _INLINE.finditer(text):
        if m.start() > at:
            out.append((text[at:m.start()], look, link))
        at = m.end()
        if m["coded"] is not None:
            out.append((m["coded"].strip(), look | {"code"}, link))
        elif m["label"] is not None:
            to = m["to"] if re.match(r"(?:https?|mailto|tel):", m["to"], re.I) else ""
            out.extend(runs(m["label"] or m["to"], look, to or link))
        elif m["bi"] is not None:
            out.extend(runs(m["bi"], look | {"bold", "italic"}, link))
        elif m["bold"] is not None:
            out.extend(runs(m["bold"], look | {"bold"}, link))
        elif m["it"] is not None or m["it2"] is not None:
            out.extend(runs(m["it"] or m["it2"], look | {"italic"}, link))
        elif m["gone"] is not None:
            out.extend(runs(m["gone"], look | {"gone"}, link))
        else:
            out.append((m["raw"], look, link))
    if at < len(text):
        out.append((text[at:], look, link))
    return [r for r in out if r[0]]


def plain(text: str) -> str:
    return "".join(r[0] for r in runs(text))


_LIST = re.compile(r"^(\s*)(?:([-*+•])|(\d{1,4})[.)])\s+(.*)$")


def _cells(line: str) -> list[str]:
    line = line.strip()
    line = line[1:] if line.startswith("|") else line
    line = line[:-1] if line.endswith("|") and not line.endswith("\\|") else line
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)]


def blocks(text: str) -> list[dict]:
    """Markdown as blocks: heading, para, item, quote, code, table, rule, page."""
    lines = clean(text).replace("\r\n", "\n").replace("\r", "\n").expandtabs(4).split("\n")
    out: list[dict] = []
    at, para = 0, []
    steps: list[int] = []
    group = 0

    def flush() -> None:
        if para:
            # A line ended early is meant, as in an address; one that runs to the margin was only wrapped.
            out.append({"kind": "para", "text": "".join(
                p.strip() + ("" if i == len(para) - 1 else " " if len(p) >= 60 and not p.endswith("  ") else "<br>")
                for i, p in enumerate(para))})
            para.clear()

    while at < len(lines):
        line = lines[at]
        fence = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence:
            flush()
            body, at = [], at + 1
            while at < len(lines) and not lines[at].strip().startswith(fence[1]):
                body.append(lines[at])
                at += 1
            out.append({"kind": "code", "lines": body})
            at += 1
            continue
        head = re.match(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*$", line)
        item = _LIST.match(line)
        if re.fullmatch(r"\s*(?:\\pagebreak|<div style=\"page-break[^>]*></div>|\\newpage)\s*", line):
            flush()
            out.append({"kind": "page"})
        elif head:
            flush()
            steps = []
            out.append({"kind": "heading", "level": len(head[1]), "text": head[2]})
        elif re.fullmatch(r"\s{0,3}([-*_])(?:\s*\1){2,}\s*", line):
            flush()
            out.append({"kind": "rule"})
        elif "|" in line and at + 1 < len(lines) and re.fullmatch(r"\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*", lines[at + 1]) \
                and "-" in lines[at + 1] and len(_cells(line)) == len(_cells(lines[at + 1])):
            flush()
            sides = ["center" if c.startswith(":") and c.endswith(":") else "right" if c.endswith(":") else "left"
                     for c in _cells(lines[at + 1])]
            rows, at = [_cells(line)], at + 2
            while at < len(lines) and "|" in lines[at] and lines[at].strip():
                rows.append((_cells(lines[at]) + [""] * len(sides))[:len(sides)])
                at += 1
            out.append({"kind": "table", "rows": rows, "sides": sides})
            continue
        elif item and not (para and item[3] and item[3] != "1"):
            flush()
            deep = len(item[1])
            if not out or out[-1]["kind"] != "item":
                steps, group = [], group + 1
            while steps and deep < steps[-1]:
                steps.pop()
            if not steps or deep > steps[-1]:
                steps.append(deep)
            words = item[4]
            tick = re.match(r"\[( |x|X)\]\s+(.*)", words)
            out.append({"kind": "item", "level": min(len(steps) - 1, 5), "number": int(item[3]) if item[3] else None, "group": group,
                        "text": ("☑ " if tick[1] != " " else "☐ ") + tick[2] if tick else words, "tick": bool(tick)})
        elif re.match(r"^\s{0,3}>", line):
            flush()
            out.append({"kind": "quote", "text": re.sub(r"^\s{0,3}>\s?", "", line)})
        elif not line.strip():
            flush()
        elif out and out[-1]["kind"] == "item" and line.startswith("  ") and not para:
            out[-1]["text"] += "<br>" + line.strip()
        else:
            para.append(line)
        at += 1
    flush()
    return [b for b in out if b["kind"] != "quote" or b["text"].strip()]


#: How a letter begins. A letter has no title over it: the file is named with it only.
_DEAR = re.compile(r"(?:dear|hi|hello|to whom it may|sehr geehrte[rs]?|liebe[rs]?|car[oa]|chère?|cher|bonjour|madame|monsieur|gentile|"
                   r"geachte|beste)\b|уважаем|здравей|скъп|estimad|querid", re.I)


def is_letter(read: list[dict]) -> bool:
    return (not any(b["kind"] == "heading" for b in read)
            and any(b["kind"] == "para" and len(b["text"]) < 80 and _DEAR.match(plain(b["text"]).strip()) for b in read[:8]))


# --- Word ----------------------------------------------------------------------------------------


def _word_styles() -> str:
    def style(ident, name, size, *, bold=False, colour=INK, before=0, after=120, level=None, more="", p=""):
        keep = "<w:keepNext/><w:keepLines/>" if level is not None else ""
        out = f'<w:outlineLvl w:val="{level}"/>' if level is not None else ""
        return (f'<w:style w:type="paragraph" w:styleId="{ident}"><w:name w:val="{name}"/><w:basedOn w:val="Normal"/>'
                f'<w:next w:val="Normal"/><w:qFormat/><w:pPr>{keep}{p}<w:spacing w:before="{before}" w:after="{after}"/>{more}{out}</w:pPr>'
                f'<w:rPr>{"<w:b/>" if bold else ""}<w:color w:val="{colour}"/><w:sz w:val="{size}"/></w:rPr></w:style>')

    heads = "".join(style(f"Heading{n}", f"heading {n}", size, bold=True, before=before, after=80, level=n - 1, colour=colour)
                    for n, size, before, colour in ((1, 32, 360, INK), (2, 26, 280, ACCENT), (3, 23, 220, INK), (4, 22, 180, QUIET),
                                                    (5, 22, 160, QUIET), (6, 22, 160, QUIET)))
    return (HEAD + f'<w:styles xmlns:w="{W}"><w:docDefaults><w:rPrDefault><w:rPr>'
            '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" w:cs="Calibri"/><w:sz w:val="22"/><w:szCs w:val="22"/>'
            '</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
            '</w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/>'
            f'<w:rPr><w:color w:val="{INK}"/></w:rPr></w:style>'
            + style("Title", "Title", 44, bold=True, after=200) + heads
            + style("ListParagraph", "List Paragraph", 22, after=60)
            + style("Quote", "Quote", 22, colour=QUIET, after=120, more='<w:ind w:left="567" w:right="567"/>')
            + style("Code", "Code", 19, after=0, p='<w:shd w:val="clear" w:color="auto" w:fill="F3F5F8"/>')
            + '<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/>'
            '<w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/>'
            '<w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style></w:styles>')


def _word_numbers(groups: list[tuple[int, int]]) -> str:
    """Two lists, dots and numbers, and one more of the numbers for each list, so that each starts again."""
    dots = "".join(f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="{"•◦▪•◦▪"[i]}"/><w:lvlJc w:val="left"/>'
                   f'<w:pPr><w:ind w:left="{(i + 1) * 425}" w:hanging="283"/></w:pPr></w:lvl>' for i in range(6))
    kinds = ("decimal", "lowerLetter", "lowerRoman") * 2
    nums = "".join(f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="{kinds[i]}"/><w:lvlText w:val="%{i + 1}."/><w:lvlJc w:val="left"/>'
                   f'<w:pPr><w:ind w:left="{(i + 1) * 425}" w:hanging="340"/></w:pPr></w:lvl>' for i in range(6))
    return (HEAD + f'<w:numbering xmlns:w="{W}"><w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>{dots}</w:abstractNum>'
            f'<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="multilevel"/>{nums}</w:abstractNum>'
            '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
            + "".join(f'<w:num w:numId="{n}"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="{start}"/></w:lvlOverride></w:num>'
                      for n, start in groups) + "</w:numbering>")


def word(title: str, content: str, paper: str = "A4") -> bytes:
    """A Word file: the title, then the Markdown as headings, paragraphs, lists, tables and quotes."""
    links: dict[str, str] = {}
    groups: dict[int, tuple[int, int]] = {}

    def run(text: str, look: frozenset, more: str = "") -> str:
        props = (('<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/>' if "code" in look else "")
                 + ("<w:b/>" if "bold" in look else "") + ("<w:i/>" if "italic" in look else "")
                 + ("<w:strike/>" if "gone" in look else "") + more)
        body = "<w:br/>".join(f'<w:t xml:space="preserve">{_x(t)}</w:t>' if t else "" for t in text.split("\n"))
        return f'<w:r>{f"<w:rPr>{props}</w:rPr>" if props else ""}{body}</w:r>'

    def inline(text: str, bold: bool = False) -> str:
        out = []
        for words, look, to in runs(text):
            look = look | {"bold"} if bold else look
            if to:
                ident = links.setdefault(to, f"rId{len(links) + 10}")
                out.append(f'<w:hyperlink r:id="{ident}">{run(words, look, f"""<w:color w:val="{ACCENT}"/><w:u w:val="single"/>""")}</w:hyperlink>')
            else:
                out.append(run(words, look))
        return "".join(out)

    def para(text: str, style: str = "", extra: str = "", bold: bool = False) -> str:
        props = (f'<w:pStyle w:val="{style}"/>' if style else "") + extra
        return f'<w:p>{f"<w:pPr>{props}</w:pPr>" if props else ""}{inline(text, bold)}</w:p>'

    wide, high = (12240, 15840) if paper.lower() == "letter" else (11906, 16838)
    room = wide - 2 * 1304

    def table(block: dict) -> str:
        rows, sides = block["rows"], block["sides"]
        longest = [min(60, max([3, *(max(len(w) for w in plain(r[c]).split() or [""]) * 1.6 for r in rows),
                                *(len(plain(r[c])) * .8 for r in rows)])) for c in range(len(sides))]
        widths = [int(room * n / sum(longest)) for n in longest]
        edge = 'w:val="single" w:sz="4" w:space="0" w:color="C9D2DC"'
        out = [f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/><w:tblBorders><w:top {edge}/><w:bottom {edge}/><w:insideH {edge}/></w:tblBorders>'
               '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:top w:w="60" w:type="dxa"/><w:left w:w="100" w:type="dxa"/><w:bottom w:w="60" w:type="dxa"/>'
               '<w:right w:w="100" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>' + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths) + "</w:tblGrid>"]
        for i, row in enumerate(rows):
            out.append("<w:tr>" + ('<w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>' if not i else "<w:trPr><w:cantSplit/></w:trPr>"))
            for c, cell in enumerate(row):
                shade = f'<w:shd w:val="clear" w:color="auto" w:fill="{PALE}"/>' if not i else ""
                out.append(f'<w:tc><w:tcPr><w:tcW w:w="{widths[c]}" w:type="dxa"/>{shade}</w:tcPr>'
                           + para(cell, extra='<w:spacing w:after="0"/>' + (f'<w:jc w:val="{sides[c]}"/>' if sides[c] != "left" else ""), bold=not i)
                           + "</w:tc>")
            out.append("</w:tr>")
        return "".join(out) + '</w:tbl><w:p><w:pPr><w:spacing w:after="60"/></w:pPr></w:p>'

    read = blocks(content)
    title = clean(title).strip()
    body = []
    if is_letter(read):
        pass
    elif title and not (read and read[0]["kind"] == "heading" and plain(read[0]["text"]).strip().lower() == title.lower()):
        body.append(para(title.replace("*", "\\*").replace("_", "\\_"), "Title"))
    elif read and title:
        body.append(para(read.pop(0)["text"], "Title"))
    for b in read:
        kind = b["kind"]
        if kind == "heading":
            body.append(para(b["text"], f"Heading{b['level']}"))
        elif kind == "para":
            body.append(para(b["text"]))
        elif kind == "quote":
            body.append(para(b["text"], "Quote"))
        elif kind == "item":
            if b["tick"]:
                body.append(para(b["text"], "ListParagraph", f'<w:ind w:left="{(b["level"] + 1) * 425}" w:hanging="340"/>'))
                continue
            num = 1
            if b["number"] is not None:
                if b["group"] not in groups:
                    groups[b["group"]] = (len(groups) + 2, b["number"] if not b["level"] else 1)
                num = groups[b["group"]][0]
            body.append(para(b["text"], "ListParagraph", f'<w:numPr><w:ilvl w:val="{b["level"]}"/><w:numId w:val="{num}"/></w:numPr>'))
        elif kind == "code":
            body += [f'<w:p><w:pPr><w:pStyle w:val="Code"/></w:pPr>{run(line, frozenset({"code"}))}</w:p>' for line in b["lines"] or [""]]
            body.append('<w:p><w:pPr><w:spacing w:after="60"/></w:pPr></w:p>')
        elif kind == "table":
            body.append(table(b))
        elif kind == "rule":
            body.append('<w:p><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="C9D2DC"/></w:pBdr><w:spacing w:after="160"/></w:pPr></w:p>')
        elif kind == "page":
            body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
    if not body:
        raise Refused("There is nothing to put in the document: give its words in content.")
    doc = (HEAD + f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>{"".join(body)}<w:sectPr><w:pgSz w:w="{wide}" w:h="{high}"/>'
           '<w:pgMar w:top="1304" w:right="1304" w:bottom="1304" w:left="1304" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>')
    base = "application/vnd.openxmlformats-officedocument.wordprocessingml."
    return _zip({
        "[Content_Types].xml": _types([("word/document.xml", base + "document.main+xml"), ("word/styles.xml", base + "styles+xml"),
                                       ("word/numbering.xml", base + "numbering+xml"), ("docProps/core.xml", CORE_TYPE)]),
        "_rels/.rels": _rels([("rId1", REL + "officeDocument", "word/document.xml"), ("rId2", CORE_REL, "docProps/core.xml")]),
        "docProps/core.xml": _core(title), "word/document.xml": doc, "word/styles.xml": _word_styles(),
        "word/numbering.xml": _word_numbers(list(groups.values())),
        "word/_rels/document.xml.rels": _rels([("rId1", REL + "styles", "styles.xml"), ("rId2", REL + "numbering", "numbering.xml"),
                                               *((i, REL + "hyperlink", to) for to, i in links.items())], frozenset(links.values())),
    })


# --- Excel: a formula worked out --------------------------------------------------------------------


class _Fault(Exception):
    """A formula that comes to an error, such as #DIV/0!."""


class _Unknown(Exception):
    """A formula with something in it that is not worked out here; Excel works it out when it opens the file."""


_TOKEN = re.compile(r"\s*(?:(?P<num>\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+)|(?P<str>\"(?:[^\"]|\"\")*\")"
                    r"|(?P<ref>(?:(?:'(?:[^']|'')+'|[A-Za-z_][\w.]*)!)?\$?[A-Za-z]{1,3}\$?\d{1,7}(?::\$?[A-Za-z]{1,3}\$?\d{1,7})?)(?![\w(])"
                    r"|(?P<name>[A-Za-z][\w.]*)|(?P<op><=|>=|<>|[-+*/^&=<>(),;%:]))")


def column(letters: str) -> int:
    n = 0
    for c in letters.upper():
        n = n * 26 + ord(c) - 64
    return n - 1


def letters(n: int) -> str:
    out = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


class Book:
    """The cells of a workbook being made, and what each formula in it comes to."""

    def __init__(self, sheets: dict[str, list[list]]) -> None:
        self.sheets = sheets
        self.done: dict[tuple, object] = {}
        self.busy: set[tuple] = set()
        self.by = {name.lower(): name for name in sheets}

    def value(self, sheet: str, r: int, c: int):
        key = (sheet, r, c)
        if key in self.done:
            got = self.done[key]
            if isinstance(got, Exception):
                raise got
            return got
        rows = self.sheets[sheet]
        cell = rows[r][c] if 0 <= r < len(rows) and 0 <= c < len(rows[r]) else None
        if not (isinstance(cell, str) and cell.startswith("=") and len(cell) > 1):
            return typed(cell)[0]
        if key in self.busy:
            raise Refused(f"The formula in {sheet}!{letters(c)}{r + 1} works itself out from itself. Point it at other cells.")
        if len(self.busy) > 400:
            raise _Unknown
        self.busy.add(key)
        try:
            self.done[key] = got = _Formula(self, sheet, cell[1:]).result()
            return got
        except (_Fault, _Unknown) as exc:
            self.done[key] = exc
            raise
        finally:
            self.busy.discard(key)


class _Formula:
    def __init__(self, book: Book, sheet: str, text: str) -> None:
        self.book, self.sheet = book, sheet
        self.tokens: list[tuple[str, str]] = []
        at = 0
        while at < len(text.rstrip()):
            m = _TOKEN.match(text, at)
            if not m:
                raise _Unknown
            self.tokens.append((m.lastgroup or "", m[m.lastgroup or 0]))
            at = m.end()
        self.at = 0

    def _peek(self) -> tuple[str, str]:
        return self.tokens[self.at] if self.at < len(self.tokens) else ("", "")

    def _next(self) -> tuple[str, str]:
        got = self._peek()
        self.at += 1
        return got

    def _take(self, *ops: str) -> str:
        kind, text = self._peek()
        if kind == "op" and text in ops:
            self.at += 1
            return text
        return ""

    def result(self):
        got = self._one(self._compare())
        if self.at < len(self.tokens):
            raise _Unknown
        return got

    @staticmethod
    def _one(value):
        if isinstance(value, list):
            if len(value) == 1 and len(value[0]) == 1:
                return value[0][0]
            raise _Unknown
        return value

    def _num(self, value) -> float:
        value = self._one(value)
        if value is None or value == "":
            if value == "":
                raise _Fault("#VALUE!")
            return 0.0
        if isinstance(value, bool):
            return float(value)
        if isinstance(value, (int, float)):
            return float(value)
        try:
            return float(str(value))
        except ValueError:
            raise _Fault("#VALUE!") from None

    def _compare(self):
        left = self._join()
        while op := self._take("=", "<>", "<", ">", "<=", ">="):
            a, b = self._one(left), self._one(self._join())
            a, b = ("" if x is None and isinstance(y, str) else 0 if x is None else x for x, y in ((a, b), (b, a)))
            if isinstance(a, str) != isinstance(b, str):
                left = {"=": False, "<>": True}.get(op, isinstance(b, str) == (op in ("<", "<=")))
                continue
            a, b = (a.lower(), b.lower()) if isinstance(a, str) else (a, b)
            left = {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
        return left

    def _join(self):
        left = self._sum()
        while self._take("&"):
            left = words_of(self._one(left)) + words_of(self._one(self._sum()))
        return left

    def _sum(self):
        left = self._times()
        while op := self._take("+", "-"):
            right = self._num(self._times())
            left = self._num(left) + right if op == "+" else self._num(left) - right
        return left

    def _times(self):
        left = self._power()
        while op := self._take("*", "/"):
            right = self._num(self._power())
            if op == "/":
                if right == 0:
                    raise _Fault("#DIV/0!")
                left = self._num(left) / right
            else:
                left = self._num(left) * right
        return left

    def _power(self):
        left = self._sign()
        while self._take("^"):
            try:
                left = self._num(left) ** self._num(self._sign())
            except (OverflowError, ZeroDivisionError):
                raise _Fault("#NUM!") from None
            if isinstance(left, complex):
                raise _Fault("#NUM!")
        return left

    def _sign(self):
        if self._take("-"):
            return -self._num(self._sign())
        if self._take("+"):
            return self._sign()
        got = self._atom()
        while self._take("%"):
            got = self._num(got) / 100
        return got

    def _atom(self):
        kind, text = self._next()
        if kind == "num":
            return float(text)
        if kind == "str":
            return text[1:-1].replace('""', '"')
        if kind == "ref":
            return self._cells(text)
        if kind == "op" and text == "(":
            got = self._compare()
            if not self._take(")"):
                raise _Unknown
            return got
        if kind == "name":
            if text.upper() in ("TRUE", "FALSE") and self._peek()[1] != "(":
                return text.upper() == "TRUE"
            if not self._take("("):
                raise _Unknown
            return self._call(text.upper())
        raise _Unknown

    def _cells(self, ref: str):
        sheet, _, where = ref.rpartition("!")
        name = self.sheet
        if sheet:
            sheet = sheet[1:-1].replace("''", "'") if sheet.startswith("'") else sheet
            name = self.book.by.get(sheet.lower(), "")
            if not name:
                raise Refused(f"A formula points at a sheet called {sheet}, and there is no such sheet.")
        first, _, last = where.replace("$", "").partition(":")
        m1 = re.fullmatch(r"([A-Za-z]+)(\d+)", first)
        m2 = re.fullmatch(r"([A-Za-z]+)(\d+)", last or first)
        r1, r2 = sorted((int(m1[2]) - 1, int(m2[2]) - 1))
        c1, c2 = sorted((column(m1[1]), column(m2[1])))
        if (r2 - r1 + 1) * (c2 - c1 + 1) > 200_000:
            raise _Unknown
        return [[self.book.value(name, r, c) for c in range(c1, c2 + 1)] for r in range(r1, r2 + 1)]

    def _call(self, name: str):
        if name in ("IF", "IFERROR"):
            return self._choose(name)
        args = []
        while not self._take(")"):
            args.append(self._compare())
            if not self._take(",", ";") and self._peek()[1] != ")":
                raise _Unknown
        flat = [v for a in args for v in ([x for row in a for x in row] if isinstance(a, list) else [a])]
        nums = [float(v) for v in flat if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if name == "SUM":
            return math.fsum(nums)
        if name in ("AVERAGE", "MEDIAN"):
            if not nums:
                raise _Fault("#DIV/0!" if name == "AVERAGE" else "#NUM!")
            nums.sort()
            n = len(nums)
            return math.fsum(nums) / n if name == "AVERAGE" else (nums[n // 2] if n % 2 else (nums[n // 2 - 1] + nums[n // 2]) / 2)
        if name in ("MIN", "MAX"):
            return (min if name == "MIN" else max)(nums) if nums else 0.0
        if name == "PRODUCT":
            return math.prod(nums) if nums else 0.0
        if name == "COUNT":
            return float(len(nums))
        if name == "COUNTA":
            return float(sum(v is not None for v in flat))
        if name in ("ROUND", "ROUNDUP", "ROUNDDOWN") and 1 <= len(args) <= 2:
            value, step = self._num(args[0]), 10.0 ** (int(self._num(args[1])) if len(args) > 1 else 0)
            size = abs(value) * step
            near = {"ROUND": math.floor(size + .5 + 1e-9), "ROUNDUP": math.ceil(size - 1e-9), "ROUNDDOWN": math.floor(size + 1e-9)}[name]
            return math.copysign(near / step, value) if near else 0.0
        if name == "ABS" and len(args) == 1:
            return abs(self._num(args[0]))
        if name == "INT" and len(args) == 1:
            return float(math.floor(self._num(args[0])))
        if name in ("AND", "OR") and flat:
            return (all if name == "AND" else any)(bool(v) for v in flat if v is not None)
        if name == "NOT" and len(args) == 1:
            return not self._one(args[0])
        if name in ("CONCATENATE", "CONCAT"):
            return "".join(words_of(v) for v in flat)
        if name in ("SUMIF", "COUNTIF", "AVERAGEIF") and len(args) >= 2 and isinstance(args[0], list):
            fits = _wanted(self._one(args[1]))
            places = [(r, c) for r, row in enumerate(args[0]) for c, v in enumerate(row) if fits(v)]
            if name == "COUNTIF":
                return float(len(places))
            held = args[2] if len(args) > 2 and isinstance(args[2], list) else args[0]
            got = [held[r][c] for r, c in places if r < len(held) and c < len(held[r])]
            got = [v for v in got if isinstance(v, (int, float)) and not isinstance(v, bool)]
            if name == "SUMIF":
                return math.fsum(got)
            if not got:
                raise _Fault("#DIV/0!")
            return math.fsum(got) / len(got)
        raise _Unknown

    def _choose(self, name: str):
        """IF and IFERROR work out only the side they take, so an error in the other is not theirs."""
        parts, depth, start = [], 0, self.at
        while self.at < len(self.tokens):
            _kind, text = self.tokens[self.at]
            if text == "(":
                depth += 1
            elif text == ")":
                if not depth:
                    parts.append((start, self.at))
                    break
                depth -= 1
            elif text in (",", ";") and not depth:
                parts.append((start, self.at))
                start = self.at + 1
            self.at += 1
        else:
            raise _Unknown
        end = self.at + 1

        def work(n: int):
            if n >= len(parts):
                return False
            one = _Formula.__new__(_Formula)
            one.book, one.sheet, one.tokens, one.at = self.book, self.sheet, self.tokens[parts[n][0]:parts[n][1]], 0
            return one.result() if one.tokens else 0.0

        self.at = end
        if name == "IF":
            test = work(0)
            return work(1) if (test if isinstance(test, bool) else self._num(test) != 0) else work(2)
        try:
            return work(0)
        except _Fault:
            return work(1)


def _wanted(rule):
    m = re.match(r"(<=|>=|<>|=|<|>)?(.*)", str(rule) if not isinstance(rule, float) else words_of(rule), re.S)
    op, text = m[1] or "=", m[2].strip()
    try:
        number = float(text)
    except ValueError:
        number = None

    def fits(v) -> bool:
        if number is not None:
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                return op == "<>"
            return {"=": v == number, "<>": v != number, "<": v < number, ">": v > number, "<=": v <= number, ">=": v >= number}[op]
        like = re.compile("".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in text), re.I | re.S)
        same = bool(like.fullmatch(words_of(v)))
        return same if op == "=" else not same if op == "<>" else False

    return fits


def words_of(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        return str(int(v)) if v == int(v) and abs(v) < 1e15 else f"{v:.12g}"
    return str(v)


#: What a cell typed as text really is: its number, and how Excel shows it.
_MONEY = re.compile(r"(-?)\s*([€$£¥])\s?(-?)(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?|(-?)(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s?(€|лв\.?|zł|kr|CHF|EUR|USD|GBP|BGN)")


def typed(cell) -> tuple[object, str]:
    """(its value, its number format) for one cell as it was given."""
    if cell is None or isinstance(cell, bool):
        return cell, ""
    if isinstance(cell, (int, float)):
        if isinstance(cell, float) and not math.isfinite(cell):
            return None, ""
        return float(cell), "#,##0.00" if isinstance(cell, float) and cell != int(cell) and abs(cell) >= 1000 else ""
    text = clean(cell).strip()
    if not text:
        return None, ""
    if re.fullmatch(r"-?(?:0|[1-9]\d{0,14})(?:\.\d{1,10})?", text):
        return float(text), ""
    if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):
        return float(text.replace(",", "")), "#,##0.00" if "." in text else "#,##0"
    if m := re.fullmatch(r"(-?\d+(?:\.\d+)?)\s?%", text):
        return float(m[1]) / 100, "0.0%" if "." in m[1] else "0%"
    if m := _MONEY.fullmatch(text):
        cents = m[5] or m[8] or ""
        value = float((m[4] or m[7]).replace(",", "") + cents) * (-1 if m[1] or m[3] or m[6] else 1)
        number = "#,##0.00" if cents else "#,##0"
        return value, f'"{m[2]}"{number}' if m[2] else f'{number}\\ "{m[9]}"'
    if m := re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)(?:[ T](\d\d):(\d\d))?", text):
        try:
            when = dt.datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4] or 0), int(m[5] or 0))
        except ValueError:
            return text, ""
        days = (when - dt.datetime(1899, 12, 30)) / dt.timedelta(days=1)
        if days > 60:
            return days, "yyyy\\-mm\\-dd\\ hh:mm" if m[4] else "yyyy\\-mm\\-dd"
    return text, ""


def _cents(fmt: str) -> str:
    """The same number format with two figures after the point."""
    return fmt if ".00" in fmt or "#,##0" not in fmt else fmt.replace("#,##0", "#,##0.00")


#: The heading of a column of shares.
_SHARE = re.compile(r"%|share|percent|\bpart\b|margin|дял|процент", re.I)


class _Shown:
    """How each cell's number is shown: as it was given, or as what its formula is worked out from."""

    def __init__(self, data: dict[str, list[list]], heads: dict[str, bool]) -> None:
        self.data, self.heads = data, heads
        self.by = {name.lower(): name for name in data}
        self.done: dict[tuple, str] = {}
        self.columns: dict[tuple, str] = {}
        for name, rows in data.items():
            for c in range(max(len(r) for r in rows)):
                seen = [f for r in rows if c < len(r) and "#,##0" in (f := typed(r[c])[1])]
                if seen:
                    # One column is shown one way: every amount in it with its sign, and with cents when one has them.
                    self.columns[name, c] = _cents(seen[0]) if any(".00" in f for f in seen) else seen[0]

    def of(self, sheet: str, r: int, c: int, deep: int = 0) -> str:
        key = (sheet, r, c)
        if key in self.done:
            return self.done[key]
        rows = self.data[sheet]
        cell = rows[r][c] if 0 <= r < len(rows) and 0 <= c < len(rows[r]) else None
        self.done[key] = ""
        if isinstance(cell, str) and len(cell) > 1 and cell.startswith("="):
            got = self._formula(sheet, c, cell[1:], deep)
        else:
            value, got = typed(cell)
            if isinstance(value, float) and not isinstance(cell, bool) and (not got or "#,##0" in got):
                got = self.columns.get((sheet, c), got)
        self.done[key] = got
        return got

    def _formula(self, sheet: str, c: int, text: str, deep: int) -> str:
        if deep > 50 or re.search(r"COUNT|MONTH|YEAR|LEN\(", text, re.I):
            return ""
        seen = []
        for m in _TOKEN.finditer(text):
            if m.lastgroup != "ref":
                continue
            to, _, where = m["ref"].rpartition("!")
            to = self.by.get(to.strip("'").replace("''", "'").lower(), sheet) if to else sheet
            a, _, b = where.replace("$", "").partition(":")
            a, b = (re.fullmatch(r"([A-Za-z]+)(\d+)", x) for x in (a, b or a))
            fmt = ""
            for r in range(int(a[2]) - 1, min(int(b[2]), int(a[2]) + 200)):
                fmt = self.of(to, r, column(a[1]), deep + 1)
                if fmt:
                    break
            seen.append(fmt)
        used = [f for f in seen if f]
        if not used:
            head = str(self.data[sheet][0][c] if self.heads[sheet] and c < len(self.data[sheet][0]) else "")
            return "0.0%" if "/" in text and "100" not in text and _SHARE.search(head) else ""
        if "/" in text and len(used) > 1 and _cents(used[0]) == _cents(used[-1]):
            # One amount out of another is a share, not an amount.
            head = str(self.data[sheet][0][c] if self.heads[sheet] and c < len(self.data[sheet][0]) else "")
            return "0.0%" if "100" not in text and _SHARE.search(head) else ""
        money = next((f for f in used if '"' in f), "")
        if used[0].startswith("yyyy") and "-" in text and len(used) > 1:
            return ""
        return money or ("" if "%" in used[0] and "*" in text else used[0])


#: Rows, columns and sheets one file may have.
MOST_ROWS, MOST_COLUMNS, MOST_SHEETS, MOST_ALL_CELLS = 20_000, 200, 20, 300_000


def sheet_name(name: str, taken: set[str], n: int) -> str:
    name = " ".join(re.sub(r"[\[\]:*?/\\]", " ", clean(name)).split()).strip("'")[:31].strip() or f"Sheet{n}"
    base, i = name, 2
    while name.lower() in taken:
        tail = f" ({i})"
        name, i = base[:31 - len(tail)] + tail, i + 1
    taken.add(name.lower())
    return name


def excel(title: str, sheets: list[dict]) -> tuple[bytes, dict]:
    """An Excel file, and what is in it: {"sheets", "rows", "formulas", "faults"}."""
    if not isinstance(sheets, list) or not sheets:
        raise Refused("Give sheets: a list, each with a name and its rows.")
    if len(sheets) > MOST_SHEETS:
        raise Refused(f"A file is made with {MOST_SHEETS} sheets at most.")
    taken: set[str] = set()
    data: dict[str, list[list]] = {}
    for i, one in enumerate(sheets, 1):
        one = one if isinstance(one, dict) else {"rows": one}
        rows = [list(r) if isinstance(r, (list, tuple)) else [r] for r in one.get("rows") or []]
        if len(rows) > MOST_ROWS or any(len(r) > MOST_COLUMNS for r in rows):
            raise Refused(f"A sheet is made with {MOST_ROWS:,} rows and {MOST_COLUMNS} columns at most.")
        if not any(any(c not in (None, "") for c in r) for r in rows):
            raise Refused(f"Sheet {i} has no rows. Give rows as lists of cells, the headings first.")
        data[sheet_name(str(one.get("name") or ""), taken, i)] = rows
    if sum(len(r) for rows in data.values() for r in rows) > MOST_ALL_CELLS:
        raise Refused("That is too many cells for one file.")
    book = Book(data)
    formats: dict[str, int] = {"": 0}
    #: (bold and shaded, number format, wrapped) -> its place in the list of looks
    looks: dict[tuple, int] = {("", ""): 0}
    formulas, faults = 0, []
    parts: dict[str, str | bytes] = {}

    def look(kind: str, fmt: str) -> int:
        if fmt and fmt not in formats:
            formats[fmt] = 164 + len(formats)
        return looks.setdefault((kind, fmt), len(looks))

    heads = {name: len(rows) > 1 and sum(isinstance(typed(c)[0], str) for c in rows[0]) * 2 > sum(c not in (None, "") for c in rows[0])
             for name, rows in data.items()}
    fmt_of = _Shown(data, heads)
    for n, (name, rows) in enumerate(data.items(), 1):
        head = heads[name]
        wide = max(len(r) for r in rows)
        widths = [0.0] * wide
        figures = [sum(isinstance(typed(r[c])[0], float) or str(r[c]).startswith("=") for r in rows[1:] if c < len(r)) * 2 > len(rows) - 1
                   for c in range(wide)]
        out = []
        for r, row in enumerate(rows):
            cells = []
            sums = not (head and not r) and isinstance(row[0] if row else None, str) and bool(
                re.match(r"(?:grand |sub)?-?total\b|sum\b|общо|всичко", str(row[0]).strip(), re.I))
            for c, cell in enumerate(row):
                where = f"{letters(c)}{r + 1}"
                kind = ("right" if figures[c] else "head") if head and not r else "sum" if sums else ""
                if isinstance(cell, str) and len(cell) > 1 and cell.startswith("=") and not (head and not r):
                    formulas += 1
                    fmt = fmt_of.of(name, r, c)
                    shown = "0" * 8
                    try:
                        value = book.value(name, r, c)
                        kind_of = ' t="str"' if isinstance(value, str) else ' t="b"' if isinstance(value, bool) else ""
                        body = "<v>" + _x(int(value) if isinstance(value, bool) else value if isinstance(value, str) else repr(value)) + "</v>" \
                            if value is not None else "<v>0</v>"
                        shown = words_of(round(value, 2) if isinstance(value, float) else value)
                        if isinstance(value, float) and value != int(value):
                            fmt = _cents(fmt) or "#,##0.00"
                    except _Fault as exc:
                        kind_of, body = ' t="e"', f"<v>{_x(exc)}</v>"
                        faults.append(f"{name}!{where} {exc}")
                    except (_Unknown, RecursionError):
                        kind_of, body = "", ""
                    cells.append(f'<c r="{where}" s="{look(kind, fmt)}"{kind_of}><f>{_x(cell[1:])}</f>{body}</c>')
                    widths[c] = max(widths[c], len(shown) + (4 if fmt else 1))
                    continue
                value, fmt = (clean(cell).strip() or None, "") if head and not r and cell is not None else (typed(cell)[0], fmt_of.of(name, r, c))
                if value is None:
                    if kind:
                        cells.append(f'<c r="{where}" s="{look(kind, "")}"/>')
                    continue
                long = isinstance(value, str) and (len(value) > 46 or "\n" in value)
                style = look(kind or ("wrap" if long else ""), fmt)
                if isinstance(value, bool):
                    cells.append(f'<c r="{where}" s="{style}" t="b"><v>{int(value)}</v></c>')
                elif isinstance(value, float):
                    cells.append(f'<c r="{where}" s="{style}"><v>{repr(int(value)) if value == int(value) and abs(value) < 1e15 else repr(value)}</v></c>')
                else:
                    cells.append(f'<c r="{where}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{_x(value)}</t></is></c>')
                size = 10 if fmt.startswith("yyyy") else max(len(line) for line in str(cell).split("\n")) + (3 if fmt else 0)
                widths[c] = max(widths[c], min(46, size))
            out.append(f'<row r="{r + 1}">{"".join(cells)}</row>')
        pane = '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/><selection pane="bottomLeft" activeCell="A2" sqref="A2"/>' if head else ""
        cols = "".join(f'<col min="{i}" max="{i}" width="{min(50, max(9, w * 1.1 + 2)):.1f}" customWidth="1"/>' for i, w in enumerate(widths, 1))
        parts[f"xl/worksheets/sheet{n}.xml"] = (
            HEAD + f'<worksheet xmlns="{S}"><dimension ref="A1:{letters(wide - 1)}{len(rows)}"/>'
            f'<sheetViews><sheetView{" tabSelected=" + chr(34) + "1" + chr(34) if n == 1 else ""} workbookViewId="0">{pane}</sheetView></sheetViews>'
            f'<sheetFormatPr defaultRowHeight="15"/><cols>{cols}</cols><sheetData>{"".join(out)}</sheetData>'
            '<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>'
            f'<pageSetup paperSize="9" orientation="{"landscape" if sum(widths) > 90 else "portrait"}"/></worksheet>')
    own = [(f, i) for f, i in formats.items() if i >= 164]
    xfs = []
    for kind, fmt in looks:
        bold, shaded = kind in ("head", "right", "sum"), kind in ("head", "right")
        xfs.append(f'<xf numFmtId="{formats[fmt]}" fontId="{1 if bold else 0}" fillId="{2 if shaded else 0}" borderId="{1 if kind == "sum" else 0}" xfId="0"'
                   f'{" applyNumberFormat=" + chr(34) + "1" + chr(34) if fmt else ""}{" applyFont=" + chr(34) + "1" + chr(34) if bold else ""}'
                   f'{" applyFill=" + chr(34) + "1" + chr(34) if shaded else ""}{" applyBorder=" + chr(34) + "1" + chr(34) if kind == "sum" else ""}'
                   + (f' applyAlignment="1"><alignment{" horizontal=" + chr(34) + "right" + chr(34) if kind == "right" else ""} vertical="top" wrapText="1"/></xf>'
                      if shaded or kind == "wrap" else "/>"))
    styles = (HEAD + f'<styleSheet xmlns="{S}">'
              + (f'<numFmts count="{len(own)}">' + "".join(f'<numFmt numFmtId="{i}" formatCode={_q(f)}/>' for f, i in own) + "</numFmts>" if own else "")
              + f'<fonts count="2"><font><sz val="11"/><color rgb="FF{INK}"/><name val="Calibri"/><family val="2"/></font>'
              f'<font><b/><sz val="11"/><color rgb="FF{INK}"/><name val="Calibri"/><family val="2"/></font></fonts>'
              '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
              f'<fill><patternFill patternType="solid"><fgColor rgb="FF{PALE}"/><bgColor indexed="64"/></patternFill></fill></fills>'
              '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left/><right/>'
              '<top style="thin"><color rgb="FF8A95A3"/></top><bottom/><diagonal/></border></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
              f'<cellXfs count="{len(xfs)}">{"".join(xfs)}</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
    base = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    names = list(data)
    parts.update({
        "[Content_Types].xml": _types([("xl/workbook.xml", base + "sheet.main+xml"), ("xl/styles.xml", base + "styles+xml"), ("docProps/core.xml", CORE_TYPE),
                                       *((f"xl/worksheets/sheet{i}.xml", base + "worksheet+xml") for i in range(1, len(names) + 1))]),
        "_rels/.rels": _rels([("rId1", REL + "officeDocument", "xl/workbook.xml"), ("rId2", CORE_REL, "docProps/core.xml")]),
        "docProps/core.xml": _core(title), "xl/styles.xml": styles,
        "xl/workbook.xml": (HEAD + f'<workbook xmlns="{S}" xmlns:r="{R}"><bookViews><workbookView xWindow="0" yWindow="0" windowWidth="24000" windowHeight="14000"/></bookViews><sheets>'
                            + "".join(f'<sheet name={_q(name)} sheetId="{i}" r:id="rId{i}"/>' for i, name in enumerate(names, 1))
                            + '</sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>'),
        "xl/_rels/workbook.xml.rels": _rels([*((f"rId{i}", REL + "worksheet", f"worksheets/sheet{i}.xml") for i in range(1, len(names) + 1)),
                                             (f"rId{len(names) + 1}", REL + "styles", "styles.xml")]),
    })
    order = ["[Content_Types].xml", "_rels/.rels"]
    return _zip({k: parts[k] for k in [*order, *(k for k in parts if k not in order)]}), {
        "sheets": names, "rows": sum(len(r) for r in data.values()), "formulas": formulas, "faults": faults[:20]}


# --- PowerPoint -------------------------------------------------------------------------------------

_EMU = 12700                                     # one point
_WIDE, _HIGH = 12192000, 6858000                 # 16:9
_LEFT, _ROOM = 60 * _EMU, _WIDE - 120 * _EMU


def _theme(name: str) -> str:
    def colour(tag, rgb):
        return f'<a:{tag}><a:srgbClr val="{rgb}"/></a:{tag}>'

    line = '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    fonts = '<a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/>'
    return (HEAD + f'<a:theme xmlns:a="{A}" name="{name}"><a:themeElements><a:clrScheme name="{name}">'
            + colour("dk1", INK) + colour("lt1", "FFFFFF") + colour("dk2", QUIET) + colour("lt2", PALE) + colour("accent1", ACCENT)
            + colour("accent2", "3E8E7E") + colour("accent3", "C98A2B") + colour("accent4", "A4503C") + colour("accent5", "6B5B95")
            + colour("accent6", "7A8594") + colour("hlink", ACCENT) + colour("folHlink", "6B5B95")
            + f'</a:clrScheme><a:fontScheme name="{name}"><a:majorFont>{fonts}</a:majorFont><a:minorFont>{fonts}</a:minorFont></a:fontScheme>'
            f'<a:fmtScheme name="{name}"><a:fillStyleLst>{fill * 3}</a:fillStyleLst><a:lnStyleLst>{line * 3}</a:lnStyleLst>'
            f'<a:effectStyleLst>{"<a:effectStyle><a:effectLst/></a:effectStyle>" * 3}</a:effectStyleLst><a:bgFillStyleLst>{fill * 3}</a:bgFillStyleLst>'
            '</a:fmtScheme></a:themeElements></a:theme>')


_GROUP = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
          '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')
_NS = f'xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}"'


def _shape(ident: int, name: str, holder: str, box: tuple[int, int, int, int] | None, body: str, anchor: str = "") -> str:
    place = f'<a:xfrm><a:off x="{box[0]}" y="{box[1]}"/><a:ext cx="{box[2]}" cy="{box[3]}"/></a:xfrm>' if box else ""
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{ident}" name="{name}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr>{holder}</p:nvPr></p:nvSpPr>'
            f'<p:spPr>{place}</p:spPr><p:txBody><a:bodyPr{f" anchor={chr(34)}{anchor}{chr(34)}" if anchor else ""}><a:normAutofit/></a:bodyPr><a:lstStyle/>{body}</p:txBody></p:sp>')


def _said(text: str, size: int = 0, colour: str = "", level: int = 0, bold: bool = False) -> str:
    out = []
    for words, look, _to in runs(text):
        props = (f' sz="{size * 100}"' if size else "") + (' b="1"' if bold or "bold" in look else "") + (' i="1"' if "italic" in look else "")
        inner = f'<a:solidFill><a:schemeClr val="{colour}"/></a:solidFill>' if colour else ""
        for i, line in enumerate(words.split("\n")):
            out.append(("<a:br/>" if i else "") + (f'<a:r><a:rPr lang="en-US"{props} dirty="0">{inner}</a:rPr><a:t>{_x(line)}</a:t></a:r>' if line else ""))
    return f'<a:p>{f"<a:pPr lvl={chr(34)}{level}{chr(34)}/>" if level else ""}{"".join(out)}</a:p>'


def _points(value) -> list[tuple[int, str]]:
    """(how deep, words) for each point: a list, a list in a list, or Markdown."""
    if isinstance(value, str):
        out = []
        for b in blocks(value):
            if b["kind"] == "item":
                out.append((min(2, b["level"]), b["text"]))
            elif b.get("text"):
                out.append((0, b["text"]))
        return out
    out = []
    for one in value or []:
        if isinstance(one, (list, tuple)):
            out += [(min(2, d + 1), t) for d, t in _points(list(one))]
        elif isinstance(one, str):
            m = re.match(r"^(\s*)(?:[-*•]\s+)?(.*)$", one, re.S)
            if m[2].strip():
                out.append((min(2, len(m[1].expandtabs(4)) // 2), m[2].strip()))
        elif one is not None:
            out.append((0, str(one)))
    return out


def _size(points: list[tuple[int, str]], high: float, wide: float = 840) -> int:
    """The largest size of words that fits the box, in points, from 26 down, or from 32 for a few."""
    for size in range(32 if len(points) < 5 else 26, 11, -1):
        lines = sum(max(1, math.ceil(len(plain(t)) * size * .5 / (wide - 24 - 22 * d))) + .35 for d, t in points)
        if lines * size * 1.15 <= high:
            return size
    return 12


def _slide_table(ident: int, rows: list[list], box: tuple[int, int, int, int]) -> str:
    rows = [[plain(str(c if c is not None else "")) for c in r] for r in rows]
    wide = max(len(r) for r in rows)
    rows = [r + [""] * (wide - len(r)) for r in rows]
    size = max(10, min(18, int(box[3] / _EMU / len(rows) / 1.9), int(900 / wide / 7)))
    longest = [max(4, min(40, max(len(r[c]) for r in rows))) for c in range(wide)]
    widths = [int(box[2] * n / sum(longest)) for n in longest]
    number = [all(re.fullmatch(r"[-+€$£]?\s?[\d.,]+\s?[%€]?|", r[c].strip()) for r in rows[1:]) and len(rows) > 1 for c in range(wide)]
    edge = '<a:lnL w="0"><a:noFill/></a:lnL><a:lnR w="0"><a:noFill/></a:lnR><a:lnT w="0"><a:noFill/></a:lnT><a:lnB w="6350"><a:solidFill><a:srgbClr val="C9D2DC"/></a:solidFill></a:lnB>'
    out = []
    for i, row in enumerate(rows):
        cells = "".join(f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr algn="{"r" if number[c] else "l"}"/>'
                        + (f'<a:r><a:rPr lang="en-US" sz="{size * 100}"{" b=" + chr(34) + "1" + chr(34) if not i else ""} dirty="0"/><a:t>{_x(t)}</a:t></a:r>' if t else "")
                        + f'</a:p></a:txBody><a:tcPr anchor="ctr">{edge}'
                        + ('<a:solidFill><a:schemeClr val="bg2"/></a:solidFill>' if not i else "<a:noFill/>") + "</a:tcPr></a:tc>" for c, t in enumerate(row))
        out.append(f'<a:tr h="{int(size * 1.9 * _EMU)}">{cells}</a:tr>')
    return (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{ident}" name="Table"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{box[0]}" y="{box[1]}"/><a:ext cx="{sum(widths)}" cy="{int(size * 1.9 * _EMU) * len(rows)}"/></p:xfrm>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr firstRow="1"/><a:tblGrid>'
            + "".join(f'<a:gridCol w="{w}"/>' for w in widths) + f'</a:tblGrid>{"".join(out)}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')


MOST_SLIDES = 100


def slides(title: str, pages: list[dict], subtitle: str = "") -> tuple[bytes, dict]:
    """A PowerPoint file: a first slide with the title, then one for each page, with its notes."""
    pages = [p for p in pages or [] if isinstance(p, dict)]
    if not pages:
        raise Refused("Give slides: a list, each with a title and its points.")
    if len(pages) > MOST_SLIDES:
        raise Refused(f"A deck is made with {MOST_SLIDES} slides at most.")
    title = clean(title).strip()
    made: list[tuple[str, str, str]] = []        # (its XML, its layout, its notes)
    if title:
        second = _shape(3, "Subtitle", '<p:ph type="subTitle" idx="1"/>', None, _said(subtitle)) if clean(subtitle).strip() else ""
        made.append((_shape(2, "Title", '<p:ph type="ctrTitle"/>', None, _said(title)) + second, "1", ""))
    crowded = []
    for n, page in enumerate(pages, 1):
        head = clean(page.get("title")).strip()
        points = _points(page.get("points") or page.get("content"))
        rows = page.get("table") or []
        rows = [list(r) for r in rows if isinstance(r, (list, tuple)) and r] if isinstance(rows, list) else []
        if not (head or points or rows):
            raise Refused(f"Slide {n} has nothing on it. Give it a title, and points or a table.")
        if not (points or rows):
            made.append((_shape(2, "Title", '<p:ph type="title"/>', None, _said(head)), "3", clean(page.get("notes"))))
            continue
        top, high = 130 * _EMU, _HIGH - 170 * _EMU
        body = _shape(2, "Title", '<p:ph type="title"/>', None, _said(head)) if head else ""
        if points:
            room = high if not rows else min(high // 2, int(len(points) * 34 * _EMU))
            size = _size(points, room / _EMU)
            if size < 15:
                crowded.append(n + bool(title))
            body += _shape(3, "Content", '<p:ph idx="1"/>', (_LEFT, top, _ROOM, room) if rows else None,
                           "".join(_said(t, max(11, size - 2 * d), "", d) for d, t in points))
            top, high = (top + room + 12 * _EMU, high - room - 12 * _EMU) if rows else (top, high)
        if rows:
            body += _slide_table(4, rows[:30], (_LEFT, top, _ROOM, high))
        made.append((body, "2", clean(page.get("notes"))))
    base = "application/vnd.openxmlformats-officedocument.presentationml."
    levels = "".join(f'<a:lvl{i}pPr marL="{(i - 1) * 285750 + 228600}" indent="-228600" algn="l" defTabSz="914400"><a:lnSpc><a:spcPct val="100000"/></a:lnSpc><a:spcBef><a:spcPts val="700"/></a:spcBef>'
                     f'<a:buClr><a:schemeClr val="accent1"/></a:buClr><a:buFont typeface="Arial"/><a:buChar char="•"/><a:defRPr sz="{s}"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/></a:defRPr></a:lvl{i}pPr>'
                     for i, s in enumerate((2400, 2200, 2000, 1800, 1800), 1))
    other = "".join(f'<a:lvl{i}pPr marL="{(i - 1) * 457200}" algn="l"><a:defRPr sz="1800"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill></a:defRPr></a:lvl{i}pPr>' for i in range(1, 6))
    title_box, body_box = (_LEFT, 40 * _EMU, _ROOM, 78 * _EMU), (_LEFT, 130 * _EMU, _ROOM, _HIGH - 170 * _EMU)
    holder = _said("Title")
    master = (HEAD + f'<p:sldMaster {_NS}><p:cSld><p:bg><p:bgPr><a:solidFill><a:schemeClr val="bg1"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>{_GROUP}'
              + _shape(2, "Title", '<p:ph type="title"/>', title_box, holder, "b") + _shape(3, "Content", '<p:ph type="body" idx="1"/>', body_box, _said("Text"))
              + '</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
              '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/><p:sldLayoutId id="2147483650" r:id="rId2"/><p:sldLayoutId id="2147483651" r:id="rId3"/></p:sldLayoutIdLst>'
              '<p:txStyles><p:titleStyle><a:lvl1pPr algn="l"><a:lnSpc><a:spcPct val="95000"/></a:lnSpc><a:defRPr sz="3200" b="1"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mj-lt"/></a:defRPr></a:lvl1pPr></p:titleStyle>'
              f'<p:bodyStyle>{levels}</p:bodyStyle><p:otherStyle>{other}</p:otherStyle></p:txStyles></p:sldMaster>')

    def layout(kind: str, name: str, shapes: str, dark: bool = False) -> str:
        back = '<p:bg><p:bgPr><a:solidFill><a:schemeClr val="accent1"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>' if dark else ""
        return (HEAD + f'<p:sldLayout {_NS} type="{kind}" preserve="1"><p:cSld name="{name}">{back}<p:spTree>{_GROUP}{shapes}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')

    def white(ident: int, name: str, ph: str, box: tuple, size: int, anchor: str, bold: bool) -> str:
        return _shape(ident, name, ph, box, _said("Text"), anchor).replace(
            "<a:lstStyle/>", f'<a:lstStyle><a:lvl1pPr marL="0" indent="0" algn="l"><a:buNone/><a:defRPr sz="{size}" b="{int(bold)}"><a:solidFill><a:schemeClr val="bg1"/></a:solidFill></a:defRPr></a:lvl1pPr></a:lstStyle>')

    notes = [i for i, m in enumerate(made, 1) if m[2].strip()]
    n_rel = len(made) + 2
    parts: dict[str, str | bytes] = {
        "[Content_Types].xml": _types([
            ("ppt/presentation.xml", base + "presentation.main+xml"), ("ppt/slideMasters/slideMaster1.xml", base + "slideMaster+xml"),
            *((f"ppt/slideLayouts/slideLayout{i}.xml", base + "slideLayout+xml") for i in (1, 2, 3)),
            *((f"ppt/slides/slide{i}.xml", base + "slide+xml") for i in range(1, len(made) + 1)),
            ("ppt/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml"), ("docProps/core.xml", CORE_TYPE),
            *([("ppt/notesMasters/notesMaster1.xml", base + "notesMaster+xml"), ("ppt/theme/theme2.xml", "application/vnd.openxmlformats-officedocument.theme+xml")] if notes else []),
            *((f"ppt/notesSlides/notesSlide{i}.xml", base + "notesSlide+xml") for i in notes)]),
        "_rels/.rels": _rels([("rId1", REL + "officeDocument", "ppt/presentation.xml"), ("rId2", CORE_REL, "docProps/core.xml")]),
        "docProps/core.xml": _core(title),
        "ppt/presentation.xml": (HEAD + f'<p:presentation {_NS} saveSubsetFonts="1"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
                                 + (f'<p:notesMasterIdLst><p:notesMasterId r:id="rId{n_rel}"/></p:notesMasterIdLst>' if notes else "")
                                 + "<p:sldIdLst>" + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, len(made) + 1))
                                 + f'</p:sldIdLst><p:sldSz cx="{_WIDE}" cy="{_HIGH}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>'),
        "ppt/_rels/presentation.xml.rels": _rels([("rId1", REL + "slideMaster", "slideMasters/slideMaster1.xml"),
                                                  *((f"rId{i + 1}", REL + "slide", f"slides/slide{i}.xml") for i in range(1, len(made) + 1)),
                                                  *([(f"rId{n_rel}", REL + "notesMaster", "notesMasters/notesMaster1.xml")] if notes else []),
                                                  (f"rId{n_rel + 1}", REL + "theme", "theme/theme1.xml")]),
        "ppt/theme/theme1.xml": _theme("Rouh"),
        "ppt/slideMasters/slideMaster1.xml": master,
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": _rels([*((f"rId{i}", REL + "slideLayout", f"../slideLayouts/slideLayout{i}.xml") for i in (1, 2, 3)),
                                                               ("rId4", REL + "theme", "../theme/theme1.xml")]),
        "ppt/slideLayouts/slideLayout1.xml": layout("title", "Title", white(2, "Title", '<p:ph type="ctrTitle"/>', (_LEFT, 150 * _EMU, _ROOM, 170 * _EMU), 4800, "b", True)
                                                    + white(3, "Subtitle", '<p:ph type="subTitle" idx="1"/>', (_LEFT, 332 * _EMU, _ROOM, 90 * _EMU), 2200, "t", False), True),
        "ppt/slideLayouts/slideLayout2.xml": layout("obj", "Title and content", _shape(2, "Title", '<p:ph type="title"/>', None, holder)
                                                    + _shape(3, "Content", '<p:ph idx="1"/>', None, _said("Text"))),
        "ppt/slideLayouts/slideLayout3.xml": layout("secHead", "Section", white(2, "Title", '<p:ph type="title"/>', (_LEFT, 180 * _EMU, _ROOM, 180 * _EMU), 4000, "ctr", True), True),
    }
    for i in (1, 2, 3):
        parts[f"ppt/slideLayouts/_rels/slideLayout{i}.xml.rels"] = _rels([("rId1", REL + "slideMaster", "../slideMasters/slideMaster1.xml")])
    for i, (body, which, said) in enumerate(made, 1):
        parts[f"ppt/slides/slide{i}.xml"] = (HEAD + f'<p:sld {_NS}><p:cSld><p:spTree>{_GROUP}{body}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')
        parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = _rels([("rId1", REL + "slideLayout", f"../slideLayouts/slideLayout{which}.xml"),
                                                              *([("rId2", REL + "notesSlide", f"../notesSlides/notesSlide{i}.xml")] if said.strip() else [])])
        if said.strip():
            parts[f"ppt/notesSlides/notesSlide{i}.xml"] = (
                HEAD + f'<p:notes {_NS}><p:cSld><p:spTree>{_GROUP}<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide"/><p:cNvSpPr><a:spLocks noGrp="1" noRot="1" noChangeAspect="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldImg"/></p:nvPr></p:nvSpPr><p:spPr/></p:sp>'
                + _shape(3, "Notes", '<p:ph type="body" idx="1"/>', None, "".join(_said(line) for line in said.split("\n") if line.strip()))
                + "</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>")
            parts[f"ppt/notesSlides/_rels/notesSlide{i}.xml.rels"] = _rels([("rId1", REL + "notesMaster", "../notesMasters/notesMaster1.xml"), ("rId2", REL + "slide", f"../slides/slide{i}.xml")])
    if notes:
        parts["ppt/theme/theme2.xml"] = _theme("Notes")
        parts["ppt/notesMasters/notesMaster1.xml"] = (
            HEAD + f'<p:notesMaster {_NS}><p:cSld><p:bg><p:bgPr><a:solidFill><a:schemeClr val="bg1"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>{_GROUP}'
            '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide"/><p:cNvSpPr><a:spLocks noGrp="1" noRot="1" noChangeAspect="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldImg" idx="2"/></p:nvPr></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="685800" y="1143000"/><a:ext cx="5486400" cy="3086100"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:sp>'
            + _shape(3, "Notes", '<p:ph type="body" sz="quarter" idx="1"/>', (685800, 4400550, 5486400, 3600450), _said("Notes"))
            + '</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            '<p:notesStyle><a:lvl1pPr><a:defRPr sz="1200"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill></a:defRPr></a:lvl1pPr></p:notesStyle></p:notesMaster>')
        parts["ppt/notesMasters/_rels/notesMaster1.xml.rels"] = _rels([("rId1", REL + "theme", "../theme/theme2.xml")])
    return _zip(parts), {"slides": len(made), "notes": len(notes), "crowded": crowded}


__all__ = ["Book", "Refused", "blocks", "excel", "runs", "slides", "typed", "word"]
