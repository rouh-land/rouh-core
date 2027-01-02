"""The box for what a task is waiting on the person for, piece by piece.

What it asks and which chat an answer goes into, the compact card it folds to,
the answers to pick and the field for his own, the box while it asks and once it
is answered, and the line a dismissed one leaves. `_waiting_panel` in
`objectindex_panels.py` puts them together. Every function here gives back
markup, or what the box is drawn from, and writes nothing.
"""
from __future__ import annotations

import html
import time

from . import addressing, answering, clock, docview
from .objectindex_rows import RUN_WORDS
from .wording import w


#: The Send arrow, the same glyph as Rouh's own Send beside its box.
_SEND_ARROW = ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" '
               'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
               '<path d="M12 20V6M6 11l6-6 6 6"/></svg>')

#: A job's state, read as what it means for an answer it was given.
_RUN_GOING = ("running", "starting")
_RUN_ASKING = ("waiting", "conflict")

#: How long an answer may sit in its chat with no job started from it before
#: the box stops saying one is on its way. Rouh hands it over in the turn the
#: answer starts, which is seconds.
_HANDING_OVER = 180.0


def _asking(root, rel: str, names, task_id: str):
    """What a task asks, and the answer to it if there is one: the question's
    shape, the notes' passage, the line an answer is kept against
    (`answering.asked_of`), and the answer (`answering.answer_to`) or None.
    `names` is what the signed-in person is called, because that is what the
    notes call them: "**Waiting on Mira:**" (`waiting.ask_in`)."""
    question, notes, line = answering.asked_of(root, rel, names)
    return question, notes, line, answering.answer_to(task_id, line) if task_id else None


def _answered_in(task_id: str):
    """The chat an answer from this task's box goes into, or None when the
    task holds no chat yet and the answer starts its first
    (`conversations.answering_chat`)."""
    from . import conversations

    return conversations.answering_chat(task_id) if task_id else None


def _chat_named(chat) -> str:
    """What the chat an answer goes into is called, for the box to say, or
    "" when there is no chat yet. An untitled one is the task's chat all the
    same, and says so rather than "New chat"."""
    if chat is None:
        return ""
    from . import conversations

    title = (chat.title or "").strip()
    return "" if conversations.is_untitled(title) else title


def _answer_goes(named: str, has_chat: bool) -> str:
    """Where an answer goes, as the box says it: the task's own chat, by
    name, or a new one when it has none."""
    if named:
        return (f'{w('in the task\'s chat, &ldquo;')}{html.escape(named)}&rdquo;, which opens beside '
                f'this page as you send it')
    if has_chat:
        return w("in the task's chat, which opens beside this page as you send it")
    return w("in a new chat about this task that opens as you send it")


#: The cross on Dismiss.
_CROSS = ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" '
          'stroke-width="2" stroke-linecap="round"><path d="M7 7l10 10M17 7L7 17"/></svg>')

#: The chevron on a decision's compact card, which turns over once it is open.
_CHEVRON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>')


def _decision_top(head: str, pill: str, asked: str, answer: str = "") -> str:
    """A decision as the compact card it is until it is pressed.

    Petar, 24 September 2026: "decisions can be clicked to be expanded to a
    card, as we will not have additional pages. otherwise they are listed as
    compact cards." So the box is a `<details>` and this is its summary: what
    kind of decision it is, its pill, what it asks and, once answered, the
    answer, with a chevron that says it opens. A press opens the whole box in
    place, under this same line, and a second press on it folds it again. It
    works with no script, so the page at its own address opens it too.
    """
    said = []
    if asked:
        said.append(f'<span class="owait-sum">{html.escape(asked)}</span>')
    if answer:
        words = answer if len(answer) <= 160 else answer[:160].rsplit(" ", 1)[0] + "…"
        said.append(f'<span class="owait-sum-said">You answered: '
                    f'&ldquo;{html.escape(words)}&rdquo;</span>')
    sums = f'<span class="owait-sums">{"".join(said)}</span>' if said else ""
    return (f'<summary class="owait-top"><span class="owait-h" id="owaitHead">{head}</span>'
            f'<span class="owait-pill">{pill}</span>'
            f'<span class="owait-chev" aria-hidden="true">{_CHEVRON}</span>{sums}</summary>')


def _dismiss(answered: bool) -> str:
    """Dismiss, at the right of the open box's foot, drawn hidden for
    `taskpage.js` to show. What it does is on it, for the pointer and for a
    screen reader: nothing is sent, and nothing about the task changes. It is
    not on the compact card: that line opens and folds the box, and one line
    that did two things would be a press that could do the wrong one."""
    what = ("Close this box. Your answer stands, and its job goes on." if answered else
            f"{w("Close this question without answering it. Nothing is sent, and the task ")}"
            "stays as it is.")
    return (f'<button type="button" class="owait-x" id="owaitX" hidden title="{what}" '
            f'aria-label="Dismiss this {"box" if answered else "question"}. {what}">'
            f'Dismiss{_CROSS}</button>')


def _said_when(at: float) -> str:
    """"today at 17:52", or "23 Sep at 17:52", on the person's clock."""
    said = clock.moment(at) if at else None
    if said is None:
        return ""
    if said.date() == clock.now().date():
        return f"today at {said:%H:%M}"
    return f"{said.day} {said:%b} at {said:%H:%M}"


def _dismissed_line(answered, done: bool, *, shown: bool) -> str:
    """The one line a dismissed box folds to, and the way back to the box.

    Drawn on every page with the box, hidden until the box is dismissed, so
    the press on Dismiss is answered at once; shown in its place when the
    newest word on the question is a dismissal. It says that nothing was
    sent, what the task does now, and, when it had been answered, what the
    answer was and which job has it."""
    if answered is not None and answered.answer:
        words = answered.answer if len(answered.answer) <= 140 else (
            answered.answer[:140].rsplit(" ", 1)[0] + "…")
        said = (f'<strong>Answered</strong> {_said_when(answered.at)}: '
                f'&ldquo;{html.escape(words)}&rdquo;. {_job_said(answered)[2]}')
        back = "Show it"
    else:
        when = (_said_when(answered.dismissed_at) if shown and answered is not None
                else "just now")
        stays = (w("the task stays done") if done else
                 w("the task stays paused, and is not counted as waiting on you"))
        said = f"<strong>Question dismissed</strong> {when}. Nothing was sent, and {stays}."
        back = "Show the question"
    return (f'<section class="owait-gone" id="owaitGone" aria-label="Dismissed"'
            f'{"" if shown else " hidden"}><p>{said}</p>'
            f'<button type="button" class="owait-back" id="owaitBack" hidden>{back}</button>'
            f'</section>')


def _asking_panel(question, notes, line: str, form: str, href: str, keep: str,
                  done: bool, goes: str, *, hidden: bool) -> str:
    """The box while it asks: what has stopped, the question, the answers and
    what answering does (`_waiting_panel`). `line` is the question in one line,
    for the compact card it folds to, and `goes` is where the answer goes,
    already made safe (`_answer_goes`)."""
    if question is not None and question.ask:
        asked = f'<p class="owait-q">{html.escape(question.ask)}</p>'
    elif notes is not None:
        asked = f'<div class="odoc owait-said">{docview.markdown_html(notes.markdown)}</div>'
    else:
        asked = (f"{w('<p class="owait-none">This task is marked Waiting, and its AGENTS.md does ')}"
                 'not say what it is waiting for.</p>')
    if done:
        head, pill = "An optional question", "Done"
        now = (f"{w("<strong>This task is done.</strong> Nothing is waiting on this question: ")}"
               "leave it and nothing changes. Answer it only if you want more.")
        then = (question.then if question and question.then else
                w("Rouh hands it to a job, which opens the task again and does what you asked."))
        lead = "If you answer"
    else:
        head, pill = "Waiting on you", "Paused"
        now = (f"{w("<strong>This task is paused until you answer.</strong> What it has done ")}"
               "so far is kept, and nothing more happens on it until you do.")
        then = (question.then if question and question.then else
                f"{w("Rouh hands it to a job, which writes your answer into the task's notes ")}"
                f"{w("and carries the task on from here.")}")
        lead = "When you answer"
    read = "Read it in AGENTS.md" if notes else w("Read the task's AGENTS.md")
    return (f'<details class="owait{" is-done" if done else ""}" id="owait"'
            f' aria-labelledby="owaitHead"{keep}{" hidden" if hidden else ""}>'
            + _decision_top(head, pill, line or "Its AGENTS.md does not say what it is "
                                                 "waiting for.")
            + f'<p class="owait-now">{now}</p>'
            f'<div class="owait-ask">{asked}</div>'
            f'{form}'
            f'<p class="owait-then"><strong>{lead},</strong> it goes straight to Rouh, '
            f'{goes}. {html.escape(then)} This box then shows the job that has it.</p>'
            f'<p class="owait-foot"><a class="owait-notes" href="{href}">{read}</a>'
            f'{_dismiss(False)}</p>'
            f'</details>')


def _answer_form(question, notes, line: str, *, again: bool) -> str:
    """The answers to pick and the field for his own, drawn hidden.

    One press sends an option. Where `several` may be picked, a press marks
    it and one Send under them sends every one marked, with anything written
    in the field after them. A task whose notes do not say what it waits on
    has one option of its own, which asks Rouh to find out."""
    options = list(question.options) if question else []
    several = bool(question and question.several)
    rows = []
    for at, option in enumerate(options, 1):
        detail = (f'<span class="owait-od">{html.escape(option.detail)}</span>'
                  if option.detail else "")
        pressed = ' aria-pressed="false"' if several else ""
        rows.append(
            f'<button type="button" class="owait-opt" data-answer="'
            f'{html.escape(option.label, quote=True)}"{pressed}>'
            f'<span class="owait-k" aria-hidden="true">{at}</span>'
            f'<span class="owait-ow"><span class="owait-ol">{html.escape(option.label)}</span>'
            f'{detail}</span><span class="owait-mark" aria-hidden="true">'
            f'{"" if several else _SEND_ARROW}</span></button>')
    if not options and notes is None and not line:
        rows.append(
            '<button type="button" class="owait-opt" data-find="1">'
            '<span class="owait-k" aria-hidden="true">?</span>'
            '<span class="owait-ow"><span class="owait-ol">Ask what it needs</span>'
            f"{w('<span class="owait-od">Rouh reads the task and tells you what it is ')}"
            'waiting on you for.</span></span>'
            f'<span class="owait-mark" aria-hidden="true">{_SEND_ARROW}</span></button>')
    picked = ('<p class="owait-picked"><button type="button" class="owait-sendpicked"'
              ' id="owaitPicked" disabled>Pick one or more</button></p>' if several else "")
    choose = (f'<div class="owait-opts" role="group" aria-label="Answers to pick from">'
              f'{"".join(rows)}</div>{picked}' if rows else "")
    own = "Or answer in your own words" if rows else "Your answer"
    return (f'<div class="owait-form" id="owaitForm" hidden'
            f'{" data-several" if several else ""}{" data-again" if again else ""}>'
            f'{choose}'
            f'<div class="owait-own" id="owaitOwn">'
            f'<label class="owait-ownh" for="owaitText">{own}</label>'
            f'<div class="owait-field"><textarea id="owaitText" rows="1" maxlength="'
            f'{answering.ANSWER_MOST}" autocomplete="off" placeholder="Type your answer">'
            f'</textarea><button type="button" class="owait-send" id="owaitSend" '
            f'aria-label="Send your answer" title="Send">{_SEND_ARROW}</button></div></div>'
            f'</div>')


def _job_said(answered) -> tuple[str, str, str]:
    """Who has an answer now, three ways: the pill on the answered box, its
    sentence, and the short one the folded line ends with."""
    run = answered.run
    chat = (html.escape(addressing.url_for("chat", answered.chat_id), quote=True)
            if answered.chat_id else "")
    in_chat = (f'<a href="{chat}{w('">a chat about this task</a>')}' if chat
               else w("a chat about this task"))
    if run is not None:
        job = (f'<a href="{html.escape(addressing.url_for("run", run.id), quote=True)}">'
               f'{html.escape(run.title or "the job")}</a>')
        word = str(run.state or "")
        if word in _RUN_GOING:
            return ("Going on",
                    (f"{w("<strong>The task is going on.</strong> A job has your answer: ")}{job}, "
                     "running now. This box goes when that job has saved its work."),
                    f"A job has it: {job}, running now.")
        if word in _RUN_ASKING:
            return ("Needs you",
                    (f"<strong>The job that has your answer is asking you something.</strong> "
                     f"Open {job} to see what."),
                    f"The job that has it is asking you something: {job}.")
        if word == "done":
            return ("Job finished",
                    (f"<strong>The job that had your answer has finished:</strong> {job}. "
                     "This box goes once what it saved reaches this page. If it stays, open "
                     "the chat to see what the job said."),
                    f"The job that had it has finished: {job}.")
        return ("Job stopped",
                (f"<strong>The job that had your answer stopped before it finished"
                 f"</strong> ({html.escape(RUN_WORDS.get(word, word).lower() or 'ended')}): "
                 f"{job}. Open the chat to see why, or answer again."),
                f"The job that had it stopped before it finished: {job}.")
    if time.time() - answered.at < _HANDING_OVER:
        return ("Sent",
                (f"<strong>Rouh has your answer.</strong> It is in {in_chat}, where Rouh "
                 f"{w("hands it to a job to carry the task on. This box shows that job once it ")}"
                 "has started."),
                f"It is in {in_chat}, and Rouh is handing it to a job.")
    return ("Sent",
            (f"<strong>Rouh has your answer,</strong> in {in_chat}, and no job has been "
             "started from it yet. Open the chat to see what Rouh said, or answer again."),
            f"It is in {in_chat}, and no job has been started from it yet.")


def _answered_panel(answered, line: str, form: str, href: str, keep: str,
                    done: bool, *, hidden: bool = False) -> str:
    """The box once it has been answered: what, when, and who has it now."""
    pill, now, _short = _job_said(answered)
    chat = (html.escape(addressing.url_for("chat", answered.chat_id), quote=True)
            if answered.chat_id else "")
    when = _said_when(answered.at)
    asked = (f'<p class="owait-was"><span class="owait-wk">It asked</span>'
             f'{html.escape(line)}</p>' if line else "")
    links = [('<button type="button" class="owait-again" id="owaitAgain" hidden>'
              'Answer again</button>')]
    if chat:
        links.append(f'<a class="owait-notes" href="{chat}">Open the chat</a>')
    links.append(f'<a class="owait-notes" href="{href}{w('">Read the task\'s AGENTS.md</a>')}')
    links.append(_dismiss(True))
    return (f'<details class="owait is-answered{" is-done" if done else ""}" id="owait"'
            f' aria-labelledby="owaitHead"{keep}{" hidden" if hidden else ""}>'
            + _decision_top("Answered", pill, line, answered.answer)
            + f'<p class="owait-now">{now}</p>'
            f'{asked}'
            f'<blockquote class="owait-mine"><span class="owait-wk">You answered'
            f'{", " + when if when else ""}</span>{html.escape(answered.answer)}</blockquote>'
            f'{form}'
            f'<p class="owait-foot">{"".join(links)}</p></details>')
