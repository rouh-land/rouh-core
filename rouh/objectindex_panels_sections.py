"""The sections and pills of a task's own page that need nothing from `objectindex`.

The Slack channels linked to it, the decision it waits on, what its subtasks
sent up to it, its Sources, the chips of its silos, and the pills beside its
name: archived, and whose task it is. Every function here gives back markup, or
what a section is drawn from, and each is reached as `objectindex.<name>`,
through `objectindex_panels.py`.
"""
from __future__ import annotations

import html
import json
from datetime import datetime
from urllib.parse import quote

from . import addressing, clock, task_origin
from .objectindex_panels_menus import _item_line
from .objectindex_rows import MOST_LISTED, _object_row, _section
from .objectindex_shared import log, stamp
from .wording import w


#: Slack's mark, as its gene draws it (`rouh/genes/manifests/slack.json`).
SLACK_MARK = ('<svg class="oslack-mark" viewBox="0 0 24 24" aria-hidden="true" fill="none" '
              'stroke="currentColor" stroke-width="1.9" stroke-linecap="round">'
              '<path d="M9.5 3.5 7.5 20.5"/><path d="M16.5 3.5l-2 17"/><path d="M4 9h16.5"/>'
              '<path d="M3.5 15H20"/></svg>')


def _slack_section(person, ident: str) -> str:
    """The Slack channels linked to this task (`rouh/slack_tasks.py`): one small line each,
    naming the channel, with Unlink, and under it the decisions written from it into the task's
    notes, closed until pressed, each with a cross that takes it out of the notes. Only for the
    person who linked them; "" when nothing is linked. Unlink and the crosses are drawn hidden,
    and `taskpage.js` shows them where Rouh is around the page to hand a press to."""
    if person is None or not ident:
        return ""
    from . import slack_tasks

    try:
        linked = slack_tasks.for_page(person, ident)
    except Exception:
        log.exception("the Slack channels linked to %s could not be read", ident)
        return ""
    if not linked:
        return ""
    return (f'<section class="oslack" id="tkSlack" aria-label="Linked Slack channels">'
            f'{"".join(slack_line(one) for one in linked)}</section>')


def slack_line(one: dict) -> str:
    """One linked channel on a task's page (`_slack_section`); `taskpage.js` draws the same
    from what Rouh answers after a press."""
    name = html.escape(one["name"])
    channel = (f'<a href="{html.escape(one["url"], quote=True)}" target="_blank" rel="noopener">{name}</a>'
               if one.get("url") else name)
    rows = []
    for d in one.get("decisions") or []:
        said = (f'<a href="{html.escape(d["link"], quote=True)}" target="_blank" rel="noopener">'
                f'In Slack</a>' if d.get("link") else "")
        rows.append(f'<li class="osd" data-decision="{int(d["id"])}"><span class="osd-w">'
                    f'<span class="osd-day">{html.escape(d["day"])}</span>, {html.escape(d["who"])}: '
                    f'{html.escape(d["decision"])} {said}</span>'
                    f'<button type="button" class="fdrop osd-x" hidden aria-label="Take it out of the notes" '
                    f'title="Take it out of the notes">&times;</button></li>')
    many = len(rows)
    made = (f'<details class="osmade"><summary>{many} decision{"" if many == 1 else "s"} written '
            f'into the notes</summary><ul>{"".join(rows)}</ul></details>' if rows else "")
    return (f'<div class="oslink" data-link="{int(one["id"])}"><p class="oslink-line">{SLACK_MARK}'
            f'<span class="oslink-w">Decisions in {channel} go into the notes</span>'
            f'<button type="button" class="obtn oslink-x" hidden>Unlink</button></p>{made}</div>')


def _decision_of(person, source: str, source_id: str) -> dict | None:
    """This task's or goal step's newest decision (`rouh/decisions.py`), read level with what
    it asks first, or None: for anybody but the workspace's owner, and for a page with nobody
    signed in. A goal step has one only while it is, or was, a decision of the person's."""
    if person is None or not source_id:
        return None
    from . import decision_sources, decisions

    try:
        if not decision_sources._owner(person):
            return None
        decisions.sync(person, kinds={source})
        got = decisions.for_source(person, source, source_id)
    except Exception:
        log.exception("the decision of %s %s could not be read", source, source_id)
        return None
    if got is None:
        return None
    got.pop("events", None)
    return got


def _decision_mount(decided: dict) -> str:
    """Where `decision.js` draws the decision, with the decision on it."""
    blob = json.dumps(decided, ensure_ascii=False, default=str)
    return (f'<div id="dqMount" class="dq-mount" '
            f'data-decision="{html.escape(blob, quote=True)}"></div>')


def _sent_up(task_id: str) -> list[dict]:
    """What this task's subtasks sent up to it, newest first, or nothing."""
    if not task_id:
        return []
    from . import subtasknotes

    try:
        return subtasknotes.notes_for(task_id, limit=MOST_LISTED + 50)
    except Exception:
        log.exception("what the subtasks of %s sent up could not be read", task_id)
        return []


def _sent_up_row(one: dict, now: datetime) -> str:
    """One note a subtask sent up: which subtask, when, and what it said,
    as a line that opens the chat it was sent from."""
    from . import subtasknotes

    where = addressing.url_for("chat", one["chat"]) if one.get("chat") else ""
    step = subtasknotes.step_of_folder(one.get("folder"))
    name = one.get("from") or w("A subtask that is no longer there")
    if step and name.startswith(step + " · "):
        name = name[len(step) + 3:]
    when = f'{stamp(one["at"], now)} {clock.clock(one["at"])}'.strip()
    return (f'<a class="orow onote" href="{html.escape(where, quote=True)}" data-kind="note">'
            f'<span class="omark" aria-hidden="true">\u2191</span>'
            f'<span class="snum">{html.escape(step)}</span>'
            f'<span class="oname">{html.escape(name)}</span>'
            f'<span class="ochip"></span>'
            f'<span class="ometa-cell">{html.escape(when)}</span>'
            f'<span class="otext">{html.escape(one["text"])}</span></a>')


#: The pill beside the name of a task or a subtask that is archived.
ARCHIVED_PILL = '<span class="task-status" data-status="archived">Archived</span>'


def _sources_section(person, root, rel: str) -> str:
    """The Sources section: every page with footnotes in this task or step, or in one of its
    subtasks (`rouh/source_check.py`). A checked page says how many of its sources to look at,
    newest first; a page never checked has **Check sources** at the end of its line, and nothing
    is read until it is pressed. Its line opens Sources for that page's own folder
    (`/sources/<folder>`), which lists it and opens it there.

    Petar, 13 October 2026 (fr_fce8f51c00d6): "Sources should not be in the main navigation, only
    in the sources of each task". So this is the way in, and the only one. And on 17 October 2026
    (fr_563bcb1bdb26): "make the check sources off by default and on demand with click of a
    button. I will be using it only for specific cases that require it". So the button: handed up
    to Rouh, which starts the check and opens its Sources, where it is seen being read
    (`taskPageAct` in app.js). Drawn hidden, and shown by `taskpage.js` when Rouh is around the
    page to hand the press to. Nothing when the switch is off, when nobody is signed in, or when
    no page here cites enough sources to check.
    """
    if person is None or not rel:
        return ""
    try:
        from . import source_check

        got = source_check.listing(person, root, rel)
    except Exception:  # noqa: BLE001 - the page is drawn without it
        log.exception("the checked sources under %s could not be read", rel)
        return ""
    pages = got.get("pages") or []
    if got.get("off") or not pages:
        return ""
    now = datetime.now()
    rows = []
    for one in pages[:MOST_LISTED]:
        c = one.get("counts") or {}
        state = one.get("state")
        if state == "unchecked":
            chip = None
        elif state == source_check.ASKED:
            chip = ("open", f"Checking, {one['sources'] - (c.get('pending') or 0)} of {one['sources']}")
        elif c.get("look"):
            chip = ("waiting", f"{c['look']} to look at")
        elif state == "stopped":
            chip = ("open", f"{one['sources'] - (c.get('pending') or 0)} of {one['sources']} checked")
        else:
            chip = ("done", f"All {one['sources']} checked")
        pill = (f'<span class="task-status" data-status="{chip[0]}">{html.escape(chip[1])}</span>'
                if chip else "")
        folder = one["doc"].rsplit("/", 1)[0]
        step = (one.get("step") or "").split(" · ", 1)[0]
        title = one.get("title") or folder.rsplit("/", 1)[-1]
        line = _object_row("sources", addressing.SOURCES + "/" + quote(folder, safe="/"),
                           title, stamp(one.get("checked_at") or 0, now) if chip else "",
                           pill, number=step)
        # The page's own three dots, as its line has on its own level: Petar, 15 October 2026
        # (fr_e8be3507d4d6), "the page ... don't have dots, and they should".
        inside = one["doc"][len(rel) + 1:] if one["doc"].startswith(rel + "/") else ""
        line = (_item_line(line, rel, inside, person, title) if inside else line)
        again = state == "stopped" or one.get("changed")
        if inside and (state == "unchecked" or (again and state != source_check.ASKED)):
            words = "Check sources" if state == "unchecked" else "Check again"
            check = (f'<button type="button" class="ocheck" data-check="{html.escape(inside, quote=True)}" '
                     f'aria-label="{words} of {html.escape(title, quote=True)}" hidden>{words}</button>')
            if line.startswith('<div class="oline oitem"'):
                # Inside its line beside its dots.
                line = ('<div class="oline oitem ochecks"' + line[len('<div class="oline oitem"'):-len("</div>")]
                        + check + "</div>")
            else:
                line = f'<div class="oline ochecks">{line}{check}</div>'
        rows.append(line)
    look = sum((one.get("counts") or {}).get("look") or 0 for one in pages)
    checked = sum(1 for one in pages if one.get("state") != "unchecked")
    note = (f"{look} source{'' if look == 1 else 's'} here may not say what the page says."
            if look else "Every source checked here says what its page says." if checked else "")
    return _section("Sources", len(pages), "".join(rows), note=note, cls="osources")


def _silo_chips(person, ident) -> str:
    """A task's silos (`rouh/silos.py`) as small chips beside its name: what Petar set on it in Synapse,
    else its project's or column's rule. Nothing when none says, or for nobody signed in."""
    if person is None or not ident:
        return ""
    try:
        from . import silos

        got, _why = silos.of_owner(str(person.user_id), str(person.org_id), "task", ident)
        chips = silos.chips(str(person.user_id), str(person.org_id), got)
    except Exception:  # noqa: BLE001 - the page is drawn without them
        log.exception("the silos of task %s could not be read", ident)
        return ""
    if not chips:
        return ""
    names = ", ".join(c["name"] for c in chips)
    return (f'<span class="silo-chips task-silos" title="Its silos: {html.escape(names, quote=True)}" '
            f'aria-label="Silos: {html.escape(names, quote=True)}">'
            + "".join(f'<span class="silo-chip" style="--silo:{html.escape(c["colour"], quote=True)}">'
                      f'<span class="silo-dot"></span><span class="silo-name">{html.escape(c["name"])}</span></span>'
                      for c in chips) + "</span>")


def _for_pill(made_for) -> str:
    """"For Sam Rivera" beside the name of a task made for somebody else, with the
    channel in its title, or "By Thoughts" beside one a process of Rouh's made
    (`rouh/task_origin.py`), or "" for one of his own."""
    said = html.escape(task_origin.words(made_for), quote=True)
    if task_origin.others(made_for):
        return (f'<span class="forchip" title="{said}">'
                f'<span>For {html.escape(str(made_for["for"]))}</span></span>')
    if task_origin.by_process(made_for):
        name = task_origin.process_words(task_origin.process_of(made_for))
        return (f'<span class="forchip bychip" title="{said}">'
                f'<span>By {html.escape(name)}</span></span>')
    return ""
