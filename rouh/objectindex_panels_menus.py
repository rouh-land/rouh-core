"""The buttons, three dots and menus of a task's own page.

The header's Upload, Add to Active and three dots with everything in their
menu, and the three dots at the end of each line on the page: a file's, a
page's, a chat's and a subtask's. A working folder's are in
`objectindex_panels_files.py`. Every function here gives back markup and writes
nothing; each is reached as `objectindex.<name>`, through `objectindex_panels.py`.
"""
from __future__ import annotations

import html

from . import task_origin
from .objectindex_rows import _its_emoji
from .wording import w


#: An arrow up out of a tray: Upload (`_upload_button`).
UPLOAD_SVG = ('<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" fill="none" '
              'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
              'stroke-linejoin="round"><path d="M12 15V4.5"/><path d="M7.5 9 12 4.5 16.5 9"/>'
              '<path d="M4.5 14.5v4a1.5 1.5 0 0 0 1.5 1.5h12a1.5 1.5 0 0 0 1.5-1.5v-4"/></svg>')


#: The three dots that open a menu, drawn rather than typed: a typed one is an empty box where a font has none.
DOTS_SVG = ('<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true" fill="currentColor">'
            '<circle cx="4" cy="10" r="1.6"/><circle cx="10" cy="10" r="1.6"/><circle cx="16" cy="10" r="1.6"/></svg>')

#: Active's glyph, as on its box in the rail (`rouh/genes`, GROUPS "control").
ROOM_SVG = ('<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" fill="none" '
            'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M13.5 3 5.5 13.5h6L10.5 21l8-10.5h-6z"/></svg>')


def _room_button(what: str, sub: str = "", title: str = "", small: bool = False) -> str:
    """The Control room button on a task's or a subtask's own page, beside Upload,
    and on each subtask's card on its task's page (``sub``, its folder under this one).

    Petar, 13 December 2026: "Rather we should think of how to make it obvious from the chat and
    content that those can be added to control room." Grey with a bolt; once the task is in a group
    Rouh tells the page, which fills it bright blue with that group's icon in the bolt's place
    (`taskpage.js`), exactly as on a chat's and a run's head (30 December 2026). A press hands it up, and Rouh opens
    its Put in box over the page (`taskPageAct`). Drawn hidden: only Rouh's own frame shows it."""
    marks = (f' data-sub="{html.escape(sub, quote=True)}"' if sub else "") + (
        f' data-title="{html.escape(title, quote=True)}"' if title else "")
    said = f"Add this {w(what)} to Active"
    return (f'<button type="button" class="opin tk-room{" tk-room-s" if small else ""}"{marks} hidden '
            f'aria-haspopup="dialog" aria-label="{said}"><span class="tk-room-face" aria-hidden="true">{ROOM_SVG}</span>'
            f'<span class="opin-w">Add to Active</span>'
            f'</button>')


def _upload_button(called: str) -> str:
    """Upload, in the header of a task's or a subtask's own page, before the three dots.

    A button of its own rather than an item in the three dots, which are for
    rarer things: it is the one way a file gets onto the task, and Petar asked
    for it to be there when the task is open (fr_f79f49b86538). It opens the
    browser's own picker, which takes several files at once (`taskpage.js`).
    """
    what = w("subtask" if called == "Subtask" else "task")
    return (f'<button type="button" class="opin oup" id="tkUpload" '
            f'aria-label="Upload files to this {what}" '
            f'title="Upload files to this {what}">{UPLOAD_SVG}'
            f'<span class="opin-w">Upload</span></button>')


def _task_dots(called: str, shelved: bool = False,
               uploads: bool = False, made_for=None, page: str = "", status: str = "") -> str:
    """The three dots at the right of a task's or a subtask's name, and their
    menu: Rename, Move, Archive (or Unarchive, when it is archived), whose task
    it is, and Delete.

    Whose task it is since 15 October 2026 (`rouh/task_origin.py`): the two of
    "This is my task", which brings it back among his own, "Made for someone
    else", which puts it with Others' tasks, and "Made by Rouh", which puts it
    with the tasks Rouh's processes made, that it is not already. What he
    picks is kept, and nothing marks it again.

    Move is second since 29 September 2026 (fr_2c31bc88941c): "We want to be
    able to move any subtask or task to any other task or project." It is
    handed up, and Rouh opens its picker over the page (`moveOpen` in app.js,
    `rouh/moving.py`).

    Archive is between the two since 29 September 2026 (fr_08e097dbe815):
    "From inside it can be a button or in the... options, where rename and
    delete is." It is handed up like Delete, and Rouh archives the task and
    everything under it (`taskPageAct` in app.js, `rouh/archiving.py`).

    Petar, 27 September 2026 (fr_3273da8d3be9), on a task's page: "I see no
    option to delete task. just like a chat, I should have ... and then a menu
    that allows me to rename and delete this task." So it is the chat's menu
    (`menu.js`): Rename first, and Delete last, under a rule, in red. Rename
    edits the name where it is on this page; Delete opens Rouh's one delete
    dialog, which names the task and says what goes with it before anything
    does (`owning.plan`).

    Upload sits before the dots, for a task or a subtask that has a row to
    keep its files under (`_upload_button`), and Add to Active before it. A
    Pin sat here too until 31 December 2026, when Petar had it taken out:
    Active is where work he is on is kept.

    Drawn hidden, and shown by `taskpage.js` when Rouh is around the page to
    hand the press to: at the page's own address nothing can be changed.
    """
    what = w("subtask" if called == "Subtask" else "task")
    up = _upload_button(called) if uploads else ""
    return (f'<div class="obar" id="tkBar" hidden>{_room_button(what)}{up}'
            f'<button type="button" class="odots" id="tkMore" aria-haspopup="menu" '
            f'aria-expanded="false" aria-controls="tkMenu" '
            f'aria-label="What to do with this {what}" '
            f'title="What to do with this {what}">{DOTS_SVG}</button>'
            f'<div class="menu tkmenu" id="tkMenu" role="menu" hidden>'
            f'<button type="button" class="menu-item" id="tkRename" role="menuitem" '
            f'data-icon="rename">Rename</button>'
            f'<button type="button" class="menu-item" id="tkMove" role="menuitem" '
            f'data-icon="move">Move</button>'
            f'{_status_items(status)}'
            # The Control room (`rouh/controlslots.py`): the owner, 13 December 2026, "The
            # subtasks have no way to be added to the control room. And they need to be added.
            # Just like chats." Rouh opens its Put in box over the page (`taskPageAct`).
            f'<button type="button" class="menu-item" id="tkRoom" role="menuitem" '
            f'data-icon="bolt">Add to Active</button>'
            # Rouh Link (task 189): this task as a live page, with another Rouh and its person.
            f'{_live_items(page)}'
            f'{_move_out_items(called, "tk")}'
            f'<button type="button" class="menu-item" id="tkArchive" role="menuitem" '
            f'data-icon="{"unarchive" if shelved else "archive"}" '
            f'data-on="{"false" if shelved else "true"}">'
            f'{"Unarchive" if shelved else "Archive"}</button>'
            f'{_whose_items(made_for)}'
            f'<hr class="menu-rule">'
            f'<button type="button" class="menu-item danger" id="tkDelete" role="menuitem" '
            f'data-icon="delete">Delete</button>'
            f'</div></div>')


def _live_items(page: str = "") -> str:
    """Work on it live with another Rouh (Rouh Link, task 189), in a task's or a subtask's menu.

    With no page of its own it is one press: the task as a live task page (`tkLive`). With its
    `index.html` (``page``) it is a choice of two under that heading: the task as a live task
    page, as before, or this page itself, live (`tkLivePage`, kind `html`, `rouh/link/pagein.py`),
    which another Rouh and its person change with this Rouh's."""
    if not page:
        return (f'<button type="button" class="menu-item" id="tkLive" role="menuitem" '
                f'data-icon="people">Work on it live with another Rouh</button>')
    return (f'<div class="menu-head">Work on it live with another Rouh</div>'
            f'<button type="button" class="menu-item" id="tkLive" role="menuitem" '
            f'{w('data-icon="people">As a live task page</button>')}'
            f'<button type="button" class="menu-item" id="tkLivePage" role="menuitem" '
            f'data-icon="people" data-item="{html.escape(page, quote=True)}">This page, live</button>'
            f'<hr class="menu-rule">')


def _move_out_items(called: str, ids: str = "") -> str:
    """A subtask's two ways out of its task, under Move (`rouh/moving.py`): "Move to new task",
    the first subtask of a task made for it, and "Promote to task", a task of its own. Petar,
    22 October 2026 (fr_676c7ad596fd): "If we are creating it as a subtask of a brand-new task,
    that can be done from the ". . ." context menu ... If it needs to be promoted to its own
    main task, that can also be done from the ". . ." menu." A task has neither."""
    if called != "Subtask":
        return ""
    own = (lambda name: f' id="{ids}{name}"') if ids else (lambda name: "")
    return (f'<button type="button" class="menu-item"{own("NewTask")} role="menuitem" '
            f'{w('data-icon="newtask" data-act="new_task">Move to new task</button>')}'
            f'<button type="button" class="menu-item"{own("Promote")} role="menuitem" '
            f'{w('data-icon="promote" data-act="promote">Promote to task</button>')}')


#: Whose a task can be said to be, from its menu: the act handed up, the words, the icon.
#: What a status is called where it is given and where it is read, in the order it is offered.
STATUS_SAID = {"none": "None", "not-started": "To do", "in-progress": "Doing", "waiting": "Waiting",
               "stopped": "Stopped", "done": "Done"}


def _status_items(status: str) -> str:
    """Status in the menu of something in Content (`rouh/content.py`), unfolded in place by a press.

    ‹owner›, 2 January 2027: "Status is optional", and an item "can be turned into a task. I believe we're going to
    have a toggle for that too". So an item has one line, Make it a task, and a task has its status, the last of
    which makes it an item again. Nothing where the item has no row to keep one in."""
    if status not in STATUS_SAID:
        return ""
    if status == "none":
        return ('<button type="button" class="menu-item" id="tkTask" role="menuitem" data-icon="check">'
                'Make it a task</button>')
    picks = "".join(
        f'<button type="button" class="menu-item tkstat" role="menuitemradio" data-status="{key}" '
        f'aria-checked="{"true" if key == status else "false"}" data-icon="{"check" if key == status else "blank"}">'
        f'{said}</button>' for key, said in {**STATUS_SAID, "none": "Not a task"}.items())
    return (f'<button type="button" class="menu-item" id="tkStatus" role="menuitem" data-icon="status" '
            f'data-stay="1" aria-expanded="false" aria-controls="tkStatusPick">Status: {STATUS_SAID[status]}</button>'
            f'<div id="tkStatusPick" class="tkstats" role="group" aria-label="Status" hidden>{picks}</div>')


WHOSE_ITEMS = (("person", "mine", "This is my task", "people"),
               ("other", "not_mine", "Made for someone else", "people"),
               ("process", "rouhs", "Made by Rouh", "rouh"))


def _whose_items(made_for) -> str:
    """The menu's two items saying whose a task is, of the three it is not already."""
    now = task_origin.made(made_for)
    now = "process" if now.startswith(task_origin.PROCESS) else now
    return "".join(
        f'<button type="button" class="menu-item tkwhose" id="tkWhose-{kind}" role="menuitem" '
        f'data-icon="{icon}" data-act="{act}">{w(words)}</button>'
        for kind, act, words, icon in WHOSE_ITEMS if kind != now)


def _item_acts(name: str, person) -> list[str]:
    """What an item's own menu on a task's page offers, by the sections it has: "pdf" for a page
    or a Markdown file, while printable PDFs are on (`rouh/page_pdf.py`). Nothing for a page
    drawn for nobody, which has nobody to make anything for."""
    if person is None:
        return []
    from . import page_pdf

    acts = []
    if str(name).lower().endswith(page_pdf.PRINTABLE) and page_pdf.on(getattr(person, "org_id", None)):
        acts.append("pdf")
    return acts


def _item_line(row: str, rel: str, item: str, person, called: str = "", rename: str = "",
               first: bool = False, drop: bool = False, show: bool = False) -> str:
    """An item's line on a task's page, with its own three dots and their menu at its end.

    Petar, 15 October 2026 (fr_4c075039223f), after a PDF of a task gave him its HTML page: "Each
    item in the folder of a task or sub task should have its dotdotdot menu and then inside could
    be the PDF option ... In this menu we might even be putting other useful stuff later. Plenty
    of options for drive-type interactions - move, permissions, extra info, rename delete". So
    the menu is the item's, one section per thing it can do (`_item_acts`), and PDF is the first:
    Letter paper and A4 paper, each making a PDF of this one item and nothing else. A line with
    nothing to offer has no dots, rather than dots that open an empty box.

    ``item`` is its path inside the task's folder, and ``called`` what its line calls it, which
    is what the dots are named after (a page's title, a .md's file name). The press is handed up and Rouh puts the
    folder it framed in front of it (`taskPageAct` in app.js). Drawn hidden, and shown by
    `taskpage.js` when Rouh is around the page to hand the press to.

    ``rename`` puts Rename first, on a page listed under Page: "page" gives the page itself
    another name (`pagehistory.retitle`), and "step" is a step's own page, which is called what
    the step is called, so it renames the step. Petar, 26 October 2026 (fr_0234d21daa0b): "Add
    rename to this context menu". The name changes in place, as a task's own does
    (`taskpage.js`), and the file keeps its name, so no link to it breaks.

    While Content is on (`rouh/content_page.py`), ``first`` offers to have the item open on this page,
    ``show`` to have a working note of Rouh's among the pages, and ``drop`` to delete it.
    """
    from . import content

    acts = _item_acts(item, person)
    parts = [_PDF_ITEMS.format(what="page" if content.on() and item.lower().endswith(".html") else "item")] if "pdf" in acts else []
    attrs = {"data-item": item}
    if person is not None and rename in ("page", "step"):
        parts.insert(0, _menu_item("rename", "rename", "Rename"))
        attrs["data-names"] = rename
    # Rouh Link (task 189): a page as a live page, which another Rouh and its person change with
    # this one's (`rouh/link/pagein.py`); the file is only changed when its owner brings it back.
    if person is not None and str(item).lower().endswith((".html", ".htm")):
        parts.insert(1 if parts and rename in ("page", "step") else 0,
                     _menu_item("live", "people", "Work on it live with another Rouh"))
    if person is not None and first:
        parts.insert(0, _menu_item("main", "open", "Open this first"))
    if person is not None and show:
        parts.insert(0, _menu_item("show_page", "open", "Show it with the pages"))
    if person is not None and drop:
        parts.append(_menu_item("drop_page", "delete", "Delete", danger=True))
        attrs["data-title"] = called
    if not parts:
        return row
    shown = called or item.rsplit("/", 1)[-1]
    return _dots_line(row, shown, parts, attrs)


#: The PDF section of an item's menu: one press per paper, each making that one thing alone.
_PDF_ITEMS = ('<div class="menu-head">PDF of this {what}</div>'
              '<button type="button" class="menu-item" role="menuitem" data-icon="pdf" '
              'data-act="pdf" data-paper="letter">Letter paper</button>'
              '<button type="button" class="menu-item" role="menuitem" data-icon="pdf" '
              'data-act="pdf" data-paper="a4">A4 paper</button>')


def _menu_item(act: str, icon: str, words: str, danger: bool = False) -> str:
    return (f'<button type="button" class="menu-item{" danger" if danger else ""}" role="menuitem" '
            f'data-icon="{icon}" data-act="{act}">{html.escape(words)}</button>')


def _dots_menu(shown: str, parts: list[str], cls: str = "odots orow-dots") -> str:
    """Three dots named after what they are for, and their menu, one section per part with a rule
    between. Drawn hidden; `taskpage.js` shows them where Rouh is around the page to hand a press
    to, and hands each item's ``data-act`` up with what its line names."""
    said = html.escape(f"What to do with {shown}", quote=True)
    return (f'<button type="button" class="{cls}" hidden aria-haspopup="menu" '
            f'aria-expanded="false" aria-label="{said}" title="{said}">{DOTS_SVG}</button>'
            f'<div class="menu imenu" role="menu" aria-label="{said}" hidden>'
            f'{"<hr class=menu-rule>".join(parts)}</div>')


def _dots_line(row: str, shown: str, parts: list[str], attrs: dict) -> str:
    """A line on a task's page with its own three dots at its end (`_dots_menu`). ``attrs`` say
    what the line is to Rouh: ``data-item`` a file in the task, ``data-chat`` a chat."""
    if not parts:
        return row
    marks = "".join(f' {k}="{html.escape(str(v), quote=True)}"' for k, v in attrs.items())
    return f'<div class="oline oitem"{marks}>{row}{_dots_menu(shown, parts)}</div>'


def _chat_line(row: str, chat, person) -> str:
    """A chat's line on a task's page, or a fork's, with its own three dots: a PDF of the whole
    conversation, then what its dots in Rouh's own lists offer that make sense here (Cards, Pin,
    Delete; `rowMenu` in index.html). Renaming stays where its name is, in the chat itself.

    Petar, 15 October 2026 (fr_e8be3507d4d6), on task 108's page: "The chats and the page and
    finals don't have dots, and they should. Chat should be pdf-able as well as pages." The PDF is
    made on the server (`page_pdf.make_chat`), and Rouh's notification says when it is ready."""
    if person is None or chat is None:
        return row
    from . import page_pdf

    shown = _its_emoji(chat.title or "")[1] or "this chat"
    parts = []
    if page_pdf.on(getattr(person, "org_id", None)):
        parts.append(_PDF_ITEMS.format(what="chat"))
    pinned = bool(getattr(chat, "pinned", False))
    # Copy link (Petar, 9 December 2026): the chat's own address, to paste into another chat, where
    # Rouh reads it before it answers (`rouh/chat_refs.py`). It closes its menu once it has said so.
    parts.append(_menu_item("link", "link", "Copy link").replace("<button ", "<button data-stay ", 1)
                 + _menu_item("cards", "cards", "Cards")
                 + _menu_item("unpin" if pinned else "pin", "unpin" if pinned else "pin",
                              "Un-pin" if pinned else "Pin"))
    parts.append(_menu_item("delete", "delete", "Delete", danger=True))
    return _dots_line(row, shown, parts, {"data-chat": chat.id, "data-name": shown})


def _subtask_dots(one: dict, rel: str, person) -> str:
    """A subtask's own three dots on its task's page, before its arrow: a PDF of the page it
    built, and what its dots on its own page offer that make sense from here (Move, Add to
    Active, Archive, Delete; `_task_dots`). Renaming stays on its own page, where its name is.

    Petar, 15 October 2026 (fr_e8be3507d4d6): "Subtasks can have at least the dots if not pdf".
    Only for a subtask whose folder is inside this level's, which is how Rouh finds it again from
    the folder it framed (`taskPageAct` in app.js)."""
    folder = str(one.get("folder") or "")
    if person is None or not rel or not folder.startswith(rel + "/"):
        return ""
    sub = folder[len(rel) + 1:]
    page = str(one.get("page_file") or "")
    parts = []
    if page and _item_acts(page, person):
        parts.append(_PDF_ITEMS.format(what=w("subtask's page")))
    shelved = bool(one.get("archived"))
    parts.append(_menu_item("move", "move", "Move")
                 # Into the Control room, as from its own page's dots (`_task_dots`).
                 + _menu_item("room", "bolt", "Add to Active")
                 + _move_out_items("Subtask")
                 + _menu_item("unarchive" if shelved else "archive",
                              "unarchive" if shelved else "archive",
                              "Unarchive" if shelved else "Archive"))
    parts.append(_menu_item("delete", "delete", "Delete", danger=True))
    said = " ".join(part for part in (one.get("num"), one.get("title")) if part)
    marks = (f' data-sub="{html.escape(sub, quote=True)}" data-item="{html.escape(page, quote=True)}"'
             f' data-name="{html.escape(said, quote=True)}"'
             f' data-title="{html.escape(str(one.get("title") or ""), quote=True)}"')
    # Its own Control room button on the card, as on its own page (`_room_button`).
    # In Content it is only in the dots: on every line it was the largest thing there.
    from . import content

    room = "" if content.on() else _room_button("subtask", sub, str(one.get("title") or ""), small=True)
    return f'{room}<span class="sdots"{marks}>{_dots_menu(said, parts, "odots srow-dots")}</span>'
