"""What is in an export from Notion, read out of its zip (`rouh/notion_import.py`).

Everything in the file is somebody else's data until shown otherwise: it may be damaged, made to fill a disk, or hold
names that climb out of a folder. So names are only ever shown, never used as paths; sizes are checked against the room
there is before anything is kept; one thing that cannot be read is written down and the rest goes on.

What Notion makes (Markdown & CSV), and what this makes of it:

    Export-<id>.zip                      often only a wrapper around Export-<id>-Part-1.zip, Part-2.zip …, which share
                                         one tree: they are put together again
      Travel <32 letters>.md             a page
      Travel <32 letters>/… or Travel/…  what is inside that page: pages, databases, pictures, files
      Lists <32 letters>.csv, …_all.csv  a database, as it was last filtered and whole; its pages are in Lists/

**Nothing is left out quietly.** Every file in the zip ends as one thing in the tree, readable or not, or is counted as
one of the few left out on purpose (the same file in two parts, and what a Mac adds), so the two sides can be compared."""
from __future__ import annotations

import posixpath
import re
import unicodedata
import zipfile
import zlib
from collections import Counter
from urllib.parse import unquote

from . import notion_sorting as sorting

#: More files than any export has, and how many zips may sit inside one another.
MOST_FILES, DEEPEST = 400_000, 3
#: The most of a page that is looked at for its title, and for what it links to.
TITLE_BYTES, TEXT_BYTES = 8 * 1024, 8 * 1024 * 1024
#: The most of an item's faults kept in words.
MOST_SAID = 20

PAGES = (".md", ".markdown", ".html", ".htm")
IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".heic", ".heif", ".avif", ".bmp", ".tif", ".tiff")
ID = re.compile(r"^(.*?)[ _-]?([0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$", re.S)
INNER = re.compile(r"^(?:ExportBlock|Export)-", re.I)
PART_NO = re.compile(r"^(.*-Part-)(\d+)\.zip$", re.I)
LINK = re.compile(r"\]\(\s*<?([^()\s<>]+(?:\([^()\s]*\)[^()\s<>]*)*)>?(?:\s+\"[^\"]*\")?\s*\)")

#: What goes wrong with one thing, and nothing else of the program's: it is written down, and the rest goes on.
UNREADABLE = (zipfile.BadZipFile, zlib.error, EOFError, OSError, ValueError, NotImplementedError, RuntimeError)


class NotAnExport(ValueError):
    """The whole file cannot be used. Its words are for the person and name nothing that was in it."""


class Found:
    """One file in the zip: where it was, and how to read it."""
    __slots__ = ("path", "zf", "info", "problem")

    def __init__(self, path, zf, info, problem=""):
        self.path, self.zf, self.info, self.problem = path, zf, info, problem

    def open(self):
        return self.zf.open(self.info)

    @property
    def size(self) -> int:
        return self.info.file_size


class Node:
    """One thing in the tree."""
    __slots__ = ("name", "title", "kind", "found", "inside", "n", "last", "up", "apart", "grp", "why", "said")

    def __init__(self, name, kind, found=None):
        self.name, self.title, self.kind, self.found = name, name, kind, found
        self.inside: list[Node] = []
        self.n = self.last = self.up = -1
        self.apart, self.grp, self.why, self.said = False, "archive", "", []


def name_of(info: zipfile.ZipInfo) -> str:
    """Its path as it was meant. A zip that does not say its names are UTF-8 is read by Python as an old PC's letters,
    which turns Cyrillic into boxes; and a Mac writes й as two letters."""
    name = info.orig_filename if "\0" not in info.orig_filename else info.filename
    if not info.flag_bits & 0x800:
        try:
            name = name.encode("cp437").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return unicodedata.normalize("NFC", name)


def parts_of(name: str) -> list[str]:
    return [p for p in name.replace("\0", "").split("/") if p not in ("", ".", "..")]


def _system(parts: list[str]) -> bool:
    return "__MACOSX" in parts or parts[-1] in (".DS_Store", "Thumbs.db", "desktop.ini")


class Export:
    """Everything in one export. `keep_zip(src)` keeps an inner zip and gives it back to be read from any place;
    `room` is how many bytes may come out of it."""

    def __init__(self, whole, keep_zip, room: int):
        self.keep_zip, self.room = keep_zip, room
        self.found: list[Found] = []
        self.counts = Counter()
        #: What is wrong with the export as a whole, each a (code, number).
        self.gaps: list[tuple[str, int]] = []
        try:
            zf = zipfile.ZipFile(whole)
        except UNREADABLE:
            raise NotAnExport("This is not a whole zip file. It may have been cut off while it downloaded. Download it from "
                              "Notion's email again, and upload that one.") from None
        self._take(zf, [], 1)
        if not self.found:
            raise NotAnExport("There is nothing in this zip file.")
        self._once()

    def _take(self, zf: zipfile.ZipFile, under: list[str], deep: int) -> None:
        infos = [(i, parts_of(name_of(i))) for i in zf.infolist() if not i.is_dir()]
        infos = [(i, p) for i, p in infos if p]
        self.room -= sum(i.file_size for i, _ in infos)
        if self.room < 0:
            raise NotAnExport("There is not enough free space on this Rouh's disk for everything in this file.")
        if len(self.found) + len(infos) > MOST_FILES:
            raise NotAnExport("There are more files in this zip than an export from Notion can have.")
        real = [p for _, p in infos if not _system(p)]
        only_zips = bool(real) and all(p[-1].lower().endswith(".zip") for p in real)
        seen: dict[str, set[int]] = {}
        # In the order they lie in the file, so that reading goes forward.
        for info, parts in sorted(infos, key=lambda x: x[0].header_offset):
            if _system(parts):
                self.counts["system"] += 1
                continue
            wraps = parts[-1].lower().endswith(".zip") and len(parts) <= 2 and (only_zips or INNER.match(parts[-1]))
            if wraps and deep < DEEPEST:
                if got := PART_NO.match(parts[-1]):
                    seen.setdefault(got[1], set()).add(int(got[2]))
                try:
                    with zf.open(info) as src:
                        inner = zipfile.ZipFile(self.keep_zip(src))
                except UNREADABLE:
                    self.found.append(Found(under + parts, zf, info, "part"))
                    continue
                self.counts["zips"] += 1
                self._take(inner, under + parts[:-1], deep + 1)
                continue
            self.found.append(Found(under + parts, zf, info, "password" if info.flag_bits & 1 else ""))
        for numbers in seen.values():
            if gone := len(set(range(1, max(numbers) + 1)) - numbers):
                self.gaps.append(("parts", gone))

    def _once(self) -> None:
        """The same file in two parts is one. Two different ones under one path are both kept."""
        here: dict[tuple, Found] = {}
        for f in self.found:
            key = (tuple(f.path), f.info.CRC, f.info.file_size)
            if key in here and not f.problem:
                self.counts["twice"] += 1
            else:
                here[key if key not in here else (*key, id(f))] = f
        self.found = list(here.values())

    # ---- the tree ----

    def tree(self) -> list[Node]:
        """Every file in its place, in order, numbered, titled and sorted."""
        root = Node("", "folder")
        folders: dict[tuple, Node] = {(): root}

        def folder(path: tuple) -> Node:
            at = len(path)
            while path[:at] not in folders:
                at -= 1
            node = folders[path[:at]]
            for i in range(at, len(path)):
                new = Node(path[i], "folder")
                node.inside.append(new)
                folders[path[:i + 1]] = node = new
            return node

        for f in self.found:
            stem, ext = posixpath.splitext(f.path[-1])
            kind = "page" if ext.lower() in PAGES else "table" if ext.lower() == ".csv" else \
                "image" if ext.lower() in IMAGES else "file"
            node = Node(stem if kind in ("page", "table") else f.path[-1], kind, f)
            if kind == "page":
                node.title = self._title(f) or _titled(stem)
            folder(tuple(f.path[:-1])).inside.append(node)
        todo = [root]
        while todo:
            node = todo.pop()
            node.inside = _paired(node)
            todo += node.inside
        # A folder around everything, such as "Private & Shared", says nothing. One whose name is a reason to lock stays.
        while len(root.inside) == 1 and root.inside[0].kind == "folder" and not sorting.apart(root.inside[0].title):
            root = root.inside[0]
        return self._numbered(root)

    @staticmethod
    def _title(f: Found) -> str:
        """A page's first line, whole where the file's name had to be cut short."""
        if f.problem:
            return ""
        try:
            with f.open() as src:
                head = src.read(TITLE_BYTES).decode("utf-8", "ignore").lstrip("﻿ \r\n")
        except UNREADABLE:
            return ""
        if f.path[-1].lower().endswith((".html", ".htm")):
            import html

            got = re.search(r"<title>(.*?)</title>", head, re.S | re.I)
            return html.unescape(got[1]).strip()[:300] if got else ""
        line = head.split("\n", 1)[0].strip()
        return line[2:].strip()[:300] if line.startswith("# ") else ""

    @staticmethod
    def _numbered(root: Node) -> list[Node]:
        out: list[Node] = []
        root.grp, root.why = "archive", ""
        stack = [(c, root) for c in reversed(root.inside)]
        opened: list[Node] = []
        while stack:
            node, parent = stack.pop()
            node.n, node.up = len(out), parent.n
            while opened and opened[-1] is not parent:
                opened.pop().last = len(out) - 1
            _sort(node, parent)
            out.append(node)
            opened.append(node)
            stack += [(c, node) for c in reversed(node.inside)]
        while opened:
            opened.pop().last = len(out) - 1
        # A database whose page is locked names it in its table, so the table is locked with it.
        for node in out:
            if node.kind == "database" and not node.apart and any(c.apart for c in node.inside):
                for c in node.inside:
                    if c.kind == "table" and not c.apart:
                        c.apart, c.why = True, "the table of a database with a locked page"
        return out

    # ---- what a page links to ----

    def paths(self) -> set[str]:
        return {"/".join(f.path) for f in self.found}


def _titled(stem: str) -> str:
    stem = stem[:-4] if stem.endswith("_all") and ID.match(stem[:-4]) else stem
    got = ID.match(stem)
    return (got[1] if got else stem).strip() or "Untitled"


def _natural(node: Node):
    return (node.kind in ("image", "file"), node.kind == "table",
            [(0, int(p), "") if p.isdigit() and p.isascii() else (1, 0, p) for p in re.split(r"([0-9]+)", node.title.lower()) if p])


def _paired(node: Node) -> list[Node]:
    """What is in one folder, with each page and database holding the folder Notion put beside it."""
    tables: dict[str, list[Node]] = {}
    out, folders = [], []
    for c in node.inside:
        if c.kind == "table":
            stem = c.name[:-4] if c.name.endswith("_all") else c.name
            tables.setdefault(stem, []).append(c)
        elif c.kind == "folder":
            folders.append(c)
        else:
            out.append(c)
    for stem, files in tables.items():
        if node.kind == "database" and stem == node.name:
            out += files   # already in its database
            continue
        db = Node(stem, "database")
        db.title = _titled(stem)
        db.inside = files
        for t in files:
            t.title = db.title + (", every row" if t.name.endswith("_all") else "")
        out.append(db)
    hosts = [c for c in out if c.kind in ("page", "database")]
    by_name, by_title = {}, {}
    for c in hosts:
        by_name.setdefault(c.name, []).append(c)
        by_title.setdefault(_titled(c.name), []).append(c)
    for f in folders:
        # By its whole name with Notion's number; else, as newer exports name folders, by the title, where only one has it.
        same = by_name.get(f.name) or by_title.get(f.name) or []
        if len(same) == 1:
            same[0].inside += f.inside
        else:
            f.title = _titled(f.name)
            out.append(f)
    if node.kind == "database":
        for c in out:
            if c.kind == "page":
                c.kind = "row"
    return sorted(out, key=_natural)


def _sort(node: Node, parent: Node) -> None:
    """Lock it, or put it with what it is in, unless its own name says more than that one's did."""
    node.apart, node.grp, node.why = parent.apart, parent.grp, "" if parent.n < 0 else parent.why
    if parent.apart:
        return
    if why := sorting.apart(node.title, _titled(node.name)):
        node.apart, node.why = True, why
    elif not parent.why and node.kind in ("page", "database", "folder"):
        grp, why = sorting.group(node.title)
        if grp:
            node.grp, node.why = grp, why


def missing_links(text: str, folder: list[str], have: set[str]) -> list[str]:
    """The files a page points at that are not in the export."""
    gone = []
    for link in LINK.findall(text):
        if re.match(r"[a-z][a-z0-9+.-]*:|#|/|\?", link, re.I):
            continue
        path = unicodedata.normalize("NFC", unquote(link.split("#")[0].split("?")[0]))
        if not path or not posixpath.splitext(path)[1]:
            continue
        where = posixpath.normpath(posixpath.join(*folder, path) if folder else path)
        if where not in have and path not in gone:
            gone.append(path)
    return gone
