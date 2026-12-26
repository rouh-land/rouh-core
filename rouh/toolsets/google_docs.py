"""The registry's Google Docs, Sheets and Slides tools: reading a document, what changed in it, its comments,
making and changing one, writing into a sheet or a deck, copying a file, and the comments on Rouh's own pages.

`GoogleDocsTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of: `_docs_tools` and
`_docs_writing_tools` declare its tools through the registry's `_own`, and the handlers those tools run follow
them. The registry calls the declarations in its own order (`ToolRegistry._google_tools`) and holds the connected
Google account they read off `self`.

`read_doc`, at the end, is what the read_doc tool says about one document. Ask AI (`rouh/askai_docs.py`) and
`manage.py read_doc` call it too, and the tools that take a document by its name find it with `_find_doc`; all of
them import these from `rouh.tools`, which keeps both names.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio

from .. import (comments_by, decks, doc_changes, doc_comment, doc_comments, doc_pictures, doc_suggestions,
                drive_copy, drive_files, find_slides, page_asks, page_comments, sheet_tabs, sheet_write,
                slide_write, untrusted)
from ..google_api import doc_edits


class GoogleDocsTools:
    """Tools for documents, sheets and decks: declared, then run."""

    def _docs_tools(self) -> None:
        """Reading a document and its comments, the comments on Rouh's own pages, writing into a sheet and
        copying a file."""
        self._own(
            "read_doc",
            "The full text of one Google Doc: every tab of it, with its links. Give it "
            "the document id, its link, or the name of the document and it will find "
            "it in Drive. A document with several tabs comes back tab by tab, each "
            "under a line like '=== Tab: Headline options (t.abc123) ===', nested tabs "
            "named by their place ('v1 / Notes'); pass tab to read one tab only. A link "
            "stays in the text as 'words [link: address]', a person chip as "
            "'[person: name, email]', and every other Doc, Sheet, Slides or Drive file "
            "it links to is listed at the end with its id, so each linked page is one "
            "more read_doc away. Named something in Drive that is not a document - a "
            "note, a text file, a sheet, a PDF or a Word, Excel or PowerPoint file - it "
            "reads that out instead, or says plainly why it cannot. Use it before "
            "answering anything about what a document says, and before edit_doc so you "
            "change words and tables that are really in it. It reads; it changes nothing.",
            {
                "type": "object",
                "properties": {
                    "document": {"type": "string",
                                 "description": "The document id, its link, or its "
                                                "name in Drive."},
                    "tab": {"type": "string",
                            "description": "One tab only, by its title or its tab id "
                                           "(t.abc123). Leave it out to read every "
                                           "tab."},
                },
                "required": ["document"],
            },
            self._read_doc,
            brief="The full text of one Google Doc",
        )
        self._own(
            "doc_changes",
            "What changed in one Google Doc since a day, from Drive's own saved versions: who "
            "saved changes and when, each paragraph added, taken out or changed in the "
            "document's own words, and every comment made or answered since, with the words "
            "it is on and whether it is resolved. Use it when the person asks what changed, "
            "what is new or what somebody did in a document since a meeting or a day (\"what "
            "did Tom change in the site plan since the 15th\"), rather than reading the whole "
            "document with read_doc and guessing. Give the document as read_doc takes it, and "
            "since as a day (2026-10-15) or a moment; left out, the last week. It reads; it "
            "changes nothing.",
            {
                "type": "object",
                "properties": {
                    "document": {"type": "string",
                                 "description": "The document id, its link, or its name in Drive."},
                    "since": {"type": "string",
                              "description": "The day or moment to compare from, such as "
                                             "2026-10-15. Left out, a week ago."},
                },
                "required": ["document"],
            },
            self._doc_changes,
            brief="What changed in a Google Doc since a day",
        )
        self._own(
            "reply_to_doc_comment",
            "Write an answer under one comment in a Google Doc, from your own Google account, "
            "and mark the comment resolved when asked. Use it only when the person asks you to "
            "answer, reply to or resolve a comment in a document (\"answer Tom's comment on the "
            "headline: agreed, option A\"), with the words they gave or plainly asked for; "
            "never on your own, and never signed with their name. read_doc lists each open "
            "comment with its id in square brackets; give that id. Say back what was written "
            "and under whose comment.",
            {
                "type": "object",
                "properties": {
                    "document": {"type": "string",
                                 "description": "The document id, its link, or its name in Drive."},
                    "comment_id": {"type": "string",
                                   "description": "The comment's id, as read_doc lists it."},
                    "words": {"type": "string", "description": "The answer, exactly as it goes."},
                    "resolve": {"type": "boolean",
                                "description": "Also mark the comment resolved. Only when asked."},
                },
                "required": ["document", "comment_id", "words"],
            },
            self._reply_to_doc_comment,
            brief="Answer a comment in a Google Doc, and resolve it if asked",
        )
        # Leave a comment (night 23, `rouh/doc_comment.py`): a new comment, on his words.
        self._own(doc_comment.TOOL_NAME, doc_comment.DESCRIPTION, doc_comment.SCHEMA,
                  self._comment_on_doc,
                  brief="Comment on a passage of a Google Doc")
        # Their comments (night 26, `rouh/comments_by.py`): one person's comments, found in words.
        self._own(comments_by.TOOL_NAME, comments_by.DESCRIPTION, comments_by.SCHEMA,
                  self._comments_by,
                  brief="The comments one person left on Docs, Sheets and Slides")
        # What they asked on your pages (night 28, `rouh/page_asks.py`): Ask AI's changes, by person.
        self._own(page_asks.TOOL_NAME, page_asks.DESCRIPTION, page_asks.SCHEMA, self._page_asks,
                  brief="What people asked Ask AI on the person's pages, and what it changed")
        # Comments on Rouh's pages (fr_a713abaff0d5, `rouh/page_comments.py`): the comments
        # people pin to a page in the browser, read, added, changed and taken away.
        self._own(page_comments.TOOL_NAME, page_comments.DESCRIPTION, page_comments.SCHEMA,
                  self._page_comments,
                  brief="Read and write the comments pinned to Rouh's pages")
        # Written into a sheet (night 29, `rouh/sheet_write.py`): cells and rows in a Google Sheet.
        self._own(sheet_write.TOOL_NAME, sheet_write.DESCRIPTION, sheet_write.SCHEMA,
                  self._edit_sheet,
                  brief="Write cells or rows into a Google Sheet")
        # A copy made when asked (night 31, `rouh/drive_copy.py`): Drive's own copy of a file,
        # named, filed and filled in.
        self._own(drive_copy.TOOL_NAME, drive_copy.DESCRIPTION, drive_copy.SCHEMA,
                  self._copy_drive_file,
                  brief="Copy a Drive file")

    def _docs_writing_tools(self) -> None:
        """Writing into a deck, finding a slide, and making and changing a document."""
        # Written into a deck (night 30, `rouh/slide_write.py`): words and speaker notes in a deck.
        self._own(slide_write.TOOL_NAME, slide_write.DESCRIPTION, slide_write.SCHEMA,
                  self._edit_slides,
                  brief="Replace words or speaker notes in a Slides deck")
        # Find a slide (night 27, `rouh/find_slides.py`): the slides themselves, found in words.
        self._own(find_slides.TOOL_NAME, find_slides.DESCRIPTION, find_slides.SCHEMA,
                  self._find_slides,
                  brief="Find slides by their words or speaker notes")
        self._own(
            "create_doc",
            "Makes a real new Google Doc in the person's Drive, with the words you "
            "give it already in it. Use it whenever they ask for a document, a "
            "write-up, a plan or a note they will share or edit. Say the title back "
            "to them and give them the link. Pass anyone_with_link or people to "
            "share it in the same breath, which is the same sharing "
            "share_drive_file does and carries the same warning: say what you "
            "are sharing and with whom before you do it.",
            {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "What to call it."},
                    "body": {"type": "string", "description": "The text that goes in it."},
                    "folder": {"type": "string",
                               "description": "The folder to put it in, by name or by id."},
                    "anyone_with_link": {
                        "type": "string", "enum": ["reader", "commenter", "writer"],
                        "description": "Share it as you make it, with a link anybody "
                                       "who has it can open. Say so out loud first."},
                    "people": {
                        "type": "array",
                        "description": "Share it as you make it, with these people.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "email": {"type": "string"},
                                "role": {"type": "string",
                                         "enum": ["reader", "commenter", "writer"]},
                            },
                            "required": ["email"],
                        },
                    },
                    "notify": {"type": "boolean",
                               "description": "Whether Google mails them about it. "
                                              "Default true."},
                },
                "required": ["title"],
            },
            self._create_doc,
            brief="Make a new Google Doc with your words in it",
        )
        self._own(
            "edit_doc",
            "Changes a real Google Doc that already exists: its words, its tables, its "
            "formatting and its structure. Every edit happens in the document itself and "
            "there is no undo from here, so read it with read_doc first and tell the person "
            "what you are about to change. Give the edits as a list; they are found in one "
            "fresh reading of the document and sent as one change, all or nothing, so if "
            "any edit's words, heading, table, row or column is not there, or is there "
            "more than once when one was meant, nothing changes and the answer says what "
            "was found. Edits are found by words and names, never by position. Every edit "
            "is found in the document as it is before the call: to change words this same "
            "call puts in, style them on the edit that puts them in, or make a second call.\n"
            "Text: append (to the end); insert (text, placed before or after some words, "
            "under a heading, in a table cell, or at the start or end; new_paragraph to make "
            "it a line of its own); replace (find and text: every match, or only "
            "occurrence 2, last, first; within a heading's section or one table cell; "
            "match_case false to ignore capitals); delete (find, optionally through later "
            "words, whole_paragraphs to take the lines out); insert_at_heading.\n"
            "Tables, numbered from 1 as read_doc shows them ('[Table 2: ...]', 'Row 3: a | "
            "b'), each named by its number or by words in it; rows by number or by words in "
            "a cell; columns by number or by the words at their top: insert_row (side above "
            "or below a row, cells to fill it), delete_row, insert_column (side left or "
            "right, cells top to bottom), delete_column, write_cell (replaces the cell's "
            "words), clear_cell, merge_cells and unmerge_cells (row and column to to_row and "
            "to_column), insert_table (rows as lists of cells, top row first, placed like "
            "insert), delete_table.\n"
            "Formatting: style (find, or heading, or a table's row, column or cell) with "
            "bold, italic, underline, strikethrough, font_size, font, color, highlight, link, "
            "paragraph_style (normal, title, subtitle, heading 1 to 6), align, and list "
            "(bullet, numbered, checkbox, or none to take a list off); the same keys on "
            "insert, write_cell and the table edits style what they put in.\n"
            "Structure: page_break and image (an https:// picture address Google can fetch, "
            "optional width in points), placed like insert; header and footer set their "
            "text. tab edits one tab of a document with several. There is no horizontal "
            "line in the Docs API. The answer says in words what changed.",
            {
                "type": "object",
                "properties": {
                    "document": {"type": "string",
                                 "description": "The document id, its link, or its name in Drive."},
                    "tab": {"type": "string",
                            "description": "One tab of a document with several, by its title or "
                                           "its id (t.abc123), as read_doc names them. Left out, "
                                           "the first tab."},
                    "edits": {
                        "type": "array",
                        "description": "The changes. Each is found in the document as it is "
                                       "before the call.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "op": {"type": "string", "enum": list(doc_edits.OPS)},
                                "text": {"type": "string",
                                         "description": "The words to put in: for append, "
                                                        "insert, insert_at_heading, "
                                                        "write_cell, header, footer, and as "
                                                        "the replacement."},
                                "find": {"type": "string",
                                         "description": "The words to replace, delete or "
                                                        "style, exactly as read_doc shows them."},
                                "occurrence": {"type": "string",
                                               "description": "Which match of find, before or "
                                                              "after: a number such as 2, "
                                                              "first, last, or all."},
                                "match_case": {"type": "boolean",
                                               "description": "false to find the words in any "
                                                              "capitals. Default true."},
                                "within": {"type": "object",
                                           "description": "Look only here: {\"heading\": "
                                                          "\"Risks\"} for that heading's "
                                                          "section, or {\"table\": 1, "
                                                          "\"row\": 3, \"column\": 2} for "
                                                          "one cell (or a row, or a table)."},
                                "through": {"type": "string",
                                            "description": "For delete and style: the passage "
                                                           "runs from find to the end of these "
                                                           "later words."},
                                "whole_paragraphs": {"type": "boolean",
                                                     "description": "For delete: take out the "
                                                                    "whole lines the passage "
                                                                    "is in."},
                                "before": {"type": "string",
                                           "description": "Place it just before these words."},
                                "after": {"type": "string",
                                          "description": "Place it just after these words."},
                                "heading": {"type": "string",
                                            "description": "Place it under this heading "
                                                           "(insert, insert_at_heading, "
                                                           "insert_table), or style this "
                                                           "heading's line (style)."},
                                "at": {"type": "string", "enum": ["start", "end"],
                                       "description": "Place it at the start or end of the "
                                                      "document. Default end."},
                                "new_paragraph": {"type": "boolean",
                                                  "description": "With before or after: put "
                                                                 "it on a line of its own, "
                                                                 "before or after the line "
                                                                 "those words are in."},
                                "table": {"type": "string",
                                          "description": "Which table: its number as read_doc "
                                                         "shows it, last, or words in it."},
                                "row": {"type": "string",
                                        "description": "Which row: a number from 1 (the top "
                                                       "row), last, or words in one of its "
                                                       "cells."},
                                "column": {"type": "string",
                                           "description": "Which column: a number from 1, last, "
                                                          "or the words at its top."},
                                "side": {"type": "string",
                                         "enum": ["above", "below", "left", "right"],
                                         "description": "insert_row: above or below the row "
                                                        "(default below). insert_column: left "
                                                        "or right (default right)."},
                                "cells": {"type": "array", "items": {"type": "string"},
                                          "description": "insert_row: the new row's cells, "
                                                         "left to right. insert_column: the "
                                                         "new column's cells, top to bottom."},
                                "rows": {"type": "array",
                                         "items": {"type": "array", "items": {"type": "string"}},
                                         "description": "insert_table: every row's cells, "
                                                        "the top row first."},
                                "to_row": {"type": "string",
                                           "description": "merge_cells, unmerge_cells: the "
                                                          "last row of the block."},
                                "to_column": {"type": "string",
                                              "description": "merge_cells, unmerge_cells: the "
                                                             "last column of the block."},
                                "url": {"type": "string",
                                        "description": "image: the picture's https:// address."},
                                "width": {"type": "number",
                                          "description": "image: its width in points."},
                                "bold": {"type": "boolean"},
                                "italic": {"type": "boolean"},
                                "underline": {"type": "boolean"},
                                "strikethrough": {"type": "boolean"},
                                "font_size": {"type": "number", "description": "In points."},
                                "font": {"type": "string", "description": "A font's name."},
                                "color": {"type": "string",
                                          "description": "The words' colour: #1a73e8 or a "
                                                         "plain name; none to take it off."},
                                "highlight": {"type": "string",
                                              "description": "A highlight colour, or none."},
                                "link": {"type": "string",
                                         "description": "Make the words a link to this "
                                                        "address; an empty string takes a "
                                                        "link off."},
                                "paragraph_style": {"type": "string",
                                                    "description": "normal, title, subtitle, "
                                                                   "or heading 1 to heading 6."},
                                "align": {"type": "string",
                                          "enum": ["left", "center", "right", "justify"]},
                                "list": {"type": "string",
                                         "enum": ["bullet", "numbered", "checkbox", "none"],
                                         "description": "Make the lines a list, or none to "
                                                        "take them out of one."},
                            },
                            "required": ["op"],
                        },
                    },
                },
                "required": ["document", "edits"],
            },
            self._edit_doc,
            brief="Change an existing Google Doc",
        )

    async def _read_doc(self, args, emit):
        from ..tools import _files_store

        # The document's pictures as themselves too, while Pictures in docs seen is on
        # (`rouh/doc_pictures.py`): read_doc fills `pictures` only then.
        who = self.google.person()
        pictures: list[dict] | None = None
        if await asyncio.to_thread(doc_pictures.on, who):
            pictures = []
        said = await read_doc(self.google, args.get("document") or "", args.get("tab") or "",
                              pictures=pictures)
        if pictures:
            got = pictures[0]
            blocks = await doc_pictures.shown(
                google=self.google, store=_files_store(), chat=self.memory.answering_chat(),
                document_id=got["document"], title=got["title"], pictures=pictures, said=said,
                who=who)
            if blocks is not None:
                return blocks
        return said

    async def _reply_to_doc_comment(self, args, emit):
        """Answer one comment in a Google Doc (`rouh/doc_comments.py`)."""
        return await doc_comments.reply(self.google, args.get("document") or "",
                                        args.get("comment_id") or "", args.get("words") or "",
                                        resolve=bool(args.get("resolve")))

    async def _comment_on_doc(self, args, emit):
        """A new comment in a Google Doc (`rouh/doc_comment.py`)."""
        return await doc_comment.comment(self.google, args.get("document") or "",
                                         args.get("words") or "", args.get("on") or "")

    async def _comments_by(self, args, emit):
        """One person's comments on the Google documents Rouh can read (`rouh/comments_by.py`)."""
        root = str(getattr(self.cfg, "assistant_repo", "") or "")
        return await comments_by.answer(self.google, self.google.person(), root, args or {})

    async def _edit_sheet(self, args, emit):
        """Cells written or rows added in a Google Sheet (`rouh/sheet_write.py`)."""
        return await sheet_write.answer(self.google, args or {})

    async def _copy_drive_file(self, args, emit):
        """A copy of a file in Drive, named, filed and filled in (`rouh/drive_copy.py`)."""
        return await drive_copy.answer(self.google, args or {})

    async def _edit_slides(self, args, emit):
        """Words replaced or speaker notes written in a Google Slides deck (`rouh/slide_write.py`)."""
        return await slide_write.answer(self.google, args or {})

    async def _page_asks(self, args, emit):
        """What people asked Ask AI to do on the person's pages (`rouh/page_asks.py`)."""
        return await page_asks.answer(self.google.person(), args or {})

    async def _page_comments(self, args, emit):
        """The comments pinned to one of Rouh's pages (`rouh/page_comments.py`)."""
        return await page_comments.answer(self._workspace(), args or {})

    async def _find_slides(self, args, emit):
        """Slides in the person's decks, by their words (`rouh/find_slides.py`)."""
        return await find_slides.answer(self.google, self.google.person(), args or {})

    async def _doc_changes(self, args, emit):
        """What changed in a Google Doc since a day (`rouh/doc_changes.py`)."""
        who = self.google.person()
        if not await asyncio.to_thread(doc_changes.on, who):
            return untrusted.ours("Reading what changed in a document is switched off (What changed "
                                  "in a doc, in Evolution, Mutations).")
        return await doc_changes.changes(self.google, args.get("document") or "",
                                         args.get("since") or "", who=who)

    async def _create_doc(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        title = (args.get("title") or "").strip()
        if not title:
            return "Say what to call the document."
        services = self.google.services()
        try:
            made = await services.docs.create(title, args.get("body") or "")
            folder = (args.get("folder") or "").strip()
            if folder and made["id"]:
                await services.drive.move(made["id"], await services.drive.folder_id(folder))
        except Exception as exc:
            return _google_trouble(exc)
        # Making it and sharing it is one thing the person asked for, so it is
        # one thing that happens rather than a second tool call they have to
        # wait through. Outside the try above: the document exists by now, and
        # a share that fails must not be reported as a document that was never
        # made.
        shared, _, _, trouble = await self._share(services.drive, made["id"], args)
        said = (f"Made the Google Doc {made['title']!r}"
                + (f" in the folder {args.get('folder')!r}" if args.get("folder") else "")
                + f" - document id {made['id']} - {made['link']}"
                + (" - " + ", ".join(shared) if shared else ""))
        self.google.wrote("create_doc", made["id"], said)
        return said + (f" - but the sharing did not happen: {trouble}" if trouble else "")

    async def _edit_doc(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        named = (args.get("document") or "").strip()
        edits = args.get("edits") or []
        if not named:
            return "Say which document, by its name or its id."
        if not edits:
            return "Say what to change in it."
        services = self.google.services()
        tab = str(args.get("tab") or "").strip()
        if doc_edits.wants_planner(edits, tab):
            # Everything beyond the first three edits, found in one reading and sent as one
            # batch (`rouh/google_api/doc_edits.py`).
            try:
                document_id, _ = await _find_doc(services.drive, named)
                done = await doc_edits.apply(services.docs, document_id, edits, tab=tab)
            except Exception as exc:
                return _google_trouble(exc)
            if not done["said"]:
                return "Nothing was asked for, so that document is unchanged."
            said = (f"Edited document {document_id}"
                    + (f" ({done['title']})" if done["title"] else "") + done["where"] + ": "
                    + "; ".join(done["said"]) + ".")
            self.google.wrote("edit_doc", document_id, said)
            return said
        did = []
        try:
            document_id, _ = await _find_doc(services.drive, named)
            docs = services.docs
            for edit in edits:
                if not isinstance(edit, dict):
                    continue
                op = (edit.get("op") or "").strip()
                text = edit.get("text") or ""
                if op == "append":
                    did.append(await docs.append(document_id, text))
                elif op == "replace":
                    did.append(await docs.replace(document_id, edit.get("find") or "", text))
                elif op == "insert_at_heading":
                    did.append(await docs.insert_at_heading(
                        document_id, edit.get("heading") or "", text))
                else:
                    return (f"{op!r} is not something I can do to a document. It is append, "
                            f"replace or insert_at_heading.")
        except Exception as exc:
            return _google_trouble(exc)
        if not did:
            return "Nothing was asked for, so that document is unchanged."
        said = f"Edited document {document_id}: " + ", ".join(did) + "."
        self.google.wrote("edit_doc", document_id, said)
        return said


async def _find_doc(drive, named: str) -> tuple[str, str]:
    """A file, from either an id or the name a person calls it.

    Returns its id and Drive's own type for it, which is empty when the
    value was taken at its word as an id.

    A link is taken apart for the id in it, and says what kind of file it
    is. A document's links are listed that way by read_doc, and a person
    pastes one from the address bar as often as they say a name; handed to
    Google whole, it was "not found".

    A Google Doc id is long and has no spaces in it, so anything shorter or
    with a space in is a name and is looked up. Google Docs are looked for
    first, because "read the garden plan" nearly always means the document
    rather than a file that happens to share its name; anything else in
    Drive is the second look.
    """
    from ..google_api import DOC_TYPE, linked_file

    wanted = (named or "").strip()
    if not wanted:
        return "", ""
    link = linked_file(wanted)
    if link:
        return link["id"], link["mime_type"]
    if " " not in wanted and len(wanted) > 24:
        return wanted, ""

    found = await drive.search(wanted, limit=1, only_type=DOC_TYPE)
    if not found:
        found = await drive.search(wanted, limit=1)
    if not found:
        # Not a name anybody in this Drive uses, so take it at its word.
        # Google's own "File not found" says more than a guess of ours.
        return wanted, ""
    return found[0]["id"], found[0]["mime_type"]


async def read_doc(google, named: str, tab: str = "", pictures: list | None = None) -> str:
    """What the read_doc tool says about one document: every tab, links kept.

    Out here rather than on `ToolRegistry` so `manage.py read_doc` says
    exactly what a turn is told, from the same code, and a check of what
    Rouh sees in a real document is a check of the tool.
    """
    from ..tools import _google_trouble

    # `pictures`, a list, asks for the document's pictures to be marked in the
    # words and put in it (Pictures in docs seen, `rouh/doc_pictures.py`).
    blocked = google.not_ready_because()
    if blocked:
        return blocked
    named = (named or "").strip()
    if not named:
        return "Say which document, by its name or its id."
    # Only ever the tab asked for by name. A link copied from the address bar
    # names the tab that was open, nearly always the first, and taking that as
    # a choice would read one tab only all over again.
    tab = (tab or "").strip()
    from ..google_api import DOC_TYPE, GoogleSaidNo

    services = google.services()
    try:
        document_id, kind = await _find_doc(services.drive, named)
        if kind == decks.PRESENTATION:
            # A deck slide by slide, while Decks read slide by slide is on (`rouh/decks.py`).
            slid = await _deck_read(google, document_id)
            if slid:
                return slid
        if kind == sheet_tabs.SPREADSHEET:
            # A sheet tab by tab, while Sheets read tab by tab is on (`rouh/sheet_tabs.py`).
            tabbed = await _sheet_read(google, document_id)
            if tabbed:
                return tabbed
        if kind in ("", DOC_TYPE):
            try:
                # Suggested edits marked, while Suggested edits read as suggestions is on
                # (`rouh/doc_suggestions.py`).
                found = await services.docs.read(document_id, tab=tab, tables=True,
                                                 pictures=pictures is not None,
                                                 suggestions=await doc_suggestions.wanted(google))
            except GoogleSaidNo as refused:
                if kind:
                    raise
                # An id on its own does not say what it is, and a document
                # links Sheets and PDFs as often as other documents. The Docs
                # API reads only documents, so Drive is asked what this is
                # before the refusal is believed.
                found = await _read_not_a_doc(services.drive, document_id, refused,
                                              files=await drive_files.wanted(google))
        else:
            # Named something in Drive that is not a Google Doc: a text file,
            # a note, a sheet. Reading it out is what was asked for either
            # way, so it is read rather than refused.
            # A PDF or an Office file too, while Files in Drive read is on (`rouh/drive_files.py`).
            found = await _read_not_a_doc(services.drive, document_id,
                                          files=await drive_files.wanted(google))
    except Exception as exc:
        return _google_trouble(exc)
    if found.get("mime_type") == decks.PRESENTATION and kind != decks.PRESENTATION:
        # An id alone that turned out to be a deck.
        slid = await _deck_read(google, found["id"])
        if slid:
            return slid
    if found.get("mime_type") == sheet_tabs.SPREADSHEET and kind != sheet_tabs.SPREADSHEET:
        # An id alone that turned out to be a sheet.
        tabbed = await _sheet_read(google, found["id"])
        if tabbed:
            return tabbed
    tabs, chosen = found.get("tabs") or [], found.get("tab")
    if chosen:
        where = (f" - only the tab {chosen['path']!r} ({chosen['id']}), one of "
                 f"{len(tabs)} tabs")
    elif len(tabs) > 1:
        where = f" - {len(tabs)} tabs"
    else:
        where = ""
    if not found["text"]:
        if chosen:
            what = f"The tab {chosen['path']!r} in {found['title'] or named!r}"
        else:
            what = repr(found["title"] or named)
        return f"{what} is empty - document id {found['id']}"
    said = f"{found['title']} - document id {found['id']}{where}\n\n{found['text']}"
    if pictures is not None and found.get("pictures"):
        pictures.extend({**one, "document": found["id"], "title": found["title"]}
                        for one in found["pictures"])
    # When it was last changed and by whom, while Who last changed it is on
    # (`rouh/doc_last_changed.py`), on the line under its title.
    from .. import doc_last_changed

    changed = await doc_last_changed.line(google, found["id"])
    suggested = await doc_suggestions.noted(google, found)
    extracted = await drive_files.noted(google, found)
    if changed or suggested or extracted:
        above = "\n".join(one for one in (changed, suggested, extracted) if one)
        said = f"{found['title']} - document id {found['id']}{where}\n{above}\n\n{found['text']}"
    if kind in ("", DOC_TYPE) and not found.get("not_a_doc"):
        # Its open comments too, while Comments read with the doc is on (`rouh/doc_comments.py`).
        from .. import doc_comments

        said += await doc_comments.after_text(google, found["id"])
    return said


async def _read_not_a_doc(drive, file_id: str, refused: Exception | None = None, *,
                          files: bool = False) -> dict:
    """A file that is not a Google Doc, read out as text by Drive.

    Given what the Docs API said when it refused the same id, only a file
    Drive says is something else is read this way. One that really is a
    document raises that refusal again, because a Docs API that is switched
    off should be said, not quietly read around with Drive's plain text,
    which has no tabs and no links in it.
    """
    from ..google_api import DOC_TYPE, GoogleSaidNo

    if refused is not None:
        try:
            about = await drive.metadata(file_id)
        except GoogleSaidNo:
            # Drive cannot say what it is either, so the Docs API's answer is
            # the one worth saying: usually that nothing has that id.
            raise refused from None
        if about["mime_type"] == DOC_TYPE:
            raise refused
    file = await drive.read(file_id, files=files)
    return {"id": file["id"], "title": file["name"], "text": file["text"], "not_a_doc": True,
            "mime_type": file.get("mime_type") or "", "extracted": file.get("extracted") or ""}


async def _sheet_read(google, sheet_id: str) -> str:
    """A Google Sheet as Sheets read tab by tab gives it, or "" while it is off."""
    from .. import doc_last_changed

    try:
        changed = await doc_last_changed.line(google, sheet_id)
    except Exception:  # noqa: BLE001 - said without it
        changed = ""
    return await sheet_tabs.read_doc_text(google, sheet_id, changed)


async def _deck_read(google, deck_id: str) -> str:
    """A Google Slides deck as Decks read slide by slide gives it, or "" while it is off."""
    from .. import doc_last_changed

    try:
        changed = await doc_last_changed.line(google, deck_id)
    except Exception:  # noqa: BLE001 - said without it
        changed = ""
    return await decks.read_doc_text(google, deck_id, changed)
