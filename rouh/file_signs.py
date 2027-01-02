"""Five more things a file says on its chip, and Rouh is told (night 90 of the ledger, 2 January 2027).

They are read, kept and said by `rouh/file_facts.py`, in its process of its own:

- `big_pdf`: a PDF of more pages than one question can hold. Its first pages go as they are, and Rouh reads the words
  of the rest when they are asked about. Until now the whole chat was refused with it.
- `photo_unclear`: a photo so dark or so blurred that small print in it cannot be read.
- `sheet_text`: numbers in an Excel file that are kept as text, which Excel leaves out of its sums.
- `word_blanks`: what is still to be filled in in a Word document, such as [Client name] or a line to write on.
- `form_seen`: a PDF form, how much of it is empty, and whether it is signed.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import zipfile

log = logging.getLogger("rouh.file_signs")

SWITCHES = ("big_pdf", "photo_unclear", "sheet_text", "word_blanks", "form_seen")

#: From how many pages a PDF is long, and how many of its first pages go as pages. Claude takes at most 600 pages in
#: one question and each costs up to about 4,500 tokens, so 200 dense ones already fill nearly all it can hold.
MOST_PAGES, FIRST_PAGES = 200, 100
FIRST = ".first.pdf"
MOST = 40
WORD = (".docx", ".docm", ".dotx")
EXCEL = (".xlsx", ".xlsm")
PHOTOS = (".jpg", ".jpeg", ".heic", ".heif")


# --- looked for, in the process of its own -----------------------------------------------------------


def pdf(path: str) -> dict:
    from pypdf import PdfReader

    from . import pdf_forms

    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        return {}
    out: dict = {}
    pages = len(reader.pages)
    if pages > MOST_PAGES:
        out["pages"] = pages
    if "/AcroForm" in (reader.trailer["/Root"] or {}):
        fields = [f for f in pdf_forms._fields(reader) if f["kind"] != "tick"]
        signed = any(f.get("/FT") == "/Sig" and f.get("/V") is not None for f in (reader.get_fields() or {}).values())
        if fields or signed:
            out["form"] = {"all": len(fields), "empty": sum(not f["value"] for f in fields), "signed": signed}
    return out


def photo(path: str) -> dict:
    """{"dark": True} or {"blurred": True} for a photo whose small print nobody could read, else {}."""
    from PIL import Image, ImageFilter, ImageStat

    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    with Image.open(path) as img:
        if img.width * img.height < 400_000:
            return {}
        img.draft("L", (1600, 1600))
        grey = img.convert("L")
    grey.thumbnail((1200, 1200))
    counts, seen, bright = grey.histogram(), 0, 255
    for level in range(255, -1, -1):
        seen += counts[level]
        if seen > grey.width * grey.height * 0.02:
            bright = level
            break
    if bright < 55:
        return {"dark": True}
    # How sharp its sharpest parts are, against how much light and dark is in them: a wall is smooth and not blurred.
    edges = grey.filter(ImageFilter.Kernel((3, 3), (0, -1, 0, -1, 4, -1, 0, -1, 0), scale=1, offset=128))
    wide, high = grey.width // 10, grey.height // 10
    parts = []
    for x in range(10):
        for y in range(10):
            box = (x * wide + 2, y * high + 2, (x + 1) * wide - 2, (y + 1) * high - 2)
            light = ImageStat.Stat(grey.crop(box)).stddev[0]
            if light > 12:
                parts.append(ImageStat.Stat(edges.crop(box)).stddev[0] / light)
    if len(parts) < 8:
        return {}
    parts.sort(reverse=True)
    return {"blurred": True} if parts[len(parts) // 10] < 0.2 else {}


_NUMBER = re.compile(r"'?\s*[-+]?\s*[€$£]?\s*(?:\d{1,3}(?:[ ,. ]\d{3})+|\d{1,9})(?:[.,]\d{1,4})?\s*(?:%|[€$£]|лв\.?|EUR|USD|BGN|GBP)?\s*")


def _numeric(text: str) -> bool:
    """A number somebody would add up: not 0034, a long account number or a date."""
    plain = text.strip().lstrip("'")
    return bool(_NUMBER.fullmatch(text)) and not re.match(r"0\d", plain) and sum(c.isdigit() for c in plain) < 11


def sheet(path: str) -> dict:
    """{"texts": [[sheet, cell, words]], "texts_all": n, "dated": n}: numbers kept as text, and how many cells show
    a date or a percentage."""
    from .extracting import _shared_strings, _sheets, _stream, sheet_looks

    out, found, dated = {}, [], 0
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        shared = _shared_strings(zf) if "xl/sharedStrings.xml" in names else []
        kinds, _since = sheet_looks(zf, names)
        for title, part in _sheets(zf, names):
            if part not in names:
                continue
            numbers: dict[str, int] = {}
            texts: dict[str, list] = {}
            first, value, inline = "", "", []
            for event, name, elem in _stream(zf, part):
                if event != "end":
                    continue
                if name == "v":
                    value = elem.text or ""
                elif name == "t":
                    inline.append(elem.text or "")
                elif name == "c":
                    ref, kind = elem.get("r") or "", elem.get("t") or "n"
                    letters, row = re.match(r"([A-Z]*)(\d*)", ref).groups()
                    first = first or row
                    if kind == "n" and value:
                        style = elem.get("s") or "0"
                        if style.isdigit() and int(style) < len(kinds) and kinds[int(style)]:
                            dated += 1
                        numbers[letters] = numbers.get(letters, 0) + 1
                    elif kind in ("s", "inlineStr", "str") and row != first:
                        try:
                            text = shared[int(value)] if kind == "s" else "".join(inline) or value
                        except (ValueError, IndexError):
                            text = ""
                        if _numeric(text):
                            texts.setdefault(letters, []).append([title[:60], ref, text.strip()[:20]])
                    value, inline = "", []
                    elem.clear()
                elif name == "row":
                    elem.clear()
            for letters, cells in texts.items():
                # Among numbers only: a column of house numbers written as text is nobody's sum.
                if numbers.get(letters, 0) >= max(2, len(cells) // 4):
                    found += cells
    if found:
        out.update(texts=found[:MOST], texts_all=len(found))
    if dated:
        out["dated"] = dated
    return out


_BLANK = re.compile(
    r"(?P<line>_{4,}|(?:\.{6,}|…{3,})(?!\s*\d))"
    r"|(?P<named>\[(?=[^\]\n]{2,60}\])(?:\s*(?:insert|enter|your|name|date|client|company|address|amount|title|signature|number|city|"
    r"име|дата|адрес|сума|фирма|номер|град|попълн)[^\]\n]*|[A-ZА-Я][A-ZА-Я0-9 _./-]{1,58})\](?!\()|\{\{\s*[\w .-]{1,60}\s*\}\}|<<\s*[\w .-]{1,60}\s*>>|«[A-Z][\w]{1,40}»)"
    r"|(?P<sign>\b(?:TBD|TBC|TODO)\b|\b[X]{2}[./-][X]{2}[./-][X]{2,4}\b|\bX{3,}\b|\bLorem ipsum\b)", re.I)
_UPPER = re.compile(r"\[[^a-zа-я]*\]|\[\s*(?i:insert|enter|your|name|date|client|company|address|amount|title|signature|number|city|"
                    r"име|дата|адрес|сума|фирма|номер|град|попълн)\b.*\]|\{\{.*|<<.*|«.*", re.S)


def blanks(path: str) -> dict:
    """{"blanks": [[what it says, the words before it]], "blanks_all": n} of a Word document."""
    from .extracting import markdown_of

    found = []
    for line in markdown_of(path).split("\n"):
        line = line.replace("\\|", "|")
        for m in _BLANK.finditer(line):
            if m["named"] and not _UPPER.fullmatch(m["named"]) or m["sign"] and re.fullmatch(r"[x]+|todo", m["sign"]):
                continue
            before = " ".join(line[:m.start()].strip("|-# ").split())[-60:]
            said = "" if m["line"] else " ".join(m[0].split())[:60]
            found.append([said, before])
    return {"blanks": found[:MOST], "blanks_all": len(found)} if found else {}


def read(path: str, ending: str) -> dict:
    """What there is to say of one file, each under its own name. What cannot be read is left out."""
    out: dict = {}
    for endings, key, look in (((".pdf",), "pdf", pdf), (PHOTOS, "seen", photo), (EXCEL, "cells", sheet), (WORD, "gaps", blanks)):
        if ending in endings:
            try:
                got = look(path)
            except Exception:  # noqa: BLE001 - somebody else's file
                got = {}
            if got:
                out[key] = got
    return out


def looked_at(ending: str, on) -> bool:
    return (ending == ".pdf" and (on("big_pdf") or on("form_seen")) or ending in PHOTOS and on("photo_unclear")
            or ending in EXCEL and (on("sheet_text") or on("sheet_dates")) or ending in WORD and on("word_blanks"))


# --- the first pages of a long PDF -----------------------------------------------------------------


def _cut(path: str, into: str) -> None:
    import pypdf

    logging.disable(logging.CRITICAL)
    reader = pypdf.PdfReader(path)
    if reader.is_encrypted:
        reader.decrypt("")
    writer = pypdf.PdfWriter()
    for page in reader.pages[:FIRST_PAGES]:
        writer.add_page(page)
    with open(into, "wb") as fh:
        writer.write(fh)


def keep_first(record: dict, facts: dict, side: str) -> None:
    """The first pages of a long PDF, kept beside it as a PDF of their own. Nothing when it is not long."""
    if not side or not (facts.get("pdf") or {}).get("pages") or os.path.isfile(os.path.join(side, FIRST)):
        return
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", "TMPDIR") if key in os.environ}
    into = os.path.join(side, FIRST)
    try:
        done = subprocess.run([sys.executable, "-m", "rouh.file_signs", str(record.get("path") or ""), into + ".new"], env=env,
                              cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), capture_output=True, timeout=60, check=False)
        if done.returncode == 0 and os.path.getsize(into + ".new"):
            os.replace(into + ".new", into)
    except (subprocess.TimeoutExpired, OSError):
        log.warning("the first pages of %s could not be kept", record.get("name"))


def first_pages(facts: dict, side: str) -> bytes | None:
    """The PDF to send in place of a long one: its first pages, or b"" when they could not be cut. None for one sent
    whole."""
    if not (facts.get("pdf") or {}).get("pages"):
        return None
    try:
        with open(os.path.join(side, FIRST), "rb") as fh:
            return fh.read()
    except OSError:
        return b""


# --- said ------------------------------------------------------------------------------------------


def _many(n: int, one: str, more: str = "") -> str:
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def lines(facts: dict, on) -> list[dict]:
    """What the chip says of them: {switch, line, bad}."""
    out = []
    of_pdf, seen, cells, gaps = (facts.get(k) or {} for k in ("pdf", "seen", "cells", "gaps"))
    if of_pdf.get("pages") and on("big_pdf"):
        out.append({"switch": "big_pdf", "bad": False,
                    "line": f"{of_pdf['pages']:,} pages: the first {FIRST_PAGES} go with your message, and Rouh looks up the rest when you ask."})
    form = of_pdf.get("form")
    if form and on("form_seen"):
        line = "Signed already." if form["signed"] else ""
        if form["all"] and not form["signed"]:
            line = (f"A form, and all of its {_many(form['all'], 'box', 'boxes')} are filled in." if not form["empty"] else
                    f"A form: {form['empty']:,} of its {_many(form['all'], 'box', 'boxes')} {'is' if form['empty'] == 1 else 'are'} empty."
                    + (" Rouh can fill it in." if on("form_fill") else ""))
        if line:
            out.append({"switch": "form_seen", "bad": False, "line": line})
    if seen and on("photo_unclear"):
        out.append({"switch": "photo_unclear", "bad": True,
                    "line": "Too dark to read small print in it. Take it again with more light." if seen.get("dark") else
                    "Looks blurred: small print may be misread. Take it again, holding still."})
    if cells.get("texts_all") and on("sheet_text"):
        n, where = cells["texts_all"], ", ".join(c[1] for c in cells["texts"][:3])
        out.append({"switch": "sheet_text", "bad": False,
                    "line": (f"1 number is kept as text, so Excel leaves it out of its sums: {where}." if n == 1 else
                             f"{n:,} numbers are kept as text, so Excel leaves them out of its sums: {where}{' and more' if n > 3 else ''}.")})
    if gaps.get("blanks_all") and on("word_blanks"):
        named = list(dict.fromkeys(b[0] for b in gaps["blanks"] if b[0]))[:2]
        out.append({"switch": "word_blanks", "bad": False,
                    "line": ("1 place is" if gaps["blanks_all"] == 1 else f"{gaps['blanks_all']:,} places are") + " still to be filled in"
                    + ((", such as " if gaps["blanks_all"] > len(named) else ": ") + " and ".join(named) if named else "") + "."})
    return out


def told(name: str, ident: str, facts: dict, on) -> list[str]:
    """What the model is told of them, a passage each."""
    out = []
    of_pdf, seen, cells, gaps = (facts.get(k) or {} for k in ("pdf", "seen", "cells", "gaps"))
    if of_pdf.get("pages") and on("big_pdf"):
        out.append(f"{name} has {of_pdf['pages']:,} pages. Only its first {FIRST_PAGES} are above, as pages. The words of every page are "
                   f"read with read_attached_file (file \"{ident}\", and find for words, or page for a page): use it before you answer about "
                   "anything that may be further on, and never say the rest is missing. Pictures on those pages are not seen that way.")
    form = of_pdf.get("form")
    if form and on("form_seen"):
        out.append(f"{name} is a PDF form with {_many(form['all'], 'box', 'boxes')}, {form['empty']:,} of them empty."
                   + (" It is signed, and a change would break the signature: say so before you offer one." if form["signed"] else
                      " fill_pdf_form lists its boxes and fills them in." if on("form_fill") else ""))
    if seen and on("photo_unclear"):
        out.append(f"The photo {name} is {'very dark' if seen.get('dark') else 'blurred'}. Say which words and numbers in it you cannot read "
                   "for certain, and never guess one: a number you are not sure of is said as not readable.")
    if cells.get("texts_all") and on("sheet_text"):
        out.append(f"In {name}, {_many(cells['texts_all'], 'number')} {'is' if cells['texts_all'] == 1 else 'are'} kept as text, so a sum in "
                   "Excel leaves them out: " + "; ".join(f"{t}!{r} \"{v}\"" for t, r, v in cells["texts"]) + ". A total in the file may be too low "
                   "for it: say so when a total is asked about.")
    if gaps.get("blanks_all") and on("word_blanks"):
        out.append(f"{name} has {_many(gaps['blanks_all'], 'place')} still to be filled in: "
                   + "; ".join((f"{said} " if said else "an empty line ") + (f"after \"{before}\"" if before else "") for said, before in gaps["blanks"]) + ".")
    return out


def count(switch: str, detail: str, who) -> None:
    from . import evolution

    if switch == "big_pdf":
        evolution.used("big_pdf", "said", who=who, detail=detail)
    elif switch == "form_seen":
        evolution.used("form_seen", "said", who=who, detail=detail)
    elif switch == "photo_unclear":
        evolution.used("photo_unclear", "said", who=who, detail=detail)
    elif switch == "sheet_text":
        evolution.used("sheet_text", "said", who=who, detail=detail)
    elif switch == "word_blanks":
        evolution.used("word_blanks", "said", who=who, detail=detail)


__all__ = ["FIRST_PAGES", "MOST_PAGES", "SWITCHES", "count", "first_pages", "keep_first", "lines", "looked_at", "read", "told"]

if __name__ == "__main__":
    from rouh.extracting import _hold_back

    _hold_back()
    _cut(sys.argv[1], sys.argv[2])
