"""A question about a big table, worked out and never guessed (`table_ask`, night 90, 2 January 2027).

A model reads the first part of a sheet and adds up by eye. Here the whole of it goes into a small database that lives
only as long as the question (SQLite, in memory, in a process of its own), the model writes what to work out, and the
answer comes back with how many rows it came from. Excel and CSV files are read with their row numbers, so an answer
can say where it is from; other sheets (.xls, .ods, .numbers) from the words Rouh read out of them.

`grid` gives the cells of a sheet as they are shown, for `cell_open`, which opens one in its place.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sqlite3
import statistics
import subprocess
import sys
import time
import zipfile

SECONDS = 50
MOST_ROWS, MOST_SAID = 200, 16_000
SHEETS = (".xlsx", ".xlsm", ".csv", ".tsv")
#: What one look at a sheet in the page holds.
GRID_ROWS, GRID_COLUMNS = 3000, 60


class NoTable(Exception):
    """It cannot be asked, with why."""


# --- the cells -------------------------------------------------------------------------------------


def _xlsx(path: str, seen: bool = False):
    """(sheet, [(row number, [cells])]) for each sheet. A number is a number, a day is 2026-05-03."""
    from .extracting import _column, _shared_strings, _sheets, _stream, sheet_looks, shown

    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        shared = _shared_strings(zf) if "xl/sharedStrings.xml" in names else []
        looks = sheet_looks(zf, names)
        for title, part in _sheets(zf, names):
            if part not in names:
                continue
            rows, row, value, inline, at = [], {}, None, [], 0
            for event, name, elem in _stream(zf, part):
                if event != "end":
                    continue
                if name == "v":
                    value = elem.text
                elif name == "t":
                    inline.append(elem.text or "")
                elif name == "c":
                    kind, got = elem.get("t") or "n", None
                    if kind == "s":
                        try:
                            got = shared[int(value or "")]
                        except (ValueError, IndexError):
                            got = None
                    elif kind == "inlineStr":
                        got = "".join(inline)
                    elif kind == "b":
                        got = "TRUE" if value == "1" else "FALSE"
                    elif kind == "n" and value not in (None, ""):
                        as_seen = shown(value, elem.get("s"), looks)
                        try:
                            # A share is kept as the number it is, so it can be worked with, but where it is only looked at.
                            got = as_seen if as_seen != value and (seen or not as_seen.endswith("%")) else float(value)
                        except ValueError:
                            got = value
                    else:
                        got = value
                    column = _column(elem.get("r") or "")
                    if got is not None and got != "":
                        row[column if column >= 0 else len(row)] = int(got) if isinstance(got, float) and got == int(got) and abs(got) < 1e15 else got
                    value, inline = None, []
                    elem.clear()
                elif name == "row":
                    at = int(elem.get("r") or at + 1)
                    if row:
                        rows.append((at, [row.get(i) for i in range(min(max(row), 400) + 1)]))
                    row = {}
                    elem.clear()
            yield title, rows


def _csv(path: str, tabs: bool):
    from .kept_files import decoded

    with open(path, "rb") as fh:
        raw = fh.read(300_000_000)
    text = decoded(raw) or raw.decode("utf-8-sig", "replace")
    first = text[:20_000].split("\n")
    mark = "\t" if tabs else max(",;\t|", key=lambda c: sum(line.count(c) for line in first[:5]))
    csv.field_size_limit(10_000_000)
    rows = [(n, [c.strip() or None for c in row]) for n, row in enumerate(csv.reader(io.StringIO(text), delimiter=mark), 1) if any(c.strip() for c in row)]
    yield "", rows


def _words(words: str):
    """The tables of a sheet's words (`rouh/extracting.py`). Their rows are counted within each."""
    title, rows = "", []
    for line in [*words.split("\n"), "## "]:
        if line.startswith("## "):
            if rows:
                yield title, rows
            title, rows = line[3:].strip(), []
        elif line.startswith("|") and not re.fullmatch(r"[|\s:-]+", line):
            cells = [c.strip().replace("\\|", "|") or None for c in re.split(r"(?<!\\)\|", line)[1:-1]]
            rows.append((len(rows) + 1, cells))


def sheets(path: str, name: str):
    ending = os.path.splitext(name)[1].lower()
    if ending in (".xlsx", ".xlsm"):
        return _xlsx(path)
    if ending in (".csv", ".tsv"):
        return _csv(path, ending == ".tsv")
    with open(path, encoding="utf-8", errors="replace") as fh:
        return _words(fh.read())


# --- a table to ask --------------------------------------------------------------------------------

_SIGNS = re.compile(r"^(-?)\s*(?:[€$£¥]|EUR|USD|GBP|BGN|лв\.?)?\s*(-?)\s*([\d.,\s\u00a0'’]*\d)\s*(%|[€$£¥]|EUR|USD|GBP|BGN|лв\.?|kr|zł|CHF)?$", re.I)


def number(text: str, comma: bool) -> float | None:
    """A number as somebody wrote it, 1,234.50 or with `comma` 1.234,50, or None."""
    m = _SIGNS.match(text.strip())
    if not m:
        return None
    plain = re.sub(r"[\s\u00a0'’]", "", m[3])
    if re.match(r"0\d", plain):
        return None
    whole, tail = (".", ",") if comma else (",", ".")
    if plain.count(tail) > 1 or whole in plain and not re.fullmatch(rf"\d{{1,3}}(?:{re.escape(whole)}\d{{3}})+(?:{re.escape(tail)}\d+)?", plain):
        return None
    try:
        got = float(plain.replace(whole, "").replace(tail, "."))
    except ValueError:
        return None
    got = got / 100 if m[4] == "%" else got
    return -got if m[1] or m[2] else got


def _comma(values: list[str]) -> bool:
    """Whether a comma is what comes before the cents in these."""
    yes = sum(bool(re.search(r",\d{1,2}(?:\D*$)|\.\d{3},", v)) for v in values)
    no = sum(bool(re.search(r"\.\d{1,2}(?:\D*$)|,\d{3}(?:\.|\D*$)", v)) for v in values)
    return yes > no


def _day(text: str, month_first: bool) -> str | None:
    m = re.match(r"^(\d{1,2})([./-])(\d{1,2})\2(\d{4}|\d\d)(?:[ T](\d{1,2}:\d\d)(?::\d\d)?)?$", text.strip())
    if m:
        d, mo = (int(m[3]), int(m[1])) if month_first else (int(m[1]), int(m[3]))
        year = int(m[4]) + (2000 if len(m[4]) == 2 else 0)
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{year:04d}-{mo:02d}-{d:02d}" + (f" {m[5]:0>5}" if m[5] else "")
        return None
    m = re.match(r"^(\d{4})[./-](\d{1,2})[./-](\d{1,2})(?:[ T](\d{1,2}:\d\d).*)?$", text.strip())
    return f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}" + (f" {m[4]:0>5}" if m[4] else "") if m else None


def _typed(values: list) -> tuple[list, str]:
    """A column's values as what they are, and what was done to them, in words."""
    texts = [v for v in values if isinstance(v, str)]
    if not texts:
        return values, ""
    some = [t for t in texts[:3000]]
    comma = _comma(some)
    numbers = sum(number(t, comma) is not None for t in some)
    if numbers > len(some) * 0.85 and not all(re.fullmatch(r"(?:19|20)\d\d", t) for t in some):
        out = [v if not isinstance(v, str) else (number(v, comma) if number(v, comma) is not None else v) for v in values]
        out = [int(v) if isinstance(v, float) and v == int(v) and abs(v) < 1e15 else v for v in out]
        left = list(dict.fromkeys(v for v in out if isinstance(v, str)))
        return out, "numbers" + (f", but for {sum(isinstance(v, str) for v in out)} cells that are not ({', '.join(left[:3])})" if left else "")
    parts = [re.match(r"^(\d{1,2})[./-](\d{1,2})[./-]\d{2,4}", t) for t in some]
    dated = [p for p in parts if p]
    if len(dated) > len(some) * 0.85 or sum(bool(re.match(r"^\d{4}[./-]\d{1,2}[./-]\d{1,2}", t)) for t in some) > len(some) * 0.85:
        month_first = any(int(p[2]) > 12 for p in dated)
        sure = not dated or month_first or any(int(p[1]) > 12 for p in dated) or any("." in p[0] for p in dated)
        if month_first and any(int(p[1]) > 12 for p in dated):
            return values, "text: its dates are written both ways round"
        if not sure:
            return values, "text: its dates could be day first or month first, so ask which"
        return [(_day(v, month_first) or v) if isinstance(v, str) else v for v in values], "dates, as 2026-05-03"
    return values, "text"


def _head(rows: list) -> int:
    """Which row holds the headings: the first of the top rows with the most words in it."""
    best, at = 0, 0
    for i, (_n, cells) in enumerate(rows[:12]):
        words = len({c for c in cells if isinstance(c, str) and number(c, False) is None})
        if words > best:
            best, at = words, i
    return at if best >= 1 else -1


_TOTAL = re.compile(r"^(?:grand |sub)?[- ]?totals?\b|^sum$|^общо|^всичко|^сума$|^gesamt|^summe$", re.I)


class Median:
    def __init__(self) -> None:
        self.held: list[float] = []

    def step(self, v) -> None:
        if isinstance(v, (int, float)):
            self.held.append(v)

    def finalize(self):
        return statistics.median(self.held) if self.held else None


def load(path: str, name: str) -> tuple[sqlite3.Connection, list[dict]]:
    db = sqlite3.connect(":memory:")
    db.create_aggregate("median", 1, Median)
    about, taken = [], set()
    for title, rows in sheets(path, name):
        if not rows:
            continue
        head = _head(rows)
        top = rows[head][1] if head >= 0 else []
        body = rows[head + 1:]
        if not body:
            continue
        wide = max(len(top), *(len(c) for _n, c in body))
        columns, had = [], {"row_number"}
        for i in range(wide):
            plain = " ".join(str(top[i]).split())[:80].replace('"', "'") if i < len(top) and top[i] is not None else ""
            plain = plain or f"column {chr(65 + i) if i < 26 else i + 1}"
            one, n = plain, 2
            while one.lower() in had:
                one, n = f"{plain} {n}", n + 1
            had.add(one.lower())
            columns.append(one)
        table = re.sub(r'["\x00]', "'", title).strip() or "sheet"
        n = 2
        while table.lower() in taken:
            table, n = f"{title} {n}", n + 1
        taken.add(table.lower())
        held, said = [], []
        for i in range(wide):
            values, what = _typed([c[i] if i < len(c) else None for _n, c in body])
            held.append(values)
            what = what or ("numbers" if any(v is not None for v in values) else "empty")
            some = list(dict.fromkeys(str(v)[:30] for v in values if v is not None))[:3]
            said.append({"name": columns[i], "is": what, "some": some})
        quoted = '"' + table + '"'
        db.execute(f"CREATE TABLE {quoted} (row_number INTEGER, " + ", ".join(f'"{c}"' for c in columns) + ")")
        db.executemany(f"INSERT INTO {quoted} VALUES ({', '.join('?' * (wide + 1))})",
                       ([body[r][0], *(held[i][r] for i in range(wide))] for r in range(len(body))))
        totals = [n_ for n_, cells in body if any(isinstance(c, str) and _TOTAL.match(c.strip()) for c in cells[:3])]
        about.append({"table": table, "rows": len(body), "first": body[0][0], "last": body[-1][0], "columns": said, "totals": totals[:30]})
    if not about:
        raise NoTable("There is no table in it to ask.")
    db.commit()
    return db, about


def ask(path: str, name: str, query: str) -> dict:
    db, about = load(path, name)
    if not query.strip():
        return {"about": about}
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, getattr(sqlite3, "SQLITE_RECURSIVE", 33)}
    db.set_authorizer(lambda what, *_rest: sqlite3.SQLITE_OK if what in allowed else sqlite3.SQLITE_DENY)
    end = time.monotonic() + 15
    db.set_progress_handler(lambda: 1 if time.monotonic() > end else 0, 20_000)
    try:
        cursor = db.execute(query)
        rows = cursor.fetchmany(MOST_ROWS + 1)
    except sqlite3.Error as exc:
        why = "It took too long." if "interrupted" in str(exc) else "Only a SELECT can be run." if "authorized" in str(exc) else str(exc)
        raise NoTable(f"{why} The tables: " + "; ".join(f'"{a["table"]}" (row_number, ' + ", ".join(f'"{c["name"]}"' for c in a["columns"]) + ")"
                                                         for a in about)) from None
    return {"heads": [d[0] for d in cursor.description or []], "rows": rows[:MOST_ROWS], "more": len(rows) > MOST_ROWS,
            "totals": {a["table"]: a["totals"] for a in about if a["totals"]}}


def grid(path: str, name: str) -> dict:
    """The cells of each sheet as they are shown, with their row numbers."""
    out = []
    for title, rows in _xlsx(path, True) if name.lower().endswith((".xlsx", ".xlsm")) else sheets(path, name):
        kept = [[n, ["" if c is None else f"{c:.10g}" if isinstance(c, float) else str(c)[:400] for c in cells[:GRID_COLUMNS]]]
                for n, cells in rows[:GRID_ROWS]]
        out.append({"name": title, "rows": kept, "all": len(rows), "wide": max((len(c) for _n, c in rows), default=0)})
    return {"sheets": out}


def run(path: str, name: str, query: str = "", how: str = "ask") -> dict:
    """`ask` or `grid` in a process of its own, with a time limit. Raises NoTable."""
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", "TMPDIR") if key in os.environ}
    env.update(PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    try:
        done = subprocess.run([sys.executable, "-m", "rouh.table_ask", how, path, name], input=query.encode(), env=env, capture_output=True,
                              cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), timeout=SECONDS, check=False)
        got = json.loads(done.stdout.decode("utf-8") or "{}")
    except (subprocess.TimeoutExpired, OSError, ValueError):
        raise NoTable("It could not be read in time.") from None
    if not got or "no" in got:
        raise NoTable(got.get("no") or "It could not be read as a table.")
    return got


def said(got: dict, name: str) -> str:
    """The answer of `ask`, as the model reads it."""
    if "about" in got:
        out = [f"{name} has {len(got['about'])} table{'s' if len(got['about']) != 1 else ''} to ask. Each has row_number, its row in the sheet."]
        for a in got["about"]:
            out.append(f"\nTable \"{a['table']}\": {a['rows']:,} rows (rows {a['first']} to {a['last']} of the sheet)"
                       + (f". Rows {', '.join(map(str, a['totals']))} look like totals: leave them out of a sum (row_number NOT IN ...)" if a["totals"] else ""))
            out += [f"- \"{c['name']}\": {c['is']}" + (f", such as {' | '.join(c['some'])}" if c["some"] else "") for c in a["columns"][:80]]
        out.append("\nNow call it again with query.")
        return "\n".join(out)[:MOST_SAID]

    def cell(v) -> str:
        return "" if v is None else f"{v:.10g}" if isinstance(v, float) else str(v).replace("|", "\\|").replace("\n", " ")[:300]

    out = ["| " + " | ".join(got["heads"]) + " |", "|" + " --- |" * len(got["heads"]), *("| " + " | ".join(map(cell, r)) + " |" for r in got["rows"])]
    words = "\n".join(out)
    if len(words) > MOST_SAID:
        words = words[:MOST_SAID].rsplit("\n", 1)[0] + "\n(cut here: ask for fewer rows or columns)"
    more = f"\nThere are more than {MOST_ROWS} rows: count or group them instead." if got["more"] else ""
    totals = "".join(f"\nIn \"{t}\", row {', '.join(map(str, rows))} looks like a total. If this adds up rows, be sure it is left out."
                     for t, rows in (got.get("totals") or {}).items())
    return f"Worked out from every row of {name}:\n{words}{more}{totals}"


def main(argv: list[str]) -> int:
    from .extracting import _hold_back

    _hold_back()
    how, path, name = argv[:3]
    try:
        got = grid(path, name) if how == "grid" else ask(path, name, sys.stdin.read())
    except NoTable as exc:
        got = {"no": str(exc)}
    except Exception as exc:  # noqa: BLE001 - somebody else's file
        got = {"no": f"It could not be read as a table ({type(exc).__name__})."}
    sys.stdout.write(json.dumps(got, ensure_ascii=False, default=str))
    return 0


__all__ = ["NoTable", "SHEETS", "ask", "grid", "load", "number", "run", "said"]

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
