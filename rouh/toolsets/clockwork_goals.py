"""The registry's goal tools: making a goal, writing its plan, changing one of its steps, showing the goals, and
pausing, resuming or steering one.

`ClockworkGoalTools` is one of the parts `ClockworkTools` (`clockwork.py`) is made of: `_goal_tools` declares its
tools through the registry's `_own`, and the handlers those tools run follow it. The registry holds what they
read off `self`: the timekeeper and the memory. Whose goals they are is `_clock_who`, the schedule tools' own
(`clockwork_schedule.py`), reached through `self`.
"""
from __future__ import annotations

import asyncio

from .. import goals, protected, reminders


class ClockworkGoalTools:
    """Tools for the person's goals (`rouh/goals.py`): declared, then run."""

    def _goal_tools(self) -> None:
        """Making a goal, planning it, changing its steps, showing it and holding or steering it."""
        part = {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "The step, as a short action."},
                "who": {"type": "string",
                        "description": "Who does it: rouh (you can do it with your tools), "
                                       "owner (only ‹he› can), together, quest (for a goal "
                                       "whose task carries a quest: its own beats do it, "
                                       "never a run of the goal's), or anybody else "
                                       "in a few words ('An accountant')."},
                "how": {"type": "string", "description": "How it is done, briefly."},
                "prep": {"type": "string",
                         "description": "For every step that asks something of the "
                                        "person: what you get ready for it first, so it "
                                        "is never handed over cold - the decision brief "
                                        "with the options side by side and your "
                                        "recommendation, the signup form filled in as far "
                                        "as you can, the settings to choose, a draft, a "
                                        "checklist. You do it by yourself before they "
                                        "start."},
                "challenge": {"type": "string",
                              "description": "What makes it hard, if anything does."},
                "solution": {"type": "string",
                             "description": "What to do about that hard part."},
                "kind": {"type": "string", "enum": ["action", "decision"],
                         "description": "What the step asks of the person, when it asks "
                                        "them anything: action (something only they can "
                                        "do - sign in, pay, a call) or decision (something "
                                        "they choose - a tool, a supplier, a date). Leave "
                                        "it out for a step of yours that asks nothing of "
                                        "them: it is complete when you have done it, and "
                                        "they never review or approve your work. A "
                                        "decision only when the goal truly cannot go on "
                                        "without their choice - money, sending or "
                                        "publishing in their name, something that cannot be "
                                        "undone, or what only they know; otherwise your "
                                        "research ends with your recommendation and the "
                                        "plan goes on with it."},
                "ask": {"type": "string",
                        "description": "What the step asks of the person, in a line "
                                       "starting with the verb: 'Choose the software we "
                                       "will use to capture voice meetings'. For a "
                                       "decision, what is being decided."},
                "options": {"type": "array", "items": {"type": "string"},
                            "description": "For a decision: the options on the table, a "
                                           "short line each, once they are known."},
                "outcome": {"type": "string",
                            "description": "What has to be true for the step to be "
                                           "complete, beyond your part: for 'Research "
                                           "the best tool', 'the tool is chosen'."},
                "your_steps": {"type": "array", "items": {"type": "string"},
                               "description": "For a step with hands-on work for the "
                                              "person - an account to set up, a tool to "
                                              "connect, settings to change: their part as "
                                              "step-by-step instructions covering every "
                                              "point, in order, one concrete thing each, "
                                              "saying exactly where (the address, the menu "
                                              "path, the button) and what to enter or "
                                              "choose, never a summary. They tick each one "
                                              "off on the step's page; giving them again "
                                              "keeps the ticks of steps whose words did not "
                                              "change."},
                "where": {"type": "string",
                          "description": "For a step the person does: where they do it, "
                                         "as its web address when it has one "
                                         "('https://admin.google.com'), else in a few "
                                         "words. Their step's page links it."},
            },
            "required": ["title", "who"],
        }
        step = dict(part, properties=dict(
            part["properties"],
            steps={"type": "array", "items": part,
                    "description": "Its own parts, in order, when it is big."},
            stream={"type": "string",
                    "description": "The stream it is in, a word or two ('Research', "
                                   "'Money'). Steps in one stream follow one another; "
                                   "different streams go on at the same time. Give "
                                   "steps that do not wait on each other different "
                                   "streams."}))
        self._own(
            "set_goal",
            "Make one of the person's goals, when they say they want to reach something "
            "and want help working out how: \"I want to move the company to Portugal\", "
            "\"my goal is three pilots by December\". A goal is a task tagged Goal, with "
            "the plan as its steps, and a chat of its own. name is a short name; about is "
            "everything they said about it, in their words; deadline is the day it is due, "
            "YYYY-MM-DD, only when they gave one. You then read it and ask them questions "
            "in that chat - the goal's own page shows it on their screen. The Goals "
            "page has a form for this too. quest, when the goal is part of one of the "
            "person's quests: its number; whoever was let in to the quest (read, edit or "
            "decide) then has the same on this goal.",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "A short name for the goal."},
                    "about": {"type": "string",
                               "description": "Everything they said about it, in their "
                                              "own words."},
                    "deadline": {"type": "string",
                                  "description": "The day it is due, YYYY-MM-DD, when "
                                                 "they said one."},
                    "quest": {"type": "string",
                              "description": "The quest it is part of, by its number, "
                                             "when it is one's."},
                },
                "required": ["name", "about"],
            },
            self._set_goal, area="reminders",
            brief="Make a goal the person wants help reaching",
        )
        self._own(
            "plan_goal",
            "Write the plan for one of the person's goals, once you understand it: after "
            "they have answered your questions, never before. why is, in a sentence or "
            "two, why this is a goal they need help with rather than something they "
            "would just do. steps are the path to it, in order, three to eight of them; "
            "a big step has its own parts. For each say who does it - rouh for anything "
            "you can do with your tools (research, drafting, finding people, comparing), "
            "owner for what only ‹he› can do - how, and for anything hard, what makes it "
            "hard and what to do about it. Think hard about what each step really "
            "produces, and say it with kind, ask and outcome: a step of the person's is an "
            "action or a decision, and a step of yours asks nothing of them - it is complete "
            "when you have done it, and they never review, check or approve your work. Plan "
            "a decision step for the person only when the goal truly cannot go on without "
            "their choice: it spends money, sends or publishes in their name, cannot be "
            "undone, or needs something only they know. Then it says what is being decided "
            "and, once known, the options, with your research a step of yours before it. "
            "Otherwise there is no decision step: your research step ends with your "
            "recommendation, written on its page, and the plan goes on with it, or stops "
            "there when nothing then needs doing. When the goal means taking something on - a "
            "tool, a service, a supplier - the choice is not the end: plan what adopting "
            "it takes after it, such as signing up or the account, the settings, "
            "connecting it (API access, keys, permissions) and checking it really works. "
            "Every step that asks something of the person says in prep what you get "
            "ready for it first, and you do that by yourself before they start, so they "
            "are never handed a step cold: they are left only what is really theirs - "
            "the choice, the sign-in, the payment. Put steps that do not wait on one another in "
            "different streams, so they go on side by side, and the steps that do in one "
            "stream, in order. Each step becomes a step of the goal's task, "
            "and a part a step of that step. The moment the plan is written, every stream "
            "whose next step is yours, or yours with the person, starts by itself, each in "
            "a chat of its own, all at the same time. The goal's own page lays the plan out "
            "as its streams, shows the person what each stream waits on them for, and lets "
            "them reorder and regroup the steps. A goal with a plan already is only added to, with add. deadline, "
            "YYYY-MM-DD, sets or changes the day it is due when they have said one; "
            "\"none\" takes it away.",
            {
                "type": "object",
                "properties": {
                    "goal": {"type": "string",
                              "description": "Its task number, or words of its name."},
                    "why": {"type": "string"},
                    "steps": {"type": "array", "items": step},
                    "add": {"type": "boolean",
                             "description": "Put these after the steps it already has."},
                    "deadline": {"type": "string",
                                  "description": "The day it is due, YYYY-MM-DD."},
                },
                "required": ["goal", "steps"],
            },
            self._plan_goal, area="reminders",
            brief="Write a goal's plan, once they have answered your questions",
        )
        self._own(
            "goal_step",
            "Change one step of a goal's plan: mark it done, mark it waiting or "
            "started, change who does it or how, or say when you do it - now, at a time, "
            "or after another step is complete. Done from you is the step complete when "
            "you judge it done, and the steps set to follow it start: the person does not "
            "review, check or approve your work. Only when a decision or an action that "
            "only they can take is still left for its outcome (the tool chosen, the call "
            "made) give left, saying what in a line, with kind decision or action: then the "
            "step waits on them for that alone. A decision is left for them only when the "
            "goal truly cannot go on without their choice - money, sending or publishing in "
            "their name, something that cannot be undone, or what only they know; any other "
            "choice is yours: write your recommendation on the step's page and go on with it. When you cannot tell whether it worked, "
            "mark it waiting and say why instead. A step you did "
            "needs its result on the screen first, drawn in the same turn: that is written "
            "into the step as its page, and a step of yours with nothing to show is not "
            "marked done. kind, ask and options say what the step asks of the person: "
            "when your part of a decision is done, give the options and ask them to "
            "choose. When what is left for them is hands-on - an account, a tool to set "
            "up or connect, settings - give your_steps: every point of it as its own "
            "step, in order, that they tick off on the step's page. "
            "A step the person worded themselves is theirs: change what it asks "
            "of them only when they ask you to. The streams and the order of the steps "
            "are the person's too: change them only when they ask, and exactly as they "
            "ask, one step at a time. "
            "stream moves the step into the stream of that name, made if it is new; "
            "place_after puts it right after another step (in that stream, or with no "
            "stream in that step's own), place_first at the start, and otherwise it goes "
            "at the end. rename_stream gives the stream the step is in a new name. "
            "Nothing else in the plan moves. To rearrange more than one step at once, or "
            "to reorder the streams themselves, merge or split them, give arrange with "
            "what the person asked, in their words, and no step: the streams are "
            "rearranged that way and nothing else changes.",
            {
                "type": "object",
                "properties": {
                    "goal": {"type": "string",
                              "description": "Its task number or words of its name; the "
                                             "goal of this chat when left out."},
                    "stream": {"type": "string",
                                "description": "The stream to move the step into."},
                    "place_after": {"type": "string",
                                     "description": "The step this one goes right after: "
                                                    "its id, its place such as 3, or words "
                                                    "of its title."},
                    "place_first": {"type": "boolean",
                                     "description": "Put it at the start of the stream."},
                    "rename_stream": {"type": "string",
                                       "description": "A new name for the stream this step "
                                                      "is in."},
                    "arrange": {"type": "string",
                                 "description": "How the person wants the streams and the "
                                                "steps in them arranged, in their words, "
                                                "with no step: 'put Pilot first and merge "
                                                "Policy into Access'."},
                    "step": {"type": "string",
                              "description": "The step's id from goals, its place in the "
                                             "plan such as 2 or 2.1, or words of its title."},
                    "status": {"type": "string",
                                "enum": ["not-started", "in-progress", "waiting", "done"]},
                    "title": {"type": "string"},
                    "who": {"type": "string"},
                    "how": {"type": "string"},
                    "challenge": {"type": "string"},
                    "solution": {"type": "string"},
                    "prep": {"type": "string",
                             "description": "What you get ready for the person's part "
                                            "before they start it."},
                    "outcome": {"type": "string",
                                 "description": "What has to be true for it to be complete."},
                    "kind": {"type": "string", "enum": ["action", "decision", "none"],
                             "description": "What the step asks of the person: action "
                                            "(something only they can do), decision "
                                            "(something they choose - a tool, a supplier, a "
                                            "date), or none for nothing. Never a review of "
                                            "your work. A decision is always the person's: "
                                            "research that supports a choice is a step of "
                                            "yours before it."},
                    "ask": {"type": "string",
                        "description": "What the step asks of the person, in a line "
                                       "starting with the verb: 'Choose the software we "
                                       "will use to capture voice meetings'. For a "
                                       "decision, what is being decided."},
                    "options": {"type": "array", "items": {"type": "string"},
                            "description": "For a decision: the options on the table, a "
                                           "short line each, once they are known."},
                    "where": {"type": "string",
                               "description": "Where the person does it: a web address, "
                                              "or a few words."},
                    "your_steps": {"type": "array", "items": {"type": "string"},
                                   "description": "For a step with hands-on work for the "
                                                  "person - an account to set up, a tool to "
                                                  "connect, settings to change: their part as "
                                                  "step-by-step instructions covering every "
                                                  "point, in order, one concrete thing each, "
                                                  "saying exactly where (the address, the menu "
                                                  "path, the button) and what to enter or "
                                                  "choose, never a summary. They tick each one "
                                                  "off on the step's page; giving them again "
                                                  "keeps the ticks of steps whose words did not "
                                                  "change."},
                    "left": {"type": "string",
                              "description": "With status done, only when a decision or an "
                                             "action that only the person can take is still "
                                             "left: what it is, in a line. Leave it out and "
                                             "the step is complete."},
                    "run": {"type": "string", "enum": ["now", "at", "after", "none"],
                             "description": "When you do it: now (in the goal's chat), at "
                                            "a time, after another step, or none."},
                    "at": {"type": "string",
                            "description": "run at: when, on the person's clock, 2026-10-02T09:00."},
                    "after": {"type": "string",
                               "description": "run after: the step it waits for."},
                },
            },
            self._goal_step, area="reminders",
            brief="Change one step of a goal's plan",
        )
        self._own(
            "goals",
            "The person's goals, and with one named, all of it: what they wrote, why it "
            "needs help, and the plan with every step's id, status, who does it and the "
            "hard parts. It puts the Goals page, or with one named that goal's own page, "
            "on their screen unless show is false.",
            {"type": "object",
             "properties": {"goal": {"type": "string",
                                      "description": "One goal, by number or name."},
                            "show": {"type": "boolean",
                                     "description": "Open the Goals page. True by default."}}},
            self._goals, area="reminders",
            brief="The person's goals, or one whole with its plan",
        )
        self._own(
            "goal_control",
            "Hold or steer one of the person's goals, when they ask: pause it (nothing of it "
            "starts, by itself or from you, until it is resumed; runs already under way "
            "finish), resume it (it goes on, and every stream you can take up starts), or "
            "redirect it with direction, their words for what should change from now on - "
            "kept on the goal and told to every run started after it - and then look over "
            "the plan against it with goal_step or plan_goal. Only when the person asks: "
            "never pause, resume or redirect a goal on your own judgement.",
            {"type": "object",
             "properties": {
                 "goal": {"type": "string",
                          "description": "The goal, by number or name; this chat's own goal "
                                         "when left out."},
                 "act": {"type": "string", "enum": ["pause", "resume", "redirect"]},
                 "direction": {"type": "string",
                               "description": "redirect: what should change, in the "
                                              "person's words. Empty clears it."}},
             "required": ["act"]},
            self._goal_control, area="reminders",
            brief="Pause, resume or steer a goal",
        )

    async def _set_goal(self, args, emit):
        who = await self._clock_who()
        if self.timekeeper is None or who is None:
            return "Goals are not set up on this machine."
        try:
            day = goals.read_deadline(args.get("deadline"))
            made = await self.timekeeper.set_goal(who, name=args.get("name") or "",
                                                  about=args.get("about") or "")
        except goals.Refused as exc:
            return f"Not set: {exc}"
        if day:
            await asyncio.to_thread(goals.set_deadline, made["goal"], day)
            await self.timekeeper.tell(who)
        linked = ""
        if str(args.get("quest") or "").strip():
            # Part of a quest: the quest names it, so a permission on the quest reaches it
            # (`rouh/task_access.py`).
            from .. import quests

            row = await asyncio.to_thread(quests.find, who, args.get("quest"))
            if row is None:
                linked = f" It is not linked to a quest: there is no quest {args.get('quest')}."
            else:
                try:
                    linked = " " + await asyncio.to_thread(quests.add_goal, row,
                                                           made["goal"].number)
                except ValueError as exc:
                    linked = f" It is not linked to quest {row.task_number}: {exc}"
        if not reminders.unattended():
            await emit({"type": "clock_shown", "view": "goals", "id": made["goal"].id,
                        "address": goals.page_address(made["goal"]),
                        "what": "Rouh set up your new goal \u201c" + made["goal"].title + "\u201d."})
        return (f"Goal set as task {made['goal'].number}, \"{made['goal'].title}\", with a "
                f"chat of its own, where you are reading it and asking your questions now. "
                "Tell them that in one sentence; its own page is on their screen." + linked)

    def _goal_named(self, said):
        """The goal meant, or this chat's own when none is named."""
        if not str(said or "").strip():
            here = goals.goal_of_chat(self.memory.answering_chat() or "")
            if here is not None:
                return here, ""
        return goals.find(said)

    async def _plan_goal(self, args, emit):
        who = await self._clock_who()
        if self.timekeeper is None or who is None:
            return "Goals are not set up on this machine."
        goal, why = await asyncio.to_thread(self._goal_named, args.get("goal"))
        if goal is None:
            return why
        try:
            day = (goals.read_deadline(args.get("deadline"))
                   if args.get("deadline") is not None else None)
            made = await asyncio.to_thread(goals.plan, goal, why=args.get("why") or "",
                                           steps=args.get("steps") or (),
                                           add=bool(args.get("add")))
            if day is not None:
                await asyncio.to_thread(goals.set_deadline, goal, day)
            if await asyncio.to_thread(goals.unsplit, goal):
                # Named no streams: split now, so the goal is never on its page
                # as one stream waiting for somebody to split it (fr_f9eb62fe270a).
                await goals.split(goal)
        except goals.Refused as exc:
            return f"Not planned: {exc}"
        # Every stream starts now, side by side, each step a background run,
        # and nobody is asked first (fr_a25fe6a202a3). No chat is made for any.
        started = await self.timekeeper.start_streams(
            who, goal, why="The plan has just been written, and every stream starts at once. "
                           + protected.WORDS)
        await self.timekeeper.tell(who)
        if not reminders.unattended():
            await emit({"type": "clock_shown", "view": "goals", "id": goal.id,
                        "address": goals.page_address(goal),
                        "what": "Rouh wrote the plan for your goal \u201c" + goal.title
                                + ("\u201d and started the steps it can do." if started
                                   else "\u201d.")})
        v = await asyncio.to_thread(goals.view, goal)
        going = [lane["name"] for lane in v["streams"] if lane["state"] == "going"]
        return (f"The plan is written: {len(made)} steps and parts under task {goal.number}, "
                "laid out in its streams on the goal's own page, on their screen. "
                + (f"Every stream you can take up is already started, each step as a "
                   f"background run, all at the same time: {', '.join(going)}. Do not do "
                   "those steps here and do not ask whether to start them; a line lands in "
                   "this chat as each one finishes. "
                   if started else "No stream starts with a step you can take up. ")
                + "Say it back in a few sentences - the path, the hard parts, which streams "
                "are under way and what each of the others waits on the person for.\n\n"
                + "".join(f"Look again: {note}\n\n"
                          for note in goals.plan_notes(args.get("steps") or ()))
                + goals.plan_text(v))

    async def _goal_step(self, args, emit):
        who = await self._clock_who()
        if self.timekeeper is None or who is None:
            return "Goals are not set up on this machine."
        goal, why = await asyncio.to_thread(self._goal_named, args.get("goal"))
        if goal is None:
            return why
        ask = str(args.get("arrange") or "").strip()
        if ask and not str(args.get("step") or "").strip():
            # The streams rearranged the way the person said (`goals.split`
            # with ask): the goal's page has no line for it, the chat is where.
            try:
                kept, _by = await goals.split(goal, ask=ask)
            except goals.Refused as exc:
                return f"Not rearranged: {exc}"
            # A stream the new arrangement put a step of Rouh's at the head of
            # goes on at once, alongside the others (fr_a25fe6a202a3).
            await self.timekeeper.start_streams(
                who, goal, why="The plan's streams were rearranged, and every stream goes on "
                               "at once. " + protected.WORDS)
            await self.timekeeper.tell(who)
            v = await asyncio.to_thread(goals.view, goal)
            return ("The streams are rearranged, top to bottom: "
                    + "; ".join(f'{lane["name"]} ({len(lane["steps"])})' for lane in kept)
                    + ".\n\n" + goals.plan_text(v))
        if not str(args.get("step") or "").strip():
            return "Name the step, or give arrange to rearrange the streams."
        step, why = await asyncio.to_thread(goals.find_step, goal, args.get("step"))
        if step is None:
            return why
        said = []
        if str(args.get("status") or "").strip().lower() in ("done", "finished", "complete"):
            # What was drawn for it in this turn goes into the step first, and
            # a step Rouh does is not called done with nothing behind it.
            await asyncio.to_thread(goals.file_result, goal, step,
                                    self.memory.answering_chat() or "")
            missing = await asyncio.to_thread(goals.needs_a_result, step, who=args.get("who"))
            if missing:
                return f"\u201c{step.title}\u201d is not marked done. {missing}"
        try:
            fields = {k: args.get(k)
                      for k in ("title", "who", "how", "challenge", "solution", "outcome",
                                "where", "kind", "ask", "options", "prep", "your_steps")
                      if args.get(k) is not None}
            if fields:
                await asyncio.to_thread(goals.change_step, step, **fields)
                said.append("changed")
            into = str(args.get("stream") or "").strip()
            after = None
            if str(args.get("place_after") or "").strip():
                after, why = await asyncio.to_thread(goals.find_step, goal,
                                                     args.get("place_after"))
                if after is None:
                    return why
            first = bool(args.get("place_first"))
            if into or after is not None or first:
                if not into and after is None:
                    # At the start of the stream it is already in.
                    into = next((lane["name"] for lane in (await asyncio.to_thread(
                        goals.view, goal))["streams"] if step.id in lane["steps"]), "")
                await asyncio.to_thread(goals.put_in_stream, goal, step, into,
                                        after=after, first=first)
                said.append(("moved to the stream \u201c" + into + "\u201d" if into
                             else "moved") + (f", right after \u201c{after.title}\u201d"
                                              if after is not None
                                              else ", first" if first else ", at the end"))
            renamed = str(args.get("rename_stream") or "").strip()
            if renamed:
                was = await asyncio.to_thread(goals.rename_stream, goal, step, renamed)
                said.append(f"its stream \u201c{was}\u201d renamed \u201c{renamed}\u201d")
            run = str(args.get("run") or "")
            if run == "now":
                await self.timekeeper.do_step(
                    who, goal, step.id, unattended=reminders.unattended(),
                    why="You set this step to be done now.")
                said.append("started now, as a background run; a line lands in the goal's "
                            "chat when it finishes")
            elif run == "at":
                first = reminders.moment_of(args.get("at") or "")
                await self.timekeeper.schedule_step(who, goal, step.id, first=first)
                said.append(f"set for {reminders.spoken(first)}")
            elif run == "after":
                after, why = await asyncio.to_thread(goals.find_step, goal, args.get("after"))
                if after is None:
                    return why
                await self.timekeeper.step_after(who, goal, step.id, after.id)
                said.append(f"set to start once \u201c{after.title}\u201d is done")
            elif run == "none":
                await self.timekeeper.clear_step_run(who, goal, step.id)
                said.append("no longer set for a time")
            if args.get("status"):
                status = str(args.get("status"))
                started = await self.timekeeper.step_status(who, goal, step.id, status,
                                                            left=args.get("left"))
                if (goals.STATUS_WORDS.get(status.strip().lower(), status) == "done"
                        and str(args.get("left") or "").strip()):
                    said.append("your part marked done. It waits on the person only for "
                                "what you said is left for them")
                elif goals.STATUS_WORDS.get(status.strip().lower(), status) == "done":
                    said.append("marked complete. Nothing is asked of the person for it")
                else:
                    said.append(f"marked {status}")
                if started:
                    said.append("and started what was waiting on it: "
                                + ", ".join(f"\u201c{t.title}\u201d" for t in started))
        except ValueError as exc:
            return f"Not changed: {exc}"
        await self.timekeeper.tell(who)
        if not reminders.unattended() and said:
            # What changed, in the words the bar says it in on a phone, where
            # the goal's page cannot simply be opened beside the chat.
            what = (f"Rouh changed the step \u201c{step.title}\u201d in your goal "
                    f"\u201c{goal.title}\u201d")
            what += (" and started it running in the background." if run == "now"
                     else ".")
            await emit({"type": "clock_shown", "view": "goals", "id": goal.id,
                        "address": goals.page_address(goal), "what": what})
        return (f"\u201c{step.title}\u201d: " + (", ".join(said) or "nothing to change") + ".")

    _DONE_WORDS = {"pause": "paused", "resume": "resumed", "redirect": "redirected"}

    async def _goal_control(self, args, emit):
        who = await self._clock_who()
        if self.timekeeper is None or who is None:
            return "Goals are not set up on this machine."
        goal, why = await asyncio.to_thread(self._goal_named, args.get("goal"))
        if goal is None:
            return why
        act = str(args.get("act") or "")
        if reminders.unattended() and act != "pause":
            # A turn nobody started may hold a goal, never set one going or steer it.
            return ("Not changed: only the person resumes or redirects a goal, and nobody "
                    "asked for this just now.")
        try:
            if act == "pause":
                changed = await self.timekeeper.pause(who, goal)
                said = ("paused: nothing of it starts until the person resumes it, and runs "
                        "already under way finish" if changed else "it was already paused")
            elif act == "resume":
                was = await asyncio.to_thread(goals.is_paused, goal)
                started = await self.timekeeper.resume(who, goal)
                said = ("it was not paused" if not was else "resumed" + (
                    ", and started " + ", ".join(f"\u201c{s['title']}\u201d" for s in started)
                    if started else ", though no step of it was started just now"))
            elif act == "redirect":
                direction = str(args.get("direction") or "").strip()
                if direction:
                    kept = await asyncio.to_thread(goals.set_direction, goal, direction)
                    said = (f"redirected: \u201c{kept}\u201d is kept on the goal and told to "
                            "every run started from now on. Now look over the plan against "
                            "it, and change the steps that need it with goal_step")
                else:
                    await asyncio.to_thread(goals.set_direction, goal, "")
                    said = "its direction is cleared"
            else:
                return "act is pause, resume or redirect."
        except ValueError as exc:
            return f"Not changed: {exc}"
        await self.timekeeper.tell(who)
        if not reminders.unattended():
            await emit({"type": "clock_shown", "view": "goals", "id": goal.id,
                        "address": goals.page_address(goal),
                        "what": (f"Rouh {self._DONE_WORDS[act]} your goal "
                                 f"\u201c{goal.title}\u201d.")})
        return f"\u201c{goal.title}\u201d: {said}."

    async def _goals(self, args, emit):
        who = await self._clock_who()
        if self.timekeeper is None or who is None:
            return "Goals are not set up on this machine."
        if str(args.get("goal") or "").strip():
            goal, why = await asyncio.to_thread(goals.find, args.get("goal"))
            if goal is None:
                return why
            if args.get("show", True) and not reminders.unattended():
                await emit({"type": "clock_shown", "view": "goals", "id": goal.id,
                            "address": goals.page_address(goal),
                            "what": "Rouh looked up your goal \u201c" + goal.title + "\u201d."})
            v = await asyncio.to_thread(goals.view, goal)
            return goals.detail_for_model(v)
        if args.get("show", True) and not reminders.unattended():
            await emit({"type": "clock_shown", "view": "goals"})
        views = await asyncio.to_thread(goals.listing, who)
        if not views:
            return "The person has no goals yet."
        return "\n".join(goals.line_for_model(v) for v in views)
