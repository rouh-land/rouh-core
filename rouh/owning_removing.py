"""Deleting an object of any kind, with everything it owns and what any of it wrote out.

`plan` is what the person is shown before it happens and `remove` is what happens, off the same walk of
the same `owns` links. The rest is what the two of them count, say and sweep off the disk.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Mapping

from . import forks, objects
from .owning_describing import describe
from .owning_store import MAX_STEPS_DEEP, _workspace, store

log = logging.getLogger("rouh.owning")


# ---------------------------------------------------------------------------
# Deleting, which is the one path for every type
# ---------------------------------------------------------------------------
#
# The person asked for this on 22 September 2026: "We should be able to delete
# items of all types - chats, runs, tasks, projects. Delete cascades if there
# are relationships."
#
# So there is one delete here and the type is an argument, rather than a delete
# per surface that each remembers a different amount. `plan` is what a person
# is shown before it happens, `remove` is what happens, and both walk the same
# `owns` edges in the same order, so the sentence somebody reads and the write
# that follows can never be about different things.
#
# What `remove` is responsible for, over and above the rows:
#
#   * the bytes of every artifact that goes - a card written out as a step, a
#     built page - because the file is the derived half of that row and has
#     nothing to be derived from once the row is gone;
#   * the folder of every workspace project and task that goes, and its line in
#     the workspace's map file, or `objecttree.ensure_imported` would read that
#     file on the next page load and put the row straight back;
#   * the step's line in its task's meta, for the same reason.
#
# What it is not responsible for is stopping a run that is still going. That is
# asynchronous, it belongs to whoever owns the terminal - the crew for a worker,
# the one program for a run of its own - and `runtime.py` does it before calling
# here, off the list `plan` hands it.

#: What each type is called in the sentence a person reads, one and many.
WORDS: dict[str, tuple[str, str]] = {
    "project": ("project", "projects"),
    "task": ("task", "tasks"),
    "chat": ("chat", "chats"),
    "run": ("run", "runs"),
    # "artifact" and not "card". It was "card" while a card was the only one
    # anybody ever saw; since the workspace's built pages take themselves in
    # (`artifacts.register_tree_pages`) most of them are pages, and a project
    # holding twenty explainers and one card does not hold 21 cards.
    "artifact": ("artifact", "artifacts"),
}

#: The same, for what a task holds: a task inside a task is its subtask.
SUBTASK_WORDS: dict[str, tuple[str, str]] = dict(WORDS, task=("subtask", "subtasks"))

#: The run states that mean something is still going and has to be stopped
#: before its record is taken away.
STILL_GOING: tuple[str, ...] = ("running", "waiting", "conflict")

#: What a cascade may never take, however deep under the thing being deleted
#: it is. There was one, **General**, until 17 December 2026; there is none now.
#:
#: It is a set rather than a check in `plan`, because the same set is handed to
#: the walk that counts and to the walk that deletes (`objects.owned_tree`),
#: and a thing spared by one and taken by the other is the confirmation lying.
KEEP: frozenset[tuple[str, str]] = frozenset()


def _count_words(counts: Mapping[str, int], forked: int = 0,
                 words: Mapping[str, tuple[str, str]] | None = None) -> str:
    """The counts as a person says them, in the ranking's own order.

    "1 chat". "2 tasks and 1 chat". "1 task, 1 chat and 3 cards". `forked` is
    how many forks hang off the chats among them, said straight after the
    chats, because that is what they are attachments to (`rouh/forks.py`).
    `words` is another name for a kind: a task under a task is a subtask.
    """
    words = words or WORDS
    said = []
    for kind in objects.KINDS:
        many = counts.get(kind) or 0
        if many:
            one, lots = words[kind]
            said.append(f"{many} {one if many == 1 else lots}")
        if kind == "chat" and forked:
            said.append(f"{forked} {'fork' if forked == 1 else 'forks'}")
    if len(said) > 1:
        said[-1] = "and " + said[-1]
    return (", ".join(said[:-1]) + " " + said[-1]) if len(said) > 1 else "".join(said)


def _forks_of(st: objects.ObjectStore, targets) -> tuple[list[str], list[tuple[str, str]]]:
    """The forks hanging off every chat among `targets`, and what they own.

    A fork is owned by nothing - it is filed nowhere and is in no list - but
    it is an attachment to the chat it came off, and a chat that goes takes
    its forks with it, however deep (`rouh/forks.py`). Asked before anything
    is deleted: the database lets go of a fork's row the moment its parent
    goes, and what hung there could not be found afterwards.
    """
    hanging = forks.under([at_id for at_type, at_id in targets if at_type == "chat"])
    held: list[tuple[str, str]] = []
    for fork_id in hanging:
        held.extend(st.owned_tree("chat", fork_id, keep=KEEP))
    return hanging, held


def _may_not_go(kind: str, obj_id: str) -> str:
    """Why this one may not be deleted, or an empty string when it may.

    There is exactly one thing here that may never go, and it is the one the
    delete a chat had of its own always refused: General is the thread
    everything with no home yet is said in, so deleting it would be deleting
    the place the next thing lands.

    Asked in `plan` and again in `remove`, because the page is not what decides
    this: a message can be sent by anything at all, and a refusal that lives in
    the dialog is a refusal that is not there.
    """
    if kind not in objects.KINDS:
        return f"There is no such thing as a {kind}."
    if (kind, obj_id) in KEEP:
        return "That is never deleted."
    return ""


def label_of(kind: str, obj_id: str) -> str:
    """What to call one object in a sentence: its name, with a task's number."""
    said = describe(kind, obj_id) or {}
    name = str(said.get("label") or obj_id)
    number = said.get("number")
    return f"{number} {name}" if number is not None else name


def plan(kind: str, obj_id: str) -> dict:
    """What deleting this would take with it, in words a person can read.

    Answered before anything is written and shown in the confirmation, so
    nobody deletes a project and finds out afterwards that forty chats went
    with it. The counts are the `owns` subtree, which is exactly what `remove`
    deletes.

    `running` is the runs in that subtree that are still going. They are
    stopped first, by their own owner, and the sentence says so.
    """
    st = store()
    if st is None:
        return {"ok": False, "why": "The object model is not on."}
    refused = _may_not_go(kind, obj_id)
    if refused:
        return {"ok": False, "why": refused}
    row = {"project": st.get_project, "task": st.get_task, "chat": st.get_chat,
           "run": st.get_run, "artifact": st.get_artifact}[kind](obj_id)
    if row is None:
        return {"ok": False, "why": "It is not here any more."}
    held = st.owned_tree(kind, obj_id, keep=KEEP)
    hanging, under_forks = _forks_of(st, [*held, (kind, obj_id)])
    counts: dict[str, int] = {}
    running: list[dict] = []
    for at_type, _at_id in [*held, *under_forks]:
        counts[at_type] = counts.get(at_type, 0) + 1
    if kind == "task" and getattr(row, "folder", ""):
        # And the subtasks that are folders and nothing else, which go with
        # the folder as surely as the ones with rows (`_take_in_step`).
        known = {getattr(st.get_task(i), "folder", "") for t, i in held if t == "task"}
        loose = _step_folders(row.folder) - known
        if loose:
            counts["task"] = counts.get("task", 0) + len(loose)
    in_it: list[dict] = []
    for at_type, at_id in [*held, *under_forks, (kind, obj_id)]:
        if at_type != "run":
            continue
        run_row = st.get_run(at_id)
        if run_row is None:
            continue
        said = {"id": at_id, "title": run_row.title, "policy": run_row.policy,
                "state": run_row.state, "going": run_row.state in STILL_GOING}
        in_it.append(said)
        if said["going"]:
            running.append(said)
    # What a task holds is its subtasks, which is what the person calls them.
    also = _count_words(counts, len(hanging), SUBTASK_WORDS if kind == "task" else None)
    one = WORDS[kind][0]
    if kind == "task" and (st.owner_of("task", obj_id) or ("",))[0] == "task":
        one = "subtask"
    # The person's own words for this, on 22 September 2026: `"test project"
    # and all of its chats will be permanently deleted. This can't be undone.`
    # The name is already on the line above it in the dialog, so this is the
    # rest of that sentence with the real counts in it, and the last clause is
    # the dialog's own red line.
    sentence = (f"Its {also} will be permanently deleted." if also
                else f"Nothing else belongs to this {one}.")
    if getattr(row, "folder", ""):
        held_files = _folder_words(row.folder) if kind == "task" else ""
        sentence += (f" Its folder in the workspace goes with it, and everything in it:"
                     f" {held_files}." if held_files
                     else " Its folder in the workspace goes with it.")
    if running:
        sentence += (" One run under it is still going and will be stopped first."
                     if len(running) == 1 else
                     f" {len(running)} runs under it are still going and will be"
                     " stopped first.")
    return {"ok": True, "kind": kind, "id": obj_id, "label": label_of(kind, obj_id),
            "what": one, "counts": counts, "also": also, "sentence": sentence,
            # Every chat and every run in the subtree, named: the page shows
            # the counts, and the server has work to do for each one before
            # and after the rows go - a terminal to stop, a tape to throw
            # away - which it cannot do from a number.
            "chats": [at_id for at_type, at_id in [*held, (kind, obj_id)]
                      if at_type == "chat"] + hanging
                     + [at_id for at_type, at_id in under_forks if at_type == "chat"],
            "forks": len(hanging),
            "runs": in_it, "running": running,
            "total": len(held) + len(hanging) + len(under_forks) + 1}


def _step_folders(folder: str) -> set[str]:
    """Every subtask folder under a task's folder, however deep, as paths in
    the workspace."""
    from . import objecttree

    root = _workspace()
    found: set[str] = set()
    if not root or not folder:
        return found
    base = Path(root)
    want = [(folder, 0)]
    while want:
        at, depth = want.pop()
        if depth > MAX_STEPS_DEEP:
            continue
        try:
            names = sorted(os.listdir(base / at))
        except OSError:
            continue
        for name in names:
            path = base / at / name
            if (name in objecttree.NOT_OBJECTS or path.is_symlink() or not path.is_dir()
                    or not objecttree.is_a_task(name, inside_a_task=True)):
                continue
            found.add(f"{at}/{name}")
            want.append((f"{at}/{name}", depth + 1))
    return found


def _folder_words(folder: str) -> str:
    """What is written in a task's folder, as the delete dialog says it.

    Petar, 27 September 2026 (fr_3273da8d3be9), on deleting a task: it
    "deletes the associated items with it: chats, goal, subtasks, md files,
    source files and folders, agent md, html pages". The rows count the
    chats and the subtasks; this counts what is on disk, subtasks' folders
    included, because the whole folder goes. What makes a folder an object
    (`.object.json`) is not a file anybody wrote, and is left
    out of the count. "" when there is nothing, or nothing can be read.
    """
    from . import goals, pages

    root = _workspace()
    if not root or not folder:
        return ""
    base = os.path.realpath(os.path.join(root, *str(folder).split("/")))
    if not base.startswith(os.path.realpath(root) + os.sep) or not os.path.isdir(base):
        return ""
    goal = False
    try:
        goal = goals.is_goal(goals._meta(Path(base)))
    except Exception:
        goal = False
    agents = os.path.isfile(os.path.join(base, "AGENTS.md"))
    md = pages_n = other = 0
    for at, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__")]
        # An explainer built as one file per page is one page (`pages.explainer_parts`).
        parts = pages.explainer_parts(at) if "index.html" in files else frozenset()
        for name in files:
            if name in (".object.json", ".DS_Store") or name in parts:
                continue
            if at == base and (name == "AGENTS.md" or (goal and name == "goal.md")):
                continue
            low = name.lower()
            if low.endswith(".md"):
                md += 1
            elif low.endswith((".html", ".htm")):
                pages_n += 1
            else:
                other += 1
    said = []
    if goal:
        said.append("its goal")
    if agents:
        said.append("its AGENTS.md")
    for many, one, lots in ((md, ".md file", ".md files"), (pages_n, "page", "pages"),
                            (other, "other file", "other files")):
        if many:
            said.append(f"{many} {one if many == 1 else lots}")
    if len(said) > 1:
        return ", ".join(said[:-1]) + " and " + said[-1]
    return "".join(said)


def remove(kind: str, obj_id: str) -> dict:
    """Delete an object, everything it owns, and what any of it wrote out.

    The rows first, in one transaction, then the disk, because the rows are the
    truth and what is on disk is written out from them: a file left behind by a
    failed unlink is litter, and a row left behind by a failed delete is the
    thing coming back on the next page load.
    """
    st = store()
    if st is None:
        return {"ok": False, "why": "The object model is not on."}
    refused = _may_not_go(kind, obj_id)
    if refused:
        return {"ok": False, "why": refused}
    label = label_of(kind, obj_id)
    # Everything the rows know about the disk, read before the rows go.
    targets = [*st.owned_tree(kind, obj_id, keep=KEEP), (kind, obj_id)]
    loose_steps = 0
    if kind == "task":
        top = st.get_task(obj_id)
        if top is not None and top.folder:
            known = {getattr(st.get_task(i), "folder", "") for t, i in targets if t == "task"}
            loose_steps = len(_step_folders(top.folder) - known)
    hanging, under_forks = _forks_of(st, targets)
    targets = [*under_forks, *targets]
    idents = [at_id for _at_type, at_id in targets] + hanging
    going = set(idents)
    files: list[str] = []
    folders: list[str] = []
    steps_of: list[tuple[str, str]] = []
    for at_type, at_id in targets:
        if at_type == "artifact":
            art = st.get_artifact(at_id)
            if art is not None and art.path:
                files.append(art.path)
        elif at_type in ("project", "task"):
            row = st.get_project(at_id) if at_type == "project" else st.get_task(at_id)
            if row is None or not row.folder:
                continue
            folders.append(row.folder)
            # A step is named in its task's meta, so it has to be
            # taken out of it - unless that task is going too, in which case
            # the file is about to be deleted and writing to it first is both
            # pointless and, because `git rm` refuses a modified file, the
            # thing that leaves the deletion unstaged.
            owner = st.owner_of(at_type, at_id)
            if not owner or owner[0] != "task" or owner[1] in going:
                continue
            held = st.get_task(owner[1])
            if held is not None and held.folder:
                steps_of.append((held.folder, row.folder.split("/")[-1]))
    try:
        gone = st.delete(kind, obj_id, keep=KEEP)
        # And the forks that hung off any chat that went, each with whatever
        # it owns. Deepest first, which is the order `forks.under` gives.
        if gone:
            for fork_id in hanging:
                gone = st.delete("chat", fork_id, keep=KEEP) + gone
    except objects.Refused as exc:
        return {"ok": False, "why": str(exc)}
    except Exception:
        log.exception("could not delete %s %s", kind, obj_id)
        return {"ok": False, "why": "That could not be deleted."}
    if not gone:
        return {"ok": False, "why": "It is not here any more."}
    # Never a link left pointing at something that is not there. `delete` leaves
    # none of its own; this is the whole table, every time, because it is one
    # query and a delete is the moment to ask.
    orphans = st.sweep_links()
    counts: dict[str, int] = {}
    # The subtree, and not the object itself: the sentence reads "and so is
    # everything under it", so the thing being deleted must not be counted
    # among what went with it.
    forked = 0
    for at_type, ident in gone:
        if (at_type, ident) == (kind, obj_id):
            continue
        if at_type == "chat" and ident in hanging:
            forked += 1
            continue
        counts[at_type] = counts.get(at_type, 0) + 1
    if loose_steps:
        counts["task"] = counts.get("task", 0) + loose_steps
    swept = _sweep_disk(files, folders, idents, steps_of)
    log.info("deleted %s %s and %d object(s) under it", kind, obj_id, len(gone) - 1)
    also = _count_words(counts, forked, SUBTASK_WORDS if kind == "task" else None)
    return {"ok": True, "kind": kind, "id": obj_id, "label": label,
            "gone": [{"type": t, "id": i} for t, i in gone], "counts": counts,
            "orphan_links": orphans,
            # Which workspace folders went, so a page showing one of them can
            # take itself off it. A task deleted while its own page was in the
            # canvas went on being drawn there, which is the deleted thing
            # still on the screen.
            "folders": swept,
            "did": f"\u201c{label}\u201d is gone." if not also else
                   f"\u201c{label}\u201d is gone, and so is everything under it: {also}."}


def _sweep_disk(files: list[str], folders: list[str], idents: list[str],
                steps_of: list[tuple[str, str]]) -> list[str]:
    """Take away what the deleted rows had written out, and say what went.

    The rows are already gone by the time this runs, so nothing here can leave
    the database half deleted: the worst a failure costs is a file nobody can
    reach from anywhere, which is said in the log.
    """
    from . import objecttree, steps as steps_mod

    root = _workspace()
    if not root:
        return []
    for rel in files:
        _unlink(root, rel)
    for folder, name in steps_of:
        try:
            steps_mod.forget_step(os.path.join(root, *folder.split("/")), name,
                                  root)
        except Exception:
            log.exception("the step %s could not be taken out of %s", name, folder)
    if not folders:
        return []
    try:
        return objecttree.erase(root, idents, folders)["folders"]
    except Exception:
        log.exception("the folders %s could not be removed", folders)
        return []


def _unlink(root: str, rel: str) -> None:
    """One artifact's bytes, and the step folder holding them if it is now empty.

    Inside the workspace or not at all: `path` is written by this repository
    and is always relative to the workspace, and a path that climbs out of it
    is a bug worth refusing rather than following.
    """
    whole = os.path.realpath(os.path.join(root, *str(rel).split("/")))
    if not whole.startswith(os.path.realpath(root) + os.sep):
        log.warning("refusing to remove %s: it is outside the workspace", rel)
        return
    try:
        if os.path.isfile(whole):
            os.remove(whole)
        folder = os.path.dirname(whole)
        if os.path.isdir(folder) and not os.listdir(folder):
            os.rmdir(folder)
    except OSError:
        log.exception("could not remove the file %s", rel)
