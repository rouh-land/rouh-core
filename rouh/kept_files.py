"""Five more things somebody new already has, read as they are (night 90 of the ledger, 2 January 2027).

- `sheet_dates`: a date, a time or a percentage in an Excel file is read the way Excel shows it. Excel keeps
  3 May 2026 as 46145, and that number is what Rouh was given until now.
- `old_letters`: a text or a table saved in the letters of an older Windows or Mac (Cyrillic, Greek, Polish ...) is
  read in them, where every letter outside English came as a question mark.
- `chat_history`: the file ChatGPT or Claude gives somebody of their own chats, read chat by chat, newest first.
- `address_book`: a contacts file (.vcf) and a calendar file (.ics), read as a table without the pictures in them.
- `wallet_pass`: a boarding pass or a ticket kept in Apple Wallet (.pkpass).

They are readers of `rouh/extracting.py`, like `rouh/more_files.py`, which tells the extracting process which are
on. Nothing is sent anywhere and no model is asked.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import quopri
import re
import zipfile

SWITCHES = ("sheet_dates", "old_letters", "chat_history", "address_book", "wallet_pass")

#: The most bytes of one file of chats opened.
MOST_CHATS = 220 * 1024 * 1024
#: How many of somebody's chats are listed by name before the chats themselves.
MOST_NAMES = 400


# --- old_letters -----------------------------------------------------------------------------------

#: The letters of Russian and Bulgarian by how often they come, and the same of Greek: the right table of letters
#: turns the bytes of a text into these, and a wrong one into letters nobody writes.
_OFTEN = {"cp1251": "оаеинтрсвлкдпмзуыягьбчйхжшюцщэфъё", "greek": "αοιετσνηυρπκμλςγδωχθφβξζψάέήίόύώ"}


def _told(switch: str) -> bool:
    from . import more_files

    return more_files.may(switch)


def _fits(text: str, often: str) -> float:
    """How much some text looks like it is written in these letters, small ones above all."""
    letters = [c for c in text if c.isalpha() and ord(c) > 127]
    if not letters:
        return -1.0
    score = 0.0
    for c in letters:
        at = often.find(c.lower())
        score += (1.0 - at / len(often)) if at >= 0 else -1.0
        if c.isupper():
            score -= 0.3
    return score / len(letters)


def decoded(raw: bytes) -> str | None:
    """Text in the letters it was saved in, or None when it is UTF-8 as nearly everything is."""
    if raw.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return raw.decode("utf-32", "replace")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", "replace")
    head = raw[:4000]
    if len(head) > 7 and head.count(0) > len(head) // 4:
        # UTF-16 with nothing at its start to say so: every other byte of plain text is empty.
        return raw.decode("utf-16-le" if head[1::2].count(0) >= head[0::2].count(0) else "utf-16-be", "replace")
    try:
        raw.decode("utf-8")
        return None
    except UnicodeDecodeError as exc:
        # Cut in the middle of a letter, at its very end, is still UTF-8.
        if exc.start >= len(raw) - 3 and exc.start:
            return None
    some = raw[:200_000]
    words = re.findall(rb"[A-Za-z\x80-\xff]{2,}", some)
    # A word of Cyrillic or Greek has no English letter in it; Polish or French words nearly always do.
    other = sum(len(w) for w in words if all(b >= 0x80 for b in w))
    if words and other > sum(map(len, words)) * 0.15:
        best, name = -9.0, "cp1251"
        for codec, often in (("cp1251", "cp1251"), ("koi8-r", "cp1251"), ("cp866", "cp1251"), ("mac_cyrillic", "cp1251"),
                             ("cp1253", "greek")):
            fit = _fits(some.decode(codec, "replace"), _OFTEN[often])
            if fit > best + 0.02:
                best, name = fit, codec
        return raw.decode(name, "replace")
    west, east = some.decode("cp1252", "replace"), some.decode("cp1250", "replace")

    def odd(text: str) -> int:
        # A sign in the middle of a word, such as ¹ or ³, is a letter read from the wrong table.
        return len(re.findall(r"(?<=[^\W\d_])[^\w\s'’.,;:!?()\"/&@+-](?=[^\W\d_])|(?<=[^\W\d_])[¹³¿¼¾ʪº°±£¥�](?=\W|$)", text))

    return raw.decode("cp1250" if odd(east) < odd(west) else "cp1252", "replace")


# --- chat_history ----------------------------------------------------------------------------------


def _when(value) -> dt.datetime | None:
    try:
        if isinstance(value, (int, float)):
            return dt.datetime.fromtimestamp(float(value), dt.timezone.utc)
        if isinstance(value, str) and value:
            got = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
            return got if got.tzinfo else got.replace(tzinfo=dt.timezone.utc)
    except (ValueError, OverflowError, OSError):
        pass
    return None


def _openai(chat: dict) -> list[tuple[str, str]]:
    """The messages of one ChatGPT chat in the order they were read, following the branch last looked at."""
    nodes = chat.get("mapping")
    if not isinstance(nodes, dict):
        return []
    at, path = chat.get("current_node"), []
    while at in nodes and len(path) < 20_000:
        path.append(nodes[at])
        at = (nodes[at] or {}).get("parent")
    if not path:
        path = list(reversed(list(nodes.values())))
    out = []
    for node in reversed(path):
        message = (node or {}).get("message") or {}
        role = (message.get("author") or {}).get("role")
        content = message.get("content") or {}
        if role not in ("user", "assistant") or content.get("content_type") not in (None, "text", "multimodal_text"):
            continue
        words = "\n".join(p for p in content.get("parts") or [] if isinstance(p, str)).strip()
        if words:
            out.append((role, words))
    return out


def _claude(chat: dict) -> list[tuple[str, str]]:
    out = []
    for message in chat.get("chat_messages") or []:
        words = "\n".join(str(b.get("text") or "") for b in message.get("content") or []
                          if isinstance(b, dict) and b.get("type") == "text").strip() or str(message.get("text") or "").strip()
        if words:
            out.append(("user" if message.get("sender") == "human" else "assistant", words))
    return out


def _each(text: str):
    """The chats of a file one at a time, so a year of them is never held in memory twice."""
    read = json.JSONDecoder()
    at = text.find("[")
    if at < 0:
        return
    at += 1
    while at < len(text):
        while at < len(text) and text[at] in " \r\n\t,﻿":
            at += 1
        if at >= len(text) or text[at] == "]":
            return
        one, at = read.raw_decode(text, at)
        if isinstance(one, dict):
            yield one


def whose_chats(head: str) -> str:
    """"ChatGPT" or "Claude" for the beginning of a file of chats, or ""."""
    if not re.match(r"\s*﻿?\s*\[\s*\{", head):
        return ""
    if '"chat_messages"' in head and '"uuid"' in head:
        return "Claude"
    return "ChatGPT" if '"mapping"' in head and '"title"' in head else ""


def _chats(texts, out) -> bool:
    chats, whose = [], ""
    for text in texts:
        whose = whose or whose_chats(text[:200_000])
        if not whose:
            return False
        for one in _each(text):
            said = _claude(one) if "chat_messages" in one else _openai(one)
            if not said:
                continue
            when = _when(one.get("update_time") or one.get("updated_at") or one.get("create_time") or one.get("created_at"))
            title = " ".join(str(one.get("title") or one.get("name") or "").split())[:120] or "A chat with no name"
            chats.append((when.timestamp() if when else 0.0, when, title, said))
    if not chats:
        return False
    chats.sort(key=lambda c: -c[0])
    days = [c[1] for c in chats if c[1]]
    span = f", from {min(days):%Y-%m-%d} to {max(days):%Y-%m-%d}" if days else ""
    out.block(f"# {len(chats):,} chat{'s' if len(chats) != 1 else ''} with {whose}{span}")
    out.block("The newest is first. Every chat is listed by name, then written out." if len(chats) <= MOST_NAMES else
              f"The newest is first. The {MOST_NAMES} newest are listed by name, then every chat is written out.")
    for _at, when, title, said in chats[:MOST_NAMES]:
        out._add(f"- {when:%Y-%m-%d} {title}\n" if when else f"- {title}\n")
    out._add("\n")
    for _at, when, title, said in chats:
        out.rule()
        out.block(title + (f" ({when:%Y-%m-%d})" if when else ""), "## ")
        for role, words in said:
            out.block(f"**{'They wrote' if role == 'user' else whose}:** {words}")
    return True


_CHATS = re.compile(r"(?:^|/)conversations(?:[-_]\d+)?\.json$", re.I)


def read_archive(path: str, out) -> None:
    """A .zip: the chats in it when it is what ChatGPT or Claude gives of them, and else as any archive is read."""
    from . import inside_files

    with zipfile.ZipFile(path) as zf:
        inside = [one for one in zf.infolist() if _CHATS.search(one.filename) and not one.flag_bits & 1]
        if inside and sum(one.file_size for one in inside) <= MOST_CHATS:
            if _chats((zf.read(one).decode("utf-8", "replace") for one in sorted(inside, key=lambda o: o.filename)), out):
                return
    if inside_files.allowed():
        inside_files.read_zip(path, out)


def read_json(path: str, out) -> None:
    """A .json: somebody's chats when it is that, and else itself."""
    from . import extracting

    if os.path.getsize(path) <= MOST_CHATS and _CHATS.search(os.path.basename(path)):
        with open(path, encoding="utf-8", errors="replace") as fh:
            if _chats([fh.read()], out):
                return
    extracting._plain(path, out)


# --- address_book ----------------------------------------------------------------------------------


def _lines(raw: bytes) -> list[tuple[str, dict[str, str], str]]:
    """Each line of a contacts or calendar file: (its name, what is said of it, its value). A line goes on in the next
    one that begins with a space, or, as old phones write it, after an = at its end."""
    text = decoded(raw) or raw.decode("utf-8-sig", "replace")
    rows: list[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if rows and line[:1] in (" ", "\t"):
            rows[-1] += line[1:]
        elif rows and rows[-1].endswith("=") and "QUOTED-PRINTABLE" in rows[-1].split(":", 1)[0].upper():
            rows[-1] = rows[-1][:-1] + line
        else:
            rows.append(line)
    out = []
    for line in rows:
        head, colon, value = re.match(r'((?:[^":]|"[^"]*")*)(:?)(.*)', line, re.S).groups()
        if not colon:
            continue
        name, *more = re.split(r';(?=(?:[^"]*"[^"]*")*[^"]*$)', head)
        said: dict[str, str] = {}
        for one in more:
            key, equals, what = one.partition("=")
            key, what = (key.upper(), what.strip('"')) if equals else ("ENCODING" if key.upper() in ("QUOTED-PRINTABLE", "BASE64") else "TYPE", key)
            said[key] = (said[key] + "," if key in said else "") + what
        if said.get("ENCODING", "").upper() == "QUOTED-PRINTABLE":
            plain = quopri.decodestring(value.encode("utf-8", "replace"))
            try:
                value = plain.decode(said.get("CHARSET") or "utf-8", "replace")
            except LookupError:
                value = plain.decode("utf-8", "replace")
        out.append((name.rpartition(".")[2].upper(), said, value))
    return out


def _clear(value: str) -> str:
    return " ".join(re.sub(r"\\(.)", lambda m: "\n" if m[1] in "nN" else m[1], value).split())


def _pieces(value: str) -> list[str]:
    return [_clear(p) for p in re.split(r"(?<!\\);", value)]


def _people(rows, out) -> int:
    people, one = [], None
    for name, said, value in rows:
        if name == "BEGIN" and value.strip().upper() == "VCARD":
            one = {"name": "", "phone": [], "email": [], "work": [], "day": "", "where": [], "note": ""}
        elif one is None:
            continue
        elif name == "END":
            one["name"] = one["name"] or " ".join(one["work"][:1]) or next(iter(one["email"]), "")
            people.append(one)
            one = None
        elif name == "FN":
            one["name"] = _clear(value) or one["name"]
        elif name == "N" and not one["name"]:
            part = _pieces(value) + [""] * 5
            one["name"] = " ".join(p for p in (part[3], part[1], part[2], part[0]) if p)
        elif name == "TEL":
            kind = next((k for k in ("cell", "work", "home", "fax") if k in said.get("TYPE", "").lower()), "")
            one["phone"].append(_clear(value.removeprefix("tel:")) + (f" ({'mobile' if kind == 'cell' else kind})" if kind else ""))
        elif name == "EMAIL":
            one["email"].append(_clear(value))
        elif name in ("ORG", "TITLE"):
            words = ", ".join(p for p in _pieces(value) if p)
            if words:
                one["work"].append(words)
        elif name == "BDAY":
            one["day"] = re.sub(r"^(\d{4})(\d\d)(\d\d).*", r"\1-\2-\3", _clear(value))[:10]
        elif name == "ADR":
            one["where"].append(", ".join(p for p in _pieces(value) if p))
        elif name == "NOTE":
            one["note"] = _clear(value)[:300]
    if not people:
        return 0
    people.sort(key=lambda p: p["name"].casefold())
    out.block(f"# {len(people):,} contact{'s' if len(people) != 1 else ''}")
    columns = [("Name", "name"), ("Phone", "phone"), ("Email", "email"), ("Work", "work"), ("Birthday", "day"), ("Address", "where"), ("Note", "note")]
    columns = [c for c in columns if c[1] == "name" or any(p[c[1]] for p in people)]
    out.row([c[0] for c in columns])
    for p in people:
        out.row([p[key] if isinstance(p[key], str) else "; ".join(dict.fromkeys(p[key])) for _n, key in columns])
    out.end_table()
    return len(people)


_DAYS = {"MO": "Monday", "TU": "Tuesday", "WE": "Wednesday", "TH": "Thursday", "FR": "Friday", "SA": "Saturday", "SU": "Sunday"}


def _again(rule: str) -> str:
    """How often something comes back, in words: every 2 weeks on Monday, until 2026-12-01."""
    said = dict(p.split("=", 1) for p in rule.upper().split(";") if "=" in p)
    one = {"DAILY": "day", "WEEKLY": "week", "MONTHLY": "month", "YEARLY": "year"}.get(said.get("FREQ", ""))
    if not one:
        return ""
    step = said.get("INTERVAL", "1")
    words = f"every {one}" if step == "1" else f"every {step} {one}s"
    days = [_DAYS[d[-2:]] for d in said.get("BYDAY", "").split(",") if d[-2:] in _DAYS]
    if days:
        words += " on " + ", ".join(days)
    until = re.match(r"(\d{4})(\d\d)(\d\d)", said.get("UNTIL", ""))
    return words + (f", until {until[1]}-{until[2]}-{until[3]}" if until else f", {said['COUNT']} times" if said.get("COUNT") else "")


def _moment(value: str, said: dict) -> str:
    m = re.match(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)\d\d(Z?))?", value.strip())
    if not m:
        return value.strip()
    day = f"{m[1]}-{m[2]}-{m[3]}"
    return day if not m[4] else f"{day} {m[4]}:{m[5]}" + (" UTC" if m[6] else f" ({said['TZID']})" if said.get("TZID") else "")


def _events(rows, out) -> int:
    events, one, deep, calendar = [], None, 0, ""
    for name, said, value in rows:
        if name == "BEGIN":
            if value.strip().upper() in ("VEVENT", "VTODO") and one is None:
                one = {"who": []}
            elif one is not None:
                deep += 1
        elif name == "END":
            if deep:
                deep -= 1
            elif one is not None:
                events.append(one)
                one = None
        elif one is None:
            if name == "X-WR-CALNAME":
                calendar = _clear(value)
        elif deep:
            continue
        elif name in ("DTSTART", "DTEND", "DUE"):
            one[name] = _moment(value, said)
        elif name in ("SUMMARY", "LOCATION", "DESCRIPTION", "STATUS"):
            one[name] = _clear(value)
        elif name == "RRULE":
            one["again"] = _again(value)
        elif name in ("ATTENDEE", "ORGANIZER"):
            one["who"].append(said.get("CN") or re.sub(r"(?i)^mailto:", "", value))
    if not events:
        return 0
    for e in events:
        # The end of an event that lasts whole days is the day after it.
        start, end = e.get("DTSTART", ""), e.get("DTEND", "")
        if len(end) == 10 and len(start) == 10:
            try:
                last = (dt.date.fromisoformat(end) - dt.timedelta(days=1)).isoformat()
                e["DTEND"] = "" if last <= start else last
            except ValueError:
                pass
        elif end[:10] == start[:10]:
            e["DTEND"] = end[11:16]
    events.sort(key=lambda e: e.get("DTSTART") or e.get("DUE") or "")
    out.block(f"# {calendar + ': ' if calendar else ''}{len(events):,} event{'s' if len(events) != 1 else ''} in a calendar file")
    cells = [[e.get("DTSTART") or e.get("DUE") or "", e.get("DTEND") or "", e.get("SUMMARY") or "", e.get("LOCATION") or "",
              "; ".join(dict.fromkeys(e["who"]))[:300], e.get("again") or "", "called off" if e.get("STATUS") == "CANCELLED" else "",
              (e.get("DESCRIPTION") or "")[:1500 if len(events) <= 20 else 160]] for e in events]
    heads = ["Starts", "Ends", "What", "Where", "Who", "Repeats", "Status", "Notes"]
    used = [i for i in range(len(heads)) if i in (0, 2) or any(row[i] for row in cells)]
    out.row([heads[i] for i in used])
    for row in cells:
        out.row([row[i] or "-" if i == 0 else row[i] for i in used])
    out.end_table()
    return len(events)


def read_book(path: str, out) -> None:
    from . import extracting

    with open(path, "rb") as fh:
        rows = _lines(fh.read(extracting.TEXT_MAX * 16))
    if not (_people(rows, out) if path.lower().endswith(".vcf") else _events(rows, out)):
        extracting._plain(path, out)


# --- wallet_pass -----------------------------------------------------------------------------------

_PASS = {"boardingPass": "boarding pass", "eventTicket": "ticket", "coupon": "coupon", "storeCard": "card", "generic": "pass"}


def _strings(raw: bytes) -> dict[str, str]:
    text = decoded(raw) or raw.decode("utf-8", "replace")
    plain = lambda s: re.sub(r"\\(.)", lambda m: "\n" if m[1] == "n" else m[1], s)  # noqa: E731
    return {plain(k): plain(v) for k, v in re.findall(r'"((?:[^"\\]|\\.)*)"\s*=\s*"((?:[^"\\]|\\.)*)"\s*;', text)}


def _pass(zf: zipfile.ZipFile, out) -> None:
    names = zf.namelist()
    if "pass.json" not in names:
        # Several passes sent together are an archive of passes.
        import io

        for name in [n for n in names if n.lower().endswith(".pkpass")][:30]:
            out.rule()
            with zipfile.ZipFile(io.BytesIO(zf.read(name))) as one:
                _pass(one, out)
        return
    got = json.loads(decoded(zf.read("pass.json")) or zf.read("pass.json").decode("utf-8-sig", "replace"))
    words: dict[str, str] = {}
    for name in sorted(names, key=lambda n: n.startswith("en")):
        if name.endswith(".lproj/pass.strings") and (name.startswith("en") or not words):
            words.update(_strings(zf.read(name)))

    def said(value) -> str:
        text = str(value if value is not None else "")
        return " ".join(re.sub(r"<[^>]+>", " ", words.get(text, text)).split())

    style = next((s for s in _PASS if s in got), "generic")
    parts = got.get(style) or {}
    kind = _PASS[style]
    by = {"PKTransitTypeAir": "flight", "PKTransitTypeTrain": "train", "PKTransitTypeBus": "bus", "PKTransitTypeBoat": "ferry"}
    if style == "boardingPass" and by.get(parts.get("transitType") or ""):
        kind += f" for a {by[parts['transitType']]}"
    out.block(f"# A {kind} from {said(got.get('organizationName')) or 'an organisation it does not name'}")
    if got.get("description"):
        out.block(said(got["description"]))
    for group in ("headerFields", "primaryFields", "secondaryFields", "auxiliaryFields", "backFields"):
        for field in parts.get(group) or []:
            if not isinstance(field, dict):
                continue
            value = said(field.get("attributedValue") or field.get("value"))
            if value:
                out.block(f"- {said(field.get('label')) or said(field.get('key'))}: {value}")
    for key, label in (("relevantDate", "When"), ("expirationDate", "Good until")):
        if got.get(key):
            out.block(f"- {label}: {said(got[key])}")
    if got.get("voided"):
        out.block("- This pass is no longer good: whoever gave it has cancelled it.")
    code = next((c for c in [*(got.get("barcodes") or []), got.get("barcode")] if isinstance(c, dict)), None)
    if code:
        out.block("- It has a code to scan. The code is not shown here: the pass itself is what is scanned.")


def read_pass(path: str, out) -> None:
    with zipfile.ZipFile(path) as zf:
        _pass(zf, out)


#: What `rouh/more_files.py` reads by each: a switch, its endings, and the reader of each.
READERS = {
    "chat_history": {".zip": read_archive, ".json": read_json},
    "address_book": {".vcf": read_book, ".ics": read_book, ".ical": read_book},
    "wallet_pass": {".pkpass": read_pass, ".pkpasses": read_pass},
}


# --- in front of the model ---------------------------------------------------------------------------


def is_chats(words: str | None) -> bool:
    return bool(re.match(r"# [\d,]+ chats? with (?:ChatGPT|Claude)", words or ""))


def is_book(words: str | None) -> bool:
    return bool(re.match(r"# (?:.{0,200}: )?[\d,]+ (?:contacts?|events? in a calendar file)\n", words or ""))


def by_words(record: dict) -> bool:
    """Whether this is a file of text whose words are better than itself, so a message waits for them."""
    from . import more_files

    name = str(record.get("name") or "").lower()
    ending = os.path.splitext(name)[1]
    return (ending in READERS["address_book"] and more_files.on("address_book")
            or bool(_CHATS.search(name)) and more_files.on("chat_history"))


def instead(record: dict, words: str | None, body: bytes) -> tuple[str, str]:
    """(what the model reads of a file of text in place of its bytes, the gene that read it), or ("", "")."""
    from . import more_files

    if by_words(record):
        if is_chats(words):
            return words or "", "chat_history"
        if is_book(words):
            return words or "", "address_book"
    if more_files.on("old_letters"):
        got = decoded(body)
        if got and got.strip():
            return got, "old_letters"
    return "", ""


def count(record: dict, words: str | None, facts: dict, who) -> None:
    """One of them read for the model: counted, by its kind and never its name."""
    from . import evolution, more_files

    ending = os.path.splitext(str(record.get("name") or ""))[1].lower()
    if more_files.on("chat_history") and is_chats(words):
        evolution.used("chat_history", "read", who=who, detail="ChatGPT" if "with ChatGPT" in (words or "")[:60] else "Claude")
    if more_files.on("address_book") and ending in READERS["address_book"] and is_book(words):
        evolution.used("address_book", "read", who=who, detail=ending)
    if more_files.on("wallet_pass") and ending in READERS["wallet_pass"] and words:
        evolution.used("wallet_pass", "read", who=who, detail=ending)
    if more_files.on("sheet_dates") and (facts.get("cells") or {}).get("dated"):
        evolution.used("sheet_dates", "read", who=who, detail=ending)
    if record.get("kind") == "text" and more_files.on("old_letters") and not (is_chats(words) or is_book(words)):
        with open(record["path"], "rb") as fh:
            if decoded(fh.read(2_000_000)):
                evolution.used("old_letters", "read", who=who, detail=ending)


__all__ = ["READERS", "SWITCHES", "by_words", "count", "decoded", "instead", "is_book", "is_chats", "read_archive", "read_book",
           "read_json", "read_pass", "whose_chats"]
