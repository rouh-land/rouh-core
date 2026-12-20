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

Where a child cannot be started, or the caller is inside a transaction the child could not see, the search
runs in place as before.
"""
from __future__ import annotations

import json
import logging
import os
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
