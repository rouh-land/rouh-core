"""Writing a goal's plan: its steps and their parts made as subtasks, checked first.

`plan` makes them, `plan_problems` says what is wrong with a plan before
anything is made, and `plan_notes` what Rouh is asked to look at again after.

`goals` imports this module at its bottom, so callers keep reaching what they
use as `goals.<name>`.
"""
from __future__ import annotations


def plan(goal, *, why: str = "", steps=(), add: bool = False) -> list:
    """Write the plan as subtasks, and their parts as sub-subtasks.

    A goal that already has a plan is only added to with `add`, never written
    over: a step is a folder that may hold work by now, and a second plan on
    top of the first would be two plans. Returns the rows made, in order.
    """
    from . import objecttree

    if not isinstance(steps, (list, tuple)) or not steps:
        raise Refused("A plan needs steps: give them in order.")
    if len(steps) > MAX_STEPS:
        raise Refused(f"At most {MAX_STEPS} steps; put the rest inside them as parts.")
    if _parts(goal.id) and not add:
        raise Refused("This goal has a plan already. Change its steps with goal_step, or "
                      "pass add to put more steps after them.")
    wrong = plan_problems(steps)
    if wrong:
        raise Refused("Fix these and write the plan again. " + " ".join(wrong))
    root, st = goals._root(), _store()
    made = []
    # Each top-level step and the stream Rouh put it in, in order.
    placed: list[tuple[str, str]] = []

    def one(owner_id: str, spec, depth: int) -> None:
        if not isinstance(spec, dict):
            spec = {"title": spec}
        title = _one_line(spec.get("title"), 160)
        if not title:
            raise Refused("Every step needs a title.")
        row = objecttree.create(root, st, type="task", title=title, owner=owner_id)
        task = st.get_task(row["id"])
        folder = _folder(task)
        meta = _meta(folder)
        meta["status"] = "not-started"
        meta["goal_step"] = _step_block(spec)
        _write_meta(folder, meta)
        made.append(task)
        if depth == 1:
            placed.append((task.id, _one_line(spec.get("stream"), MAX_STREAM_NAME)))
        inner = spec.get("steps") or spec.get("parts") or ()
        if depth < 2 and isinstance(inner, (list, tuple)):
            for part in list(inner)[:MAX_PARTS]:
                one(task.id, part, depth + 1)

    for spec in steps:
        one(goal.id, spec, 1)
    folder = _folder(goal)
    meta = _meta(folder)
    block = meta.get("goal") if isinstance(meta.get("goal"), dict) else {}
    block["stage"] = "planned"
    if why:
        block["why"] = _words(why)
    saved = _saved_streams(block)
    if saved or any(name for _i, name in placed):
        block[STREAMS] = _placed_in(saved, placed)
    # A plan with no streams named is split by Rouh straight after, in the
    # same tool call (`unsplit`, `split`), so a goal never reaches its page
    # as one stream waiting for somebody to split it.
    meta["goal"] = block
    if meta.get("status") in (None, "", "none", "not-started"):
        meta["status"] = "in-progress"
    _write_meta(folder, meta)
    return made


# Petar, 27 September 2026, of goal 67's plan, where one step was
# "Research purpose-built tools and choose a pilot": "after research for tools
# (3) I need to make a decision - which tool are we going to use. those are two
# steps. I am guessing there is also implementation in the form of signup,
# settings, api etc. also - even if there a task for me, Rouh should have done
# prep work for me to support me." So a plan is checked as it is written
# (`plan_problems`, `plan_notes`): a decision step is the person's, so the research
# behind it is a step of its own before it; every step that asks something of
# the person says in `prep` what Rouh gets ready for it first, and Rouh does
# that part by itself (a person's step with prep is the two of them together);
# and a choice nothing after it carries out is pointed out, because choosing a
# tool or a supplier is followed by setting it up.
#
# Petar, 18 October 2026, when his decisions list flooded: a decision step is
# planned for him only when the goal truly cannot go on without his choice -
# money, sending or publishing in his name, something that cannot be undone,
# or what only he knows. Every other choice is Rouh's: its research step ends
# with its recommendation and the plan goes on with it. So research and
# choosing are no longer always two steps, and every decision step he is given
# still passes the gate in front of the decisions (`rouh/decision_gate.py`).

def _spec(spec) -> dict:
    return spec if isinstance(spec, dict) else {"title": spec}


def _inner(spec: dict) -> list:
    inner = spec.get("steps") or spec.get("parts") or ()
    return list(inner)[:MAX_PARTS] if isinstance(inner, (list, tuple)) else []


def plan_problems(steps) -> list[str]:
    """What is wrong with a plan's steps, as sentences to Rouh, or [].

    Two things are refused (see `KINDS`): a decision given to Rouh, which asks
    nothing of the person and so is no decision step, and a step that asks
    something of the person with nothing Rouh gets ready for it. A part needs
    no prep of its own when its step has one: that covers its parts."""
    out = []

    def check(spec, place: str, covered: bool) -> None:
        spec = _spec(spec)
        title = _one_line(spec.get("title"), 160) or "(no title)"
        who, kind = _who(spec.get("who")), _kind(spec.get("kind"))
        prep = _words(spec.get("prep"))
        if kind == "decision" and who in ("rouh", QUEST):
            out.append(f"Step {place} “{title}” is a decision given to you, and a step of "
                       "yours asks nothing of the person: leave kind out. When you can "
                       "choose, the step ends with your recommendation written on its page "
                       "and the plan goes on with it. Only when the goal truly cannot go on "
                       "without their choice - it spends money, sends or publishes in their "
                       "name, cannot be undone, or needs something only they know - is it "
                       "the person's decision (who owner, kind decision, ask saying what is "
                       "decided, prep saying the brief you put in front of them: the options "
                       "side by side and your recommendation), with your research a step "
                       "before it.")
        elif who not in ("rouh", QUEST) and not prep and not covered:
            out.append(f"Step {place} “{title}” asks something of "
                       f"{'the person' if who in (OWNER, 'together') else who} with "
                       "nothing prepared for it. Say in prep what you get ready first, "
                       "so it is never handed over cold: a brief, a checklist, a draft, "
                       "the form filled in as far as you can, the settings to choose.")
        for i, part in enumerate(_inner(spec), 1):
            check(part, f"{place}.{i}", covered or bool(prep))

    for i, spec in enumerate(steps or (), 1):
        check(spec, str(i), False)
    return out


def plan_notes(steps) -> list[str]:
    """What Rouh is asked to look at again in a plan it has just written.

    Not refused, because only Rouh can tell: the last step is a choice, and
    nothing after it carries the choice out. Choosing a tool, a service or a
    supplier is followed by taking it on - an account, its settings, connecting
    it, and checking it works - and those are steps too."""
    steps = [_spec(s) for s in steps or ()]
    if not steps:
        return []
    last = steps[-1]
    inner = _inner(last)
    if _kind((_spec(inner[-1]) if inner else last).get("kind")) != "decision":
        return []
    return [f"The plan ends on a choice, step {len(steps)} “{_one_line(last.get('title'), 160)}”, "
            "and nothing after it carries the choice out. If choosing means taking "
            "something on - a tool, a service, a supplier - add the steps that set it "
            "up with plan_goal and add: signing up or opening the account, the settings "
            "or configuration, connecting it (API access, keys, permissions), and "
            "checking it really works, each with what you prepare for the person first."]


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `goals` and its modules load in either order.
# `_root` is read off `goals` each time, so whoever puts another there is heard here.
from . import goals  # noqa: E402
from .goals import (  # noqa: E402
    MAX_PARTS, MAX_STEPS, MAX_STREAM_NAME, OWNER, QUEST, STREAMS, Refused, _folder, _meta,
    _one_line, _store, _words, _write_meta)
from .goals_finding import _parts  # noqa: E402
from .goals_steps import _kind, _step_block, _who  # noqa: E402
from .goals_streams import _placed_in, _saved_streams  # noqa: E402
