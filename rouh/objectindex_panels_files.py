"""A file's Download and a working folder's own lines and menus.

What kind of file a name is, the Download under a file's name and at the end of
its line, the three dots beside a working folder's name and on each thing in it,
and what an empty one says. The folder's listing itself is put together in
`objectindex_panels.py` (`_folder_listing`), and what a press on one of these
does is `folder_acts.py`. Every function here gives back markup and writes nothing.
"""
from __future__ import annotations

import html
import os

from . import filelinks
from .objectindex_panels_menus import DOTS_SVG, UPLOAD_SVG, _dots_menu, _menu_item


#: The arrow on every Download, the one glyph the canvas bar draws it with too.
DOWNLOAD_ICON = ('<svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true" '
                 'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
                 'stroke-linejoin="round"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"/></svg>')


def _file_word(name: str) -> str:
    """What kind of file a name is, as its pill says it: its extension in
    capitals, PDF, XLSX, CSV, and "File" for a name with none worth reading.

    Petar, 30 September 2026: "it says in a label file or something generic. I
    would prefer the extension of the type of file. PDF for example".
    """
    ext = os.path.splitext(str(name or ""))[1][1:]
    return ext.upper() if ext and len(ext) <= 5 and ext.isalnum() else "File"


def _download(rel: str, name: str, person) -> str:
    """The Download button under a file's name: the file as it is on disk,
    under its own name, saved to the reader's computer.

    Petar, 29 September 2026, reading a bank's PDF under a task: "I have no way
    to download it. Make a download button". A PDF, a spreadsheet or a picture
    is only said not to be text here (`_plain_file`), so without this there was
    nothing to do with one at all. It spent a day in Rouh's top bar, because a
    link in this frame could not download (`rouh/filelinks.py` says why), and
    came back here when he said "I like the old place of the button".

    Nothing for a page drawn for nobody, which has nobody to sign a link for.
    """
    if person is None:
        return ""
    href = filelinks.link(person, rel, name)
    shown = name.rsplit("/", 1)[-1]
    return (f'<p class="oget"><a class="odl" href="{html.escape(href, quote=True)}" '
            f'download="{html.escape(shown, quote=True)}" '
            f'title="Download {html.escape(shown, quote=True)}">'
            f'{DOWNLOAD_ICON}Download</a></p>')


def _file_line(row: str, rel: str, name: str, person) -> str:
    """A file's line in a list, with a Download button at its end.

    Petar, 30 September 2026, on the page of task 18-03 that lists its PDF: "On
    the line there should be a download button." Beside the line rather than
    in it, because the line is a link that opens the file and a link cannot
    hold another. The line keeps its columns: every line of a list that has
    one leaves room at its end (`.oline` in taskbrowser.css).
    """
    if person is None:
        return row
    href = filelinks.link(person, rel, name)
    shown = name.rsplit("/", 1)[-1]
    said = html.escape(f"Download {shown}", quote=True)
    return (f'<div class="oline">{row}'
            f'<a class="orow-dl" href="{html.escape(href, quote=True)}" '
            f'download="{html.escape(shown, quote=True)}" title="{said}" '
            f'aria-label="{said}">{DOWNLOAD_ICON}</a></div>')


def _folder_empty(person) -> str:
    """An empty working folder: said so, and, where Rouh is around the page, the two ways to put
    something in it, the same two its three dots have (`folderpage.js` shows them)."""
    if person is None:
        return "<p class=dnote>This folder is empty.</p>"
    return ('<div class="fdempty"><p class="dnote">This folder is empty.</p>'
            '<p class="fdempty-acts" id="fdEmptyActs" hidden>'
            '<button type="button" class="odl fdbtn" data-fd="upload">'
            f'{UPLOAD_SVG}Upload files</button>'
            '<button type="button" class="fdbtn fdbtn-2" data-fd="new">New folder</button>'
            '</p></div>')


#: An object's own notes, which a folder's menu never renames or takes away (`folder_acts.NOTES`).
_OWN_NOTES = ("agents.md", "claude.md", "step.md")


def _folder_item(row: str, rel: str, child: str, called: str, kind: str, person) -> str:
    """One line of a working folder's listing, with its own three dots: Rename and Delete, and a
    file's Download before them.

    Petar, 8 November 2026 (fr_b89a4b1770d4): "The folder of a task is missing the context menu
    with three dots that has the standard meaningful options like rename, delete, make new
    folder, upload etc". The folder's own dots are beside its name (`folder_dots`); each thing in
    it has these. A page keeps the name its links use, so it has Delete only. Drawn hidden, and
    shown by `folderpage.js` when Rouh is around the page to hand the press to
    (`rouh/folder_acts.py` does it)."""
    if person is None:
        return row
    dl = ""
    if kind == "file":
        href = filelinks.link(person, rel, child)
        said = html.escape(f"Download {called}", quote=True)
        dl = (f'<a class="orow-dl" href="{html.escape(href, quote=True)}" '
              f'download="{html.escape(called, quote=True)}" title="{said}" '
              f'aria-label="{said}">{DOWNLOAD_ICON}</a>')
    if called.lower() in _OWN_NOTES:
        return f'<div class="oline">{row}{dl}</div>' if dl else row
    parts = [_menu_item("delete", "delete", "Delete", danger=True)]
    if kind != "page":
        parts.insert(0, _menu_item("rename", "rename", "Rename"))
    marks = (f' data-doc="{html.escape(child, quote=True)}"'
             f' data-name="{html.escape(called, quote=True)}" data-kind="{kind}"')
    return (f'<div class="oline oitem fditem{" fdl" if dl else ""}"{marks}>{row}{dl}'
            f'{_dots_menu(called, parts)}</div>')


def folder_dots(called: str) -> str:
    """The three dots beside a working folder's name, and their menu: New folder and Upload
    files, which put something into it, then Rename, and Delete under a rule, in red, as every
    menu of Rouh's has it (`menu.js`). Drawn hidden, and shown by `folderpage.js` when Rouh is
    around the page: at the page's own address nothing can be changed."""
    said = html.escape(f"What to do with the folder {called}", quote=True)
    return (f'<div class="obar" id="fdBar" hidden>'
            f'<button type="button" class="odots" id="fdMore" aria-haspopup="menu" '
            f'aria-expanded="false" aria-controls="fdMenu" aria-label="{said}" '
            f'title="{said}">{DOTS_SVG}</button>'
            f'<div class="menu tkmenu" id="fdMenu" role="menu" aria-label="{said}" hidden>'
            f'<button type="button" class="menu-item" id="fdNew" role="menuitem" '
            f'data-icon="newfolder">New folder</button>'
            f'<button type="button" class="menu-item" id="fdUpload" role="menuitem" '
            f'data-icon="up">Upload files</button>'
            f'<hr class="menu-rule">'
            f'<button type="button" class="menu-item" id="fdRename" role="menuitem" '
            f'data-icon="rename">Rename</button>'
            f'<hr class="menu-rule">'
            f'<button type="button" class="menu-item danger" id="fdDelete" role="menuitem" '
            f'data-icon="delete">Delete</button>'
            f'</div></div>')
