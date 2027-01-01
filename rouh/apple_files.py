"""Apple's Pages, Numbers and Keynote files, read into words (night 89, `rouh/more_files.py`).

Each is a zip. One saved since 2013 holds its document as `.iwa` parts: blocks squeezed with Snappy, and in
them records of one shape, a number for what each is and its fields. One from before holds it as XML. Words
come out as Pages and Keynote keep them, and a Numbers table as a table. Only the standard library, in the
extracting process (`rouh/extracting.py`), which has its own ceiling on memory and time.
"""
from __future__ import annotations

import datetime as dt
import gzip
import io
import re
import struct
import zipfile

#: The most bytes one part, and the whole document, may come to when unsqueezed.
MOST_PART = 64 * 1024 * 1024
MOST_ALL = 200 * 1024 * 1024

#: What some records are, by their number.
STORAGE = (2001, 2005)           # a run of text
TABLE = 6001                     # a table: its name, size, cells and strings
KEYNOTE_SLIDE = (5, 6)
PLACED = 6000                    # a table where it stands on a sheet or a slide


def _unsnap(raw: bytes) -> bytes:
    """One block squeezed with Snappy, whole."""
    size, at, shift = 0, 0, 0
    while at < len(raw):
        b = raw[at]
        at += 1
        size |= (b & 127) << shift
        shift += 7
        if not b & 128:
            break
    if size > MOST_PART:
        raise ValueError("too big")
    out = bytearray()
    while at < len(raw) and len(out) < size:
        tag = raw[at]
        at += 1
        kind = tag & 3
        if kind == 0:
            n = tag >> 2
            if n >= 60:
                more = n - 59
                n = int.from_bytes(raw[at:at + more], "little")
                at += more
            out += raw[at:at + n + 1]
            at += n + 1
            continue
        if kind == 1:
            n, back = (tag >> 2 & 7) + 4, (tag >> 5) << 8 | raw[at]
            at += 1
        elif kind == 2:
            n, back = (tag >> 2) + 1, int.from_bytes(raw[at:at + 2], "little")
            at += 2
        else:
            n, back = (tag >> 2) + 1, int.from_bytes(raw[at:at + 4], "little")
            at += 4
        start = len(out) - back
        if back <= 0 or start < 0:
            raise ValueError("a broken block")
        if back >= n:
            out += out[start:start + n]
        else:
            for i in range(n):
                out.append(out[start + i])
    return bytes(out)


def _blocks(raw: bytes) -> bytes:
    out, at, size = [], 0, 0
    while at + 4 <= len(raw) and raw[at] == 0:
        n = int.from_bytes(raw[at + 1:at + 4], "little")
        part = _unsnap(raw[at + 4:at + 4 + n])
        size += len(part)
        if size > MOST_PART:
            break
        out.append(part)
        at += 4 + n
    return b"".join(out)


def _number(raw: bytes, at: int) -> tuple[int, int]:
    value, shift = 0, 0
    while at < len(raw):
        b = raw[at]
        at += 1
        value |= (b & 127) << shift
        shift += 7
        if not b & 128:
            return value, at
    raise ValueError("cut short")


def _fields(raw: bytes) -> dict[int, list]:
    """A record's fields by number: each a whole number or bytes."""
    out: dict[int, list] = {}
    at = 0
    try:
        while at < len(raw):
            tag, at = _number(raw, at)
            kind = tag & 7
            if kind == 0:
                value, at = _number(raw, at)
            elif kind == 1:
                value, at = raw[at:at + 8], at + 8
            elif kind == 2:
                n, at = _number(raw, at)
                value, at = raw[at:at + n], at + n
            elif kind == 5:
                value, at = raw[at:at + 4], at + 4
            else:
                break
            out.setdefault(tag >> 3, []).append(value)
    except ValueError:
        pass
    return out


def _one(fields: dict, n: int, other=b""):
    got = fields.get(n)
    return got[0] if got else other


def _ref(raw) -> int:
    """The record another points at."""
    got = _one(_fields(raw), 1, 0) if isinstance(raw, bytes) else 0
    return got if isinstance(got, int) else 0


def _text(raw) -> str:
    return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else ""


class _Document:
    """Every record of the document: its kind and its bytes, by its number, in the order of the file's parts."""

    def __init__(self, zf: zipfile.ZipFile) -> None:
        self.kinds: dict[int, int] = {}
        self.bodies: dict[int, bytes] = {}
        self.part: dict[int, str] = {}
        self.parts: list[str] = []
        names = [n for n in zf.namelist() if n.endswith(".iwa")]
        size = 0
        for name in names:
            if zf.getinfo(name).file_size > MOST_PART:
                continue
            try:
                raw = _blocks(zf.read(name))
            except (ValueError, IndexError, zipfile.BadZipFile):
                continue
            size += len(raw)
            if size > MOST_ALL:
                break
            self.parts.append(name)
            at = 0
            try:
                while at < len(raw):
                    n, at = _number(raw, at)
                    info = _fields(raw[at:at + n])
                    at += n
                    ident = _one(info, 1, 0)
                    for message in info.get(2, []):
                        about = _fields(message)
                        kind, length = _one(about, 1, 0), _one(about, 3, 0)
                        if ident not in self.kinds:
                            self.kinds[ident], self.bodies[ident] = kind, raw[at:at + length]
                            self.part[ident] = name
                        at += length
            except ValueError:
                continue

    def of(self, *kinds: int) -> list[int]:
        return [i for i, k in self.kinds.items() if k in kinds]

    def fields(self, ident: int) -> dict[int, list]:
        return _fields(self.bodies.get(ident, b""))


#: The signs Apple keeps among the words: a picture's or a table's place, a page's or a column's end.
_SIGNS = str.maketrans({"￼": "", "\x04": "\n", "\x05": "\n", "\x0c": "\n", " ": "\n", " ": "\n",
                        "\x0e": "", "\x10": "", "\x11": "", "\x12": "", "\x13": ""})


def _say(out, words: str) -> bool:
    said = False
    for line in words.translate(_SIGNS).split("\n"):
        if line.strip():
            out.block(line)
            said = True
    return said


def _decimal(raw: bytes) -> float:
    exponent = ((raw[15] & 0x7F) << 7 | raw[14] >> 1) - 0x1820
    digits = raw[14] & 1
    for i in range(13, -1, -1):
        digits = digits * 256 + raw[i]
    value = digits * 10.0 ** exponent
    return -value if raw[15] & 0x80 else value


def _when(seconds: float) -> str:
    try:
        got = dt.datetime(2001, 1, 1) + dt.timedelta(seconds=seconds)
    except OverflowError:
        return ""
    return got.strftime("%Y-%m-%d" if not seconds % 86400 else "%Y-%m-%d %H:%M")


def _cell(raw: bytes, strings: dict[int, str]) -> str:
    """One cell of a Numbers table, in the shape kept since 2020 (5) and the one before it (3 and 4)."""
    from .old_files import number

    if len(raw) < 12:
        return ""
    value = None
    if raw[0] == 5:
        kind, flags, at = raw[1], struct.unpack_from("<I", raw, 8)[0], 12
        sizes = ((1, 16), (2, 8), (4, 8), (8, 4), (16, 4))
        got = {}
        for bit, size in sizes:
            if flags & bit:
                got[bit] = raw[at:at + size]
                at += size
        if 1 in got and len(got[1]) == 16:
            value = _decimal(got[1])
        elif 2 in got and len(got[2]) == 8:
            value = struct.unpack("<d", got[2])[0]
        when, string = got.get(4), got.get(8) or got.get(16)
        if 16 in got and 8 not in got:
            return strings.get(-struct.unpack("<I", got[16])[0], "")
    elif raw[0] in (3, 4):
        kind, flags = raw[1] if raw[0] == 4 else raw[2], struct.unpack_from("<I", raw, 4)[0]
        at = 12
        for bit in (0x2, 0x80, 0x400, 0x800, 0x4, 0x8, 0x100, 0x1000):
            at += 4 if flags & bit else 0
        string = None
        if flags & 0x200:
            return strings.get(-struct.unpack_from("<I", raw, at)[0], "") if len(raw) >= at + 4 else ""
        if flags & 0x10 and len(raw) >= at + 4:
            string = raw[at:at + 4]
            at += 4
        if flags & 0x20 and len(raw) >= at + 8:
            value = struct.unpack_from("<d", raw, at)[0]
            at += 8
        when = raw[at:at + 8] if flags & 0x40 and len(raw) >= at + 8 else None
    else:
        return ""
    if kind == 3 and string:
        return strings.get(struct.unpack("<I", string)[0], "")
    if kind == 5 and when:
        return _when(struct.unpack("<d", when)[0])
    if kind == 6:
        return "TRUE" if value else "FALSE"
    if kind == 7 and value is not None:
        return f"{number(round(value / 3600, 2))} h" if abs(value) >= 3600 else f"{number(round(value / 60, 2))} min"
    if kind == 8:
        return "#ERROR"
    return number(float(f"{value:.15g}")) if value is not None and kind in (2, 10) else ""


def _table(doc: _Document, ident: int, out) -> None:
    table = doc.fields(ident)
    store = _fields(_one(table, 4))
    name = _text(_one(table, 8))
    wide = min(256, _one(table, 7, 0) or 0)
    strings: dict[int, str] = {}
    lists = [(_ref(_one(store, 4)), 1), (_ref(_one(store, 17)), -1)]
    for at, sign in lists:
        entries = list(doc.fields(at).get(3, []))
        for more in doc.fields(at).get(4, []):
            entries += doc.fields(_ref(more)).get(3, [])
        for raw in entries:
            one = _fields(raw)
            key = _one(one, 1, 0)
            if sign > 0:
                strings[key] = _text(_one(one, 3))
            else:
                # Words with a look of their own: the cell points at them, and they at a run of text.
                held = doc.fields(_ref(_one(one, 9)))
                strings[-key] = " ".join(_text(t) for t in doc.fields(_ref(_one(held, 1))).get(3, []))
    rows: dict[int, list[str]] = {}
    tiles = _fields(_one(store, 3))
    high = _one(tiles, 2, 256) or 256
    for raw in tiles.get(1, []):
        tile = _fields(raw)
        start = (_one(tile, 1, 0) or 0) * high
        for body in doc.fields(_ref(_one(tile, 2))).get(5, []):
            row = _fields(body)
            cells, places, step = _one(row, 6), _one(row, 7), 4 if _one(row, 8, 0) else 1
            if not cells or not places:
                cells, places, step = _one(row, 3), _one(row, 4), 1
            where = struct.unpack(f"<{len(places) // 2}H", places[:len(places) // 2 * 2])[:wide or None]
            out_row = []
            for at in where:
                try:
                    out_row.append("" if at == 0xFFFF else _cell(cells[at * step:], strings))
                except (struct.error, IndexError):
                    out_row.append("")
            rows[start + (_one(row, 1, 0) or 0)] = out_row
    if not any(any(r) for r in rows.values()):
        return
    out.block(name or "Table", "## ")
    for n in sorted(rows):
        out.row(rows[n])
    out.end_table()


def _modern(zf: zipfile.ZipFile, path: str, out) -> None:
    doc = _Document(zf)
    tables = doc.of(TABLE)
    inside = set()
    for ident in tables:
        store = _fields(_one(doc.fields(ident), 4))
        for raw in doc.fields(_ref(_one(store, 17))).get(3, []):
            inside.add(_ref(_one(doc.fields(_ref(_one(_fields(raw), 9))), 1)))
    texts = [i for i in doc.of(*STORAGE) if i not in inside]

    def words(ident: int) -> str:
        return "".join(_text(t) for t in doc.fields(ident).get(3, []))

    if path.lower().endswith(".key"):
        # Each slide is a part of its own. Masters, which the slides are made from, are left out.
        order = _slide_order(doc)
        slides = [n for n in order if n] or sorted(
            {doc.part[i] for i in texts if re.search(r"(^|/)Slide(-\d+)*\.iwa$", doc.part[i])})
        for name in slides:
            out.rule()
            for i in texts:
                if doc.part[i] == name and words(i).strip():
                    _say(out, words(i))
            for i in _tables_on(doc, [n for n in doc.of(*KEYNOTE_SLIDE) if doc.part[n] == name]):
                _table(doc, i, out)
        if slides:
            return
    # The body first, then boxes and notes.
    texts.sort(key=lambda i: 0 if _one(doc.fields(i), 1, 0) == 0 else 1)
    for i in texts:
        if "Stylesheet" in doc.part[i] or "Template" in doc.part[i] or "MasterSlide" in doc.part[i]:
            continue
        _say(out, words(i))
    if path.lower().endswith(".numbers"):
        # Sheet by sheet, each under its name.
        for raw in [r for i in doc.of(1) for r in doc.fields(i).get(1, [])]:
            sheet = _ref(raw)
            held = _tables_on(doc, [sheet])
            if held and doc.kinds.get(sheet) == 2:
                out.block("Sheet: " + _text(_one(doc.fields(sheet), 1)), "# ")
                for i in held:
                    _table(doc, i, out)
                    tables.remove(i) if i in tables else None
    for i in tables:
        _table(doc, i, out)


def _tables_on(doc: _Document, holders: list[int]) -> list[int]:
    """The tables a slide or a sheet holds, in its own order: it points at each one's place, which points at it."""
    out: list[int] = []
    for holder in holders:
        for values in doc.fields(holder).values():
            for raw in values:
                place = _ref(raw)
                if doc.kinds.get(place) == PLACED:
                    table = _ref(_one(doc.fields(place), 2))
                    if doc.kinds.get(table) == TABLE and table not in out:
                        out.append(table)
    return out


def _slide_order(doc: _Document) -> list[str]:
    """The part each slide is in, in the order the deck shows them: the show's own list of them."""
    out = []
    for show in doc.of(2):
        tree = _fields(_one(doc.fields(show), 3))
        for raw in tree.get(2, []) + [r for one in tree.get(1, []) for r in _fields(one).get(1, [])]:
            slide = _ref(_one(doc.fields(_ref(raw)), 2))
            name = doc.part.get(slide, "")
            if name and name not in out and doc.kinds.get(slide) in KEYNOTE_SLIDE:
                out.append(name)
    return out


def _tidy_number(text: str | None) -> str:
    """-97.400000000000006, as it was typed: -97.4."""
    from .old_files import number

    try:
        return number(float(f"{float(text or ''):.12g}"))
    except (ValueError, OverflowError):
        return text or ""


def _older(raw: bytes, out) -> None:
    """A document from 2009 or before: one XML part, with its paragraphs and its tables' cells."""
    from xml.etree import ElementTree

    row: list[str] = []
    wide, menu = 0, 0
    for event, elem in ElementTree.iterparse(io.BytesIO(raw), events=("start", "end")):
        name = elem.tag.rsplit("}", 1)[-1] if isinstance(elem.tag, str) else ""
        if event == "start":
            menu += name == "pm"
            if name == "grid":
                row = []
                wide = int(next((v for k, v in elem.attrib.items() if k.rsplit("}", 1)[-1] == "numcols"), 0) or 0)
            continue
        value = {k.rsplit("}", 1)[-1]: v for k, v in elem.attrib.items()}
        if name in ("stylesheet", "stylesheet-ref", "master-slides", "theme", "section-prototypes", "metadata",
                    "version-history"):
            elem.clear()
        elif name == "pm":
            # A cell with a list to choose from: the one chosen, by the name its choice goes by.
            menu -= 1
            chosen = next((v for c in elem for k, v in c.attrib.items() if k.endswith("IDREF")), None)
            got = next((c for c in elem.iter() if any(k.endswith("}ID") and v == chosen for k, v in c.attrib.items())), None)
            row.append(next((v for c in (got if got is not None else ()) for k, v in c.attrib.items()
                             if k.rsplit("}", 1)[-1] == "s"), ""))
        elif menu:
            pass
        elif wide and name in ("t", "n", "g", "f", "d", "b", "du", "s", "o"):
            if name == "t":
                text = next((v.get("s") or "" for v in ({k.rsplit("}", 1)[-1]: w for k, w in c.attrib.items()} for c in elem)
                             if v.get("s")), "") or " ".join("".join(elem.itertext()).split())
                row.append(text)
            elif name == "n":
                row.append(_tidy_number(value.get("v")))
            elif name == "d":
                when = value.get("cell-date") or ""
                row.append(_when(float(when)) if re.fullmatch(r"-?[\d.]+", when) else when[:10])
            elif name == "b":
                row.append("TRUE" if value.get("v") == "true" else "FALSE")
            elif name == "f":
                inner = [w for c in elem.iter() for k, w in c.attrib.items()
                         if k.rsplit("}", 1)[-1] in ("v", "s") and c is not elem]
                row.append(_tidy_number(inner[-1]) if inner else "")
            else:
                n = value.get("ct") or "1"      # so many empty cells in a row
                row.extend([""] * (min(int(n), 256) if n.isdigit() else 1))
            while len(row) >= wide:
                out.row(row[:wide])
                row = row[wide:]
        elif name == "grid":
            if row:
                out.row(row)
            row, wide = [], 0
            out.end_table()
        elif name == "p" and not wide:
            out.block(" ".join("".join(elem.itertext()).split()))
            elem.clear()
        elif name == "slide":
            out.rule()


def read(path: str, out) -> None:
    """A Pages, Numbers or Keynote file, whichever year it was saved in."""
    from .old_files import Locked

    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        if locked(zf):
            raise Locked
        if "Index.zip" in names or any(n.endswith("/Index.zip") for n in names):
            inner = next(n for n in names if n.endswith("Index.zip"))
            if zf.getinfo(inner).file_size <= MOST_ALL:
                with zipfile.ZipFile(io.BytesIO(zf.read(inner))) as index:
                    _modern(index, path, out)
            return
        if any(n.endswith(".iwa") for n in names):
            _modern(zf, path, out)
            return
        for name in ("index.xml", "index.apxl", "index.xml.gz", "index.apxl.gz"):
            if name in names and zf.getinfo(name).file_size <= MOST_ALL:
                raw = zf.read(name)
                if name.endswith(".gz"):
                    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as fh:
                        raw = fh.read(MOST_ALL)
                _older(raw, out)
                return


def locked(zf: zipfile.ZipFile) -> bool:
    """Whether the file says, by what is in it, that it is locked with a password: a part for the password
    since 2013, and before that a way of packing its document that is no zip's."""
    return any(one.filename.rsplit("/", 1)[-1] == ".iwpv2" or one.filename.startswith("index.") and one.compress_type > 99
               for one in zf.infolist())


__all__ = ["locked", "read"]
