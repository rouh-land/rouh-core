"""One line and one section of a page of the task browser, as HTML.

The words and marks each kind of thing is drawn with, the section a list of
them stands in, and the rows themselves: an object, a page it built, a run, a
card, a file, a note kept about a project. Every function here is handed what
it draws and gives back markup.

`objectindex` imports this module at its top, so everything another module used
to read there is still reached as `objectindex.<name>`. The lines with three
dots of their own are not here: they are drawn with `objectindex_panels.py`.
"""
from __future__ import annotations

import html
from datetime import datetime

from .wording import w
from . import addressing, pages
from .objectindex_shared import _Under, stamp

#: How something under an object is said on its own line, and the order the
#: counts come in: the pages it built first, because a page is what the work
#: was for, then what nests, then the talking, then the work, then what came
#: out of it, then its files. One word for one and one for several, because
#: "1 chats" reads as a bug.
#:
#: A Markdown file is ".md" and never "notes", which is what it was called
#: until 24 September 2026. Petar: "replace the label notes with .md." It is
#: the one word here that is the same for one and for several.
KIND_WORDS = {"page": ("page", "pages"),
              "project": ("project", "projects"), "task": ("task", "tasks"),
              "subtask": ("subtask", "subtasks"),
              "step": ("step", "steps"), "document": ("document", "documents"),
              "chat": ("chat", "chats"), "run": ("run", "runs"),
              "card": ("card", "cards"), "note": ("rule", "rules"),
              "md": (".md", ".md"),
              "file": ("file", "files"), "folder": ("folder", "folders")}

#: What each kind is drawn with on its row. A glyph rather than a word, so a
#: list of forty reads as a shape down the left edge. Nothing that means
#: anything by itself: a tick beside a task would read as "done", which is
#: what the status pill on the same row is for.
#:
#: A page is the globe, and never a sheet of paper: it was the sheet 📄 until
#: 1 October 2026, a hair's breadth from a plain file's 📃, and Petar said
#: (fr_c72cbb0c4149) "icons on artifacts and HTML pages should be different.
#: HTML pages are more important and should be more visible". So its row is
#: tinted and its name heavier as well (`.orow[data-kind="page"]`).
KIND_MARKS = {"project": "\U0001F5C2", "task": "\u25AA", "chat": "\U0001F4AC",
              "run": "\u25B6", "card": "\u25C7", "artifact": "\u25C7",
              "page": "\U0001F310", "md": "\U0001F4DD", "folder": "\U0001F4C1",
              "file": "\U0001F4C3", "sources": "\U0001F4D1"}

#: How many of one kind a section lists before it stops and says how many more
#: there are. Work holds four hundred chats all the way down and a page that
#: draws every one of them is a page nobody scrolls to the bottom of.
MOST_LISTED = 60

#: What a run's state is called on its row, in the words the rest of Rouh uses.
RUN_WORDS = {"running": "Running", "waiting": "Waiting", "conflict": "Waiting",
             "done": "Done", "failed": "Failed", "stopped": "Stopped"}


def _count_words(counts: dict[str, int]) -> str:
    """What is in this, in words, in the order the sections come in."""
    said = []
    for kind in ("page", "project", "task", "subtask", "step", "document", "chat", "run",
                 "card", "note", "md", "file", "folder"):
        many = counts.get(kind) or 0
        if many:
            one, lots = KIND_WORDS[kind]
            said.append(f'<span>{many} {w(one if many == 1 else lots)}</span>')
    return "".join(said) or "<span>Nothing in it yet</span>"


def _holds_words(counts: dict[str, int]) -> str:
    """"1 page · 2 .md · 1 folder": what one subtask holds, on its line."""
    from . import content

    said = []
    if content.on():
        # A page is a page; what Rouh keeps for itself is nobody's count (`rouh/content_page.py`).
        counts = {**counts, "md": 0}
        # One page is what an item is: it is said only beside something else.
        if counts.get("page") == 1:
            if not any(many for kind, many in counts.items() if kind != "page"):
                return ""
            counts["page"] = 0
    for kind in ("subtask", "page", "chat", "run", "card", "md", "file", "folder"):
        many = counts.get(kind) or 0
        if many:
            one, lots = KIND_WORDS[kind]
            said.append(f"{many} {w(one if many == 1 else lots)}")
    return " · ".join(said) or "Nothing in it yet"


def _section(title: str, many: int, rows: str, note: str = "", cls: str = "",
             cut: bool = True, tail: str = "") -> str:
    """One group of what is under an object, with its own count on its rule.

    ``cut`` says the rows stop at `MOST_LISTED` and the rest are counted
    underneath. Pages and documents are never cut, so they never say so.
    ``tail`` is what a section that cut its rows itself says instead.
    """
    more = tail or (f'<p class="omore">and {many - MOST_LISTED} more</p>'
                    if cut and many > MOST_LISTED else "")
    said = f'<p class="osaid">{html.escape(note)}</p>' if note else ""
    also = f" {cls}" if cls else ""
    return (f'<section class="oset{also}"><h2 class="divider">{html.escape(title)}'
            f'<span class="c">{many}</span></h2>{said}'
            f'<div class="rows">{rows}</div>{more}</section>')


def _its_emoji(name: str) -> tuple[str, str]:
    """A name's own emoji and the words after it, or ("", the name).

    A chat is named with one emoji in front of it on purpose (`rouh/chats.py`)
    and a project may be. That emoji is what the eye lands on, so it is the
    mark on the row rather than the first character of the words, and the row
    is not drawn with a picture twice.
    """
    from . import chats

    name = (name or "").strip()
    if not chats.starts_with_emoji(name):
        return "", name
    # One character, because in Python an astral emoji **is** one character.
    # A variation selector belongs to the character in front of it, and so
    # does a zero-width joiner and whatever it joins.
    wide = 1
    while len(name) > wide and name[wide] in ("\ufe0f", "\u200d"):
        wide += 2 if name[wide] == "\u200d" and len(name) > wide + 1 else 1
    return name[:wide], name[wide:].strip() or name


def _object_row(kind: str, where: str, name: str, meta: str = "",
                chip: str = "", number: str = "", extra: str = "") -> str:
    """One thing under this object, as a line that opens it.

    A link and not a button, whatever the thing is. A project and a task are
    pages and open in this frame; a chat, a run and a card are not pages at
    all, so their own addresses are handed up to Rouh, which opens each where
    it lives (`pages.follow_script`, and `frameGo` in app.js). One row, one
    address, and nothing here knows the difference.

    Every one of the five cells is written whether or not it has anything in
    it, because the row is a grid and a row that leaves a cell out is a row
    whose columns do not line up with the one above it.
    """
    mine, name = _its_emoji(name)
    mark = mine or KIND_MARKS.get(kind, "\u25C7")
    return (f'<a class="orow" href="{html.escape(where, quote=True)}" '
            f'data-kind="{html.escape(kind, quote=True)}"{extra}>'
            f'<span class="omark" aria-hidden="true">{mark}</span>'
            f'<span class="snum">{html.escape(number)}</span>'
            f'<span class="oname">{html.escape(name)}</span>'
            f'<span class="ochip">{chip}</span>'
            f'<span class="ometa-cell">{html.escape(meta)}</span></a>')


def icon_mark(icon: dict, ident: str, title: str, cls: str) -> str:
    """A task's icon in front of its title on its page (`rouh/taskicons.py`): a press on it
    opens the icon picker (`taskicon.js`); for a folder with no row it is the icon alone.
    The same mark the task browser draws (`RouhTaskIcon.mark` in taskicon.js)."""
    face = (f'<img src="{html.escape(icon["img"], quote=True)}" alt="">' if icon.get("img")
            else html.escape(icon.get("icon") or ""))
    if not ident:
        return f'<span class="ticon {cls}" aria-hidden="true">{face}</span>'
    return (f'<span class="ticon {cls}" role="button" tabindex="0" '
            f'data-task="{html.escape(ident, quote=True)}" '
            f'data-title="{html.escape(title, quote=True)}" '
            f'aria-label="{html.escape("Change the icon of " + title, quote=True)}">{face}</span>')


def _page_rows(built: list[dict], dots=None) -> str:
    """The pages a task built, as the first thing on its page.

    Bigger than every other line on it, and one page alone is bigger still:
    a card the width of the page with the step's name on it, what it found in
    a line underneath, and the words that say what a press does. A link like
    every other row here, so a press hands the page up to Rouh, which opens
    it on the canvas at full width (`pages.follow_script`, `frameGo`).

    ``dots`` gives each its own three dots (`_item_line`), on Rouh's own page
    of the task: ``dots(row, one)``.
    """
    rows = []
    for one in built:
        about = (f'<span class="pabout">{html.escape(one["about"])}</span>'
                 if one["about"] else "")
        num = (f'<span class="snum">{html.escape(one["step"])}</span>'
               if one["step"] else "")
        # A page the reader of a task shared to read may change all the same, because it was
        # shared with them to change (`taskshare._level`), says so where they look for it.
        edit = one.get("edit")
        mark = '<span class="pedit">You can edit this page</span>' if edit else ""
        rows.append(
            f'<a class="prow" href="{html.escape(one["href"], quote=True)}" '
            f'data-kind="page">'
            f'<span class="omark" aria-hidden="true">{KIND_MARKS["page"]}</span>'
            f'<span class="ptext"><span class="phead">{num}'
            f'<span class="oname">{html.escape(one["title"])}</span></span>{mark}{about}</span>'
            f'<span class="pgo">{"Open to edit" if edit else "Open the page"}'
            f'<span aria-hidden="true"> →</span></span>'
            f'</a>')
        if dots is not None:
            rows[-1] = dots(rows[-1], one)
    return "".join(rows)


def _kind_pill(word: str, kind: str = "") -> str:
    """What kind a line is, in one word. ".md" keeps its case: it is a name.

    ``kind`` is said on the pill itself where it is not on a row that says it,
    which is the heading of one file read (`build_doc`).
    """
    lc = " lc" if word.startswith(".") else ""
    said = f' data-kind="{html.escape(kind, quote=True)}"' if kind else ""
    return f'<span class="okind{lc}"{said}>{html.escape(word)}</span>'


def _artifact_where(row, path: str = "") -> str:
    """Where a card, a page or a document is opened.

    The bytes where it has them: a built `index.html` or a `step.md` is a real
    file in the workspace and `path` names it, so the page itself is what a
    press on it opens. Anything else - a card, which is blocks of JSON and not
    a file - is opened by its own address, on Rouh's canvas.
    """
    where = path or str(getattr(row, "path", "") or "")
    if where.lower().endswith((".html", ".htm")):
        return pages.url_for(where)
    return addressing.url_for("artifact", row.id)


def _file_row(one: dict) -> str:
    """One file on a project's page, as the page is served.

    The cross that takes a file off is not here: it is drawn by
    `projectpage.js`, and only when Rouh is framing the page, so a page read at
    its own address never offers a button that could not work. The row itself
    is written here so the files are on the page whether or not a script runs.
    """
    from . import attachments

    return (f'<div class="orow frow" data-file="{html.escape(one["id"], quote=True)}">'
            f'<span class="omark" aria-hidden="true">\U0001F4CE</span>'
            f'<a class="oname" href="{html.escape(one["at"], quote=True)}" '
            f'target="_blank" rel="noopener">{html.escape(one["name"])}</a>'
            f'<span class="ometa-cell">'
            f'{html.escape(attachments.human_size(one["size"]))}</span>'
            f'</div>')


def _note_row(one: dict, now: datetime) -> str:
    """One thing Rouh was told to keep about this project.

    Not a link, because a kept note is not an object and has no address of its
    own: it is a rule in Synapse Master (`rouh/rules.py`) or an old `facts` row, read and changed on the Rules page under the
    person's name (`rouh/web/memory.py`). The label it was filed under is on
    the row because that is the word the model finds it again by, and it is
    what the person says when they want it changed.
    """
    return (f'<div class="orow nrow">'
            f'<span class="omark" aria-hidden="true">\U0001F4DD</span>'
            f'<span class="nkey">{html.escape(one["key"])}</span>'
            f'<span class="nsaid">{html.escape(one["value"])}</span>'
            f'<span class="ometa-cell">'
            f'{html.escape(stamp(one.get("updated_at") or one.get("created_at") or 0, now))}'
            f'</span></div>')


def _run_rows(under: _Under, found) -> list[str]:
    rows = []
    for _k, ident in found:
        row = under.row("run", ident)
        if row is None:
            continue
        word = RUN_WORDS.get(str(row.state or ""), str(row.state or ""))
        chip = (f'<span class="task-status" data-status="{html.escape(str(row.state or ""))}">'
                f'{html.escape(word)}</span>' if word else _kind_pill("Run"))
        rows.append(_object_row("run", addressing.url_for("run", ident),
                                row.title or "Untitled",
                                stamp(row.started_at, datetime.now()), chip))
    return rows


def _card_rows(cards) -> list[str]:
    rows = []
    for row, path in cards:
        # A card is blocks and has no file. One that names a page somewhere
        # else in the workspace is that page, and says so.
        is_page = str(path or "").lower().endswith((".html", ".htm"))
        rows.append(_object_row("page" if is_page else "card",
                                _artifact_where(row, path),
                                row.title or "Untitled",
                                str(path) if is_page
                                else stamp(row.created_at, datetime.now()),
                                _kind_pill("Page" if is_page else "Card")))
    return rows
