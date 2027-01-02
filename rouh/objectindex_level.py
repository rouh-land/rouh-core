"""One level of a task: a task's or a subtask's own page.

`_level` draws it, step by step: what the page is of (`_Here`), what it asks
the person and the status beside its name, what it built, the cards and chats
that are its own, what is directly in it, and then each section in the order
the page has them. `_subtasks` is what its subtasks' lines say, all the way
down, and `_chat_rows` its chats with their forks under them.

The sections with controls on them are drawn in `objectindex_panels.py` and the
plain lines in `objectindex_rows.py`. `objectindex` imports this module at its
bottom, so everything another module used to read there is still reached as
`objectindex.<name>`.
"""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from . import addressing, archiving, content, content_page, docview, objects, pages, task_origin, taskicons
from .objectindex_rows import (KIND_WORDS, MOST_LISTED, _card_rows, _holds_words, _kind_pill,
                               _object_row, _page_rows, _run_rows, _section, icon_mark)
from .objectindex_shared import (MAX_DEPTH, STATE_WORDS, _Tree, _Under, _called, _over, _own_page,
                                 _step_number, _within, log, stamp)


def _subtasks(root, tree: _Tree, under: _Under, here: dict, rel: str,
              depth: int = 1, kept: dict | None = None) -> list[dict]:
    """This level's subtasks, newest first, as their lines say them.

    The step folders on disk directly in its own folder, and the step rows it
    owns wherever their folders are: a subtask whose row names a folder in
    another copy of the task is this task's all the same (`places_of` has the
    same rule, and the reason for it). Each is ``{folder, href, num, title,
    about, chip, page, holds}``: ``href`` its own page, ``page`` the page it
    built (`_page_of`), or "", and ``holds`` what is in it, in words.

    And ``kids``, its own subtasks, the same shape, all the way down: the page
    hangs them under it the way a chat's forks hang under the chat
    (`_subtask_row`). Petar, 10 October 2026: "sub-sub tasks are not visible
    on the task list. Can you make them like chats?" Until then a task's page
    listed one level, and 89-10-02 was two presses away, behind 89-10.
    """
    ident = str(here.get("id") or "")
    if kept is None:
        kept = archiving.archived()
    rows = {str(r.get("folder") or "") or "#" + r["id"]: r
            for r in (tree.kids(ident, "task") if ident else [])}
    found: dict[str, dict | None] = {}
    for name in _contents(root, rel)["subtasks"]:
        folder = f"{rel}/{name}"
        found[folder] = rows.pop(folder, None)
    found.update(rows)
    ordered = sorted(found, reverse=True,
                     key=lambda at: (pages._step_key(at.rsplit("/", 1)[-1]), at))
    out = []
    for at in ordered:
        row = found[at]
        folder = "" if at.startswith("#") else at
        name = folder.rsplit("/", 1)[-1] if folder else ""
        title, about = (_step_title(root, folder, row) if folder
                        else (row["title"] or row["slug"] or row["id"], ""))
        held = _contents(root, folder)
        page = _page_of(held)
        counts = {"subtask": len(held["subtasks"]),
                  "page": (len(content_page.split(root, folder, held)[0]) if content.on() else len(held["pages"])),
                  "md": len(held["md"]), "file": len(held["files"]),
                  "folder": len(held["folders"])}
        if page.lower() == docview.STEP_FILE and not content.on():
            counts["page"], counts["md"] = 1, counts["md"] - 1
        if row is not None:
            inside = {f"{folder}/{n}" for n in held["subtasks"]}
            counts["subtask"] += sum(1 for k in tree.kids(row["id"], "task")
                                     if (k.get("folder") or "") not in inside)
            for kind, many in under.own("task", row["id"]).items():
                word = "card" if kind == "artifact" else kind
                counts[word] = counts.get(word, 0) + len(many)
        state = str((row or {}).get("status") or "")
        if state == "done":
            # A step of a goal done with nothing made is not called Done
            # (`goals.done_pill`).
            from . import goals

            try:
                state = goals.done_pill(SimpleNamespace(folder=folder)) or state
            except Exception:
                log.exception("whether step %s is complete could not be read", folder)
        out.append({
            "folder": folder,
            # Archived with its task or on its own (`rouh/archiving.py`): it is
            # listed under Archived and not with the live subtasks.
            "archived": row is not None and row["id"] in kept,
            "href": _own_page({"folder": folder}),
            "num": _step_number(row if row is not None else {"slug": name}),
            "title": title,
            # Its icon, in front of its title (`rouh/taskicons.py`), and its id, which a press
            # on the icon changes it by.
            "id": (row or {}).get("id") or "",
            "icon": taskicons.shown(tree.icons.get((row or {}).get("id") or "", ""), title),
            "about": about or (content_page.opening(root, folder, {"name": page, "md": ""}) if page.endswith(".html") and content.on() else ""),
            "chip": (f'<span class="task-status" data-status="{html.escape(state)}">'
                     f'{html.escape(STATE_WORDS.get(state, state))}</span>'
                     if state and state != "open" else ""),
            "page": ("" if not page or content.on() else doc_url(folder, page)
                     if page.lower() == docview.STEP_FILE
                     else pages.url_for(f"{folder}/{page}")),
            "holds": _holds_words(counts),
            # The page's own file in its folder, for the PDF in its three dots (`_subtask_dots`).
            "page_file": page,
            "kids": (_subtasks(root, tree, under, row if row is not None else {}, folder, depth + 1,
                               kept)
                     if folder and depth < MAX_DEPTH else []),
        })
    return out


def _chat_rows(under: _Under, found, drew: dict[str, int] | None = None,
               person=None) -> list[str]:
    """One line per chat. `drew` is how many cards each drew, for a list of
    chats alone, which says so on the line in place of the word "Chat".
    With ``person``, each line has its own three dots (`_chat_line`)."""
    rows = []
    for _k, ident in found:
        row = under.row("chat", ident)
        if row is None:
            continue
        if drew is None:
            chip = _kind_pill("Chat")
        else:
            many = drew.get(ident, 0)
            chip = (f'<span class="ocards">{many} card{"" if many == 1 else "s"}</span>'
                    if many else "")
        rows.append(_chat_line(
            _object_row("chat", addressing.url_for("chat", ident), row.title or "Untitled",
                        stamp(row.last_activity or row.created_at, datetime.now()), chip),
            row, person))
        rows.extend(_fork_rows(under, ident, person))
    return rows


def _fork_rows(under: _Under, chat_id: str, person=None) -> list[str]:
    """The forks of one chat, each a line indented under it.

    A fork is a side question asked of its chat and is in no list of its
    own (`rouh/forks.py`), so before 5 October 2026 a task's page never
    showed one, and the only way back into a fork was its mark in the
    middle of the conversation. Petar asked for them grouped under the chat
    they came off: each one a line, deeper for a fork of a fork, that opens
    it on its strip beside the chat. A fork detached from its chat is not
    one any more, and is not here (`forks.detach`).
    """
    from . import forks

    rows = []
    for ident, depth in forks.family(chat_id):
        row = under.row("chat", ident)
        if row is None:
            continue
        rows.append(_chat_line(_object_row(
            "fork", addressing.url_for("chat", ident), row.title or "Untitled",
            stamp(row.last_activity or row.created_at, datetime.now()),
            _kind_pill("Fork"),
            extra=f' data-depth="{min(depth, 4)}"'), row, person))
    return rows


class _Here:
    """What one page is of, which every step of drawing it reads."""

    def __init__(self, store: objects.ObjectStore, root, tree: _Tree, here: dict, rel: str,
                 person=None) -> None:
        self.store = store
        self.root = root
        self.tree = tree
        self.here = here
        self.rel = rel
        self.person = person
        self.under = _Under(store)
        self.ident = str(here.get("id") or "")
        self.called = _called(tree, here)
        self.over = _over(tree, here)
        self.now = datetime.now()
        self.shown = (str(here["number"]) if here.get("number") is not None
                      else _step_number(here))
        self.base = Path(str(root)) if root else Path(".")


def _level(store: objects.ObjectStore, root, tree: _Tree, here: dict, rel: str,
           names=(), person=None) -> str:
    """One task's or one subtask's own page: its subtasks, and what is its own.

    Its name, with the date it last changed on the same line at the right,
    and under it, in this order, the order Petar asked for on 24 September
    2026 (fr_a52896d17de5): "move chats to the very top immediately under
    the title. Pages after that, decisions section, after that, subtasks
    after that, and finally 'Directly in this task'".

    - **Its chats**, newest first, each saying how many cards it drew. The
      conversations are where the work on a task is done and talked about,
      so they come first.
    - **Its page**, only when this level built one itself: its `index.html`,
      any other page in its own folder, or the `step.md` Rouh wrote for it.
    - **Its decision**: what a waiting task asks the person, as one compact
      card that opens in place into the whole box (`_waiting_panel`). There
      is no page of its own to go to: "decisions can be clicked to be
      expanded to a card, as we will not have additional pages."
    - **Its subtasks**, one line each, newest first (`_subtasks`). A press
      opens the subtask's own page, which is this same function one level
      down; the button on the line opens the page it built.
    - **What is directly in it**: the runs and cards that belong to this
      level and not to a subtask of it, then its `.md` files, its other files
      and its folders. A card that is one of the pages already on this page,
      its own or a subtask's, is not listed again: it is the page. Nor is a
      card one of the chats above drew: it is in that chat, and the chat's
      Cards lays all of them out (`artifacts.drawn_in`).

    The path and the counts that were under the name went the same day
    ("remove this: task · work/acme/61.messaging", and the counts):
    the breadcrumb already says where the task is, and each section counts
    its own.
    """
    at = _Here(store, root, tree, here, rel, person)
    ident, called = at.ident, at.called

    asking, state, status = _asks_and_status(at, names)
    _own, _others, when = _facts(root, rel)

    # ---- what is in it ----
    held = _contents(root, rel)
    if content.on():
        # A document and the page it became are one thing, and what Rouh keeps for itself is apart.
        return _inside(at, held, asking, state, status, when)
    subs = _subtasks(root, tree, at.under, here, rel)
    own = at.under.own("task", ident) if ident else {}

    # Its own place in the Archive, if it has one: a pill beside its name,
    # and Unarchive in place of Archive in its menu (`_task_dots`).
    shelved = bool(ident) and ident in archiving.archived(store)
    # Who made it, when that was not him (`rouh/task_origin.py`): said beside its name,
    # and the menu offers to make it his own, somebody else's or Rouh's.
    made_for = task_origin.origins(store).get(ident) if ident else None
    built = _built_here(at, held)
    # Its own `index.html`, which its menu offers to work on live as a page (`_live_items`).
    main_page = next((n for n in held["pages"] if n.lower() == "index.html"), "") if person is not None else ""
    cards, drew = _cards_here(at, own, subs)
    chats = _chats_here(at, own)
    rows, more = _runs_and_cards(at, own, cards)
    # A goal's `goal.md` is its goal, which has a line of its own above.
    goal_row = _goal_row(store, ident, rel) if called == "Task" else ""
    files, files_many = _files_here(at, held, built, goal_row)
    rows += files
    here_many = len(own.get("run", ())) + len(cards) + files_many

    body = []
    # The Slack channels linked to it, one small line each (`_slack_section`).
    if called == "Task":
        body.append(_slack_section(person, ident))
    # A step of a goal says what the step is before anything else: that is
    # what the Goals page's Open was pressed to see.
    step_of = _goal_step_panel(store, at.under, ident)
    if step_of:
        body.append(step_of)
    # Chats first (Petar, 17 December 2026, designs/chats-first/): a task's page is one page, in this
    # order - what needs the person, its sub-tasks, the chats about it, its pages - and the rest under
    # them. Where each goes is said where it is drawn; this is where the four are put in that order.
    chats_sec = (_section("Chats about this", len(chats),
                          "".join(_chat_rows(at.under, chats[:MOST_LISTED], drew, person)),
                          cls="ochats") if chats else "")
    # A goal is one thing on its task's page, opened like a page: its streams
    # and what they wait on the person for are on a page of its own
    # (`goal_page`). Petar, 27 September 2026 (fr_b083c37a634d): "the
    # homepage should remain with list of things (chats, subtasks, etc), and
    # just like HTML can be clicked the goal can be clicked to go to the
    # specialized page."
    goal_sec = _section("Goal", 1, goal_row, cls="opages one ogoalrow", cut=False) if goal_row else ""
    pages_sec = _pages_section(at, built)
    needs = _needs_you(at, asking, state, step_of)
    if needs:
        body.append(needs)
    # What its subtasks' own chats sent up to it (`rouh/subtasknotes.py`):
    # the decisions that belong to the whole task, each opening the chat it
    # was made in.
    sent_up = _sent_up(ident)
    if sent_up:
        body.append(_section(w("From its subtasks"), len(sent_up),
                             "".join(_sent_up_row(one, at.now) for one in sent_up[:MOST_LISTED]),
                             cls="onotes"))
    if subs:
        body.append(_subtask_section(subs, whole=shelved, rel=rel, person=person))
    # Then the chats about it, its goal and its pages, after what needs the person and its sub-tasks.
    body.extend(part for part in (chats_sec, goal_sec, pages_sec) if part)
    # What the person uploaded to it with Upload in its header, newest last,
    # just above what is directly in it (`_task_files_section`).
    body.append(_task_files_section(ident))
    if rows:
        body.append(_section(
            f"Directly in this {w(called).lower()}", here_many, "".join(rows), cls="oown",
            cut=False,
            tail=(f'<p class="omore">and {" and ".join(more)} more</p>' if more else "")))
    body.extend(_last_sections(at))
    # And last of everything, its archived subtasks, closed until pressed (`_archive_section`).
    if subs:
        body.append(_archive_section(subs, whole=shelved, rel=rel, person=person))

    head = _head(at, status, shelved, made_for, main_page, when)
    return head + ("".join(body) or
                   f"{w('<p class="none">Nothing in this yet. A subtask, a page, a .md, a chat, ')}"
                   'a run or a card filed here appears on this page.</p>')


def _inside(at: _Here, held: dict, asking: tuple | None, state: str, status: str, when: float) -> str:
    """What is inside an item (`rouh/content_page.py`): the page it opens on and its other pages, its subitems,
    chats, files and Google documents, and last, closed, what Rouh keeps for itself.

    What needs the person is above all of it, as on a task's page. Each thing is on it once."""
    store, root, rel, person, ident, called = at.store, at.root, at.rel, at.person, at.ident, at.called
    from . import taskmeta

    meta = taskmeta.get(rel, root)
    found, notes = content_page.split(root, rel, held, meta.get(content_page.SHOWN) or ())
    main = content_page.main_of(root, rel, held, meta)
    found.sort(key=lambda one: one["name"] != main)
    subs = _subtasks(root, at.tree, at.under, at.here, rel)
    own = at.under.own("task", ident) if ident else {}
    shelved = bool(ident) and ident in archiving.archived(store)
    made_for = task_origin.origins(store).get(ident) if ident else None
    cards, drew = _cards_here(at, own, subs)
    chats = _chats_here(at, own)
    rows, more = _runs_and_cards(at, own, cards)
    goal_row = _goal_row(store, ident, rel) if called == "Task" else ""
    if goal_row:
        notes = [n for n in notes if n != GOAL_DOC]

    def page_row(one: dict) -> str:
        title = content_page.title_of(root, rel, one)
        if one["name"].lower() == "index.html" and called == "Subtask" and at.here.get("title"):
            title = at.here["title"]
        first = len(found) > 1 and one["name"] == main
        said = html.escape(content_page.opening(root, rel, one))
        row = (f'<a class="prow cpage" href="{html.escape(pages.url_for(rel + "/" + one["name"]), quote=True)}" '
               f'data-kind="page"><span class="omark" aria-hidden="true">{PAGE_SVG}</span>'
               f'<span class="ptext"><span class="phead"><span class="oname">{html.escape(title)}</span></span>'
               f'{f"<span class=pabout>{said}</span>" if said else ""}</span>'
               f'{"<span class=pfirst>Opens first</span>" if first else ""}</a>')
        step = called == "Subtask" and one["name"].lower() == "index.html"
        return _item_line(row, rel, one["name"], person, title, rename="step" if step else "page",
                          first=len(found) > 1 and not first, drop=True)

    def note_row(name: str) -> str:
        return _item_line(
            _object_row("md", doc_url(rel, name), content_page.notes_said(name),
                        stamp(_changed(at.base / rel / name), at.now)),
            rel, name, person, content_page.notes_said(name), show=name[:-3] + ".html" not in held["pages"])

    new_page = ('<button type="button" class="obtn" id="tkNewPage" hidden>New page</button>'
                if person is not None and not shelved else "")
    body = [_slack_section(person, ident) if called == "Task" else "", _goal_step_panel(store, at.under, ident)]
    body.append(_needs_you(at, asking, state, body[1]))
    sent_up = _sent_up(ident)
    if sent_up:
        body.append(_section(w("From its subtasks"), len(sent_up),
                             "".join(_sent_up_row(one, at.now) for one in sent_up[:MOST_LISTED]), cls="onotes"))
    if goal_row:
        body.append(_section("Goal", 1, goal_row, cls="opages one ogoalrow", cut=False))
    if found or new_page:
        heading = f'<h2 class="divider">Pages<span class="c">{len(found)}</span></h2>' if found else ""
        body.append(f'<section class="oset opages cpages"><div class="chead">{heading}'
                    f'{new_page}</div><div class="rows">{"".join(page_row(one) for one in found)}</div></section>')
    if subs:
        body.append(_subtask_section(subs, whole=shelved, rel=rel, person=person))
    if chats:
        body.append(_section("Chats", len(chats), "".join(_chat_rows(at.under, chats[:MOST_LISTED], drew, person)),
                             cls="ochats"))
    files, many = _files_here(at, {**held, "md": []}, [], "")
    body.append(_task_files_section(ident, "".join(files), many))
    if rows:
        body.append(_section("Runs and cards", len(own.get("run", ())) + len(cards), "".join(rows), cls="oown",
                             cut=False,
                             tail=(f'<p class="omore">and {" and ".join(more)} more</p>' if more else "")))
    body.extend(_last_sections(at))
    if notes:
        body.append(f'<details class="oset oarchived onotes-own"><summary class="divider">Rouh\'s working notes'
                    f'<span class="c">{len(notes)}</span></summary>'
                    f'<div class="rows">{"".join(note_row(n) for n in notes)}</div></details>')
    if subs:
        body.append(_archive_section(subs, whole=shelved, rel=rel, person=person))
    main_page = next((n for n in held["pages"] if n.lower() == "index.html"), "") if person is not None else ""
    return (_head(at, status, shelved, made_for, main_page, when)
            + f'<div class="oinside">{"".join(part for part in body if part)}</div>')


#: The lines on a page's small sheet.
PAGE_SVG = ('<svg viewBox="0 0 16 18" width="16" height="18" fill="none" stroke="currentColor" stroke-width="1.8" '
            'stroke-linecap="round"><path d="M1.5 3h9M1.5 8h13M1.5 13h11"/></svg>')


def _status_of(at: _Here) -> str:
    """The status it really has, of the six, for the menu that changes it; "" where it has no row."""
    try:
        row = at.store.get_task(at.ident) if at.ident else None
    except Exception:
        log.exception("the status of %s could not be read", at.ident)
        row = None
    return str(getattr(row, "status", "") or "")


def _status_said(at: _Here, state: str) -> str:
    """To do, Doing or Stopped beside its name, where a status is something he gave it (`rouh/content.py`).
    Waiting and Done have said theirs already, and one with no status says nothing."""
    now = _status_of(at) if state == "open" and content.on() else ""
    if now not in ("not-started", "in-progress", "stopped"):
        return ""
    from .objectindex_panels_menus import STATUS_SAID

    return (f'<button type="button" class="task-status tkpill" data-status="open" data-help="item-status" '
            f'aria-label="Status: {STATUS_SAID[now]}. Change it">{html.escape(STATUS_SAID[now])}</button>')


def _asks_and_status(at: _Here, names=()) -> tuple[tuple | None, str, str]:
    """What it asks the person (`_asking`), or None; its state; and the pills beside its name."""
    state = str(at.here.get("status") or "")
    # What it asks the person, and whether they have answered it
    # (`_waiting_panel`). A task they have answered is waiting on the job that
    # took the answer in, and its pill says so rather than Waiting; one whose
    # question they dismissed asks nothing of them, and has no pill.
    asking = (_asking(at.root, at.rel, names, at.ident)
              if at.called == "Task" and state in ("waiting", "done") else None)
    pill = state
    if state == "waiting" and asking and asking[3] is not None:
        pill = "answered" if asking[3].answer else ""
    if state == "done" and at.ident:
        from . import goals

        try:
            pill = goals.done_pill(at.store.get_task(at.ident)) or pill
        except Exception:
            log.exception("whether step %s has anything to show could not be read", at.ident)
    status = (f'<span class="task-status" data-status="{html.escape(pill)}">'
              f'{html.escape(STATE_WORDS.get(pill, pill))}</span>'
              if pill and pill != "open" else "")
    status += _status_said(at, state) + _silo_chips(at.person, at.ident)
    return asking, state, status


def _built_here(at: _Here, held: dict[str, list[str]]) -> list[dict]:
    """Its own page, and only its own: a subtask's is on the subtask's line."""
    root, rel, here, shown = at.root, at.rel, at.here, at.shown
    built = []
    if held["pages"]:
        step = shown if at.called == "Subtask" else ""
        built = built_pages(root, [(rel, step, rel)],
                            {rel: here["title"]} if here.get("title") else None)
        for one in built:
            one["step"] = one["step"] or shown
    elif _page_of(held):
        name = _page_of(held)
        built = [{"rel": f"{rel}/{name}", "href": doc_url(rel, name), "step": shown,
                  "title": _md_title(at.base / rel / name, name) or here.get("title") or name,
                  "about": ""}]
    return built


def _cards_here(at: _Here, own: dict, subs: list[dict]) -> tuple[list, dict[str, int]]:
    """The cards to list as its own, each with the path it opens, and how many
    cards each of its chats drew, which are found there instead."""
    under = at.under
    # A card that showed one of the pages on this page is recorded with that
    # page's path, and is that page: listing it again as well is the "same
    # thing twice" Petar could not tell apart on task 56.
    places = [at.rel] + [s["folder"] for s in subs if s["folder"]]
    held_cards = [card for _k, card in own.get("artifact", ())]
    # Which of this level's chats drew each card it holds, so a card drawn in
    # one is found there and not listed again under the chats.
    talked = {chat for _k, chat in own.get("chat", ())}
    drawn = {card: chat for card, chat in under.drawn_in(held_cards).items()
             if chat in talked}
    drew: dict[str, int] = {}
    cards = []
    for card in held_cards:
        row = under.row("artifact", card)
        if row is None:
            continue
        if card in drawn:
            if row.kind == "card":
                drew[drawn[card]] = drew.get(drawn[card], 0) + 1
            continue
        path = _mended(at.store, at.root, under, at.tree, row) or under.page_of(card)
        if any(_within(path, place) for place in places):
            continue
        cards.append((row, path))
    return cards, drew


def _chats_here(at: _Here, own: dict) -> list[tuple[str, str]]:
    """Its chats, the one talked in last first."""
    def last_said(found) -> float:
        row = at.under.row("chat", found[1])
        return (row.last_activity or row.created_at or 0.0) if row is not None else 0.0

    return sorted(own.get("chat", ()), key=last_said, reverse=True)


def _runs_and_cards(at: _Here, own: dict, cards: list) -> tuple[list[str], list[str]]:
    """The lines of its own runs and cards, and in words what was too many to list."""
    rows, more = [], []

    def some(found: list, word: str) -> list:
        if len(found) > MOST_LISTED:
            many = len(found) - MOST_LISTED
            more.append(f"{many} {KIND_WORDS[word][0 if many == 1 else 1]}")
        return found[:MOST_LISTED]

    rows += _run_rows(at.under, some(own.get("run", []), "run"))
    rows += _card_rows(some(cards, "card"))
    return rows, more


def _files_here(at: _Here, held: dict[str, list[str]], built: list[dict],
                goal_row: str) -> tuple[list[str], int]:
    """The lines of what is in its folder - its `.md` files, its other files, its
    folders - less what is on the page already, and how many they are."""
    rel, base, now, person = at.rel, at.base, at.now, at.person
    as_page = {one["rel"].rsplit("/", 1)[-1] for one in built}
    rows = []
    mds = [n for n in held["md"] if n not in as_page
           and not (goal_row and n == GOAL_DOC)]
    for name in mds:
        rows.append(_item_line(
            _object_row("md", doc_url(rel, name), _md_title(base / rel / name, name)
                        or name, stamp(_changed(base / rel / name), now), _kind_pill(".md")),
            rel, name, person))
    for name in held["files"]:
        rows.append(_file_line(_object_row("file", doc_url(rel, name), name,
                                           stamp(_changed(base / rel / name), now),
                                           _kind_pill(_file_word(name))),
                               rel, name, person))
    for name in held["folders"]:
        rows.append(_object_row("folder", doc_url(rel, name), name,
                                _holds(base / rel / name), _kind_pill("Folder")))
    return rows, len(mds) + len(held["files"]) + len(held["folders"])


def _pages_section(at: _Here, built: list[dict]) -> str:
    """The pages it built itself, each with its own three dots, or "" for none."""
    if not built:
        return ""
    rel, person = at.rel, at.person

    def page_dots(row: str, one: dict) -> str:
        inside = one["rel"][len(rel) + 1:] if one["rel"].startswith(rel + "/") else ""
        # A step's own page is called what the step is (`built_pages`), so renaming it
        # renames the step; any other page is called what its `<title>` says.
        names = ("step" if at.called == "Subtask" and inside.lower() == "index.html"
                 else "page" if inside.lower().endswith(".html") else "")
        return (_item_line(row, rel, inside, person, one["title"], rename=names)
                if inside else row)

    return _section("Page" if len(built) == 1 else "Pages", len(built),
                    _page_rows(built, page_dots),
                    cls="opages one" if len(built) == 1 else "opages", cut=False)


def _needs_you(at: _Here, asking: tuple | None, state: str, step_of: str) -> str:
    """What it asks the person, or "" when it asks nothing.

    Drawn the one way every question is drawn
    (`decision.js`): its decision, answered right here and on the Decisions
    page alike (`rouh/decisions.py`). Only on Rouh's own page for its owner;
    anywhere else - another account, the page at its own address with nobody
    signed in - it is the box the page always had, which asks nothing of
    anybody there."""
    decided = _decision_of(at.person, "goal" if step_of else "task",
                           at.rel if step_of else at.ident) if (asking is not None or step_of) else None
    if decided is not None:
        return _section("Needs you", 1, _decision_mount(decided), cls="odecide", cut=False)
    if asking is not None:
        # A task that is done draws it only when it still asks something,
        # which is then optional.
        panel = _waiting_panel(at.rel, at.shown, asking, state, into=_answered_in(at.ident))
        if panel:
            return _section("Needs you", 1, panel, cls="odecide", cut=False)
    return ""


def _last_sections(at: _Here) -> list[str]:
    """What stands under everything else on the page, each only when it has something to say."""
    person, root, rel = at.person, at.root, at.rel
    out = []
    # What the sources of its pages, and its subtasks' pages, really say: Sources belongs to the
    # task and is reached from here, not from the navigation (`_sources_section`). Last of all,
    # below everything else on the page: Petar, 17 October 2026 (fr_68562c1ca11f), "on a task
    # page, sources should be at the very bottom. it is the last thing I would ever look at".
    checked = _sources_section(person, root, rel)
    if checked:
        out.append(checked)
    # And the Google documents its notes link to, each with What changed, last of all
    # (`rouh/task_docs.py`).
    from . import task_docs

    linked_docs = task_docs.section(person, root, rel)
    if linked_docs:
        out.append(linked_docs)
    # And the replies it drafted for the person to send from their own mail, until they are sent
    # (`rouh/to_send.py`).
    from . import to_send

    sends = to_send.section(person, root, rel)
    if sends:
        out.append(sends)
    # And what its notes' Where this stands still says is open, each with Done
    # (`rouh/open_items.py`).
    from . import open_items

    still = open_items.section(person, root, rel)
    if still:
        out.append(still)
    # And, when its notes say something is due soon, the free time left before that date
    # (`rouh/task_time.py`).
    from . import task_time

    soon = task_time.section(person, root, rel)
    if soon:
        out.append(soon)
    return out


def _head(at: _Here, status: str, shelved: bool, made_for, main_page: str, when: float) -> str:
    """The header: the way up from a subtask, its icon, number, name and pills,
    when it last changed, and its three dots."""
    here, rel, ident, called, over = at.here, at.rel, at.ident, at.called, at.over
    number = f'<span class="num">{html.escape(at.shown)}</span>' if at.shown else ""
    back = ""
    if over is not None and called == "Subtask":
        # The way up, one level, as a folder has: its task, or the subtask
        # it is in.
        up = (str(over["number"]) if over.get("number") is not None
              else _step_number(over))
        words = f"{w(_called(at.tree, over))} {up}".strip() + " · " + (
            over.get("title") or over.get("slug") or over.get("folder") or "")
        back = (f'<p class="oback"><a href="{html.escape(_own_page(over), quote=True)}">'
                f'<span aria-hidden="true">←</span> {html.escape(words)}</a></p>')
    # Its icon, as a Notion page has one, which a press changes (`rouh/taskicons.py`).
    titled = here["title"] or here["slug"] or rel
    face = (icon_mark(taskicons.shown(at.tree.icons.get(ident, ""), titled), ident, titled, "hicon")
            if ident else "")
    return (f'<header class="ohead">{back}<div class="otitle">'
            f'<h1 class="oname-big"><span class="otname">{number}{face}'
            f'<span id="tkName">{html.escape(here["title"] or here["slug"] or rel)}</span>'
            f'</span>{status}{ARCHIVED_PILL if shelved else ""}{_for_pill(made_for)}</h1>'
            f'{_was_line(at.store, ident, _changed_on(when, at.now))}'
            f'{_task_dots(called, shelved, bool(ident), made_for, main_page, _status_of(at))}</div>'
            f'</header>')


# What this module reads from the panels and from `objectindex`, imported last:
# every function above reads these only when it is called, so these modules load
# in any order, and `objectindex` imports this one at its own bottom.
from .objectindex_panels import (  # noqa: E402
    ARCHIVED_PILL, _answered_in, _archive_section, _asking, _chat_line, _decision_mount,
    _decision_of, _file_line, _file_word, _for_pill, _goal_row, _goal_step_panel, _item_line,
    _sent_up, _sent_up_row, _silo_chips, _slack_section, _sources_section, _subtask_section,
    _task_dots, _task_files_section, _waiting_panel)
from .objectindex import (  # noqa: E402
    GOAL_DOC, _changed, _changed_on, _contents, _facts, _holds, _md_title, _mended, _page_of,
    _step_title, _was_line, built_pages, doc_url)
from .wording import w
