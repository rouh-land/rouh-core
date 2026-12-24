"""Every edit edit_doc can make to a Google Doc, found by its words and sent as one change.

edit_doc began with three edits (`Docs.append`, `Docs.replace`, `Docs.insert_at_heading`),
and on 16 November 2026 it could not add one row to the SAFE table of a cap table, because
none of the three can touch a table. This is the rest of what the Docs API's batchUpdate
does: text put in before or after words, taken out, or replaced only where it is meant;
rows, columns and cells of a table; bold, links, headings, alignment and lists; tables,
page breaks and pictures put in; the header and the footer; and any one tab.

How it stays right, because a document's positions move with every edit:

- **Everything is found in one fresh reading.** Each edit names what it works on by its
  words, a heading, or a table and a row and a column (`Anchors`), never by a position,
  and all of them are found in the same reading before anything is sent.
- **Nothing found, or more than one found where one was meant, changes nothing.** The
  answer says what was there instead, and the edit is refused before any request goes.
- **One batch, all or nothing.** Every edit becomes a few requests (`Unit`), and the units
  are sent in one batchUpdate, from the end of the document backwards, so an edit near the
  start never moves the place an edit further down was found at. Google applies a batch
  whole or not at all, and the reading's revision goes with it (`requiredRevisionId`), so
  a document somebody changed in the meantime is read again rather than edited blind.
- **Two edits on the same words in one call are refused**, naming both, rather than
  guessed at: the second is made in a call of its own, on the document as the first left it.

The one thing done in two steps is a header or a footer a document does not have yet:
Google gives the new one's id only once it is made, so it is made, then written in.

There is no horizontal line here: the Docs API has no request that puts one in.

This file is the door, and it asks Google: `apply` reads the document, sends the batch and reads
it again when it changed in the meantime. A document's positions are `doc_positions.py`, and what
each edit finds and becomes is `doc_plan.py`; every name of theirs is still importable from here.
"""
from __future__ import annotations

from .common import CannotDoThat, GoogleSaidNo
from .doc_plan import (ALIGNMENTS, COLOURS, LISTS, NO_LIST, OPS, PARAGRAPH_KEYS, PARAGRAPH_STYLES,
                       TEXT_STYLE_KEYS, Plan, Unit, _overlap, _raw_tab, _rgb, _rgb_or_none,
                       _style_words)
from .doc_positions import (Body, Cell, Para, Row, Table, _is_heading, _level, _norm, _short,
                            u16)


def wants_planner(edits: list, tab: str = "") -> bool:
    """Whether a call needs more than edit_doc's first three edits, done the way they always were."""
    if (tab or "").strip():
        return True
    for edit in edits:
        if not isinstance(edit, dict):
            continue
        op = str(edit.get("op") or "").strip()
        if op not in ("append", "replace", "insert_at_heading"):
            return True
        if op == "replace" and any(edit.get(k) is not None for k in (
                "occurrence", "within", "match_case", *TEXT_STYLE_KEYS)):
            return True
        if any(edit.get(k) is not None for k in (*TEXT_STYLE_KEYS, *PARAGRAPH_KEYS)):
            return True
    return False


async def apply(docs, document_id: str, edits: list, tab: str = "") -> dict:
    """Every edit of one call, found in one reading and sent as one batch.

    Gives back the document's title and one sentence for each edit, in the order given.
    Raises CannotDoThat, before anything is sent, for anything that cannot be found or
    done as asked.
    """
    for attempt in (1, 2):
        document = await docs.document_with_tabs(document_id)
        plan = Plan(document, tab=tab)
        for n, edit in enumerate(edits):
            if not isinstance(edit, dict):
                raise CannotDoThat(f"Edit {n + 1} is not an edit: each is an object with an op.")
            try:
                plan.add(edit, n)
            except CannotDoThat as exc:
                prefix = f"Edit {n + 1} ({edit.get('op')})" if len(edits) > 1 else "That edit"
                raise CannotDoThat(f"{prefix}: {exc} Nothing was changed.") from None
        requests = plan.requests()
        try:
            if requests:
                await docs.batch_update(document_id, requests,
                                        revision=plan.revision or None)
        except GoogleSaidNo as exc:
            text = str(exc).lower()
            if attempt == 1 and "revision" in text:
                continue  # somebody changed it as it was read: read it again and redo the plan
            raise
        break
    said_by_edit: dict[int, list[str]] = {}
    for unit in plan.units:
        if unit.later:
            kind, text, edit = unit.later
            made = await docs.batch_update(document_id, [{
                "createHeader" if kind == "header" else "createFooter": {
                    "type": "DEFAULT",
                    **({"sectionBreakLocation": plan.loc(0)} if plan.tab_id else {})}}])
            reply = (made.get("replies") or [{}])[0]
            new_id = (reply.get("createHeader") or reply.get("createFooter") or {}).get(
                "headerId" if kind == "header" else "footerId")
            if not new_id:
                raise GoogleSaidNo(f"Google made no {kind}, so nothing was written in one.")
            reqs = [{"insertText": {"location": plan.loc(0, new_id), "text": text}}]
            styled, _ = plan.style_requests(edit, 0, u16(text), new_id)
            await docs.batch_update(document_id, reqs + styled)
        if unit.said:
            said_by_edit.setdefault(unit.edit_no, []).append(unit.said)
    said = [s for n in sorted(said_by_edit) for s in said_by_edit[n]]
    title = document.get("title") or ""
    where = f" in the tab {plan.tab.named}" if len(plan.all_tabs) > 1 else ""
    return {"title": title, "said": said, "where": where}


__all__ = ["ALIGNMENTS", "Body", "LISTS", "OPS", "PARAGRAPH_STYLES", "Plan", "Unit", "apply",
           "u16", "wants_planner"]
