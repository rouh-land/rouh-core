"""Five kinds of file Rouh could not open, read like any document (night 89 of the ledger, 1 January 2027).

Somebody new gives Rouh what is on their computer, and until now a Word file from before 2007, an old Excel
sheet, an email saved out of Outlook, an e-book and anything from a Mac's Pages, Numbers or Keynote came back
as "Nothing here can open that format". Each kind is a gene with a switch of its own:

- `old_word`: .doc and .ppt (`rouh/old_files.py`).
- `old_excel`: .xls (`rouh/old_files.py`).
- `outlook_mail`: .msg, with the files attached to it (`rouh/old_files.py`).
- `ebook_read`: .epub, chapter by chapter (below).
- `apple_docs`: .pages, .numbers and .key (`rouh/apple_files.py`).

They are readers of `rouh/extracting.py`, so a file read here is read everywhere a document is: in the chat,
in search, and as an email's attachment. The extracting process imports nothing from Django, so it is told
which are on in `ENV`, the way `rouh/inside_files.py` is.
"""
from __future__ import annotations

import os
import posixpath
import urllib.parse
import zipfile
from xml.etree import ElementTree

#: Each switch and the endings it reads.
KINDS = {
    "old_word": (".doc", ".dot", ".ppt", ".pps", ".pot"),
    "old_excel": (".xls", ".xlt"),
    "outlook_mail": (".msg",),
    "ebook_read": (".epub",),
    "apple_docs": (".pages", ".numbers", ".key"),
}

#: What each ending is, in plain words, for what a use is counted as.
WORDS = {".doc": "older Word file", ".dot": "older Word file", ".ppt": "older PowerPoint file",
         ".pps": "older PowerPoint file", ".pot": "older PowerPoint file", ".xls": "older Excel file",
         ".xlt": "older Excel file", ".msg": "Outlook email", ".epub": "e-book", ".pages": "Pages file",
         ".numbers": "Numbers file", ".key": "Keynote file"}

#: The environment variable the extracting process is told the switches by: their names, with commas.
ENV = "ROUH_READ_MORE"

#: The most bytes of one chapter of a book read.
MOST_CHAPTER = 8 * 1024 * 1024


def on(name: str, org_id=None) -> bool:
    try:
        from django.apps import apps

        if not apps.ready:
            return False
        from . import switches

        return switches.on(name, org_id)
    except Exception:  # noqa: BLE001 - a reader without Django never reads these
        return False


def told() -> str:
    """What the extracting process is told: the switches that are on, these and night 90's (`rouh/kept_files.py`)."""
    from . import kept_files

    return ",".join(name for name in (*KINDS, *kept_files.SWITCHES) if on(name))


def may(switch: str) -> bool:
    """Whether a gene may read here: the extracting process is told; Rouh asks."""
    said = os.environ.get(ENV)
    return switch in said.split(",") if said is not None else on(switch)


def switch_of(name: str) -> str:
    """The gene a file is read by, or "" for a file that is none of its kinds."""
    ending = os.path.splitext(name or "")[1].lower()
    return next((switch for switch, endings in KINDS.items() if ending in endings), "")


def reader(ending: str):
    """The reader for an ending, while its gene is on, or None."""
    from . import kept_files

    for name, readers in kept_files.READERS.items():
        if ending in readers and may(name):
            return readers[ending]
    switch = switch_of("x" + ending)
    if not switch or not may(switch):
        return None
    if switch == "ebook_read":
        return read_epub
    if switch == "apple_docs":
        from . import apple_files

        return apple_files.read
    from . import old_files

    return {".xls": old_files.read_xls, ".xlt": old_files.read_xls, ".msg": old_files.read_msg,
            ".doc": old_files.read_doc, ".dot": old_files.read_doc}.get(ending, old_files.read_ppt)


def count(record: dict, who) -> None:
    """One of them read for the model: counted, by its kind and never its name."""
    from . import evolution

    name = str(record.get("name") or "")
    switch, detail = switch_of(name), WORDS.get(os.path.splitext(name)[1].lower(), "file")
    if switch == "old_word":
        evolution.used("old_word", "read", who=who, detail=detail)
    elif switch == "old_excel":
        evolution.used("old_excel", "read", who=who, detail=detail)
    elif switch == "outlook_mail":
        evolution.used("outlook_mail", "read", who=who, detail=detail)
    elif switch == "ebook_read":
        evolution.used("ebook_read", "read", who=who, detail=detail)
    elif switch == "apple_docs":
        evolution.used("apple_docs", "read", who=who, detail=detail)


# --- an e-book ---------------------------------------------------------------------------------


def _tags(raw: bytes):
    for elem in ElementTree.fromstring(raw).iter():
        yield elem.tag.rsplit("}", 1)[-1] if isinstance(elem.tag, str) else "", elem


def read_epub(path: str, out) -> None:
    """An e-book: its title and who wrote it, then its chapters in the order they are read."""
    from . import extracting
    from .old_files import Locked

    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        if "META-INF/rights.xml" in names or "META-INF/sinf.xml" in names:
            raise Locked
        where = ""
        if "META-INF/container.xml" in names:
            where = next((e.get("full-path") or "" for tag, e in _tags(zf.read("META-INF/container.xml"))
                          if tag == "rootfile"), "")
        where = where if where in names else next((n for n in sorted(names) if n.endswith(".opf")), "")
        chapters: list[str] = []
        if where:
            items, order, about = {}, [], {}
            for tag, elem in _tags(zf.read(where)):
                if tag == "item":
                    items[elem.get("id")] = (elem.get("href") or "", elem.get("media-type") or "")
                elif tag == "itemref":
                    order.append(elem.get("idref"))
                elif tag in ("title", "creator", "publisher", "date") and (elem.text or "").strip():
                    about.setdefault(tag, []).append(" ".join(elem.text.split()))
            out.block("; ".join(about.get("title", [])[:1]), "# ")
            for tag, word in (("creator", "Written by"), ("publisher", "Publisher"), ("date", "Date")):
                if about.get(tag):
                    out.block(f"**{word}:** {', '.join(about[tag][:6])}")
            for ident in order:
                href, media = items.get(ident, ("", ""))
                name = posixpath.normpath(posixpath.join(posixpath.dirname(where), urllib.parse.unquote(href)))
                if name in names and ("html" in media or name.lower().endswith((".xhtml", ".html", ".htm"))):
                    chapters.append(name)
        for name in chapters or sorted(n for n in names if n.lower().endswith((".xhtml", ".html", ".htm"))):
            if zf.getinfo(name).file_size > MOST_CHAPTER:
                continue
            out.rule()
            page = extracting._Html(out)
            page.feed(extracting._decoded(zf.read(name)))
            page.close()
            page.flush()


__all__ = ["ENV", "KINDS", "count", "may", "on", "read_epub", "reader", "switch_of", "told"]
