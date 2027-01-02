"""Twenty genes for a newcomer's first hour: their own files worked on, asked, changed and checked
(night 90 of the ledger, 2 January 2027).

Built by the nightly feature run, task 94, for the person's guidance: "Improve Rouh so that a new comer has better
experience in hte first hour. Wording, connections, guidance, usefulness, becoming one with rouh etc." The night
before read more kinds of file; this one works on them. Five more things somebody has are read right
(`rouh/kept_files.py`), five things about a file are said on it (`rouh/file_signs.py`), and five tools ask a table or
give a file back changed (`table_ask.py`, `changed_files.py`, through `made_files.py`). The last five change how a file
and an answer about it go together, and are here, in `rouh/file_parts.py` and in the page (app/new_here.js):

- `quote_open`: words an answer quotes from a file open the file at them.
- `cell_open`: a cell an answer names opens the sheet at it.
- `zip_look`: a .zip opens to what is in it, each file read there.
- `new_version`: a file given again after it was changed says so, and Rouh is told what is different.
- `look_place`: a file opens where its reader stopped.

The page is told which are on in `#rouhFilesWorked` and reports each use through ``POST /api/work-files``
(`rouh/web/files_worked.py`). No model is asked and nothing is sent anywhere.
"""
from __future__ import annotations

import os
import tempfile
import zipfile

from . import file_parts, file_signs, first_files, made_files

#: Each gene's switch: its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    # Invisible.
    "chat_history": ("Your ChatGPT or Claude history is read, chat by chat", ()),
    "sheet_dates": ("Dates and percentages in an Excel file are read as Excel shows them", ()),
    "old_letters": ("Older text files in Cyrillic, Greek or Polish are read right", ()),
    "address_book": ("Contacts and calendar files are read as a table", ()),
    "wallet_pass": ("Boarding passes and tickets from Apple Wallet are read", ()),
    # Shows up by itself.
    "big_pdf": ("A PDF of hundreds of pages no longer stops the chat", ()),
    "photo_unclear": ("A photo too dark or blurred to read says so", ()),
    "sheet_text": ("Numbers Excel leaves out of its sums are pointed out", ()),
    "word_blanks": ("What is still to be filled in in a Word file is pointed out", ()),
    "form_seen": ("A PDF form says how much of it is empty", ()),
    # You ask for it.
    **{name: (made_files.TITLES[name], ()) for name in ("table_ask", "word_edit", "excel_edit", "pdf_arrange", "picture_change")},
    # Changes how you work.
    "quote_open": ("Press a quote, and the file opens at those words", ("opened",)),
    "cell_open": ("Press a cell Rouh names, and the sheet opens at it", ("opened",)),
    "zip_look": ("Look inside a ZIP file without unpacking it", ("opened",)),
    "new_version": ("Give a file again, and Rouh knows what changed", ()),
    "look_place": ("A file opens where you stopped reading", ("returned",)),
}

#: The most files of an archive listed, the most of one shown, and the largest one opened.
MOST_LISTED, LOOK_MOST, MOST_ONE = 500, 200_000, 40 * 1024 * 1024
#: Pictures a browser shows by itself.
_PICTURES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, (getattr(who, "org_id", None) or None))


def for_page(who) -> dict:
    """What `#rouhFilesWorked` tells the page: which are on, and whether a file may have something to say."""
    names = [name for name in GENES if on(who, name)]
    return {"on": names, "facts": any(name in names for name in (*file_signs.SWITCHES, "new_version"))}


def quotes(who, chat: str, wanted: list, given: list | None = None) -> list[dict]:
    """Which quotes of an answer are in a file of this chat, word for word, each with where (`file_parts.find`). `given`
    are the files there were when it was answered: a file that came later is not what it quotes."""
    from . import uploads

    store = uploads._store()
    mine = [r for r in store.listing(chat) if first_files._record(who, str(r["id"]))]
    if isinstance(given, list) and given:
        then = {str(i) for i in given}
        mine = [r for r in mine if str(r["id"]) in then]
    if not mine or not isinstance(wanted, list):
        return []
    uploads.ready(mine, 20)
    return file_parts.find(store, chat, [str(q) for q in wanted], mine)


def grid(who, ident: str) -> dict | None:
    """The cells of a sheet somebody gave, or None for no such file, or {"no": why}."""
    from . import table_ask, uploads

    record = first_files._record(who, ident)
    if record is None:
        return None
    path, name = str(record["path"]), str(record["name"])
    try:
        if os.path.splitext(name)[1].lower() in table_ask.SHEETS:
            return table_ask.run(path, name, how="grid")
        uploads.ready([record], 30)
        words = uploads._store().words(record) or ""
        with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8") as fh:
            fh.write(words)
            fh.flush()
            return table_ask.run(fh.name, "words.md", how="grid")
    except table_ask.NoTable as exc:
        return {"no": str(exc)}


# --- zip_look --------------------------------------------------------------------------------------


def _archive(who, ident: str) -> dict | None:
    from . import uploads

    record = first_files._record(who, ident)
    if record is None or not str(record.get("name") or "").lower().endswith(".zip"):
        return None
    # Somebody's Notion, which is private however it came (`uploads._NOTION_EXPORT`).
    return None if uploads._NOTION_EXPORT.search(str(record["name"])) else record


def _inner(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    return [one for one in zf.infolist() if not one.is_dir() and not one.filename.startswith("__MACOSX/")
            and os.path.basename(one.filename) not in (".DS_Store", "Thumbs.db")]


def _name_of(one: zipfile.ZipInfo) -> str:
    """Its name as it was written: a .zip made by an older Windows keeps Cyrillic in letters of its own."""
    if one.flag_bits & 0x800 or one.filename.isascii():
        return one.filename
    try:
        raw = one.filename.encode("cp437")
    except UnicodeEncodeError:
        return one.filename
    for codec in ("utf-8", "cp866"):
        try:
            return raw.decode(codec)
        except UnicodeDecodeError:
            continue
    return one.filename


def inside(who, ident: str) -> dict | None:
    """What is in an archive: {"files": [{n, name, size, locked}], "all"}, None for no such archive."""
    record = _archive(who, ident)
    if record is None:
        return None
    try:
        with zipfile.ZipFile(record["path"]) as zf:
            files = _inner(zf)
            said = [{"n": n, "name": _name_of(one), "size": one.file_size, "locked": bool(one.flag_bits & 1)}
                    for n, one in enumerate(files[:MOST_LISTED])]
            # What lies loose comes first, then each folder whole.
            said.sort(key=lambda f: ("/" in f["name"], f["name"].rpartition("/")[0].casefold(), f["name"].casefold()))
            return {"all": len(files), "files": said}
    except (zipfile.BadZipFile, OSError):
        return {"all": 0, "files": [], "said": "This ZIP file is damaged and could not be opened. Ask whoever sent it to send it again."}


def _one(record: dict, n: int) -> tuple[str, bytes] | None:
    with zipfile.ZipFile(record["path"]) as zf:
        files = _inner(zf)
        if not 0 <= n < len(files) or files[n].flag_bits & 1 or files[n].file_size > MOST_ONE:
            return None
        with zf.open(files[n]) as fh:
            return _name_of(files[n]), fh.read(MOST_ONE + 1)[:MOST_ONE]


def inside_words(who, ident: str, n: int) -> dict | None:
    """One file of an archive to read in the page: {"words", "plain", "picture", "more"}."""
    from . import attachments, uploads

    record = _archive(who, ident)
    try:
        got = _one(record, n) if record is not None else None
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError):
        got = None
    if got is None:
        return None
    name, data = got
    ending = os.path.splitext(name)[1].lower()
    if ending in _PICTURES:
        return {"words": "", "plain": False, "picture": True, "more": False}
    try:
        _ext, _media, kind = attachments.classify(os.path.basename(name), data)
    except attachments.AttachmentError:
        # A program, which nothing here reads.
        return {"words": "", "plain": False, "picture": False, "more": False}
    if kind in ("text", "code"):
        from . import kept_files

        words, plain = kept_files.decoded(data) or data.decode("utf-8-sig", "replace"), True
    else:
        with tempfile.TemporaryDirectory(prefix="rouh-zip-") as folder:
            path = os.path.join(folder, "file" + ending)
            with open(path, "wb") as fh:
                fh.write(data)
            words, plain = uploads.words_in(path, name=os.path.basename(name)) or "", False
    return {"words": words[:LOOK_MOST], "plain": plain, "picture": False, "more": len(words) > LOOK_MOST}


def inside_file(who, ident: str, n: int) -> tuple[str, str, bytes] | None:
    """(its name, its kind when a browser may show it, its bytes) of one file of an archive."""
    record = _archive(who, ident)
    try:
        got = _one(record, n) if record is not None else None
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError):
        got = None
    if got is None:
        return None
    return os.path.basename(got[0]), _PICTURES.get(os.path.splitext(got[0])[1].lower(), ""), got[1]


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One the page works used, as it saw it: counted, nothing else. False for one not known, or switched off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:40]
    if switch == "quote_open":
        evolution.used("quote_open", "opened", who=who, detail=detail)
    elif switch == "cell_open":
        evolution.used("cell_open", "opened", who=who, detail=detail)
    elif switch == "zip_look":
        evolution.used("zip_look", "opened", who=who, detail=detail)
    elif switch == "look_place":
        evolution.used("look_place", "returned", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "grid", "inside", "inside_file", "inside_words", "on", "quotes", "used"]
