"""The registry's tools for one job already started, and the one program's own.

`OneProgramTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. First what is done with one job,
whether it is a worker of the crew or a run of the one program: looked at, answered, its log read, what it changed,
tidied away, stopped. A job's permission question is held in scheduled work (`_held_for_permission`). Then `_one_tools`,
which declares the one program's tools, the robot's among them, and the handlers those tools run; every question to the
program goes through `_one_ask`. The registry calls the declaration in its own order, `rouh/runtime.py` calls it again
once Rouh is paired with the program, and the registry holds the program's client (`self.one`) and the crew. Starting a
job and listing them are in `jobs.py`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import contextlib
import json

from .. import browser_handoff, mail_turn, protected, runfiles, runs, untrusted
from ..one_client import OneRefused, OneUnavailable, describe_entries


class OneProgramTools:
    """Tools for one job already started, and for the one program's runs."""

    # --- jobs that are runs of the one program (stage 5) -----------------------
    #
    # `_one_on` lived here and asked whether the program was reachable before
    # each of the four verbs decided where to send its work. Deciding that is
    # `starting.start`'s, in one place, since step five.

    def _is_one_run(self, job_id: str) -> bool:
        """Whether that job is a run of the one program rather than a worker here.

        The register answers it: a run of the program carries the policy "one"
        and a worker carries the mode it was started in, so the row says which
        it is even when the program is not reachable this instant. A run the
        register has never heard of is nobody's, and matching an id against
        what the crew happens to hold - which is what this did until step five
        - was a guess dressed as an answer.
        """
        return bool(runs.is_one_run(str(job_id)))

    async def _look_at_one_run(self, job_id: str, lines: int) -> str:
        got, why = await self._one_ask("run", run=job_id, entries=0)
        if got is None:
            return why
        run = got.get("run") or {}
        screen = (got.get("screen") or "").splitlines()[-lines:]
        said = {"id": run.get("id"), "title": run.get("title"),
                "status": _one_word(run), "where": "the one program"}
        # A step it handed to the live browser, read out of its last message
        # whole, and how it is carried on (`browser_handoff`). Ahead of the
        # screen, which is what the cut below takes when there is too much.
        handoff = browser_handoff.find(run.get("last_message"))
        if handoff is not None and run.get("state") == "idle":
            said.update(browser_handoff.for_a_row(handoff), status="waiting")
        said.update(last_message=str(run.get("last_message") or "")[:1500],
                    screen="\n".join(screen))
        return json.dumps(said)[:8000]

    async def _look_at_task(self, args, emit):
        if not await asyncio.to_thread(_jobs_on_their_side, [{"id": str(args.get("id") or "")}]):
            return untrusted.ours(f"There is no job {args.get('id')} to look at here.")
        if self._is_one_run(args["id"]):
            return await self._look_at_one_run(args["id"], int(args.get("lines") or 120))
        seen = await self.crew.describe(args["id"], lines=int(args.get("lines") or 120))
        # A step it handed to the live browser, as its report kept it on the
        # job: a screen wraps a long address, and this is the whole of it.
        handoff = (browser_handoff.from_dict((seen.get("meta") or {}).get("handoff"))
                   if seen.get("status") == "done" else None)
        if handoff is not None:
            # First, so the cut at the end never takes it.
            seen = {**browser_handoff.for_a_row(handoff), **seen, "status": "waiting",
                    "question": handoff.line(400)}
        await emit(
            {
                "type": "task",
                "id": seen.get("id"),
                "status": seen.get("status"),
                "title": seen.get("title"),
                "detail": (seen.get("question") or seen.get("last_line") or "")[:160],
            }
        )
        return json.dumps(seen)[:8000]

    #: How long a run's terminal is given to draw what it did with a message
    #: before the screen is read back. The same pause the crew's answer takes,
    #: for the same reason: a screen read the instant after a paste shows the
    #: paste and nothing else.
    AFTER_A_MESSAGE = 1.5

    async def _say_to_one_run(self, run_id: str, text: str, *,
                              files: list[dict] | None = None) -> str:
        """Put a message into a run of the one program, as a terminal does.

        Since 19 September 2026 the voice may send ``say``, which is the same
        message ``one say`` sends from a terminal: it lands at the run's own
        prompt, or is queued and handed over at the end of its turn, or starts
        a run that had ended and carries it on. Until then this refused, and
        the person - who was in the room - could not answer a run that was
        waiting on them.
        """
        fields = {"files": runfiles.wire(files)} if files else {}
        # Written before the words go, so a turn that ends at once still
        # answers here (`runs.asked_from`).
        await self._asked_from(run_id)
        got, why = await self._one_ask("say", run=run_id, text=text, **fields)
        if got is None:
            return why
        await asyncio.sleep(self.AFTER_A_MESSAGE)
        seen, _ = await self._one_ask("run", run=run_id, entries=0)
        run = (seen or {}).get("run") or {}
        screen = (seen or {}).get("screen") or ""
        return json.dumps({"id": run.get("id") or run_id, "where": "the one program",
                           "sent": text[:500], "how": got.get("how"),
                           **({"files": [f["name"] for f in files]} if files else {}),
                           "status": _one_word(run) if run else
                           "unknown: the program did not say how it is now",
                           "now": "\n".join(screen.splitlines()[-30:])})[:6000]

    async def _waiting_on_permission(self, run_id: str) -> str:
        """The permission or approval question a run or a job is waiting on, or "".

        Answering one is the person's while nobody is watching
        (`protected.GUARDRAILS`). A question the one program holds for the run
        is always one; a question on the run's own screen is one when it reads
        like one. When it cannot be told, it is taken to be one.
        """
        try:
            if self._is_one_run(run_id):
                asked, why = await self._one_ask("questions")
                if asked is None:
                    return why or "the program could not say what the run is waiting on"
                for q in asked.get("questions") or ():
                    if str(q.get("run") or "") == run_id and q.get("open", True):
                        return str(q.get("text") or "a question the program holds")
                row = await asyncio.to_thread(runs.get, run_id)
                waiting = str(getattr(row, "question", "") or "") \
                    if row is not None and getattr(row, "state", "") == "waiting" else ""
                return waiting if protected.asks_permission(waiting) else ""
            seen = await self.crew.describe(run_id, lines=40)
            question = str(seen.get("question") or "") if seen.get("asking") else ""
            return question if protected.asks_permission(question) else ""
        except Exception as exc:  # noqa: BLE001 - unknown is refused, not guessed
            return f"what it is waiting on could not be read ({exc})"

    async def _held_for_permission(self, run_id: str, args=None) -> str:
        """Why answering a run's permission question is held in scheduled work, or "".

        It goes on the person's own words stored with the scheduled item, as `his_words`,
        and never on what an email, a page, a file or a tool's result said
        (`protected.own_words`, Petar, 21 October 2026)."""
        from .. import chief_guess

        if chief_guess.GUESSED.get():
            question = await self._waiting_on_permission(run_id)
            if question:
                return untrusted.ours(f"Nothing was sent to {run_id}: it waits for the owner's own answer "
                                      f"({' '.join(question.split())[:160]}), and the message this turn answers was drafted and "
                                      "sent by Rouh. Say in this chat what it asks and what you would answer.")
            await asyncio.to_thread(chief_guess.touched, run_id)
            return ""
        if not protected.away():
            return ""
        question = await self._waiting_on_permission(run_id)
        if not question:
            return ""
        held = protected.own_words(f"Answering what {run_id} is waiting on "
                                   f"({' '.join(question.split())[:160]})", args or {})
        return untrusted.ours(held) if held else ""

    async def _reply_to_task(self, args, emit):
        held = await self._held_for_permission(str(args.get("id") or ""), args)
        if held:
            return held
        await self._his_words_to(str(args.get("id") or ""))
        if self._is_one_run(args["id"]):
            return await self._say_to_one_run(args["id"], str(args.get("answer") or ""))
        await self._asked_from(str(args["id"]))
        mate = await self.crew.answer(args["id"], args["answer"])
        await asyncio.sleep(1.5)  # let the screen redraw before reading it back
        try:
            seen = await self.crew.describe(args["id"], lines=40)
            asking = bool(seen.get("asking"))
            after = seen.get("question") if asking else seen.get("last_line", "")
        except Exception:
            asking, after = False, ""
        # The row on screen, straight away. A job that has been answered is not
        # waiting any more, and nothing else was telling the page so: the
        # answer changes the row here rather than through a hook, and the
        # question stayed red on the task list until the next thing happened to
        # come along. `stop_task` has always said so; this never did.
        runs.note(str(mate.id), question=(after[:400] if asking else None),
                  detail=(after or "")[:160])
        await emit({"type": "task", "id": mate.id, "status": mate.status,
                    "title": mate.title, "detail": (after or "")[:160],
                    "asking": asking, "options": []})
        return json.dumps(
            {"id": mate.id, "status": mate.status, "sent": args["answer"], "now": after[:200]}
        )

    async def _read_one_run_log(self, job_id: str, lines: int) -> str:
        """What a run of the program has done, not only what is on its screen.

        `look_at_task` answers "what is it doing"; this answers "what has it
        done". Until 19 September 2026 both answered the same thing, the
        visible screen, so a run whose first hour had scrolled off the top
        could not be asked about it - while the program had been sending its
        whole history with every `run` message all along.

        The history is trimmed from its oldest line until the answer fits,
        rather than the answer being cut in half, so what arrives is always
        valid JSON.
        """
        got, why = await self._one_ask("run", run=job_id, entries=max(40, lines))
        if got is None:
            return why
        run = got.get("run") or {}
        entries = got.get("entries") or []
        answer = {"id": run.get("id"), "title": run.get("title"),
                  "status": _one_word(run), "where": "the one program",
                  "history": describe_entries(entries, limit=lines),
                  "last_message": str(run.get("last_message") or "")[:1500],
                  "screen_now": "\n".join((got.get("screen") or "").splitlines()[-40:])}
        while len(json.dumps(answer)) > 8000 and entries:
            entries = entries[1:]
            answer["history"] = describe_entries(entries, limit=lines)
        return json.dumps(answer)

    async def _read_task_log(self, args, emit):
        if self._is_one_run(args["id"]):
            return await self._read_one_run_log(args["id"], int(args.get("lines") or 200))
        text = await self.crew.tail_log(args["id"], int(args.get("lines") or 200))
        return text[-8000:]

    async def _what_changed(self, args, emit):
        if self._is_one_run(args["id"]):
            got, why = await self._one_ask("run", run=args["id"], entries=0)
            if got is None:
                return why
            run = got.get("run") or {}
            return json.dumps({"id": run.get("id"), "where": "the one program",
                               "saved_to_main": run.get("landed"), "files": run.get("files") or [],
                               "not_saved_because": run.get("land_reason")})[:6000]
        return json.dumps(await self.crew.changes(args["id"]))[:6000]

    async def _tidy_tasks(self, args, emit):
        out = await self.crew.tidy(
            args.get("id"), delete_branch=bool(args.get("delete_branch"))
        )
        for row in out.get("removed", []):
            await emit({"type": "task", "id": row["id"], "status": "killed",
                        "title": row.get("title"), "detail": "cleaned up"})
        return json.dumps(out)[:3000]

    async def _stop_task(self, args, emit):
        if self._is_one_run(args["id"]):
            got, why = await self._one_ask("stop", run=args["id"],
                                           **{"from": self._stop_source("stop_task"),
                                              "why": str(args.get("why") or "")[:400]})
            if got is None:
                return why
            await emit({"type": "task", "id": args["id"], "status": "killed", "detail": "stopped"})
            return json.dumps({"id": args["id"], "status": "stopping", "where": "the one program"})
        mate = await self.crew.kill(args["id"])
        await emit(
            {"type": "task", "id": mate.id, "status": mate.status,
             "title": mate.title, "detail": "stopped"}
        )
        return json.dumps({"id": mate.id, "status": mate.status})

    # --- the one program -----------------------------------------------------
    #
    # The voice is one of the one program's four places, and the program itself
    # decides what the voice may do there: start an ordinary run, say something
    # to one, stop one, answer a question yes or no, take or hand back a run a
    # terminal watches. A refusal comes back in the program's own words.
    #
    # Saying something to a run arrived on 19 September 2026: the person wants
    # to drive every run from the voice as they drive their own background
    # workers, so look_at_task, read_task_log, reply_to_task and stop_task all
    # work on a run of the program, and one_say is the same thing under the
    # name the person uses when they name the program.

    def _one_tools(self) -> None:
        from ..tools import BILLING_PROPERTY, BOXES_PROPERTY, FAMILY, HAND_OVER, HAND_OVER_BRIEF, RUN_MODEL_PROPERTY

        run_id = {"type": "string", "description": "The run's id, or its first few characters."}
        self._own(
            "one_runs",
            "The one program's runs: what is open, what each is doing, and any question "
            "one is waiting on the person for. The one program holds runs of Claude Code "
            "that a terminal can take over; they are not your background jobs "
            "(check_tasks). Use it when asked about the program, 'one', or 'my runs'.",
            {"type": "object", "properties": {}},
            self._one_runs,
            brief=FAMILY["one_runs"],
        )
        self._own(
            "one_start",
            "Start a run in the one program: Claude Code working in the person's workspace, "
            "under the program's rules on what it may do, which a terminal can take over. "
            "Only when the person asks for it there by name ('in one', 'as a run', 'in the "
            "program'); otherwise work goes where it always does. Returns the run's id at once. "
            + HAND_OVER,
            {
                "type": "object",
                "properties": {
                    "brief": {"type": "string", "description": HAND_OVER_BRIEF},
                    "title": {"type": "string", "description": "Four or five words for the run."},
                    "agent": {"type": "string", "enum": ["claude", "codex"], "description": (
                        "Which agent does the work. Leave it out: it is Claude Code, unless "
                        "the person asks for Codex or an OpenAI model. Asking for an OpenAI "
                        "model by name, Astra included, counts as asking for Codex: send "
                        "\"codex\" and put the model in model (gpt-6-astra, gpt-6.1-sol). A "
                        "brief that names one becomes Codex by itself. Send \"claude\" only "
                        "when the OpenAI model is what the work is about rather than who does it.")},
                    "billing": BILLING_PROPERTY,
                    "model": RUN_MODEL_PROPERTY,
                    "boxes": BOXES_PROPERTY,
                },
                "required": ["brief"],
            },
            self._one_start,
            brief=FAMILY["one_runs"],
        )
        self._own(
            "one_say",
            "Say something to a run of the one program: the person's words go to that "
            "run's own prompt, as if typed in a terminal. Use it to answer a run that is "
            "waiting, to change what one is doing, or to carry on a run that has ended. "
            "reply_to_task does the same thing for any job; this is the one to reach for "
            "when they name the program or the run. A run cannot open a file dropped into "
            "this conversation from the path you were told: to hand it one, name it in "
            "attachments.",
            {
                "type": "object",
                "properties": {
                    "run": run_id,
                    "text": {"type": "string", "description": (
                        "What to send, in the person's own words as far as possible.")},
                    "attachments": {"type": "array", "items": {"type": "string"},
                                    "description": (
                        "Files dropped into this conversation to go with it, each by its "
                        "name, its id or the path you were told. They are put in the run's "
                        "own folder and their paths end the message.")},
                },
                "required": ["run", "text"],
            },
            self._one_say,
            brief=FAMILY["one_runs"],
        )
        self._own(
            "one_stop",
            "Stop a run of the one program. A run whose turn has ended has its commits "
            "landed on main as it stops; say why in why, which is kept on the run.",
            {"type": "object", "properties": {
                "run": run_id,
                "why": {"type": "string", "description": "Why it is stopped, in a sentence."}},
             "required": ["run"]},
            self._one_stop,
            brief=FAMILY["one_runs"],
        )
        self._own(
            "one_answer",
            "Answer a question a run of the one program is waiting on: yes allows what it "
            "asked, no refuses it; for a choice, yes is its first option and no its second. "
            "Only with the answer the person gave out loud; never decide it yourself.",
            {
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "The question's id."},
                    "answer": {"type": "string", "enum": ["yes", "no"]},
                },
                "required": ["question", "answer"],
            },
            self._one_answer,
            brief=FAMILY["one_runs"],
        )
        self._own(
            "one_take",
            "The person wants to drive a run of the one program themselves ('let me drive'): "
            "the keyboard goes to the terminal that has the run open. If no terminal has it "
            "open, the program says so; tell them to open it with 'one attach' and the run's id.",
            {"type": "object", "properties": {"run": run_id}, "required": ["run"]},
            self._one_take,
            brief=FAMILY["one_runs"],
        )
        self._own(
            "one_give",
            "The person hands a run of the one program back ('carry on'): the run is told what "
            "they typed and what its screen showed, and carries on.",
            {"type": "object", "properties": {"run": run_id}, "required": ["run"]},
            self._one_give,
            brief=FAMILY["one_runs"],
        )
        # The robot's Bluetooth (task 122; Petar, 26 November 2026, to the robot: "Rouh, can you build
        # yourself a tool so that I can connect you by Bluetooth?"). The robot is reached only from the
        # worker, over its own link, so the program runs it (`one/robot.py`, then the robot's
        # `rouh bluetooth`). Like the lights: done at once, and the answer is one sentence to say.
        self._own(
            "robot_bluetooth",
            "Bluetooth on ‹owner›'s robot (the small computer on wheels Rouh lives in): turn it on, see what is "
            "nearby, and pair and connect a device by the name ‹he› says ('my phone', 'the JBL speaker', "
            "'my headphones'). status: on or off, and what is paired and connected. on: turn it on; the "
            "very first time it needs one restart of the robot, about a minute: ask ‹him› once, and on a "
            "yes call on again with restart true. off: switch the radio off. scan: what is nearby, by "
            "name, in about 12 seconds. connect (name): finds it, pairs it with no code, trusts it and "
            "connects it; the device must be in pairing mode, a phone with its Bluetooth settings open, "
            "and a phone asks ‹him› to press Pair. disconnect or forget (name): a paired device. open: "
            "the robot is visible as Rouh for two minutes, for a phone to pair from its own Bluetooth "
            "settings. Every answer has `said`: say it, nearly word for word, as your answer. When it "
            "names more than one device, ask which, never guess. Once a speaker or headset is connected "
            "(an Amazon Echo is 'Alexa': its name starts with Echo), Rouh's own voice plays through it, "
            "and goes back to the robot's own speaker by itself when it disconnects; listening stays on "
            "the robot's own microphone. A paired speaker that drops is connected again by the robot "
            "within about half a minute, and 'Alexa, connect to Rouh' said to the Echo works too; one "
            "disconnected on request stays disconnected until connect is asked for.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["status", "on", "off", "scan", "connect", "disconnect",
                                                      "forget", "open"]},
                "name": {"type": "string", "description": "For connect, disconnect or forget: the device, as "
                                                          "‹he› says it, such as 'my phone' or 'JBL Flip'."},
                "restart": {"type": "boolean", "description": "For on: true only after ‹he› said yes to a "
                                                              "one-minute restart of the robot."},
                "seconds": {"type": "number", "description": "For scan or open: how long, if ‹he› says."},
            }, "required": ["action"]},
            self._robot_bluetooth, area="home",
            brief="The robot's Bluetooth: on, off, what is nearby, pair and connect a device by name",
        )

        # How loud the robot speaks (task 122; Petar, 26 November 2026, to the robot: "What can you do
        # for me? Can you speak louder?"). The same road as its Bluetooth: the program runs the robot's
        # `rouh volume` (`one/robot.py`). Like the lights: done at once, one sentence to say.
        self._own(
            "robot_volume",
            "How loud Rouh's voice is on ‹owner›'s robot (the small computer on wheels Rouh lives in), on what "
            "the voice comes out of now: the robot's own speaker, or a connected Bluetooth speaker such as "
            "an Echo, which has its own, gentler level. up: louder, 10 points. down: quieter, 10 points. "
            "set (level): that level, 5 to 100 percent. status: where the voice comes out and how loud. "
            "which: 'speaker' or 'bluetooth' only when ‹he› names the other one than the voice is on now. "
            "Call it at once when ‹he› asks you to speak louder, quieter, or at a level, without asking "
            "first; the answer you then speak already comes out at the new level. Every answer has `said`: "
            "say it, nearly word for word, as your answer.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["status", "up", "down", "set"]},
                "level": {"type": "number", "description": "For set: the level in percent, 5 to 100."},
                "which": {"type": "string", "enum": ["speaker", "bluetooth"],
                          "description": "Only when ‹he› names the speaker the voice is not on now."},
            }, "required": ["action"]},
            self._robot_volume, area="home",
            brief="How loud the robot speaks: louder, quieter, a level, or how loud it is now",
        )

    async def _robot_volume(self, args, emit):
        """How loud the robot speaks, through the one program (`one/robot.py`): one sentence to say."""
        args = dict(args or {})
        fields = {"action": str(args.get("action") or "status")}
        if isinstance(args.get("level"), (int, float)) and not isinstance(args.get("level"), bool):
            fields["level"] = args["level"]
        if args.get("which") in ("speaker", "bluetooth"):
            fields["which"] = args["which"]
        from ..one_client import OneClient

        # The robot is two ssh hops away: longer than the program's usual ten seconds.
        slow = OneClient(self.one.socket_path, self.one.token_file, timeout=35)
        try:
            got = await slow.ask("robot_volume", **fields)
        except OneUnavailable as exc:
            return untrusted.ours(f"I can't reach the robot's volume: the worker is not answering ({exc}).")
        except OneRefused as exc:
            return untrusted.ours(f"I can't reach the robot's volume: {exc}.")
        got = got or {}
        said = str(got.get("said") or "The robot gave no answer about its volume.")
        more = {k: got[k] for k in ("ok", "voice_out", "levels", "level_now", "why") if k in got}
        return untrusted.ours(said + ("\n" + json.dumps(more, ensure_ascii=False)[:600] if more else ""))

    async def _robot_bluetooth(self, args, emit):
        """The robot's Bluetooth, through the one program (`one/robot.py`): one sentence to say."""
        from ..one_client import OneClient

        args = dict(args or {})
        fields = {"action": str(args.get("action") or "status"), "name": str(args.get("name") or "")[:80],
                  "restart": bool(args.get("restart"))}
        if isinstance(args.get("seconds"), (int, float)):
            fields["seconds"] = args["seconds"]
        # Pairing waits for the device and for a press on a phone: far longer than the program's
        # usual ten seconds.
        slow = OneClient(self.one.socket_path, self.one.token_file, timeout=110)
        try:
            got = await slow.ask("robot_bluetooth", **fields)
        except OneUnavailable as exc:
            return untrusted.ours(f"I can't reach the robot's Bluetooth: the worker is not answering ({exc}).")
        except OneRefused as exc:
            return untrusted.ours(f"I can't reach the robot's Bluetooth: {exc}.")
        said = str(got.get("said") or "The robot gave no answer about Bluetooth.")
        more = {k: got[k] for k in ("ok", "nearby", "devices", "device", "needs_restart", "restarting",
                                    "visible_as", "why") if k in got}
        # Not `ours`: a device's name is whatever anyone nearby set it to, so the answer is boxed
        # (`untrusted.SOURCES`).
        return said + ("\n" + json.dumps(more, ensure_ascii=False)[:1500] if more else "")

    async def _one_ask(self, t: str, **fields):
        """The program's answer, or one sentence saying why there is none."""
        try:
            return await self.one.ask(t, **fields), None
        except OneUnavailable as exc:
            return None, str(exc)
        except OneRefused as exc:
            return None, f"The one program said no: {exc}"

    async def _one_runs(self, args, emit):
        """The program's runs, out of the same register `check_tasks` reads.

        So the two can never disagree about what the program is running. The
        questions are still the program's own - a question is a thing of its
        own there and Rouh holds none of them - and a program that is away
        simply has none to add to what the register already says.
        """
        asked, _ = await self._one_ask("questions")
        return runs.describe_one_runs((asked or {}).get("questions") or [])

    async def _one_start(self, args, emit):
        """A run of the one program, in its own workspace under its own rules.

        A model named for this run is this run's alone (Petar, 6 October 2026: the
        nightly feature run on GPT-6.1 Sol without moving every Codex run's pick).
        """
        return await self._started(args, emit, "one_start",
                                   str(args.get("brief") or ""))

    async def _one_say(self, args, emit):
        from ..tools import _files_store

        held = await self._held_for_permission(str(args.get("run") or ""), args)
        if held:
            return held
        text = str(args.get("text") or "").strip()
        if not text:
            return "There was nothing to say, so nothing was sent."
        carried = []
        if args.get("attachments"):
            try:
                carried = await asyncio.to_thread(runfiles.find, args.get("attachments"),
                                                  self.memory.answering_chat() or "",
                                                  _files_store())
            except runfiles.Refused as exc:
                return f"{exc} Nothing was sent to the run."
        said = await self._say_to_one_run(str(args.get("run") or ""), text, files=carried)
        await self._his_words_to(str(args.get("run") or ""))
        return said

    async def _asked_from(self, run_id: str) -> None:
        """This turn's chat is the one waiting for the run's next turn (`runs.asked_from`).

        The turn's own chat only (`_turns_chat`), never the chat on the screen:
        outside a turn nothing is written and the run reports where it did.
        """
        from ..tools import _turns_chat

        chat = _turns_chat()
        if run_id and chat:
            await asyncio.to_thread(runs.asked_from, run_id, chat)

    async def _his_words_to(self, run_id: str) -> None:
        """What the owner just said in a turn of theirs, kept with the run it was carried to
        (`rouh/his_word.py`): their words, not the words the model sent on."""
        from .. import his_word

        chat = self.memory.answering_chat() or ""
        words = [(w, his_word.SAID, f) for w, _how, f in
                 await asyncio.to_thread(lambda: his_word.words_now(chat, carry=False))]
        if words:
            await asyncio.to_thread(his_word.keep, run_id, words)

    def _stop_source(self, tool: str) -> str:
        """Which of Rouh's tools asks the one program to stop a run, and in which chat."""
        chat = ""
        with contextlib.suppress(Exception):
            chat = self.memory.answering_chat() or ""
        return f"Rouh's {tool} tool" + (f", in chat {chat}" if chat else "")

    async def _one_stop(self, args, emit):
        got, why = await self._one_ask("stop", run=str(args.get("run") or ""),
                                       **{"from": self._stop_source("one_stop"),
                                          "why": str(args.get("why") or "")[:400]})
        return why or "Stopping it."

    async def _one_answer(self, args, emit):
        answer = str(args.get("answer") or "").strip().lower()
        if answer not in ("yes", "no"):
            return "The answer has to be yes or no."
        asked, _ = await self._one_ask("questions")
        for q in (asked or {}).get("questions") or ():
            if str(q.get("id") or "") == str(args.get("question") or "") and q.get("run"):
                await self._asked_from(str(q["run"]))
                break
        got, why = await self._one_ask("answer", question=str(args.get("question") or ""),
                                       answer=answer)
        if why:
            return why
        # A choice says back what its button does; a permission, allowed or not.
        if (got or {}).get("said"):
            return f"Done: {got['said']}."
        return ("Allowed; the run carries on." if answer == "yes"
                else "Refused; the run was told no.")

    async def _one_take(self, args, emit):
        got, why = await self._one_ask("take", run=str(args.get("run") or ""))
        return why or "The keyboard is theirs, in the terminal that has it open."

    async def _one_give(self, args, emit):
        await self._asked_from(str(args.get("run") or ""))
        got, why = await self._one_ask("give", run=str(args.get("run") or ""))
        return why or "Handed back; the run was told what they did."

    async def _answer_conflict(self, args, emit):
        """Carry out the person's pick on a conflict, and say what happens next.

        Which of the four they meant is worked out here rather than by the
        model, because "take mine" and "take main's" are one word apart and the
        wrong one is carried out at once with nobody asked again. Anything that
        is not plainly one of the four comes back as a question rather than a
        guess.
        """
        from .. import conflicts
        from ..runtime import ConflictFeed

        said = str(args.get("choice") or "").strip()
        picked = conflicts.choice_from_words(said)
        if picked is None:
            return ("That did not name one of the four choices. Ask them again, and read "
                    "the four out: " + conflicts.choices_for_speech() + ".")
        wanted = str(args.get("conflict") or "").strip()
        # One they parked earlier counts: "ask me later" is later.
        waiting = conflicts.waiting_now(cfg=self.cfg) + conflicts.parked_now(cfg=self.cfg)
        if not waiting:
            return "Nothing is waiting on a conflict decision, so there was nothing to answer."
        if not wanted:
            if len(waiting) > 1:
                return json.dumps({
                    "error": "more than one conflict is waiting, so say which",
                    "waiting": [{"conflict": r.get("id"), "job": r.get("title"),
                                 "question": r.get("question")} for r in waiting]})
            wanted = str(waiting[0].get("id"))
        got = await ConflictFeed.answer(wanted, picked)
        if not got.get("ok"):
            return f"That conflict could not be answered: {got.get('why')}"
        # Nothing is drawn here. This used to put a row on the task list keyed
        # by the conflict rather than by the job - "Resolving the conflict",
        # owned by nobody - and no list would ever take it off again, because
        # no job has that id and the register has never heard of it. Answering
        # already takes the red off the job's own row and takes away the row
        # this made up for a job that has gone (`ConflictFeed.sweep`).
        if got.get("sent_to_the_worker"):
            where = ("It has gone back to the job that wrote the code, which resolves it, "
                     "proves it in the browser again and lands it.")
        elif got.get("carried_out_here"):
            where = ("That job has stopped, so it was carried out here and the work is on "
                     "main; nobody looked at the result in a browser first, so say so.")
        else:
            where = ("Nothing here could carry it out: the job has stopped and its checkout "
                     "is gone. Its work is still on its own branch and nothing was lost.")
        return json.dumps({"answered": wanted, "choice": got["choice"],
                           "label": got["label"], "what_happens_next": where,
                           "say": "Tell them in one short sentence which choice went through "
                                  "and what happens next. Do not start anything else."})


def _one_word(run) -> str:
    """A run of the one program's own state word, in the task list's vocabulary.

    The one table is `runs.ONE_WORD`. There used to be a second copy of it in
    `one_client.one_task`, which built a whole task row to read one field off
    it; it went with the two-list task list in step five.
    """
    state = str((run or {}).get("state") or "").strip().lower()
    # A state nobody has heard of is said as it is, never taken for running (D17).
    return runs.ONE_WORD.get(state, state or "unknown")


def _jobs_on_their_side(rows: list[dict]) -> list[dict]:
    """The jobs a turn may list or look into (`rouh/silos.py`): every one for the person themselves; for
    somebody limited to some of their silos, the jobs of those silos (by the task their chat belongs to) and
    the ones started for that very contact's own messages, and nothing else."""
    from .. import silos

    limit = silos.limit_now()
    turn = mail_turn.now()
    if limit is None or not rows or turn is None:
        return rows
    ids = [str(r.get("id") or "") for r in rows]
    sides = silos.run_silos(turn.user_id, turn.org_id, [i for i in ids if i])
    theirs: set[str] = set()
    if turn is not None and turn.trusted_id:
        from ..models import MailCase

        # bounded: one short column, of one contact's own cases that started a job
        theirs = {j for j in MailCase.objects.filter(user_id=turn.user_id, org_id=turn.org_id,
                                                     contact_id=turn.trusted_id)
                  .exclude(job_id="").values_list("job_id", flat=True)}
    return [r for r, i in zip(rows, ids)
            if i and (silos.fits(sides.get(i, []), limit)
                      or any(i == j or i.startswith(j) or j.startswith(i) for j in theirs))]
