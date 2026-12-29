"""A goal in words for Rouh: in a line, its plan as lines, and whole.

`block` is the part of the system prompt that says the person's goals. All of it
is written from what `view` gives (`rouh/goals_views.py`).

`goals` imports this module at its bottom, so callers keep reaching what they
use as `goals.<name>`.
"""
from __future__ import annotations


def line_for_model(v: dict) -> str:
    return (f'Task {v["number"]} "{v["title"]}" - '
            + ("understanding it, asking the person" if v["stage"] == "understanding"
               else v["progress_words"])
            + (f', due {v["deadline"]}' if v.get("deadline") else "")
            + (", PAUSED by the person" if v.get("paused") else ""))


def plan_text(v: dict) -> str:
    """The plan as lines, for Rouh to read."""
    lines = []

    def put(s: dict, indent: str) -> None:
        if s["hollow"]:
            state = "marked done with nothing made - do it again"
        elif s["rouh_done"]:
            state = ("your part done, waiting on the person's decision or action"
                     + (f" ({s['left']})" if s["left"] else ""))
        elif s["status"] == "done":
            state = ("complete, the person said so" if s.get("done_by") == "person"
                     else "complete, you did it")
        else:
            state = s["status"]
        bits = [f'{indent}{s["n"]} [id {s["id"]}] {s["title"]} - {state}, '
                f'{WHO_FOR_MODEL.get(s["who"], "done by " + s["who_words"])}']
        if s["how"]:
            bits.append(f"how: {s['how']}")
        if s.get("prep"):
            bits.append(f"what you prepare for the person first: {s['prep']}")
        if s["challenge"]:
            bits.append(f"hard part: {s['challenge']}")
        if s["solution"]:
            bits.append(f"what to do about it: {s['solution']}")
        if s.get("kind"):
            bits.append(f"asks the person for: {s['kind']}")
        if s.get("ask"):
            bits.append(("the person wrote what it asks of them: " if s.get("ask_yours")
                         else "what it asks of the person: ") + s["ask"])
        if s.get("options"):
            bits.append("options: " + " | ".join(s["options"]))
        if s.get("your_steps"):
            ticked = sum(1 for x in s["your_steps"] if x["done"])
            bits.append(f"the person's steps ({ticked} of {len(s['your_steps'])} ticked): "
                        + " | ".join(("[x] " if x["done"] else "[ ] ") + x["text"]
                                     for x in s["your_steps"]))
        if s["outcome"]:
            bits.append(f"complete when: {s['outcome']}")
        if s.get("where"):
            bits.append(f"where: {s['where']}")
        if s.get("choice"):
            bits.append((f"the person chose: {s['choice']}"
                         if s["choice"] in (s.get("options") or [s["choice"]]) else
                         f"the person chose none of the options, and wants instead: {s['choice']}"))
        if s.get("note"):
            bits.append(f"the person wrote on it: {s['note']}")
        if s["run"]:
            bits.append(s["run"]["words"])
        if s.get("yours"):
            bits.append("worded by the person")
        lines.append("; ".join(bits))
        for p in s["parts"]:
            put(p, indent + "  ")

    by_id = {s["id"]: s for s in v["steps"]}
    lanes = v.get("streams") or []
    if len(lanes) > 1:
        # Said as streams once there is more than one: which steps follow one
        # another, and which go on at the same time.
        for lane in lanes:
            lines.append(f'Stream "{lane["name"]}" ({lane["words"].lower()}):')
            for ident in lane["steps"]:
                if ident in by_id:
                    put(by_id[ident], "  - ")
        return "\n".join(lines)
    for s in v["steps"]:
        put(s, "- ")
    return "\n".join(lines)


def detail_for_model(v: dict) -> str:
    """A goal whole: what the person wrote, why it needs help, and its plan."""
    out = [f'Goal: task {v["number"]} "{v["title"]}" ({v["stage"]})'
           + (f', due {v["deadline"]} ({v["deadline_left"]})' if v.get("deadline") else
              ", no deadline") + ".",
           "What the person wrote about it:\n" + (v["about"][:6000] or "(nothing)")]
    if v["why"]:
        out.append("Why it needs help: " + v["why"])
    if v.get("direction"):
        out.append("The person redirected it, and this comes before anything in the plan it "
                   "contradicts: " + v["direction"])
    if v.get("paused"):
        out.append("The person has PAUSED this goal from its page. Start no step and no "
                   "stream (goal_step run now is refused); you may still talk it over and "
                   "change the plan. Only the person resumes it, from the goal's page.")
    st = v.get("standing") or {}
    if st.get("next"):
        out.append(f"Where it stands: {st['words']}. Next: {st['next']}")
    out.append("The plan:\n" + plan_text(v) if v["steps"] else "No plan yet.")
    return "\n\n".join(out)


def block(chat_id: str = "") -> str:
    """For the part of the system prompt that changes every turn.

    The goals in a line each, and the whole of the one this chat is about.
    """
    try:
        # Without who decides for each: nothing below says it, and reading it was
        # most of the five seconds every turn spent here before its first request,
        # on the loop every tab waits on (23 October 2026).
        views = listing(delegates=False)
    except Exception:
        log.exception("the goals could not be read")
        return ""
    if not views:
        return ""
    lines = "\n".join("- " + line_for_model(v) for v in views[:8])
    said = ("The person's goals (tasks tagged Goal; the plan is their steps, change a "
            "step with goal_step):\n" + lines)
    here = goal_of_chat(chat_id)
    if here is not None:
        v = next((x for x in views if x["id"] == here.id), None)
        if v is not None:
            said += ("\n\nThis conversation is the goal's own, and its only chat. Its "
                     "steps are not done here: each one you take up runs in the background "
                     "(goal_step with run now), its streams side by side, and a short line "
                     "lands here when one finishes. " + detail_for_model(v))
    return said


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `goals` and its modules load in either order.
from .goals import WHO_FOR_MODEL, log  # noqa: E402
from .goals_finding import goal_of_chat  # noqa: E402
from .goals_views import listing  # noqa: E402
