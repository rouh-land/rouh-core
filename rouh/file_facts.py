"""What a file the person attached has in it that its words do not say (night 89, 1 January 2027).

Five genes, each with its own switch. The chip over the message box says a short line, and Rouh is told the
same with the file, so that it does not answer from half of one:

- `locked_file`: the file is locked with a password. Nothing of it can be read, and a locked PDF would make
  the model's company refuse every message of the chat, so Rouh is told instead of sent it.
- `long_file`: its words are more than go with a message (`attachments.TEXT_LIMIT`), so how much goes is
  said, and Rouh reads the rest when it is asked about (`rest_of`, the tool `read_attached_file`).
- `word_marks`: a Word file's comments, and the changes in it nobody has accepted yet.
- `sheet_faults`: an Excel file's cells that show an error, and its hidden sheets.
- `photo_when`: when a photo was taken, and where when the phone wrote it down.

They are read by a process of their own (``python -m rouh.file_facts <file> <name>``), like a file's words
(`rouh/extracting.py`), and kept beside the file as `.facts.json`. No model is asked.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import zipfile

log = logging.getLogger("rouh.file_facts")

SWITCHES = ("locked_file", "long_file", "word_marks", "sheet_faults", "photo_when")
FACTS = ".facts.json"
SECONDS = 40
#: The most comments and changes, and the most cells, told.
MOST_MARKS = 60
MOST_CELLS = 40
MOST_SAID = 9000
#: How much of a file one look at the rest of it gives.
PART = 20_000

WORD = (".docx", ".docm", ".dotx")
EXCEL = (".xlsx", ".xlsm")
SLIDES = (".pptx", ".pptm", ".ppsx")
PHOTOS = (".jpg", ".jpeg", ".heic", ".heif", ".png", ".webp", ".avif", ".tif", ".tiff")
OLD = (".doc", ".dot", ".xls", ".xlt", ".ppt", ".pps", ".pot")
APPLE = (".pages", ".numbers", ".key")


def on(name: str) -> bool:
    try:
        from django.apps import apps

        if not apps.ready:
            return False
        from . import switches

        return switches.on(name)
    except Exception:  # noqa: BLE001 - a file is attached either way
        return False


# --- read in a process of its own ----------------------------------------------------------------


def _is_locked(path: str, ending: str) -> bool:
    from .old_files import MAGIC, Locked, Ole

    with open(path, "rb") as fh:
        head = fh.read(8)
    if head[:5] == b"%PDF-" or ending == ".pdf":
        from pypdf import PdfReader

        logging.getLogger("pypdf").setLevel(logging.CRITICAL)
        reader = PdfReader(path)
        return bool(reader.is_encrypted) and not reader.decrypt("")
    if head == MAGIC:
        with open(path, "rb") as fh:
            ole = Ole(fh.read())
        if ole.has("EncryptedPackage") or ole.has("EncryptionInfo"):
            return True
        if ending in OLD:
            from . import extracting, old_files

            read = (old_files.read_doc if ending in (".doc", ".dot") else
                    old_files.read_xls if ending in (".xls", ".xlt") else old_files.read_ppt)
            try:
                read(path, extracting._Out(2000))
            except Locked:
                return True
            except Exception:  # noqa: BLE001 - full, or strange: not locked
                return False
        return False
    if head[:4] == b"PK\x03\x04":
        with zipfile.ZipFile(path) as zf:
            if ending in APPLE:
                from . import apple_files

                return apple_files.locked(zf)
            if ending == ".epub":
                return "META-INF/rights.xml" in zf.namelist()
            inside = [one for one in zf.infolist() if not one.is_dir()]
            return bool(inside) and all(one.flag_bits & 1 for one in inside)
    return False


def _word_marks(path: str) -> dict:
    """{"comments": [(who, when, about, said)], "added": [(who, words)], "removed": [(who, words)]}"""
    from .extracting import _attr, _stream

    comments: dict[str, dict] = {}
    about: dict[str, list[str]] = {}
    changes: list[dict] = []
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        if "word/comments.xml" in names:
            for event, name, elem in _stream(zf, "word/comments.xml"):
                if event == "end" and name == "comment":
                    said = " ".join("".join((e.text or "") if _name(e) == "t" else " " if _name(e) == "p" else ""
                                            for e in elem.iter()).split())
                    comments[_attr(elem, "id")] = {"who": _attr(elem, "author"), "when": _attr(elem, "date")[:10], "said": said}
                    elem.clear()
        if "word/document.xml" not in names:
            return {}
        open_now: set[str] = set()
        inside: list[dict] = []
        for event, name, elem in _stream(zf, "word/document.xml"):
            if event == "start":
                if name in ("ins", "del", "moveFrom", "moveTo"):
                    inside.append({"how": "removed" if name in ("del", "moveFrom") else "added",
                                   "who": _attr(elem, "author"), "words": []})
                continue
            if name == "commentRangeStart":
                open_now.add(_attr(elem, "id"))
            elif name == "commentRangeEnd":
                open_now.discard(_attr(elem, "id"))
            elif name in ("t", "delText"):
                for ident in open_now:
                    about.setdefault(ident, []).append(elem.text or "")
                if inside:
                    inside[-1]["words"].append(elem.text or "")
            elif name in ("ins", "del", "moveFrom", "moveTo") and inside:
                one = inside.pop()
                words = "".join(one["words"])
                if not words.strip():
                    continue
                last = changes[-1] if changes else None
                # One change typed in several goes is one change.
                if last and last["how"] == one["how"] and last["who"] == one["who"] and not last["over"]:
                    last["words"] += words
                else:
                    changes.append({"how": one["how"], "who": one["who"], "words": words, "over": False})
            elif name == "r" and not inside and changes and any(_name(e) == "t" and (e.text or "").strip() for e in elem):
                changes[-1]["over"] = True
            elif name == "p" and changes:
                changes[-1]["over"] = True
                if len(elem):
                    elem.clear()
    out = {}
    if comments:
        out["comments"] = [[c["who"][:60], c["when"], " ".join("".join(about.get(i, [])).split())[:200], c["said"][:600]]
                           for i, c in list(comments.items())[:MOST_MARKS]]
        out["comments_all"] = len(comments)
    if changes:
        out["changes"] = [[c["how"], c["who"][:60], " ".join(c["words"].split())[:400]] for c in changes[:MOST_MARKS]]
        out["changes_all"] = len(changes)
    return out


def _name(elem) -> str:
    return elem.tag.rsplit("}", 1)[-1] if isinstance(elem.tag, str) else ""


def _sheet_faults(path: str) -> dict:
    from .extracting import _rel_id, _rels, _sheets, _stream

    errors, all_errors, hidden = [], 0, []
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        sheets = _sheets(zf, names)
        if "xl/workbook.xml" in names:
            rels = _rels(zf, "xl/workbook.xml")
            for event, name, elem in _stream(zf, "xl/workbook.xml"):
                if event == "end" and name == "sheet" and elem.get("state") in ("hidden", "veryHidden") \
                        and "worksheet" in rels.get(_rel_id(elem), ""):
                    hidden.append(elem.get("name") or "")
        for title, part in sheets:
            if part not in names:
                continue
            value = ""
            for event, name, elem in _stream(zf, part):
                if event != "end":
                    continue
                if name == "v":
                    value = elem.text or ""
                elif name == "c":
                    if elem.get("t") == "e":
                        all_errors += 1
                        if len(errors) < MOST_CELLS:
                            errors.append([title[:60], elem.get("r") or "", value[:12]])
                    value = ""
                    elem.clear()
                elif name == "row":
                    elem.clear()
    out = {}
    if all_errors:
        out.update(errors=errors, errors_all=all_errors)
    if hidden:
        out["hidden"] = [h[:60] for h in hidden[:MOST_CELLS]]
    return out


def _degrees(value, half) -> float | None:
    try:
        d, m, s = (float(x) for x in value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    got = d + m / 60 + s / 3600
    if not got == got or abs(got) > 180:
        return None
    return round(-got if str(half).strip("\x00").upper() in ("S", "W") else got, 5)


def _photo(path: str) -> dict:
    from PIL import Image

    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    with Image.open(path) as img:
        exif = img.getexif()
        inside, gps = exif.get_ifd(0x8769), exif.get_ifd(0x8825)
    out = {}
    when = re.match(r"(\d{4}):(\d\d):(\d\d)[ T](\d\d):(\d\d)", str(inside.get(0x9003) or ""))
    if when and when[1] > "1900" and "01" <= when[2] <= "12" and "01" <= when[3] <= "31":
        out["when"] = f"{when[1]}-{when[2]}-{when[3]} {when[4]}:{when[5]}"
        zone = str(inside.get(0x9011) or "").strip("\x00 ")
        if re.fullmatch(r"[+-]\d\d:\d\d", zone):
            out["zone"] = zone
    if gps:
        north, east = _degrees(gps.get(2), gps.get(1)), _degrees(gps.get(4), gps.get(3))
        if north is not None and east is not None and (north or east):
            out["where"] = [north, east]
    camera = " ".join(str(exif.get(0x0110) or "").replace("\x00", "").split())[:60]
    if out and camera:
        out["camera"] = camera
    return out


def read(path: str, name: str) -> dict:
    """Everything worth saying of one file. What cannot be read is left out, never an error."""
    ending = os.path.splitext(name)[1].lower()
    out: dict = {}
    try:
        if _is_locked(path, ending):
            return {"locked": True}
    except Exception:  # noqa: BLE001
        pass
    for endings, key, look in ((WORD, "marks", _word_marks), (EXCEL, "sheet", _sheet_faults), (PHOTOS, "photo", _photo)):
        if ending in endings:
            try:
                got = look(path)
            except Exception:  # noqa: BLE001
                got = {}
            if got:
                out[key] = got
    from . import file_signs

    # Night 90's five: a long PDF, a photo nobody can read, numbers kept as text, blanks, a form.
    out.update(file_signs.read(path, ending))
    return out


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) < 2:
        print("usage: python -m rouh.file_facts <file> <its name>", file=sys.stderr)
        return 2
    from .extracting import _hold_back

    _hold_back()
    sys.stdout.write(json.dumps(read(args[0], args[1])))
    return 0


# --- kept beside the file ------------------------------------------------------------------------


def looked_at(name: str) -> bool:
    """Whether there is anything to look for in a file called this, with the switches as they are."""
    from . import file_signs

    ending = os.path.splitext(name or "")[1].lower()
    return (on("locked_file") and ending in (".pdf", ".zip", ".epub", *WORD, *EXCEL, *SLIDES, *OLD, *APPLE)
            or ending in WORD and on("word_marks") or ending in EXCEL and on("sheet_faults")
            or ending in PHOTOS and on("photo_when") or file_signs.looked_at(ending, on))


def by_pages(record: dict) -> bool:
    """Whether this PDF is so long that its words are read, so a message waits for them (big_pdf)."""
    return record.get("kind") == "pdf" and on("big_pdf") and bool((kept(record) or {}).get("pdf", {}).get("pages"))


def first_pages(record: dict) -> bytes | None:
    """What goes in place of a PDF too long to send whole (`file_signs.first_pages`), None for any other."""
    if record.get("kind") != "pdf" or not on("big_pdf"):
        return None
    from . import file_signs

    return file_signs.first_pages(kept(record) or {}, _side(record))


def _path(record: dict) -> tuple[str, str]:
    """The file as it came: an iPhone photo is kept as another format, and as itself beside it."""
    from . import attachments

    came = record.get("converted_from")
    path, name = str(record.get("path") or ""), str(record.get("name") or "")
    if isinstance(came, dict) and came.get("name"):
        side = _side(record)
        ending = os.path.splitext(str(came["name"]))[1].lower()
        first = os.path.join(side, attachments.ORIGINAL + ending) if side else ""
        if first and os.path.isfile(first):
            return first, str(came["name"])
    return path, name


def _side(record: dict) -> str:
    from . import uploads

    return uploads._store()._own_folder(record) or ""


def keep(record: dict, seconds: float = SECONDS) -> dict:
    """What there is to say of a file, read once and kept beside it. {} when it takes longer than `seconds`."""
    got = kept(record)
    if got is not None:
        return got
    path, name = _path(record)
    if not looked_at(name) or not os.path.isfile(path):
        return {}
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", "TMPDIR") if key in os.environ}
    env.update(PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    try:
        done = subprocess.run([sys.executable, "-m", "rouh.file_facts", path, name], env=env, capture_output=True,
                              cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), timeout=seconds, check=False)
        facts = json.loads(done.stdout.decode("utf-8") or "{}") if done.returncode == 0 else {}
    except (subprocess.TimeoutExpired, OSError, ValueError):
        log.warning("what %s has in it could not be looked at", name)
        return {}
    side = _side(record)
    if side and isinstance(facts, dict):
        try:
            with open(os.path.join(side, FACTS), "w", encoding="utf-8") as fh:
                json.dump(facts, fh)
        except OSError:
            log.warning("what %s has in it could not be kept beside it", name)
        if on("big_pdf"):
            from . import file_signs

            file_signs.keep_first(record, facts, side)
    return facts if isinstance(facts, dict) else {}


def kept(record: dict) -> dict | None:
    side = _side(record)
    try:
        with open(os.path.join(side, FACTS), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return None


# --- said ------------------------------------------------------------------------------------------


_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
           "December")


def _taken(photo: dict) -> str:
    when = str(photo.get("when") or "")
    if not when:
        return ""
    return f"{int(when[8:10])} {_MONTHS[int(when[5:7]) - 1]} {when[:4]} at {when[11:]}"


def _many(n: int, one: str, more: str = "") -> str:
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def _marks_line(marks: dict) -> str:
    parts = []
    if marks.get("comments_all"):
        parts.append(_many(marks["comments_all"], "comment"))
    if marks.get("changes_all"):
        parts.append(_many(marks["changes_all"], "change") + " nobody has accepted yet")
    return " and ".join(parts)


def _sheet_line(sheet: dict) -> str:
    parts = []
    if sheet.get("errors_all"):
        seen = list(dict.fromkeys(e[2] for e in sheet.get("errors", []) if e[2]))[:3]
        parts.append(_many(sheet["errors_all"], "cell") + (" shows an error" if sheet["errors_all"] == 1 else " show an error")
                     + (f" ({', '.join(seen)})" if seen else ""))
    if sheet.get("hidden"):
        parts.append(_many(len(sheet["hidden"]), "hidden sheet"))
    return " and ".join(parts)


def lines(record: dict, facts: dict, words: str | None) -> list[dict]:
    """What the chip says: {switch, line, bad} for each thing, in the order of what matters."""
    from .attachments import TEXT_LIMIT

    out = []
    if facts.get("locked"):
        if on("locked_file"):
            out.append({"switch": "locked_file", "bad": True,
                        "line": "Locked with a password, so Rouh cannot read it. Save a copy with no password."})
        return out
    if facts.get("marks") and on("word_marks"):
        out.append({"switch": "word_marks", "bad": False, "line": "Has " + _marks_line(facts["marks"]) + "."})
    if facts.get("sheet") and on("sheet_faults"):
        line = _sheet_line(facts["sheet"])
        out.append({"switch": "sheet_faults", "bad": False, "line": line[:1].upper() + line[1:] + "."})
    photo = facts.get("photo") or {}
    if on("photo_when") and photo.get("when"):
        out.append({"switch": "photo_when", "bad": False,
                    "line": "Taken " + _taken(photo) + ("; the place is in it too." if photo.get("where") else ".")})
    if words and len(words) > TEXT_LIMIT and record.get("kind") != "pdf" and on("long_file"):
        out.append({"switch": "long_file", "bad": False,
                    "line": f"The first {max(1, round(100 * TEXT_LIMIT / len(words)))}% goes with your message; Rouh "
                            "reads on when you ask about the rest."})
    from . import file_parts, file_signs

    out += file_signs.lines(facts, on)
    if on("new_version"):
        line = file_parts.since_line(file_parts.since_kept(record))
        if line:
            out.insert(0, {"switch": "new_version", "bad": False, "line": line})
    return out


def for_chip(record: dict) -> list[dict]:
    from . import uploads

    words = None
    if record.get("kind") != "image":
        words = uploads._store().words(record)
    facts = keep(record)
    if on("new_version"):
        from . import file_parts

        file_parts.since(record)
    return lines(record, facts, words)


def told(record: dict, words: str | None = None) -> str:
    """What the model is told with the file, or "". Only what is kept: nothing is read on a request."""
    from .attachments import TEXT_LIMIT

    facts = kept(record) or {}
    name = record.get("name") or "the file"
    if facts.get("locked"):
        return (f"Attached file {name} is locked with a password, so nobody here can read it and it is not sent. Say so plainly. "
                "The person can open it on their own device, save a copy with no password and attach that. Never ask for the password."
                ) if on("locked_file") else ""
    out = []
    marks = facts.get("marks")
    if marks and on("word_marks"):
        said = [f"{name} has {_marks_line(marks)}. The words above have the added words in them and not the removed ones."]
        for who, when, about, words_of in marks.get("comments", []):
            said.append(f"- Comment by {who or 'somebody'}{' on ' + when if when else ''}"
                        + (f', on "{about}"' if about else "") + f": {words_of}")
        for how, who, text in marks.get("changes", []):
            said.append(f"- {'Added' if how == 'added' else 'Removed'} by {who or 'somebody'}: \"{text}\"")
        out.append("\n".join(said))
    sheet = facts.get("sheet")
    if sheet and on("sheet_faults"):
        said = [f"In {name}: {_sheet_line(sheet)}."]
        if sheet.get("errors"):
            said.append("Cells that show an error: " + "; ".join(f"{t}!{r} {v}" for t, r, v in sheet["errors"])
                        + (" and more." if sheet.get("errors_all", 0) > len(sheet["errors"]) else "."))
        if sheet.get("hidden"):
            said.append("Sheets hidden in Excel, which the person may not know are there: " + ", ".join(sheet["hidden"]) + ".")
        out.append(" ".join(said))
    photo = facts.get("photo") or {}
    if photo and on("photo_when"):
        said = []
        if photo.get("when"):
            said.append(f"taken {_taken(photo)}" + (f" (clock {photo['zone']})" if photo.get("zone") else ", by the camera's own clock"))
        if photo.get("where"):
            said.append("at {} north, {} east".format(*photo["where"]))
        if photo.get("camera"):
            said.append(f"with {photo['camera']}")
        if said:
            out.append(f"The photo {name} says of itself that it was " + ", ".join(said) + ".")
    if words and len(words) > TEXT_LIMIT and on("long_file"):
        out.append(f"{name} is {len(words):,} letters long and the first {TEXT_LIMIT:,} are above. Read the rest with "
                   f"read_attached_file (file \"{record.get('id')}\", and from or find) before you answer about it.")
    from . import file_parts, file_signs

    out += file_signs.told(str(name), str(record.get("id") or ""), facts, on)
    if on("new_version"):
        out.append(file_parts.since_told(str(name), file_parts.since_kept(record)))
    return "\n\n".join(o for o in out if o)[:MOST_SAID]


def add(blocks: list[dict], record: dict, words: str | None = None) -> list[dict]:
    """A file's blocks for the model, with what its words do not say after them; a locked file is only the sentence."""
    try:
        said = told(record, words)
        if not said:
            return blocks
        if (kept(record) or {}).get("locked"):
            return [{"type": "text", "text": said}]
        return [*blocks, {"type": "text", "text": said}]
    except Exception:  # noqa: BLE001 - the file is sent as it always was
        log.exception("what %s has in it could not be told", record.get("name"))
        return blocks


def given(records, who) -> None:
    """These files went with a message: each gene that read or said something of one is counted, never a name."""
    from . import evolution, file_parts, file_signs, kept_files, more_files, uploads

    for record in records or []:
        try:
            words = uploads._store().words(record) if record.get("kind") not in ("image", "pdf") else None
            if words and words.strip():
                more_files.count(record, who)
            kept_files.count(record, words, kept(record) or {}, who)
            if on("new_version"):
                # Against the one given before, when this is the same file again, so Rouh is told with the message.
                file_parts.since(record)
            for one in lines(record, kept(record) or {}, words):
                switch = one["switch"]
                detail = os.path.splitext(str(record.get("name") or ""))[1].lower()
                if switch == "locked_file":
                    evolution.used("locked_file", "said", who=who, detail=detail)
                elif switch == "long_file":
                    evolution.used("long_file", "said", who=who, detail=detail)
                elif switch == "word_marks":
                    evolution.used("word_marks", "said", who=who, detail=detail)
                elif switch == "sheet_faults":
                    evolution.used("sheet_faults", "said", who=who, detail=detail)
                elif switch == "photo_when":
                    evolution.used("photo_when", "said", who=who, detail=detail)
                elif switch == "new_version":
                    evolution.used("new_version", "compared", who=who, detail=detail)
                else:
                    file_signs.count(switch, detail, who)
        except Exception:  # noqa: BLE001 - counting is never in the way of a message
            log.exception("a file's genes could not be counted")


# --- the rest of a long file --------------------------------------------------------------------

TOOL = "read_attached_file"
DESCRIPTION = (
    "More of a file the person attached in this chat than came with their message: a long document, sheet, book or "
    "email is cut after its first part, and this reads on. Give file as its name or id. Give from as the letter to "
    f"start at (the first part ends at 40000) to read the next {PART:,} letters, page for one page of a PDF, or find to get every place some words "
    "appear, with what is around them. Use it before you answer about any part you have not read, and never say a "
    "file was cut off without reading on.")
SCHEMA = {"type": "object", "properties": {
    "file": {"type": "string", "description": "The file's name, or its id."},
    "from": {"type": "integer", "description": "The letter to start reading at, counted from 0."},
    "page": {"type": "integer", "description": "For a PDF: the page to read from."},
    "find": {"type": "string", "description": "Words to look for in the whole file."}}, "required": ["file"]}


def rest_of(words: str, name: str, start: int | None, find: str) -> str:
    """One part of a file's words, or the places `find` is at."""
    total = len(words)
    find = " ".join(str(find or "").split())
    if find:
        places = [m.start() for m in re.finditer(re.escape(find).replace(r"\ ", r"\s+"), words, re.I)]
        if not places:
            return f"\"{find}\" is nowhere in {name}, in all of its {total:,} letters. Try a shorter or another word."
        out, last = [f"\"{find}\" is in {name} in {_many(len(places), 'place')}, of {total:,} letters:"], -1
        for at in places:
            if at < last:
                continue
            a, b = max(0, at - 300), min(total, at + 500)
            page = words.rfind("[Page ", 0, at + 1)
            on_page = re.match(r"\[Page (\d+)\]", words[page:page + 14]) if page >= 0 else None
            out.append(f"[from letter {a:,}{f', page {on_page[1]}' if on_page else ''}]\n{words[a:b].strip()}")
            last = b
            if len(out) > 12 or sum(map(len, out)) > PART:
                out.append("There are more: ask with a longer piece of words, or read from a letter.")
                break
        return "\n\n".join(out)
    start = max(0, int(start or 0))
    if start >= total:
        return f"{name} ends at letter {total:,}."
    end = min(total, start + PART)
    return (f"{name}, letters {start:,} to {end:,} of {total:,}"
            + (f" (read on from {end})" if end < total else " (the end of the file)") + f":\n\n{words[start:end]}")


__all__ = ["DESCRIPTION", "FACTS", "SCHEMA", "SWITCHES", "TOOL", "add", "for_chip", "given", "keep", "kept", "lines", "on",
           "read", "rest_of", "told"]

if __name__ == "__main__":
    raise SystemExit(main())
