"""The task browser, drawn from the database rather than from the folders.

**This is the task browser. There is no other one.** Until 21 September 2026
there were two: the workspace's own index page, which walked `tasks/NN.name`
and read `_categories.json`, and this one. That page, its code
(`_askai/server.py`), the file it read and the service that served it are all
gone; `/srv/assistant`, the separate workspace they belonged to, is archived
and moved aside at `/srv/assistant.retired`, and `workspace/README.md` says how
to bring it back.

What replaced it was a list, and a list is not what that page was. So on 22
September 2026 the page itself came back - the two columns, the category
buttons with their counts, the search, the keyboard, opening a task's steps in
place, the fold past fifty, and dragging a task onto a button to move it - and
it is drawn out of the object rows instead. `taskbrowser.css` and
`taskbrowser.js` beside this file are that page; `objectindex_whole.py` is what
feeds them (`index_data`), and `objectindex_write.py` what writes back what they
ask for. A task's own page is `objectindex_level.py`, its panels are drawn in
`objectindex_panels.py` and its plain lines in `objectindex_rows.py`, and what
all of them read of the object rows is `objectindex_shared.py`. This module is
the way in to every one of them, and what another module reads of theirs is
reached here, as `objectindex.<name>`.

**`_categories.json` is not read and not written.** Every question it used to
answer is answered by the `object` rows and the `owns` links:

    side        a top-level project: Work and Personal
    category    a project inside one of those
    a task's    the project that owns it
    category
    a move      `objecttree.move`: the `owns` link, then `git mv` of the folder

Two things the old page had are gone because the model has no place for them.
A category's colour was a field in that file; here it is worked out from the
project's place in its column, so a colour cannot drift from a category that
was renamed, unless the person picks one in Manage projects, which is kept on
the project (`project.color`) and wins. And Claude's "guess" mark - a task filed by the model rather than
by the person - was a flag in that file with nothing behind it in the object
model; a task either is filed under a project or is not.

`has_tree` below is what is left of the switch between the two pages, and it is
not a switch any more: it asks whether a workspace has a `_migration-map.json`,
which is the same question `config._workspace_root` asks, and it means "this is
a workspace Rouh can draw".

What a row links to
-------------------

**A task, a step and a project open to their own page, always**:
`/workspace/_task/<its folder>/`, which `task_page` draws out of the same rows.
Until 23 September 2026 a row opened whatever the object had built instead -
its `index.html`, or the one other page in its folder - and a page listing it
only when it had built nothing. Petar found that confusing and said why: the
page a step built was the main thing a press gave him and was also listed
again among the task's artifacts, it took a while to see those were the same
thing, and with two pages in a folder there was no saying which one a press
would open. So a press opens the object.

**A task's page is its subtasks and what is its own, and nothing else**, since
24 September 2026 (`_level`). Until then it was sections by kind - every page
the task and its steps had built, then every document of all of them, then
the chats, the runs and the cards - and a step with a page, two notes and a
folder was four lines in three sections. Petar, on task 61: "there are too
many things, and it is too scattered." So each subtask is one line that opens
its own page, exactly the same shape one level down, with a button on it for
the page it built; and under the subtasks is what belongs to this level alone.
Every link there is a file that is really there; nothing here invents one.

Why the page is inert at its own address
----------------------------------------

`/workspace/` is served to a signed-in session and drawn in a frame on Rouh's
canvas, sandboxed, with `connect-src 'none'`. A sandboxed page cannot fetch, so
it cannot save anything by itself. It hands each change to the page around it,
which is signed in and makes the request (`pages.FILE_MESSAGE`, `fileRelay` in
app.js, and `POST /api/workspace/filing`). Opened at its own address there is
no page around it, so the browser says so and is read-only rather than offering
buttons that would fail.
"""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from . import (addressing, answering, clock, content, docview, instructions, keeping, objects,
               objecttree, pages, steps, xray)
from .objectindex_rows import (  # noqa: F401
    MOST_LISTED, RUN_WORDS, _card_rows, _count_words, _file_row, _holds_words, _its_emoji,
    _kind_pill, _note_row, _object_row, _page_rows, _run_rows, _section, icon_mark)
from .objectindex_shared import (  # noqa: F401
    COLUMNS, MAX_DEPTH, PALETTE, STATE_WORDS, TASK_PREFIX, _Tree, _Under, _called, _own_page,
    _step_number, _within, log, project_colors, stamp, task_face_at, task_faces)

#: A colour picked by hand that is not one of those: `#rrggbb`, and nothing
#: else, because it is written into a style attribute on the page.
_HEX = re.compile(r"#[0-9a-f]{6}")

#: What the two files beside this one are called. They are put into the page
#: rather than linked: the page is sandboxed and has an origin of its own, so
#: the browser would fetch them without Rouh's sign-in and be refused.
HERE = Path(__file__).resolve().parent / "static"
SHEET = "taskbrowser.css"
SCRIPT = "taskbrowser.js"

#: The one menu every three dots in Rouh open, how it looks and what it does,
#: put into these pages ahead of their own sheet and script, so a menu on a
#: page in a frame is the same menu as one on the page around it (`menu.js`).
MENU_SHEET = "menu.css"
MENU_SCRIPT = "menu.js"

#: The one drawing of a filter label, its eye and its count (`labels.js`, `labels.css`), shared with
#: the Incubator's list, put into these pages ahead of their own sheet and the task browser's script.
LABELS_SHEET = "labels.css"
LABELS_SCRIPT = "labels.js"

#: The script that makes a project's own page work: the box at the top that
#: starts a chat, the three dots, the instructions, and the files. A task's
#: page has none of it.
PROJECT_SCRIPT = "projectpage.js"

#: And the one a task's or a step's own page has: its Start chat button,
#: floating in the bottom right corner, which is the one thing on that page
#: that asks Rouh for anything.
TASK_SCRIPT = "taskpage.js"

#: And the one a working folder inside a task has: its three dots and its lines' (`folder_dots`).
FOLDER_SCRIPT = "folderpage.js"

#: A task's icon in front of its title, and the picker a press on it opens (`rouh/taskicons.py`),
#: put into the task browser and a task's page, ahead of their own scripts.
ICON_SCRIPT = "taskicon.js"

#: The one drawing of a decision (`rouh/decisions.py`), put into a task's and a step's
#: page as it is into Rouh's own, so a question looks and answers the same everywhere.
DECISION_SCRIPT = "decision.js"
DECISION_SHEET = "decision.css"

#: A goal's own page, and the script that draws its streams (`goal_page`).
GOAL_DOC = "goal.md"
GOAL_SCRIPT = "goalpage.js"

#: A task's folder, among the folders on the way down to one of its steps: a
#: number and a dot. A step is a number, a dash and more (`30-01.the-build`),
#: so the first folder named this way is the task the rest belong to. The same
#: rule, in the same words, as `TASK_NAME` in app.js, which is how the page
#: works out whose conversation a step's page is beside.
TASK_FOLDER = re.compile(r"^\d+\.")

#: Where a project's instructions are kept. Not a column: a project's notes
#: have been a file in its folder since the workspace was reshaped - a
#: `CLAUDE.md` until 26 September 2026 and an `AGENTS.md` since
#: (`rouh/instructions.py`) - the model's own search already reads every one
#: of them (`workspace.search_files`), and a worker started in that folder is
#: handed it by Claude Code or Codex without anybody arranging it. A second
#: copy in the database would be a second answer to the same question.
INSTRUCTIONS = instructions.NAME

#: The longest instructions a project may be given from this page. Long enough
#: for a page of house rules, short enough that the field is never mistaken for
#: a document: a document is a file in the project, which is what the files
#: below it are for.
INSTRUCTIONS_MAX = 20_000


def files_key(project_id: str) -> str:
    """Where a project's own files are kept in the attachment store.

    The same store a chat's attachments are in, under a key of its own, so a
    project's files and a conversation's can never be handed one another's:
    `attachments.safe_id` takes this whole string as one path segment and a
    project id is a uuid, so no chat id can ever spell one of these.
    """
    return f"project-{project_id}"


def task_files_key(task_id: str) -> str:
    """Where a task's or a subtask's own files are kept in the attachment store.

    Beside a project's (`files_key`) and for the same reasons: the person's
    uploads are never written into the workspace, where a deploy would reset
    them and a move would leave them behind, but kept under the task's id,
    which a move or a rename never changes. The prefix is not a project's, so
    neither can be handed the other's files.
    """
    return f"task-{task_id}"


SEARCH_ICON = (
    '<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" '
    'stroke-width="1.6"><circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5 14 14"/></svg>'
)


def has_tree(root) -> bool:
    """Whether this workspace is the reshaped one, with objects in it."""
    return bool(root) and os.path.isfile(os.path.join(str(root), objecttree.MAP_FILE))


def _asset(name: str) -> str:
    """One of the front-end files in `static/`, or "" when it cannot be read."""
    from . import content, wording

    try:
        text = (HERE / name).read_text(encoding="utf-8")
        return wording.script(text) if name.endswith(".js") and content.on() else text
    except OSError:
        log.warning("the task browser is drawn without %s: it could not be read", name)
        return ""


def _facts(root, folder: str) -> tuple[str, list[tuple[str, str]], float]:
    """One folder, in one pass: its own page, its other pages, and its date.

    `index.html` is the page an object has built, which is what the workspace
    has written for years. A folder with no `index.html` and exactly one other
    page is that page: the early tasks named a page after themselves
    (`bricklink-analysis.html`) and there is no ambiguity about which it is.
    Two or more and they are all listed as other pages instead.

    The date is the newest of the files directly in it, which is what
    "changed" means to a reader: a task whose step was rewritten this morning
    reads as today. Not the folder's own date and not the files that only say
    how it is organised (`objecttree.ORGANISING`): renaming, moving, labelling,
    archiving a task leaves its place in the list where it was.
    """
    if not folder:
        return "", [], 0.0
    here = os.path.join(str(root), folder)
    index, others, newest = "", [], 0.0
    try:
        with os.scandir(here) as entries:
            for entry in entries:
                try:
                    if not entry.is_file():
                        continue
                    if entry.name not in objecttree.ORGANISING:
                        newest = max(newest, entry.stat().st_mtime)
                except OSError:
                    continue
                if not entry.name.lower().endswith(".html"):
                    continue
                if entry.name.lower() == "index.html":
                    index = pages.url_for(f"{folder}/{entry.name}")
                else:
                    others.append((entry.name, pages.url_for(f"{folder}/{entry.name}")))
    except OSError:
        return "", [], 0.0
    # An explainer's other pages are inside its index.html, not pages of their own.
    if index and others:
        parts = pages.explainer_parts(here)
        others = [o for o in others if o[0] not in parts]
    others.sort()
    if not index and len(others) == 1:
        index, others = others[0][1], []
    return index, others, newest


def _changed_on(when: float, now: datetime) -> str:
    """When a task or a subtask last changed, at the right of its name, with
    the whole moment on a hover. "" when there is no date to give."""
    said = stamp(when, now)
    at = clock.moment(when) if said else None
    if at is None:
        return ""
    full = f"Last changed on {at.day} {at:%B %Y} at {at:%H:%M}"
    return (f'<time class="owhen" datetime="{at:%Y-%m-%d}" title="{full}">'
            f'{html.escape(said)}</time>')


def _was_line(store, ident: str, changed: str) -> str:
    """The date at the right of a task's name, with the numbers it had before a move in
    front of it, quietly: "Was 98-02 · 3 days ago" (`rouh/moving.py`). Just the date for a
    task no move has renumbered."""
    try:
        was = store.numbers_before().get(ident, []) if ident else []
    except Exception:                                   # pragma: no cover - reported
        log.exception("the numbers %s had before could not be read", ident)
        was = []
    if not was:
        return changed
    said = ", ".join(was)
    tip = (f"It was {said} before it was moved, and searching {was[-1]} still finds it"
           if len(was) == 1 else
           f"It was {said} before it was moved, and searching any of them still finds it")
    inner = changed.replace('<time class="owhen"', "<time", 1) if changed else ""
    return (f'<span class="owhen"><span class="owas" title="{html.escape(tip, quote=True)}">'
            f'Was {html.escape(said)}</span>{" · " + inner if inner else ""}</span>')


# --------------------------------------------------------------------------
# One object's own page, drawn from the same rows
# --------------------------------------------------------------------------


#: What each kind of file is called on its row, so a list that holds more than
#: one says which is which: a page, a Markdown file, and what a subtask was
#: made with - its `source-code` folder, a data file beside it.
DOC_WORDS = {"page": "Page", "md": ".md", "folder": "Folder", "file": "File"}


def _doc_word(kind: str) -> str:
    """A kind of document in a word. Where there is Content nobody is told a format."""
    return "Note" if kind == "md" and content.on() else DOC_WORDS[kind]

#: Folders and files inside an object's folder that are never listed as its
#: documents: scratch the workspace does not keep (`temp/`) and what can be
#: made again (`node_modules/`, `__pycache__/`). None of it is what a step made.
NOT_DOCUMENTS = {"temp", "node_modules", "__pycache__", "venv", "dist"}

#: The most of one plain file drawn when it is opened to read, and the most
#: lines of a folder listed. Working files are small; a file the size of a
#: database is not one, and this is not the place to find that out.
FILE_LONGEST = 400_000
FOLDER_MOST = 300

#: The most of one notes file that is read to draw it. A task's notes are a
#: few pages long; a file a thousand times that is not notes, and the page is
#: not the place to find that out by drawing all of it.
DOC_LONGEST = 1_000_000


def _rerooted(path: str, folder: str) -> str:
    """The same file, under the folder it has since moved to.

    A `git mv` keeps the folder's own name and changes only what is above it,
    so the name is the seam: everything before it is where the folder used to
    be and everything after it is the file inside it. `private/personal/56.plans
    /56-01.x/index.html` under a task now at `private/misc/56.plans` is
    `private/misc/56.plans/56-01.x/index.html`.

    "" when the folder's name is nowhere in the path, which means this file was
    never in that folder and nothing here may guess where it went.
    """
    base = str(folder or "").rsplit("/", 1)[-1]
    if not base or not path:
        return ""
    if path.startswith(base + "/"):
        return folder + path[len(base):]
    at = path.find("/" + base + "/")
    return folder + path[at + 1 + len(base):] if at >= 0 else ""


def _mended(store: objects.ObjectStore, root, under: _Under, tree: _Tree,
            row) -> str:
    """One artifact's path, put right where the folder under it has moved.

    Every move rewrites these now (`objecttree.move`), and until 23 September
    2026 nothing did: a task filed into another project took its files with it
    and left every row naming one of them pointing at where they used to be.
    Pressing such a row asked for a file that is not there and Rouh drew a
    white page saying "the server said 404", which is the error the person
    reported that day. Fixing the move does nothing for the rows that are
    already wrong, and this is what does.

    So a path whose file is gone is looked at once, here, on the page that
    would have drawn the broken link: if the folder that owns it says where the
    file really is, and the file really is there, the row is put right and the
    good address is drawn. A path whose file is simply missing is left exactly
    as it is - nothing here invents a file, and a row that cannot be mended is
    still drawn, because a page that quietly dropped a line would be worse than
    one with a line that says 404.
    """
    path = str(getattr(row, "path", "") or "")
    if not path or not root:
        return path
    base = Path(str(root))
    try:
        if (base / path).exists():
            return path
    except OSError:
        return path
    folder = under.folder_over("artifact", row.id, tree)
    now = _rerooted(path, folder)
    if not now or now == path:
        return path
    try:
        if not (base / now).exists():
            return path
    except OSError:
        return path
    store.update_artifact(row.id, path=now)
    log.info("the artifact %s was at %s, which has moved to %s", row.id, path, now)
    return now


def doc_url(folder: str, name: str) -> str:
    """Where one notes file of a folder is read: on that object's own page."""
    return pages.url_for(TASK_PREFIX + folder) + "/?doc=" + quote(name, safe="")


def _read_head(path: Path, most: int) -> str:
    try:
        with open(path, "rb") as fh:
            return fh.read(most).decode("utf-8", "replace")
    except OSError:
        return ""


def documents(root, folder: str, *, instructions: bool = True) -> list[dict]:
    """Every page and every Markdown file directly in one folder.

    A project's documents, which are what is written in its own folder beside
    its tasks, and a task's own `.md` files for the line about it
    (`_doc_count`). A task's or a subtask's own page reads its folder itself
    (`_contents`).

    Each is ``{kind, name, title, href}``: ``kind`` is ``page`` for an
    ``.html`` and ``md`` for an ``.md``, ``name`` the file, ``title`` what it
    is called - a page's ``<title>``, a ``.md``'s file name, a ``step.md``'s
    own title - and ``href`` where a press opens it. A page opens as the page
    it is (`pages.url_for`); a ``.md`` opens on this object's own page, read
    (`docview`), because a ``.md`` is never served as a file.

    The page the object built comes first - ``index.html`` - then any other
    pages, then its `.md` files with a ``step.md`` first. Only this folder
    and not the ones under it.

    ``instructions`` False leaves its ``AGENTS.md`` out (or the ``CLAUDE.md``
    of a folder that has only that), which is what a project wants: its page
    has a button of its own for that file.
    """
    if not root or not folder:
        return []
    here = Path(str(root)) / folder
    try:
        with os.scandir(here) as found:
            # A link is not a document of this folder: what it points at is
            # somewhere else, and may not be in the workspace at all.
            names = [e.name for e in found if not e.name.startswith(".")
                     and not e.is_symlink() and e.is_file()]
    except OSError:
        return []
    # An explainer's other pages are inside its index.html, so one explainer is
    # one document, one search hit and one page in a count (`pages.explainer_parts`).
    parts = pages.explainer_parts(here)
    out = []
    for name in names:
        low = name.lower()
        if name in parts:
            continue
        if low.endswith((".html", ".htm")):
            kind = "page"
            title = pages.title_of(here / name)
            href = pages.url_for(f"{folder}/{name}")
            rank = (0, 0 if low == "index.html" else 1, low)
        elif low.endswith(".md"):
            if not instructions and instructions_file(name):
                continue
            # Called by its file name, and not by the heading inside it
            # (`_md_title`).
            kind = "md"
            title = _md_title(here / name, name)
            href = doc_url(folder, name)
            rank = (1, 0 if low == docview.STEP_FILE else 1, low)
        else:
            continue
        out.append((rank, {"kind": kind, "name": name,
                           "title": title or name.rsplit(".", 1)[0], "href": href}))
    return [one for _rank, one in sorted(out, key=lambda pair: pair[0])]


def _doc_count(root, folder: str, kids=()) -> str:
    """"1 page", "2 pages and 1 .md": what a task holds, for a line about it.

    Its pages are every one it built, in its subtasks as well as its own
    folder (``kids`` are its step rows' folders, as `places_of` takes them);
    its `.md` files are its own.
    """
    pages_n = len(_page_files(root, places_of(root, folder, kids)))
    md_n = sum(1 for d in documents(root, folder) if d["kind"] == "md")
    said = []
    if pages_n:
        said.append(f"{pages_n} page" + ("" if pages_n == 1 else "s"))
    if md_n and not content.on():
        said.append(f"{md_n} .md")
    return " and ".join(said)


# --------------------------------------------------------------------------
# What a task built, and what it was built with
# --------------------------------------------------------------------------
#
# Petar, 23 September 2026, on task 58: "the page is the main thing that is
# produced as result. everything else are pieces and leftovers - a chat that is
# useless once goal achieved, a md which is the work file, a card that is type
# 'here you go'. The most valuable thing is the HTML which is not accessible,
# and it should have been all the way on top of all the other content."
#
# Task 58's page said "1 document, 1 chat, 1 card" and its explainer was
# nowhere on it: the page was in its step's folder, the step had no row
# (the job wrote the folder itself), and this page listed only the files
# directly in the task's own folder and the steps the database knew. Task 56
# was the same from the other end: its step has a row, and the row's folder is
# in a second copy of the task under Personal, not in the folder the task's own
# row names under Misc. So where a task's work is, is both: every step folder
# on disk inside the task's folder, and every step the rows say is the task's,
# wherever its folder is (`places_of`). The task browser's count of its pages
# and a project's line for it read that one list; its own page reads the same
# two, one level at a time (`_subtasks`).


def _step_names(root, folder: str) -> list[str]:
    """The step folders directly inside this one, newest first.

    A step is what `objecttree` says one is inside a task: a folder whose name
    starts with a number. `source-code` and the rest are not, whatever is in
    them.
    """
    try:
        with os.scandir(Path(str(root)) / folder) as found:
            names = [e.name for e in found if not e.name.startswith((".", "_"))
                     and e.name not in objecttree.NOT_OBJECTS
                     and objecttree.is_a_task(e.name, inside_a_task=True)
                     and e.is_dir(follow_symlinks=False)]
    except OSError:
        return []
    return sorted(names, key=pages._step_key, reverse=True)


def _step_places(root, folder: str, depth: int = 1) -> list[tuple[str, str]]:
    """One step folder and every step inside it, as (path, step number)."""
    out = [(folder, steps.number_of(folder.rsplit("/", 1)[-1]))]
    if depth < MAX_DEPTH:
        for name in _step_names(root, folder):
            out += _step_places(root, f"{folder}/{name}", depth + 1)
    return out


def places_of(root, folder: str, kids=()) -> list[tuple[str, str, str]]:
    """Where one task's or step's work is, as (path, step number, reader).

    The folder itself first, with no number, then its steps newest first -
    the order its Steps are listed in - each followed by its own steps. Its
    steps are the step folders on disk inside it and the folders of the step
    rows it owns (``kids``), wherever those are: a step whose row says it is
    in another copy of the task is this task's step all the same.

    ``reader`` is the folder whose own page reads a working file of that
    place (`build_doc`): this one for everything inside it, and a step's own
    for a step that is somewhere else, which has a row and so a page.
    """
    if not root or not folder:
        return []
    tops = {f"{folder}/{name}": folder for name in _step_names(root, folder)}
    base = Path(str(root))
    for kid in kids:
        kid = str(kid or "")
        if kid and kid not in tops and not _within(kid, folder) and (base / kid).is_dir():
            tops[kid] = kid
    ordered = sorted(tops, reverse=True,
                     key=lambda at: (pages._step_key(at.rsplit("/", 1)[-1]), at))
    out = [(folder, "", folder)]
    for top in ordered:
        out += [(place, step, tops[top]) for place, step in _step_places(root, top)]
    return out


def _page_files(root, places) -> list[tuple[str, str, str]]:
    """Every page built in these places, as (place, step, file).

    Only what is there and would be served: an `.html` directly in the folder
    or in a step's, never one inside `source-code`, which is what a step was
    made from and not what it made. Within one place its `index.html` first,
    because that is the page the step built.
    """
    out = []
    for place, step, _reader in places:
        try:
            with os.scandir(Path(str(root)) / place) as found:
                names = [e.name for e in found if not e.name.startswith((".", "_"))
                         and e.name.lower().endswith((".html", ".htm"))
                         and not e.is_symlink() and e.is_file()]
        except OSError:
            continue
        # An explainer's other pages are inside its index.html, not pages of their own.
        parts = pages.explainer_parts(Path(str(root)) / place)
        names = [n for n in names if n not in parts]
        names.sort(key=lambda n: (n.lower() != "index.html", n.lower()))
        out += [(place, step, name) for name in names]
    return out


def _step_words(root, task_folder: str) -> dict[str, dict]:
    """What a task's meta says about each of its steps, by folder name."""
    found = steps.listed_steps(Path(str(root)) / task_folder) if root else {}
    return {str(k): v for k, v in found.items() if isinstance(v, dict)}


def built_pages(root, places, titles: dict[str, str] | None = None) -> list[dict]:
    """The pages a task or a step built, which are what it was for.

    ``places`` is `places_of`'s answer for it. Each is ``{rel, href, step,
    title, about}``. A step's own `index.html` is
    that step: its number, the step's name - the row's when it has one
    (``titles``, by folder), else the one its task's meta gives it,
    else what its folder's sidecar says - and the one line its meta says
    about it. Any other page is called
    what its own `<title>` says. ``href`` is the page itself, which Rouh opens
    on the canvas at full width, exactly as `show_workspace_page` does.
    """
    base = Path(str(root)) if root else None
    if base is None:
        return []
    titles = titles or {}
    words: dict[str, dict[str, dict]] = {}
    out = []
    for place, step, name in _page_files(root, places):
        rel = f"{place}/{name}"
        title = about = ""
        if step and name.lower() == "index.html":
            over, _, own = place.rpartition("/")
            if over not in words:
                words[over] = _step_words(root, over)
            said = words[over].get(own) or {}
            title = (titles.get(place) or str(said.get("title") or "").strip()
                     or steps._title_of(base, base / place))
            about = _about(said.get("description"), title)
        title = title or pages.title_of(base / rel) or name.rsplit(".", 1)[0]
        out.append({"rel": rel, "href": pages.url_for(rel), "step": step,
                    "title": title, "about": about})
    return out


def _md_title(path: Path, name: str) -> str:
    """What a `.md` is called on the screen: its file name, and nothing else.

    It was the first heading inside it until 24 September 2026, so
    `61-01.notes.md` was listed as "The site plan and Sam's copy, as a site to
    click through" and opened under that name with the file's own name in
    small print, and the two never agreed. Petar: "It is annoying that the
    file name is not the same as the title, and I want those to be the same
    ... instead of synchronizing the title (the heading of the .md file) with
    the file name, we just have to have a more descriptive file name and use
    that as the name." So the name is the file's, and what makes it say
    something is the name a job gives a `.md` when it writes one (the
    agent instructions every agent starts with, `rouh/agent_instructions.py`, and the brief in
    `assistant_job.py`).

    A `step.md` is the one exception. It is a subtask's page, written by Rouh
    (`steps.py`), every one of them has the same file name, and its title is
    in its front matter.
    """
    if name.lower() == docview.STEP_FILE:
        return steps.parse(_read_head(path, 32768)).get("title") or ""
    return name


def _listed(entry: os.DirEntry) -> bool:
    """Whether one entry of a folder is shown to the person at all."""
    from . import workspace

    name = entry.name
    # A page's X-ray is part of the page, drawn over it (`rouh/xray.py`), and
    # not a file of its own to open.
    return not (name.startswith((".", "_")) or name in NOT_DOCUMENTS
                or name.lower().endswith(xray.SUFFIX)
                or name.lower().endswith(".pyc") or workspace.is_secret_name(name)
                or entry.is_symlink())


def _holds(path: Path) -> str:
    """What a folder holds, in words: "3 files", "4 files, 1 folder"."""
    files = folders = 0
    try:
        with os.scandir(path) as found:
            for entry in found:
                if not _listed(entry):
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        folders += 1
                    else:
                        files += 1
                except OSError:
                    continue
    except OSError:
        return ""
    said = [f"{n} {word}" + ("" if n == 1 else "s")
            for n, word in ((files, "file"), (folders, "folder")) if n]
    return ", ".join(said) or "empty"


# --------------------------------------------------------------------------
# One level of a task: its subtasks, and what is its own
# --------------------------------------------------------------------------
#
# Petar, 24 September 2026, on task 61's page: "I want to restructure that
# page. This is not working out: there are too many things, and it is too
# scattered ... We end up with two kinds of information: Subtasks.
# Information that belongs specifically to that level."
#
# So a task's page, and a subtask's, is one level of the task: a subtask is
# one line, whatever it holds, and pressing it opens that subtask's own page,
# which is the same shape one level down - "like a folder, like a file
# system". What is directly in this level's folder, and the chats, runs and
# cards that belong to this level and not to one of its subtasks, are listed
# under the subtasks. A page is on it only when this level built one itself;
# a subtask's page is a button on the subtask's own line.


def _contents(root, folder: str) -> dict[str, list[str]]:
    """What is directly in one folder, by kind, each list in the order drawn.

    ``subtasks`` are the step folders in it (`objecttree.is_a_task`), each of
    which is a level with a page of its own; ``pages`` its `.html` files,
    `index.html` first; ``md`` its Markdown, `AGENTS.md` first; ``files``
    everything else; and ``folders`` the folders that are not subtasks, its
    `source-code` above all. What is never shown (`_listed`) is in none of
    them.
    """
    out: dict[str, list[str]] = {"subtasks": [], "pages": [], "md": [],
                                 "files": [], "folders": [], "parts": []}
    if not root or not folder:
        return out
    try:
        with os.scandir(Path(str(root)) / folder) as found:
            entries = [e for e in found if _listed(e)]
    except OSError:
        return out
    for entry in entries:
        name, low = entry.name, entry.name.lower()
        try:
            is_dir = entry.is_dir(follow_symlinks=False)
        except OSError:
            continue
        if is_dir:
            step = (name not in objecttree.NOT_OBJECTS
                    and objecttree.is_a_task(name, inside_a_task=True))
            out["subtasks" if step else "folders"].append(name)
        elif low.endswith((".html", ".htm")):
            out["pages"].append(name)
        elif low.endswith(".md"):
            out["md"].append(name)
        else:
            out["files"].append(name)
    # An explainer built as one file per page is one page, its index.html; the
    # others are its parts, opened from inside it and never listed or counted.
    parts = pages.explainer_parts(Path(str(root)) / folder) if out["pages"] else frozenset()
    if parts:
        out["parts"] = [n for n in out["pages"] if n in parts]
        out["pages"] = [n for n in out["pages"] if n not in parts]
    for names in out.values():
        names.sort(key=str.lower)
    out["pages"].sort(key=lambda n: n.lower() != "index.html")
    out["md"].sort(key=lambda n: (not instructions_file(n), n.lower() != docview.STEP_FILE))
    return out


def _page_of(held: dict[str, list[str]]) -> str:
    """The one page a level built, by name, or "" when it has none.

    The rule the rail's dot has always used (`owning._artifact_at`): its
    `index.html`, else the only other page when there is exactly one, else
    the `step.md` Rouh wrote for it. A folder with two pages and neither of
    them `index.html` has no one page, so its line has no button, and its own
    page lists them both.
    """
    names = held["pages"]
    if names and names[0].lower() == "index.html":
        return names[0]
    if len(names) == 1:
        return names[0]
    for name in held["md"]:
        if name.lower() == docview.STEP_FILE:
            return name
    return ""


def _step_title(root, folder: str, row=None) -> tuple[str, str]:
    """A subtask's name and the one line said about it.

    The name is its row's when it has one, else the one its task's
    meta gives it, else what its folder's sidecar says: the same
    order `built_pages` reads them in. The line is the meta's.
    """
    parent, _, name = folder.rpartition("/")
    said = _step_words(root, parent).get(name) or {}
    title = str((row or {}).get("title") or "").strip() or str(said.get("title") or "").strip()
    if not title and root:
        base = Path(str(root))
        title = steps._title_of(base, base / folder)
    return title or name, _about(said.get("description"), title)


def _about(said, title: str) -> str:
    """The one line said about a subtask, or "" when it only says its name.

    A step Rouh filed from a card has its title written twice in
    meta, as its title and as its description, and the same words
    twice on one line read as a mistake (task 53, 24 September 2026).
    """
    about = str(said or "").strip()
    return "" if about.casefold() == str(title or "").strip().casefold() else about


def _step_on_disk(tree: _Tree, root, rel: str) -> dict | None:
    """A subtask a job wrote as a folder and nothing else, as a row would say it.

    Most of them are: a job makes its step folder by hand, and the object
    rows never hear of it (task 61's three, on 24 September 2026). Such a
    subtask is still a level of its task with a page of its own, because a
    press on its line opens one. So a folder named as a step, directly inside
    a task or another subtask, is one, with no id, and ``over`` naming what
    holds it. None for anything else, which is what says there is nothing
    filed there.
    """
    parent, _, name = str(rel or "").rpartition("/")
    if (not root or not parent or name in objecttree.NOT_OBJECTS
            or not objecttree.is_a_task(name, inside_a_task=True)):
        return None
    over = _object_at(tree, root, parent)
    if over is None or over.get("type") != "task":
        return None
    base = Path(str(root))
    path = base / rel
    try:
        if path.is_symlink() or not path.is_dir() or base.resolve() not in path.resolve().parents:
            return None
    except OSError:
        return None
    title, _about = _step_title(root, rel)
    return {"id": "", "type": "task", "folder": rel, "slug": name, "title": title,
            "number": None, "status": "", "over": over}


def _object_at(tree: _Tree, root, rel: str) -> dict | None:
    """The object filed at this path: its row, or a subtask that has none."""
    here = next((r for r in tree.rows.values() if (r["folder"] or "") == rel), None)
    if here is not None or not rel:
        return here
    return _step_on_disk(tree, root, rel)


def subtask_within(root, folder: str, rest: str) -> tuple[str, str]:
    """The deepest subtask folder a path inside a task starts with, and the
    rest of the path under it.

    `addressing.inside` finds the deepest *row* an address starts with, and a
    subtask a job wrote by hand has none, so `/task/<task>/61-01.x` comes back
    as the task with ``61-01.x`` inside it. That is a level with a page of
    its own (`_step_on_disk`), so this walks on down through every such
    folder that is really there. ``(folder, rest)`` unchanged when there is
    none.
    """
    parts = [part for part in str(rest or "").split("/") if part]
    if not root or not folder:
        return folder, "/".join(parts)
    base = Path(str(root))
    at = folder
    while parts and parts[0] not in objecttree.NOT_OBJECTS \
            and objecttree.is_a_task(parts[0], inside_a_task=True):
        path = base / at / parts[0]
        try:
            if path.is_symlink() or not path.is_dir():
                break
        except OSError:
            break
        at = f"{at}/{parts.pop(0)}"
    return at, "/".join(parts)


def _changed(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _subtask_row(one: dict, depth: int = 0, whole: bool = False, rel: str = "",
                 person=None) -> str:
    """One subtask, as one line that opens it, with its page on a button.

    The line is a link to the subtask's own page, stretched over the whole of
    it; the button is a link of its own on top, to the page the subtask
    built, so the page is one press away without going in first. Petar: "if I
    just want to see the HTML page for 6101, I can click that."
    """
    title = html.escape(one["title"])
    num = f'<span class="snum">{html.escape(one["num"])}</span>' if one["num"] else ""
    name = (f'<a class="oname" href="{html.escape(one["href"], quote=True)}">{title}</a>'
            if one["href"] else f'<span class="oname">{title}</span>')
    if one.get("icon"):
        name = icon_mark(one["icon"], one.get("id") or "", one["title"], "sicon") + name
    about = f'<span class="sabout">{html.escape(one["about"])}</span>' if one["about"] else ""
    said = " ".join(part for part in (one["num"], one["title"]) if part)
    go = (f'<a class="sgo" href="{html.escape(one["page"], quote=True)}" '
          f'aria-label="Open the page of {html.escape(said, quote=True)}">Open page'
          f'<span aria-hidden="true"> →</span></a>' if one["page"] else "")
    deep = f' data-depth="{min(depth, 4)}"' if depth else ""
    kids = "".join(_subtask_row(kid, depth + 1, whole, rel, person) for kid in one.get("kids") or ()
                   if whole or not kid["archived"])
    dots = _subtask_dots(one, rel, person)
    return (f'<div class="srow{" sdotted" if dots else ""}" data-kind="subtask"{deep}>'
            f'<div class="stext"><span class="shead">{num}{name}{one["chip"]}</span>'
            f'{about}{f"""<span class="sholds">{html.escape(one["holds"])}</span>""" if one["holds"] else ""}</div>'
            f'{go}{dots}<span class="schev" aria-hidden="true">›</span></div>' + kids)


def instructions_file(name: str) -> bool:
    """Whether a file of a folder is its instructions, by either name."""
    return instructions.is_instructions(name)


def instructions_of(root, folder: str) -> str:
    """What a project's `AGENTS.md` says, or "" when it has none."""
    if not root or not folder:
        return ""
    try:
        return instructions.in_folder(Path(str(root)) / folder).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def write_instructions(root, folder: str, said: str) -> dict:
    """Put a project's instructions in its `AGENTS.md`, or take the file away.

    Emptied means emptied: the file goes, rather than being left as a heading
    with nothing under it that every reader afterwards has to decide about.
    A `CLAUDE.md` the folder still had from before the rename goes too, once
    what it said has been written under the new name, so the folder is never
    left with two answers to the same question.
    """
    if not root or not folder:
        return {"ok": False, "why": "That project has no folder to write to."}
    here = Path(str(root)) / folder
    if not here.is_dir():
        return {"ok": False, "why": f"There is no folder at {folder}."}
    path = here / INSTRUCTIONS
    old = here / instructions.OLD_NAME
    text = str(said or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    try:
        if not text:
            path.unlink(missing_ok=True)
            old.unlink(missing_ok=True)
            return {"ok": True, "did": "the instructions are gone"}
        path.write_text(text[:INSTRUCTIONS_MAX] + "\n", encoding="utf-8")
        old.unlink(missing_ok=True)
    except OSError as exc:
        log.warning("%s could not be written: %s", path, exc)
        return {"ok": False, "why": f"{INSTRUCTIONS} could not be written: {exc}"}
    return {"ok": True, "did": "the instructions are written down"}


def _held():
    """The attachment store, which is where a project's own files are kept.

    Built here rather than reached for in `runtime.py`: this module is what
    decides that a project's files are attachments and under which key, and a
    second `Attachments` over the same directory is the same store.
    """
    from . import attachments
    from .config import config

    return attachments.Attachments(config.data_dir,
                                   readable_by=config.crew_user or None,
                                   group=config.attachments_group)


def _project_files(project_id: str) -> list[dict]:
    """The files attached to one project, oldest first, without their paths."""
    return _files_under(files_key(project_id))


def task_files(task_id: str) -> list[dict]:
    """The files uploaded to one task or subtask from its page, oldest first."""
    return _files_under(task_files_key(task_id)) if task_id else []


def _files_under(key: str) -> list[dict]:
    """The files kept under one key of the attachment store, as a page draws them.

    The path on disk is the server's own business and is deliberately left out,
    exactly as it is for a file attached in a chat (`server.attach`): the page
    opens a file by its address and has no use for where this machine keeps it.
    """
    out = []
    for record in _held().listing(key):
        out.append({"id": record["id"], "name": record["name"],
                    "size": int(record.get("size") or 0),
                    "kind": record.get("kind") or "file",
                    "media_type": record.get("media_type") or "",
                    "ts": float(record.get("ts") or 0),
                    "at": f"/attachments/{key}/{record['id']}"})
    return out


def _project_head(here: dict, described: str) -> str:
    """The part of a project's page that only a project has.

    In the order the person asked for on 23 September 2026, which is the order
    Claude's own project screen has them in: the name, what the project is
    for under it, and then the box that starts a chat - "the new chat is
    directly the input box at the very top and once you hit enter it opens that
    chat on a New screen". The two pills under that are the two things a
    project holds besides its work: the files attached to it and its
    instructions. The three dots at the top open Edit, which is the name and
    the description in one panel.

    Every one of these is inert markup until `projectpage.js` picks it up, and
    that script takes them off the page altogether when Rouh is not framing it:
    at its own address there is nothing signed in to hand a change to, so the
    page says it is read only rather than offering buttons that would fail.
    """
    name = here["title"] or here["slug"] or ""
    return (
        '<div class="pjbar">'
        '<button type="button" class="odots" id="pjMore" aria-haspopup="true" '
        'aria-expanded="false" aria-label="More for this project">' + DOTS_SVG + '</button>'
        '<div class="menu pjmenu" id="pjMenu" role="menu" hidden>'
        '<button type="button" class="menu-item" id="pjEdit" role="menuitem" '
        'data-icon="edit">Edit</button>'
        '</div></div>'
        + (f'<p class="odesc" id="pjDesc">{html.escape(described)}</p>'
           if described else '<p class="odesc" id="pjDesc" hidden></p>')
        + '<form class="pjsay" id="pjSay">'
          '<label class="vh" for="pjWhat">Start a chat in this project</label>'
          f'<textarea id="pjWhat" rows="1" placeholder="Start a new chat in '
          f'{html.escape(name, quote=True)}"></textarea>'
          '<button type="submit" class="pjgo" aria-label="Start this chat">'
          '<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" '
          'stroke-width="1.8"><path d="M3 8h9M8.5 4l4 4-4 4"/></svg></button>'
          '</form>'
    )


def talked_in(store: objects.ObjectStore, rel: str) -> objects.Task | None:
    """The numbered task whose conversation this object's page is beside.

    A task's own, and for a step the task it is a step of, however deep: a
    task has one conversation and its steps are talked about in it. That is
    the conversation Rouh opens beside a step's page (`pickThread` in app.js,
    from the same `TASK_FOLDER` rule), so it is the task this page's Start
    chat starts a chat about. None for anything that is not inside a
    numbered task.
    """
    parts = [part for part in str(rel or "").split("/") if part]
    for at, part in enumerate(parts):
        if TASK_FOLDER.match(part):
            try:
                return store.by_folder("task", "/".join(parts[: at + 1]))
            except Exception:
                log.exception("could not look up the task over %s", rel)
                return None
    return None


def build_task(store: objects.ObjectStore, root, rel: str, names=(),
               person=None) -> str | None:
    """One object's own page: what it is, and everything under it.

    Until 22 September 2026 this was a name in bold and one flat list of every
    folder underneath it, which is what the person meant by "the current
    project page is far too plain": a project holds chats, runs and what has
    been drawn as well as tasks, and none of those were on it at all, so
    anything in a project that was not a folder could be reached from nowhere.

    A project's page is still that: a header that says what it is, what is in
    it counted, and one section per kind - the projects inside it, its tasks,
    its documents, its conversations, its runs and its artifacts - with every
    line a link to that thing's own address. A task's page and a subtask's are
    one level of the task instead, its subtasks and what is its own (`_level`).

    None when nothing on this workspace is filed at that path, which is what
    tells the caller to say so rather than to draw an empty page. `names` is
    what the signed-in person is called (`_waiting_panel`), and ``person`` is
    who they are, whose download links a file's line carries (`_file_line`).
    """
    tree = _Tree(store)
    here = _object_at(tree, root, rel)
    if here is None:
        return None
    if str(here.get("type") or "task") != "project":
        return _level(store, root, tree, here, rel, names, person)

    # ---- the header ----
    _own, _others, when = _facts(root, rel)

    # ---- what is under it ----
    kids = tree.kids(here["id"])
    projects = [k for k in kids if k["type"] == "project"]
    tasks = [k for k in kids if k["type"] == "task"]
    under = _Under(store)
    loose = under.loose("project", here["id"])
    # A project's folder holds its tasks, and what is written in it besides
    # them is its documents.
    docs = documents(root, rel, instructions=False)
    # What was drawn under it, less what is one of its own documents: a card
    # that showed a page is recorded with that page's path, and listing it
    # again beside the page is the "same thing twice" Petar could not tell
    # apart on task 56.
    cards = []
    for _k, ident in loose.get("artifact", ()):
        row = under.row("artifact", ident)
        if row is None:
            continue
        path = _mended(store, root, under, tree, row) or under.page_of(ident)
        if _within(path, rel):
            continue
        cards.append((row, path))
    # What Rouh was told to keep about this project. Petar, 24 September 2026:
    # "Kept where? When I open the Kvadrat project, it is not there." It was
    # in the general memory with nothing saying so, and now a note kept in a
    # conversation filed under a project is that project's and is on this page
    # (`rouh/keeping.py`).
    notes = keeping.notes_of(here["id"])
    counts = {"project": len(projects), "task": len(tasks),
              "document": len(docs), "card": len(cards), "note": len(notes)}
    for other in ("chat", "run"):
        counts[other] = len(loose.get(other, ()))

    body = []
    if projects:
        body.append(_section(
            "Projects", len(projects),
            "".join(_object_row("project", _own_page(p), p["title"] or p["slug"] or p["id"],
                                p["folder"] or "")
                    for p in projects[:MOST_LISTED])))
    if tasks:
        # One line each, and its subtasks on its own page rather than nested
        # here. They were nested until 22 September 2026, which put two
        # hundred and thirty lines between a project's name and its first
        # conversation: the sections underneath were below the fold on a page
        # nobody scrolled.
        rows = []
        for one in tasks[:MOST_LISTED]:
            folder = one["folder"] or ""
            # Its subtasks as its own page counts them: the rows it owns and
            # the step folders a job wrote by hand, which have none.
            steps_under = len({f"{folder}/{name}" for name in _contents(root, folder)["subtasks"]}
                              | {k.get("folder") or "#" + k["id"] for k in tree.kids(one["id"])})
            now = str(one.get("status") or "")
            if now == "waiting":
                # Answered from its page, it is on the job now; its question
                # dismissed, it asks nothing (`_asking`).
                _question, _notes, line = answering.asked_of(root, folder, names)
                word = answering.answers_to({one["id"]: line}).get(one["id"])
                if word is not None:
                    now = "answered" if word.answer else ""
            chip = (f'<span class="task-status" data-status="{html.escape(now)}">'
                    f'{html.escape(STATE_WORDS.get(now, now))}</span>'
                    if now and now != "open" else "")
            # What is in it, in words, rather than where it is: the folder was
            # on this line until 23 September 2026 and was the one thing on it
            # nobody reads.
            inside = [f"{steps_under}{w(" subtask")}" + ("" if steps_under == 1 else "s")
                      ] if steps_under else []
            held_docs = _doc_count(root, folder,
                                   [kid.get("folder") for kid in tree.kids(one["id"], "task")])
            if held_docs:
                inside.append(held_docs)
            rows.append(_object_row(
                "task", _own_page(one),
                one["title"] or one["slug"] or one["id"],
                ", ".join(inside),
                chip,
                str(one["number"]) if one.get("number") is not None
                else _step_number(one)))
        body.append(_section(w("Tasks"), len(tasks), "".join(rows)))

    if docs:
        body.append(_section(
            "Documents", len(docs),
            "".join(_object_row(d["kind"], d["href"], d["title"],
                                d["name"] if d["title"] != d["name"] else "",
                                _kind_pill(_file_word(d["name"]) if d["kind"] == "file"
                                           else _doc_word(d["kind"])))
                    for d in docs),
            "What is written in this project's own folder. A page opens as the page "
            "it is; " + ("a note opens here, to read." if content.on() else "a .md opens here, to read."), cls="odocs", cut=False))

    if counts["chat"]:
        body.append(_section("Chats", counts["chat"],
                             "".join(_chat_rows(under, loose["chat"][:MOST_LISTED]))))
    if counts["run"]:
        body.append(_section("Runs", counts["run"],
                             "".join(_run_rows(under, loose["run"][:MOST_LISTED]))))
    if cards:
        body.append(_section(
            "Cards", len(cards), "".join(_card_rows(cards[:MOST_LISTED])),
            "What Rouh drew in a conversation about this. A card opens by itself "
            "on Rouh's canvas, with a cross that brings you back here."))

    if notes:
        now = datetime.now()
        body.append(_section(
            "Rules", len(notes),
            "".join(_note_row(one, now) for one in notes),
            "What Rouh follows whenever this project comes up. Rules, under your own "
            "name, is where every rule is read and changed.", cls="onotes", cut=False))

    # ---- a project's own files ----
    #
    # Its own section rather than a line in the header, because a project with
    # a contract, a spreadsheet and three screenshots on it is a list like any
    # other list on this page. Files are the person's own uploads and are never
    # in the workspace: they are in the attachment store, under the project's
    # id, exactly as a file attached in a chat is under the chat's.
    held = _project_files(here["id"])
    rows = "".join(_file_row(one) for one in held)
    body.append(
        f'<section class="oset" id="pjFilesSet"{"" if held else " hidden"}>'
        f'<h2 class="divider">Files<span class="c" id="pjFileCount">'
        f'{len(held)}</span></h2>'
        f'<div class="rows" id="pjFileRows">{rows}</div></section>')

    said = ['<button type="button" class="obtn" id="pjAdd">Add files</button>',
            ('<button type="button" class="obtn" id="pjInstr">Instructions'
             '<span class="dot" id="pjInstrDot" hidden></span></button>')]

    # The description is the project's own column and is not on the `object`
    # view, which is the two kinds' common shape and has no room for one of
    # them. One read, on the one page that draws it.
    row = store.get_project(here["id"])
    described = str(getattr(row, "description", "") or "")
    head = (f'<header class="ohead pj">'
            f'<div class="eyebrow">project'
            f'{" &middot; " + html.escape(rel) if rel else ""}</div>'
            f'<h1 class="oname-big">'
            f'<span id="pjName">{html.escape(here["title"] or here["slug"] or rel)}</span>'
            f'</h1>'
            + _project_head(here, described)
            + f'<p class="ocounts">{_count_words(counts)}'
            f'{"<span>" + stamp(when, datetime.now()) + "</span>" if when else ""}</p>'
            f'<p class=\'olinks\'>{"".join(said)}</p>'
            f'</header>')

    return head + ("".join(body) or
                   f"{w('<p class="none">Nothing in this yet. A task, a document, a chat, a ')}"
                   'run or a card filed here appears on this page.</p>')


def _doc_path(tree, root, rel: str, doc: str):
    """The object at ``rel``, and the file or folder ``doc`` names inside it,
    once every rule `build_doc` gives has passed: (object, name, parts, path),
    or None when nothing is filed at ``rel``. Refused or Missing otherwise."""
    from . import workspace

    here = _object_at(tree, root, rel)
    if here is None or not rel:
        return None
    name = str(doc or "")
    parts = name.split("/")
    if (not name or "\\" in name or "\x00" in name
            or any(not part or part.startswith(".") for part in parts)
            or name.lower().endswith((".html", ".htm"))):
        raise pages.Refused(f"{name or 'Nothing'} is not a working file of this folder.")
    base = (Path(str(root)) / rel).resolve()
    if instructions_file(name):
        # A link to a task's AGENTS.md opens its CLAUDE.md where that is all
        # the folder has yet (`rouh/instructions.py`), and the other way round.
        name = instructions.in_folder(Path(str(root)) / rel).name
        parts = [name]
    try:
        path = workspace.resolve(root, f"{rel}/{name}")
    except workspace.Refused as exc:
        raise pages.Refused(str(exc)) from None
    if base not in path.parents or not path.exists():
        raise pages.Missing(f"There is no {name} in {rel}.")
    return here, name, parts, path


def doc_download(root, rel: str, doc: str, raw: str = "") -> Path:
    """The working file ``doc`` of the object at ``rel``, to be saved to the
    reader's computer as it is on disk: its Download link (`build_doc`).

    Exactly the files `build_doc` would open to read, by the same rules, and
    never a folder: what a signed-in person could already open here is what
    they may take away, and nothing more. Share cannot reach it, for the same
    reason it cannot reach the reading view (`docview`).
    """
    if any(token in (raw or "").lower() for token in pages.ENCODED):
        raise pages.Refused("The address holds an encoded slash, backslash, percent sign, "
                            "dot or NUL, which is never followed.")
    rel = "/".join(part for part in str(rel or "").split("/") if part)
    found = _doc_path(_Tree(_ready(root)), root, rel, doc)
    if found is None:
        raise pages.Missing(f"There is nothing filed at {rel} in the workspace.")
    path = found[3]
    if not path.is_file():
        raise pages.Refused(f"{found[1]} is a folder, and only a file is downloaded.")
    return path


def build_doc(store: objects.ObjectStore, root, rel: str, doc: str,
              person=None) -> tuple[str, str] | None:
    """One working file of one object's folder, to read, and what it is called.

    None when nothing is filed at ``rel``. ``doc`` is a path inside that
    folder and nothing else - its `AGENTS.md`, a step's research notes at
    `58-01.should-we-adopt-it/58-01.research-notes.md`, that step's
    `source-code` - with no part empty or starting with a dot, no backslash
    or NUL, no name secrets are kept under, and where it resolves to, links
    followed, still inside that folder, so no name can reach a file anywhere
    else. `docview` says why these are read here and never served.

    Three shapes, because a step's working files are three things. Notes, a
    `.md`, are drawn as Markdown. A folder is listed, each line opening what
    it names. Anything else is shown as the text it is, or said not to be
    text. A page is never read here: it opens as the page it is.
    """
    tree = _Tree(store)
    found = _doc_path(tree, root, rel, doc)
    if found is None:
        return None
    here, name, parts, path = found
    low = parts[-1].lower()
    if path.is_dir():
        word, pill = "folder", "Folder"
        drawn, title = _folder_listing(root, rel, name, path, person), parts[-1]
    elif low.endswith(".md"):
        word, pill = "md", _doc_word("md")
        text = _read_head(path, DOC_LONGEST)
        if low == docview.STEP_FILE:
            drawn, title = docview.step_html(text)
        else:
            # Called by its file name (`_md_title`), so its own first heading
            # is the first thing in it and is drawn as such, not taken away
            # to be its name.
            drawn, title = docview.markdown_html(text), parts[-1]
        drawn = drawn or "<p class=dnote>This file is empty.</p>"
    else:
        word, pill = "file", _file_word(parts[-1])
        drawn, title = _plain_file(path), parts[-1]
    if word == "md" and content.on() and title == parts[-1]:
        from . import content_page

        title = content_page.notes_said(title)
    title = title or parts[-1]
    called = _called(tree, here)
    shown = (str(here["number"]) if here.get("number") is not None
             else _step_number(here))
    back = (f"{w(called)} {shown}" if shown else w(called)) + " \u00b7 " + (
        here["title"] or here["slug"] or rel)
    links = [(f'<a href="{html.escape(_own_page(here), quote=True)}">'
              f'<span aria-hidden="true">\u2190</span> {html.escape(back)}</a>')]
    # And the folder this is in, when that is a folder listed here and not
    # the object or one of its subtasks, so a file opened out of `source-code`
    # has the way back to `source-code` on it.
    inside = "/".join(parts[:-1])
    if inside and not objecttree.is_a_task(parts[-2], inside_a_task=True):
        links.append(f'<a href="{html.escape(doc_url(rel, inside), quote=True)}">'
                     f'<span aria-hidden="true">\u2190</span> {html.escape(parts[-2])}</a>')
    # A folder is a list like the one on the page it is in, and drawn as one:
    # an article's links are a paragraph's, coloured as links, and every line
    # here is one.
    drawn = (f'<section class="oset olist">{drawn}</section>' if word == "folder" else
             f'<article class="odoc{" ofile" if word == "file" else ""}">{drawn}</article>')
    named = (f'<h1 class="oname-big"><span id="fdName">{html.escape(title)}</span>'
             f'{_kind_pill(pill, word)}</h1>')
    # A working folder has its own three dots beside its name (`folder_dots`), and is a folder
    # Rouh can change, unless it is an object of its own, whose own page's dots do that.
    dotted = (word == "folder" and person is not None
              and not (path / objecttree.SIDECAR).exists())
    if dotted:
        named = f'<div class="otitle">{named}{folder_dots(title)}</div>'
    body = (f'<header class="ohead"><p class="oback">{"".join(links)}</p>'
            + ("" if word == "md" and content.on() else
               f'<div class="eyebrow">{"<span class=lc>.md</span>" if word == "md" else word}'
               f' &middot; {html.escape(rel + "/" + name)}</div>')
            + f'{named}'
            f'{_download(rel, name, person) if word == "file" else ""}</header>{drawn}')
    return body, (title if title == parts[-1] or word == "md" and content.on() else f"{title} - {parts[-1]}"), (
        name if dotted else "")


# --------------------------------------------------------------------------
# The markup
# --------------------------------------------------------------------------


def title_at(store: objects.ObjectStore, rel: str, root=None) -> str:
    """What the object filed at this path is called.

    The page's own `<title>`, which is what the browser tab, a bookmark and
    Rouh's breadcrumb all read. It was the folder's last part until 22
    September 2026, so a page whose heading said "Pricing" was titled
    "19.pricing"; the object has a name and this is it. No number in front of
    it: the number is its own badge everywhere it is drawn, and the breadcrumb
    leaves this level out when it would only repeat the one above it. A
    subtask with no row is called what its task's meta calls it
    (`_step_on_disk`).
    """
    here = _object_at(_Tree(store), root, rel)
    return (here["title"] or here["slug"] or "") if here is not None else ""


#: A file read on the canvas - notes, a folder, a plain file - says how tall
#: it is, and Rouh makes the frame that tall and scrolls it with the canvas,
#: so the file runs down the page like any other page and the frame never
#: scrolls on its own (`tasksFlow` in app.js). Petar, 5 October 2026, on his
#: iPad, where a task's .md would not scroll at all (fr_0ce726bbcc5b): "Md
#: content should just go down the page and scroll should be the natural page
#: content". The body is what is measured, not the document: the document is
#: never shorter than the frame, so it would only ever grow.
FLOW_SCRIPT = (
    "<script>/* Put in by Rouh. How tall this page is, for the frame. */\n"
    "(function(){var p;try{p=window.parent}catch(e){return}if(!p||p===window)return;"
    "var last=-1;function say(){var b=document.body;if(!b)return;"
    "var h=Math.ceil(b.getBoundingClientRect().height);if(h===last)return;last=h;"
    "try{p.postMessage({type:'rouh-page-height',height:h},'*')}catch(e){}}"
    "if(window.ResizeObserver)new ResizeObserver(say).observe(document.body);"
    "addEventListener('load',say);addEventListener('resize',say);say()})();</script>")


def _shell(body: str, title: str, at: str | None, data: dict | None = None,
           named: str = "ROUH_TASKS", script: str = SCRIPT) -> bytes:
    """The page, with its style and its script put in rather than linked.

    Three pages come through here and each brings its own script: the task
    browser (`taskbrowser.js`, reading `ROUH_TASKS`), a project's own page
    (`projectpage.js`, reading `ROUH_PROJECT`), and a task's or a step's
    (`taskpage.js`, reading `ROUH_TASK`), whose one control is its Start chat
    button. A note being read brings none.
    """
    from . import rouhlinks
    from .config import config

    said = ""
    if data is not None:
        # `</script` inside a string would close this one; `<!--` would open a
        # comment. Both are escaped, which JSON leaves meaning what it meant.
        blob = (json.dumps(data, ensure_ascii=False)
                .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))
        # A task's or a step's page may carry its decision (`_decision_mount`), drawn
        # by the one component that draws every decision (`decision.js`).
        decides = f"<script>{_asset(DECISION_SCRIPT)}</script>\n" if script == TASK_SCRIPT else ""
        # The icon in front of a task's title, and its picker (`taskicon.js`).
        icons = (f"<script>{_asset(ICON_SCRIPT)}</script>\n"
                 if script in (SCRIPT, TASK_SCRIPT) else "")
        labels = f"<script>{_asset(LABELS_SCRIPT)}</script>\n" if script == SCRIPT else ""
        said = (f"<script>window.{named} = {blob};</script>\n"
                f"<script>{_asset(MENU_SCRIPT)}</script>\n"
                f"{icons}{labels}{decides}"
                f"<script>{_asset(script)}</script>\n")
    sheets = _asset(MENU_SHEET) + _asset(LABELS_SHEET) + _asset(SHEET) + (
        _asset(DECISION_SHEET) if script == TASK_SCRIPT and data is not None else "") + rouhlinks.unmarked(config)
    return pages.with_storage((
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{html.escape(title)}</title>"
        f"<style>{sheets}</style></head>"
        f"<body>{body}{said}</body></html>"
    ).encode(), at)


def _frame(data: dict, framed: bool) -> str:
    """The page around the board: the search and the buttons."""
    tasks = len(data["tasks"])
    # No heading, no "How this page works" and no Expand all over the search
    # box: Petar had them taken off on 1 October 2026 (fr_0bfea6b4153f), with
    # the line under it that counted the tasks in each column, so the list
    # starts higher on a phone. What the page is is said by the Rouh bar it
    # sits under, and by its own title.
    read = "" if framed else (
        '<p class="readonly">This page is open at its own address, away from '
        "Rouh, so it is read only: nothing on it can be moved or renamed from "
        f"{w("here. Open the task browser in Rouh to change anything.</p>")}")
    # The search, and on its line what is not a filter: Save view, Manage
    # projects and [?], which shows the keyboard's line under it, hidden until
    # pressed. Petar, 22 October 2026 (fr_d2222b1e45af): "This button along
    # with manage projects and [?] for keyboard shortcuts should be on the line
    # of the search. This way filter will be only filter, and the line with
    # keyboard shortcuts will be hidden by default."
    new = ('<button type="button" class="tool newitem" id="newItem" data-about="Makes an empty page and '
           'opens it with the caret at the top: type its name, then what it says. Rouh files it into the project it '
           'fits a little later.">New</button>'
           if framed and content.on() else "")
    tools = new + (
        '<button type="button" class="tool saveview" id="saveView" title="Open the task browser on '
        'this view from now on: the labels hidden with their eye and the filters pressed">'
        'Save view</button>'
        '<button type="button" class="tool manage" id="manageBtn" title="Rename, move between the '
        'columns, add or delete projects">Manage projects</button>' if framed else "") + (
        '<button type="button" class="tool keys" id="keysBtn" aria-expanded="false" '
        'aria-controls="keysLine" title="Keyboard shortcuts" aria-label="Keyboard shortcuts">?</button>')
    return f"""{read}<div class="search" id="search">
  <div class="searchline"><label class="field" for="q">{SEARCH_ICON}<input id="q" type="search" autocomplete="off"
  spellcheck="false" placeholder="Filter by task, step, title or project"><kbd>/</kbd></label>{tools}</div>
  <div class="status" id="keysLine" hidden><span class="hint"><kbd>/</kbd> search <kbd>esc</kbd> clear
  <kbd>&#8593;</kbd><kbd>&#8595;</kbd> move <kbd>&#8592;</kbd><kbd>&#8594;</kbd> column <kbd>space</kbd> expand
  <kbd>enter</kbd> open{w('<span>&middot; drag a task onto a label to add it, onto the &times; of the one pressed to take it off</span>') if framed else ''}</span></div>
  <div class="bar" id="bar" role="toolbar" aria-label="Filters"></div>
</div>
<main>
  <div id="notice" class="notice" hidden></div>
  <div id="board" class="board"></div>
  <div id="empty" hidden>{"Nothing matches. Clear the search, or press Esc to see every project."
                          if tasks else "Nothing has been filed into this workspace yet."}</div>
</main>
<div id="menu" class="menu" role="menu" hidden></div>
<div id="toast" class="toast" role="status" aria-live="polite" hidden></div>"""


def _store() -> objects.ObjectStore:
    store = objects.shared_store(even_when_off=True)
    if store is None:
        raise pages.Refused("The object store is not open on this machine.")
    return store


def _ready(root, repair: bool = True) -> objects.ObjectStore:
    if not has_tree(root):
        raise pages.Refused(
            "There is no workspace on this machine that Rouh can draw: no "
            f"{objecttree.MAP_FILE} under {root or 'nowhere'}.")
    store = _store()
    objecttree.ensure_imported(root, store)
    # And the repairs, in the same breath, because this is the one place that
    # reads the whole tree and there is no longer a heading on the page for
    # what is wrong with it to show up under (`objecttree.tidy`). It writes
    # nothing when there is nothing wrong, which is every call after the
    # first. A reader of one task's rows asks for none (`taskshare._here`).
    if repair:
        objecttree.tidy(root, store)
    return store


def index_page(root, at: str | None = None, names=(), person=None) -> bytes:
    """The whole page, ready to be framed on the canvas.

    `at` is the address Rouh is framing it at, and is None when the page was
    asked for at its own address. Only a framed page can save anything, so it
    is also what decides whether the buttons that write are drawn at all.
    `names` is what the signed-in person is called, and `person` who they are
    (`index_data`).
    """
    store = _ready(root)
    data = index_data(store, root, names, person)
    data["framed"] = at is not None
    return _shell(_frame(data, at is not None), "The workspace", at, data)


def task_page(root, rel: str, raw: str = "", at: str | None = None,
              doc: str = "", names=(), person=None) -> bytes:
    """One object's own page, drawn from the rows the same way the index is.

    The browser links a task with no page of its own here, and so does a thread
    that is a task being opened from the rail, which asks for
    ``/workspace/_task/<the task>/``.

    ``raw`` is the address as it arrived, still encoded, and is checked before
    anything is done with it: an encoded slash, backslash, percent sign, dot or
    NUL is never followed, so nothing here can be decoded twice into a path
    somewhere else. ``pages.check`` makes the same refusal for a file, and this
    is the one route under ``/workspace/`` that does not go through it.

    ``names`` is what the signed-in person is called, for the panel at the top
    of a waiting task that says what it waits on them for (`_waiting_panel`).
    ``person`` is who is signed in, whose steps set for a time a goal's
    own page reads (`goal_data`).
    """
    low = (raw or "").lower()
    if any(token in low for token in pages.ENCODED):
        raise pages.Refused(
            "The address holds an encoded slash, backslash, percent sign, dot or NUL, "
            "which is never followed."
        )
    store = _ready(root)
    rel = "/".join(part for part in str(rel or "").split("/") if part)
    if rel and root and not (Path(root) / rel).is_dir():
        # A folder that is not there any more, though a row may still name it:
        # a job renamed `68.untitled-task` to `68.bluf-proposal` on 28 September
        # 2026, and for seven minutes every press on task 68 drew an empty page
        # under its old name, or a 404 for its step, until a reload read the
        # disk again. The rows follow the disk first, so `moved_to` can say
        # where it went and the page is redirected there (`workspace_page`).
        from . import conversations

        try:
            conversations.reconcile(str(root))
        except Exception:
            log.exception("the rows could not be brought up to date for %s", rel)
        # A row that still names it after that is a subtask whose folder went
        # and whose row stayed: 75-02's folder was moved into task 62 on 30
        # September 2026 under a row of its own, and task 75 went on listing
        # 75-02 as "Nothing in it yet". Its page was this 404, with no name and
        # no three dots, so the one thing it was good for, deleting it, could
        # not be done. Petar (fr_bb3ff32f17b9): "when there is nothing in it,
        # I still have to have the title and the three dots and the delete
        # option". So it is drawn from its row like any other, empty.
        try:
            kept = store.by_folder("task", rel)
        except Exception:
            log.exception("could not look up a row for the missing folder %s", rel)
            kept = None
        if kept is None:
            raise pages.Missing(f"There is nothing filed at {rel} in the workspace.")
    if doc == GOAL_DOC and _is_goal_folder(root, rel):
        # A goal's own page: the goal whole, not its notes read.
        return goal_page(store, root, rel, at, person)
    if doc == _explainer_doc():
        # A step's explainer, drawn from the step (`step_explainer`).
        return step_explainer(store, root, rel, at)
    if doc == _yours_doc():
        # A step's How to do it page, the person's own (`step_yours`).
        return step_yours(store, root, rel, at)
    if doc:
        # One of its files, read, rather than the object itself.
        got = build_doc(store, root, rel, doc, person)
        if got is None:
            raise pages.Missing(f"There is nothing filed at {rel} in the workspace.")
        if got[2]:
            # A working folder: its three dots, which hand each press to Rouh (`folderpage.js`).
            return _shell(got[0] + (FLOW_SCRIPT if at is not None else ""), got[1], at,
                          {"doc": got[2], "framed": at is not None}, named="ROUH_FOLDER",
                          script=FOLDER_SCRIPT)
        return _shell(got[0] + (FLOW_SCRIPT if at is not None else ""), got[1], at)
    # Every task's row and meta from one read each, rather than queries a step: a task of 77
    # steps asked 427 queries, 2.0 s of its page (20 December 2026). Drawing writes no meta.
    from . import objects as _objects, taskmeta as _taskmeta

    with _objects.read_once(), _taskmeta.read_once():
        body = build_task(store, root, rel, names, person)
    if body is None:
        raise pages.Missing(f"There is nothing filed at {rel} in the workspace.")
    title = title_at(store, rel, root) or rel.split("/")[-1] or "The workspace"
    said = project_data(store, root, rel, at is not None)
    if said is not None:
        return _shell(body, title, at, said, named="ROUH_PROJECT",
                      script=PROJECT_SCRIPT)
    task = talked_in(store, rel)
    if task is None:
        return _shell(body, title, at)
    # A task's page: its Start chat button, which is Rouh's to act on and so
    # is not drawn at the page's own address, where there is no Rouh around
    # it. `about` is what a screen reader hears the chat is about: a subtask's
    # page starts a chat of the subtask's own (`taskChat` in app.js, since 29
    # September 2026, fr_3113364c29fa), and only a folder inside a step that
    # is not a subtask itself is still talked about in its task.
    if (task.folder or "") != rel:
        try:
            own = store.by_folder("task", rel)
        except Exception:
            log.exception("could not look up the subtask at %s", rel)
            own = None
        if own is not None:
            task = own
    if (task.folder or "") == rel:
        from . import subtasknotes

        step = subtasknotes.step_number(task) if task.number is None else ""
        about = f"{w("subtask ")}{step}" if step else w("this task")
    else:
        about = f"{w("task ")}{task.number}" if task.number is not None else w("its task")
    said = {"task": task.id, "about": about, "framed": at is not None}
    return _shell(body, title, at, said, named="ROUH_TASK", script=TASK_SCRIPT)


def moved_to(rel: str) -> str | None:
    """Where a numbered task's folder is now, when `rel` names where it was.

    A new task is made in `unfiled/` and filed into a project a moment later,
    and the tidy that files it runs inside the very request that asks for its
    page (`_ready`). Goal 67 was made on 27 September 2026, its page was asked
    for at `unfiled/67.meetings-capture-in-unified-system`, and that request
    moved it to `private/misc/` before it looked, so the person who had just
    made it was shown "not found". The number is what does not change when the
    folder does (`addressing.inside`), so the same path under wherever the task
    is now is the page that was meant. None when nothing moved.
    """
    store = objects.shared_store(even_when_off=True)
    parts = [part for part in str(rel or "").split("/") if part]
    task_at = addressing._task_at(parts)
    if store is None or task_at < 0:
        return None
    row = addressing._by_number(store, parts[task_at])
    folder = str(getattr(row, "folder", "") or "")
    if not folder or folder == "/".join(parts[:task_at + 1]):
        return None
    return "/".join([folder] + parts[task_at + 1:])


def goal_page(store: objects.ObjectStore, root, rel: str, at: str | None,
              person=None) -> bytes:
    """A goal's own page: its streams side by side, and what each waits on the
    person for, with what has been prepared for it (`goalpage.js`).

    At its task's `goal.md` (`goals.PAGE`), so it is opened from the task's
    page as a page is, has an address of its own, and the breadcrumb and Back
    treat it as one thing inside the task. What the person wrote, which is
    that file, is on it too."""
    task = store.by_folder("task", rel)
    goal = goal_data(task, person) if task is not None else None
    if goal is None:
        raise pages.Missing(f"There is no goal at {rel}.")
    goal["framed"] = at is not None
    goal["task_href"] = _own_page({"folder": rel})
    # Petar, 27 September 2026 (fr_11a135ffd563): "I can read 4 times the same
    # thing. up top is the task name. and it also says the goal. and it also
    # gives me the navigation to the two places upwards." So in Rouh, whose
    # bar above says all of that, the page opens on what he wrote and when it
    # is due, and nothing else. Opened at its own address, with no bar above
    # it, the way back to the task is the one thing kept.
    back = ""
    if at is None:
        shown = f"{w("Task ")}{task.number} · " if task.number is not None else w("Task · ")
        back = (f'<p class="oback"><a href="{html.escape(goal["task_href"], quote=True)}">'
                f'<span aria-hidden="true">←</span> {html.escape(shown + task.title)}</a></p>')
    body = (f'<header class="ohead gphead">{back}<div class="gp-top">'
            f'<div class="gp-about" id="goalAbout"></div>'
            f'<div class="gm-due" id="goalDue"></div></div></header>'
            f'<div class="gp" id="goalPage"><p class="none">Drawing the goal&hellip;</p></div>')
    return _shell(body, "Goal", at, goal, named="ROUH_GOAL", script=GOAL_SCRIPT)


#: How each part of a step stands, as the goal's page and the explainer say it
#: (`goals.part_states`, `PART` in goalpage.js), and the mark beside it.
PART_WORDS = {"todo": "To do", "doing": "Doing", "done": "Done", "blocked": "Blocked: needs you",
              # The person's part of a step that asks nothing of them (`goals.part_states`).
              "nothing": "Nothing asked of you"}
PART_MARK = {"todo": "", "doing": "", "done": "\u2713", "blocked": "!"}


def _explainer_doc() -> str:
    from . import goals

    return goals.EXPLAINER_DOC


def _yours_doc() -> str:
    from . import goals

    return goals.YOURS_DOC


def _part_mark(state: str) -> str:
    return (f'<span class="gp-mark m-{html.escape(state)}" aria-hidden="true">'
            f'{PART_MARK.get(state, "")}</span>')


def _where_html(where: str) -> str:
    """Where the person does a step: a link when it is an address, else its words."""
    if re.match(r"https?://\S+$", where or ""):
        return (f'<a href="{html.escape(where, quote=True)}" target="_blank" '
                f'rel="noopener noreferrer">{html.escape(where)}</a>')
    return html.escape(where or "")


def step_explainer(store: objects.ObjectStore, root, rel: str, at: str | None) -> bytes:
    """A step of a goal explained, as a page: what Rouh does in it and what it
    made, then what the person does, where, and the steps to take.

    Petar, 27 September 2026 (fr_e2dde690a576), on the goal's page: "A link to
    the results (html explainer page in this subtask. currently. i am getting
    md file, which I don't like.)" and "what is required of me to do, link to
    where I do it, steps described etc. that should be an html explainer page
    prepared for that task". So the goal's page links here from Rouh's part
    and from his, and the Markdown Rouh wrote is drawn inside it, never opened
    as a file. Drawn fresh each time, so it never disagrees with the step."""
    from . import goals, steps

    task = store.by_folder("task", rel)
    found = goals.of_step(task) if task is not None else None
    if found is None:
        raise pages.Missing(f"There is no step of a goal at {rel}.")
    v, s = found
    goal_href = doc_url(v["folder"], GOAL_DOC) if v["folder"] else ""
    esc = html.escape

    def state(words_of: str) -> str:
        return (f'{_part_mark(words_of)}<span class="gx-state s-{esc(words_of)}">'
                f'{esc(PART_WORDS.get(words_of, words_of))}</span>')

    def parts_list(parts: list, rouh: bool) -> str:
        if not parts:
            return ""
        lis = []
        for x in parts:
            st = x["rouh_state"] if rouh and x["rouh_state"] else x["your_state"]
            how = f'<span class="gx-part-how">{esc(x["how"])}</span>' if x["how"] else ""
            go = (f'<a class="gx-part-go" href="{esc(x["explainer"], quote=True)}">'
                  f'{"What it made" if rouh else "Open"}</a>' if x["explainer"] else "")
            lis.append(f'<li>{_part_mark(st)}<span class="gx-part-t">{esc(x["title"])}</span>'
                       f'<span class="gx-state s-{esc(st)}">{esc(PART_WORDS.get(st, st))}</span>'
                       f'{go}{how}</li>')
        return f'<ol class="gx-parts">{"".join(lis)}</ol>'

    rouh_parts = [x for x in s["parts"] if x["who"] in ("rouh", "together")]
    your_parts = [x for x in s["parts"] if x["who"] != "rouh"]
    body = []
    if s["rouh_state"] or rouh_parts:
        made = ""
        folder = goals._folder(task)
        if folder is not None and (folder / steps.STEP_FILE).is_file():
            try:
                drawn = docview.step_html(_read_head(folder / steps.STEP_FILE, DOC_LONGEST))[0]
            except (ValueError, TypeError):
                drawn = ""
            made = f'<div class="odoc gx-doc">{drawn}</div>' if drawn else ""
        others = [f for f in s["prepared"]["files"]
                  if f["name"] not in (steps.STEP_FILE, goals.EXPLAINER)]
        if others:
            made += ('<ul class="gx-files">' + "".join(
                f'<li><a href="{esc(f["href"], quote=True)}">'
                f'{"Open the page " if f["page"] else "Read "}{esc(f["name"])}</a></li>'
                for f in others) + "</ul>")
        if not made:
            made = ('<p class="gx-none">Nothing made yet. What Rouh finds or makes for this '
                    'step shows here.</p>' if s["rouh_state"] else "")
        # What Rouh gets ready for his part, when the step says (`goals.plan_problems`).
        how = (f'<p class="gx-p">{esc(s["prep"] or s["how"])}</p>'
               if (s["prep"] or s["how"]) and s["rouh_state"] else "")
        body.append(
            f'<section class="gx-sec" id="rouh"><h2 class="gx-h">What Rouh does'
            f'{state(s["rouh_state"]) if s["rouh_state"] else ""}</h2>{how}'
            f'{parts_list(rouh_parts, True)}'
            + (f'<h3 class="gx-sub">What Rouh made</h3>{made}' if made else "")
            + '</section>')
    you = [f'<p class="gx-p gx-need">{esc(s["your_words"])}</p>']
    if not s["your_state"]:
        # Nothing is asked of him in this step (`goals.part_states`).
        you = []
    if s.get("options") and s["your_state"] != "done":
        you.append('<ul class="gp-options" aria-label="The options">' + "".join(
            f"<li>{esc(o)}</li>" for o in s["options"]) + "</ul>")
    if (s["how"] and (s["prep"] or not s["rouh_state"])
            and s["how"] != s["your_words"]):
        you.append(f'<p class="gx-p">{esc(s["how"])}</p>')
    if s["where"]:
        you.append(f'<p class="gx-where"><strong>Where</strong> {_where_html(s["where"])}</p>')
    if your_parts:
        you.append(f'<h3 class="gx-sub">Steps to take</h3>{parts_list(your_parts, False)}')
    if s["outcome"] and s["your_state"] != "done":
        you.append(f'<p class="gx-when"><strong>Complete when</strong> {esc(s["outcome"])}</p>')
    if s["your_state"]:
        body.append(f'<section class="gx-sec gx-you" id="you"><h2 class="gx-h">What you do'
                    f'{state(s["your_state"])}</h2>{"".join(you)}</section>')
    if s["challenge"] or s["solution"]:
        hard = ""
        if s["challenge"]:
            hard += f'<dt class="h-hard">Hard part</dt><dd>{esc(s["challenge"])}</dd>'
        if s["solution"]:
            hard += f'<dt class="h-fix">What to do</dt><dd>{esc(s["solution"])}</dd>'
        body.append(f'<dl class="goal-hard gx-hard">{hard}</dl>')
    links = []
    if goal_href:
        links.append(f'<a href="{esc(goal_href, quote=True)}">The goal</a>')
    own = _own_page({"folder": rel})
    if own:
        links.append(f'<a href="{esc(own, quote=True)}">The step&rsquo;s own page</a>')
    body.append(f'<p class="gx-foot">{" &middot; ".join(links)}</p>')
    back = f'Goal &middot; {esc(v["title"])}'
    head = (f'<header class="ohead gphead"><p class="oback"><a href="{esc(goal_href, quote=True)}">'
            f'<span aria-hidden="true">&larr;</span> {back}</a></p>'
            f'<div class="eyebrow">step {esc(s["n"])} of the goal</div>'
            f'<h1 class="oname-big"><span>{esc(s["title"])}</span></h1></header>')
    return _shell(head + f'<div class="gx">{"".join(body)}</div>', s["title"], at)


def step_yours(store: objects.ObjectStore, root, rel: str, at: str | None) -> bytes:
    """A step of a goal as the person's own page: what they do, where, the
    steps to take, the hard part, a place to write and pick, and Mark as
    complete.

    Petar, 27 September 2026 (fr_6acc50075110), on the goal's page, whose
    Results and How to do it both opened Rouh's research: "How to do it,
    should be an entirely different HTML page that has instructions and
    inputs for me. that's where "Mark as complete" should be if I don't want
    to do anything." So the research stays on the explainer, linked from
    here, and this page is drawn from the step alone. What he writes and the
    option he picks are kept on the step (`goals.NOTE`, `goals.CHOICE`) and
    Rouh reads them with the plan. The buttons are drawn hidden and
    `taskpage.js` shows them and hands each press up, as on a step's own
    page (`_goal_step_panel`)."""
    from . import goals

    task = store.by_folder("task", rel)
    found = goals.of_step(task) if task is not None else None
    if found is None:
        raise pages.Missing(f"There is no step of a goal at {rel}.")
    v, s = found
    goal_href = doc_url(v["folder"], GOAL_DOC) if v["folder"] else ""
    esc = html.escape
    done = s["status"] == "done" and not s.get("hollow")
    body = []

    need = [f'<p class="gx-p gx-need">{esc(s["your_words"])}</p>']
    if s["where"]:
        need.append(f'<p class="gx-where"><strong>Where</strong> {_where_html(s["where"])}</p>')
    if s.get("your_steps"):
        need.append(_your_steps_html(s["your_steps"], done or at is None))
    your_parts = [x for x in s["parts"] if x["who"] != "rouh"]
    if your_parts:
        lis = []
        for x in your_parts:
            st = x["your_state"]
            go = (f'<a class="gx-part-go" href="{esc(x["yours_page"], quote=True)}">Open</a>'
                  if x.get("yours_page") else "")
            how = f'<span class="gx-part-how">{esc(x["how"])}</span>' if x["how"] else ""
            lis.append(f'<li>{_part_mark(st)}<span class="gx-part-t">{esc(x["title"])}</span>'
                       f'<span class="gx-state s-{esc(st)}">{esc(PART_WORDS.get(st, st))}</span>'
                       f'{go}{how}</li>')
        need.append(f'<h3 class="gx-sub">Steps to take</h3><ol class="gx-parts">{"".join(lis)}</ol>')
    if s["how"] and not s["rouh_state"] and s["how"] != s["your_words"]:
        need.append(f'<h3 class="gx-sub">How</h3><p class="gx-p">{esc(s["how"])}</p>')
    if s["outcome"] and not done:
        need.append(f'<p class="gx-when"><strong>Complete when</strong> {esc(s["outcome"])}</p>')
    if s["rouh_state"] and s["explainer"]:
        need.append(f'<p class="gx-when"><strong>Rouh&rsquo;s research</strong> '
                    f'<a href="{esc(s["explainer"], quote=True)}">Results</a></p>')
    # A step of Rouh's alone asks nothing of him, and says so rather than
    # drawing an empty To do (fr_5404edbbea30).
    mine = s["your_state"] or "nothing"
    body.append(f'<section class="gx-sec gx-you" id="you"><h2 class="gx-h">What you do'
                f'{_part_mark(mine)}<span class="gx-state s-{esc(mine)}">'
                f'{esc(PART_WORDS.get(mine, mine))}</span></h2>'
                f'{"".join(need)}</section>')
    if s["challenge"] or s["solution"]:
        hard = ""
        if s["challenge"]:
            hard += f'<dt class="h-hard">Hard part</dt><dd>{esc(s["challenge"])}</dd>'
        if s["solution"]:
            hard += f'<dt class="h-fix">What to do</dt><dd>{esc(s["solution"])}</dd>'
        body.append(f'<dl class="goal-hard gx-hard">{hard}</dl>')

    # What he writes and picks, and the one button that closes the step.
    inputs = []
    if s.get("options"):
        picks = "".join(
            f'<label class="gy-pick"><input type="radio" name="ogsChoice" '
            f'value="{esc(o, quote=True)}"{" checked" if o == s.get("choice") else ""}'
            f'{" disabled" if done else ""}> <span>{esc(o)}</span></label>'
            for o in s["options"])
        # Other, and what he wants in his own words. Petar, 28 September 2026
        # (fr_ffe5cf02cd16), on step 67-01, whose options were three
        # transcription engines and whose answer was Recall.ai and Soniox: "in
        # this case I want something else. So I have to have "OTHER" option so
        # we can keep going". His words go up as the choice itself
        # (`goals.CHOICE`), so a choice that is none of the options is one.
        own = s.get("choice") or ""
        other = bool(own) and own not in s["options"]
        off = " disabled" if done else ""
        picks += (f'<label class="gy-pick"><input type="radio" name="ogsChoice" value="" '
                  f'id="ogsOtherPick"{" checked" if other else ""}{off}> <span>Other</span></label>'
                  f'<div class="gy-other" id="ogsOtherBox"{"" if other else " hidden"}>'
                  f'<textarea id="ogsOther" rows="2" maxlength="400" aria-label="What you want '
                  f'instead"{off} placeholder="What you want instead, in your own words">'
                  f'{esc(own) if other else ""}</textarea></div>')
        inputs.append(f'<fieldset class="gy-picks"><legend>Your choice</legend>{picks}</fieldset>')
    inputs.append(
        '<label class="gy-field" for="ogsNote"><span>Your notes</span>'
        f'<textarea id="ogsNote" rows="4" maxlength="{goals.MAX_NOTE}"'
        f'{" disabled" if done else ""} placeholder="What you found, decided or did, or why '
        f'you are leaving it. Rouh reads this with the plan.">{esc(s.get("note") or "")}'
        '</textarea></label>')
    if done:
        acts = ('<button type="button" class="ogs-btn" data-goal-act="undone">Reopen</button>')
    elif not s["your_state"]:
        # Nothing of his to complete: Rouh completes it when it has done it.
        acts = ('<button type="button" class="ogs-btn" data-goal-act="note">Save</button>')
    else:
        acts = ('<button type="button" class="ogs-btn primary" data-goal-act="done">'
                'Mark as complete</button>'
                '<button type="button" class="ogs-btn" data-goal-act="note">Save</button>')
    body.append(f'<section class="gx-sec gy-mine" aria-label="Your inputs">'
                f'<h2 class="gx-h">Your inputs</h2>{"".join(inputs)}'
                f'<div class="ogs-acts" id="ogsActs" hidden>{acts}</div>'
                + ('' if at is not None else
                   '<p class="gx-none">Open this page in Rouh to save or complete it.</p>')
                + '</section>')
    links = []
    if goal_href:
        links.append(f'<a href="{esc(goal_href, quote=True)}">The goal</a>')
    own = _own_page({"folder": rel})
    if own:
        links.append(f'<a href="{esc(own, quote=True)}">The step&rsquo;s own page</a>')
    body.append(f'<p class="gx-foot">{" &middot; ".join(links)}</p>')
    back = f'Goal &middot; {esc(v["title"])}'
    head = (f'<header class="ohead gphead"><p class="oback"><a href="{esc(goal_href, quote=True)}">'
            f'<span aria-hidden="true">&larr;</span> {back}</a></p>'
            f'<div class="eyebrow">step {esc(s["n"])} of the goal &middot; how to do it</div>'
            f'<h1 class="oname-big"><span>{esc(s["title"])}</span></h1></header>')
    data = {"framed": at is not None, "task": task.id, "about": s["title"]}
    # Named for what it is, so the canvas's breadcrumb says it under the step.
    return _shell(head + f'<div class="gx">{"".join(body)}</div>', "How to do it", at, data,
                  named="ROUH_TASK", script=TASK_SCRIPT)


def _step_words_html(text: str) -> str:
    """One of the person's steps: its words, with `code` drawn as code and a
    web address as a link that opens beside Rouh."""
    out = []
    for i, bit in enumerate(re.split(r"`([^`]+)`", text or "")):
        if i % 2:
            out.append(f"<code>{html.escape(bit)}</code>")
            continue
        at = 0
        for m in re.finditer(r"https?://[^\s<>\"')]+[^\s<>\"').,;:!?]", bit):
            out.append(html.escape(bit[at:m.start()]))
            out.append(f'<a href="{html.escape(m.group(0), quote=True)}" target="_blank" '
                       f'rel="noopener noreferrer">{html.escape(m.group(0))}</a>')
            at = m.end()
        out.append(html.escape(bit[at:]))
    return "".join(out)


def _your_steps_html(items: list, shut: bool) -> str:
    """The person's part as steps to tick, in order, with how many are ticked
    (`goals.YOUR_STEPS`). Petar, 28 September 2026 (fr_84b6c5266a52): "step
    by step instructions on all the points. and ability to check "complete"
    on each step." A tick is kept the moment it is pressed (`taskpage.js`);
    `shut` draws them unpressable, on a step already complete or opened at
    its own address, where there is no Rouh to keep them."""
    esc = html.escape
    ticked = sum(1 for x in items if x["done"])
    lis = []
    for i, x in enumerate(items):
        lis.append(
            f'<li class="gy-step{" is-done" if x["done"] else ""}"><label class="gy-step-l">'
            f'<input type="checkbox" data-step="{i}" data-text="{esc(x["text"], quote=True)}"'
            f'{" checked" if x["done"] else ""}{" disabled" if shut else ""}>'
            f'<span class="gy-step-n">{i + 1}.</span>'
            f'<span class="gy-step-t">{_step_words_html(x["text"])}</span></label></li>')
    pct = round(100 * ticked / len(items)) if items else 0
    return (f'<div class="gy-steps-w" id="ogsSteps"><div class="gy-steps-head">'
            f'<h3 class="gx-sub">Step by step</h3>'
            f'<span class="gy-count" id="ogsCount" aria-live="polite">{ticked} of '
            f'{len(items)} done</span></div>'
            f'<div class="gy-bar" aria-hidden="true"><span id="ogsBar" style="width:{pct}%">'
            f'</span></div><ol class="gy-steps">{"".join(lis)}</ol></div>')


def goal_data(task, person=None) -> dict | None:
    """A goal whole, for its own page to draw (`goalpage.js`), or None for a
    task that is not a goal. It is the same `goals.view` Rouh is told and
    every open page is handed as the goal changes, so none of them disagree.
    """
    from . import goals, reminders

    folder = goals._folder(task)
    if folder is None or not goals.is_goal(goals._meta(folder)):
        return None
    try:
        by_id = ({r.id: r for r in reminders.rows(person, include_done=False)}
                 if person is not None else {})
        v = goals.view(task, reminders_by_id=by_id)
        if person is not None:
            from . import questcheck

            v = questcheck.for_goal(person, v)
    except Exception:
        log.exception("goal %s could not be read", task.id)
        return None
    v["chat_href"] = addressing.url_for("chat", v["chat"]) if v["chat"] else ""
    return v


def project_data(store: objects.ObjectStore, root, rel: str,
                 framed: bool) -> dict | None:
    """What a project's page hands to its own script, or None for a task.

    Everything the panels open with, so that pressing Edit or Instructions
    shows what is really saved rather than an empty box that would wipe it.
    """
    row = store.by_folder("project", rel)
    if row is None:
        return None
    return {"id": row.id, "name": row.title, "description": row.description or "",
            "instructions": instructions_of(root, rel),
            "folder": rel, "framed": bool(framed),
            "files": _project_files(row.id),
            "files_at": f"/attachments/{files_key(row.id)}/"}


# The panel and row markup of a task's pages, what the page writes back, the
# whole index and one level of a task are modules of their own. They read what
# they need from this one, so they are imported here, at the bottom, once
# everything above is defined, and every name in them that anything else reads
# stays reachable as `objectindex.<name>`, as it was before they moved.
from .objectindex_panels_menus import DOTS_SVG  # noqa: E402
from .objectindex_panels import (  # noqa: E402, F401
    ARCHIVED_PILL, DOWNLOAD_ICON, SLACK_MARK, UPLOAD_SVG, WHOSE_ITEMS, _CHEVRON, _CROSS,
    _GOAL_STATUS, _HANDING_OVER, _PDF_ITEMS, _RUN_ASKING, _RUN_GOING, _SEND_ARROW, _answer_form,
    _answer_goes, _answered_in, _answered_panel, _asking, _asking_panel, _chat_line, _chat_named,
    _decision_mount, _decision_of, _decision_top, _dismiss, _dismissed_line, _dots_line,
    _dots_menu, _download, _file_line, _file_word, _folder_listing, _for_pill, _goal_row,
    folder_dots,
    _goal_step_panel, _is_goal_folder, _item_acts, _item_line, _job_said, _menu_item,
    _plain_file, _said_when, _sent_up, _sent_up_row, _silo_chips, _slack_section, _sources_section,
    _archive_section, _subtask_dots, _subtask_section, _task_dots, _task_files_section, _upload_button,
    _waiting_panel, _whose_items, slack_line)
from .objectindex_whole import index_data  # noqa: E402
from .objectindex_write import (  # noqa: E402, F401
    DESCRIPTION_MAX, FILES_TOLD, NAME_MAX, _colour, _coloured, _delete_project, _describe,
    _described, _drop_file, _drop_task_file, _files_block, _named, _remove_folder,
    SAVED_VIEW, attach_to_project, attach_to_task, change, files_block, icon_change, icon_upload,
    save_view, saved_view)
from .objectindex_level import _chat_rows, _level, _subtasks  # noqa: E402, F401
from .wording import w
