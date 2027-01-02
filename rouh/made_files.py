"""Files Rouh makes in a chat when it is asked, and the rest of a long one read (night 89, 1 January 2027).

Six tools of the chats, each a gene with a switch of its own:

- `word_file`, `make_word_file`: a Word file from Markdown (`rouh/office_files.py`).
- `excel_file`, `make_excel_file`: an Excel file whose formulas work.
- `slides_file`, `make_slides_file`: a PowerPoint file with notes.
- `qr_code`, `make_qr_code`: a QR code for a link, words, a Wi-Fi network or a contact.
- `form_fill`, `fill_pdf_form`: the fields of a PDF form, and the form filled in as a new file (`rouh/pdf_forms.py`).
- `long_file`, `read_attached_file`: more of a file than came with its message (`rouh/file_facts.py`).

And five of the night after (`rouh/files_worked.py`), which work on a file the person gave, theirs left as it was:

- `table_ask`, `ask_table`: a question about a whole table, worked out (`rouh/table_ask.py`).
- `word_edit`, `change_word_file`; `excel_edit`, `change_excel_file`; `pdf_arrange`, `arrange_pdf`; `picture_change`,
  `convert_picture`: the file changed and given back as a new one (`rouh/changed_files.py`).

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
    # Night 90 (`rouh/files_worked.py`).
    "table_ask": "Ask about a big table, and the answer is worked out",
    "word_edit": "Rouh changes your own Word or PowerPoint file",
    "excel_edit": "Rouh changes your own Excel file",
    "pdf_arrange": "Join, split and turn the pages of PDFs",
    "picture_change": "A picture made the size and kind a website asks for",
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
    {"name": "ask_table", "switch": "table_ask", "brief": "Work out an answer from every row of a table the person attached",
     "description": (
         "An Excel or CSV file the person attached, asked as a database, so a total, a count, an average, the largest or "
         "what is missing comes from every row and is never added up by eye. Use it for any figure from a table of more than "
         "about 20 rows, and for anything that compares or groups. Call it with only file first: you get its tables, columns "
         "and what is in them. Then call it with query, one SELECT for SQLite: names in double quotes, median() works, days "
         "are text such as 2026-05-03 (substr(\"Date\", 1, 7) is the month), and row_number is the row in the sheet. Say in "
         "your answer which rows or how many it came from, and say what a figure is in plain words, "
         "with its cell in brackets after it, as in: the total for the year (Costs!C62). A press on that opens the sheet there."),
     "schema": {"type": "object", "properties": {
         "file": _s("The file's name, or its id."), "query": _s("One SELECT. Leave it out to see the tables and columns.")},
         "required": ["file"]}},
    {"name": "change_word_file", "switch": "word_edit", "brief": "Change words in a Word or PowerPoint file the person attached",
     "description": (
         "A Word (.docx) or PowerPoint (.pptx) file of this chat changed as the person asks and given back as a new file, its "
         "look, pictures and layout kept and their own file left as it was. Use it whenever they want their own document "
         "corrected, filled in or updated; never write the whole document again with make_word_file for that. Each change "
         "finds words exactly as they stand in it, inside one paragraph, and puts others in their place (an empty replace takes "
         "them out, and the paragraph with them when nothing else is in it), or adds paragraphs after one. Give enough words to mean one place only, or all: true for every one. Give "
         "all the changes in one call. Change only what was asked, and say what you changed."),
     "schema": {"type": "object", "properties": {
         "file": _s("The file's name, or its id."),
         "changes": {"type": "array", "description": "The changes, in order.", "items": {"type": "object", "properties": {
             "find": _s("The words to change, as they stand in the file."), "replace": _s("What to put there. Empty takes them out."),
             "all": {"type": "boolean", "description": "Every place these words are in."},
             "after": _s("Instead of find: words of the paragraph to add after."), "add": _s("With after: what to add, a line for each paragraph.")}}}},
         "required": ["file", "changes"]}},
    {"name": "change_excel_file", "switch": "excel_edit", "brief": "Change cells or add rows in an Excel file the person attached",
     "description": (
         "An Excel file (.xlsx) of this chat changed as the person asks and given back as a new file: its formulas, colours and "
         "other sheets kept, and their own file left as it was. Use it whenever they want their own sheet updated; never make it "
         "again with make_excel_file for that. cells changes single cells. rows adds rows after the last one and above the total, "
         "in the look of the row before, with that row's formulas carried on where you give nothing. Give numbers as numbers, "
         "days as 2026-05-03 and formulas as =SUM(B2:B9). You are told which results came out different: say the ones that matter, in plain words with the cell in brackets after them."),
     "schema": {"type": "object", "properties": {
         "file": _s("The file's name, or its id."),
         "cells": {"type": "array", "items": {"type": "object", "properties": {
             "sheet": _s("The sheet's name; leave it out when there is one."), "cell": _s("Such as B7."),
             "value": {"type": ["string", "number", "boolean", "null"], "description": "What to put in it; null empties it."}}, "required": ["cell"]}},
         "rows": {"type": "array", "items": {"type": "object", "properties": {
             "sheet": _s("The sheet's name; leave it out when there is one."),
             "rows": {"type": "array", "description": "Each row as {column heading: value}, or as a list of cells in the order of the columns.",
                      "items": {"type": ["object", "array"]}}}, "required": ["rows"]}}},
         "required": ["file"]}},
    {"name": "arrange_pdf", "switch": "pdf_arrange", "brief": "Join, split, reorder or turn the pages of PDFs",
     "description": (
         "New PDFs made of the pages of PDFs in this chat: joined, split, put in order, with pages left out or turned. Use it when "
         "the person asks to merge or combine PDFs, to take some pages out of one, to split one up, or to turn a page that is on "
         "its side. Their own files are left as they were. Each of make is one PDF: the files it is made of in order, and which "
         "pages of each. To leave pages out, give the ones to keep. It works on PDFs only, not on pictures."),
     "schema": {"type": "object", "properties": {
         "make": {"type": "array", "description": "The PDFs to make, at most 20.", "items": {"type": "object", "properties": {
             "name": _s("Its name."),
             "parts": {"type": "array", "items": {"type": "object", "properties": {
                 "file": _s("The PDF's name, or its id."), "pages": _s("Such as 1-3, 7, 4-last or 10-14, 151, in the order wanted. All when left out."),
                 "turn": {"type": "integer", "enum": [90, 180, 270], "description": "Turned this much to the right."}}, "required": ["file"]}}},
             "required": ["parts"]}}},
         "required": ["make"]}},
    {"name": "convert_picture", "switch": "picture_change", "brief": "Resize, crop, turn or convert a picture, exactly",
     "description": (
         "A picture of this chat given back at an exact size, shape, weight or kind, with nothing in it drawn again: for a form "
         "that wants a JPG under 200 KB, a photo of 413 by 531 pixels, an iPhone's HEIC as a JPG, a square, a picture turned the "
         "right way. Where it was taken is never kept in it. Use change_picture instead to change what is in the picture. Give only "
         "what was asked for. With both width and height it is cut to that shape from the middle, never squeezed."),
     "schema": {"type": "object", "properties": {
         "file": _s("The picture's name, or its id."), "format": _s("The kind to save it as.", enum=["jpg", "png", "webp"]),
         "width": {"type": "integer", "description": "In pixels."}, "height": {"type": "integer", "description": "In pixels."},
         "max_kb": {"type": "number", "description": "The most it may weigh, in KB (1 MB is 1000)."},
         "crop": _s("A shape to cut it to, such as 1:1, 4:5 or 16:9."),
         "turn": {"type": "integer", "enum": [90, 180, 270], "description": "Turned this much to the right."}},
         "required": ["file"]}},
]

#: A tool that answers for a second gene as well: a PDF too long to send is read on in (`rouh/file_signs.py`).
ALSO = {file_facts.TOOL: "big_pdf"}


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


_OFFICE = {".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
           ".docm": "application/vnd.ms-word.document.macroEnabled.12",
           ".dotx": "application/vnd.openxmlformats-officedocument.wordprocessingml.template",
           ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
           ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
           ".xlsm": "application/vnd.ms-excel.sheet.macroEnabled.12"}


def _changed_name(name: str, word: str, ending: str = "") -> str:
    base, had = os.path.splitext(str(name))
    base = re.sub(rf" - {word}(?: \d+)?$", "", base)
    return f"{base} - {word}{ending or had}"


def _table(args: dict, store, chat: str) -> tuple[str, None]:
    from . import table_ask, uploads

    record = _file(store, chat, args.get("file"))
    path, name = str(record["path"]), str(record["name"])
    try:
        if os.path.splitext(name)[1].lower() in table_ask.SHEETS:
            return table_ask.said(table_ask.run(path, name, str(args.get("query") or "")), name), None
        uploads.ready([record])
        words = uploads._store().words(record) or ""
        with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8") as fh:
            fh.write(words)
            fh.flush()
            return table_ask.said(table_ask.run(fh.name, "words.md", str(args.get("query") or "")), name), None
    except table_ask.NoTable as exc:
        raise Refused(str(exc)) from None


def _quoted(text: str) -> str:
    return f'"{text}"' if text else "nothing"


def _office(tool: str, args: dict, store, chat: str) -> tuple[str, dict]:
    """A Word, a PowerPoint or an Excel file of theirs changed."""
    from . import changed_files

    record = _file(store, chat, args.get("file"))
    name, ending = str(record["name"]), os.path.splitext(str(record["name"]))[1].lower()
    word = tool == "change_word_file"
    if ending not in ((".docx", ".docm", ".dotx", ".pptx") if word else (".xlsx", ".xlsm")):
        raise Refused(f"{name} is not {'a Word (.docx) or PowerPoint (.pptx)' if word else 'an Excel (.xlsx)'} file, so it cannot be changed in place."
                      + (" An older .doc is saved as .docx from Word first." if ending == ".doc" else " An older .xls is saved as .xlsx from Excel first." if ending == ".xls" else ""))
    with tempfile.TemporaryDirectory(prefix="rouh-change-") as folder:
        try:
            if word:
                said = changed_files.ask("words", {"path": record["path"], "ending": ending, "changes": args.get("changes") or []}, folder)
            else:
                said = changed_files.ask("cells", {"path": record["path"], "changes": args.get("cells") or [], "rows": args.get("rows") or []}, folder)
        except changed_files.Cannot as exc:
            raise Refused(str(exc)) from None
        with open(os.path.join(folder, "0"), "rb") as fh:
            data = fh.read()
    more = ""
    if word:
        more += "Changed: " + "; ".join((f"{_quoted(d['was'])} to {_quoted(d['now'])}" if d["was"] else f"added {_quoted(d['now'])}")
                                        + (f" in {d['times']} places" if d["times"] > 1 else "") for d in said["done"][:40]) + ". "
        if said.get("tracked"):
            more += "It has tracked changes of somebody's in it, which are still there; yours are not tracked. "
    else:
        if said["done"]:
            more += "Changed: " + "; ".join(f"{d['cell']} from {_quoted(d['was'])} to {_quoted(d['now'])}" for d in said["done"][:40]) + ". "
        for a in said["added"]:
            more += f"Added to {a['sheet']}: {'row ' + str(a['first']) if a['rows'] == 1 else 'rows ' + str(a['first']) + ' to ' + str(a['first'] + a['rows'] - 1)}. "
        if said["worked"]:
            more += "These results came out different: " + "; ".join(f"{w['cell']} from {w['was']} to {w['now']}" for w in said["worked"]) + (
                f" and {said['worked_all'] - len(said['worked'])} more" if said["worked_all"] > len(said["worked"]) else "") + ". "
    if said["wrong"]:
        more += "NOT changed: " + "; ".join(said["wrong"][:20]) + ". Call it again on the file you got for these, or say so. "
    return _saved(store, chat, _changed_name(name, "changed"), data, _OFFICE[ending], "word_edit" if word else "excel_edit", more)


def _arranged(args: dict, store, chat: str) -> tuple[str, list[dict]]:
    from . import changed_files

    files = []
    for one in args.get("make") or []:
        if not isinstance(one, dict):
            continue
        parts = []
        for part in one.get("parts") or []:
            record = _file(store, chat, part.get("file"))
            if not str(record["name"]).lower().endswith(".pdf"):
                raise Refused(f"{record['name']} is not a PDF. Only PDFs are joined here.")
            parts.append({"path": record["path"], "name": record["name"], "pages": part.get("pages"), "turn": part.get("turn")})
        if parts:
            files.append({"name": _named(one.get("name") or _changed_name(parts[0]["name"], "arranged")[:-4], ".pdf"), "parts": parts})
    if len(files) > changed_files.MOST_FILES:
        raise Refused(f"At most {changed_files.MOST_FILES} PDFs are made at once.")
    out, records = [], []
    with tempfile.TemporaryDirectory(prefix="rouh-pdfs-") as folder:
        try:
            said = changed_files.ask("pdfs", {"files": files}, folder)["files"]
        except changed_files.Cannot as exc:
            raise Refused(str(exc)) from None
        for n, one in enumerate(said):
            with open(os.path.join(folder, str(n)), "rb") as fh:
                data = fh.read()
            told, record = _saved(store, chat, one["name"], data, "application/pdf", "pdf_arrange",
                                  f"{one['pages']} page{'s' if one['pages'] != 1 else ''}. "
                                  + ("A PDF it is made of was signed, and the signature no longer holds in this one: say so. " if one["signed"] else ""))
            out.append(told)
            records.append(record)
    return "\n".join(out), records


def _converted(args: dict, store, chat: str) -> tuple[str, dict]:
    from . import attachments, changed_files

    record = _file(store, chat, args.get("file"))
    if record.get("kind") != "image":
        raise Refused(f"{record['name']} is not a picture.")
    with tempfile.TemporaryDirectory(prefix="rouh-picture-") as folder:
        try:
            said = changed_files.ask("picture", {"path": record["path"], "want": {k: args.get(k) for k in ("format", "width", "height", "max_kb", "crop", "turn")}}, folder)
        except changed_files.Cannot as exc:
            raise Refused(str(exc)) from None
        with open(os.path.join(folder, "0"), "rb") as fh:
            data = fh.read()
    more = f"It is {said['wide']} by {said['high']} pixels (it was {said['was'][0]} by {said['was'][1]}) and weighs {attachments.human_size(len(data))}. "
    if said["placed"]:
        more += "Where it was taken was in the first one and is not in this. "
    if said["grown"]:
        more += "It is larger than it was, so it will look soft: say so. "
    if said["shrunk"]:
        more += "To be that light it has fewer pixels than before. "
    return _saved(store, chat, _changed_name(str(record["name"]), f"{said['wide']}x{said['high']}", "." + said["kind"]), data,
                  {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[said["kind"]], "picture_change", more)


def run(tool: str, args: dict, *, store, chat: str, who) -> tuple[str, dict | list[dict] | None]:
    """One of the tools: (what the model is told, the file made, several of them or None). Raises Refused."""
    from . import attachments, evolution, file_parts, office_files, uploads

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
            words = file_parts.paged(record) if record.get("kind") == "pdf" else uploads._store().words(record)
            if not words and record.get("kind") in ("text", "code"):
                with open(record["path"], encoding="utf-8", errors="replace") as fh:
                    words = fh.read(8_000_000)
            if not words or not words.strip():
                raise Refused(f"{record['name']} has no words to read on in.")
            start, page = args.get("from"), args.get("page")
            if record.get("kind") == "pdf" and isinstance(page, (int, float)):
                start = words.find(f"[Page {int(page)}]\n")
                if start < 0:
                    raise Refused(f"{record['name']} has no page {int(page)}: it has {len(file_parts.pages(record))}.")
            got = file_facts.rest_of(words, str(record["name"]), int(start) if isinstance(start, (int, float)) else None,
                                     str(args.get("find") or "")), None
            if file_facts.by_pages(record):
                evolution.used("big_pdf", "read", who=who)
            else:
                evolution.used("long_file", "read", who=who)
        elif tool == "ask_table":
            got = _table(args, store, chat)
            if str(args.get("query") or "").strip():
                evolution.used("table_ask", "worked_out", who=who)
        elif tool == "change_word_file":
            got = _office(tool, args, store, chat)
            evolution.used("word_edit", "changed", who=who)
        elif tool == "change_excel_file":
            got = _office(tool, args, store, chat)
            evolution.used("excel_edit", "changed", who=who)
        elif tool == "arrange_pdf":
            got = _arranged(args, store, chat)
            evolution.used("pdf_arrange", "made", who=who)
        elif tool == "convert_picture":
            got = _converted(args, store, chat)
            evolution.used("picture_change", "made", who=who)
        else:
            raise Refused("There is no such tool.")
    except office_files.Refused as exc:
        raise Refused(str(exc)) from None
    except attachments.AttachmentError as exc:
        raise Refused(str(exc)) from None
    return got


__all__ = ["ALSO", "Refused", "TITLES", "TOOLS", "qr", "run"]
