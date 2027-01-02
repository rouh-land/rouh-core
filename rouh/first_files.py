"""Twenty genes for a newcomer's first hour: the files they have, read, asked for and close at hand
(night 89 of the ledger, 1 January 2027).

Built by the nightly feature run, task 94, for the person's guidance: "Improve Rouh so that a new comer has
better experience in hte first hour. Wording, connections, guidance, usefulness, becoming one with rouh etc."
Somebody new starts with what they already have. Five kinds of file Rouh could not open are read
(`rouh/more_files.py`), what is in a file but not in its words is said on it (`rouh/file_facts.py`), and a Word, an
Excel or a PowerPoint file, a QR code and a filled in form are made when asked for (`rouh/made_files.py`). The
last five change how a file gets to Rouh and is looked at, and are here and in the page (app/new_here.js):

- `open_with`: a file on a computer opens with Rouh, installed from Chrome or Edge, straight into the message box.
- `share_files`: a photo or a file is shared to Rouh from an Android phone's Share menu (`rouh/static/sw.js`).
- `mail_links`: a press on an email address on any page starts the email in Rouh.
- `file_again`: @ and a file's name in the message box attaches one given before.
- `file_look`: a Word, Excel, PowerPoint or older file in a chat opens to read there.

The page is told which are on in `#rouhFirstFiles` (`for_page`) and reports each use through
``POST /api/first-files`` (`rouh/web/first_files.py`). No model is asked and nothing is sent anywhere.
"""
from __future__ import annotations

import os
import time
import urllib.parse

from . import file_facts, made_files, more_files

#: Each gene's switch: its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    # Invisible.
    "old_word": ("Word and PowerPoint files from before 2007 are read", ()),
    "old_excel": ("Excel files from before 2007 are read", ()),
    "outlook_mail": ("Emails saved from Outlook are read", ()),
    "ebook_read": ("E-books are read", ()),
    "apple_docs": ("Pages, Numbers and Keynote files are read", ()),
    # Shows up by itself.
    "locked_file": ("A file locked with a password says so", ()),
    "long_file": (made_files.TITLES["long_file"], ()),
    "word_marks": ("Comments and changes in a Word file are read", ()),
    "sheet_faults": ("Errors and hidden sheets in an Excel file are pointed out", ()),
    "photo_when": ("When and where a photo was taken", ()),
    # You ask for it.
    **{name: (made_files.TITLES[name], ()) for name in ("word_file", "excel_file", "slides_file", "qr_code", "form_fill")},
    # Changes how you work.
    "open_with": ("Open a file on your computer with Rouh", ("opened",)),
    "share_files": ("Share a photo or a file to Rouh from your phone", ("shared",)),
    "mail_links": ("Press an email address anywhere, and write it in Rouh", ("opened",)),
    "file_again": ("Type @ to attach a file you gave before", ("attached",)),
    "file_look": ("Read Word, Excel and PowerPoint files inside Rouh", ("opened",)),
}

#: What opens with Rouh from a computer's own menu of a file: each kind and its endings.
_OPENS = {
    "application/pdf": [".pdf"], "text/plain": [".txt"], "text/markdown": [".md"], "text/csv": [".csv"],
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [".xlsx"],
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": [".pptx"],
    "image/png": [".png"], "image/jpeg": [".jpg", ".jpeg"], "image/webp": [".webp"], "image/heic": [".heic"],
    "message/rfc822": [".eml"],
}
#: The same for the kinds a gene of its own reads, while that one is on.
_OPENS_MORE = {
    "old_word": {"application/msword": [".doc"], "application/vnd.ms-powerpoint": [".ppt"]},
    "old_excel": {"application/vnd.ms-excel": [".xls"]},
    "outlook_mail": {"application/vnd.ms-outlook": [".msg"]},
    "ebook_read": {"application/epub+zip": [".epub"]},
    "apple_docs": {"application/vnd.apple.pages": [".pages"], "application/vnd.apple.numbers": [".numbers"],
                   "application/vnd.apple.keynote": [".key"]},
}
#: What Rouh's page shows the words of: these, and what the genes above read.
_LOOKS = (".docx", ".docm", ".dotx", ".xlsx", ".xlsm", ".pptx", ".ppsx", ".odt", ".ods", ".odp", ".rtf", ".eml")
#: The most letters of a file shown at once, and the most files @ offers.
LOOK_MOST, GIVEN_MOST = 200_000, 8


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def for_page(who) -> dict:
    """What `#rouhFirstFiles` tells the page: which are on, whether a file has anything to say, and what opens to read."""
    names = [name for name in GENES if on(who, name)]
    return {"on": names, "facts": any(name in names for name in file_facts.SWITCHES),
            "looks": [*_LOOKS, *(e for name, ends in more_files.KINDS.items() if name in names for e in ends)]}


def own_manifest(who) -> bool:
    return any(on(who, name) for name in ("open_with", "share_files", "mail_links"))


def manifest(who, got: dict) -> dict:
    """The installed app's manifest with what these add: files opened with it, files shared to it, email addresses."""
    if on(who, "open_with"):
        accept = dict(_OPENS)
        for name, more in _OPENS_MORE.items():
            if on(who, name):
                accept.update(more)
        got["file_handlers"] = [{"action": "/?from=file", "accept": accept, "launch_type": "single-client"}]
    if on(who, "share_files"):
        # Words and links arrive the same way as before (`share_into`); a form with files is taken by the page's
        # own worker, so a file is never sent anywhere but where it is attached.
        got["share_target"] = {"action": "/share-in", "method": "POST", "enctype": "multipart/form-data",
                               "params": {"title": "title", "text": "text", "url": "url",
                                          "files": [{"name": "files", "accept": ["image/*", "application/*", "text/*", "audio/*", "video/*"]}]}}
    if on(who, "mail_links"):
        got["protocol_handlers"] = [{"protocol": "mailto", "url": "/share-in?mail=%s"}]
    return got


def mail_words(address: str) -> str:
    """A pressed email address (mailto:...) as the start of a message to Rouh, or ""."""
    address = str(address or "").strip()[:6000]
    if not address.lower().startswith("mailto:"):
        return ""
    who, _, rest = address[7:].partition("?")
    asked = {k.lower(): v for k, v in urllib.parse.parse_qsl(rest.replace("+", "%2B"), keep_blank_values=False)}
    names = [" ".join(n.split()) for n in urllib.parse.unquote(who).split(",")] + [" ".join(n.split()) for n in asked.get("to", "").split(",")]
    names = [n for n in dict.fromkeys(names) if "@" in n and len(n) < 200][:20]
    if not names:
        return ""
    words = "Write an email to " + ", ".join(names)
    copies = " ".join(asked.get("cc", "").split())[:400]
    if copies:
        words += f", with a copy to {copies}"
    subject = " ".join(asked.get("subject", "").split())[:300]
    if subject:
        words += f', subject "{subject}"'
    body = asked.get("body", "").strip()[:2500]
    return words + (f". It starts with:\n{body}\n" if body else ". It should say: ")


def mail_address(who, address: str) -> str:
    """Where `/share-in?mail=` sends the browser: the chat with the email begun in the box."""
    words = mail_words(address) if on(who, "mail_links") else ""
    return "/?by=mail&shared=" + urllib.parse.quote(words, safe="") if words else "/"


# --- a file by its id, for the person it was given by ---------------------------------------------


def _record(who, ident: str) -> dict | None:
    from . import filestore

    row = filestore.row(ident)
    if row is None or who is None or str(row.user_id or "") != str(who.user_id or "") or str(row.org_id or "") != str(who.org_id or ""):
        return None
    return filestore.record_of(row)


def facts(who, ident: str) -> list[dict] | None:
    """What the chip of a file just given says besides its name, or None for no such file of theirs."""
    from . import uploads

    record = _record(who, ident)
    if record is None:
        return None
    file_facts.keep(record)
    if on(who, "long_file") and record.get("kind") not in ("image", "pdf"):
        uploads.ready([record], 20)
    return [{"line": one["line"], "bad": one["bad"]} for one in file_facts.for_chip(record)]


def words(who, ident: str) -> dict | None:
    """The words of a file, to read in the page: {words, more}, or None for no such file, or one with none."""
    from . import uploads

    record = _record(who, ident)
    if record is None or not on(who, "file_look"):
        return None
    # A file Rouh made is not read as it is kept, as one somebody gives is: it is read the first time it is opened.
    if uploads._store().words(record) is None:
        uploads.read_soon(record)
    uploads.ready([record], 30)
    got = uploads._store().words(record)
    if not got or not got.strip():
        file_facts.keep(record)
        said = next((one["line"] for one in file_facts.for_chip(record) if one["bad"]), "")
        return {"words": "", "more": False, "said": said}
    return {"words": got[:LOOK_MOST], "more": len(got) > LOOK_MOST, "said": ""}


def given(who, wanted: str) -> list[dict]:
    """The files of theirs whose name has `wanted` in it, newest first: what @ offers."""
    from .models.files import File

    from .latin import latin

    # A file is kept under its name in Latin letters (`attachments.safe_name`).
    wanted = " ".join(latin(str(wanted or "")).split())[:60]
    rows = File.objects.filter(org_id=who.org_id or "", user_id=who.user_id or "", deleted_at__isnull=True)
    if wanted:
        rows = rows.filter(name__icontains=wanted)
    out, seen = [], set()
    for row in rows.order_by("-created_at")[:60]:
        same = row.sha256 or row.id
        # One given twice is offered once; a picture Rouh drew and a copy it pointed at are not files of theirs.
        if same in seen or (row.meta or {}).get("made") and (row.meta["made"] or {}).get("kind") != "file" or not os.path.isfile(row.path):
            continue
        seen.add(same)
        out.append({"id": row.id, "session": row.session, "name": row.name, "size": row.size, "media_type": row.media_type,
                    "kind": row.kind, "day": time.strftime("%Y-%m-%d", time.localtime(row.created_at))})
        if len(out) >= GIVEN_MOST:
            break
    return out


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the five the page works used, as it saw it: counted, nothing else. False for one not known, an event
    it does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "open_with":
        evolution.used("open_with", "opened", who=who, detail=detail)
    elif switch == "share_files":
        evolution.used("share_files", "shared", who=who, detail=detail)
    elif switch == "mail_links":
        evolution.used("mail_links", "opened", who=who, detail=detail)
    elif switch == "file_again":
        evolution.used("file_again", "attached", who=who, detail=detail)
    elif switch == "file_look":
        evolution.used("file_look", "opened", who=who, detail=detail)
    return True


__all__ = ["GENES", "facts", "for_page", "given", "mail_address", "mail_words", "manifest", "on", "own_manifest", "used", "words"]
