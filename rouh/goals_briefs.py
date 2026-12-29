"""What Rouh and a step's run are told to do, and what the run's last message says.

The notes that start a turn in the goal's chat, the brief a step's background run
is given (`brief_for_step`), the lines it ends on read back (`read_step_result`),
and what that makes of the step (`run_finished`).

`goals` imports this module at its bottom, so callers keep reaching what they
use as `goals.<name>`.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import protected, workspace_repo


def note_to_understand(v: dict) -> str:
    """What Rouh is told when a goal has just been set: read it, and ask."""
    return (
        f"The person has just set a goal: \"{v['title']}\" (task "
        f"{v['number']}). This is its own chat. What they wrote about it:\n\n"
        f"{v['about'][:8000]}\n\n"
        "Your job now is to understand it, not to plan it yet. In a few short sentences "
        "say back what you understood, then ask the questions you need answered to make "
        "a good plan - at most five, the most important first, numbered. One of them "
        "must get at why this is a goal they need help with rather than something they "
        "would just do: what has stopped it so far, what makes it hard, or what they "
        "are unsure of. Do not make the plan in this answer. When they have answered, "
        "call plan_goal with the steps, who does each, the hard parts and what to do "
        "about them.")


def note_to_redirect(v: dict, said: str) -> str:
    """What Rouh is told in the goal's chat when the person redirects it."""
    return (
        f"The person redirected the goal \"{v['title']}\" (task {v['number']}) from its page. "
        f"In their words:\n\n{said}\n\n"
        "Look over the plan against that. Where it asks for it, change, add or rearrange "
        "steps with goal_step or plan_goal (add), and in two or three short sentences say "
        "what you changed and what stays. Runs already under way keep going; every run "
        "started from now on is told this direction. "
        + ("The goal is paused: change the plan, but start nothing; the person resumes it "
           "from its page." if v.get("paused") else protected.WORDS))


def again_why(feedback: str) -> str:
    """What a run redoing a step is told first: the person looked at what was
    made and said what they did not like (`goalpage.js` Do it again)."""
    said = _words(feedback, 2000)
    if not said.endswith((".", "!", "?")):
        said += "."
    return ("The person looked at what was made for this step before and asked for it to "
            f"be done again. What they did not like, in their words: {said} Read what is already in "
            "the step's folder, keep what still holds, and redo the work so it answers "
            "that; write the explainer page again with the new result.")


#: The lines a step's run ends its last message with, which `read_step_result`
#: reads: the heading alone on its line, then one "Name: value" line each.
RESULT_HEAD = "STEP RESULT"

#: After those lines, the person's part as numbered steps (`YOUR_STEPS`).
RESULT_STEPS = "Steps"


def brief_for_step(goal_view: dict, step: dict, *, why: str) -> str:
    """What a background run is asked to do for one step (`timekeeper.do_step`).

    The step, the goal around it, where its explainer page goes, and the few
    lines to end on that say what now needs the person (`read_step_result`).
    """
    folder = step.get("folder") or ""
    parts = [f"{why} Do step {step['n']} of the goal \"{goal_view['title']}\" (task "
             f"{goal_view['number']}): \"{step['title']}\"."]
    if goal_view.get("direction"):
        parts.append("The person redirected the goal, and this comes before anything below "
                     f"it contradicts: {goal_view['direction'].rstrip('.')}.")
    from . import delegation

    decides = delegation.work_line_any(task_id=goal_view.get("id") or "")
    if decides:
        parts.append(decides + " So a decision you end on goes to them.")
    lane = lane_of(goal_view, step["id"])
    if lane is not None and len(goal_view.get("streams") or []) > 1:
        parts.append(f"It is in the stream \"{lane['name']}\". The other streams are "
                     "being worked by other runs at the same time, so do this step only.")
    if step["how"]:
        parts.append(f"How: {step['how']}")
    if step.get("prep"):
        parts.append(f"Your part is to get it ready for the person before anything is "
                     f"asked of them: {step['prep']} Do all of that you can, and leave them "
                     "only what really is theirs - the choice, the sign-in, the payment - "
                     "saying exactly what that is and where they do it.")
    if step["challenge"]:
        parts.append(f"The hard part: {step['challenge']} What to do about it: "
                     f"{step['solution'] or 'work it out.'}")
    if step.get("outcome"):
        parts.append(f"The step is complete when: {step['outcome']}")
    if step.get("ask"):
        parts.append(f"What it asks of the person ({step.get('kind') or 'action'}): "
                     f"{step['ask']}"
                     + (f" Options: {' | '.join(step['options'])}." if step.get("options")
                        else ""))
    if step.get("choice"):
        if step["choice"] in (step.get("options") or [step["choice"]]):
            parts.append(f"The person chose: {step['choice'].rstrip('.')}.")
        else:
            parts.append("The person chose none of the options, and wants instead, in their "
                         f"own words: {step['choice'].rstrip('.')}.")
    if step.get("note"):
        parts.append(f"What the person wrote on this step: {step['note']}")
    if step.get("yours"):
        parts.append("The person reworded this step themselves: do it the way it says "
                     "now, and leave what it asks of them as they wrote it.")
    parts.append(
        "\n\n## What to make\n\n"
        f"The step already has its folder: `{workspace_repo.in_run(folder)}/`. Do not make a task or a "
        "step folder, and do not write a new numbered step. Put what you make in that "
        f"folder, and above all one visual explainer page, `{workspace_repo.in_run(folder)}/{EXPLAINER}`: "
        "one self-contained HTML file that shows the person, at a glance, what you did "
        "and found - comparisons side by side, the numbers, what you recommend and why, "
        "your sources - and, at the top, what is now theirs to decide or do. That page is "
        "the step's result: it is what the step's own page opens. "
        + protected.WORDS + " Never change Rouh's own code, its settings or this server. "
        "This page replaces the PAGE line: do not write one."
        "\n\n## How to end\n\n"
        "End your last message with these lines, exactly this shape, and nothing after "
        "them:\n\n"
        f"{RESULT_HEAD}\n"
        "Status: done (you did it) or waiting (you could not do it without them, or you "
        "cannot tell whether it worked)\n"
        "Needs: decision, action or nothing\n"
        "Ask: one line starting with the verb: what they have to decide or do, and where; "
        "with waiting, what stopped you and why\n"
        "Options: for a decision, the choices, separated by |\n"
        f"{RESULT_STEPS}:\n"
        "1. the first thing they do, on its own line\n"
        "2. the next, and so on\n\n"
        "The steps are the person's part broken down so they can follow it with nothing "
        "else open, one concrete thing each, in order, and every point of it: each says "
        "exactly where (the address, the menu path, the button's name) and what to enter "
        "or choose, and they tick each one off on their page. Leave Steps out when there "
        "is nothing for them to do but look and say.\n\n"
        "A decision is what is decided and its options; an action is what only they can "
        "do (sign in, pay, approve). Never ask them to look over, check, confirm or "
        "approve what you made: they do not review your work. When you did the step and "
        "judge it done, say Status: done and Needs: nothing, and the step is complete "
        "and the goal carries on by itself. Ask for a decision or an action only when one "
        "really is theirs and you cannot take it. If you genuinely cannot tell whether "
        "what you did worked, say Status: waiting and, in Ask, what you could not tell "
        "and why.")
    return " ".join(parts[:-1]) + " " + parts[-1]


def read_step_result(final: str) -> dict:
    """The lines a step's run ended on, as {"status", "kind", "ask", "options",
    "your_steps"}.

    Anything missing is left out, and a run that wrote none of it is {}: its
    step is then judged by whether it made anything (`run_finished`)."""
    text = str(final or "")
    at = text.rfind(RESULT_HEAD)
    if at < 0:
        return {}
    out: dict = {}
    for line in text[at + len(RESULT_HEAD):].splitlines():
        name, colon, value = line.partition(":")
        if not colon:
            continue
        name, value = name.strip().strip("*- ").lower(), value.strip()
        if name == "status":
            word = value.split()[0].lower().strip(".,") if value else ""
            out["status"] = "waiting" if word in ("waiting", "blocked", "stuck") else "done"
        elif name == "needs":
            kind = _kind(value.split()[0] if value else "")
            if kind:
                out["kind"] = kind
            elif value.lower().startswith(("nothing", "none", "review")):
                # A review is nothing asked of the person (fr_5404edbbea30).
                out["kind"] = ""
        elif name == "ask" and value:
            out["ask"] = _words(value, 400)
        elif name == "options" and value:
            out["options"] = _options([o for o in value.split("|")])
        elif name == RESULT_STEPS.lower():
            break
    steps_at = re.search(rf"^\W*{RESULT_STEPS}\W*:\s*$", text[at:], re.M | re.I)
    if steps_at:
        lines = []
        for line in text[at + steps_at.end():].splitlines():
            if re.match(r"^\s*(?:\d{1,2}[.)]|[-*\u2022])\s+\S", line):
                lines.append(line)
            elif line.strip() and lines:
                break
        said = _your_steps(lines)
        if said:
            out["your_steps"] = [x["text"] for x in said]
    return out


def run_finished(step, final: str, *, ok: bool = True, why: str = "") -> dict:
    """A step's background run has ended: what it made is the step's, and the
    step says what now needs the person. Returns {"status", "needs", "result"}:
    "done" when the step is now complete, "yours" when Rouh's part is done and
    a decision or action of the person's is left, "waiting" when the run
    stopped, and "complete" when the person had already marked it so.

    Its part done, with a page or file in the step's folder to show for it,
    is the step complete, unless the run said a decision or an action is left
    for the person (`ROUH_DONE`); nothing waits on them to look it over
    (fr_5404edbbea30). A run that could not finish, made nothing, or could not
    tell whether it worked leaves the step waiting on the person with the
    reason, so the stream says it is stuck rather than that Rouh is on it."""
    said = read_step_result(final) if ok else {}
    result = result_of(step)
    meta = _meta(_folder(step) or Path("/-"))
    block = meta.get("goal_step") if isinstance(meta.get("goal_step"), dict) else {}
    theirs = block.get("worded_by") == "person" or block.get("asked_by") == "person"
    if is_complete(meta) and block.get("done_by") == "person":
        # Petar, 28 September 2026: "i keep marking it as completed, and it
        # keeps unmarking itself." He pressed Mark as complete at 12:59 while
        # step 67-01's run was still going, and when it ended at 13:01 it
        # turned the step back into Rouh's part done, waiting on him. Only the
        # person says a step is complete, and only the person takes it back
        # (Reopen): a run that ends after that leaves the step as it is, and
        # what it made is still the step's, on its page.
        change_step(step, run={})
        return {"status": "complete", "needs": "", "result": result}
    if ok and result and said.get("status") != "waiting":
        fields: dict = {}
        if not theirs:
            if said.get("kind"):
                fields["kind"] = said["kind"]
            if said.get("ask"):
                fields["ask"] = said["ask"]
            if said.get("options"):
                fields["options"] = said["options"]
        if said.get("your_steps"):
            # His part, step by step: instructions, never what he wrote.
            fields["your_steps"] = said["your_steps"]
        left = _left_for_person(block, said)
        change_step(step, status="done", left=left, run={}, **fields)
        return {"status": "yours" if left else "done", "needs": left, "result": result}
    if not ok:
        left = f"Rouh's run on this step could not finish: {why or 'it did not say why'}."
    elif not result:
        left = ("Rouh's run on this step ended without an explainer page or anything else "
                "in the step's folder" + (f": {said['ask']}" if said.get("ask") else "."))
    else:
        left = said.get("ask") or "Rouh's run stopped on this and needs you to unblock it."
    change_step(step, status="waiting", stuck=left, run={})
    return {"status": "waiting", "needs": left, "result": result}


def _left_for_person(block: dict, said: dict) -> str:
    """What a step's finished run leaves for the person, or "" when the step is
    complete: a decision or an action the run said is theirs (`read_step_result`),
    or the one they wrote into the step themselves and have not answered yet.
    A run that wrote no result lines is judged by the step: a step of Rouh's
    alone asks nothing, one with a decision or action in it asks that."""
    kind = said["kind"] if "kind" in said else (
        "" if block.get("who") == "rouh" else _kind(block.get("kind")))
    if kind in KINDS:
        return said.get("ask") or _words(block.get("ask"), 400) or {
            "decision": "Make the decision this step is for.",
            "action": "Do what is left of this step."}[kind]
    theirs = _kind(block.get("kind"))
    if (block.get("asked_by") == "person" and theirs and block.get("ask")
            and not block.get(CHOICE) and not block.get(NOTE)):
        return _words(block["ask"], 400)
    return ""


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `goals` and its modules load in either order.
from .goals import CHOICE, EXPLAINER, KINDS, NOTE, _folder, _meta, _words  # noqa: E402
from .goals_results import result_of  # noqa: E402
from .goals_steps import _kind, _options, _your_steps, change_step, is_complete  # noqa: E402
from .goals_views import lane_of  # noqa: E402
