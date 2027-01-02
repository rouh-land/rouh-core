"""Where things are in a file: the pages of a PDF, and a quote found in what somebody attached (night 90, 2 January 2027).

- `pages`: the words of each page of a PDF, read by a process of its own and kept beside it, so that a page can be
  named (`read_attached_file` with a page, `rouh/made_files.py`) and a quote's page known.
- `find`: for `quote_open`, each quote of an answer that is in a file of its chat word for word, with the file, the
  page and the words as the file has them. A quote that is nowhere is said nothing of.
- `since`: for `new_version`, what is different in a file given again after it was changed.
"""
from __future__ import annotations

import difflib
import json
import logging
import os
import re
import subprocess
import sys
import time

log = logging.getLogger("rouh.file_parts")

PAGES = ".pages.json"
SECONDS = 110
#: The most files of a chat looked through, newest first, and the fewest letters a quote must have to be looked for.
MOST_FILES, FEWEST = 12, 16


def _side(record: dict) -> str:
    from . import uploads

    return uploads._store()._own_folder(record) or ""


# --- pages -----------------------------------------------------------------------------------------


def pages(record: dict) -> list[str]:
    """The words of every page of a PDF, [] when it has none to read."""
    side = _side(record)
    kept = os.path.join(side, PAGES) if side else ""
    try:
        with open(kept, encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, list) else []
    except (OSError, ValueError):
        pass
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", "TMPDIR") if key in os.environ}
    env.update(PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    try:
        done = subprocess.run([sys.executable, "-m", "rouh.file_parts", str(record.get("path") or "")], env=env, capture_output=True,
                              cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), timeout=SECONDS + 20, check=False)
        got = json.loads(done.stdout.decode("utf-8") or "[]") if done.returncode == 0 else None
    except (subprocess.TimeoutExpired, OSError, ValueError):
        got = None
    if got is None:
        log.warning("the pages of %s could not be read", record.get("name"))
        return []
    if kept:
        try:
            with open(kept, "w", encoding="utf-8") as fh:
                json.dump(got, fh, ensure_ascii=False)
        except OSError:
            log.warning("the pages of %s could not be kept beside it", record.get("name"))
    return got


def paged(record: dict) -> str:
    """A PDF's words with the number of each page before it."""
    got = pages(record)
    return "\n\n".join(f"[Page {n}]\n{words.strip()}" for n, words in enumerate(got, 1)) if any(w.strip() for w in got) else ""


def _read(path: str) -> list[str]:
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    end, reader, out = time.monotonic() + SECONDS, PdfReader(path), []
    if reader.is_encrypted and not reader.decrypt(""):
        return []
    for page in reader.pages:
        if time.monotonic() > end:
            break
        try:
            out.append((page.extract_text() or "").replace("\x00", "")[:40_000])
        except Exception:  # noqa: BLE001 - one page that will not read is an empty one
            out.append("")
    return out


# --- a quote, found -------------------------------------------------------------------------------


def _letters(text: str) -> tuple[str, list[int]]:
    """Only the letters and figures of a text, small, and where each was: a quote is found over a line that broke
    in the middle of it, a curly mark or a space too many."""
    small, where = [], []
    for at, c in enumerate(text):
        if c.isalnum():
            low = c.lower()
            small.append(low if len(low) == 1 else c)
            where.append(at)
    return "".join(small), where


def _given(store, chat: str, held: list[dict] | None = None) -> list[dict]:
    """The files somebody gave in a chat, newest first. An archive comes after the files themselves: its words are theirs."""
    files = [r for r in reversed(store.listing(chat) if held is None else held) if r.get("kind") != "image" and not r.get("made")]
    return sorted(files, key=lambda r: str(r.get("name", "")).lower().endswith(".zip"))[:MOST_FILES]


def _places(record: dict, store) -> list[tuple[int, str]]:
    """What a file's words are looked for in: (the page or 0, the words)."""
    if record.get("kind") == "pdf":
        return list(enumerate(pages(record), 1))
    words = store.words(record)
    if not words and record.get("kind") == "text":
        try:
            with open(record["path"], "rb") as fh:
                from . import extracting

                words = extracting._decoded(fh.read(4_000_000))
        except OSError:
            return []
    return [(0, words)] if words else []


def find(store, chat: str, quotes: list[str], mine: list[dict] | None = None) -> list[dict]:
    """[{quote, id, name, url, page, words}] for each quote that is in a file of this chat, word for word."""
    wanted = {q: _letters(q)[0] for q in dict.fromkeys(str(q)[:600] for q in quotes[:30])}
    wanted = {q: small for q, small in wanted.items() if len(small) >= FEWEST}
    out = []
    for record in _given(store, chat, mine) if wanted else []:
        for page, words in _places(record, store):
            small, where = _letters(words)
            for quote in [q for q in wanted]:
                at = small.find(wanted[quote])
                if at < 0:
                    continue
                end = where[at + len(wanted.pop(quote)) - 1] + 1
                out.append({"quote": quote, "id": record["id"], "name": record["name"], "page": page,
                            "url": f"/attachments/{record.get('session_id') or chat}/{record['id']}", "words": words[where[at]:end],
                            "before": " ".join(words[max(0, where[at] - 90):where[at]].split()), "after": " ".join(words[end:end + 90].split())})
            if not wanted:
                return out
    return out


# --- a file given again ----------------------------------------------------------------------------

SINCE = ".since.json"
_MORE = re.compile(r"(?:[ _-]*(?:\(\d+\)|(?<=[ _])\d{1,2}_|copy(?: \d+)?|v(?:er(?:sion)?)?[ _.]?\d+(?:\.\d+)?|final|new|edited|signed|reviewed|rev[ _]?\d*|\d{4}-\d\d-\d\d))+$", re.I)


def same_name(name: str) -> str:
    """A file's name without what says it is another copy: Offer (2).docx and Offer v3.docx are both offer.docx."""
    base, ending = os.path.splitext(name.lower())
    return (_MORE.sub("", base.strip()).strip(" _-") or base) + ending


def _rows(words: str) -> list[str]:
    return [" ".join(line.split()) for line in words.split("\n") if line.strip() and not re.fullmatch(r"[\s|:-]+", line)]


def _words_of(record: dict, store) -> str:
    return "\n".join(words for _page, words in _places(record, store))


def differences(old: str, new: str) -> tuple[list[list[str]], float]:
    """([how, before, after] for each place that differs, how alike the two are)."""
    a, b = _rows(old)[:20_000], _rows(new)[:20_000]
    match = difflib.SequenceMatcher(None, a, b, autojunk=False) if len(a) * len(b) < 25_000_000 else difflib.SequenceMatcher(None, a, b)
    out = []
    for how, a1, a2, b1, b2 in match.get_opcodes():
        if how == "equal":
            continue
        was, now = a[a1:a2], b[b1:b2]
        if how == "replace" and len(was) == len(now):
            out += [["changed", x, y] for x, y in zip(was, now)]
        else:
            out.append([{"replace": "changed", "delete": "taken out", "insert": "added"}[how], "\n".join(was), "\n".join(now)])
    return out, match.ratio()


def since(record: dict, store=None) -> dict:
    """{"when", "name", "changes": [[how, before, after]], "all"} against the same file as it was given before in this
    chat, kept beside the new one; {} when there is none, or the two are not the same document."""
    from . import uploads

    side = _side(record)
    kept = os.path.join(side, SINCE) if side else ""
    try:
        with open(kept, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        pass
    if not side or record.get("kind") == "image" or record.get("made"):
        return {}
    store = store or uploads._store()
    plain = same_name(str(record.get("name") or ""))
    before = [r for r in store.listing(str(record.get("session_id") or "")) if r["id"] != record["id"]
              and (r.get("ts") or 0) < (record.get("ts") or 0) and same_name(str(r.get("name") or "")) == plain]
    got: dict = {}
    if before:
        uploads.ready([record, before[-1]], 30)
        old, new = _words_of(before[-1], store), _words_of(record, store)
        if old.strip() and new.strip():
            changes, alike = differences(old, new)
            if alike > 0.3 or len(changes) <= 3:
                got = {"when": before[-1].get("ts") or 0, "name": before[-1].get("name"), "all": len(changes),
                       "changes": [[how, a[:700], b[:700]] for how, a, b in changes[:60]]}
    try:
        with open(kept, "w", encoding="utf-8") as fh:
            json.dump(got, fh, ensure_ascii=False)
    except OSError:
        log.warning("what changed in %s could not be kept beside it", record.get("name"))
    return got


def since_kept(record: dict) -> dict:
    try:
        with open(os.path.join(_side(record), SINCE), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def since_line(got: dict) -> str:
    if not got:
        return ""
    if not got.get("all"):
        return "The same words as the one you gave before."
    return f"You gave this before: {got['all']:,} {'place is' if got['all'] == 1 else 'places are'} different now."


def since_told(name: str, got: dict) -> str:
    """What the model is told of a file given again."""
    if not got:
        return ""
    if not got.get("all"):
        return f"{name} was given in this chat before, as {got['name']}, and its words are the same."
    said = [f"{name} is a newer version of {got['name']}, given earlier in this chat: use this one from now on. {got['all']:,} places are "
            "different. When you are asked about it, say what changed in plain words, never as a list of lines taken out and put in:"]
    for how, before, after in got["changes"]:
        said.append(f"- {how}: " + (f"\"{before}\" is now \"{after}\"" if before and after else f"\"{before or after}\""))
    return "\n".join(said)[:9000]


__all__ = ["differences", "find", "paged", "pages", "same_name", "since", "since_kept", "since_line", "since_told"]

if __name__ == "__main__":
    from rouh.extracting import _hold_back

    _hold_back()
    sys.stdout.write(json.dumps(_read(sys.argv[1]), ensure_ascii=False))
