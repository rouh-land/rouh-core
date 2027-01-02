"""Typing on a page as on any page of a notebook: what the editor in the page (`static/askai/typing.js`)
did to some of its blocks, written into the page's own file.

‹owner›, 2 January 2027: one kind of page, "click any text and type", as quick and natural as Notion, and no
edit may be lost. `askai.type_text` writes one piece of text over another and nothing else. This takes blocks:
a paragraph split in two, two made one, a list begun, words made bold, one or more at a time.

**Nothing of the browser's is written as markup.** The page sends what each block now is as a small tree: text,
and elements. An element that was in the file says where (`at`), and its start tag is copied from the file as it
stands there, with every class and attribute it has; one the typing made is a bare tag off a short list
(`MADE`). A block nobody touched is copied whole (`keep`). So a page's design cannot be typed away.

**Every save says what it is a change of**: each block it replaces, where it is and the text it had (`was`).
When the file moved on meanwhile (Rouh or a job changed the page) the block is looked for by its own words. When
the block itself was changed too, what ‹owner› typed is what the page says, and the version it replaced is in the
page's history, like every other. Each save has an id, and one that arrives twice is done once.

Saves of one sitting are one line of the history (`SITTING`), not one each second.
"""
from __future__ import annotations

import difflib
import json
import logging
import re
import threading
import time
from collections import OrderedDict

from . import handkept, pages
from .askai import (
    EditRefused, _EDIT_LOCK, _escaped, _keep_change, _quoted, _runs, _saved_soon, _shown, _write_source,
    page_version, read_source, resolve)

log = logging.getLogger("rouh.page_typing")

#: The reason on every change typed by hand, which is how they are found again (`rouh/handkept.py`).
REASON = "Typed by the reader."
#: Saves this close together, by one person on one page, are one change in its history.
SITTING = 600.0
#: What typing may make that was not in the page before, and which of them have no end.
MADE = frozenset({"p", "h1", "h2", "h3", "h4", "ul", "ol", "li", "blockquote", "pre", "hr", "b", "strong", "i",
                  "em", "u", "s", "code", "a", "br", "mark", "sub", "sup", "div"})
VOID = frozenset({"br", "hr", "img", "wbr", "input"})
#: The most one save may hold: blocks, and characters of text.
MOST_NODES, MOST_TEXT = 6000, 400_000
#: How alike two versions of a block must be to be the same block, changed by two people.
ALIKE = 0.45

_LINK = re.compile(r"^(?:https?://|mailto:|tel:|/(?!/)|#|\.{0,2}/|[\w-]+(?:\.html)?(?:#|$))", re.I)
_done: OrderedDict[str, dict] = OrderedDict()
_done_lock = threading.Lock()


class _Page:
    """The file as it was read, with where each of its elements is."""

    def __init__(self, source: str) -> None:
        self.source = source
        self.spans = {start: (end, name) for start, end, name in pages.element_spans(source)}

    def inner(self, at: int) -> tuple[int, int, int]:
        """Where the element at `at` has its insides, and where it ends."""
        end, name = self.spans[at]
        opening = pages._TAG_OR_END.match(self.source, at)
        closing = re.search(rf"</{re.escape(name)}\s*>\Z", self.source[at:end], re.I)
        return opening.end(), (at + closing.start() if closing else end), end

    def runs(self, at: int) -> list[str]:
        lo, hi, _ = self.inner(at)
        return [_shown(self.source[a:b]) for a, b in _runs(self.source, lo, hi)[0]]

    def words(self, at: int) -> str:
        try:
            return " ".join("".join(self.runs(at)).split())
        except EditRefused:
            return ""


class _Writer:
    """One op's new source, with where each of its elements begins in it."""

    def __init__(self, page: _Page, shift) -> None:
        self.page, self.shift = page, shift
        self.out: list[str] = []
        self.size = 0
        self.marks: list[int] = []
        self.kept: list[list[int]] = []
        self.used: set[int] = set()
        self.nodes = self.text = 0

    def add(self, text: str) -> None:
        self.out.append(text)
        self.size += len(text)

    def node(self, node, depth: int = 0) -> None:
        self.nodes += 1
        if self.nodes > MOST_NODES or depth > 40:
            raise EditRefused("That is more than can be typed in one go.")
        if isinstance(node, str):
            self.text += len(node)
            if self.text > MOST_TEXT or "\x00" in node:
                raise EditRefused("That is more text than can be typed in one go.")
            self.add(_escaped(node).replace("\u00a0", "&nbsp;"))
            return
        if not isinstance(node, dict):
            raise EditRefused("That is not text on the page.")
        at = self.shift(node["at"]) if node.get("at") is not None else None
        tag = str(node.get("t") or "").lower()
        if at is not None and at not in self.page.spans:
            at = None
        if node.get("keep"):
            if at is None:
                raise EditRefused("The page has changed since it was opened.")
            end = self.page.spans[at][0]
            self.kept.append([at, end, self.size])
            self.add(self.page.source[at:end])
            return
        if at is not None and self.page.spans[at][1] == tag:
            opening = pages._TAG_OR_END.match(self.page.source, at).group(0)
            if at in self.used:
                # Half of a block split in two: the same look, and never the same id twice.
                opening = re.sub(r"\sid\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", opening, count=1, flags=re.I)
            self.used.add(at)
        elif tag in MADE:
            opening = f"<{tag}>"
            if tag == "a":
                href = str(node.get("href") or "").strip()
                if not _LINK.match(href) or len(href) > 2000:
                    raise EditRefused("That link is not an address a page can open.")
                opening = '<a href="' + _escaped(href).replace('"', "&quot;") + '">'
        else:
            raise EditRefused("That cannot be typed into a page.")
        self.marks.append(self.size)
        self.add(opening)
        if tag in VOID or opening.rstrip(">").endswith("/"):
            return
        for child in node.get("c") or []:
            self.node(child, depth + 1)
        self.add(f"</{tag}>")


#: The pages people have open, by version, to tell a block changed meanwhile from another one much like it.
_read: OrderedDict[str, str] = OrderedDict()


def opened(source: str, version: str = "") -> str:
    """A page somebody has open, or one just written, kept a while. Its version."""
    version = version or page_version(source)
    with _done_lock:
        _read[version] = source
        _read.move_to_end(version)
        while len(_read) > 200:
            _read.popitem(last=False)
    return version


def _old(version: str) -> _Page | None:
    """The page a save is a change of, as it was."""
    with _done_lock:
        source = _read.get(version)
    return _Page(source) if source is not None else None


def _before(page: _Page, old: _Page | None, at: int) -> int | None:
    """Where the block that stood before the one at `at` ends now, or None: where what was typed belongs when
    its own block has been taken out."""
    while old is not None:
        ends = [(end, -start) for start, (end, _) in old.spans.items() if end <= at]
        if not ends:
            return None
        start = -max(ends)[1]
        if old.source[old.spans[start][0]:at].strip():
            return None
        words, tag = old.words(start), old.spans[start][1]
        now = [s for s, (_, name) in page.spans.items() if words and name == tag and page.words(s) == words]
        if now:
            return page.spans[min(now, key=lambda s: abs(s - start))][0]
        at = start
    return None


def _nearest(page: _Page, old: _Page | None, tag: str, was: str, at: int) -> int | None:
    """The block that is this one, changed by somebody else meanwhile: much like it, and not one that stood in
    the page beside it all along. Without the page as it was there is no telling, and then there is none."""
    if old is None:
        return None
    best, score = None, ALIKE
    others = {old.words(s) for s, (_, name) in old.spans.items() if name == tag and s != at}
    for start, (_, name) in page.spans.items():
        if name != tag:
            continue
        words = page.words(start)
        if not words or words in others or abs(len(words) - len(was)) > 4 * max(len(words), len(was), 40) // 5 + 40:
            continue
        got = difflib.SequenceMatcher(None, was, words, autojunk=False).ratio() if len(words) + len(was) < 8000 else 0
        if got > score or (got == score and best is not None and abs(start - at) < abs(best - at)):
            best, score = start, got
    return best


def _find(page: _Page, old: _Page | None, el: dict, same: bool) -> tuple[int, bool]:
    """Where one block a save names is in the file now, and whether its words had been changed there."""
    try:
        at, tag, was = int(el["at"]), str(el["tag"]).lower(), el.get("was")
    except (KeyError, TypeError, ValueError):
        raise EditRefused("That is not a part of the page.") from None
    if was is None:
        # A part nobody types in, named only to say what stands beside it.
        if same and page.spans.get(at, (0, ""))[1] == tag:
            return at, False
        raise EditRefused("The page has changed since it was opened.")
    if not isinstance(was, list) or not all(isinstance(t, str) for t in was):
        raise EditRefused("That is not text on the page.")
    if page.spans.get(at, (0, ""))[1] == tag and page.runs(at) == was:
        return at, False
    if same:
        raise EditRefused("That text is drawn by the page's own script, so it cannot be typed over. "
                          "Ask Rouh to change it.")
    bare = " ".join("".join(was).split())
    found = [s for s, (_, name) in page.spans.items() if name == tag and page.words(s) == bare]
    if found:
        return min(found, key=lambda s: abs(s - at)), False
    near = _nearest(page, old, tag, bare, at) if bare else None
    if near is None:
        raise Gone(tag)
    return near, True


class Gone(EditRefused):
    """The block typed into is no longer in the page at all."""

    def __init__(self, tag: str) -> None:
        super().__init__("That part of the page was taken out while you typed.")
        self.tag = tag


def _foot(page: _Page) -> int:
    """Where something is put that has no place of its own any more: the end of the page's own text."""
    for name in ("main", "article", "body"):
        for start, (_, was) in page.spans.items():
            if was == name:
                return page.inner(start)[1]
    return len(page.source)


def _op(page: _Page, old: _Page | None, op: dict, same: bool) -> dict:
    """One op against the file: what it replaces, with what, and where its elements are in it."""
    els, blocks = op.get("els"), op.get("blocks")
    if not isinstance(els, list) or not isinstance(blocks, list) or (not els and op.get("into") is None):
        raise EditRefused("That is not a part of the page.")
    theirs, moves, spots = False, [], []
    try:
        for el in els:
            at, changed = _find(page, old, el, same)
            theirs = theirs or changed
            spots.append((at, page.spans[at][0]))
            moves.append((int(el["at"]), at - int(el["at"])))
    except Gone:
        # Never lost: it goes where it stood, or where the page's text ends.
        writer = _Writer(page, lambda at: -1)
        for block in blocks:
            if isinstance(block, dict) and block.get("keep"):
                continue
            writer.add("\n")
            writer.node(block)
        foot = _before(page, old, int(els[0]["at"])) or _foot(page)
        return {"lo": foot, "hi": foot, "writer": writer, "theirs": True, "again": True}

    def shift(at) -> int:
        try:
            at = int(at)
        except (TypeError, ValueError):
            raise EditRefused("That is not a part of the page.") from None
        near = [by for start, by in moves if start <= at]
        return at + (near[-1] if near else 0)

    moves.sort()
    if els:
        for (_, end), (start, _) in zip(spots, spots[1:]):
            if start < end or page.source[end:start].strip():
                raise EditRefused("The page has changed since it was opened.")
        lo, hi = spots[0][0], spots[-1][1]
    else:
        into = int(op["into"])
        if into not in page.spans or not same:
            raise EditRefused("The page has changed since it was opened.")
        lo = hi = page.inner(into)[0]
    line = page.source.rfind("\n", 0, lo) + 1
    lead = page.source[line:lo]
    between = "\n" + lead if not lead.strip() else "\n"
    writer = _Writer(page, shift)
    for n, block in enumerate(blocks):
        if n:
            writer.add(between)
        writer.node(block)
    if not blocks and not lead.strip():
        # Nothing is left of it, nor of the line it stood on.
        lo = line
        hi += 1 if page.source[hi:hi + 1] == "\n" else 0
    return {"lo": lo, "hi": hi, "writer": writer, "theirs": theirs, "again": False}


_H1 = re.compile(r"<h1\b[^>]*>(.*?)</h1\s*>", re.I | re.S)
_TITLE = re.compile(r"(<title\b[^>]*>)(.*?)(</title\s*>)", re.I | re.S)


def _plain(source: str) -> str:
    return " ".join(_shown(re.sub(r"<[^>]*>", " ", source)).split())


def name_of(source: str) -> str:
    """What the page calls itself at its top."""
    found = _H1.search(source)
    return _plain(found.group(1)) if found else ""


def type_blocks(root, who, doc: str, asked: dict, page_org: str = "") -> dict:
    """One save of the editor's: every op, all of them or none, as one change to the page's file.

    Answers {"edit", "version", "ops": [{"marks", "kept"}], "moved", "theirs", "again", "name"}: where each
    element the page named is in the file now, how everything else moved, whether somebody else's change to the
    same words was replaced, and whether the page should be sent again once the typing stops.
    """
    ops, ident = asked.get("ops"), str(asked.get("id") or "")[:80]
    if not isinstance(ops, list) or not ops or len(ops) > 400:
        raise EditRefused("There was nothing in that.")
    key = f"{who.user_id}\n{doc}\n{ident}"
    page_file = resolve(root, doc)
    with _EDIT_LOCK:
        with _done_lock:
            if ident and key in _done:
                return _done[key]
        before = read_source(page_file)
        page = _Page(before)
        version = str(asked.get("version") or "")
        same = version == page_version(before)
        old = None if same else _old(version)
        made = sorted((({**_op(page, old, op, same), "n": n}) for n, op in enumerate(ops)), key=lambda o: (o["lo"], o["n"]))
        out, pos, grew, moved = [], 0, 0, []
        answers: list[dict] = [{} for _ in ops]
        for one in made:
            if one["lo"] < pos:
                raise EditRefused("The page has changed since it was opened.")
            put, at = "".join(one["writer"].out), one["lo"] + grew
            out += [before[pos:one["lo"]], put]
            answers[one["n"]] = {"marks": [at + m for m in one["writer"].marks],
                                 "kept": [[lo, hi, at + new - lo] for lo, hi, new in one["writer"].kept]}
            pos = one["hi"]
            grew += len(put) - (one["hi"] - one["lo"])
            moved.append([one["hi"], len(put) - (one["hi"] - one["lo"])])
        after = "".join(out) + before[pos:]
        was, now = name_of(before), name_of(after)
        title = _TITLE.search(after)
        if title and was != now and _plain(title.group(2)) in (was, "Untitled", ""):
            put = _escaped(now or "Untitled")
            by = len(put) - len(title.group(2))
            after = after[:title.start(2)] + put + after[title.end(2):]
            for one in answers:
                one["marks"] = [m + by if m >= title.end(2) else m for m in one["marks"]]
                one["kept"] = [[lo, hi, d + by] for lo, hi, d in one["kept"]]
            moved.insert(0, [title.end(2), by])
        answer = {"ops": answers, "moved": moved, "version": opened(after), "name": now if was != now else None, "was": was,
                  "theirs": any(o["theirs"] for o in made), "again": any(o["again"] for o in made) or not same}
        if after != before:
            row = _kept(who, doc, page_file, before, after, page_org)
            answer["edit"] = int(row.id)
        with _done_lock:
            if ident:
                _done[key] = answer
                while len(_done) > 400:
                    _done.popitem(last=False)
    if after != before:
        handkept.typed(root, doc, before)
        _saved_soon()
    return answer


def _hunk(before: str, after: str) -> tuple[list, str, str]:
    """The one stretch two versions differ in, as `pagehistory` counts it, and its two sides."""
    from . import pagehistory

    head, most = 0, min(len(before), len(after))
    while head < most and before[head] == after[head]:
        head += 1
    tail = 0
    while tail < most - head and before[-1 - tail] == after[-1 - tail]:
        tail += 1
    old, new = before[head:len(before) - tail], after[head:len(after) - tail]
    return pagehistory.track([], head, old, new), old, new


def _said(before: str, after: str) -> str:
    """What was typed, in one line of the history."""
    _, old, new = _hunk(before, after)
    old, new = _plain(old), _plain(new)
    if new and old:
        return f"Typed {_quoted(new)} in place of {_quoted(old)}"
    return f"Typed {_quoted(new)}" if new else f"Took out {_quoted(old)}" if old else "Typed on the page"


def _kept(who, doc: str, file, before: str, after: str, page_org: str):
    """The change written and kept: into the sitting it belongs to, else as one of its own."""
    from . import guest_markup, pagehistory
    from .models import AskEdit

    hunks, old, new = _hunk(before, after)
    org = page_org or who.org_id
    last = AskEdit.objects.filter(page_org_id=org, doc=doc).order_by("-id").first()
    if (last is None or last.user_id != who.user_id or last.reason != REASON or last.undone_at or last.keep
            or last.after != before or last.kind or time.time() - last.created_at > SITTING):
        row, _ = _keep_change(who, doc, file, before, after, hunks, [(old, new)], _said(before, after), REASON,
                              None, page_org)
        return row
    if len(after.encode("utf-8")) > pages.MAX_BYTES:
        raise EditRefused("The page would not be a page after that. Nothing was changed.")
    if guest_markup.somebody_elses(who):
        why = guest_markup.refused(before, after)
        if why:
            raise EditRefused(why)
    try:
        step = pagehistory.parts_of(before, after, hunks)
        whole = pagehistory.parts_of(last.before, after, _hunk(last.before, after)[0])
    except Exception:  # noqa: BLE001 - the change still stands
        log.exception("where the typing on %s landed could not be read", doc)
        step, whole = [], []
    _write_source(file, after)
    last.after, last.summary = after, _said(last.before, after)[:300]
    last.parts = json.dumps(whole) if whole else ""
    last.save(update_fields=["after", "summary", "parts"])
    pagehistory.rebase(org, doc, step, [(old, new)], after)
    return last
