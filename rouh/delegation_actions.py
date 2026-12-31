"""What a delegate may do in their message, one act at a time: the case tool `delegate_act`.

`act` checks the sender, the words and the scope, and hands over to the act itself: answering
a decision, a goal's step, its plan, a quest, or more research."""
from __future__ import annotations

import asyncio

from .delegation_acting import (
    Turn, _before, _commits, _done, _goal_in, _key, _named_work, _quest_in, _refused,
    check_sender, hold_for_owner, scope_text)
from .delegation_kinds import (
    NEVER, NEVER_ACTS, QUEST_PARTS, Refused, STEP_FIELDS, WORDS_MOST, words_are_theirs)
from .delegation_scope import (
    Scope, covers_decision, decision_quest, decision_task, never_for_decision)


async def act(who, case_id: int, trusted_id: int, args: dict) -> str:
    """The case tool `delegate_act`: one thing a delegate decided in their message, checked
    and done, or held for the owner, or refused, and always written down."""
    try:
        turn = await asyncio.to_thread(check_sender, who, case_id, trusted_id)
    except Refused as exc:
        return f"Not done: {exc}"
    action = str(args.get("action") or "").strip().lower()
    if action == "list":
        return await asyncio.to_thread(scope_text, turn)
    words = str(args.get("words") or "").strip()[:WORDS_MOST]
    asked = {k: v for k, v in args.items() if k not in ("words",)}
    if not words_are_theirs(words, turn.written):
        return await asyncio.to_thread(
            _refused, turn, action or "unknown",
            "words must be the sender's own, copied exactly from their message (not from what "
            "it quotes). Give the sentence they wrote that decides it.", words, asked)
    scope = await asyncio.to_thread(Scope.of, who.user_id, who.org_id, turn.contact)
    if not scope.decides():
        return await asyncio.to_thread(
            _refused, turn, action, f"{turn.contact.name} decides nothing now: no grant, or it "
            "was revoked.", words, asked)
    never = NEVER_ACTS.get(action) or NEVER_ACTS.get(str(args.get("do") or "").lower())
    if never:
        return await asyncio.to_thread(
            hold_for_owner, turn, action, why=NEVER[never] + " stays ‹owner›'s", words=words,
            said=(f"{turn.contact.name} asks for this, which stays ‹owner›'s ("
                  + " ".join(x for x in (action, str(args.get("do") or "")) if x) + "): "
                  + str(args.get("what") or args.get("text") or words))[:600], asked=asked,
            **await asyncio.to_thread(_named_work, scope, who, args))
    try:
        if action == "decide":
            return await _decide(turn, scope, args, words, asked)
        if action == "step":
            return await _step(turn, scope, args, words, asked)
        if action == "plan":
            return await _plan(turn, scope, args, words, asked)
        if action == "quest":
            return await _quest(turn, scope, args, words, asked)
        if action == "research":
            return await _research(turn, scope, args, words, asked)
    except Refused as exc:
        return await asyncio.to_thread(_refused, turn, action, str(exc), words, asked)
    except ValueError as exc:
        return await asyncio.to_thread(_refused, turn, action, str(exc), words, asked)
    return ("action is list, decide, step, plan, quest or research. Nothing was done.")


async def _decide(turn: Turn, scope: Scope, args, words, asked) -> str:
    from . import decision_desk, decisions

    # What the model passes is the decision's number as said, never a row's own id.
    ident = str(args.get("decision") or "")
    row = await asyncio.to_thread(decisions._row, turn.who, ident)
    if row is None:
        raise Refused("There is no such decision. Give its number, such as Decision 42.")
    if not covers_decision(scope, row):
        raise Refused(f"{decisions.name_of(row)} is not inside what {turn.contact.name} decides "
                      "for: " + NEVER["outside"] + " stays ‹owner›'s.")
    key = _key(turn, "decide", str(row.id), words, {"c": args.get("choice"),
                                                     "t": args.get("text")})
    if await asyncio.to_thread(_before, turn, key):
        return "Already done for this same message; nothing more was done."
    target_task = decision_task(row)
    grant_row = scope.grant_for(task_id=target_task, quest_id=decision_quest(row))
    gate = never_for_decision(row)
    d = decisions.as_dict(row)
    if gate:
        return await asyncio.to_thread(
            hold_for_owner, turn, "decide", why=gate, words=words,
            said=f"{turn.contact.name} recommends: "
                 + (", ".join(o["label"] for o in row.options or []
                              if o["id"] in _ids(args.get("choice"))) or
                    str(args.get("text") or words))[:600],
            asked=asked, target_kind="decision", target=str(row.id), title=row.question[:200],
            decision=d, grant=grant_row, key=key)
    choice = _ids(args.get("choice"))
    text = str(args.get("text") or "").strip()
    desk = decision_desk.LIVE
    kw = dict(choice=choice, text=text, channel=turn.channel, by=f"delegate:{turn.contact.id}",
              by_name=turn.contact.name, their_words=words)
    got = (await desk.answer(turn.who, row.id, **kw) if desk is not None else
           await asyncio.to_thread(lambda: decisions.answer(turn.who, row.id, **kw)))
    said = (got.get("decision") or {}).get("answer", {}).get("said") or text
    return await asyncio.to_thread(
        _done, turn, "decide", said=f"{decisions.name_of(row)} answered: {said}", words=words,
        asked=asked, target_kind="decision", target=str(row.id), number=0,
        title=row.question[:200], grant=grant_row, decision=d, key=key,
        undo={"decision": row.id})


def _ids(choice) -> list[str]:
    if isinstance(choice, str):
        choice = [choice]
    return [str(c).strip() for c in choice or [] if str(c).strip()]


async def _step(turn: Turn, scope: Scope, args, words, asked) -> str:
    from . import goals
    from .decision_sources import hooks

    goal = await asyncio.to_thread(_goal_in, scope, args.get("goal"))
    step, why = await asyncio.to_thread(goals.find_step, goal, args.get("step"))
    if step is None:
        raise Refused(why)
    do = str(args.get("do") or "").strip().lower()
    key = _key(turn, "step", step.id, words, {"do": do, "c": args.get("choice")})
    if await asyncio.to_thread(_before, turn, key):
        return "Already done for this same message; nothing more was done."
    keeper = hooks.keeper
    if keeper is None:
        raise Refused("Goals are not running on this machine just now.")
    was = await asyncio.to_thread(goals.step_state, step)
    grant_row = scope.grant_for(task_id=step.id)
    name = turn.contact.name
    choice = str(args.get("choice") or "").strip()
    note = str(args.get("note") or "").strip() or None
    if do in ("complete", "approve", "answer", "done"):
        if choice or note:
            await asyncio.to_thread(goals.change_step, step, choice=choice or None, note=note)
        started = await keeper.step_status(turn.who, goal, step.id, "done", by_person=True)
        said = (f"step “{step.title}” of goal {goal.number} "
                + ("answered “" + choice + "” and " if choice else "")
                + ("approved and marked complete" if do == "approve" else "marked complete")
                + (f"; {len(started)} step(s) waiting on it started" if started else ""))
    elif do in ("reject", "again"):
        await asyncio.to_thread(goals.change_step, step, note=words)
        await keeper.step_status(turn.who, goal, step.id, "not-started")
        await keeper.do_step(turn.who, goal, step.id, unattended=True,
                             why=f"{name}, who decides for this goal, rejected what was done "
                                 f"and asked for it again. Their words: {words}")
        said = f"step “{step.title}” of goal {goal.number} rejected; Rouh is doing it again"
    elif do == "reopen":
        await keeper.step_status(turn.who, goal, step.id, "not-started")
        said = f"step “{step.title}” of goal {goal.number} reopened"
    elif do == "note":
        await asyncio.to_thread(goals.change_step, step, note=note or words)
        said = f"a note kept on step “{step.title}” of goal {goal.number}"
    else:
        raise Refused("do is complete, approve, answer, reject, reopen or note.")
    await keeper.tell(turn.who)
    return await asyncio.to_thread(
        _done, turn, "step", said=said, words=words, asked=asked, target_kind="goal",
        target=goal.id, number=goal.number or 0, title=goal.title, grant=grant_row,
        key=key, undo={"step": step.id, "goal": goal.id, "was": list(was)})


async def _plan(turn: Turn, scope: Scope, args, words, asked) -> str:
    from . import archiving, goals
    from .decision_sources import hooks

    goal = await asyncio.to_thread(_goal_in, scope, args.get("goal"))
    change = str(args.get("change") or "").strip().lower()
    key = _key(turn, "plan", goal.id, words, asked)
    if await asyncio.to_thread(_before, turn, key):
        return "Already done for this same message; nothing more was done."
    keeper = hooks.keeper
    grant_row = scope.grant_for(task_id=goal.id)
    undo: dict = {"goal": goal.id}
    name = turn.contact.name
    if change == "add":
        specs = args.get("steps") or ([args.get("new")] if isinstance(args.get("new"), dict)
                                      else [])
        specs = [s for s in specs if isinstance(s, dict)]
        if not specs:
            raise Refused("Give the new step as steps: [{title, who, how}].")
        for s in specs:
            text = " ".join(str(s.get(k) or "") for k in ("title", "how", "solution"))
            held = _commits(text, turn.contact, turn.who) if str(s.get("who") or "rouh") in (
                "rouh", "together", "quest") else ""
            if held:
                return await asyncio.to_thread(
                    hold_for_owner, turn, "plan", why=held, words=words,
                    said=f"{name} wants a step added to goal {goal.number}: "
                         f"“{s.get('title')}”", asked=asked, target_kind="goal",
                    target=goal.id, number=goal.number or 0, title=goal.title,
                    grant=grant_row, key=key)
        made = await asyncio.to_thread(goals.plan, goal, steps=specs, add=True)
        undo["added"] = [r.id for r in made]
        if keeper is not None:
            await keeper.start_streams(turn.who, goal, why=f"{name}, who decides for this goal, "
                                       "added to the plan.")
        said = f"{len(specs)} step(s) added to goal {goal.number}: " + ", ".join(
            f"“{s.get('title')}”" for s in specs)
    elif change == "deadline":
        block = (await asyncio.to_thread(goals._goal_block, goal))[2]
        undo["deadline"] = block.get("deadline") or ""
        kept = await asyncio.to_thread(goals.set_deadline, goal, args.get("deadline") or "")
        said = (f"goal {goal.number}'s deadline set to {kept}" if kept
                else f"goal {goal.number}'s deadline taken off")
    else:
        step, why = await asyncio.to_thread(goals.find_step, goal, args.get("step"))
        if step is None:
            raise Refused(why)
        undo["step"] = step.id
        undo["was"] = list(await asyncio.to_thread(goals.step_state, step))
        if change == "remove":
            got = await asyncio.to_thread(archiving.archive, step.id, True)
            if not got.get("ok"):
                raise Refused(got.get("why") or "It could not be taken off the plan.")
            undo["archived"] = step.id
            said = f"step “{step.title}” taken off goal {goal.number}'s plan (archived)"
        elif change in ("reword", "who", "change"):
            fields = {k: args.get(k) for k in STEP_FIELDS if args.get(k) is not None}
            if not fields:
                raise Refused("Say what changes: title, who, how, ask, options, outcome.")
            meta_now = goals._meta(goals._folder(step))
            block = meta_now.get("goal_step") if isinstance(meta_now.get("goal_step"), dict) \
                else {}
            who_after = str(fields.get("who") or block.get("who") or "rouh")
            text = " ".join(str(fields.get(k) or "") for k in ("title", "how", "solution"))
            held = _commits(text, turn.contact, turn.who) if who_after in ("rouh", "together") else ""
            if held:
                return await asyncio.to_thread(
                    hold_for_owner, turn, "plan", why=held, words=words,
                    said=f"{name} wants step “{step.title}” of goal {goal.number} changed",
                    asked=asked, target_kind="goal", target=goal.id, number=goal.number or 0,
                    title=goal.title, grant=grant_row, key=key)
            await asyncio.to_thread(lambda: goals.change_step(step, by_person=True, **fields))
            said = f"step “{step.title}” of goal {goal.number} changed: " + ", ".join(fields)
        elif change == "move":
            block = (await asyncio.to_thread(goals._goal_block, goal))[2]
            undo["streams"] = block.get(goals.STREAMS)
            after = None
            if str(args.get("after") or "").strip():
                after, why = await asyncio.to_thread(goals.find_step, goal, args.get("after"))
                if after is None:
                    raise Refused(why)
            into = str(args.get("stream") or "").strip()
            await asyncio.to_thread(goals.put_in_stream, goal, step, into, after=after,
                                    first=bool(args.get("first")))
            said = (f"step “{step.title}” of goal {goal.number} moved"
                    + (f" into “{into}”" if into else "")
                    + (f" after “{after.title}”" if after is not None else ""))
        else:
            raise Refused("change is add, remove, reword, who, move or deadline.")
    if keeper is not None:
        await keeper.tell(turn.who)
    return await asyncio.to_thread(
        _done, turn, "plan", said=said, words=words, asked=asked, target_kind="goal",
        target=goal.id, number=goal.number or 0, title=goal.title, grant=grant_row,
        key=key, undo=undo)


async def _quest(turn: Turn, scope: Scope, args, words, asked) -> str:
    from . import quests
    from .decision_sources import hooks

    row = await asyncio.to_thread(_quest_in, scope, turn.who, args.get("quest"))
    do = str(args.get("do") or "").strip().lower()
    key = _key(turn, "quest", str(row.id), words, asked)
    if await asyncio.to_thread(_before, turn, key):
        return "Already done for this same message; nothing more was done."
    grant_row = scope.grant_for(quest_id=row.id)
    pulse = hooks.heartbeat
    undo: dict = {"quest": row.id}
    if do in QUEST_PARTS:
        text = str(args.get("text") or "").strip()
        if not text:
            raise Refused(f"Give the quest's {do} as text, whole.")
        undo["part"], undo["text"] = do, await asyncio.to_thread(quests.part_of, row, do)
        said = await asyncio.to_thread(quests.write_brief, row, do, text, "replace")
        if not said.startswith("The "):
            raise Refused(said)
    elif do in ("pause", "resume"):
        if pulse is None:
            raise Refused("The heartbeat is not running here.")
        undo["state"] = row.state
        said = await pulse.work_state(turn.who, row.id, paused=do == "pause")
    elif do in ("beat", "now"):
        if pulse is None:
            raise Refused("The heartbeat is not running here.")
        try:
            said = await pulse.work_now(turn.who, row.id, where="quest")
        except Exception as exc:  # noqa: BLE001 - questcheck.Refused says why
            raise Refused(str(exc)) from None
        undo = {}
    else:
        raise Refused("do is goal, rules, plan, notebook, pause, resume or beat.")
    return await asyncio.to_thread(
        _done, turn, "quest", said=said, words=words, asked=asked, target_kind="quest",
        target=str(row.id), number=row.task_number or 0, title=row.title, grant=grant_row,
        key=key, undo=undo)


async def _research(turn: Turn, scope: Scope, args, words, asked) -> str:
    from . import goals
    from .decision_sources import hooks

    # Research only reads and prepares: it is never held for what its words mention (Petar's
    # steps of signing, paying or filing are things it lays out, not things it does), and it
    # only needs reading of the work (`rouh/task_access.py`).
    ask = str(args.get("ask") or words).strip()
    name = turn.contact.name
    if args.get("quest") not in (None, ""):
        row = await asyncio.to_thread(_quest_in, scope, turn.who, args.get("quest"), reading=True)
        key = _key(turn, "research", str(row.id), words, asked)
        if await asyncio.to_thread(_before, turn, key):
            return "Already done for this same message; nothing more was done."
        pulse = hooks.heartbeat
        if pulse is None:
            raise Refused("The heartbeat is not running here.")
        await pulse.event("delegate", f"{name}, who decides for this quest, asks for more "
                                      f"research: {ask}", work_id=row.id)
        with_beat = ""
        try:
            with_beat = " " + await pulse.work_now(turn.who, row.id, where="quest")
        except Exception:  # noqa: BLE001 - the event waits for the next beat anyway
            pass
        return await asyncio.to_thread(
            _done, turn, "research", said=f"research asked on quest {row.task_number}: "
                                          f"{ask[:300]}.{with_beat}", words=words, asked=asked,
            target_kind="quest", target=str(row.id), number=row.task_number or 0,
            title=row.title, grant=scope.grant_for(quest_id=row.id), key=key)
    goal = await asyncio.to_thread(_goal_in, scope, args.get("goal"), reading=True)
    key = _key(turn, "research", goal.id, words, asked)
    if await asyncio.to_thread(_before, turn, key):
        return "Already done for this same message; nothing more was done."
    grant_row = scope.grant_for(task_id=goal.id)
    title = str(args.get("title") or "").strip() or ("Research: " + " ".join(ask.split())[:90])
    made = await asyncio.to_thread(goals.plan, goal, steps=[{
        "title": title, "who": "rouh", "how": f"{name} asked for this research: {ask}",
        "stream": str(args.get("stream") or "") or None}], add=True)
    keeper = hooks.keeper
    if made and keeper is not None:
        await keeper.do_step(turn.who, goal, made[0].id, unattended=True,
                             why=f"{name}, who decides for this goal, asked for this research.")
        await keeper.tell(turn.who)
    return await asyncio.to_thread(
        _done, turn, "research", said=f"a research step “{title}” added to goal {goal.number} "
                                      "and started", words=words, asked=asked,
        target_kind="goal", target=goal.id, number=goal.number or 0, title=goal.title,
        grant=grant_row, key=key, undo={"goal": goal.id, "added": [r.id for r in made]})
