"""The registry's heartbeat tools: the owner's control of the heartbeat, the quests it carries, and the tools
offered only inside a beat.

`ClockworkHeartbeatTools` is one of the parts `ClockworkTools` (`clockwork.py`) is made of. Its tools are declared
through the registry's `_own` in two runs, `_quest_tools` (the heartbeat and its quests) and `_beat_tools` (a
beat's own), because the payment and shipping tools (`clockwork_buying.py`) stand between them in the registry's
order; the handlers follow. `_beater`, the running heartbeat, and `_whose_turn`, whose turn this is, are what the
payment and shipping tools and the registry's other tools ask as well, through `self`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio

from .. import heartbeat, protected, untrusted


class ClockworkHeartbeatTools:
    """Tools for the heartbeat (`rouh/heartbeat.py`) and its quests (`rouh/quests.py`): declared, then run."""

    def _quest_tools(self) -> None:
        """The owner's control of the heartbeat and of the quests it carries."""
        from ..tools import FAMILY

        area = {"area": "heartbeat"}
        self._own(
            "heartbeat",
            "The heartbeat: Rouh's own turn that nobody asked for, part of Rouh's arsenal. "
            "Every interval in ‹owner›'s working hours, and when a job or run finishes or mail "
            "comes into Rouh's own inbox, it does its duties in its own chat, Heartbeat (what "
            "waits on ‹owner›, unreported jobs and runs, Rouh's own mail, the calendar ahead, "
            "Rouh's goal steps), and works on each quest it carries in that quest's own chat "
            "(see quest). Use it when ‹owner› asks about it or to "
            "change it: status (what it is doing, its duties, what waits for ‹his› yes, the "
            "quests it carries); pause and resume (\"pause the heartbeat\"); beat_now; set "
            "(interval_minutes, daily_cap in dollars across every beat, hours, wakes, skip, "
            "messages, and the duties: duty_on and duty_off by id, add_duty with its text, "
            "or duties as the whole list, and extra, ‹his› own words); answer (an approval: "
            "id, its decision's number, yes or no, and his_words, what ‹he› said in this "
            "conversation that is this answer: it goes the way the decisions tool answers, and "
            "only ‹his› own words answer it); approvals (what waits for ‹his› yes, "
            "each by its decision's number); "
            "delete_approval (ids: the decisions' numbers to delete, only when ‹owner› asks: gone for good, "
            "neither a yes nor a no, so nothing it describes runs). Its page is Settings, "
            "Heartbeat.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["status", "pause", "resume", "beat_now",
                                                      "set", "answer", "approvals",
                                                      "delete_approval"]},
                "interval_minutes": {"type": "integer"},
                "daily_cap": {"type": "number", "description": "Dollars a day, such as 3."},
                "hours": {"type": "object", "description": "work_from, work_to (the timer "
                          "beats between them), quiet_on, quiet_from, quiet_to (nothing beats "
                          "then); times as 08:00."},
                "wakes": {"type": "object", "description": "timer, runs, mail: true or false."},
                "skip": {"type": "object", "description": "busy, nothing_new, "
                         "nothing_new_hours, nothing_on."},
                "messages": {"type": "object", "description": "per_hour, per_day, quiet_on, "
                             "quiet_from, quiet_to, summary_at, and worth: {needs_yes, "
                             "needs_human, earned, broken, summary} true or false."},
                "duty_on": {"type": "array", "items": {"type": "string"}},
                "duty_off": {"type": "array", "items": {"type": "string"}},
                "add_duty": {"type": "string"},
                "duties": {"type": "array", "items": {"type": "object"},
                           "description": "The whole list: {id, text, on}."},
                "extra": {"type": "string", "description": "What else to do, in ‹his› words."},
                "id": {"type": "integer", "description": "answer: its decision's number, as in "
                                                         "Decision 351."},
                "ids": {"type": "array", "items": {"type": "integer"},
                        "description": "delete_approval: their decisions' numbers."},
                "answer": {"type": "string", "enum": ["yes", "no"]},
                "his_words": {"type": "string", "description": "answer: what ‹he› said last in "
                              "this conversation that is this answer, quoted exactly."},
                "confirmed_risk": {"type": "string", "description": "answer: the risk ‹he› "
                                   "confirmed in plain words, when the answer said to confirm it."},
            }, "required": ["action"]},
            self._heartbeat, brief="The heartbeat: status, pause, resume, beat now, settings, duties, approvals", **area)
        quest_schema = {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["list", "status", "create", "edit", "brief",
                                                  "ledger", "set", "pause", "resume",
                                                  "beat_now", "reset", "delete", "goals"]},
            "goals": {"type": "array", "items": {"type": "string"},
                      "description": "goals: the numbers of the goals this quest is for, the "
                                     "whole list. A permission on the quest (read, edit, "
                                     "decide) reaches them and what is under them."},
            "confirm": {"type": "boolean",
                        "description": "reset and delete: true once ‹owner› said yes."},
            "once_while_paused": {"type": "boolean",
                                  "description": "beat_now: true only when ‹owner› said to check "
                                                 "a paused quest once anyway; it stays paused."},
            "task": {"type": "string", "enum": ["keep", "archive", "delete"],
                     "description": "delete: what becomes of its task. keep: a task with its "
                                    "files; archive: out of the lists with its files; delete: "
                                    "gone with its files and steps. Ask ‹owner›."},
            "quest": {"type": "string", "description": "Its number, the task's, as said "
                      "(\"89\" or \"eighty-nine\"), or words of its title."},
            "title": {"type": "string"}, "goal": {"type": "string"},
            "rules": {"type": "string"}, "plan": {"type": "string"},
            "notebook": {"type": "string"},
            "start": {"type": "string", "description": "A day, 2026-11-03."},
            "end": {"type": "string", "description": "Its last day, 2026-11-03, or none."},
            "budget": {"type": "number"}, "spend_cap": {"type": "number"},
            "extend_days": {"type": "integer"}, "carried": {"type": "boolean"},
            "part": {"type": "string", "enum": ["goal", "rules", "plan", "notebook", "title"]},
            "text": {"type": "string"},
            "mode": {"type": "string", "enum": ["replace", "append"]},
            "direction": {"type": "string", "enum": ["in", "out"]},
            "amount": {"type": "number"},
            "currency": {"type": "string"},
            "what": {"type": "string"},
        }, "required": ["action"]}
        self._own(
            "quest",
            "Quests: the long-term projects the heartbeat carries, such as a quest "
            "\"Can Rouh earn more than it spends?\". Each quest is a numbered task tagged "
            "Quest, with its goal, rules, plan and notebook as files in the task, its own chat, "
            "and a record of its money and dates. Name one by its task number, as ‹owner› says "
            "it (\"eighty-nine\" is 89), or by words of its title. list (one line each); "
            "status (its brief, money and dates); create (title, goal, rules, plan, start and "
            "end as 2026-11-03, budget, spend_cap a card purchase, carried; it starts today "
            "with no end and a 50 dollar cap unless said, and makes its task and chat); edit "
            "(any of title, goal, rules, plan, notebook, start, end, budget, spend_cap, "
            "carried, in one call); brief (one part, text, mode replace or append); ledger "
            "(money in or out ‹he› reports: direction, amount, currency, what), or ledger with "
            "no amount to read it; set (budget, spend_cap, start, end, extend_days, carried); "
            "pause; resume; beat_now (Check now: one beat on it, queued at once and run even "
            "outside its hours, never a resume; a paused quest only with once_while_paused "
            "true once ‹owner› says to check it once anyway); reset (start it again from beat 1: keeps its goal, "
            "rules, dates and budget, clears its beats, plan, notebook, ledger, waiting "
            "approvals, next beat and money); delete (it and its beats, ledger and approvals, "
            "and its task kept, archived or deleted as ‹owner› says; runs it started are kept). "
            "Only when ‹owner› asks: call reset or delete first without confirm to hear what "
            "goes with it, tell ‹him›, ask ‹him› for delete whether to keep the task's files, and "
            "call again with confirm true (and task) once ‹he› says. Its page is "
            "/quests/<number>; every quest is on /quests. goals (goals: their numbers, the whole "
            "list): the goals the quest is for, which whoever was let in to the quest reaches "
            "too.",
            quest_schema,
            self._quest, brief=FAMILY["quests"],
            **area)
        self._own(
            "long_work",
            "The old name of the quest tool, kept so a call made under it still works; use "
            "quest. It takes the same actions, and work for quest.",
            quest_schema,
            self._quest, brief=FAMILY["quests"], **area)

    def _beat_tools(self) -> None:
        """What a beat uses itself: ending it, asking, its quest's brief and ledger, its next time and its records."""
        from ..tools import FAMILY

        area = {"area": "heartbeat"}
        self._own(
            "heartbeat_end",
            "End this beat, exactly once, last. how nothing; note, a few lines kept "
            "silently for Rouh's next conversation with ‹owner›; or telegram, a message to "
            "‹his› phone, only with a reason ‹he› ticked as worth a message: needs_yes, "
            "needs_human (register, a captcha, pay, sign), earned (money came in), broken, "
            "or summary (the daily summary's beat only). Within ‹his› limits an hour and a day; "
            "one held back is kept as a note, and one in ‹his› quiet hours is sent when they "
            "end. duties: the ids of the duties you acted on. told: what you told ‹him› about, "
            "a few words each, and about: the subjects it was about, so ‹he› is never told twice.",
            {"type": "object", "properties": {
                "how": {"type": "string", "enum": ["nothing", "note", "telegram"]},
                "text": {"type": "string"},
                "reason": {"type": "string",
                           "enum": ["needs_yes", "needs_human", "earned", "broken", "summary"]},
                "approvals": {"type": "array", "items": {"type": "integer"},
                              "description": "The decisions' numbers of the queued approvals "
                                             "this message asks about, as in Decision 351."},
                "duties": {"type": "array", "items": {"type": "string"}},
                "told": {"type": "array", "items": {"type": "string"}},
                "about": {"type": "array", "items": {"type": "string"},
                          "description": "The subjects the note or message is about, such as "
                                         "\"task:182\" or \"run:3e003932\": they go on the one "
                                         "ledger of what ‹owner› was told."},
            }, "required": ["how"]},
            self._heartbeat_end, brief=FAMILY["beat"],
            **area)
        self._own(
            "heartbeat_ask",
            "Queue something a beat may not do by itself, for ‹owner›'s yes or no: a "
            "message or mail to anyone but ‹him› and, in a beat on a quest, the people who "
            "decide for or edit it (those you write to yourself), posting, publishing, sharing, spending, "
            "signing up, a refund, anything that cannot be undone. Give the exact tool and "
            "args that will run on a yes (and nothing else will), or leave tool out for a "
            "decision with nothing to run. Say exactly what would happen, to whom, why, "
            "and what it costs. duty: the id of the duty that raised it (a beat on a piece "
            "of work says the work by itself). blocking: other work waits on this answer.",
            {"type": "object", "properties": {
                "tool": {"type": "string"},
                "args": {"type": "object"},
                "what": {"type": "string"},
                "to_whom": {"type": "string"},
                "why": {"type": "string"},
                "cost": {"type": "string", "description": "Money and ‹owner›'s time, such as "
                                                          "\"$0, 2 minutes of yours\"."},
                "duty": {"type": "string"},
                "blocking": {"type": "boolean"},
            }, "required": ["what", "why", "cost"]},
            self._heartbeat_ask, brief=FAMILY["beat"], **area)
        self._own(
            "heartbeat_brief",
            "In a beat on a quest, keep its plan or notebook current (its files in its task). "
            "replace (the default) writes it whole; append adds a dated line. The plan is "
            "what is next and when; the notebook is what was found, decided and tried. Its "
            "goal and rules are ‹owner›'s.",
            {"type": "object", "properties": {
                "part": {"type": "string", "enum": ["plan", "notebook"]},
                "text": {"type": "string"},
                "mode": {"type": "string", "enum": ["replace", "append"]},
            }, "required": ["part", "text"]},
            self._heartbeat_brief, brief=FAMILY["beat"], **area)
        self._own(
            "heartbeat_ledger",
            "In a beat on a quest, write money into its ledger: "
            "direction in or out, amount, currency (USD unless said), what it was. Its model "
            "spend, its card charges and the Stripe payments from its links are counted by "
            "themselves; write what else was paid or earned.",
            {"type": "object", "properties": {
                "direction": {"type": "string", "enum": ["in", "out"]},
                "amount": {"type": "number"},
                "currency": {"type": "string"},
                "what": {"type": "string"},
            }, "required": ["direction", "amount", "what"]},
            self._heartbeat_ledger, brief=FAMILY["beat"], **area)
        self._own(
            "heartbeat_next",
            "Set your own next beat, in_minutes from now (5 to 1440), and why: a time on "
            "the plan, or when a run should be done. In a beat on a quest, it is the next "
            "beat on that quest.",
            {"type": "object", "properties": {
                "in_minutes": {"type": "integer"},
                "why": {"type": "string"},
            }, "required": ["in_minutes", "why"]},
            self._heartbeat_next, brief=FAMILY["beat"], **area)
        self._own(
            "heartbeat_thread",
            "Mark a Gmail thread in Rouh's own inbox as this beat's own, so new mail in it "
            "wakes a beat on it: on the quest, in a beat on one. Mail a beat sends "
            "is its own already.",
            {"type": "object", "properties": {"thread_id": {"type": "string"}},
             "required": ["thread_id"]},
            self._heartbeat_thread, brief=FAMILY["beat"], **area)
        self._own(
            "heartbeat_record",
            "Write one line of what this beat did about one subject onto that subject's own "
            "record: a task (\"task:182\"), a step (\"step:<id>\"), a run (\"run:<id>\"), a quest "
            "(\"quest:<id>\") or a mail thread (\"mail:<thread id>\"). The next beat about that "
            "subject is handed its last lines, and a beat about anything else is not. Write it "
            "only when you did something; title names the subject the first time.",
            {"type": "object", "properties": {
                "subject": {"type": "string"},
                "text": {"type": "string"},
                "title": {"type": "string"},
            }, "required": ["subject", "text"]},
            self._heartbeat_record, brief=FAMILY["beat"], **area)
        self._own(
            "heartbeat_reported",
            "Mark a finished run you have read and dealt with as reported, so no duty brings it "
            "up again; text, when given, goes on the run's record.",
            {"type": "object", "properties": {
                "run": {"type": "string"},
                "text": {"type": "string"},
            }, "required": ["run"]},
            self._heartbeat_reported, brief=FAMILY["beat"], **area)

    def _beater(self):
        return heartbeat.LIVE

    async def _whose_turn(self):
        from ..tenancy import Tenancy, speaker

        return speaker() or await asyncio.to_thread(Tenancy().only_person)

    async def _heartbeat(self, args, emit):
        beater = self._beater()
        if beater is None:
            return "The heartbeat is not running on this machine."
        who = await self._whose_turn()
        if who is None:
            return "Whose heartbeat? Nobody is signed in."
        action = str(args.get("action") or "status").strip().lower()
        if action not in ("status", "approvals") and (protected.away() or heartbeat.held()):
            # Nobody is watching this turn: the heartbeat is changed by the owner, not by
            # something scheduled and never by itself.
            return untrusted.ours("The heartbeat is changed only by ‹owner› ‹himself›, in a "
                                  "conversation; this turn is one nobody is watching.")
        try:
            if action == "status":
                return await beater.status(who)
            if action == "pause":
                return await beater.pause(who)
            if action == "resume":
                return await beater.resume(who)
            if action == "beat_now":
                return await beater.now(who)
            if action == "set":
                changes = {k: args[k] for k in ("interval_minutes", "daily_cap", "hours", "wakes",
                                                "skip", "messages", "duties", "extra")
                           if args.get(k) not in (None, "")}
                if args.get("duty_on") or args.get("duty_off") or args.get("add_duty"):
                    row = await asyncio.to_thread(heartbeat.ensure, who)
                    duties = changes.get("duties") or heartbeat.config_of(row)["duties"]
                    on = {str(d) for d in args.get("duty_on") or []}
                    off = {str(d) for d in args.get("duty_off") or []}
                    known = {d["id"] for d in duties}
                    unknown = (on | off) - known
                    if unknown:
                        return ("There is no duty " + ", ".join(sorted(unknown)) + ". The duties "
                                "are: " + ", ".join(sorted(known)) + ".")
                    duties = [{**d, "on": (d["id"] in on) or (d.get("on") and d["id"] not in off)}
                              for d in duties]
                    if args.get("add_duty"):
                        duties.append({"id": "", "text": str(args["add_duty"]), "on": True})
                    changes["duties"] = duties
                return await beater.settings(who, changes)
            if action == "answer":
                word = str(args.get("answer") or "").strip().lower()
                if word not in ("yes", "no"):
                    return "answer is yes or no."
                # By its decision's number, the only name it is given (`approval_ids_of`).
                number = args.get("id")
                found = await asyncio.to_thread(heartbeat.approval_ids_of, who, [number])
                if not found:
                    return f"There is no Decision {number} in the heartbeat's queue."
                # One answer path (191-02 package 1.4): the decisions tool's, so only the
                # person's own words answer it, its risk is confirmed and it has its undo
                # window. A model turn alone never says yes to a queued send or payment.
                return await self._decisions(
                    {"action": "answer", "id": number, "choice": [word],
                     "his_words": args.get("his_words") or "",
                     "confirmed_risk": args.get("confirmed_risk") or ""}, emit)
            if action == "approvals":
                rows = await asyncio.to_thread(heartbeat.waiting, who)
                if not rows:
                    return "Nothing waits for ‹owner›'s yes."
                numbers = await asyncio.to_thread(heartbeat._numbers_of, who.user_id,
                                                  who.org_id, [a.id for a in rows])
                return ("Waiting for ‹owner›'s yes:\n"
                        + "\n".join("- " + heartbeat.approval_line(a, numbers.get(str(a.id)))
                                     for a in rows))
            if action == "delete_approval":
                ids = args.get("ids") or ([args["id"]] if args.get("id") not in (None, "") else [])
                ids = ids if isinstance(ids, list) else [ids]
                found = await asyncio.to_thread(heartbeat.approval_ids_of, who, ids)
                if not found:
                    return ("None of those is a decision in the heartbeat's queue: "
                            + ", ".join(f"Decision {i}" for i in ids) + ".")
                return await beater.delete_approvals(who, list(found.values()))
        except ValueError as exc:
            return str(exc)
        return ("action is status, pause, resume, beat_now, set, answer, approvals or "
                "delete_approval.")

    async def _quest(self, args, emit):
        """The quest tool (and its old name, long_work): every quest is a task and a record
        (`rouh/quests.py`); what changes them is the owner's, in a conversation."""
        from .. import quests

        who = await self._whose_turn()
        if who is None:
            return "Whose quests? Nobody is signed in."
        action = str(args.get("action") or "list").strip().lower()
        if action not in ("list", "status") and (protected.away() or heartbeat.held()):
            return untrusted.ours("Quests are changed only by ‹owner› ‹himself›, in a "
                                  "conversation; this turn is one nobody is watching.")
        beater = self._beater()
        try:
            if action == "list":
                rows = await asyncio.to_thread(quests.all_of, who)
                if not rows:
                    return "The heartbeat carries no quests. Make one with create."
                return "\n".join(await asyncio.to_thread(lambda: [quests.line(w) for w in rows]))
            if action == "create":
                row = await asyncio.to_thread(
                    lambda: quests.create(who, title=args.get("title"), goal=args.get("goal"),
                                          rules=args.get("rules"), plan=args.get("plan"),
                                          start=args.get("start") or "", end=args.get("end") or "",
                                          budget=args.get("budget"),
                                          spend_cap=args.get("spend_cap"),
                                          carried=args.get("carried") is not False))
                if beater is not None:
                    await beater.quest_made(who, row)
                return (f"Made quest {row.task_number} “{row.title}”, {quests.period(row)}: "
                        f"task {row.task_number}, tagged Quest, with its goal, rules and plan "
                        "in it. The heartbeat works on it in its own chat; its page is "
                        f"{quests.address(row)}.")
            said_quest = args.get("quest") if args.get("quest") not in (None, "") else args.get("work")
            row = await asyncio.to_thread(quests.find, who, said_quest)
            if row is None:
                names = await asyncio.to_thread(
                    lambda: "; ".join(f"{w.task_number} {w.title}" for w in quests.all_of(who)))
                return "Which quest? Name it by its number: " + (names or "there is none.")
            if action == "status":
                return await asyncio.to_thread(quests.status, row)
            if action == "goals":
                try:
                    return await asyncio.to_thread(quests.set_goals, row, args.get("goals") or [])
                except ValueError as exc:
                    return f"Not done: {exc}"
            if action == "brief":
                said = await asyncio.to_thread(quests.write_brief, row, args.get("part"),
                                               args.get("text"), args.get("mode") or "replace")
            elif action == "edit":
                said = await asyncio.to_thread(self._quest_edit, row, args)
            elif action == "ledger":
                if args.get("amount") in (None, ""):
                    return await asyncio.to_thread(quests.ledger_lines, row)
                entry = await asyncio.to_thread(
                    lambda: quests.ledger_add(who, row.id, direction=args.get("direction"),
                                              amount=args.get("amount"),
                                              currency=args.get("currency") or "USD",
                                              what=args.get("what"), by="owner"))
                said = (f"In quest {row.task_number}'s ledger: {entry.direction} {entry.amount} "
                        f"{entry.currency}, {entry.what}.")
            elif action == "set":
                said = await asyncio.to_thread(
                    lambda: quests.settings(row, budget=args.get("budget"),
                                            spend_cap=args.get("spend_cap"),
                                            end=args.get("end"), start=args.get("start"),
                                            extend_days=args.get("extend_days"),
                                            carried=args.get("carried")))
            elif action in ("pause", "resume"):
                if beater is None:
                    return "The heartbeat is not running on this machine."
                return await beater.work_state(who, row.id, paused=action == "pause")
            elif action == "beat_now":
                if beater is None:
                    return "The heartbeat is not running on this machine."
                try:
                    return await beater.work_now(
                        who, row.id, while_paused=args.get("once_while_paused") is True,
                        where="chat")
                except ValueError as exc:
                    return str(exc)
            elif action in ("reset", "delete"):
                went = quests.tally_words(await asyncio.to_thread(quests.tally, row))
                fate = str(args.get("task") or "").strip().lower()
                if args.get("confirm") is not True or (action == "delete" and not fate):
                    if action == "reset":
                        return (f"Nothing is changed yet. A reset of quest {row.task_number} "
                                f"“{row.title}” clears {went}, its plan, its notebook and its "
                                "next beat, and its money starts again from nothing; its goal, "
                                "rules, dates and budget are kept. Tell ‹owner› exactly that, "
                                "and call again with confirm true once ‹he› says yes.")
                    return (f"Nothing is deleted yet. Deleting quest {row.task_number} "
                            f"“{row.title}” takes away {went}, its next beat and its record. "
                            "Runs it started are kept. Ask ‹owner› what becomes of task "
                            f"{row.task_number}: keep it with its files, archive it with its "
                            "files, or delete it with its files and steps. Then call again "
                            "with confirm true and task keep, archive or delete.")
                if action == "reset":
                    said = await asyncio.to_thread(quests.reset, row)
                else:
                    said = await asyncio.to_thread(quests.remove, row, fate)
            else:
                return ("action is list, status, create, edit, brief, ledger, set, pause, "
                        "resume, beat_now, reset or delete.")
        except ValueError as exc:
            return str(exc)
        if beater is not None:
            beater.poke()
            await beater._changed()
        return said

    @staticmethod
    def _quest_edit(row, args: dict) -> str:
        """Any of a quest's fields in one go: its words, then its money and dates."""
        from .. import quests

        said = []
        for part in ("title", "goal", "rules", "plan", "notebook"):
            if args.get(part) is not None:
                said.append(quests.write_brief(row, part, str(args.get(part)), "replace"))
        if any(args.get(k) not in (None, "") for k in ("budget", "spend_cap", "start", "end",
                                                       "extend_days")) \
                or args.get("carried") is not None:
            said.append(quests.settings(row, budget=args.get("budget"),
                                        spend_cap=args.get("spend_cap"), start=args.get("start"),
                                        end=args.get("end"), extend_days=args.get("extend_days"),
                                        carried=args.get("carried")))
        if not said:
            raise ValueError("Say what to change: title, goal, rules, plan, notebook, start, "
                             "end, budget, spend_cap or carried.")
        return " ".join(said)

    async def _heartbeat_end(self, args, emit):
        beater = self._beater()
        if beater is None:
            return "The heartbeat is not running."
        return await beater.end(args.get("how"), args.get("text") or "", args.get("reason") or "",
                                args.get("approvals"), args.get("duties"), args.get("told"),
                                args.get("about"))

    async def _heartbeat_ask(self, args, emit):
        beater = self._beater()
        if beater is None:
            return "The heartbeat is not running."
        return await beater.ask(tool=args.get("tool") or "", args=args.get("args"),
                                what=args.get("what") or "", to_whom=args.get("to_whom") or "",
                                why=args.get("why") or "", cost=args.get("cost") or "",
                                blocking=bool(args.get("blocking")),
                                known=lambda name: name in self._handlers,
                                duty=args.get("duty") or "")

    async def _heartbeat_brief(self, args, emit):
        beater = self._beater()
        if beater is None:
            return "The heartbeat is not running."
        return await beater.brief(args.get("part"), args.get("text"), args.get("mode") or "replace")

    async def _heartbeat_ledger(self, args, emit):
        beater = self._beater()
        if beater is None:
            return "The heartbeat is not running."
        return await beater.ledger(args.get("direction"), args.get("amount"),
                                   args.get("currency") or "USD", args.get("what"))

    async def _heartbeat_next(self, args, emit):
        beater = self._beater()
        if beater is None:
            return "The heartbeat is not running."
        return await beater.next_beat(args.get("in_minutes"), args.get("why") or "")

    async def _heartbeat_thread(self, args, emit):
        beater = self._beater()
        if beater is None:
            return "The heartbeat is not running."
        return await beater.thread(args.get("thread_id"))

    async def _heartbeat_record(self, args, emit):
        beater = self._beater()
        if beater is None:
            return "The heartbeat is not running."
        return await beater.record(args.get("subject") or "", args.get("text") or "",
                                   args.get("title") or "")

    async def _heartbeat_reported(self, args, emit):
        beater = self._beater()
        if beater is None:
            return "The heartbeat is not running."
        return await beater.reported(args.get("run") or "", args.get("text") or "")
