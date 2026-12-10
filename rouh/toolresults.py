"""Every tool's result, as small as it can be without losing a fact: compact, paged, and stubbed once read.

Petar, 2 December 2026, after one result of the trials tool, about 123,000 tokens, went out on all three
requests of one reply ($0.51 together): "okay do those things. I guess it makes sense to do those not only for
the trials but for all tools, right?" Three things, for every tool of Rouh's, in every chat, Claude's turns
(`brain.Brain._turn`) and Luna's (`luna.py`) alike:

1. **Same facts, fewer tokens** (`compact`). Padded JSON becomes plain lines, and a list of records with the
   same fields a table with its column names said once; a field with one value on every row is said once
   above the table. A long string repeated on line after line (a calendar's id, a folder's address) is said
   once at the top under a short name, «1», and the name is used below. Trailing spaces and runs of blank
   lines go. Every value stays, word for word: nothing is rounded, shortened or guessed.
2. **A page, and a line saying what is left** (`page`). A result longer than `PAGE` characters goes to the
   model as its first page, cut at a line, followed by a line that says how much was left out, what it holds
   (the count of rows, and how the left-out rows split on a column with few values, "212 more rows; status:
   succeeded 212"; or for words, its top-level lines), and how to read on: `recall_result` with the call's id
   and an offset. Nothing is ever cut without saying so. The whole result is what is stored, so the rest is
   there to be read, and every later turn has it as a stub anyway (`context_editing.lean`).
3. **Read once, then a stub, inside one reply too** (`stub_seen`). Before 2 December 2026 a result became a
   stub only at the next turn; within one reply every request carried it whole again. Now a large result,
   once one request of the reply has carried it whole, goes as its stub on the reply's later requests, with
   `recall_result` to have it back word for word. The model always reads a result whole once first.

   The prompt cache is why this is not done to every result. Each request reads what the request before it
   wrote out of the cache, at a tenth of the input price; changing a result in the middle means what comes
   after it is written to the cache again, at a quarter more than the input price. So a result is stubbed
   only when what one later request saves by not reading it (a tenth of its size) is more than what writing
   the rest again costs (`worth_stubbing`): a big result near the end of the reply, never a small one with a
   long tail behind it. What was stubbed, and the estimate, are written down on the turn's usage and in the
   log (`brain`, "stubbed in the reply"), beside each request's own cache numbers, which is how it is measured.

The result the person sees on screen (`tool_end`) is made from the tool's own answer before any of this, and
nothing here changes what a tool does.
"""
from __future__ import annotations

import contextvars
import json
import re
from collections import Counter

#: A result longer than this, in characters, goes to the model a page at a time (about 16,000 tokens).
PAGE = 64_000
#: A JSON result shorter than this is left as it is: code reads some of the small ones back (a run's id,
#: `case_lines`), and there is little to save.
JSON_MIN = 1_500
#: The tools whose answers code parses as JSON after the turn (`brain.RUN_TOOLS`, `case_lines`), and the one
#: that gives back what was stored, which is compact already and pages itself (`recall.answer`).
LEAVE = frozenset({"improve_myself", "assistant_job", "delegate_task", "recall_result"})
#: A string at least this long, on at least `REPEAT_TIMES` lines, is said once under a short name.
REPEAT_CHARS = 32
REPEAT_TIMES = 4
#: The most short names one result gets.
MOST_NAMES = 20

_BOX = re.compile(r"(<untrusted-content-[0-9a-f]{8} source=\"[^\"\n]*\">\n)(.*?)(\n</untrusted-content-[0-9a-f]{8}>)",
                  re.DOTALL)
_ALIAS = "«{}»"


#: One call's own record of whether it did what it was asked, set by the turn loop around each call
#: (`brain`). A tool that ran but did not do it (a Mac run that sent nothing) calls `not_done`, so the
#: chat's line for that call is not drawn with a tick (10 December 2026: a Viber send that never went
#: out looked done).
CALL_OUTCOME: contextvars.ContextVar[dict | None] = contextvars.ContextVar("rouh_tool_outcome", default=None)


def not_done() -> None:
    """Marks the call now running as not having done what it was asked."""
    box = CALL_OUTCOME.get()
    if box is not None:
        box["ok"] = False


# -- 1. the same facts, fewer tokens ------------------------------------------------------------------

def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value.replace("\\", "\\\\").replace("|", "\\|").replace("\n", "\\n")
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _records(value) -> bool:
    """A list of two or more objects, enough alike to be a table."""
    if not (isinstance(value, list) and len(value) >= 2 and all(isinstance(v, dict) for v in value)):
        return False
    keys = Counter(k for v in value for k in v)
    common = sum(1 for k, n in keys.items() if n >= len(value) / 2)
    return common >= max(1, len(keys) // 2)


def _table(rows: list[dict], indent: str) -> list[str]:
    columns: list[str] = []
    for r in rows:
        for k in r:
            if k not in columns:
                columns.append(k)
    lines = []
    same = []
    if len(rows) >= 3:
        for c in list(columns):
            seen = {json.dumps(r.get(c), sort_keys=True, ensure_ascii=False) for r in rows}
            if len(seen) == 1 and all(c in r for r in rows):
                same.append(c)
                columns.remove(c)
    if same:
        lines.append(indent + "on every row: " + "; ".join(f"{c} = {_cell(rows[0][c])}" for c in same))
    lines.append(indent + "columns: " + " | ".join(columns))
    for r in rows:
        lines.append(indent + " | ".join(_cell(r.get(c)) for c in columns))
    return lines


def _render(value, indent: str = "") -> list[str]:
    """JSON as plain lines: `key: value`, a nested object indented under its key, a list of records a table."""
    out: list[str] = []
    if isinstance(value, dict):
        for k, v in value.items():
            if isinstance(v, dict) and v:
                out.append(f"{indent}{k}:")
                out += _render(v, indent + "  ")
            elif _records(v):
                out.append(f"{indent}{k} ({len(v)} rows):")
                out += _table(v, indent + "  ")
            elif isinstance(v, list) and v and any(isinstance(x, (dict, list)) for x in v):
                out.append(f"{indent}{k} ({len(v)}):")
                for x in v:
                    if isinstance(x, (dict, list)):
                        inner = _render(x, indent + "    ")
                        out.append(indent + "  - " + inner[0].lstrip() if inner else indent + "  -")
                        out += inner[1:]
                    else:
                        out.append(indent + "  - " + _cell(x))
            else:
                out.append(f"{indent}{k}: {_cell(v)}")
    elif _records(value):
        out.append(f"{indent}({len(value)} rows)")
        out += _table(value, indent)
    elif isinstance(value, list):
        for x in value:
            inner = _render(x, indent + "  ") if isinstance(x, (dict, list)) else [indent + "  " + _cell(x)]
            out.append(indent + "- " + (inner[0].lstrip() if inner else ""))
            out += inner[1:]
    else:
        out.append(indent + _cell(value))
    return out


def _as_json(text: str):
    s = text.strip()
    if len(s) < JSON_MIN or s[:1] not in "{[":
        return None
    try:
        got = json.loads(s)
    except ValueError:
        return None
    return got if isinstance(got, (dict, list)) else None


def _tidy(text: str) -> str:
    """Trailing spaces off every line, and no more than one blank line in a row."""
    lines = [ln.rstrip() for ln in text.split("\n")]
    out: list[str] = []
    for ln in lines:
        if ln == "" and len(out) >= 2 and out[-1] == "" and out[-2] == "":
            continue
        out.append(ln)
    return "\n".join(out)


_TOKEN = re.compile(r"[^\s|,;()\[\]{}<>\"']{%d,}" % REPEAT_CHARS)


def _named(text: str) -> str:
    """A long string repeated on many lines said once, under a short name, at the top of this text."""
    if "«" in text:                 # never two kinds of short name in one text
        return text
    lines = text.split("\n")
    counts: Counter = Counter()
    for ln in lines:
        for tok in set(_TOKEN.findall(ln)):
            counts[tok] += 1
    wanted = [(t, n) for t, n in counts.items() if n >= REPEAT_TIMES]
    # The most characters saved first.
    wanted.sort(key=lambda tn: -(len(tn[0]) - 3) * tn[1])
    names: list[tuple[str, str]] = []
    for tok, _ in wanted[:MOST_NAMES]:
        if any(tok in other or other in tok for other, _ in names):
            continue
        names.append((tok, _ALIAS.format(len(names) + 1)))
    if not names:
        return text
    body = text
    for tok, alias in sorted(names, key=lambda ta: -len(ta[0])):
        body = body.replace(tok, alias)
    legend = ("Short names in what follows, each standing for this exact text (write it out in full in "
              "any call):\n" + "\n".join(f"{alias} = {tok}" for tok, alias in names) + "\n\n")
    out = legend + body
    return out if len(out) < len(text) else text


def _compact_part(text: str) -> str:
    got = _as_json(text)
    if got is not None:
        rendered = "\n".join(_render(got))
        tight = json.dumps(got, ensure_ascii=False, separators=(",", ":"))
        text = rendered if len(rendered) <= len(tight) else tight
    return _named(_tidy(text))


def compact(name: str, content):
    """A tool's result content with the same facts in fewer characters (module docstring, 1). A result with
    files in it (a list of blocks), and the tools in `LEAVE`, come back as they were."""
    if not isinstance(content, str) or name in LEAVE or len(content) < 400:
        return content
    try:
        # Rouh's words and each box of somebody else's words apart, so a short name of a box's text is
        # said inside that box, never outside it in Rouh's voice.
        out: list[str] = []
        at = 0
        for m in _BOX.finditer(content):
            out.append(_compact_part(content[at:m.start()]) if m.start() > at else "")
            out.append(m.group(1) + _compact_part(m.group(2)) + m.group(3))
            at = m.end()
        out.append(_compact_part(content[at:]) if at < len(content) else "")
        done = "".join(out)
    except Exception:  # noqa: BLE001 - a result is never lost to making it smaller
        return content
    return done if len(done) < len(content) else content


# -- 2. a page, and a line saying what is left --------------------------------------------------------

def _cut_at(text: str, most: int) -> int:
    """Where the first page ends: the last line break before `most`, or `most` in a line longer than a page."""
    if len(text) <= most:
        return len(text)
    nl = text.rfind("\n", 0, most)
    return nl + 1 if nl > most // 2 else most


_ROW = re.compile(r"^(\s*)(.+?)$")


def _what_is_left(rest: str, header: list[str] | None = None) -> str:
    """A line or two of what the part left out holds. `header` is the column names of the table the page
    ends in, if it ends in one."""
    lines = [ln for ln in rest.split("\n") if ln.strip() and not ln.startswith("</untrusted-content-")]
    if not lines:
        return ""
    # A table's rows, from the last `columns:` header in what was shown or in the rest.
    cols = None
    rows = [ln for ln in lines if " | " in ln]
    said = f"{len(lines):,} more lines"
    if len(rows) >= max(3, len(lines) // 2):
        said = f"{len(rows):,} more rows"
        cols = rows
    bits = [said]
    if cols:
        parts = [[c.strip() for c in re.split(r"(?<!\\) \| ", r)] for r in cols]
        width = Counter(len(p) for p in parts).most_common(1)[0][0]
        parts = [p for p in parts if len(p) == width]
        for i in range(width):
            values = Counter(p[i] for p in parts)
            if 1 <= len(values) <= 6 and all(len(v) <= 40 for v in values) and len(parts) >= 3:
                named = header[i] if header and len(header) == width else f"column {i + 1}"
                bits.append(f"{named}: " + ", ".join(f"{v or '(empty)'} {n}" for v, n in values.most_common()))
                if len(bits) >= 4:
                    break
    else:
        heads = [ln.strip() for ln in lines if not ln[:1].isspace()][:12]
        if heads:
            bits.append("its lines that start at the margin begin: " + "; ".join(
                (h[:80] + "...") if len(h) > 80 else h for h in heads))
    return "; ".join(bits)


def page(block: dict, *, most: int = PAGE) -> dict:
    """The tool_result as this reply's requests carry it: whole, or its first page and a line saying what was
    left out and how to read it (module docstring, 2). The block itself, unchanged, is what is stored."""
    content = block.get("content")
    if not isinstance(content, str) or len(content) <= most:
        return block
    cut = _cut_at(content, most)
    shown, rest = content[:cut], content[cut:]
    # A box cut in two is closed on the page, so nothing after it reads as somebody else's words.
    opened = list(re.finditer(r"<untrusted-content-([0-9a-f]{8}) source=", shown))
    if opened and f"</untrusted-content-{opened[-1].group(1)}>" not in shown[opened[-1].start():]:
        shown = shown.rstrip("\n") + f"\n</untrusted-content-{opened[-1].group(1)}>"
    lines_all = content.count("\n") + 1
    lines_shown = content[:cut].count("\n") + (0 if content[:cut].endswith("\n") else 1)
    heads = re.findall(r"^\s*columns: (.*)$", shown, re.MULTILINE)
    what = _what_is_left(rest, [h.strip() for h in heads[-1].split(" | ")] if heads else None)
    note = (f"\n[This is the first page of the result: lines 1 to {lines_shown:,} of {lines_all:,}, "
            f"{cut:,} of {len(content):,} characters. Left out, and kept whole: {what or 'the rest'}. "
            f'Read on with recall_result, id "{block.get("tool_use_id") or ""}" and offset {cut}, only if '
            f"what is asked needs it.]")
    out = dict(block)
    out["content"] = shown + note
    return out


def paged(results: list) -> list:
    """A round of tool results as the request carries them (`page`), as a new list."""
    return [page(r) if isinstance(r, dict) and r.get("type") == "tool_result" else r for r in results or []]


# -- 3. read once, then a stub, inside one reply ------------------------------------------------------

#: A result is stubbed inside a reply only from this many characters (about 5,000 tokens).
SEEN_MIN = 20_000
#: Prices against the input price: a cache read, and a five-minute cache write.
READ = 0.1
WRITE = 1.25


def _size(message) -> int:
    from .context_editing import _body_size, _field

    content = _field(message, "content")
    if isinstance(content, list):
        total = 0
        for b in content:
            if isinstance(b, dict):
                total += _body_size(b.get("content")) + len(str(b.get("text") or ""))
            else:
                total += len(str(getattr(b, "text", "") or getattr(b, "thinking", "") or "")) + \
                    len(json.dumps(getattr(b, "input", None) or "", default=str))
        return total
    return _body_size(content)


def worth_stubbing(result_chars: int, tail_chars: int) -> bool:
    """Whether stubbing a result saves on the very next request: a tenth of the result not read back is worth
    more than the rest after it written to the cache again, at a quarter more than the input price, instead
    of read back at a tenth. Characters stand for tokens on both sides; the tail is counted generously."""
    return result_chars >= SEEN_MIN and READ * result_chars > (WRITE - READ) * tail_chars


def stub_seen(messages: list, seen_upto: int, start: int) -> tuple[list, dict]:
    """This reply's messages with each large tool result that a request has already carried whole as its
    stub, where that pays for itself (module docstring, 3). `seen_upto` is how many messages the request just
    answered carried; `start` is where the reply's own messages begin (nothing before it is touched: the
    history is stubbed already, `context_editing.lean`). Returns the new list and what it did; the caller's
    list and its messages are never changed."""
    from . import context_editing as ce

    did = {"results": 0, "characters": 0, "tail": 0}
    names = ce.tool_names(messages)
    out = list(messages)
    for index in range(max(0, start), min(seen_upto, len(out))):
        message = out[index]
        blocks = ce._blocks_of(message)
        if blocks is None or message.get("role") != "user":
            continue
        big = [b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_result"
               and isinstance(b.get("content"), str) and not ce._already_trimmed(b.get("content"))
               and len(b["content"]) >= SEEN_MIN]
        if not big:
            continue
        # What comes after this message, written to the cache again once it changes: the rest of this
        # message, and every message after it up to the newest round (which is written either way).
        body = sum(len(b["content"]) for b in big)
        # And the reply that asked for them: the newest cache entry before this message ends in front of it.
        tail = _size(message) - body + sum(_size(m) for m in out[index + 1:seen_upto])
        if index > 0 and ce._field(out[index - 1], "role") == "assistant":
            tail += _size(out[index - 1])
        if not worth_stubbing(body, tail):
            continue
        fresh = []
        for b in blocks:
            if any(b is x for x in big):
                b, freed = ce._stub_block(b, names.get(str(b.get("tool_use_id") or ""), ""))
                did["results"] += 1
                did["characters"] += freed
            fresh.append(b)
        did["tail"] += tail
        out[index] = dict(message, content=fresh)
    return out, did
