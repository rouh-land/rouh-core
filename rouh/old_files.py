"""The older Office files, read into words: Word (.doc), PowerPoint (.ppt), Excel (.xls) and an email saved
out of Outlook (.msg) (night 89, `rouh/more_files.py`).

All four are one kind of container, a small file system in one file ("compound file"), which `Ole` opens; the
four readers after it read what is inside. Nothing but the standard library, nothing is run, and a file that
is cut short or strange gives the words found so far. They run in the extracting process
(`rouh/extracting.py`), which has its own ceiling on memory and time, never in Rouh itself.
"""
from __future__ import annotations

import datetime as dt
import re
import struct

MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

#: The code page of a language, for a file from before every letter had one number.
_BY_LANGUAGE = {0x19: "cp1251", 0x02: "cp1251", 0x22: "cp1251", 0x23: "cp1251", 0x2F: "cp1251", 0x08: "cp1253",
                0x1F: "cp1254", 0x0D: "cp1255", 0x01: "cp1256", 0x15: "cp1250", 0x05: "cp1250", 0x0E: "cp1250",
                0x18: "cp1250", 0x1A: "cp1250", 0x1B: "cp1250", 0x24: "cp1250", 0x25: "cp1257", 0x26: "cp1257",
                0x27: "cp1257", 0x11: "cp932", 0x12: "cp949"}


class Locked(Exception):
    """The file is locked with a password."""


def _codec(page: int) -> str:
    if page in (1200, 0):
        return "utf-16-le" if page == 1200 else "cp1252"
    if page == 65001:
        return "utf-8"
    name = f"cp{page}"
    try:
        "".encode(name)
    except LookupError:
        return "cp1252"
    return name


class Ole:
    """A compound file: the streams in it by their path, such as `Workbook` or `__attach#0/__substg1.0_37010102`."""

    FREE = 0xFFFFFFFA

    def __init__(self, data: bytes) -> None:
        if data[:8] != MAGIC or len(data) < 512:
            raise ValueError("not a compound file")
        self.data = data
        self.sector = 1 << min(16, struct.unpack_from("<H", data, 30)[0])
        self.mini = 1 << min(16, struct.unpack_from("<H", data, 32)[0])
        n_fat, first_dir = struct.unpack_from("<I", data, 44)[0], struct.unpack_from("<I", data, 48)[0]
        self.cutoff, first_mini = struct.unpack_from("<II", data, 56)
        first_difat, n_difat = struct.unpack_from("<II", data, 68)
        most = len(data) // self.sector + 2
        fats = [s for s in struct.unpack_from("<109I", data, 76) if s < self.FREE]
        at, seen = first_difat, 0
        while at < self.FREE and seen <= min(n_difat, most):
            part = self._sector(at)
            if len(part) < self.sector:
                break
            nums = struct.unpack(f"<{self.sector // 4}I", part)
            fats.extend(s for s in nums[:-1] if s < self.FREE)
            at, seen = nums[-1], seen + 1
        self.fat: list[int] = []
        for s in fats[:min(n_fat or most, most)]:
            part = self._sector(s)
            self.fat.extend(struct.unpack(f"<{len(part) // 4}I", part[:len(part) // 4 * 4]))
        self.minifat: list[int] = []
        part = self._chain(first_mini)
        self.minifat = list(struct.unpack(f"<{len(part) // 4}I", part[:len(part) // 4 * 4]))
        self.entries = self._directory(self._chain(first_dir))
        root = self.entries[0] if self.entries else None
        self.ministream = self._chain(root["start"]) if root else b""
        self.streams: dict[str, dict] = {}
        if root:
            self._walk(root["child"], "", 0, set())

    def _sector(self, n: int) -> bytes:
        at = (n + 1) * self.sector
        return self.data[at:at + self.sector]

    def _chain(self, start: int, size: int | None = None) -> bytes:
        out, at, seen = [], start, 0
        most = len(self.data) // self.sector + 2
        while at < self.FREE and seen < most:
            out.append(self._sector(at))
            at = self.fat[at] if at < len(self.fat) else self.FREE
            seen += 1
        body = b"".join(out)
        return body if size is None else body[:size]

    def _small(self, start: int, size: int) -> bytes:
        out, at, seen = [], start, 0
        while at < self.FREE and seen <= len(self.minifat):
            out.append(self.ministream[at * self.mini:(at + 1) * self.mini])
            at = self.minifat[at] if at < len(self.minifat) else self.FREE
            seen += 1
        return b"".join(out)[:size]

    def _directory(self, raw: bytes) -> list[dict]:
        out = []
        for at in range(0, len(raw) - 127, 128):
            size = struct.unpack_from("<H", raw, at + 64)[0]
            left, right, child = struct.unpack_from("<III", raw, at + 68)
            start, length = struct.unpack_from("<II", raw, at + 116)
            out.append({"name": raw[at:at + max(0, min(size, 64) - 2)].decode("utf-16-le", "replace"),
                        "kind": raw[at + 66], "left": left, "right": right, "child": child, "start": start,
                        "size": length})
        return out

    def _walk(self, n: int, path: str, depth: int, seen: set) -> None:
        todo = [n]
        while todo:
            n = todo.pop()
            if n >= len(self.entries) or n in seen:
                continue
            seen.add(n)
            one = self.entries[n]
            todo += [one["left"], one["right"]]
            if one["kind"] == 2:
                self.streams[path + one["name"]] = one
            elif one["kind"] == 1 and depth < 12:
                self._walk(one["child"], path + one["name"] + "/", depth + 1, seen)

    def has(self, path: str) -> bool:
        return path in self.streams

    def read(self, path: str) -> bytes:
        one = self.streams.get(path)
        if one is None:
            return b""
        if one["size"] < self.cutoff:
            return self._small(one["start"], one["size"])
        return self._chain(one["start"], one["size"])


def _open(path: str) -> Ole:
    with open(path, "rb") as fh:
        return Ole(fh.read())


# --- Word --------------------------------------------------------------------------------------

#: The signs Word keeps among the words: what each is as text.
_SIGNS = str.maketrans({"\x0b": "\n", "\x0c": "\n", "\x0e": "\n", "\x1e": "-", "\x1f": "", "\xa0": " ", "\x01": "",
                        "\x02": "", "\x03": "", "\x04": "", "\x05": "", "\x08": "", "\x00": ""})


def _pieces(table: bytes) -> list[tuple[int, int, int, bool]]:
    """(first letter, last letter, where in the file, one byte a letter) for each piece of the text."""
    at = 0
    while at < len(table):
        kind = table[at]
        if kind == 1:
            at += 3 + struct.unpack_from("<H", table, at + 1)[0]
        elif kind == 2:
            size = struct.unpack_from("<I", table, at + 1)[0]
            body = table[at + 5:at + 5 + size]
            n = (len(body) - 4) // 12
            cps = struct.unpack_from(f"<{n + 1}I", body, 0)
            out = []
            for i in range(n):
                fc = struct.unpack_from("<I", body, (n + 1) * 4 + i * 8 + 2)[0]
                small = bool(fc & 0x40000000)
                fc &= 0x3FFFFFFF
                out.append((cps[i], cps[i + 1], fc // 2 if small else fc, small))
            return out
        else:
            break
    return []


def _paragraphs(doc: bytes, table: bytes, fib: bytes) -> list[tuple[int, int, int, bool]]:
    """(from, to, style, ends a row) by place in the file, out of the pages Word keeps its paragraphs' looks in."""
    out = []
    at, size = struct.unpack_from("<II", fib, 0x102)
    bins = table[at:at + size]
    n = (len(bins) - 4) // 8
    if n <= 0 or n > 200000:
        return out
    for page in struct.unpack_from(f"<{n}I", bins, (n + 1) * 4):
        raw = doc[(page & 0x3FFFFF) * 512:(page & 0x3FFFFF) * 512 + 512]
        if len(raw) < 512:
            continue
        runs = raw[511]
        if (runs + 1) * 4 + runs * 13 > 511:
            continue
        fcs = struct.unpack_from(f"<{runs + 1}I", raw, 0)
        for i in range(runs):
            word = raw[(runs + 1) * 4 + i * 13] * 2
            style, row = 0, False
            if word and word < 510:
                cb = raw[word]
                body = raw[word + 1:word + 2 * cb] if cb else raw[word + 2:word + 2 + 2 * raw[word + 1]]
                if len(body) >= 2:
                    style = struct.unpack_from("<H", body, 0)[0]
                    row = b"\x17\x24\x01" in body[2:]
            out.append((fcs[i], fcs[i + 1], style, row))
    out.sort()
    return out


def _without_codes(text: str) -> str:
    """A field's result without the code that makes it: a link is its words, a page number its number."""
    out, hidden = [], []
    for c in text:
        if c == "\x13":
            hidden.append(True)
        elif c == "\x14":
            if hidden:
                hidden[-1] = False
        elif c == "\x15":
            if hidden:
                hidden.pop()
        elif not any(hidden):
            out.append(c)
    return "".join(out)


def read_doc(path: str, out) -> None:
    """A Word file from before 2007: its headings, paragraphs, tables and notes, in their order."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if raw[:8] != MAGIC:
        _not_really(path, raw, out)
        return
    ole = Ole(raw)
    doc = ole.read("WordDocument")
    if len(doc) < 0x60:
        return
    nfib, flags = struct.unpack_from("<H", doc, 2)[0], struct.unpack_from("<H", doc, 0x0A)[0]
    if flags & 0x0100:
        raise Locked
    codec = _BY_LANGUAGE.get(struct.unpack_from("<H", doc, 6)[0] & 0x3FF, "cp1252")
    looks: list[tuple[int, int, int, bool]] = []
    if nfib < 0x00C0:                       # Word 6 and 95: one run of letters, in the file's own order
        start, end = struct.unpack_from("<II", doc, 0x18)
        pieces = [(0, end - start, start, True)]
        main = min(end - start, struct.unpack_from("<I", doc, 0x34)[0] or end - start)
        notes = 0
    else:
        table = ole.read("1Table" if flags & 0x0200 else "0Table") or ole.read("0Table") or ole.read("1Table")
        at, size = struct.unpack_from("<II", doc, 0x01A2)
        pieces = _pieces(table[at:at + size])
        main, notes = struct.unpack_from("<II", doc, 0x4C)
        looks = _paragraphs(doc, table, doc)
    letters: list[str] = []
    places: list[tuple[int, int, int, bool]] = []
    total = 0
    for first, last, fc, small in pieces:
        n = max(0, last - first)
        body = doc[fc:fc + n * (1 if small else 2)]
        # One letter for each place in the file: a letter written as two (𐌲) is put together in `_whole`.
        text = (body.decode(codec, "replace") if small else
                "".join(map(chr, struct.unpack(f"<{len(body) // 2}H", body[:len(body) // 2 * 2]))))
        if len(text) < n:
            text += " " * (n - len(text))
        places.append((total, total + n, fc, small))
        letters.append(text[:n])
        total += n
    text = "".join(letters)
    if not text:
        return
    place, look = 0, 0

    def about(cp: int) -> tuple[int, bool]:
        """The style of the paragraph this letter ends, and whether it ends a table's row."""
        nonlocal place, look
        while place < len(places) - 1 and cp >= places[place][1]:
            place += 1
        first, _last, fc, small = places[place]
        where = fc + (cp - first) * (1 if small else 2)
        if look >= len(looks) or looks[look][0] > where:
            look = 0
        while look < len(looks) and looks[look][1] <= where:
            look += 1
        if look < len(looks) and looks[look][0] <= where:
            return looks[look][2], looks[look][3]
        return 0, False

    def part(start: int, end: int) -> None:
        cells: list[str] = []
        cell: list[str] = []
        begin, depth = start, 0
        for m in re.finditer("[\r\x07\x0c\x13\x15]", text[start:end]):
            cp, c = start + m.start(), m.group()
            if c == "\x13":
                depth += 1
                continue
            if c == "\x15":
                depth = max(0, depth - 1)
                continue
            if depth and c == "\r":
                continue
            words = _whole(_without_codes(text[begin:cp]).translate(_SIGNS)).strip()
            begin = cp + 1
            style, ends_row = about(cp)
            if c == "\x07":
                if ends_row or (not looks and not words and cells and not cell):
                    out.row(cells)
                    cells, cell = [], []
                else:
                    cells.append(" ".join([*cell, words]).strip())
                    cell = []
                continue
            if cells or (looks and cell):
                # Words in a cell that has more than one paragraph.
                cell.append(words)
                continue
            if words:
                level = style if 1 <= style <= 6 and looks else 0
                for i, line in enumerate(words.split("\n")):
                    out.block(line, "#" * level + " " if level and i == 0 else "")
        rest = _whole(_without_codes(text[begin:end]).translate(_SIGNS)).strip()
        if cells:
            out.row(cells)
        if rest:
            out.block(rest)
        out.end_table()

    part(0, min(main, len(text)))
    if notes:
        part(main, min(main + notes, len(text)))


def _whole(text: str) -> str:
    """The words with each letter that Word writes as two halves put together."""
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _not_really(path: str, raw: bytes, out) -> None:
    """A file called .doc or .xls that is really RTF or a web page, as many programs save one."""
    from . import extracting

    head = raw[:600].lstrip().lower()
    if head.startswith(b"{\\rtf"):
        extracting._rtf(path, out)
    elif head.startswith((b"<html", b"<!doctype", b"<?xml", b"mime-version")) or b"<table" in head:
        extracting._html(path, out)
    elif raw[:4] == b"PK\x03\x04":
        {"x": extracting._xlsx, "d": extracting._docx, "p": extracting._pptx}[path.lower().rsplit(".", 1)[-1][:1]](path, out)
    elif b"\x00" not in raw[:4000]:
        extracting._plain(path, out)
    else:
        raise ValueError("not an Office file")


# --- PowerPoint --------------------------------------------------------------------------------


def _records(raw: bytes, start: int, end: int):
    """(kind, instance, is a box of records, from, to) for each record of a PowerPoint stream."""
    at = start
    while at + 8 <= end:
        first, kind, size = struct.unpack_from("<HHI", raw, at)
        body, last = at + 8, min(end, at + 8 + size)
        yield kind, first >> 4, (first & 0xF) == 0xF, body, last
        at = at + 8 + size


def _slide_text(raw: bytes, kind: int, a: int, b: int) -> str:
    return raw[a:b].decode("utf-16-le" if kind == 0x0FA0 else "latin-1", "replace")


def read_ppt(path: str, out) -> None:
    """A PowerPoint file from before 2007, slide by slide, in the order it shows them."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] != MAGIC:
        _not_really(path, data, out)
        return
    ole = Ole(data)
    raw = ole.read("PowerPoint Document")
    user = ole.read("Current User")
    if len(user) >= 20 and struct.unpack_from("<I", user, 12)[0] == 0xF3D1C4DF:
        raise Locked
    # Where each numbered part of the deck is, newest edit first.
    places: dict[int, int] = {}
    at, seen = struct.unpack_from("<I", user, 16)[0] if len(user) >= 20 else 0, set()
    while at and at + 28 <= len(raw) and at not in seen:
        seen.add(at)
        _first, kind, _size, _last, _ver, before, folder, _doc = struct.unpack_from("<HHIIIIII", raw, at)
        if kind != 0x0FF5:
            break
        for k, _i, _c, a, b in _records(raw, folder, len(raw)):
            if k == 0x1772:
                while a + 4 <= b:
                    word = struct.unpack_from("<I", raw, a)[0]
                    first, n = word & 0xFFFFF, word >> 20
                    for j in range(min(n, (b - a - 4) // 4)):
                        places.setdefault(first + j, struct.unpack_from("<I", raw, a + 4 + 4 * j)[0])
                    a += 4 + 4 * n
            break
        at = before
    # The words each slide's own boxes point at, and the order of the slides.
    slides: list[tuple[int, list[str]]] = []
    for kind, _inst, box, a, b in _records(raw, 0, len(raw)):
        if kind != 0x03E8 or not box:
            continue
        slides = []
        for k, inst, _box, c, d in _records(raw, a, b):
            if k == 0x0FF0 and inst == 0:
                for kk, _i, _b, e, f in _records(raw, c, d):
                    if kk == 0x03F3 and f - e >= 4:
                        slides.append((struct.unpack_from("<I", raw, e)[0], []))
                    elif kk in (0x0FA0, 0x0FA8) and slides:
                        slides[-1][1].append(_slide_text(raw, kk, e, f))

    def words(a: int, b: int, held: list[str], depth: int = 0):
        for k, _i, box, c, d in _records(raw, a, b):
            if k == 0x0F9E and d - c >= 4:
                n = struct.unpack_from("<I", raw, c)[0]
                if n < len(held):
                    yield held[n]
            elif k in (0x0FA0, 0x0FA8):
                yield _slide_text(raw, k, c, d)
            elif box and depth < 14:
                yield from words(c, d, held, depth + 1)

    def said(texts) -> None:
        for text in texts:
            for line in re.split("[\r\x0b\n]", text):
                out.block(line.translate(_SIGNS).replace("*", "") if line.strip() == "*" else line.translate(_SIGNS))

    for ref, held in slides:
        out.rule()
        at = places.get(ref)
        found = []
        if at is not None and at + 8 <= len(raw):
            _first, kind, size = struct.unpack_from("<HHI", raw, at)
            if kind == 0x03EE:
                found = list(words(at + 8, min(len(raw), at + 8 + size), held))
        said(found or held)
    if not slides:
        said(words(0, len(raw), []))


# --- Excel -------------------------------------------------------------------------------------

_ERRORS = {0x00: "#NULL!", 0x07: "#DIV/0!", 0x0F: "#VALUE!", 0x17: "#REF!", 0x1D: "#NAME?", 0x24: "#NUM!", 0x2A: "#N/A"}
_DATES = {14: "d", 15: "d", 16: "d", 17: "d", 18: "t", 19: "t", 20: "t", 21: "t", 22: "dt", 45: "t", 46: "t", 47: "t"}


def date_kind(fmt: str) -> str:
    """"d", "t", "dt" or "" : whether a number format shows a date, a time, both or neither."""
    plain = re.sub(r'"[^"]*"|\\.|\[(?!h|m|s)[^\]]*\]|_.|\*.', "", fmt.lower()).split(";")[0]
    if "general" in plain or re.search(r"[0#?]", plain) and not re.search(r"[ydh]|ss", plain):
        return ""
    day, clock = bool(re.search(r"y|d", plain)) or plain.strip() in ("mmm", "mmmm"), bool(re.search(r"h|s", plain))
    return ("d" if day else "") + ("t" if clock else "")


def serial(value: float, kind: str, since_1904: bool = False) -> str:
    """An Excel date as it is read: 2026-05-03, 14:10 or both."""
    try:
        if kind == "t" and 0 <= value < 1:
            secs = round(value * 86400)
            return f"{secs // 3600:02d}:{secs % 3600 // 60:02d}" + (f":{secs % 60:02d}" if secs % 60 else "")
        start = dt.datetime(1904, 1, 1) if since_1904 else dt.datetime(1899, 12, 30)
        if not since_1904 and value < 60:
            start += dt.timedelta(days=1)
        when = start + dt.timedelta(seconds=round(value * 86400))
    except (OverflowError, ValueError):
        return number(value)
    return when.strftime("%Y-%m-%d %H:%M" if "t" in kind and "d" in kind or value % 1 else "%Y-%m-%d")


def number(value: float) -> str:
    return str(int(value)) if value == int(value) and abs(value) < 1e15 else f"{value:.15g}"


def _rk(raw: int) -> float:
    if raw & 2:
        value = float(struct.unpack("<i", struct.pack("<I", raw))[0] >> 2)
    else:
        value = struct.unpack("<d", b"\0\0\0\0" + struct.pack("<I", raw & 0xFFFFFFFC))[0]
    return value / 100 if raw & 1 else value


class _Strings:
    """The strings a workbook keeps once, which run on from one record into the next."""

    def __init__(self, parts: list[bytes]) -> None:
        self.parts, self.part, self.at = parts, 0, 8

    def _take(self, n: int) -> bytes:
        out = b""
        while n and self.part < len(self.parts):
            got = self.parts[self.part][self.at:self.at + n]
            out += got
            self.at += len(got)
            n -= len(got)
            if n:
                self.part, self.at = self.part + 1, 0
        return out

    def all(self) -> list[str]:
        n = struct.unpack_from("<I", self.parts[0], 4)[0]
        out = []
        for _ in range(min(n, 2_000_000)):
            head = self._take(3)
            if len(head) < 3:
                break
            size, flags = struct.unpack("<HB", head)
            runs = struct.unpack("<H", self._take(2))[0] if flags & 8 else 0
            extra = struct.unpack("<I", self._take(4))[0] if flags & 4 else 0
            text, wide = [], flags & 1
            while size > 0 and self.part < len(self.parts):
                here = self.parts[self.part]
                room = (len(here) - self.at) // (2 if wide else 1)
                n_now = min(size, room)
                body = here[self.at:self.at + n_now * (2 if wide else 1)]
                text.append(body.decode("utf-16-le" if wide else "latin-1", "replace"))
                self.at += len(body)
                size -= n_now
                if size > 0:
                    self.part, self.at = self.part + 1, 0
                    if self.part >= len(self.parts) or not self.parts[self.part]:
                        break
                    wide, self.at = self.parts[self.part][0] & 1, 1
            self._take(4 * runs + extra)
            out.append("".join(text))
        return out


def read_xls(path: str, out) -> None:
    """An Excel file from before 2007: each sheet under its own name, as a table, with its dates as dates."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if raw[:8] != MAGIC:
        if raw[:2] == b"\x09\x08" or raw[:2] in (b"\x09\x00", b"\x09\x02", b"\x09\x04"):
            book = raw                      # a bare stream, as the oldest programs wrote it
        else:
            _not_really(path, raw, out)
            return
    else:
        ole = Ole(raw)
        book = ole.read("Workbook") or ole.read("Book")
    sheets: list[tuple[str, int, int]] = []
    formats: dict[int, str] = {}
    looks: list[int] = []
    shared: list[str] = []
    codec, since_1904, new = "cp1252", False, True
    at, parts = 0, None
    while at + 4 <= len(book):
        kind, size = struct.unpack_from("<HH", book, at)
        body = book[at + 4:at + 4 + size]
        at += 4 + size
        if parts is not None and kind != 0x3C:
            shared, parts = _Strings(parts).all(), None
        if kind == 0x3C and parts is not None:
            parts.append(body)
        elif kind in (0x809, 0x409, 0x209, 0x009):
            new = len(body) >= 2 and body[:2] == b"\x00\x06"
            if kind != 0x809 and not sheets:
                sheets = [("Sheet", 0, 0)]  # a file of one sheet and no list of them
                break
        elif kind == 0x2F:
            raise Locked
        elif kind == 0x42 and len(body) >= 2:
            page = struct.unpack_from("<H", body)[0]
            codec = "cp1252" if page in (1200, 0x8001) else _codec(page)
        elif kind == 0x22 and body:
            since_1904 = body[0] == 1
        elif kind == 0x85 and len(body) > 8:
            where, hidden, n = struct.unpack_from("<I", body)[0], body[4] & 3, body[6]
            if new:
                name = body[8:8 + 2 * n].decode("utf-16-le", "replace") if body[7] & 1 else body[8:8 + n].decode("latin-1")
            else:
                name = body[7:7 + n].decode(codec, "replace")
            if body[5] == 0:
                sheets.append((name, where, hidden))
        elif kind == 0xFC:
            parts = [body]
        elif kind == 0x41E and len(body) > 4:
            ident, n = struct.unpack_from("<HH", body)
            if new:
                formats[ident] = body[5:5 + 2 * n].decode("utf-16-le", "replace") if body[4] & 1 else body[5:5 + n].decode("latin-1")
            else:
                formats[ident] = body[3:3 + body[2]].decode(codec, "replace")
        elif kind == 0xE0 and len(body) >= 4:
            looks.append(struct.unpack_from("<H", body, 2)[0])
        elif kind == 0x0A:
            break
    if parts is not None:
        shared = _Strings(parts).all()
    kinds = [_DATES.get(f) or (date_kind(formats[f]) if f in formats else "") for f in looks]
    for name, where, hidden in sheets:
        out.block(name + (" (hidden in Excel)" if hidden else ""), "## ")
        _xls_sheet(book, where, shared, kinds, codec, since_1904, new, out)
        out.end_table()


def _xls_sheet(book: bytes, at: int, shared: list[str], kinds: list[str], codec: str, since_1904: bool, new: bool, out) -> None:
    rows: dict[int, dict[int, str]] = {}
    depth, waiting = 0, None

    def put(r: int, c: int, text: str) -> None:
        if text and c < 256 and len(rows) < 70000:
            rows.setdefault(r, {})[c] = text

    def told(value: float, look: int) -> str:
        kind = kinds[look] if look < len(kinds) else ""
        return serial(value, kind, since_1904) if kind else number(value)

    def string(body: bytes) -> str:
        if not new:
            n = struct.unpack_from("<H", body)[0]
            return body[2:2 + n].decode(codec, "replace")
        n, flags = struct.unpack_from("<HB", body)
        return body[3:3 + 2 * n].decode("utf-16-le", "replace") if flags & 1 else body[3:3 + n].decode("latin-1")

    while at + 4 <= len(book):
        kind, size = struct.unpack_from("<HH", book, at)
        body = book[at + 4:at + 4 + size]
        at += 4 + size
        try:
            if kind in (0x809, 0x409, 0x209, 0x009):
                depth += 1
            elif kind == 0x0A:
                depth -= 1
                if depth <= 0:
                    break
            elif depth > 1:
                continue
            elif kind == 0xFD:
                r, c, _x, n = struct.unpack_from("<HHHI", body)
                put(r, c, shared[n] if n < len(shared) else "")
            elif kind == 0x203:
                r, c, x, value = struct.unpack_from("<HHHd", body)
                put(r, c, told(value, x))
            elif kind == 0x27E:
                r, c, x, n = struct.unpack_from("<HHHI", body)
                put(r, c, told(_rk(n), x))
            elif kind == 0xBD:
                r, c = struct.unpack_from("<HH", body)
                for i in range((len(body) - 6) // 6):
                    x, n = struct.unpack_from("<HI", body, 4 + 6 * i)
                    put(r, c + i, told(_rk(n), x))
            elif kind in (0x204, 0xD6):
                r, c = struct.unpack_from("<HH", body)
                put(r, c, string(body[6:]))
            elif kind == 0x205:
                r, c, _x, value, error = struct.unpack_from("<HHHBB", body)
                put(r, c, _ERRORS.get(value, "#ERROR") if error else ("TRUE" if value else "FALSE"))
            elif kind in (0x06, 0x206, 0x406):
                r, c, x = struct.unpack_from("<HHH", body)
                if body[12:14] == b"\xff\xff":
                    if body[6] == 0:
                        waiting = (r, c)
                    elif body[6] == 1:
                        put(r, c, "TRUE" if body[8] else "FALSE")
                    elif body[6] == 2:
                        put(r, c, _ERRORS.get(body[8], "#ERROR"))
                else:
                    put(r, c, told(struct.unpack_from("<d", body, 6)[0], x))
            elif kind == 0x207 and waiting:
                put(*waiting, string(body))
                waiting = None
        except (struct.error, IndexError):
            continue
    for r in sorted(rows):
        cells = rows[r]
        out.row([cells.get(c, "") for c in range(max(cells) + 1)])


# --- Outlook -----------------------------------------------------------------------------------


def _unpacked(raw: bytes) -> bytes:
    """The RTF of a message, which Outlook keeps squeezed in a way of its own (LZFu)."""
    if len(raw) < 16:
        return b""
    _size, whole, kind = struct.unpack_from("<III", raw)
    if kind == 0x414C454D:
        return raw[16:16 + whole]
    start = (b"{\\rtf1\\ansi\\mac\\deff0\\deftab720{\\fonttbl;}{\\f0\\fnil \\froman \\fswiss \\fmodern \\fscript "
             b"\\fdecor MS Sans SerifSymbolArialTimes New RomanCourier{\\colortbl\\red0\\green0\\blue0\r\n\\par "
             b"\\pard\\plain\\f0\\fs20\\b\\i\\u\\tab\\tx")
    window = bytearray(4096)
    window[:len(start)] = start
    at, put, out = 16, len(start), bytearray()
    while at < len(raw) and len(out) < whole:
        flags = raw[at]
        at += 1
        for bit in range(8):
            if at >= len(raw) or len(out) >= whole:
                break
            if flags >> bit & 1:
                if at + 1 >= len(raw):
                    return bytes(out)
                word = raw[at] << 8 | raw[at + 1]
                at += 2
                back, n = word >> 4, (word & 15) + 2
                if back == put:
                    return bytes(out)
                for _ in range(n):
                    c = window[back]
                    back = (back + 1) % 4096
                    out.append(c)
                    window[put] = c
                    put = (put + 1) % 4096
            else:
                c = raw[at]
                at += 1
                out.append(c)
                window[put] = c
                put = (put + 1) % 4096
    return bytes(out)


class _Message:
    """A message, or an attachment of one, by where it is in the file. `head` is how long the top of its
    list of properties is: 32 bytes for the message itself, 24 for one inside another, 8 for an attachment."""

    def __init__(self, ole: Ole, root: str = "", head: int = 32) -> None:
        self.ole, self.root = ole, root
        fixed = ole.read(root + "__properties_version1.0")
        self.fixed: dict[int, bytes] = {}
        for at in range(head, len(fixed) - 15, 16):
            tag = struct.unpack_from("<I", fixed, at)[0]
            self.fixed[tag] = fixed[at + 8:at + 16]
        page = self.fixed.get(0x3FFD0003) or self.fixed.get(0x3FDE0003)
        self.codec = _codec(struct.unpack_from("<I", page)[0]) if page else "cp1252"

    def raw(self, ident: str, kind: str) -> bytes:
        return self.ole.read(f"{self.root}__substg1.0_{ident}{kind}")

    def text(self, *idents: str) -> str:
        for ident in idents:
            got = self.raw(ident, "001F").decode("utf-16-le", "replace") or self.raw(ident, "001E").decode(self.codec, "replace")
            got = got.replace("\x00", "").strip()
            if got:
                return got
        return ""

    def when(self) -> str:
        for tag in (0x00390040, 0x0E060040):
            raw = self.fixed.get(tag)
            ticks = struct.unpack("<Q", raw)[0] if raw else 0
            if ticks:
                try:
                    return (dt.datetime(1601, 1, 1) + dt.timedelta(microseconds=ticks // 10)).strftime("%a %d %b %Y %H:%M") + " UTC"
                except OverflowError:
                    return ""
        return ""

    def body(self) -> str:
        said = self.text("1000")
        if said:
            return said
        page = self.raw("1013", "0102") or self.raw("1013", "001F") or self.raw("1013", "001E")
        from . import extracting

        words = extracting._Out()
        if page:
            reader = extracting._Html(words)
            reader.feed(extracting._decoded(page))
            reader.close()
            reader.flush()
            return words.text()
        rich = _unpacked(self.raw("1009", "0102"))
        if rich:
            import os
            import tempfile

            with tempfile.NamedTemporaryFile(suffix=".rtf", delete=False) as fh:
                fh.write(rich)
            try:
                extracting._rtf(fh.name, words)
            finally:
                os.unlink(fh.name)
        return words.text()

    def boxes(self, start: str) -> list[str]:
        found = {p[len(self.root):].split("/", 1)[0] for p in self.ole.streams if p.startswith(self.root + start)}
        return sorted(found)


def read_msg(path: str, out) -> None:
    """An email saved out of Outlook: who, when, what about, its words, and the files attached to it."""
    _say_message(_Message(_open(path)), out, 0)


def _say_message(msg: _Message, out, depth: int) -> None:
    from . import inside_files

    out.block("An email saved from Outlook" if not depth else "An email inside it")
    name, address = msg.text("0C1A", "0042"), msg.text("5D01", "5D02", "0C1F", "0065")
    who = f"{name} <{address}>" if name and "@" in address and address != name else name or address
    for field, value in (("From", who), ("To", msg.text("0E04")), ("Cc", msg.text("0E03")), ("Date", msg.when()),
                         ("Subject", msg.text("0037"))):
        if value:
            out.block(f"**{field}:** {' '.join(value.split())}")
    out.block(msg.body().replace("\r\n", "\n").replace("\r", "\n"))
    files = []
    for box in msg.boxes("__attach_version1.0_#"):
        one = _Message(msg.ole, f"{msg.root}{box}/", 8)
        inner = f"{msg.root}{box}/__substg1.0_3701000D/"
        if any(p.startswith(inner) for p in msg.ole.streams):
            files.append((one.text("3001", "3707") or "an email", None, inner))
        else:
            files.append((one.text("3707", "3704", "3001") or "attachment", one.raw("3701", "0102"), ""))
    if not files:
        return
    out.block(f"Attached to it: {len(files)} file{'s' if len(files) != 1 else ''}")
    for name, data, _inner in files:
        out.block(f"- {name}" + (f" ({inside_files._size(len(data))})" if data is not None else ""))
    for name, data, inner in files:
        if data is None:
            if depth < 3:
                out.rule()
                _say_message(_Message(msg.ole, inner, 24), out, depth + 1)
            continue
        if re.search(r"\.(png|jpe?g|gif|bmp|webp|heic|tiff?|ico)$", name, re.I):
            continue
        out.rule()
        out.block(f"## Attached to the email: {name}")
        if not inside_files._inner(data, name, out):
            out.block("(its words cannot be read here)")


__all__ = ["Locked", "MAGIC", "Ole", "date_kind", "number", "read_doc", "read_msg", "read_ppt", "read_xls", "serial"]
