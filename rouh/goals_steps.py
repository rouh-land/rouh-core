"""One step of a goal's plan: what its `goal_step` block holds, and changing it.

Who does a step and what that is called, what it asks of the person (its kind,
its options, their part as steps to tick), whether it is complete, and
`change_step`, which every change of a step goes through, with `step_state` and
`put_back` for a run that never started.

`goals` imports this module at its bottom, so callers keep reaching what they
use as `goals.<name>`.
"""
from __future__ import annotations

import re
import time

from . import owner


def held_who(value) -> str:
    """Who does a step, as a step's block or a view holds it: "petar", written before
    20 October 2026, is "owner" (`owner.word`); nothing is the owner."""
    said = str(value or "").strip()
    if not said or said.lower() in owner.LEGACY:
        return OWNER
    return said


def _owner_names() -> tuple[str, ...]:
    """The owner's own names, lower case, as a model may write them for who."""
    try:
        found = owner.resolve()
    except Exception:  # noqa: BLE001 - the words "owner" and "the person" still work
        return ()
    if found is None:
        return ()
    return tuple(n.lower() for n in (found.name, found.full_name) if n)


def _who(value) -> str:
    said = _one_line(value, 60)
    low = said.lower()
    if low in ("rouh", "ai", "assistant", "jarvis", "you (rouh)", "me"):
        return "rouh"
    if low in (OWNER, "the owner", "petar", "person", "the person", "user", "you", "him", "her",
               "them") or (low and low in _owner_names()):
        return OWNER
    if low in ("together", "both", "owner and rouh", "rouh and owner", "petar and rouh",
               "rouh and petar", "the person and rouh", "rouh and the person"):
        return "together"
    if low in ("quest", "the quest", "rouh's quest", "rouh’s quest", "its quest"):
        return QUEST
    return said or OWNER


def who_words(who: str) -> str:
    return WHO.get(who, who or "You")


def who_means(who: str) -> str:
    return WHO_MEANS.get(held_who(who), f"{who} does this one, not you or Rouh. Mark it "
                                        "complete when it is.")


def _step_block(spec: dict) -> dict:
    who, prep = _who(spec.get("who")), _words(spec.get("prep"))
    if who == OWNER and prep:
        # Rouh has a part in it now: getting it ready. Together is the step
        # whose part Rouh does by itself, then says what is left for him.
        who = "together"
    return {"who": who,
            "prep": prep,
            "how": _words(spec.get("how")),
            "challenge": _words(spec.get("challenge")),
            "solution": _words(spec.get("solution")),
            "outcome": _words(spec.get("outcome")),
            "kind": _kind(spec.get("kind")),
            "ask": _words(spec.get("ask"), 400),
            "options": _options(spec.get("options")),
            "where": _one_line(spec.get("where"), 400),
            YOUR_STEPS: _your_steps(spec.get("your_steps")),
            "run": {}}


def _your_steps(value, was=()) -> list[dict]:
    """The person's steps, each {"text", "done"}: a list of lines, or lines of
    words, numbered or not. A step whose words are the same as one already
    there keeps its tick, so rewording the others never unticks it."""
    if isinstance(value, str):
        value = value.splitlines()
    if not isinstance(value, (list, tuple)):
        return []
    ticked = {_step_key(x.get("text")) for x in (was or ())
              if isinstance(x, dict) and x.get("done")}
    out = []
    for item in value:
        said = item.get("text") if isinstance(item, dict) else item
        said = re.sub(r"^\s*(?:[-*\u2022]|\d{1,2}[.)])\s+", "", str(said or ""))
        said = _one_line(said, MAX_YOUR_STEP)
        if said:
            out.append({"text": said, "done": _step_key(said) in ticked
                        or (isinstance(item, dict) and bool(item.get("done")))})
    return out[:MAX_YOUR_STEPS]


def _step_key(text) -> str:
    return " ".join(str(text or "").lower().split())


def tick_your_step(step, index: int, text: str, done: bool) -> list[dict]:
    """One of the person's steps ticked, or unticked, on the How to do it page.

    `text` is the step as the page drew it: if the list was rewritten since,
    the tick is refused rather than landing on another step."""
    folder = _folder(step)
    if folder is None:
        raise Refused("That step has no folder to keep it in.")
    meta = _meta(folder)
    block = meta.get("goal_step") if isinstance(meta.get("goal_step"), dict) else {}
    items = _your_steps(block.get(YOUR_STEPS))
    if not 0 <= index < len(items) or _step_key(items[index]["text"]) != _step_key(text):
        raise Refused("The steps have changed since this page was drawn. Open it again.")
    items[index]["done"] = bool(done)
    block[YOUR_STEPS] = items
    meta["goal_step"] = block
    _write_meta(folder, meta)
    return items


def _kind(value) -> str:
    said = str(value or "").strip().lower()
    # "review" and "check" were a kind until 4 October 2026, and ask nothing now.
    return said if said in KINDS else {"choose": "decision", "choice": "decision",
                                       "decide": "decision", "do": "action"}.get(said, "")


def _options(value) -> list[str]:
    """A decision's options, one line each: a list, or lines of words."""
    if isinstance(value, str):
        value = value.splitlines()
    if not isinstance(value, (list, tuple)):
        return []
    out = [_one_line(o, 200) for o in value]
    return [o for o in out if o][:MAX_OPTIONS]


#: Who said a step is complete, in its `goal_step` block as `done_by`: the
#: person, or Rouh when its part was the whole of the step (fr_5404edbbea30).
DONE_BY = ("person", "rouh")


def is_complete(meta: dict) -> bool:
    """Done, and said so by the person or by Rouh. A step Rouh marked done
    before 27 September 2026 has no `done_by`, and is complete unless it is
    hollow (`view`); `settle` gives it one."""
    block = meta.get("goal_step") if isinstance(meta.get("goal_step"), dict) else {}
    return meta.get("status") == "done" and block.get("done_by") in DONE_BY


def change_step(step, *, title=None, status=None, who=None, how=None, challenge=None,
                solution=None, outcome=None, left=None, run=None, where=None,
                kind=None, ask=None, options=None, prep=None, job=None, stuck=None,
                note=None, choice=None, your_steps=None, by_person: bool = False) -> dict:
    """Change one step. Returns its block as it now is.

    `by_person` is the person on the page: their own wording (`WORDING`), which
    marks the step theirs and Rouh is told to follow it (`brief_for_step`), or their
    Mark complete. Done from Rouh is the step complete, unless `left` says a
    decision or an action only the person can take: then it is Rouh's part
    done, and the step waits on them for that (`ROUH_DONE`).
    """
    folder = _folder(step)
    meta = _meta(folder)
    block = meta.get("goal_step") if isinstance(meta.get("goal_step"), dict) else {}
    if status is not None:
        status = STATUS_WORDS.get(str(status).strip().lower(), str(status).strip().lower())
        if status not in STATUSES:
            raise Refused(f"status is one of {', '.join(STATUSES)}.")
        block.pop("done_by", None)
        block.pop(ROUH_DONE, None)
        block.pop("stuck", None)
        if status == "done" and by_person:
            block["done_by"] = "person"
        elif status == "done" and _words(left):
            status = "waiting"
            block[ROUH_DONE] = {"at": int(time.time()), "left": _words(left)}
        elif status == "done":
            block["done_by"] = "rouh"
        meta["status"] = status
        if status in ("done", "waiting") and (block.get("run") or {}).get("mode") == "now":
            block["run"] = {}
        _store().update_task(step.id, status=status)
    if who is not None:
        block["who"] = _who(who)
    for key, value in (("how", how), ("challenge", challenge), ("solution", solution),
                       ("outcome", outcome), ("prep", prep)):
        if value is not None:
            block[key] = _words(value)
    if where is not None:
        block["where"] = _one_line(where, 400)
    if kind is not None:
        block["kind"] = _kind(kind)
    if options is not None:
        block["options"] = _options(options)
    if your_steps is not None:
        # Written again, the steps whose words did not change stay ticked.
        block[YOUR_STEPS] = _your_steps(your_steps, block.get(YOUR_STEPS) or ())
    if ask is not None:
        ask = _words(ask, 400)
        if by_person and ask and ask != block.get("ask"):
            block["asked_by"] = "person"
        elif not ask:
            block.pop("asked_by", None)
        block["ask"] = ask
    if run is not None:
        block["run"] = run
    if job is not None:
        block[JOB] = job
    # What the person wrote on the step's How to do it page, and the option
    # they picked; empty takes it off.
    for key, value in ((NOTE, note), (CHOICE, choice)):
        if value is not None:
            said = _words(value, MAX_NOTE if key == NOTE else 400)
            if said:
                block[key] = said
            else:
                block.pop(key, None)
    if stuck:
        # Why Rouh's run stopped on it, for as long as it waits (`run_finished`).
        block["stuck"] = _words(stuck, 600)
    if by_person and any(v is not None for v in (title, how, challenge, solution, kind, ask,
                                                 options, outcome)):
        block["worded_by"] = "person"
    meta["goal_step"] = block
    _write_meta(folder, meta)
    if title is not None and _one_line(title, 160):
        _store().update_task(step.id, title=_one_line(title, 160))
    return block


def _step_status(meta: dict) -> str:
    """A step's status as its plan reads it. A step is always work somebody does, so one with none is to do
    (`rouh/content.py`: everything else may have no status at all)."""
    said = str(meta.get("status") or "")
    return "not-started" if said in ("", "none") else said


def step_state(step) -> tuple[str, dict]:
    """A step's status and its block as they are, for `put_back`."""
    import copy

    meta = _meta(_folder(step))
    block = meta.get("goal_step") if isinstance(meta.get("goal_step"), dict) else {}
    return _step_status(meta), copy.deepcopy(block)


def put_back(step, was: tuple[str, dict]) -> None:
    """A step as it stood before a run that never started (`timekeeper.do_step`)."""
    status, block = was
    folder = _folder(step)
    meta = _meta(folder)
    meta["status"] = status
    block["run"] = {}
    meta["goal_step"] = block
    _store().update_task(step.id, status=status)
    _write_meta(folder, meta)


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `goals` and its modules load in either order.
from .goals import (  # noqa: E402
    CHOICE, JOB, KINDS, MAX_NOTE, MAX_OPTIONS, MAX_YOUR_STEP, MAX_YOUR_STEPS, NOTE, OWNER, QUEST,
    ROUH_DONE, STATUSES, STATUS_WORDS, WHO, WHO_MEANS, YOUR_STEPS, Refused, _folder, _meta,
    _one_line, _store, _words, _write_meta)
