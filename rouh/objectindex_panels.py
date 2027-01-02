"""The panels and rows of the task browser's own pages, as HTML.

What a task's, a subtask's and a goal step's page is drawn out of
(`objectindex._level` and the pages around it): the Slack, decision, Sources,
subtask, files and goal sections, the header's pin, Upload and three dots, the
box for a question a job is waiting on, and the line, Download and menu of every
file, page, chat and folder listed there. Every function here gives back markup
and writes nothing.

In this file are the panels that read something of `objectindex` itself: the
subtasks and the Archive, a task's files, a goal and its step, the waiting box
put together, a folder's listing and a plain file. The rest are in four modules
that read nothing of it, so they load before it: `objectindex_panels_sections.py`,
`objectindex_panels_menus.py`, `objectindex_panels_waiting.py` and
`objectindex_panels_files.py`.

`objectindex` imports this module at its bottom and re-exports the names in all
five, so callers keep reaching each one as `objectindex.<name>`.
"""
from __future__ import annotations

import html
import os
from pathlib import Path

from . import addressing, objects, pages, waiting
from .objectindex_panels_files import (  # noqa: F401
    DOWNLOAD_ICON, _download, _file_line, _file_word, _folder_empty, _folder_item, folder_dots)
from .objectindex_panels_menus import (  # noqa: F401
    UPLOAD_SVG, WHOSE_ITEMS, _PDF_ITEMS, _chat_line, _dots_line, _dots_menu, _item_acts,
    _item_line, _menu_item, _subtask_dots, _task_dots, _upload_button, _whose_items)
from .objectindex_panels_sections import (  # noqa: F401
    ARCHIVED_PILL, SLACK_MARK, _decision_mount, _decision_of, _for_pill, _sent_up, _sent_up_row,
    _silo_chips, _slack_section, _sources_section, slack_line)
from .objectindex_panels_waiting import (  # noqa: F401
    _CHEVRON, _CROSS, _HANDING_OVER, _RUN_ASKING, _RUN_GOING, _SEND_ARROW, _answer_form,
    _answer_goes, _answered_in, _answered_panel, _asking, _asking_panel, _chat_named,
    _decision_top, _dismiss, _dismissed_line, _job_said, _said_when)


def _subtask_section(subs: list[dict], whole: bool = False, rel: str = "", person=None) -> str:
    """The Subtasks section: the live ones only, or nothing when every one is archived.

    The archived ones are in the Archive at the very bottom of the page
    (`_archive_section`). On a page that is itself archived (`whole`) its
    subtasks went into the Archive with it, and are listed here as they always were.
    """
    live = [s for s in subs if whole or not s["archived"]]
    if not live:
        return ""
    # Folded and opened by its rule (`taskpage.js`, `foldSubs`). Petar, 17 December 2026: "Where it
    # says 'Sub-tasks 55' should have a little > so I can tap that and fold all tasks so I can get
    # to the chats." Drawn open; the page folds it at once when the person folded it last time.
    return (f'<section class="oset osubs ofoldable" id="taskSubs">'
            f'<h2 class="divider"><button type="button" class="ofold" id="taskSubsFold" '
            f'aria-expanded="true" aria-controls="taskSubsRows">{FOLD_SVG}'
            f'{w('<span class="ofold-name">Sub-tasks</span><span class="c">')}{len(live)}</span></button></h2>'
            f'<div class="rows" id="taskSubsRows">'
            f'{"".join(_subtask_row(s, 0, whole, rel, person) for s in live)}</div></section>')


#: The chevron on a rule that folds its section: points right folded, turned down open.
FOLD_SVG = ('<svg class="ofold-ic" viewBox="0 0 24 24" aria-hidden="true" fill="none" '
            'stroke="currentColor" stroke-width="2.2" stroke-linecap="round" '
            'stroke-linejoin="round"><path d="M9 5.5l6.5 6.5L9 18.5"/></svg>')


def _archive_section(subs: list[dict], whole: bool = False, rel: str = "", person=None) -> str:
    """The Archive, at the very bottom of a task's page: its archived subtasks, closed until pressed.

    Petar, 30 October 2026 (fr_0a87db94c515): "at the very bottom of every task, there should be
    'Archive' where we can see the archived pages. otherwise when I archive something I don't
    know how to get to it". Until then they were behind an Archived button on the Subtasks rule,
    which he never found. Each row opens its subtask, whose own menu has Unarchive. Not drawn
    when nothing is archived, and not on a page that is itself archived (`whole`).
    """
    gone = [] if whole else [s for s in subs if s["archived"]]
    if not gone:
        return ""
    return (f'<details class="oset osubs oarchived" id="taskArchive">'
            f'<summary class="divider">Archive<span class="c">{len(gone)}</span></summary>'
            f'<div class="rows">{"".join(_subtask_row(s, 0, True, rel, person) for s in gone)}</div>'
            f'</details>')


def _task_files_section(ident: str, beside: str = "", many: int = 0) -> str:
    """The files uploaded to a task or a subtask from its own page.

    Petar, 15 October 2026 (fr_f79f49b86538): "when I open a task, please put
    an upload button so I can upload files directly there". They are kept the
    way a project's are, in the attachment store under the task's id
    (`task_files_key`), never in the workspace, and are found by search and
    told to its chats (`files_block`). Drawn hidden while there are none, so
    `taskpage.js` has somewhere to put the first one the moment it lands; the
    cross that takes one off is drawn by it too, only when Rouh frames the
    page. ``beside`` is the lines of the files in its folder, ``many`` of them,
    where the two are one list (Content, `_inside`).
    """
    held = task_files(ident)
    rows = "".join(_file_row(one) for one in held)
    return (f'<section class="oset ofiles" id="tkFilesSet"{"" if held or many else " hidden"}>'
            f'<h2 class="divider">Files<span class="c" id="tkFileCount" data-beside="{many}">{len(held) + many}</span></h2>'
            f'<div class="rows" id="tkFileRows">{rows}</div>'
            f'{f"<div class=rows>{beside}</div>" if beside else ""}</section>')


def _goal_row(store: objects.ObjectStore, ident: str, rel: str) -> str:
    """The goal, as one line on its task's page that opens its own page, or ""
    for a task that is not a goal. It says where the goal stands, and first of
    all whether anything in it is waiting on the person."""
    from . import goals

    task = store.get_task(ident) if ident else None
    folder = goals._folder(task) if task is not None else None
    if folder is None or not goals.is_goal(goals._meta(folder)):
        return ""
    try:
        v = goals.view(task)
    except Exception:
        log.exception("goal %s could not be read for its task's page", ident)
        return ""
    lanes = v["streams"]
    bits = [v["progress_words"]]
    if len(lanes) > 1:
        bits.append(f"{len(lanes)} streams side by side")
    if v["deadline"]:
        bits.append(f'due {v["deadline_words"]}')
    waiting = v["waiting_streams"]
    flag = (f'<span class="task-status" data-status="waiting">'
            f'{waiting} waiting on you</span>' if waiting else "")
    href = doc_url(rel, GOAL_DOC)
    return (f'<a class="prow" href="{html.escape(href, quote=True)}" data-kind="goal">'
            f'<span class="omark" aria-hidden="true">🎯</span>'
            f'<span class="ptext"><span class="phead"><span class="oname">The goal and its '
            f'streams</span>{flag}</span>'
            f'<span class="pabout">{html.escape(", ".join(bits))}</span></span>'
            f'<span class="pgo">Open the goal<span aria-hidden="true"> →</span></span></a>')


def _is_goal_folder(root, rel: str) -> bool:
    """Whether the task in this folder is tagged a goal (`goals.is_goal`)."""
    from . import goals

    if not root or not rel:
        return False
    return goals.is_goal(goals._meta(Path(str(root)) / rel))


#: A step's status as a goal's own page says it (`STATUS` in goalpage.js).
_GOAL_STATUS = {"not-started": "To do", "in-progress": "Doing", "waiting": "Waiting",
                "done": "Complete", "hollow": "Marked done, but nothing was made"}


def _goal_step_panel(store: objects.ObjectStore, under: _Under, ident: str) -> str:
    """What a step of a goal is, on the step's own page: the goal it is part
    of, who does it and what that asks of the person, how, the hard part and
    what to do about it, and the buttons to act on it.

    Petar, 27 September 2026 (fr_89eebb50bd23), from the page of step 67-03:
    "I dint understand what together means. Whatever it is, I have no way to
    follow through. Open link takes me to a dead end". The Goals page's Open
    brought him here, and all this page said was "Nothing in this yet": the
    step's words are in its meta (`goals.of_step`), which nothing on
    this page read. Now they are here, and so is the way to act on them.

    The buttons are drawn hidden, and `taskpage.js` shows them when there is
    a Rouh around the page to hand the press to, exactly as it does Start
    chat. "" for a task that is not a step of a goal.
    """
    from . import goals

    if not ident:
        return ""
    try:
        found = goals.of_step(store.get_task(ident))
    except Exception:
        log.exception("the goal above task %s could not be read", ident)
        return ""
    if found is None:
        return ""
    v, s = found
    who = s["who"] if s["who"] in goals.WHO else "other"
    goal_href = doc_url(v["folder"], GOAL_DOC) if v["folder"] else ""
    goal_name = html.escape(f'{w('Task ')}{v["number"]} · {v["title"]}')
    goal_line = (f'<a href="{html.escape(goal_href, quote=True)}">{goal_name}</a>'
                 if goal_href else goal_name)
    status = "hollow" if s.get("hollow") else s["status"]
    words = _GOAL_STATUS.get(status, status)
    if s.get("done_by") == "rouh":
        # Rouh did it and said so: complete, with nothing asked of him (fr_5404edbbea30).
        words = "Complete · Rouh did it"
    elif s.get("rouh_done"):
        # Rouh did its part; a decision or action of his is left (`goals.ROUH_DONE`).
        words = ("Rouh’s part done · waiting on you" if who in ("rouh", "together")
                 else "Waiting on you to mark it complete")
    parts = [f'<p class="ogs-goal">Step {html.escape(s["n"])} of the goal {goal_line}</p>',
             f'<p class="ogs-who"><span class="ogs-chip w-{who}">{html.escape(s["who_words"])}'
             f'</span><span class="ogs-status" data-status="{html.escape(status)}">'
             f'{html.escape(words)}</span></p>',
             f'<p class="ogs-means">{html.escape(s["who_means"])}</p>']
    if s["how"]:
        parts.append(f'<p class="ogs-how">{html.escape(s["how"])}</p>')
    if s.get("prep"):
        parts.append(f'<p class="ogs-left"><strong>Rouh gets ready</strong> '
                     f'{html.escape(s["prep"])}</p>')
    if s["challenge"] or s["solution"]:
        hard = ""
        if s["challenge"]:
            hard += f'<dt class="h-hard">Hard part</dt><dd>{html.escape(s["challenge"])}</dd>'
        if s["solution"]:
            hard += f'<dt class="h-fix">What to do</dt><dd>{html.escape(s["solution"])}</dd>'
        parts.append(f'<dl class="ogs-hard">{hard}</dl>')
    if s.get("rouh_done") and s.get("left"):
        parts.append(f'<p class="ogs-left"><strong>Left for you</strong> '
                     f'{html.escape(s["left"])}</p>')
    elif s.get("outcome") and status != "done":
        parts.append(f'<p class="ogs-left"><strong>Complete when</strong> '
                     f'{html.escape(s["outcome"])}</p>')
    if s.get("options") and status != "done":
        parts.append('<ul class="gp-options" aria-label="The options">' + "".join(
            f"<li>{html.escape(o)}</li>" for o in s["options"]) + "</ul>")
    run = s.get("run") or {}
    if run.get("words"):
        parts.append(f'<p class="ogs-run">{html.escape(run["words"])}</p>')
    acts = []
    if (status != "done" and not s.get("rouh_done") and run.get("mode") != "now"
            and who in ("rouh", "together")):
        acts.append('<button type="button" class="ogs-btn primary" data-goal-act="now">'
                    + ("Do it again" if status == "hollow" else "Do it now" if who == "rouh"
                       else "Start with Rouh") + '</button>')
    acts.append('<button type="button" class="ogs-btn" data-goal-act="undone">Reopen</button>'
                if status in ("done", "hollow") else
                '<button type="button" class="ogs-btn'
                + (' primary' if s.get("rouh_done") else '')
                + '" data-goal-act="done">Mark complete</button>')
    if s.get("rouh_done"):
        acts.append('<button type="button" class="ogs-btn" data-goal-act="undone">Reopen</button>')
    # The goal's own chat, its only one: a step is worked by a background run,
    # never in a chat of its own (`goals.brief_for_step`).
    chat = v.get("chat") or ""
    if chat and under.row("chat", chat) is not None:
        where = html.escape(addressing.url_for("chat", chat), quote=True)
        acts.append(f'<a class="ogs-btn" href="{where}">Open the goal&rsquo;s chat</a>')
    parts.append(f'<div class="ogs-acts" id="ogsActs" hidden>{"".join(acts)}</div>')
    return (f'<section class="oset ogoal"><h2 class="divider">Step of a goal</h2>'
            f'<div class="ogs w-{who}">{"".join(parts)}</div></section>')


def _waiting_panel(rel: str, number: str, asking, state: str = "waiting", *,
                   into=None) -> str:
    """What a task is waiting on the person for: its page's decision.

    Under the task's chats and its page since 24 September 2026, and folded to
    a compact card until it is pressed, when it opens in place into all of
    what follows (`_decision_top`).

    Petar, 24 September 2026 (fr_2050f48023a7), about this box on task 61:
    "it is very unstructured. ... easy options for answers predefined for me
    and option to give my own. but right there. and it has to be clear what
    happens afterwards. would the chat continue? the task will continue? ...
    I feel like the task is done but I have an optional question."

    So it says four things, in this order: what has stopped, what is asked,
    the answers he can give right here, and what answering does.

    - **What has stopped.** A task marked `waiting` is paused until he
      answers. A task marked `done` whose meta still asks something
      is finished, and the question is optional; any other done task draws
      nothing, and this returns "".
    - **What is asked.** The question as its meta puts it
      (`waiting.question_of`), else the passage from the task's own notes, as
      the notes draw it, else the plain fact that the notes do not say.
    - **The answers.** Each option its meta offers is a button that sends
      it with one press, or, where several may be picked, marks it for one
      Send; and under them a field for his own words. All of it is drawn
      hidden and shown by `taskpage.js`, because at the page's own address
      there is no Rouh to send anything to.
    - **What answering does.** It goes to Rouh at once, in the chat the task
      already has, named, which opens beside the page, and Rouh hands it to a
      job (`brain.WAITING`). `into` is that chat
      (`conversations.answering_chat`), or None when the task has none yet
      and the answer starts it. `then` in its meta says what that job
      will do, when whoever asked knew.

    Answered already (`answering.answer_to`), the box says so instead: what
    he answered and when, and which chat and which job have it now, until
    that job has changed the task and the question is gone.

    And either box can be **dismissed**: "i also need the option to dismiss
    it". Nothing is sent and the task is left as it is; the box folds to one
    line that says so, with the way back to it (`_dismissed_line`), and a
    question dismissed without an answer stops counting as waiting on him.
    Both are drawn every time, one of them hidden, so the press is answered
    on the page at once. `asking` is what `_asking` found.
    """
    question, notes, line, answered = asking
    done = state != "waiting"
    if done and question is None:
        return ""
    href = html.escape(doc_url(rel, waiting.NOTES), quote=True)
    # Where an answer goes, for the box to say before and after it is sent.
    named = _chat_named(into)
    keep = (f' data-number="{html.escape(number, quote=True)}"'
            f' data-asked="{html.escape(line, quote=True)}"'
            f' data-state="{"done" if done else "waiting"}"'
            f' data-into="{"task" if into is not None else "new"}"'
            f' data-chat="{html.escape(named, quote=True)}"')
    has_answer = answered is not None and bool(answered.answer)
    dismissed = answered is not None and answered.dismissed
    form = _answer_form(question, notes, line, again=has_answer)
    if has_answer:
        box = _answered_panel(answered, line, form, href, keep, done, hidden=dismissed)
    else:
        box = _asking_panel(question, notes, line, form, href, keep, done,
                            _answer_goes(named, into is not None), hidden=dismissed)
    return _dismissed_line(answered, done, shown=dismissed) + box


def _folder_listing(root, rel: str, name: str, path: Path, person=None) -> str:
    """What one folder of an object holds, one line each: folders, then files.

    Every line opens what it names the way a line of Documents does: a folder
    or a file here, to read, and a page as the page it is.
    """
    from . import attachments

    try:
        with os.scandir(path) as found:
            entries = [e for e in found if _listed(e)]
    except OSError:
        entries = []

    def is_dir(entry) -> bool:
        try:
            return entry.is_dir(follow_symlinks=False)
        except OSError:
            return False

    entries.sort(key=lambda e: (not is_dir(e), e.name.lower()))
    rows = []
    for entry in entries[:FOLDER_MOST]:
        child, low = f"{name}/{entry.name}", entry.name.lower()
        if is_dir(entry):
            row, kind = _object_row("folder", doc_url(rel, child), entry.name,
                                    _holds(path / entry.name), _kind_pill("Folder")), "folder"
        elif low.endswith((".html", ".htm")):
            row, kind = _object_row("page", pages.url_for(f"{rel}/{child}"),
                                    pages.title_of(path / entry.name) or entry.name,
                                    entry.name, _kind_pill("Page")), "page"
        elif low.endswith(".md"):
            row, kind = _object_row("md", doc_url(rel, child),
                                    _md_title(path / entry.name, entry.name)
                                    or entry.name, "", _kind_pill(".md")), "md"
        else:
            try:
                size = attachments.human_size(entry.stat().st_size)
            except OSError:
                size = ""
            row, kind = _object_row("file", doc_url(rel, child), entry.name,
                                    size, _kind_pill(_file_word(entry.name))), "file"
        if kind == "folder" and (path / entry.name / ".object.json").exists():
            # A task or a step filed here: its own page's dots move and delete it.
            rows.append(row)
            continue
        rows.append(_folder_item(row, rel, child, entry.name, kind, person))
    if not rows:
        return _folder_empty(person)
    more = (f'<p class="omore">and {len(entries) - FOLDER_MOST} more</p>'
            if len(entries) > FOLDER_MOST else "")
    return f'<div class="rows">{"".join(rows)}</div>{more}'


def _plain_file(path: Path) -> str:
    """A file that is neither notes nor a page, as the text it is.

    Escaped and in a block of its own, so code reads as code and nothing in it
    is ever markup. A file that is not text - a spreadsheet, a picture, a PDF -
    is said to be one rather than drawn as noise.
    """
    from . import attachments

    try:
        size = path.stat().st_size
        with open(path, "rb") as fh:
            data = fh.read(FILE_LONGEST)
    except OSError:
        return "<p class=dnote>This file could not be read.</p>"
    if not data:
        return "<p class=dnote>This file is empty.</p>"
    if b"\x00" in data[:8192]:
        return (f"<p class=dnote>This is not a text file ("
                f"{html.escape(attachments.human_size(size))}), so it is not drawn here."
                "</p>")
    cut = (f"<p class=dnote>The first {html.escape(attachments.human_size(FILE_LONGEST))} "
           f"of {html.escape(attachments.human_size(size))}.</p>"
           if size > FILE_LONGEST else "")
    text = data.decode("utf-8", "replace")
    return f'<pre class="otext"><code>{html.escape(text)}</code></pre>{cut}'


# What this module reads from `objectindex`, imported last: every function above
# reads these only when it is called, so this module and `objectindex` load in
# either order, and `objectindex` imports this one at its own bottom.
from .objectindex import (  # noqa: E402
    FILE_LONGEST, FOLDER_MOST, GOAL_DOC, _Under, _file_row, _holds, _kind_pill, _listed,
    _md_title, _object_row, _subtask_row, doc_url, log, task_files)
from .wording import w
