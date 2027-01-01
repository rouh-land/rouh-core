"""Files Rouh makes in a chat when it is asked, and the rest of a long one read (night 89, 1 January 2027).

Six tools of the chats, each a gene with a switch of its own:

- `word_file`, `make_word_file`: a Word file from Markdown (`rouh/office_files.py`).
- `excel_file`, `make_excel_file`: an Excel file whose formulas work.
- `slides_file`, `make_slides_file`: a PowerPoint file with notes.
- `qr_code`, `make_qr_code`: a QR code for a link, words, a Wi-Fi network or a contact.
- `form_fill`, `fill_pdf_form`: the fields of a PDF form, and the form filled in as a new file (`rouh/pdf_forms.py`).
- `long_file`, `read_attached_file`: more of a file than came with its message (`rouh/file_facts.py`).

What is made is kept in the chat it was asked for in and shown under the answer, like a picture Rouh draws. Nothing
is sent anywhere and no model is asked. Every tool is declared always, and says it is switched off while it is.
"""
from __future__ import annotations

import io
import os
import re
import tempfile

from . import file_facts

#: Each switch and its title in Evolution.
TITLES = {
    "word_file": "Ask for a Word file, and get one",
    "excel_file": "Ask for an Excel file, and its sums work",
    "slides_file": "Ask for slides, and get a PowerPoint file",
    "qr_code": "Ask for a QR code",
    "form_fill": "Rouh fills in a PDF form for you",
    "long_file": "A long file is read past its first part",
}


class Refused(Exception):
    """It was not made, with why, in words the model can act on."""


def _s(text: str, **more) -> dict:
    return {"type": "string", "description": text, **more}


TOOLS: list[dict] = [
    {"name": "make_word_file", "switch": "word_file", "brief": "Make a Word file (.docx)",
     "description": (
         "A real Word file (.docx), kept in this chat and shown with your answer to open or download. Use it when the "
         "person asks for a Word file or document, a .docx, or for something to edit or send as a file: a letter, a CV, "
         "a contract, a report, minutes. Give content as Markdown: # headings, lists, tables, **bold**, > quotes, links, "
         "- [ ] boxes to tick, and a line with only \\pagebreak for a new page. Write the whole document in content, "
         "finished, and do not write it out again in your answer: say in a few words that it is there. To change one "
         "you made, make it again whole with the change."),
     "schema": {"type": "object", "properties": {
         "title": _s("The document's title, at its top and as the file's name. A letter shows none: it is the file's name only."),
         "content": _s("The whole document as Markdown, without the title again."),
         "paper": _s("A4 unless the person is where Letter is used.", enum=["A4", "Letter"])},
         "required": ["title", "content"]}},
    {"name": "make_excel_file", "switch": "excel_file", "brief": "Make an Excel file (.xlsx) with working formulas",
     "description": (
         "A real Excel file (.xlsx), kept in this chat and shown with your answer. Use it when the person asks for an "
         "Excel file, a spreadsheet file, an .xlsx, or a table to keep and work in: a budget, a tracker, a price list. "
         "Each sheet is a list of rows and each row a list of cells, the headings first. Write every total, share and "
         "difference as a formula (=SUM(B2:B9), =B2*C2, =Budget!B10), never as a number you worked out, so it follows "
         "when a cell is changed. Give numbers as numbers, money as €1,450 or 1450, dates as 2026-10-01. You are told "
         "if a formula comes to an error: make the file again with it put right."),
     "schema": {"type": "object", "properties": {
         "title": _s("The file's name."),
         "sheets": {"type": "array", "description": "The sheets, in order.", "items": {"type": "object", "properties": {
             "name": _s("The sheet's name."),
             "rows": {"type": "array", "description": "The rows, each a list of cells.",
                      "items": {"type": "array", "items": {"type": ["string", "number", "boolean", "null"]}}}},
             "required": ["rows"]}}},
         "required": ["title", "sheets"]}},
    {"name": "make_slides_file", "switch": "slides_file", "brief": "Make a PowerPoint file (.pptx)",
     "description": (
         "A real PowerPoint file (.pptx), kept in this chat and shown with your answer; Keynote and Google Slides open "
         "it too. Use it when the person asks for slides, a deck, a presentation or a .pptx as a file. The title makes the "
         "first slide. Keep a slide to one thing, said in its title, with at most five short points, and put what is to be "
         "said aloud in notes. A slide with only a title opens a new part."),
     "schema": {"type": "object", "properties": {
         "title": _s("The first slide's title, and the file's name."),
         "subtitle": _s("A line under it, such as who it is for or the day."),
         "slides": {"type": "array", "description": "The slides after the first, in order.", "items": {"type": "object", "properties": {
             "title": _s("What the slide says, as a short sentence."),
             "points": {"type": "array", "items": {"type": "string"}, "description": "Its points. Start one with two spaces to put it under the one before."},
             "table": {"type": "array", "items": {"type": "array", "items": {"type": ["string", "number", "null"]}},
                       "description": "A small table instead of or under the points, its headings first."},
             "notes": _s("What to say, for the speaker only.")}, "required": ["title"]}}},
         "required": ["title", "slides"]}},
    {"name": "make_qr_code", "switch": "qr_code", "brief": "Make a QR code",
     "description": (
         "A QR code as a picture, sharp enough to print, kept in this chat and shown with your answer. Use it when the "
         "person asks for a QR code. Give one of: text (a link or any words), wifi (a phone that scans it joins the "
         "network) or contact (a phone that scans it saves the person). Never make up a password or a number: ask for "
         "what is missing."),
     "schema": {"type": "object", "properties": {
         "text": _s("A link, whole with https://, or any words."),
         "wifi": {"type": "object", "properties": {"name": _s("The network's name."), "password": _s("Its password; leave out if it has none."),
                                                    "hidden": {"type": "boolean"}}, "required": ["name"]},
         "contact": {"type": "object", "properties": {"name": _s("Their name."), "phone": _s("With its country code."), "email": _s("Email."),
                                                       "company": _s("Company."), "website": _s("Website.")}, "required": ["name"]},
         "title": _s("The file's name, such as Guest Wi-Fi.")}}},
    {"name": "fill_pdf_form", "switch": "form_fill", "brief": "List and fill in the fields of a PDF form",
     "description": (
         "A PDF form the person attached in this chat, filled in as a new PDF, with their own left as it was. Call it with "
         "only file first: you get every field, what it asks for and what it takes. Then call it with values: each field's "
         "name and what to put in it (yes or no for a box to tick, one of the choices for a choice). Fill in only what "
         "the person told you or what you know of them for certain, leave the rest empty and say which are left. Never "
         "guess a number, a date or a name, and never sign: a signature is theirs."),
     "schema": {"type": "object", "properties": {
         "file": _s("The PDF's name, or its id."),
         "values": {"type": "object", "description": "Each field's name and what to put in it.",
                    "additionalProperties": {"type": ["string", "number", "boolean", "null"]}}},
         "required": ["file"]}},
    {"name": file_facts.TOOL, "switch": "long_file", "brief": "Read on in a long file the person attached",
     "description": file_facts.DESCRIPTION, "schema": file_facts.SCHEMA},
]


def _named(title, ending: str) -> str:
    name = " ".join(re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(title or "")).split())[:80].strip(" .")
    name = re.sub(r"\.(?:docx?|xlsx?|pptx?|png|pdf)$", "", name, flags=re.I)
    return (name or "From Rouh") + ending


def _file(store, chat: str, wanted: str, ending: str = "") -> dict:
    """A file of this chat by its id, its name or a part of it, newest first. Raises Refused."""
    wanted = str(wanted or "").strip()
    held = [r for r in store.listing(chat) if not ending or str(r.get("name") or "").lower().endswith(ending)]
    for r in reversed(held):
        if wanted in (r.get("id"), r.get("name")):
            return r
    low = wanted.lower()
    for r in reversed(held):
        if low and low in str(r.get("name") or "").lower():
            return r
    if re.fullmatch(r"[\w-]{6,64}", wanted):
        # One given in another chat of theirs and sent in this one too (`file_again`) is this chat's as well.
        found, _missing = store.resolve(chat, [wanted])
        if found and (not ending or str(found[0].get("name") or "").lower().endswith(ending)):
            return found[0]
    names = ", ".join(str(r.get("name")) for r in held[-12:])
    raise Refused(f"There is no such file in this chat. {'It has: ' + names + '.' if names else 'Ask the person to attach it.'}")


def _saved(store, chat: str, name: str, data: bytes, media: str, switch: str, more: str) -> tuple[str, dict]:
    from . import attachments

    record = store.save(chat, name, data, media, made={"kind": "file", "by": "Rouh", "tool": switch})
    link = f"/attachments/{record.get('session_id') or chat}/{record['id']}"
    return (f"The file is made and kept in this chat: {record['name']} (id {record['id']}, "
            f"{attachments.human_size(int(record.get('size') or 0))}). {more}It shows with your answer, to open or download. "
            f"If you name it, give this link: [{record['name']}]({link})."), record


def _escaped(text) -> str:
    return re.sub(r'([\;,:"])', r"\\\1", str(text or "").strip())


def _qr_text(args: dict) -> tuple[str, str]:
    """(what the code holds, what the file is called)."""
    wifi, contact = args.get("wifi"), args.get("contact")
    if isinstance(wifi, dict) and str(wifi.get("name") or "").strip():
        secret = str(wifi.get("password") or "").strip()
        return (f"WIFI:T:{'WPA' if secret else 'nopass'};S:{_escaped(wifi['name'])};" + (f"P:{_escaped(secret)};" if secret else "")
                + ("H:true;" if wifi.get("hidden") else "") + ";"), f"Wi-Fi {wifi['name']}"
    if isinstance(contact, dict) and str(contact.get("name") or "").strip():
        def line(text) -> str:
            return re.sub(r"([\;,])", r"\\\1", " ".join(str(text or "").split()))

        name = line(contact["name"])
        first, _, last = name.rpartition(" ")
        rows = ["BEGIN:VCARD", "VERSION:3.0", f"N:{last};{first};;;", f"FN:{name}"]
        rows += [f"{key}:{line(contact[one])}" for one, key in (("company", "ORG"), ("phone", "TEL;TYPE=CELL"), ("email", "EMAIL"), ("website", "URL"))
                 if str(contact.get(one) or "").strip()]
        return "\r\n".join([*rows, "END:VCARD"]), str(contact["name"])
    text = str(args.get("text") or "").strip()
    if not text:
        raise Refused("Give text (a link or words), wifi or contact.")
    if re.fullmatch(r"(?:www\.)?[\w-]+(?:\.[\w-]+)+(?:/\S*)?", text) and "@" not in text:
        text = "https://" + text
    return text, "QR code"


def qr(text: str) -> bytes:
    """The code as a PNG of about 1,000 dots across, with the empty edge a scanner needs."""
    import segno

    try:
        code = segno.make(text, error="m", micro=False)
    except ValueError:
        raise Refused("That is too long for a QR code. Put it on a page and make a code for its link.") from None
    out = io.BytesIO()
    code.save(out, kind="png", scale=max(4, 1000 // (code.symbol_size()[0])), border=4, dark="#000", light="#fff")
    return out.getvalue()


def _form(args: dict, store, chat: str) -> tuple[str, dict | None]:
    from . import pdf_forms

    record = _file(store, chat, args.get("file"), ".pdf")
    values = args.get("values")
    try:
        if not isinstance(values, dict) or not values:
            fields = pdf_forms.ask(record["path"]).get("fields") or []
            if not fields:
                raise Refused(f"{record['name']} has no fields to fill in: it is a page to print and write on. Say so, and offer to "
                              "write out what goes where.")
            lines = [f"{record['name']} has {len(fields)} fields. Each: its name | what it asks | what it takes | what is in it now."]
            for f in fields:
                takes = f["kind"] + (": " + ", ".join(f["options"][:30]) if f.get("options") else "")
                lines.append(f"- {f['name']} | {f['asks'] or '-'} | {takes} (page {f['page'] or '?'}) | {f['value'] or 'empty'}")
            return "\n".join(lines), None
        with tempfile.TemporaryDirectory(prefix="rouh-form-") as folder:
            into = os.path.join(folder, "filled.pdf")
            said = pdf_forms.ask(record["path"], values, into)
            with open(into, "rb") as fh:
                data = fh.read()
    except pdf_forms.NoForm as exc:
        raise Refused(str(exc)) from None
    more = f"{said['filled']} of its {said['fields']} fields were filled in this time. "
    if said.get("wrong"):
        more += "Not filled in: " + "; ".join(said["wrong"][:20]) + ". "
    if said.get("empty"):
        more += "Still empty: " + ", ".join(said["empty"]) + ". "
    base = re.sub(r"(?: - filled in)?\.pdf$", "", str(record["name"]), flags=re.I)
    return _saved(store, chat, f"{base} - filled in.pdf", data, "application/pdf", "form_fill", more)


def run(tool: str, args: dict, *, store, chat: str, who) -> tuple[str, dict | None]:
    """One of the tools: (what the model is told, the file made or None). Raises Refused."""
    from . import attachments, evolution, office_files, uploads

    args = args if isinstance(args, dict) else {}
    try:
        if tool == "make_word_file":
            data = office_files.word(str(args.get("title") or ""), str(args.get("content") or ""), str(args.get("paper") or "A4"))
            got = _saved(store, chat, _named(args.get("title"), ".docx"), data,
                         "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "word_file", "")
            evolution.used("word_file", "made", who=who)
        elif tool == "make_excel_file":
            data, said = office_files.excel(str(args.get("title") or ""), args.get("sheets") or [])
            more = f"It has {len(said['sheets'])} sheet{'s' if len(said['sheets']) != 1 else ''}, {said['rows']} rows and {said['formulas']} formula{'s' if said['formulas'] != 1 else ''}. "
            if said["faults"]:
                more += "These formulas come to an error, so make it again with them put right: " + ", ".join(said["faults"]) + ". "
            got = _saved(store, chat, _named(args.get("title"), ".xlsx"), data,
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "excel_file", more)
            evolution.used("excel_file", "made", who=who)
        elif tool == "make_slides_file":
            data, said = office_files.slides(str(args.get("title") or ""), args.get("slides") or [], str(args.get("subtitle") or ""))
            more = f"It has {said['slides']} slides. "
            if said["crowded"]:
                more += "Too many words to read from a seat on slide " + ", ".join(map(str, said["crowded"])) + ": split it, or move words to its notes. "
            got = _saved(store, chat, _named(args.get("title"), ".pptx"), data,
                         "application/vnd.openxmlformats-officedocument.presentationml.presentation", "slides_file", more)
            evolution.used("slides_file", "made", who=who)
        elif tool == "make_qr_code":
            text, name = _qr_text(args)
            holds = "the network's name and password" if text.startswith("WIFI:") else "the contact" if text.startswith("BEGIN:") else text[:200]
            got = _saved(store, chat, _named(args.get("title") or name, ".png"), qr(text), "image/png", "qr_code", f"Scanned, it gives {holds}. ")
            evolution.used("qr_code", "made", who=who)
        elif tool == "fill_pdf_form":
            got = _form(args, store, chat)
            if got[1] is not None:
                evolution.used("form_fill", "filled", who=who)
        elif tool == file_facts.TOOL:
            record = _file(store, chat, args.get("file"))
            uploads.ready([record])
            words = uploads._store().words(record)
            if not words and record.get("kind") in ("text", "code"):
                with open(record["path"], encoding="utf-8", errors="replace") as fh:
                    words = fh.read(8_000_000)
            if not words or not words.strip():
                raise Refused(f"{record['name']} has no words to read on in.")
            start = args.get("from")
            got = file_facts.rest_of(words, str(record["name"]), int(start) if isinstance(start, (int, float)) else None,
                                     str(args.get("find") or "")), None
            evolution.used("long_file", "read", who=who)
        else:
            raise Refused("There is no such tool.")
    except office_files.Refused as exc:
        raise Refused(str(exc)) from None
    except attachments.AttachmentError as exc:
        raise Refused(str(exc)) from None
    return got


__all__ = ["Refused", "TITLES", "TOOLS", "qr", "run"]
