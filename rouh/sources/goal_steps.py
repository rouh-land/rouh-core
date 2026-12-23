"""**goal**: a goal step whose part for the person is a decision (`rouh/goals.py`)."""
from __future__ import annotations

from pathlib import Path

from .. import decisions
from ..decisions import Applied, Ask, Settled
from .base import Source, _delegate_said, _owner, _project_of, hooks, log


class GoalSource(Source):
    kind = "goal"
    label = "Goal step"
    tag = "Goal step"
    own_page = True
    text_acts = True

    @staticmethod
    def _waiting(goals, every):
        """Every step of every goal that waits on the person: one marked waiting with
        something asked of him (Rouh did its part, or got stuck), and one whose part for him
        is a decision not yet made."""
        for g in every:
            for s in goals._flat(g["steps"]):
                needs = s.get("needs") or {}
                if s.get("status") == "done":
                    continue
                if (s.get("status") == "waiting" and needs) or (
                        s.get("kind") == "decision" and s.get("your_state") == "todo"):
                    yield g, s, needs

    def _every(self, who):
        from .. import goals

        try:
            # Who decides for each goal is never said here, and was most of its time.
            return goals.listing(who, delegates=False)
        except Exception:
            log.exception("decisions: the goals could not be read")
            return None

    def census(self, who):
        from .. import goals

        if not _owner(who):
            return None
        every = self._every(who)
        if every is None:
            return None
        return {(s["folder"] or s["id"]): f"Goal {g.get('number')} step {s['n']}: {s['title']}"
                for g, s, _n in self._waiting(goals, every)}

    def collect(self, who) -> list[Ask] | None:
        from .. import goals

        if not _owner(who):
            return None
        every = self._every(who)
        if every is None:
            return None
        out = []
        for g, s, needs in self._waiting(goals, every):
            stuck = needs.get("label") == "Rouh is stuck"
            kind = "decision" if (needs.get("kind") or s.get("kind")) == "decision" else "action"
            ask = (needs.get("words") or s.get("your_words") or s.get("ask") or s.get("left")
                   or s["title"])
            if stuck:
                opts = [{"id": "again", "label": "Try it again",
                         "detail": "Rouh starts the step again, with your words if you give any."}]
                then = "Rouh starts the step again in the background, told what you said."
            elif kind == "decision":
                opts = [{"id": f"o{i + 1}", "label": label} for i, label in
                        enumerate(s.get("options") or [])]
                then = ("Your choice is written into the step, the step is complete, and "
                        "whatever waits on it starts.")
            else:
                opts = [{"id": "done", "label": "Done, mark it complete",
                         "detail": "The step is complete, and whatever waits on it starts."}]
                then = ("The step is complete, and whatever waits on it starts. Your words, if "
                        "you give any, are kept on the step as your note.")
            # Rouh's own addresses for the step and what is in it (`addressing`), which a
            # press opens in Rouh and Cmd opens in a new tab; never a framed page's own.
            here = "/task/" + s["folder"] if s.get("folder") else ""
            prepared = [{"label": f["name"], "href": f"{here}/{f['name']}"}
                        for f in (s.get("prepared") or {}).get("files", [])[:6] if here]
            if here and s.get("explainer"):
                prepared.insert(0, {"label": "What Rouh did, and what is yours",
                                    "href": f"{here}/{goals.EXPLAINER_DOC}"})
            if here and s.get("yours_page"):
                prepared.insert(0, {"label": "How to do it",
                                    "href": f"{here}/{goals.YOURS_DOC}"})
            # What waits on it: the steps set to start once it is done.
            after = [x for x in goals._flat(g["steps"])
                     if (x.get("run") or {}).get("mode") == "after"
                     and (x.get("run") or {}).get("after") == s["id"]
                     and x.get("status") != "done"]
            named = (f"goal {g['number']} step {s['n']}" if g.get("number") else f"step {s['n']}")
            out.append(Ask(
                source_id=s["folder"] or s["id"],
                key=decisions.key_of(s["id"], ask, "stuck" if stuck else kind),
                title=f"{s['title']}, {named}", question=ask,
                why=(s.get("outcome") or "")[:800],
                then=then,
                link=here or ("/task/" + g["folder"] if g.get("folder") else ""),
                context=f"Goal {g['number']} · step {s['n']}" if g.get("number")
                else f"Step {s['n']}",
                project=_project_of(g.get("folder") or ""), batch=f"goal:{g['id']}",
                options=opts, allow_other=True,
                answer_type="choice", urgency="soon", risk="reversible", prepared=prepared,
                history=([{"at": 0, "kind": "raised",
                           "detail": "Rouh did its part and left this for you."}]
                         if s.get("rouh_done") else
                         [{"at": 0, "kind": "raised", "detail": "Rouh stopped on it: "
                           + (s.get("stuck") or "it needs you to unblock it.")}]
                         if stuck else []),
                yes_does=(f"Rouh starts {named} again in the background." if stuck else
                          f"Writes your choice into {named} and marks it complete"
                          + (f", which starts {_steps_words(after)}." if after else ".")
                          if kind == "decision" else
                          f"Marks {named} complete"
                          + (f", which starts {_steps_words(after)}." if after else ".")),
                wait_cost=(f"{_steps_words(after).capitalize()} wait{'s' if len(after) == 1 else ''} "
                           "on it." if after else
                           f"{named.capitalize()} is stopped until you answer." if stuck else
                           "Nothing waits on it."),
                blocks=bool(after) or stuck, tags=[g.get("title") or ""],
                # A step only he can do is an action (`rouh/actions.py`); a choice, or Rouh
                # stuck and asking whether to try again, is a decision.
                kind="decision" if stuck or kind == "decision" else "action",
                action=({} if stuck or kind == "decision" else {
                    "do": ask, "after": ("Marks " + named + " complete"
                                         + (f", which starts {_steps_words(after)}." if after
                                            else ".")),
                    "steps": ([{"text": "Read how to do it, on the step's own page.",
                                "href": f"{here}/{goals.YOURS_DOC}", "link": "How to do it"}]
                              if here and s.get("yours_page") else [])})))
        return out

    def why_not(self, who, source_id: str) -> str:
        return "it no longer waits on you"

    def gate(self, who, ask):
        from .. import decision_gate as gate

        if [o.get("id") for o in ask.options] == ["done"]:
            # Petar, 18 October 2026: an action only he can do - a sign-in, a payment, a call -
            # is his by what it is, and the plan stops on it.
            return gate.let_through("A step of the goal only ‹he› can do, and the plan waits on it.")
        return None

    def background(self, who, ask) -> str:
        import json

        from .. import goals, owning
        from ..models import Task

        root = owning._workspace()
        step = Task.objects.filter(folder=ask.source_id).first() if ask.source_id else None
        if not root or step is None:
            return ""
        lines = [f"The step's status: {step.status}"]
        meta = goals._meta(Path(root) / step.folder)
        if isinstance(meta.get("goal_step"), dict):
            lines.append("The step as the plan has it: "
                         + json.dumps(meta["goal_step"], ensure_ascii=False)[:2000])
        goal = Path(root) / str(Path(step.folder).parent)
        try:
            known = (goal / "goal.md").read_text(encoding="utf-8", errors="replace")
        except OSError:
            known = ""
        top = Task.objects.filter(folder=str(Path(step.folder).parent)).first()
        if top is not None:
            lines.append(f"The goal: {top.title}" + (f". {top.summary}" if top.summary else ""))
        if known:
            lines += ["What the person said about the goal (goal.md):", known[:2000]]
        others = [f"- {t.title}: {t.status}" for t in Task.objects.filter(
            folder__startswith=str(Path(step.folder).parent) + "/").order_by("folder")[:20]]
        if others:
            lines += ["The goal's steps and where each stands:", *others]
        return "\n".join(lines)

    def settled(self, who, row) -> Settled | None:
        from .. import goals
        from ..models import Task

        task = Task.objects.filter(folder=row.source_id).first() if row.source_id else None
        if task is None:
            return Settled(decisions.WITHDRAWN, result="The step is gone.")
        meta = goals._meta(goals._folder(task) or Path("/-"))
        block = meta.get("goal_step") if isinstance(meta.get("goal_step"), dict) else {}
        chose = block.get(goals.CHOICE) or block.get(goals.NOTE) or ""
        if meta.get("status") == "done":
            return Settled(decisions.APPLIED, said=chose or "Marked complete",
                           channel="goal page", result="Completed on the step's page.")
        return Settled(decisions.WITHDRAWN, result="The step does not ask this any more.")

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from .. import goals
        from ..models import Task

        task = await asyncio.to_thread(lambda: Task.objects.filter(folder=row.source_id).first())
        if task is None:
            return Applied(False, "The step is not there any more.")
        goal = await asyncio.to_thread(goals.goal_above, task)
        if goal is None or hooks.keeper is None:
            return Applied(False, "Its goal could not be found.")
        got = row.answer or {}
        picked = got.get("choice") or []
        words = got.get("text") or ""
        if _delegate_said(row):
            # Kept on the step as theirs, with their own words, never as his note.
            words = (f"Decided by {got.get('by_name') or 'their delegate'}"
                     + (f": \u201c{got.get('words')}\u201d" if got.get("words") else "")
                     + (f" {words}" if words else ""))
        if "again" in picked:
            await hooks.keeper.do_step(who, goal, task.id, unattended=False,
                                       why=("The person asked for this step to be tried "
                                            "again." + (f" They said: {words}" if words else "")))
            return Applied(True, "Rouh started the step again.")
        verb = got.get("verb")
        if verb in ("not_doing", "another"):
            # An action he will not do, or wants done another way (`rouh/actions.py`): the step
            # is started again with his words, to find another route or stop, never marked done.
            await asyncio.to_thread(goals.change_step, task, note=words)
            await hooks.keeper.do_step(who, goal, task.id, unattended=False, why=(
                "The person will not do this step's action themselves. " if verb == "not_doing"
                else "The person wants this step's action done another way. ")
                + f"Their own words: {words} Find another way to finish the step without them, "
                "or stop it and say why.")
            return Applied(True, "Rouh started the step again with your words, to find another "
                                 "way or stop it.")
        labels = [o["label"] for o in row.options or [] if o["id"] in picked and o["id"] != "done"]
        if labels:
            await asyncio.to_thread(goals.change_step, task, choice=labels[0],
                                    note=words or None)
        elif words and "done" not in picked and any(o["id"].startswith("o")
                                                    for o in row.options or []):
            await asyncio.to_thread(goals.change_step, task, choice=got.get("text") or words,
                                    note=words if _delegate_said(row) else None)
        elif words:
            await asyncio.to_thread(goals.change_step, task, note=words)
        started = await hooks.keeper.step_status(who, goal, task.id, "done", by_person=True)
        more = f" {len(started)} step(s) waiting on it started." if started else ""
        whose = (f"{got.get('by_name') or 'their'}'s" if _delegate_said(row) else "your")
        return Applied(True, (f"Written into the step as {whose} choice, and the step is "
                              "complete." if labels else "The step is complete.") + more)


def _steps_words(steps) -> str:
    """"step 4" or "steps 4 and 5", for what waits on a goal step."""
    ns = [str(x.get("n")) for x in steps]
    if len(ns) == 1:
        return f"step {ns[0]}"
    return "steps " + ", ".join(ns[:-1]) + " and " + ns[-1]
