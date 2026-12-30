"""The object rows, read once, and what every page of the task browser asks them.

`_Tree` is the projects and tasks and what owns what, `_Under` the chats, runs
and cards hanging under them. Beside them is what is worked out from a row
alone, and so has to come out the same wherever the row is drawn: its colour,
its icon, its step number, its place in a list, the address of its own page,
and the short date said on its line.

It reads the database through the object store and nothing off the disk.
`objectindex` imports this module at its top, so everything another module
used to read there is still reached as `objectindex.<name>`; this one imports
none of the task browser's other modules.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from urllib.parse import unquote

from . import artifacts, objects, pages, taskicons

#: The task browser's one log, under the name it has always had: its modules
#: all write to it.
log = logging.getLogger("rouh.objectindex")

#: Under `pages.ROUTE`, the address one object's own page is at: the index is
#: `/workspace/` itself and an object is `/workspace/_task/<its folder>/`. No
#: file in the workspace can be reached at either, because `pages.py` serves
#: only the top folders in `pages.TOPS` and this is not one of them.
TASK_PREFIX = "_task/"

#: How many objects deep the page draws before it stops indenting. Depth is
#: enforced on the screen rather than in the schema, and this is the screen.
MAX_DEPTH = 6

#: The colours a category is drawn in, in order. A project takes the one at
#: its place in its own column, so the colours inside a column are always
#: different from one another, which is where they are compared.
PALETTE = ("blue", "amber", "teal", "rose", "violet", "green", "slate")

#: The order the columns are read in, by folder name, and with them the order
#: of the buttons across the top and of the headings in the move menu.
#:
#: Written down rather than worked out, because there is nothing to work it out
#: from: both top-level projects were imported in the same instant and neither
#: carries a number, so the only rule available was the alphabet, and the
#: alphabet puts the private one first. Petar reads work first and said so, and
#: the retired page had the same two names in the same order in its own code
#: (`DEFAULT_SIDES` in the workspace's `_askai/server.py`). A top-level project
#: not named here comes after these, by name.
#:
#: These are **folder names and not titles.** The second column is called
#: Personal on screen since 23 September 2026, and its folder is still
#: `private/`: a folder name is the address of every page under it and of every
#: link into it, and RENAME.md's rule is that what a person reads changes and
#: what a machine reads does not.
COLUMNS = ("work", "private")

#: How a task's state is said on its pill. `open` is every task nobody has said
#: anything about, so the page draws no pill for it.
STATE_WORDS = {"waiting": "Waiting", "done": "Done", "open": "Open",
               # Waiting, and answered from its page: on the job now (`_asking`).
               "answered": "Answered",
               # A goal's step Rouh marked done with nothing made (`goals.is_hollow`).
               "hollow": "Nothing made"}


def stamp(when: float, now: datetime) -> str:
    """`12 Aug`, or `12 Aug 25` once the year stops being obvious."""
    if not when:
        return ""
    at = datetime.fromtimestamp(when)
    tail = "" if at.year == now.year else f" {at:%y}"
    return f"{at.day} {at:%b}{tail}"


def _step_number(row) -> str:
    """What a step is called on its line: `19-04` out of `19-04.packages`.

    A step has no `number` of its own - step numbers repeat across the
    workspace and `task.number` is unique - so the name is where it is, and a
    folder that is not named that way simply has none.
    """
    slug = str(row.get("slug") or "")
    head = slug.split(".", 1)[0]
    return head if head and head.replace("-", "").isdigit() else ""


def _sorting(row) -> tuple:
    """Newest first: the highest number, then the folder name.

    Highest number first rather than by date, which is what the retired page
    settled on and for the reason it wrote down: it does not reshuffle the
    whole column when somebody edits an old file. That is still the rule for
    a task's steps, which are a sequence, and not for the tasks on the board,
    which go by when they were last worked on (`index_data`).

    A task has its number on it. A step has none - step numbers repeat across
    the workspace and `task.number` is unique - so its number is the one in its
    folder name, and a folder not named that way sorts last.
    """
    number = row.get("number")
    if number is None:
        head = _step_number(row).replace("-", "")
        number = int(head) if head.isdigit() else -1
    return (-number, str(row.get("slug") or ""))


def _projects_in_order(tree) -> list[tuple[dict, str]]:
    """Every project under a column, with the column it is in, in the order
    the page lists them: by name, not newest first, because a column's buttons
    are read as a list and a reader looking for Research wants it where R is,
    each followed by the projects inside it. The columns themselves are not
    in it: a column is not a category and has no colour."""
    out: list[tuple[dict, str]] = []

    def walk(ident: str, side: str, depth: int) -> None:
        if depth > 12:
            return
        for row in sorted(tree.kids(ident, "project"),
                          key=lambda r: (r["title"] or r["slug"] or "").lower()):
            out.append((row, side))
            walk(row["id"], side, depth + 1)

    for top in tree.tops():
        walk(top["id"], top["id"], 0)
    return out


def project_colors(tree, picked: dict[str, str] | None = None) -> dict[str, str]:
    """The colour of every project inside a column, by id: the one picked by
    hand in Manage projects (`project.color`) when there is one, and otherwise
    the one its place in its column gives it, from `PALETTE`. Each is a name
    from `PALETTE` or `#rrggbb`, the two forms `_coloured` lets through. This
    is the one place a project's colour is worked out, so everything that
    draws a project draws it the same.
    A column (Work, Personal) has none, and is not in it."""
    if picked is None:
        picked = {}
    out: dict[str, str] = {}
    seats: dict[str, int] = {}
    for row, side in _projects_in_order(tree):
        seat = seats.get(side, 0)
        seats[side] = seat + 1
        out[row["id"]] = picked.get(row["id"]) or PALETTE[seat % len(PALETTE)]
    return out


def task_faces(store: objects.ObjectStore, ids) -> dict[str, dict]:
    """How each of these tasks looks wherever it is shown, by id: its icon as the pages are sent
    it (`taskicons.shown`) and `color`, the colour of the nearest project above it
    (`project_colors`), or "" for one straight in a column. One read of the tree for all of them."""
    wanted = [i for i in dict.fromkeys(ids or ()) if i]
    if not wanted:
        return {}
    tree = _Tree(store)
    colours = project_colors(tree, store.colors())
    out: dict[str, dict] = {}
    for ident in wanted:
        row = tree.rows.get(ident)
        if row is None:
            continue
        colour, up, depth = "", tree.owner.get(ident), 0
        while up and depth < 24:
            if up in colours:
                colour = colours[up]
                break
            up, depth = tree.owner.get(up), depth + 1
        out[ident] = dict(_icon_of(tree.icons, row), color=colour)
    return out


def task_face_at(store: objects.ObjectStore, rel: str) -> dict:
    """How the task at a folder is named in Back's list and the tab (`navFaces`, app/address.js): its
    emoji `icon` ("" for a picture, which words cannot show), the `project` it is filed in, by name, its
    `color` (`project_colors`), and `steps`, each step's emoji by its folder. {} when no row is there."""
    rel = (rel or "").strip().strip("/")
    tree = _Tree(store)
    row = next((r for r in tree.rows.values() if r.get("type") == "task" and (r.get("folder") or "") == rel), None)
    if row is None:
        return {}
    colours = project_colors(tree, store.colors())
    project, colour, up, depth = "", "", tree.owner.get(row["id"]), 0
    while up and depth < 24:
        above = tree.rows.get(up) or {}
        if not project and above.get("type") == "project":
            project = str(above.get("title") or "")
        if not colour and up in colours:
            colour = colours[up]
        if project and colour:
            break
        up, depth = tree.owner.get(up), depth + 1
    steps = {str(tree.rows[k].get("folder") or ""): _icon_of(tree.icons, tree.rows[k])["icon"]
             for k in tree.under.get(row["id"], []) if tree.rows.get(k, {}).get("type") == "task"}
    return {"icon": _icon_of(tree.icons, row)["icon"], "project": project, "color": colour, "steps": steps}


class _Tree:
    """The rows and the `owns` links, read once and asked many times."""

    def __init__(self, store: objects.ObjectStore) -> None:
        self.rows = {row["id"]: row for row in store.objects()}
        # Every task's and step's icon (`rouh/taskicons.py`), which the `object` view has not.
        self.icons = store.task_icons()
        self.under: dict[str, list[str]] = {}
        self.owner: dict[str, str] = {}
        # The chats each task holds, which are not in the tree but are where
        # the work on a task is talked through (`_worked_on`).
        self.chats: dict[str, list[str]] = {}
        for src_type, src_id, dst_type, dst_id in store.owns_edges():
            if dst_type in objects.NESTS and dst_id in self.rows and src_id in self.rows:
                self.under.setdefault(src_id, []).append(dst_id)
                self.owner[dst_id] = src_id
            elif src_type == "task" and dst_type == "chat":
                self.chats.setdefault(src_id, []).append(dst_id)

    def kids(self, ident: str, type: str | None = None) -> list[dict]:
        found = [self.rows[k] for k in self.under.get(ident, [])
                 if type is None or self.rows[k]["type"] == type]
        return sorted(found, key=_sorting)

    def tops(self) -> list[dict]:
        """The projects at the top, which is what a column is, in `COLUMNS`."""
        def where(row) -> tuple:
            slug = (row.get("slug") or row.get("folder") or "").lower()
            named = COLUMNS.index(slug) if slug in COLUMNS else len(COLUMNS)
            return (named, (row["title"] or "").lower())

        return sorted((r for r in self.rows.values()
                       if r["type"] == "project" and r["id"] not in self.owner),
                      key=where)


class _Projects(_Tree):
    """The projects alone, which is all `project_colors` asks of a tree: some twenty rows, where the
    whole tree is every task, every icon and every `owns` link."""

    def __init__(self, rows: dict[str, dict], owner: dict[str, str]) -> None:
        self.rows, self.icons, self.chats, self.owner, self.under = rows, {}, {}, {}, {}
        for child, over in owner.items():
            if child in rows and over in rows:
                self.owner[child] = over
                self.under.setdefault(over, []).append(child)


#: What each of these things is in, and what that is in, up to the top; and where every project is.
#: UNION drops a row met twice, so a ring among old rows ends.
_OVER_SQL = """
WITH RECURSIVE up AS (
    SELECT dst_type, dst_id, src_type, src_id FROM link
     WHERE rel = 'owns' AND ((dst_type = %s AND dst_id = ANY(%s)) OR dst_type = 'project')
    UNION
    SELECT l.dst_type, l.dst_id, l.src_type, l.src_id FROM link l
      JOIN up ON l.dst_type = up.src_type AND l.dst_id = up.src_id
     WHERE l.rel = 'owns')
SELECT dst_type, dst_id, src_type, src_id FROM up"""


def colours_over(kind: str, ids) -> tuple[dict[str, tuple[str, str]], object]:
    """What owns each of these things (`{id: (type, id)}`), and a function giving the colour of the
    nearest project at or above an object (`project_colors`), "" for none: the same as reading the
    whole tree (`_Tree`) and climbing it, for two small queries (30 December 2026)."""
    from django.db import connection

    from .models.objects import Project

    owner: dict[str, tuple[str, str]] = {}
    over: dict[str, str] = {}
    with connection.cursor() as cur:
        cur.execute(_OVER_SQL, [kind, list(ids)])
        for dst_type, dst_id, src_type, src_id in cur.fetchall():
            if dst_type == kind:
                owner[dst_id] = (src_type, src_id)
            if dst_type in objects.NESTS:
                over[dst_id] = src_id
    # bounded: the projects alone, some twenty short rows
    rows = {r["id"]: dict(r, type="project") for r in
            Project.objects.values("id", "title", "slug", "number", "folder", "color")}
    colours = project_colors(_Projects(rows, over), {i: r["color"] for i, r in rows.items() if r["color"]})

    def colour(ident: str) -> str:
        depth = 0
        while ident and depth < 24:
            if ident in colours:
                return colours[ident]
            ident, depth = over.get(ident, ""), depth + 1
        return ""

    return owner, colour


def _icon_of(icons: dict[str, str], row) -> dict:
    """A task's icon as the pages are sent it (`taskicons.shown`): `icon`, its emoji, or `img`,
    its picture as a data address."""
    return taskicons.shown(icons.get(row["id"], ""), row.get("title") or row.get("slug") or "")


def _own_page(row) -> str:
    """The object's own page here, or "" for a row with no folder yet.

    Nearly every object has a folder and so has a page here whether or not it
    has built one of its own. A row without one - a task made before its folder
    was written - is a name on the screen and not a link, because the only
    address that could be made for it answers "there is nothing filed there".
    """
    folder = row.get("folder") or ""
    return pages.url_for(TASK_PREFIX + folder) + "/" if folder else ""


class _Under:
    """Everything under one object that is not a folder: its chats, its runs
    and what it has drawn, all the way down.

    The folders - the projects and the tasks - are `_Tree`'s, because they are
    the tree and are drawn nested. These are not nested and are not a tree:
    a chat under task 19 under Acme is in Acme, and what the person
    means by "the chats in this project" is all of them, however deep the task
    that owns one happens to sit. So they are walked down and grouped by kind,
    which is the same answer the project row in the rail counts
    (`conversations.projects`).
    """

    def __init__(self, store: objects.ObjectStore) -> None:
        self._store = store
        self._rows: dict[str, dict] = {}
        #: What every owned artifact's head version says, read the first time
        #: `page_of` is asked and not before: most pages never ask.
        self._bodies: dict[str, str] | None = None
        self.under: dict[tuple[str, str], list[tuple[str, str]]] = {}
        #: The other way round, for every kind and not only the folders: what
        #: holds this. `_mended` climbs it to find the folder an artifact's
        #: file is really in, which is the folder of the task that owns it.
        self.over: dict[tuple[str, str], tuple[str, str]] = {}
        for src_type, src_id, dst_type, dst_id in store.owns_edges():
            self.under.setdefault((src_type, src_id), []).append((dst_type, dst_id))
            self.over[(dst_type, dst_id)] = (src_type, src_id)

    def folder_over(self, kind: str, ident: str, tree: _Tree) -> str:
        """The folder of the nearest thing above this that has one."""
        at: tuple[str, str] | None = self.over.get((kind, ident))
        seen: set[tuple[str, str]] = set()
        while at is not None and at not in seen:
            seen.add(at)
            row = tree.rows.get(at[1])
            if row is not None and (row.get("folder") or ""):
                return str(row["folder"])
            at = self.over.get(at)
        return ""

    def loose(self, kind: str, ident: str) -> dict[str, list[tuple[str, str]]]:
        """What is under this, by kind, with the folders left out."""
        found: dict[str, list[tuple[str, str]]] = {}
        seen: set[tuple[str, str]] = set()

        def walk(at: tuple[str, str], depth: int) -> None:
            if depth > MAX_DEPTH:
                return
            for child in self.under.get(at, ()):
                if child in seen:
                    continue
                seen.add(child)
                if child[0] not in objects.NESTS:
                    found.setdefault(child[0], []).append(child)
                walk(child, depth + 1)

        walk((kind, ident), 0)
        return found

    def own(self, kind: str, ident: str) -> dict[str, list[tuple[str, str]]]:
        """What is under this and not under one of its subtasks, by kind.

        `loose` for one level of a task: a card drawn in a chat the task holds
        is the task's, and a chat a subtask holds is the subtask's, listed on
        its own page and counted on its line (`_level`).
        """
        found: dict[str, list[tuple[str, str]]] = {}
        seen: set[tuple[str, str]] = set()

        def walk(at: tuple[str, str], depth: int) -> None:
            if depth > MAX_DEPTH:
                return
            for child in self.under.get(at, ()):
                if child in seen or child[0] in objects.NESTS:
                    continue
                seen.add(child)
                found.setdefault(child[0], []).append(child)
                walk(child, depth + 1)

        walk((kind, ident), 0)
        return found

    def page_of(self, ident: str) -> str:
        """The workspace page a card shows and nothing else, or "".

        Such a card is that page, put on the screen in a conversation
        (`show_workspace_page`), and it keeps no path of its own - an
        artifact's path is the step file it was filed as. So what it shows is
        read out of its body, and every owned card's body is read at once.
        """
        return _only_a_page(self._heads().get(ident, ""))

    def _heads(self) -> dict[str, str]:
        if self._bodies is None:
            owned = {dst_id for kids in self.under.values()
                     for dst_type, dst_id in kids if dst_type == "artifact"}
            self._bodies = self._store.head_bodies(owned)
        return self._bodies

    def drawn_in(self, idents) -> dict[str, str]:
        """The chat each of these cards was drawn in, where that is known.

        A chat that owns the card drew it. Otherwise the card's own version
        names the message it came after, and that message is one chat's
        (`artifacts.chats_drawn_in`). A card that says neither is in no chat.
        """
        idents = list(idents)
        found = artifacts.chats_drawn_in({one: self._heads().get(one, "") for one in idents})
        for one in idents:
            holder = self.over.get(("artifact", one))
            if holder is not None and holder[0] == "chat":
                found[one] = holder[1]
        return found

    def row(self, kind: str, ident: str):
        """One chat, run or artifact, out of one read of all of that kind.

        All of them at once, the first time one is asked for: the browser and
        the rail both ask for every thing every task holds, and one query per
        thing was hundreds of them on every redraw.
        """
        if kind not in self._rows:
            lister = {"chat": self._store.list_chats, "run": self._store.list_runs,
                      "artifact": self._store.list_artifacts}.get(kind)
            self._rows[kind] = ({one.id: one for one in lister(limit=None)}
                                if lister else {})
        return self._rows[kind].get(ident)


def _only_a_page(body: str) -> str:
    """The workspace path of the one page a card's body shows, or "".

    A card is only a page when, links aside, it is one `frame` block pointing
    at a page of the workspace. The "Ready:" cards jobs drew until 23 September
    2026 have a summary around the page and are cards of their own.
    """
    try:
        spec = json.loads(body) if body else None
    except (TypeError, ValueError):
        return ""
    if not isinstance(spec, dict):
        return ""
    blocks = [b for b in spec.get("blocks") or []
              if isinstance(b, dict) and b.get("block") != "link"]
    if len(blocks) != 1 or blocks[0].get("block") != "frame":
        return ""
    href = str(blocks[0].get("href") or "")
    if not href.startswith(pages.ROUTE):
        return ""
    rel = unquote(href[len(pages.ROUTE):].split("?", 1)[0])
    return "" if not rel or rel.startswith(TASK_PREFIX) else rel


def _within(path: str, folder: str) -> bool:
    """Whether a workspace path is this folder or anything under it."""
    return bool(path and folder) and (path == folder or path.startswith(folder + "/"))


def _over(tree: _Tree, row: dict):
    """What holds this, a row or a subtask that has none, or None."""
    if "over" in row:
        return row["over"]
    return tree.rows.get(tree.owner.get(str(row.get("id") or ""), ""))


def _called(tree: _Tree, row: dict) -> str:
    """Project, Task, or Subtask for a task inside a task."""
    if row.get("type") == "project":
        return "Project"
    over = _over(tree, row)
    return "Subtask" if over is not None and over.get("type") == "task" else "Task"
