"""A goal as its page draws it, and the list of them.

`view` is one goal with its streams and steps, worked out from the rows and their
metas; `listing` is every goal, and `counts` how many. The rest is what `view`
says of each part: where the goal and each stream stand, what a step needs from
the person, how far Rouh's part and theirs are, and what has been made for it.

`goals` imports this module at its bottom, so callers keep reaching what they
use as `goals.<name>`.
"""
from __future__ import annotations

from pathlib import Path


def _about(folder: Path) -> str:
    try:
        text = (folder / ABOUT_FILE).read_text(encoding="utf-8")
    except OSError:
        return ""
    # The file's own heading and the line under it are the file's, not his words.
    parts = text.split("\n\n", 2)
    return parts[2].strip() if len(parts) == 3 and parts[0].startswith("# ") else text.strip()


def _run_view(run: dict, places: dict, titles: dict, reminders_by_id: dict) -> dict:
    from . import clock, reminders

    mode = (run or {}).get("mode") or ""
    if mode == "at":
        row = reminders_by_id.get(run.get("reminder"))
        when = clock.moment(row.next_at) if row is not None and row.next_at else None
        if row is None or row.state == "done" or when is None:
            return {}
        return {"mode": "at", "reminder": row.id, "at": row.next_at,
                "words": "Rouh does it " + reminders.spoken(when)}
    if mode == "after":
        after = run.get("after") or ""
        if after not in titles:
            return {}
        return {"mode": "after", "after": after,
                "words": f"Rouh does it once step {places.get(after, '')} "
                         f"“{titles[after]}” is complete"}
    if mode == "now":
        return {"mode": "now", "job": run.get("job") or "",
                "words": "Rouh is working on it in the background"}
    return {}


def view(goal, *, reminders_by_id: dict | None = None, delegates: bool = True,
         delegates_of: dict | None = None) -> dict:
    """One goal as the page draws it and as `goals` tells Rouh.

    `delegates` False leaves out who decides for it (`_delegates`), the dearest part
    by far, for a reader that never says it: the system prompt (`block`). `delegates_of` is
    that, already read for every goal of a listing (`delegation.on_work_many`)."""
    from . import pages

    folder = _folder(goal) or Path("/-")
    meta = _meta(folder)
    block = meta.get("goal") if isinstance(meta.get("goal"), dict) else {}
    everything = _all_steps(goal)
    # The plan in the order of its streams: the first stream's steps, then the
    # next one's, each step with its parts behind it.
    streams = streams_of(block, [r.id for r, _m, d in everything if d == 1])
    groups: dict[str, list] = {}
    current = None
    for entry in everything:
        if entry[2] == 1:
            current = groups.setdefault(entry[0].id, [])
        if current is not None:
            current.append(entry)
    stream_of = {i: one["id"] for one in streams for i in one["steps"]}
    everything = [e for one in streams for i in one["steps"] for e in groups.get(i, [])]
    titles = {r.id: r.title for r, _m, _d in everything}
    # Its place in the plan, "2" or "2.1": what the page and Rouh call a step.
    # The folder's own number is no use for that, because a part of a step is
    # numbered inside the task like a step is ("67-01" twice).
    places: dict[str, str] = {}
    top_n = part_n = 0
    for row, _m, depth in everything:
        if depth == 1:
            top_n, part_n = top_n + 1, 0
            places[row.id] = str(top_n)
        else:
            part_n += 1
            places[row.id] = f"{top_n}.{part_n}"
    reminders_by_id = reminders_by_id or {}

    def step_view(row, m, depth) -> dict:
        b = m.get("goal_step") if isinstance(m.get("goal_step"), dict) else {}
        status = _step_status(m)
        result = result_of(row)
        rouh_done = b.get(ROUH_DONE) if isinstance(b.get(ROUH_DONE), dict) else None
        # A step Rouh does that says done with nothing to show for it, which
        # the page does not call done: Rouh does it again.
        hollow = (status == "done" and not is_complete(m) and b.get("who") == "rouh"
                  and not result)
        # Done is complete, whoever said so: a step Rouh marked done before
        # `done_by` was kept is Rouh's, unless it is hollow (fr_5404edbbea30).
        done_by = ((b.get("done_by") if b.get("done_by") in DONE_BY else "rouh")
                   if status == "done" and not hollow else "")
        if status != "waiting":
            rouh_done = None
        return {"id": row.id, "n": places[row.id], "title": row.title, "depth": depth,
                "folder": row.folder or "",
                "status": status if status in STATUSES else "in-progress",
                # What it made.
                "result": result, "hollow": hollow,
                "rouh_done": rouh_done is not None,
                # Who said it is complete: the person, or Rouh (`DONE_BY`).
                "done_by": done_by,
                "left": (b.get("ask") if b.get("asked_by") == "person" and b.get("ask")
                         else (rouh_done or {}).get("left") or ""),
                "outcome": b.get("outcome") or "",
                "stuck": (b.get("stuck") or "") if status == "waiting" and rouh_done is None
                         else "",
                "kind": b.get("kind") if b.get("kind") in KINDS else "",
                "ask": b.get("ask") or "",
                "options": _options(b.get("options")),
                # He wrote what the step asks of him: that is what it asks,
                # whatever Rouh said was left when it did its part.
                "ask_yours": b.get("asked_by") == "person" and bool(b.get("ask")),
                "who": held_who(b.get("who")), "who_words": who_words(held_who(b.get("who"))),
                "who_means": who_means(held_who(b.get("who"))),
                "how": b.get("how") or "", "challenge": b.get("challenge") or "",
                "solution": b.get("solution") or "",
                # What Rouh gets ready before the person's part.
                "prep": b.get("prep") or "",
                "where": b.get("where") or "",
                "yours": b.get("worded_by") == "person",
                "run": _run_view(b.get("run") or {}, places, titles, reminders_by_id),
                "page": pages.url_for("_task/" + row.folder) + "/" if row.folder else "",
                "stream": stream_of.get(row.id, ""),
                # The background run last started on it (`JOB`).
                "job": str((b.get(JOB) or {}).get("id") or "") if isinstance(b.get(JOB), dict)
                       else "",
                "prepared": _prepared(row, result),
                "explainer": explainer_href(row),
                # His own page for the step: what to do, inputs, Mark as complete.
                "yours_page": yours_href(row),
                "note": b.get(NOTE) or "",
                "choice": b.get(CHOICE) or "",
                # His part as steps to tick, and how many are ticked.
                "your_steps": _your_steps(b.get(YOUR_STEPS)),
                "parts": []}

    top: list[dict] = []
    by_id: dict[str, dict] = {}
    for row, m, depth in everything:
        v = step_view(row, m, depth)
        by_id[row.id] = v
        owner = _owner_of(row.id)
        if depth == 1 or not owner or owner[1] not in by_id:
            top.append(v)
        else:
            by_id[owner[1]]["parts"].append(v)
    flat = list(by_id.values())
    for v in flat:
        v["needs"] = needs_of(v)
        v["rouh_state"], v["your_state"] = part_states(v)
        v["your_words"] = your_words(v)
        if not v["your_state"]:
            # Nothing is asked of him in it, so there is no page of his part.
            v["yours_page"] = ""
    lanes = [stream_view(one, [by_id[i] for i in one["steps"] if i in by_id])
             for one in streams]
    paused = block.get(PAUSED) if isinstance(block.get(PAUSED), dict) else None
    for lane in lanes:
        head = by_id.get(lane["head"])
        # What Let Rouh go starts (`timekeeper.start_streams`): nothing while
        # the person has the goal paused.
        lane["startable"] = (paused is None and head is not None
                             and can_start(head, again=True))
        if paused is not None and lane["state"] in ("rouh", "set"):
            # Held: nothing of it starts until the person resumes the goal.
            lane["words"] = "Paused · " + lane["words"]
    done = sum(1 for v in flat if v["status"] == "done" and not v["hollow"])
    # A step under way is said apart from the done ones, so the count never
    # reads as more finished than the plan is (fr_589e6cd54be7).
    going = sum(1 for v in flat if v["status"] == "in-progress")
    yours = sum(1 for v in flat if v["rouh_done"])
    stage = block.get("stage") if block.get("stage") in STAGES else "understanding"
    challenges = sum(1 for v in flat if v["challenge"])
    deadline = str(block.get("deadline") or "")
    due, due_left = deadline_words(deadline)
    direction = block.get(DIRECTION) if isinstance(block.get(DIRECTION), dict) else {}
    return {
        "id": goal.id, "number": goal.number, "title": goal.title, "folder": goal.folder,
        "address": page_address(goal), "task_address": "/task/" + goal.folder,
        "stage": stage, "streams": lanes,
        "waiting_streams": sum(1 for lane in lanes if lane["state"] == "you"),
        "status": _step_status(meta),
        "about": _about(folder), "why": block.get("why") or "",
        "chat": block.get("chat") or "", "created_at": block.get("created_at") or 0,
        "steps": top, "count": len(flat), "done": done, "challenges": challenges,
        "rouh_can": sum(1 for v in flat if (v["who"] == "rouh" and not v["rouh_done"]
                                            and (v["status"] != "done" or v["hollow"]))
                        or preparing(v)),
        "going": going, "waiting_you": yours,
        # For the page's counts (`goalpage.js`): waiting on
        # something other than the person, and steps that are theirs to do
        # and not yet waiting on them to mark complete.
        "waiting": sum(1 for v in flat if v["status"] == "waiting" and not v["rouh_done"]),
        "yours": sum(1 for v in flat if v["who"] in (OWNER, "together")
                     and v["status"] != "done" and not v["rouh_done"]),
        "deadline": deadline if due else "", "deadline_words": due,
        "deadline_left": due_left,
        "progress_words": (f"{done} of {len(flat)} steps complete"
                           + (f", {going} under way" if going else "")
                           + (f", {yours} waiting on you" if yours else "") if flat else
                           "Rouh is asking you about it" if stage == "understanding"
                           else "No steps yet"),
        "paused": paused is not None, "paused_at": (paused or {}).get("at") or 0,
        "direction": str(direction.get("text") or ""),
        "direction_at": direction.get("at") or 0,
        "standing": standing(stage, lanes, by_id, paused=paused is not None,
                             done=done, count=len(flat)),
        "boundaries": [dict(b) for b in BOUNDARIES],
        # Who decides for it by the person's grant, and what they did (`rouh/delegation.py`).
        "delegates": ((delegates_of[goal.id] if delegates_of is not None
                       and goal.id in delegates_of else _delegates(goal.id))
                      if delegates else {"deciders": [], "acts": []}),
    }


def _delegates(goal_id: str) -> dict:
    from . import delegation

    try:
        return delegation.on_work_any(goal_id=goal_id)
    except Exception:
        log.exception("who decides for goal %s could not be read", goal_id)
        return {"deciders": [], "acts": []}


def standing(stage: str, lanes: list[dict], by_id: dict, *, paused: bool, done: int,
             count: int) -> dict:
    """Where the goal stands, in one place: the page's Where it stands and Rouh's line.

    {"state", "words", "next", "decision"}: the state in a word or two; the
    next thing that happens, and who does it; and the first decision or
    action waiting on the person, with the step it is on, or {}. Read from
    the streams (`stream_view`), the person's need before Rouh's work, so
    what waits on them is never buried under what Rouh is busy with."""
    heads = [(lane, by_id.get(lane["head"])) for lane in lanes]
    yours = [(lane, h) for lane, h in heads if lane["state"] == "you" and h is not None]
    going = sum(1 for lane in lanes if lane["state"] == "going")
    decision = {}
    if yours:
        lane, h = yours[0]
        decision = {"step": h["id"], "n": h["n"], "title": h["title"],
                    "label": h["needs"]["label"], "words": h["needs"]["words"],
                    "options": h.get("options") or [], "more": len(yours) - 1}
    if stage == "understanding" and not by_id:
        return {"state": "asking", "words": "Rouh is asking you about it",
                "next": "Answer Rouh's questions in the goal's chat, and it lays out the plan.",
                "decision": {}}
    if count and done == count:
        return {"state": "complete", "words": "Every step is complete",
                "next": "Nothing is left to do.", "decision": {}}
    if not by_id:
        return {"state": "empty", "words": "No steps yet",
                "next": "Ask Rouh in the goal's chat to lay out the plan.", "decision": {}}
    if paused:
        nxt = ("Nothing starts until you resume it"
               + (f"; {going} run{'s' if going != 1 else ''} already under way will finish "
                  "and report here." if going else "."))
        return {"state": "paused", "words": "Paused", "next": nxt, "decision": decision}
    if yours:
        nxt = (f"{decision['label']} on step {decision['n']} \u201c{decision['title']}\u201d: "
               f"{decision['words']}")
        state, words = "you", ("Waiting on you" + (f", Rouh on {going} more" if going else ""))
    else:
        lane, h = next(((lane, h) for lane, h in heads if lane["state"] == "going"),
                       next(((lane, h) for lane, h in heads if lane["state"] in ("set", "rouh")),
                            next(((lane, h) for lane, h in heads if h is not None),
                                 (None, None))))
        if h is None:
            return {"state": "other", "words": "Waiting", "next": "", "decision": {}}
        state = {"going": "going", "set": "set", "rouh": "rouh"}.get(lane["state"], "other")
        words = {"going": "Rouh is on it", "set": "Rouh will carry on",
                 "rouh": "Rouh can carry on"}.get(state, lane["words"])
        nxt = {"going": f"Rouh is working on step {h['n']} \u201c{h['title']}\u201d in the "
                        "background.",
               "set": f"{lane['words']}: step {h['n']} \u201c{h['title']}\u201d.",
               "rouh": f"Rouh can take up step {h['n']} \u201c{h['title']}\u201d by itself."
               }.get(state, f"Step {h['n']} \u201c{h['title']}\u201d: {lane['words']}.")
    return {"state": state, "words": words, "next": nxt, "decision": decision}


#: What a stream's state is called on the page, and to Rouh.
STREAM_WORDS = {"done": "Complete", "you": "Waiting on you", "going": "Rouh is on it",
                "set": "Rouh will carry on", "rouh": "Rouh can go on by itself",
                "other": "Waiting on someone else", "empty": "Nothing in it"}


def needs_of(s: dict) -> dict:
    """What a step needs from the person before it can go on, or {}.

    `kind` is the step's own (`KINDS`): a decision - theirs to make, with
    the options - or an action, something only they can do. `words` says
    what, in a line: what the step asks of them (`ask`, theirs first when
    they wrote it), what Rouh said was left, or what has to be true for it
    to be complete. Never a look over what Rouh made (fr_5404edbbea30)."""
    if s["status"] == "done" and not s["hollow"]:
        return {}
    kind = s.get("kind") or ""
    ask = s.get("ask") or ""
    once = (f"{s['outcome'][0].lower()}{s['outcome'][1:]}" if s["outcome"] else "")
    if s["rouh_done"]:
        kind = kind or "decision"
        if s["left"]:
            words = s["left"]
        elif ask:
            words = ask
        elif once:
            words = f"Say it is complete once {once}"
        else:
            words = (f"Decide what comes of “{s['title']}”, and mark it complete. If this "
                     "step should ask something else of you, change it.")
        return {"kind": kind, "label": KIND_LABELS[kind], "words": words}
    if s["who"] == OWNER:
        kind = kind or "action"
        return {"kind": kind, "label": KIND_LABELS[kind],
                "words": ask or s["how"] or (f"{s['title']}, until {once}" if once else
                                             f"{s['title']}, then mark it complete.")}
    if preparing(s):
        # Rouh gets it ready first: nothing is asked of them until it has.
        return {}
    if s["who"] == "together" and not s["run"]:
        return {"kind": kind or "action", "label": "Start it with Rouh",
                "words": ask or "Rouh does its part in the background and says what is "
                                "left for you."}
    if s["status"] == "waiting" and s["who"] in ("rouh", "together"):
        return {"kind": "action", "label": "Rouh is stuck",
                "words": s.get("stuck") or "Rouh stopped on this and needs you to unblock "
                                           "it. Its explainer page says what for."}
    if s["who"] not in WHO:
        return {"kind": "action", "label": "Your action",
                "words": f"Get {s['who_words']} to do it: {s['title']}."}
    return {}


def preparing(s: dict) -> bool:
    """A step of theirs whose preparation (`prep`) Rouh has not finished yet."""
    return (s["who"] == "together" and bool(s.get("prep")) and not s["rouh_done"]
            and s["status"] in ("not-started", "in-progress") and not s["hollow"])


def stream_view(one: dict, steps: list[dict]) -> dict:
    """One stream as the page draws it: its steps, and where it stands.

    Where it stands is its first step not yet complete (`head`): complete
    when there is none; waiting on the person when that step needs them
    (`needs_of`); Rouh on it, set to carry on at a time or after a step, or
    able to go on by itself when the step is Rouh's."""
    head = next((s for s in steps if s["status"] != "done" or s["hollow"]), None)
    if not steps:
        state = "empty"
    elif head is None:
        state = "done"
    elif head["needs"]:
        state = "you"
    elif (head["run"] or {}).get("mode") == "now":
        state = "going"
    elif head["run"]:
        state = "set"
    elif head["who"] == "rouh" or preparing(head):
        state = "rouh"
    else:
        state = "other"
    words = STREAM_WORDS[state]
    if state == "set":
        words = head["run"]["words"]
    elif state == "rouh" and head["status"] == "in-progress":
        # Rouh's turn on it ended without its part done: it can take it up again.
        words = "Started, not finished · Rouh can carry on"
    elif state == "other" and head is not None:
        words = ("Rouh's quest carries it" if head["who"] == QUEST
                 else f"Waiting on {head['who_words']}")
    return {"id": one["id"], "name": one["name"], "steps": [s["id"] for s in steps],
            "head": head["id"] if head is not None else "", "state": state, "words": words,
            "done": sum(1 for s in steps if s["status"] == "done" and not s["hollow"]),
            # Rouh's steps that follow the head one after another, which Let
            # Rouh go sets going (`timekeeper.let_go`).
            "rouh_can": state == "rouh"}


def can_start(s: dict, *, again: bool = False) -> bool:
    """Whether Rouh can take this step up by itself now.

    A step that is Rouh's, or the person's and Rouh's together (Rouh does its
    part and says what is left for them), not yet started and not set for a
    time or to follow another step. `again` also takes one whose turn ended
    without its part done, or that was marked done with nothing to show,
    which only a press starts again: a plan starting by itself never does
    the same step twice."""
    if s["who"] not in ("rouh", "together") or s["run"] or s["rouh_done"]:
        return False
    if s["status"] == "not-started":
        return True
    return again and (s["status"] == "in-progress" or s["hollow"])


def lane_of(v: dict, step_id: str) -> dict | None:
    """The stream a step or a part of one is in."""
    for top in v["steps"]:
        if top["id"] == step_id or any(p["id"] == step_id for p in _flat(top["parts"])):
            return next((lane for lane in v["streams"] if top["id"] in lane["steps"]), None)
    return None


def _prepared(step, result: str) -> dict:
    """What has been made for a step, to put in front of the person.

    The files in its own folder, each with the address it opens at, which
    the step's explainer lists under what Rouh made (fr_b083c37a634d:
    "everything that has been prepared for me ... should be gathered and
    presented easily")."""
    from . import objectindex, pages

    folder = _folder(step)
    if folder is None:
        return {"files": []}
    found = _files(folder)
    if found is None:
        return {"files": []}
    names = sorted(found, key=lambda n: (n != result, n.lower()))
    files = []
    for name in names[:12]:
        page = name.lower().endswith((".html", ".htm"))
        files.append({"name": name, "page": page,
                      "href": (pages.url_for(f"{step.folder}/{name}") if page
                               else objectindex.doc_url(step.folder, name))})
    return {"files": files}


def explainer_href(step) -> str:
    """Where a step's explainer opens: the page Rouh wrote for it under
    `EXPLAINER`, or the one drawn from the step (`EXPLAINER_DOC`)."""
    from . import objectindex, pages

    if not getattr(step, "folder", ""):
        return ""
    folder = _folder(step)
    if folder is not None and EXPLAINER in (_files(folder) or ()):
        return pages.url_for(f"{step.folder}/{EXPLAINER}")
    return objectindex.doc_url(step.folder, EXPLAINER_DOC)


def yours_href(step) -> str:
    """Where a step's How to do it page opens (`YOURS_DOC`)."""
    from . import objectindex

    if not getattr(step, "folder", ""):
        return ""
    return objectindex.doc_url(step.folder, YOURS_DOC)


def your_words(s: dict) -> str:
    """What the person does in a step, in a line: what it needs from them
    (`needs_of`), or, while Rouh is still on its part, what comes after it."""
    if s["status"] == "done" and not s["hollow"]:
        return ("You marked it complete." if s.get("done_by") == "person" else
                "Nothing: Rouh did it, and it is complete.")
    if s["needs"]:
        return s["needs"]["words"]
    if not s["your_state"]:
        return "Nothing: Rouh does it, and it is complete once Rouh has."
    once = (f" once {s['outcome'][0].lower()}{s['outcome'][1:]}" if s["outcome"] else "")
    if s["rouh_state"] in ("todo", "doing"):
        if s.get("ask"):
            return f"Once Rouh has done its part: {s['ask'][0].lower()}{s['ask'][1:]}"
        return ("Nothing yet. Once Rouh has done its part, it asks you only for a decision "
                "or an action that is yours, if one is left.")
    return f"Mark the step complete{once or ' when it is done'}."


def part_states(s: dict) -> tuple[str, str]:
    """Where Rouh's part and the person's part of a step stand, as the goal
    page's icons say it: todo, doing, done or blocked for Rouh's, "" when the
    step has no part for Rouh; todo or done for the person's, "" when nothing
    is asked of them: a step of Rouh's alone, with no decision or action of
    theirs in it, is complete when Rouh has done it (fr_5404edbbea30).

    Blocked is Rouh stopped on it and needing the person to go on."""
    complete = s["status"] == "done" and not s["hollow"]
    if s["who"] not in ("rouh", "together", QUEST):
        rouh = ""
    elif s["hollow"]:
        rouh = "todo"
    elif complete or s["rouh_done"]:
        rouh = "done"
    elif s["status"] == "waiting":
        rouh = "blocked"
    elif s["status"] == "in-progress" or (s["run"] or {}).get("mode") == "now":
        rouh = "doing"
    else:
        rouh = "todo"
    if (s["who"] in ("rouh", QUEST) and not s["rouh_done"] and not s["needs"]
            and not s.get("kind")
            and not s.get("ask_yours") and s.get("done_by") != "person"):
        return rouh, ""
    return rouh, "done" if complete else "todo"


def listing(who=None, *, delegates: bool = True) -> list[dict]:
    """Every goal, newest first, each with its plan.

    `who` names the person whose scheduled steps are read: a reminder is theirs
    (`reminders._mine`). The goals themselves are the workspace's, like every
    task in it. `delegates` is as for `view`.
    """
    from . import taskmeta

    with _metas_read_once(), _tree_read_once(), taskmeta.read_once():
        return _listing(who, delegates=delegates)


def counts() -> dict:
    """How many goals there are, and how many are not complete: what the sidebar's Goals row
    says, read from the goal tasks and their rows alone, without drawing a single plan.

    The row used to read the whole listing for its one number on every socket handshake and
    every change anywhere (`timekeeper.summary`), with who decides for each goal (29 November
    2026)."""
    from . import taskmeta

    with _metas_read_once(), _tree_read_once(), taskmeta.read_once():
        found = _goal_tasks()
        done = sum(1 for g in found
                   if str(_meta(_folder(g) or Path("/-")).get("status") or "") == "done")
    return {"count": len(found), "open": len(found) - done}


def _listing(who, *, delegates: bool) -> list[dict]:
    from . import reminders

    goals = _goal_tasks()
    if not goals:
        return []
    by_id = {}
    if who is not None:
        by_id = {r.id: r for r in reminders.rows(who, include_done=False)}
    delegates_of = None
    if delegates:
        from . import delegation

        try:
            delegates_of = delegation.on_work_many([g.id for g in goals])
        except Exception:
            log.exception("who decides for the goals could not be read at once")
    views = [view(g, reminders_by_id=by_id, delegates=delegates, delegates_of=delegates_of)
             for g in goals]
    if who is not None:
        # A goal that is also a quest says on its steps what the quest's beats will do
        # next, from the one calculation the quest's page draws too (`rouh/questcheck.py`).
        # The quests are read once for every goal, not once a goal.
        from . import questcheck, quests

        try:
            theirs = quests.all_of(who)
        except Exception:
            log.exception("the quests could not be read")
            theirs = None
        views = [questcheck.for_goal(who, v, quests=theirs) for v in views]
    # Said, so whoever reads the list can leave an archived goal out: the offline copy does.
    for goal, v in zip(goals, views):
        v["archived"] = bool(getattr(goal, "archived_at", None))
    return views


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `goals` and its modules load in either order.
from .goals import (  # noqa: E402
    ABOUT_FILE, BOUNDARIES, CHOICE, DIRECTION, EXPLAINER, EXPLAINER_DOC, JOB, KINDS, KIND_LABELS,
    NOTE, OWNER, PAUSED, QUEST, ROUH_DONE, STAGES, STATUSES, WHO, YOURS_DOC, YOUR_STEPS, _files,
    _folder, _meta, _metas_read_once, _owner_of, _tree_read_once, deadline_words, log, page_address)
from .goals_finding import _all_steps, _flat, _goal_tasks  # noqa: E402
from .goals_results import result_of  # noqa: E402
from .goals_steps import (  # noqa: E402
    DONE_BY, _options, _your_steps, held_who, is_complete, who_means, who_words)
from .goals_steps import _step_status  # noqa: E402
from .goals_streams import streams_of  # noqa: E402
