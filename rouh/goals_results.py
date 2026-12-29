"""What a step leaves behind: the page or file in its folder that is its result.

Finding it (`result_of`), writing what was drawn in the goal's chat into the step
as its page (`file_result`), a step marked done with nothing to show (`is_hollow`,
`needs_a_result`), and the two repairs made when Rouh starts (`settle`, `mend`).

`goals` imports this module at its bottom, so callers keep reaching what they
use as `goals.<name>`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path


# --- what a step leaves behind ----------------------------------------------------
#
# Petar, 27 September 2026, on step 67-02 "Compare ways to capture meetings and
# voice": "This task also says done but there's nothing there - no research no
# HTML page with results no nothing." The research had been done: Rouh drew it
# as card 857 in the goal's chat and marked the step done. But a card drawn in
# that chat belongs to the goal (`artifacts.owner_for`), so the step's own page
# - the one the Goals page opens - had nothing on it, and step 67-01's menu of
# AI uses (card 856) had gone the same way.
#
# So what Rouh draws while it does a step is written into the step's own folder
# as its page (`steps.STEP_FILE`, the card's blocks, which read back as the same
# card), and the card is recorded as that page, so revising it rewrites the
# file. And a step Rouh does is never marked done by Rouh with nothing to show
# for it: `goal_step` refuses, and says what to do instead.


def result_of(step) -> str:
    """The file in a step's own folder that is its result, by name, or "".

    Its `index.html` first, then the page Rouh wrote for it, then any other
    file. Folders are not results: a step's parts are folders inside it.
    """
    from . import steps

    folder = _folder(step)
    if folder is None:
        return ""
    found = _files(folder)
    if found is None:
        return ""
    names = sorted(found)
    for want in ("index.html", steps.STEP_FILE):
        if want in names:
            return want
    return names[0] if names else ""


def _turn_began(chat_id: str, upto: int | None = None) -> int | None:
    """The message a turn in this chat began with: the last one that was not a tool's answer.

    `upto` is a message of that turn; left out, the turn is the one going on now.
    """
    from .models.memory import TranscriptMessage

    rows = TranscriptMessage.objects.filter(session_id=chat_id, role="user", live=True)
    if upto is not None:
        rows = rows.filter(id__lte=upto)
    for ident, content in rows.order_by("-id").values_list("id", "content")[:200]:
        try:
            body = json.loads(content)
        except (TypeError, ValueError):
            return ident
        if not isinstance(body, list) or not any(
                isinstance(b, dict) and b.get("type") == "tool_result" for b in body):
            return ident
    return None


def _drawn_in_turn(goal, chat_id: str, upto: int | None = None) -> list:
    """The cards drawn in the goal's chat during one turn, not yet written anywhere.

    Oldest first, as (row, spec). A card a step has already been given, or one
    filed as a numbered step by the person, has a path and is not taken again.
    """
    from . import artifacts

    st = _store()
    began = _turn_began(chat_id, upto) if chat_id else None
    if st is None or began is None:
        return []
    found = {}
    for owner in (("task", goal.id), ("chat", chat_id)):
        for row, head in st.heads(kind="card", owner=owner, limit=100):
            at = artifacts._anchor(head.body if head else None)
            if row.path or at is None or at < began or (upto is not None and at > upto):
                continue
            where = artifacts.chats_drawn_in({row.id: head.body if head else None})
            if where.get(row.id) == chat_id:
                found[row.id] = (row, artifacts._spec_of(head))
    return sorted(found.values(), key=lambda pair: (pair[0].created_at, pair[0].id))


def file_result(goal, step, chat_id: str, upto: int | None = None) -> str:
    """Write what Rouh drew for a step in this turn into the step, as its page.

    Returns the file's name, or "" when nothing was drawn. One card is written
    as it is, and remembered as that page, so a later revision of the card
    rewrites it (`artifacts.revise`). Several are written one after the other
    under the step's name.
    """
    from . import objecttree, steps

    root = goals._root()
    drawn = _drawn_in_turn(goal, chat_id, upto)
    if not root or not drawn or not step.folder:
        return ""
    if len(drawn) == 1:
        row, spec = drawn[0]
        title, blocks = spec.get("title") or row.title, list(spec.get("blocks") or [])
    else:
        title, blocks = step.title, []
        for row, spec in drawn:
            head = "## " + _one_line(spec.get("title") or row.title, 160)
            if spec.get("description"):
                head += "\n\n" + _words(spec["description"])
            blocks.append({"block": "text", "text": head})
            blocks.extend(spec.get("blocks") or [])
    try:
        steps.rewrite_step(root, step.folder, title, blocks)
    except (steps.Refused, OSError):
        log.exception("what was drawn for step %s could not be written into it", step.id)
        return ""
    if len(drawn) == 1:
        _store().update_artifact(drawn[0][0].id, path=f"{step.folder}/{steps.STEP_FILE}")
    objecttree._written()
    log.info("step %s: %d card(s) written into %s as its page", step.id, len(drawn),
             step.folder)
    return steps.STEP_FILE


def is_hollow(step) -> bool:
    """A step Rouh does, marked done, with nothing in its folder to show for it."""
    meta = _meta(_folder(step) or Path("/-"))
    return (str(meta.get("status") or "") == "done" and not is_complete(meta)
            and (meta.get("goal_step") or {}).get("who") == "rouh" and not result_of(step))


def done_pill(step) -> str:
    """What a task list says for a step of a goal whose status is done, in
    `objectindex.STATE_WORDS`' terms: "hollow" for one Rouh marked done with
    nothing made, else "": done is complete, whoever said so (`DONE_BY`).
    Only the step's folder is read, so anything with a `folder` will do."""
    return "hollow" if is_hollow(step) else ""


def needs_a_result(step, *, who=None) -> str:
    """Why Rouh may not mark this step done yet, or "" when it may.

    Only a step Rouh does needs something to show: a step the person did is
    theirs to call done. `who` is who the same call is making it.
    """
    meta = _meta(_folder(step) or Path("/-"))
    block = meta.get("goal_step") or {}
    doer = _who(who) if who is not None else held_who(block.get("who"))
    # A step of theirs Rouh gets ready (`prep`) has that on the record too.
    if not (doer == "rouh" or (doer == "together" and block.get("prep"))) or result_of(step):
        return ""
    return ("Nothing you made for this step is on the record, so it would read as done "
            "with nothing behind it. Put the result on the screen in this turn with "
            "show_on_screen - whatever you draw while doing a step is written into the "
            "step as its page - and then mark it done. If the person did it "
            "themselves, pass who as owner. If it cannot be finished now, mark it "
            "waiting and say what is left.")


#: What a step asks when all it asks is a look over Rouh's work (`settle`).
_LOOK_OVER = re.compile(r"\s*(?:look|review|check|confirm|verify|approve|read|see|go "
                        r"over|glance|skim|say whether|tell rouh whether)\b", re.I)


def settle() -> list:
    """Steps that were waiting on the person only to look over Rouh's work,
    made complete, and steps Rouh marked done before `done_by` was kept, given
    Rouh as theirs. Petar, 4 October 2026 (fr_5404edbbea30): "If rouh feels it
    did the job, I don't have to approve it or check it." A step waiting on a
    decision or an action of his, or on what he wrote into it himself, is left
    as it is. Runs when Rouh starts, and is a no-op once done. Returns
    [(goal, step)] for each step made complete now, for what follows it to start."""
    out = []
    for goal in _goal_tasks():
        for row, meta, _d in _all_steps(goal):
            block = meta.get("goal_step")
            if not isinstance(block, dict):
                continue
            status = str(meta.get("status") or "")
            if status == "done" and block.get("done_by") not in DONE_BY:
                if not is_hollow(row):
                    block["done_by"] = "rouh"
                    meta["goal_step"] = block
                    _write_meta(_folder(row), meta)
                continue
            mark = block.get(ROUH_DONE)
            if (status != "waiting" or not isinstance(mark, dict)
                    or _kind(block.get("kind")) or block.get("asked_by") == "person"):
                continue
            said = str(mark.get("left") or block.get("ask") or "")
            if str(block.get("kind") or "") != "review":
                if said:
                    # No kind, and something said as left: it may be a decision.
                    continue
            elif said and not _LOOK_OVER.match(said):
                # Called a review, but what it asks is something he does - "Use
                # it for two weeks and say what to change" - so it is his action.
                block["kind"] = "action"
                meta["goal_step"] = block
                _write_meta(_folder(row), meta)
                continue
            change_step(row, status="done", left="")
            log.info("step %s of goal %s waited only on a review, and is complete", row.id,
                     goal.id)
            out.append((goal, row))
    return out


def mend() -> int:
    """Give every step Rouh marked done before this existed the page it drew for it.

    Found from the goal's chat: the `goal_step` call that marked the step done,
    and the cards drawn in the turn it was made in. Runs when Rouh starts, and
    is a no-op for a step that already has its result. Returns how many it wrote.
    """
    from .models.memory import TranscriptMessage

    wrote = 0
    for goal in _goal_tasks():
        chat = ((_meta(_folder(goal) or Path("/-")).get("goal") or {}).get("chat") or "")
        if not chat:
            continue
        hollow = {row.id: row for row, meta, _d in _all_steps(goal)
                  if str(meta.get("status") or "") == "done"
                  and (meta.get("goal_step") or {}).get("who") == "rouh"
                  and not result_of(row)}
        if not hollow:
            continue
        # The calls that marked a step done, newest first; the step is named
        # the ways the tool takes, by id, place or title (`find_step`).
        calls = (TranscriptMessage.objects
                 .filter(session_id=chat, role="assistant", live=True,
                         content__contains="goal_step")
                 .order_by("-id").values_list("id", "content"))
        for ident, content in calls:
            try:
                body = json.loads(content)
            except (TypeError, ValueError):
                continue
            for b in body if isinstance(body, list) else []:
                said = b.get("input") if isinstance(b, dict) else None
                if (not isinstance(said, dict) or b.get("type") != "tool_use"
                        or b.get("name") != "goal_step"
                        or str(said.get("status") or "").lower() != "done"):
                    continue
                row, _why = find_step(goal, said.get("step"))
                if row is None or row.id not in hollow:
                    continue
                del hollow[row.id]
                if file_result(goal, row, chat, upto=ident):
                    wrote += 1
    return wrote


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `goals` and its modules load in either order.
# `_root` is read off `goals` each time, so whoever puts another there is heard here.
from . import goals  # noqa: E402
from .goals import (  # noqa: E402
    ROUH_DONE, _files, _folder, _meta, _one_line, _store, _words, _write_meta, log)
from .goals_finding import _all_steps, _goal_tasks, find_step  # noqa: E402
from .goals_steps import DONE_BY, _kind, _who, change_step, held_who, is_complete  # noqa: E402
