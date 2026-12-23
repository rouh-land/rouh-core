"""**run**, **job** and **conflict**: work in progress that stopped on the person.

A run of the one program asking leave or posing a choice (`one/questions.py`), a background
job stopped at its prompt or on a step for the live browser (`rouh/browser_handoff.py`), and a
landing that collided (`rouh/conflicts.py`).
"""
from __future__ import annotations

import time

from .. import decisions
from ..decisions import Applied, Ask, Settled
from .base import Source, _epoch, _owner, _yes_from, hooks, log


class RunSource(Source):
    kind = "run"
    label = "Run"
    tag = "Run"
    own_page = True

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("A run of the one program is held until ‹he› answers.")
    notifies = True

    def collect(self, who) -> list[Ask] | None:
        from .. import addressing, runs

        if not _owner(who) or hooks.one_questions is None:
            return None
        got = hooks.one_questions()
        if got is None:
            return None
        out = []
        for q in got:
            if not q.get("id") or not q.get("open", True):
                continue
            choices = q.get("choices") or {}
            posed = bool(q.get("kind")) and choices.get("yes") and choices.get("no")
            run_id = str(q.get("run") or "")
            title = ""
            try:
                row = runs.row_for(run_id) if run_id else None
                title = (row or {}).get("title") or ""
            except Exception:
                title = ""
            text = str(q.get("text") or "A run is asking.")
            detail = str(q.get("detail") or q.get("what") or "")
            risk = "money" if posed and q.get("kind") == "billing" else (
                "reversible" if posed else "irreversible")
            yes_label = choices.get("yes") or "Allow"
            no_label = choices.get("no") or "Deny"
            out.append(Ask(
                source_id=str(q["id"]), key=decisions.key_of(q["id"]),
                title=(f"{title}: {text}" if title else f"A run of the one program: {text}"),
                question=text,
                why=str(q.get("why") or ""),
                then=("The run is held until you answer." if not posed else
                      "The run waits on this choice."),
                link=f"/run/{run_id}" if run_id else addressing.METABOLISM,
                context=f"Run · {title}" if title else "Run", project="Metabolism",
                batch=f"run:{run_id}",
                options=[{"id": "yes", "label": yes_label,
                          "detail": detail[:400] if not posed else "", "go": True},
                         {"id": "no", "label": no_label,
                          "detail": "The run is told no." if not posed else ""}],
                allow_other=False, answer_type="yes_no", urgency="now",
                due_at=_epoch(q.get("expires_at")) if not q.get("lasting") else None,
                risk=risk, risk_note=(f"Lets the run do this: {detail or text}"[:600]
                                      if not posed else text[:600]),
                prepared=[{"label": "What it wants to run", "text": detail[:1500]}] if detail
                else [], asked_at=_epoch(q.get("asked_at")),
                yes_does=(f"{yes_label}: the run goes on that way." if posed else
                          f"Lets the run do this: {(detail or text).rstrip('.')}."),
                wait_cost=("The run is held until you answer." if q.get("lasting") or posed else
                           "The run is held, and is told no when its time runs out."),
                blocks=True))
        return out

    def settled(self, who, row) -> Settled | None:
        if row.due_at and row.due_at < time.time():
            return Settled(decisions.EXPIRED, result="It ran out of time, and the run was told no.")
        return Settled(decisions.WITHDRAWN, result="Closed in the one program: answered there, "
                                                   "or the run moved on.")

    async def apply(self, who, row, channel: str) -> Applied:
        if hooks.one_answer is None:
            return Applied(False, "The one program is not connected.")
        yes = "yes" in ((row.answer or {}).get("choice") or [])
        got, why = await hooks.one_answer(row.source_id, "yes" if yes else "no")
        if why:
            return Applied(False, why)
        if (got or {}).get("said"):
            return Applied(True, f"Done: {got['said']}.")
        return Applied(True, "Allowed; the run carries on." if yes else "Refused; the run was told no.")


class ConflictSource(Source):
    """A landing that collided, and only one Rouh may not settle itself.

    Petar, 18 October 2026: a landing's conflict is technical, and Rouh settles it: `land.sh`
    merges both sides, or takes the side its merge pass recommends and says why in the job's
    report. The one kind that reaches him is a clash that would lose his own written words - an
    edit he made in place, which Rouh's saver carried to main - with no safe merge
    (`conflicts.his_words`). Then it is one decision per file, however many jobs collided in it,
    titled by the file, saying what each side changed and what Rouh recommends."""

    kind = "conflict"
    label = "Conflict"
    tag = "Landing"
    notifies = True

    @staticmethod
    def _file_of(record) -> str:
        files = [str(f) for f in (record.get("files") or []) if str(f).strip()]
        return files[0] if files else str(record.get("id") or "")

    def _groups(self):
        from .. import conflicts

        waiting = conflicts.waiting_now(cfg=hooks.cfg)
        parked = conflicts.parked_now(cfg=hooks.cfg)
        groups: dict[str, list] = {}
        for record, was_parked in [(r, False) for r in waiting] + [(r, True) for r in parked]:
            if record.get("id"):
                groups.setdefault(self._file_of(record), []).append((record, was_parked))
        return groups

    def gate(self, who, ask):
        from .. import conflicts, decision_gate as gate

        try:
            group = self._groups().get(ask.source_id.removeprefix("file:"), [])
        except Exception:
            return None
        if any(conflicts.his_words(r) for r, _p in group):
            return gate.let_through("Settling it would lose words ‹owner› wrote ‹himself›, and "
                                    "no merge keeps both.")
        return gate.keep_back("A landing's collision is Rouh's to settle: it merges both sides, "
                              "or takes the side it recommends and says why in the job's report.")

    def collect(self, who) -> list[Ask] | None:
        from .. import addressing, conflicts

        if not _owner(who):
            return None
        try:
            groups = self._groups()
        except Exception:
            log.exception("decisions: the conflict records could not be read")
            return None
        out = []
        for path, group in groups.items():
            record, was_parked = group[0]
            ids = sorted(str(r.get("id")) for r, _p in group)
            name = path.rsplit("/", 1)[-1]
            mine = conflicts.side_summary(record.get("mine") or {})
            theirs = conflicts.side_summary(record.get("theirs") or {})
            jobs = len(group)
            question = (f"Two pieces of work changed {path} in ways that cannot both hold. "
                        f"The job's side: {mine.rstrip('.')}. Main's side: {theirs.rstrip('.')}."
                        + (f" {jobs - 1} other job(s) collided in the same file and follow "
                           "your answer." if jobs > 1 else ""))
            opts = [{"id": str(c["n"]), "label": c["label"], "detail": c["means"]}
                    for c in conflicts.CHOICES]
            pick = str((conflicts.choice(record.get("recommend")) or {}).get("n") or "3")
            out.append(Ask(
                source_id=f"file:{path}",
                key=decisions.key_of("file", path, ",".join(ids),
                                     "parked" if was_parked else "waiting"),
                title=f"Which version of {name} to keep", question=question,
                why=(str(record.get("his_words_why") or "")
                     or "One side holds words you wrote yourself, and no merge keeps both."),
                then="Your pick goes to the job that wrote the code for every job that collided "
                     "here, which carries it out and proves it again before it lands.",
                link=f"/run/{record.get('run')}" if record.get("run") else addressing.METABOLISM,
                context=f"Landing · {name}", project="Metabolism", batch=f"conflict:{path}",
                options=opts,
                recommended=pick,
                recommended_why=(str(record.get("recommend_why") or "")
                                 or "It keeps what both sides meant, and the job proves it again."),
                allow_other=False, answer_type="choice",
                urgency="whenever" if was_parked else "today", risk="reversible",
                prepared=[{"label": "What each side changed",
                           "text": f"The job's side: {mine}\nMain's side: {theirs}\n"
                                   + "\n".join(f"Collided in it: {i}" for i in ids)}],
                asked_at=float(record.get("at") or 0) or None,
                yes_does=_yes_from(opts, pick),
                wait_cost=("Nothing waits on it: you parked it, and the work stays on its own "
                           "branch." if was_parked else
                           f"The work that changed {name} stays off main until you pick."),
                blocks=not was_parked))
        return out

    def _records_of(self, row) -> list:
        from .. import conflicts

        path = row.source_id.removeprefix("file:")
        return [r for r in conflicts.read_all(cfg=hooks.cfg)
                if self._file_of(r) == path or str(r.get("id")) == row.source_id]

    def settled(self, who, row) -> Settled | None:
        for r in self._records_of(row):
            if r.get("choice"):
                return Settled(decisions.APPLIED, said=str(r.get("choice_label") or r["choice"]),
                               channel="conflict card", result="Picked on its card.")
        return Settled(decisions.WITHDRAWN, result="It does not need you any more.")

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from .. import conflicts

        if hooks.conflict_answer is None:
            return Applied(False, "Nothing here can take a conflict's answer right now.")
        pick = ((row.answer or {}).get("choice") or [""])[0]
        records = await asyncio.to_thread(self._records_of, row)
        ids = [str(r.get("id")) for r in records if conflicts.needs_a_person(r)
               or r.get("state") == conflicts.PARKED] or [row.source_id]
        said = []
        for rid in ids:
            got = await hooks.conflict_answer(rid, pick)
            if not got.get("ok"):
                return Applied(False, str(got.get("why") or "It could not be carried out."))
            said.append(got)
        got = said[-1]
        how = ("It went back to the job." if got.get("sent_to_the_worker") else
               "Carried out here: the job had stopped." if got.get("carried_out_here") else
               "Recorded.")
        each = f" For all {len(ids)} jobs." if len(ids) > 1 else ""
        return Applied(True, f"You chose {got.get('choice')}, {got.get('label')}. {how}{each}")


class JobSource(Source):
    kind = "job"
    label = "Job"
    tag = "Job"

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("A job is stopped at its prompt, or on a step only ‹he› can do in "
                                "the live browser.")
    text_acts = True

    def _rows(self):
        from ..models import Run

        return list(Run.objects.filter(state="waiting", archived=False, parent_run_id__isnull=True)
                    .order_by("-started_at")[:100])

    def _theirs(self):
        """The runs whose question is the one program's own, which the run source has."""
        got = hooks.one_questions() if hooks.one_questions is not None else None
        return {str(q.get("run") or "") for q in (got or [])}, got is not None

    def census(self, who):
        if not _owner(who):
            return None
        return {r.id: f"{r.title}: {r.question or r.detail or 'waiting on you'}"[:200]
                for r in self._rows()}

    def why_not(self, who, source_id: str) -> str:
        from .. import runs as register
        from ..models import Run

        theirs, known = self._theirs()
        if source_id in theirs:
            return "its question is the one program's own: it is a Run decision"
        row = Run.objects.filter(id=source_id).first()
        if not known and row is not None and row.policy == register.ONE_POLICY \
                and row.phase == "asking":
            return ("it is a run of the one program asking on its screen, and the program "
                    "could not be reached to tell its own questions from it")
        return "it no longer waits on you"

    def collect(self, who) -> list[Ask] | None:
        from .. import browser_handoff, runs as register

        if not _owner(who):
            return None
        theirs, known = self._theirs()
        out = []
        for r in self._rows():
            if r.id in theirs:
                continue
            asked = str(r.question or r.detail or "").strip()
            is_one = r.policy == register.ONE_POLICY
            if is_one and r.phase == "asking" and not known:
                continue          # cannot tell a permission ask from a screen one: the run source's
            handoff = browser_handoff.is_line(asked) or browser_handoff.is_line(r.detail)
            details = _handoff_of(r.id) if handoff else None
            if handoff:
                step = details.step if details else asked[len(browser_handoff.LINE):]
                prepared = []
                if details is not None:
                    prepared = [{"label": "Where", "text": details.address},
                                {"label": "Ready", "text": details.ready},
                                {"label": "What it needs back", "text": details.send_back}]
                    prepared = [p for p in prepared if p["text"]]
                out.append(Ask(
                    source_id=r.id, key=decisions.key_of(r.id, asked, "handoff"),
                    title=f"{r.title or 'A job'}: {step.rstrip('.')}, in the live browser",
                    question=f"Do this in the live browser: {step}",
                    why="The job stopped at a step only you may take: a sign-in, a code, a "
                        "payment or a button that cannot be undone. Rouh opens it in its live "
                        "browser and hands it to you there.",
                    then="What you write is sent to the job, which carries on from it.",
                    link=f"/run/{r.id}", context=f"Job · {r.title}" if r.title else "Job",
                    project="Metabolism", batch=f"run:{r.id}", options=[], allow_other=True,
                    answer_type="text", urgency="today", risk="reversible",
                    risk_note="", prepared=prepared, asked_at=r.updated_at or r.started_at,
                    yes_does=("Rouh opens " + (details.address if details and details.address
                                               else "the page") + " in its live browser for you "
                              f"to {step[:1].lower() + step[1:].rstrip('.')}; what you send back "
                              "goes to the job, which carries on."),
                    wait_cost="The job is stopped until then.", blocks=True,
                    kind="action", action={
                        "do": f"{step.rstrip('.')}, in Rouh's live browser",
                        "steps": ([{"text": f"Open {details.address} in Rouh's live browser.",
                                    "href": details.address, "link": "The page"}]
                                  if details is not None and details.address.startswith("http")
                                  else []) + [{"text": step}],
                        "after": "What you send back goes to the job, which carries on from it.",
                        "wait": "The job is stopped until then."}))
                continue
            out.append(Ask(
                source_id=r.id, key=decisions.key_of(r.id, asked, "prompt"),
                title=(f"{r.title or 'A job'} asks: {asked}" if asked else
                       f"{r.title or 'A job'} is stopped at its prompt"),
                question=asked or "It stopped at a prompt and is waiting for you.",
                why="The job is held at its prompt until it is answered.",
                then="What you write is typed into the job's prompt, as reply_to_task does.",
                link=f"/run/{r.id}", context=f"Job · {r.title}" if r.title else "Job",
                project="Metabolism", batch=f"run:{r.id}", options=[], allow_other=True,
                answer_type="text", urgency="now", risk="irreversible",
                risk_note=("What you write goes straight to the job's prompt, which may allow "
                           "what it asked to do."),
                asked_at=r.updated_at or r.started_at,
                yes_does=("What you write is typed into the job's prompt, which may let it do "
                          "what it asked."),
                wait_cost="The job is held at its prompt until you answer.", blocks=True))
        return out

    def settled(self, who, row) -> Settled | None:
        return Settled(decisions.WITHDRAWN, result="The job moved on: answered at its prompt, "
                                                   "or it finished.")

    async def apply(self, who, row, channel: str) -> Applied:
        if hooks.reply_to_task is None:
            return Applied(False, "Nothing here can reach the job right now.")
        words = (row.answer or {}).get("text") or (row.answer or {}).get("said") or ""
        said = await hooks.reply_to_task(row.source_id, words)
        bad = str(said or "").lower()
        return Applied(not any(w in bad for w in ("refused", "no such", "not found", "could not")),
                       str(said or "Sent to the job.")[:2000])


def _handoff_of(run_id: str):
    """A crew job's hand-off kept on its record, with its address and what it needs."""
    from .. import browser_handoff
    from ..models import Crewmate

    mate = Crewmate.objects.filter(id=run_id).first()
    meta = getattr(mate, "meta", None) if mate is not None else None
    if isinstance(meta, str):
        import json

        try:
            meta = json.loads(meta)
        except ValueError:
            meta = None
    return browser_handoff.from_dict((meta or {}).get("handoff")) if isinstance(meta, dict) else None
