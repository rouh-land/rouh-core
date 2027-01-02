"""**task**: a task waiting on the person, or a finished one that still asks something."""
from __future__ import annotations

import re
import time
from pathlib import Path

from .. import decisions, owner
from ..decisions import Applied, Ask, Settled
from .base import Source, _delegate_said, _owner, _project_of, _yes_from, hooks, log
from ..wording import w


class TaskSource(Source):
    kind = "task"
    label = "Task"
    tag = "Task"
    own_page = True
    can_dismiss = True
    text_acts = True

    def _rows(self):
        from .. import owning

        st = owning.store()
        root = owning._workspace()
        if st is None or not root:
            return None, None, ()
        return st, root, [t for t in st.list_tasks(limit=None)
                          if t.state in ("waiting", "done") and t.folder
                          and not str(t.folder).startswith("_")]

    def collect(self, who) -> list[Ask] | None:
        from .. import addressing, answering, goals, waiting
        from ..models import User

        if not _owner(who):
            return None
        st, root, rows = self._rows()
        if st is None:
            return None
        names = waiting.names_of(User.objects.filter(pk=int(who.user_id)).first())
        out = []
        asked = {}
        found = []
        metas = goals.metas_at(t.folder for t in rows)
        for t in rows:
            folder = str(t.folder)
            meta = metas.get(folder.strip("/"))
            if meta is None:
                meta = goals._meta(Path(root) / folder)
            if isinstance(meta.get("goal_step"), dict):
                continue              # a goal step's part is the goal source's
            if t.state == "done" and not isinstance(meta.get("question"), dict):
                continue              # finished, and asking nothing: the common case, read once
            question, notes, line = answering.asked_of(root, folder, names)
            if t.state == "done" and question is None:
                continue
            asked[t.id] = line
            found.append((t, folder, question, notes, line, meta))
        said = answering.answers_to(asked)
        for t, folder, question, notes, line, meta in found:
            if t.id in said:
                continue              # answered or dismissed on its page; the job has it
            shape = (meta.get("question") if isinstance(meta.get("question"), dict) else {})
            opts = [{"id": f"o{i + 1}", "label": o.label, "detail": o.detail}
                    for i, o in enumerate(question.options)] if question else []
            ask = (question.ask if question and question.ask else
                   notes.line if notes else
                   "It is marked as waiting on you, and its notes do not say what for.")
            if not question and not notes:
                opts = [{"id": "find", "label": "Find out what it needs",
                         "detail": "A job reads its notes and asks you properly."}]
            rec = str(shape.get("recommended") or "").strip().lower()
            rec_id = next((o["id"] for o in opts if o["label"].lower() == rec), "")
            risk = str(shape.get("risk") or "reversible")
            number = f"{w("Task ")}{t.number}" if t.number else w("A task")
            prepared = [{"label": "Its notes", "href": _doc(folder, waiting.NOTES)}]
            if notes and notes.markdown:
                prepared.append({"label": "What its notes say", "text": notes.markdown[:1500]})
            then_said = question.then if question and question.then else ""
            stopped = t.state == "waiting"
            out.append(Ask(
                source_id=t.id, key=decisions.key_of(t.id, line),
                # What it is: the task, and what it asks, in its own words.
                title=(f"{number}, {t.title}" if t.title and t.number else t.title or number)
                + (f": {question.ask}" if question and question.ask else ""),
                question=ask,
                why=str(shape.get("why") or "")[:1200],
                then=(question.then if question and question.then else
                      f"{w("Your answer goes into the task's chat, and Rouh hands it to a job that ")}"
                      f"{w("writes it into the task and carries it on.")}"),
                link=addressing.url_for("task", t.id, folder),
                context=f"{number} · {t.title}" if t.title else number,
                project=_project_of(folder), batch=f"task:{t.id}",
                options=opts, recommended=rec_id,
                recommended_why=str(shape.get("recommended_why") or shape.get("because") or ""),
                allow_other=True,
                answer_type="multi" if question and question.several else "choice",
                urgency=("whenever" if t.state == "done" else
                         str(shape.get("urgency") or "soon")),
                risk=risk, risk_note=str(shape.get("risk_note") or ""),
                prepared=prepared + _prepared(shape), asked_at=_touched(t),
                history=_task_history(t.id),
                yes_does=_yes_from(opts, rec_id, then_said, str(shape.get("risk_note") or "")),
                wait_cost=(f"{number} is stopped until you answer." if stopped else
                           f"Nothing waits on it: {number.lower()} is finished."),
                blocks=stopped, tags=[_silo_of(folder)],
                advice=str(shape.get("recommended") or "") if not rec_id else "",
                # A question its job marked a hands-on step only he can do (`rouh/actions.py`,
                # the agent instructions' "Waiting tasks and their questions"): an action, with
                # whatever its job said of it; else read once.
                kind=("action" if str(shape.get("kind") or "").lower() == "action" else
                      "decision" if str(shape.get("kind") or "").lower() == "decision" else ""),
                action=({"do": shape.get("ask") or ask, "steps": shape.get("steps") or [],
                         "minutes": shape.get("minutes") or 0,
                         "check": shape.get("check") or "", "after": shape.get("then") or ""}
                        if str(shape.get("kind") or "").lower() == "action" else {})))
        return out

    def census(self, who) -> dict[str, str] | None:
        """Every task marked waiting, and every finished one whose meta still asks."""
        from .. import goals

        if not _owner(who):
            return None
        st, root, rows = self._rows()
        if st is None:
            return None
        out = {}
        metas = goals.metas_at(t.folder for t in rows)
        for t in rows:
            meta = metas.get(str(t.folder).strip("/"))
            if meta is None:
                meta = goals._meta(Path(root) / str(t.folder))
            if isinstance(meta.get("goal_step"), dict):
                continue              # counted with the goal steps
            if t.state == "waiting":
                out[t.id] = f"{w("Task ")}{t.number}: {t.title}" if t.number else t.title
            elif isinstance(meta.get("question"), dict):
                out[t.id] = f"{w("Task ")}{t.number} (done, asks): {t.title}" if t.number else t.title
        return out

    def why_not(self, who, source_id: str) -> str:
        from .. import answering, goals, owning
        from ..models import Task

        task = Task.objects.filter(id=source_id).first()
        if task is None or not task.folder:
            return w("the task is gone")
        meta = goals._meta(Path(owning._workspace() or "/-") / task.folder)
        if isinstance(meta.get("goal_step"), dict):
            return "it is a step of a goal: it is taken in as a Goal step decision"
        got = answering.answers_to({task.id: _asked_line(_Q("", str(who.user_id)), task)}).get(task.id)
        if got is not None and got.answer:
            return ("answered on its page; it waits on the job carrying the answer, not on you, "
                    f"{w("until that job takes the task off waiting")}")
        if got is not None and got.dismissed:
            return "dismissed on its page"
        return "it no longer waits on you"

    def settled(self, who, row) -> Settled | None:
        from .. import answering
        from ..models import Task

        task = Task.objects.filter(id=row.source_id).first()
        if task is None:
            return Settled(decisions.WITHDRAWN, result=w("The task is gone."))
        rows = (answering.answers_to({row.source_id: _asked_line(row, task)}) if task else {})
        got = rows.get(row.source_id)
        if got is not None and got.answer and not got.dismissed:
            return Settled(decisions.APPLIED, said=got.answer, channel="task page",
                           result=w("Answered on the task's page."))
        if got is not None and got.dismissed:
            return Settled(decisions.DISMISSED, channel="task page",
                           result=w("Dismissed on the task's page."))
        return Settled(decisions.WITHDRAWN, result=w("The task does not ask this any more."))

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from .. import answering
        from ..models import Task

        if hooks.deliver_task is None:
            return Applied(False, w("Nothing here can take a task's answer right now."))
        task = await asyncio.to_thread(lambda: Task.objects.filter(id=row.source_id).first())
        if task is None or not task.folder:
            return Applied(False, w("The task is not there any more."))
        line = _asked_line(row, task)
        said = (row.answer or {}).get("said") or ""
        number = f"{w("Task ")}{task.number}" if task.number else w("This task")
        if (row.answer or {}).get("choice") == ["find"]:
            text = (f"{number} is marked as waiting on me, and its notes do not say what for. "
                    "What does it need from me?")
        else:
            head = (" is done, and it asked me this: " if task.state == "done"
                    else " is waiting on me for this: ")
            text = f"{number}{head}{row.question}\nMy answer: {said}"
            if channel == "telegram":
                text += "\n(Answered on Telegram.)"
            by = _delegate_said(row)
            if by:
                # Not his words: the answer of somebody he gave authority over this task.
                text = f"{number}{head}{row.question}\n{by}"
        # His answer alone goes with it as his words, only when he gave it himself: not a
        # delegate's, Rouh's, or one a timer gave.
        his = said if (row.answer or {}).get("choice") != ["find"] \
            and str(row.answered_by or "") == str(who.user_id) else ""
        chat, title = await hooks.deliver_task(task.folder, text, his)
        if not chat:
            return Applied(False, "Its chat could not be opened.")
        if (row.answer or {}).get("choice") != ["find"]:
            await asyncio.to_thread(answering.record, task.folder, line, said, chat)
        return Applied(True, f"{w("Sent into the task's chat")}{', ' + chr(8220) + title + chr(8221) if title else ''}"
                             f"{w(", where Rouh hands it to a job that carries the task on.")}")

    def dismiss(self, who, row) -> str:
        from .. import answering
        from ..models import Task

        task = Task.objects.filter(id=row.source_id).first()
        if task is None or not task.folder:
            raise decisions.Refused(w("The task is not there any more."))
        answering.record(task.folder, _asked_line(row, task), "", "", dismissed=True)
        return w("Dismissed. Nothing was sent, and the task is left as it is.")

    # --- the gate -----------------------------------------------------------------------------

    def gate(self, who, ask):
        from .. import decision_gate as gate
        from ..models import Task

        task = Task.objects.filter(id=ask.source_id).first()
        if task is None:
            return None
        rec = next((o["label"] for o in ask.options if o.get("id") == ask.recommended), "")
        if task.status == "done":
            # Petar, 18 October 2026: research ends with Rouh's recommendation, never with a
            # follow-up question. A finished task has nothing stopped on him.
            return gate.keep_back(f"{w("The task is done, so the work it was for is finished and ")}"
                                  "nothing waits on ‹his› answer.",
                                  rec and f"Rouh's recommendation, {rec}.")
        if [o.get("id") for o in ask.options] == ["find"]:
            return gate.keep_back("It is marked waiting and does not say for what.")
        return None

    def background(self, who, ask) -> str:
        from .. import instructions, owning
        from ..models import Task

        task = Task.objects.filter(id=ask.source_id).first()
        root = owning._workspace()
        if task is None:
            return ""
        lines = [f"{w("Task ")}{task.number}: {task.title}" if task.number else task.title,
                 f"Its status: {task.status}"]
        if task.summary:
            lines.append(f"Its summary: {task.summary}")
        if root and task.folder:
            try:
                notes = instructions.in_folder(Path(root) / task.folder).read_text(
                    encoding="utf-8", errors="replace")
            except OSError:
                notes = ""
            if notes:
                lines += ["Its notes (AGENTS.md), from the top:", notes[:4500]]
        return "\n".join(lines)

    def _place(self, task_id: str):
        from .. import owning
        from ..models import Task

        task = Task.objects.filter(id=task_id).first()
        root = owning._workspace()
        if task is None or not task.folder or not root:
            return None, None
        return task, Path(root) / task.folder

    def on_cleared(self, who, ask, verdict) -> None:
        """Take the question out of the task, where he would still see it: out of its
        meta (kept beside it as `question_cleared`, which Open again puts back), the
        mark in its notes labelled as cleared, and the task out of waiting."""
        from .. import goals, instructions, taskmeta, taskrecord

        task, folder = self._place(ask.source_id)
        if task is None or taskmeta.of(task.id) is None:
            return
        meta = goals._meta(folder)
        kept = meta.get("question_cleared") if isinstance(meta.get("question_cleared"), dict) else {}
        changed = False
        if isinstance(meta.get("question"), dict):
            kept = {"question": meta.pop("question")}
            changed = True
        notes_path = instructions.in_folder(folder)
        swaps = _clear_marks(notes_path, _names(who))
        if swaps:
            kept["notes_was"] = (kept.get("notes_was") or []) + swaps
            changed = True
        if meta.get("status") == "waiting":
            kept["status_was"] = "waiting"
            meta["status"] = "done" if verdict.work == "finished" else "in-progress"
            changed = True
        if not changed:
            return
        kept.update(cleared_at=time.strftime("%Y-%m-%d %H:%M"), why=verdict.reason,
                    recommended=verdict.recommendation)
        meta["question_cleared"] = kept
        with taskrecord.acting("Rouh, the decision gate"):
            goals._write_meta(folder, meta)
        log.info("decision gate: task %s let go of its question (%s)", task.number or task.id,
                 meta.get("status"))

    def on_reopened(self, who, row) -> str:
        from .. import goals, instructions, taskrecord

        task, folder = self._place(row.source_id)
        if task is None:
            raise decisions.Refused(w("The task is not there any more."))
        meta = goals._meta(folder)
        kept = meta.pop("question_cleared", None)
        if isinstance(kept, dict):
            if isinstance(kept.get("question"), dict):
                meta["question"] = kept["question"]
            _put_marks_back(instructions.in_folder(folder), kept.get("notes_was") or [])
        if task.status != "done" or (isinstance(kept, dict) and kept.get("status_was")):
            meta["status"] = "waiting"
        with taskrecord.acting(owner.say("‹Owner›, opening a cleared question again", who)):
            goals._write_meta(folder, meta)
        number = f"{w("Task ")}{task.number}" if task.number else w("The task")
        return f"Open again: {number} is waiting on you for it."


def _names(who) -> tuple:
    from .. import waiting
    from ..models import User

    try:
        return waiting.names_of(User.objects.filter(pk=int(who.user_id)).first())
    except Exception:
        return ()


def _clear_marks(path: Path, names) -> list[list[str]]:
    """Every "Waiting on Petar" in a task's notes, labelled as cleared, so nothing reads the
    task as waiting on him any more (`waiting.ask_in` finds that phrase anywhere): the notes'
    own words are kept, and each change is returned as [now, was] so it can be put back."""
    from .. import waiting

    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    who = "|".join(r"\s+".join(re.escape(p) for p in n.split())
                   for n in (*waiting._called(names), *waiting._ANYONE))
    mark = re.compile(r"\b(waiting on)\b([^.\n]{0,60}?)(?<!\w)(" + who + r")(?!\w)", re.I)
    day = time.strftime("%-d %B %Y")
    swaps: list[list[str]] = []

    def swap(m) -> str:
        lead = "Cleared" if m.group(1)[0].isupper() else "cleared"
        said = f"{lead} by Rouh on {day}, as it did not need {m.group(3)}"
        swaps.append([said, m.group(0)])
        return said

    out = mark.sub(swap, text)
    if swaps:
        path.write_text(out, encoding="utf-8")
    return swaps


def _put_marks_back(path: Path, swaps) -> None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return
    out = text
    for now, was in swaps:
        if isinstance(now, str) and isinstance(was, str):
            out = out.replace(now, was, 1)
    if out != text:
        path.write_text(out, encoding="utf-8")


def _doc(folder: str, name: str) -> str:
    from .. import objectindex

    try:
        return objectindex.doc_url(folder, name)
    except Exception:
        return ""


def _prepared(shape: dict) -> list[dict]:
    """What the asker says it prepared, from `question.prepared` in its meta."""
    out = []
    for p in shape.get("prepared") or []:
        if isinstance(p, str):
            p = {"label": p}
        if isinstance(p, dict) and str(p.get("label") or "").strip():
            out.append({"label": str(p["label"])[:200],
                        **({"href": str(p["href"])[:600]} if p.get("href") else {}),
                        **({"text": str(p["text"])[:1500]} if p.get("text") else {})})
    return out[:8]


def _task_history(task_id: str) -> list[dict]:
    """What was answered or dismissed on this task's page before, to earlier questions."""
    from ..models import TaskAnswer

    out = []
    for a in TaskAnswer.objects.filter(task_id=task_id).order_by("created_at")[:20]:
        said = (w("Dismissed on the task's page: ") if a.dismissed else w("Answered on the task's page: "))
        out.append({"at": a.created_at, "kind": "earlier",
                    "detail": said + (a.answer or a.asked)[:400]
                    + (f" (to: {a.asked[:200]})" if a.answer and a.asked else "")})
    return out


def _touched(task) -> float | None:
    return float(getattr(task, "updated_at", 0) or getattr(task, "created_at", 0) or 0) or None


def _asked_line(row, task) -> str:
    """The line an answer is recorded against (`answering.asked_of`), read again now."""
    from .. import answering, owning, waiting
    from ..models import User

    try:
        names = waiting.names_of(User.objects.filter(pk=int(row.user_id)).first())
    except Exception:
        names = ()
    root = owning._workspace()
    if not root or not task.folder:
        return row.question
    _q, _n, line = answering.asked_of(root, task.folder, names)
    return line or row.question


def _silo_of(folder: str) -> str:
    """The project inside the top-level one a task's folder sits in ("clients" in
    work/clients/90-...), for a decision's line, or "" for a task right under the top."""
    parts = [p for p in str(folder or "").strip("/").split("/") if p]
    if len(parts) < 3:
        return ""
    return re.sub(r"^\d+[-.]\s*", "", parts[1]).replace("-", " ").strip().capitalize()


class _Q:
    """A stand-in decision, for reading a task's line with no decision at hand."""

    def __init__(self, question: str, user_id: str = ""):
        self.question, self.user_id = question, user_id
