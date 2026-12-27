"""A forget's search of every record for the item's words, done in a process of its own (20 December 2026).

A forget (D60) takes the item's words out of every debugger record, stored answer and logged prompt, so it
reads every one of them. By 20 December there were two million debugger records (2.4 GB), and each search
was matched line by line in pure Python: 3 to 20 minutes of CPU an item. It ran on Synapse's worker threads
inside the web process, where it held Python's GIL (the lock that lets one Python thread run at a time),
and three at once starved the web server: every page, chat and task took seconds to tens of seconds. The
gentle rest of 14 October (`ingest._Gentle`) was enough for one search over 350,000 records, not for three
over two million.

So now:

- **Apart.** The search runs in a child Python process (`python -m rouh.synapse.redaction`), at a lower
  priority, so the web process only waits for it, which holds no lock. It dies with the process that asked.
- **One at a time.** A process asks for one search at a time; the others wait their turn.
- **Cheaper.** `Matcher` looks only for the lines a record can hold: each line is filed under its longest
  whole word, and a record is searched only for the lines whose word it has (3 to 12 times faster on the
  live records, with exactly the same result).
- **Never breaking a record.** `JsonEraser` takes the words out of a record kept as JSON and leaves it JSON.
- **Cut off is not failed.** A search ended by a restart raises `CutOff`, and its job keeps its tries.

Where a child cannot be started, or the caller is inside a transaction the child could not see, the search
runs in place as before.
"""
from __future__ import annotations

import json
import logging
import os
import re
import signal
import subprocess
import sys
import threading
from pathlib import Path

log = logging.getLogger("rouh.synapse.redaction")

#: Set in the child, so that what it runs is never sent to another child.
CHILD = "ROUH_REDACTION_CHILD"
#: The line of the child's output that carries its result.
RESULT = "REDACTION-RESULT "
#: How much lower the child runs than the web process.
NICE = 10
#: What stands where a forgotten item's words were.
GONE = "[deleted]"
#: The shortest value taken out of a record's own fields, as the shortest claim looked for (`_item_lines`).
SHORTEST = 15

_one = threading.Lock()


class Matcher:
    """The lines a text can hold, found without looking for every line in every text.

    A line found in a text has every word that is whole inside it (spaces on both sides) as a whole word of
    the text too, so each line is filed under its longest such word, and a text is searched only for the lines
    whose word is among its own words. A line with no whole word inside it (fewer than three words) is always
    searched for. The lines come back in the order given, so replacing them gives exactly what replacing
    every line would.
    """

    def __init__(self, lines: list[str]):
        self.lines = [l for l in lines if l]
        self.always: list[int] = []
        self.by_word: dict[str, list[int]] = {}
        for i, line in enumerate(self.lines):
            inner = line.split()[1:-1]
            if not inner or "[deleted]" in line:
                self.always.append(i)
                continue
            self.by_word.setdefault(max(inner, key=len), []).append(i)
        self.words = frozenset(self.by_word)

    def candidates(self, text: str) -> list[str]:
        hit = self.words.intersection(text.split()) if self.words else ()
        if not hit:
            return [self.lines[i] for i in self.always]
        idx = list(self.always)
        for w in hit:
            idx.extend(self.by_word[w])
        idx.sort()
        return [self.lines[i] for i in idx]


class CutOff(RuntimeError):
    """The search was ended from outside, with the process that asked (a restart): nothing is wrong with it."""


#: One string of a JSON text, its quotes included.
_STRING = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"', re.S)
#: An id, or a time or number kept as text: part of a record's build, nobody's words.
_NOT_WORDS = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}|[\d\s:.,TZ+-]+")


def _escaped(text: str) -> str:
    """The text as it stands inside a JSON string, the way PostgreSQL writes jsonb out."""
    return json.dumps(text, ensure_ascii=False)[1:-1]


def _plain(escaped: str) -> str:
    """The text a piece of a JSON string stands for, or "" when it is not a whole piece."""
    try:
        return json.loads(f'"{escaped}"', strict=False)
    except ValueError:
        return ""


class JsonEraser:
    """An item's words taken out of a record kept as JSON, which stays the same record without them.

    Until 27 December 2026 the words were replaced in the JSON's text as in any other text. A forgotten file
    that was JSON itself has lines such as `"title": "The name",`; one of those found as a field of a record
    left a bare [deleted] where JSON needs a string, PostgreSQL refused the answer, and the forget never ended.
    So only what is inside the record's strings is ever changed:

    - a line inside one string goes from that string, as it is or escaped once more (JSON kept as text);
    - a line that runs across fields takes the values it covers, and leaves the names of the fields, the
      brackets, the numbers, the ids and short values such as "task": they are the record's build. A value in
      `keep`, the name of an item that is still kept, stays too: that field is about the other item.
    """

    def __init__(self, lines: list[str], keep: frozenset[str] = frozenset()):
        self.keep = keep
        self.words: dict[str, str] = {}   # how it stands in the JSON's text -> the words it is
        across = set()
        for line in lines:
            if not line:
                continue
            forms = [line, _escaped(line)]
            if "\\" in line and len(_plain(line)) >= SHORTEST:
                forms.append(_plain(line))   # a JSON file's line is escaped; a record may hold it as it reads
            for form in forms:
                self.words.setdefault(_escaped(form), form)
            if '"' in line:
                across.add(line)
        self.across = across
        self.matcher = Matcher(sorted({*self.words, *across}, key=len, reverse=True))

    def __call__(self, text: str) -> tuple[str, int]:
        """The JSON text without the words, and from how many places they were taken."""
        found = [l for l in self.matcher.candidates(text) if l in text]
        if not found:
            return text, 0
        text, fields = self._across(text, [l for l in found if l in self.across])
        text, places = self._inside(text, [l for l in found if l in self.words])
        return text, fields + places

    def _across(self, text: str, lines: list[str]) -> tuple[str, int]:
        spans: list[list[int]] = []
        for a, b in sorted(m.span() for l in lines for m in re.finditer(re.escape(l), text)):
            if spans and a <= spans[-1][1]:
                spans[-1][1] = max(spans[-1][1], b)
            else:
                spans.append([a, b])
        if not spans:
            return text, 0
        hits, at = 0, 0

        def value(m: re.Match) -> str:
            nonlocal hits, at
            start, end = m.span()
            while at < len(spans) and spans[at][1] <= start:
                at += 1
            whole = m.group()
            if _is_name(text, end):
                return whole
            if self.keep and _plain(whole[1:-1]) in self.keep:
                return whole
            covering = []
            for a, b in spans[at:]:
                if a >= end:
                    break
                if a <= start or b >= end:   # one wholly inside this string is `_inside`'s
                    covering.append((max(a, start + 1) - start, min(b, end - 1) - start))
            for a, b in reversed(covering):
                words = _plain(whole[a:b]) or whole[a:b]
                if len(words) < SHORTEST or words == GONE or _NOT_WORDS.fullmatch(words):
                    continue
                hits += 1
                cut = whole[:a] + GONE + whole[b:]
                try:
                    json.loads(cut, strict=False)
                except ValueError:   # cut through an escape: the whole value goes
                    return f'"{GONE}"'
                whole = cut
            return whole

        return _STRING.sub(value, text), hits

    def _inside(self, text: str, forms: list[str]) -> tuple[str, int]:
        hits = 0
        names: set[str] = set()

        def string(m: re.Match) -> str:
            nonlocal hits
            whole = m.group()
            here = [f for f in forms if f in whole]
            if not here:
                return whole
            said, n = json.loads(whole, strict=False), 0
            for form in here:
                n += said.count(self.words[form])
                said = said.replace(self.words[form], GONE)
            if not n:
                return whole
            hits += n
            new = json.dumps(said, ensure_ascii=False)
            if _is_name(text, m.end()):
                # Two names must not become one: the second field would be lost.
                more = 1
                while new in names or f"{new}:" in text:
                    more += 1
                    new = json.dumps(f"{said} {more}", ensure_ascii=False)
                names.add(new)
            return new

        return (_STRING.sub(string, text), hits) if forms else (text, 0)


def values_in(lines: list[str]) -> list[str]:
    """The strings that lines of a JSON file hold, for whoever looks up which of them are kept items' names."""
    found = {_plain(m.group()[1:-1]) for l in lines if '"' in l for m in _STRING.finditer(l)}
    return sorted(v for v in found if len(v) >= SHORTEST)


def _is_name(text: str, end: int) -> bool:
    """Whether the string that ends here names a field, rather than being a value."""
    return text[end:end + 8].lstrip().startswith(":")


def _here(fn: str):
    from . import ingest

    return getattr(ingest, f"_{fn}_here")


def apart(fn: str, **kw) -> dict:
    """`ingest._<fn>_here(**kw)` in a child process, one at a time; in place when that cannot be."""
    from django.db import connection

    if os.environ.get(CHILD) or connection.in_atomic_block:
        return _here(fn)(**kw)
    payload = json.dumps({"fn": fn, "kw": kw}, ensure_ascii=False, default=str)
    with _one:
        try:
            done = subprocess.run([sys.executable, "-m", "rouh.synapse.redaction"], input=payload,
                                  capture_output=True, text=True, cwd=str(Path(__file__).resolve().parents[2]),
                                  env={**os.environ, CHILD: "1"})
        except OSError as e:
            log.warning("a forget's search could not start a process of its own (%s); it runs here", e)
            return _here(fn)(**kw)
    for line in reversed(done.stdout.splitlines()):
        if line.startswith(RESULT):
            return json.loads(line[len(RESULT):])
    if done.returncode == -signal.SIGTERM:
        raise CutOff("a forget's search was cut off by a restart")
    raise RuntimeError(f"a forget's search failed in its own process (exit {done.returncode}): "
                       f"{(done.stderr or done.stdout)[-1500:]}")


def _die_with_parent() -> None:
    """Linux only: the child is ended when the process that asked for it ends (a restart, a deploy)."""
    try:
        import ctypes

        ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        pass


def main() -> None:
    _die_with_parent()
    try:
        os.nice(NICE)
    except OSError:
        pass
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "rouh.project.settings")
    import django

    django.setup()
    req = json.loads(sys.stdin.read())
    out = _here(req["fn"])(**req["kw"])
    sys.stdout.write(RESULT + json.dumps(out, default=str) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
