"""The registry's tools about the work in hand: what is running, a worker looked at, answered, tidied and stopped, a
helper sent to find something out, what a thing on the screen is, and the gaps record.

`WorkTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_running_tools`, `_worker_tools` and
`_subagent_tool` declare its tools through the registry's `_own`, called in the registry's own order
(`ToolRegistry._build`), and the handlers they run follow. What runs the worker tools and `answer_conflict` is in
`jobs_one.py`. `delegate_task` is run here and declared in `_build`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio

from .. import untrusted
from ..tree import describe_tree


class WorkTools:
    """Tools that say what is going on, act on a worker, and send a helper to look something up."""

    def _running_tools(self) -> None:
        """What is running, a merge clash answered, the gaps, and what a thing on the screen is."""
        self._own(
            "what_is_running",
            "The live work tree: every background worker, every sub-agent inside it, "
            "and every tool call open right now, with how long each has been going. "
            "This is exactly what the orb on the screen is drawing. Use it whenever you "
            "are asked what is happening, what is running, what the orb is showing, or "
            "what any part of it means. check_tasks lists the jobs and their status; "
            "this says what is going on inside them this second.",
            {"type": "object", "properties": {}},
            self._what_is_running,
            brief="Every worker, sub-agent and open tool call right now",
        )
        self._own(
            "answer_conflict",
            "Answer a job's merge conflict with the person's own pick, which is one of "
            "four fixed choices and never free text:\n"
            "  1 Take mine, redo on top     the job's side wins where the two collide\n"
            "  2 Take main's, drop mine     main's side wins where the two collide\n"
            "  3 Merge both, you decide how back to the worker, to keep both intents\n"
            "  4 Park it, ask me later      nothing moves, and nothing is lost\n"
            "One they parked earlier can be answered too: that is what later means. "
            "Use it only when the person has answered a conflict you read them, and pass "
            "what they said as `choice`: a number, or their own words such as 'take "
            "mine' or 'park it'. Never choose for them, and never invent a fifth option. "
            "Nothing is discarded whichever they pick: the work exactly as the job wrote "
            "it is kept on a branch of its own either way. check_tasks lists the "
            "conflicts waiting, each with its id.",
            {
                "type": "object",
                "properties": {
                    "conflict": {"type": "string", "description": (
                        "The conflict's id, as check_tasks or the card gave it. Leave it "
                        "out when exactly one is waiting.")},
                    "choice": {"type": "string", "description": (
                        "The person's answer: 1, 2, 3, 4, or the words they used.")},
                },
                "required": ["choice"],
            },
            self._answer_conflict,
            brief="Answer a job's merge conflict with the person's pick",
        )
        self._own(
            "show_the_gaps",
            "The ten gaps between your own hand-written turn loop and what the Claude "
            "Agent SDK gives, with where each one has got to: not started, in progress, "
            "built, tests passing, merged to main, or deployed. Only deployed counts as "
            "done. Use it when asked how that work is going, what is left, or to put the "
            "gaps on the screen. It draws the card and returns the same rows as text, so "
            "you can say one sentence about them without reading the table out.",
            {"type": "object", "properties": {}},
            self._show_the_gaps,
            brief="The ten gaps between Rouh's turn loop and the Agent SDK",
        )
        # What a thing on Rouh's screen is (`rouh/hold_help.py`): the same words a hold on it shows.
        self._own(
            "what_is_this",
            "What a button, icon, menu row or page of Rouh's own screen is, why it is there and how to use "
            "it, in the words the screen itself shows when the person holds it (one registry, written from "
            "the Guide). Use it when the person asks what something on Rouh's screen is or does (\"what's "
            "the Fork button?\", \"what is Metabolism?\"). Give `thing`: the name or words of what they ask "
            "about. Answer in their words, and mention they can hold anything on the screen to see this.",
            {"type": "object", "properties": {"thing": {"type": "string", "description": "The name or words "
                                                     "of the thing on screen, as the person said it."}},
             "required": ["thing"]},
            self._what_is_this,
            brief="What a button or page of Rouh's screen is",
        )

    def _worker_tools(self) -> None:
        """One worker looked at, answered, read whole, asked what it changed, tidied and stopped."""
        from ..tools import FAMILY

        self._own(
            "look_at_task",
            "Read a worker's terminal, exactly as it looks right now. Use this "
            "whenever a job is not progressing, before saying anything about why. "
            "It returns what is on the screen, whether the worker is waiting for "
            "an answer, and the choices it is offering.",
            {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "lines": {
                        "type": "integer",
                        "description": "How much of the screen to read. Default 120.",
                    },
                },
                "required": ["id"],
            },
            self._look_at_task,
            brief=FAMILY["workers"],
        )
        self._own(
            "reply_to_task",
            "Answer a worker that is waiting, or send it more instruction. Works on "
            "a run of the one program as well: the message lands at that run's own "
            "prompt, exactly as if it had been typed in a terminal. If it is "
            "offering numbered choices, send the number. Ask the person first "
            "unless the answer is obvious and safe; a choice that grants lasting "
            "permission or skips safety checks is never obvious.",
            {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "answer": {
                        "type": "string",
                        "description": "A number to pick that option, or free text to type in.",
                    },
                },
                "required": ["id", "answer"],
            },
            self._reply_to_task,
            brief=FAMILY["workers"],
        )
        self._own(
            "read_task_log",
            "The full history of a worker, including what has scrolled off the "
            "screen. Use this when the visible terminal does not explain what "
            "went wrong, or after a worker has died.",
            {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "lines": {"type": "integer", "description": "Default 200."},
                },
                "required": ["id"],
            },
            self._read_task_log,
            brief=FAMILY["workers"],
        )
        self._own(
            "what_task_changed",
            "What a worker actually did to the files: its commits, which "
            "files it touched and by how much, anything it left uncommitted, "
            "and whether it pushed. Reading its screen says what it claims "
            "and the log says what it tried; this says what changed. Use it "
            "before telling the person a job is done, and before throwing "
            "one away.",
            {
                "type": "object",
                "properties": {"id": {"type": "string"}},
                "required": ["id"],
            },
            self._what_changed,
            brief=FAMILY["workers"],
        )
        self._own(
            "tidy_tasks",
            "Delete what finished workers left on disk: their working "
            "directories, and their branches if asked. Never touches one "
            "that is still going. Omit the id to tidy every finished one. "
            "Say how much space it freed.",
            {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "One worker, or omit for all finished ones."},
                    "delete_branch": {
                        "type": "boolean",
                        "description": "Also delete its git branch. Only when the work is merged or unwanted.",
                    },
                },
            },
            self._tidy_tasks,
            brief=FAMILY["workers"],
        )
        self._own(
            "stop_task",
            "Stop a worker that is stuck or no longer wanted.",
            {
                "type": "object",
                "properties": {"id": {"type": "string"},
                               "why": {"type": "string",
                                       "description": "Why it is stopped, in a sentence."}},
                "required": ["id"],
            },
            self._stop_task,
            brief=FAMILY["workers"],
        )

    async def _delegate_task(self, args, emit):
        """This server and Rouh itself, by a background job. Not `_delegate`, which is May
        decide for's: two methods of one name and the later one silently wins, which is how
        `delegate` once started nothing at all."""
        task = str(args.get("task") or "")
        repo = str(args.get("repo") or "").strip()
        if repo:
            task = task + f"\n\nIt concerns the repository at {repo}."
        return await self._started(args, emit, "delegate_task", task,
                                   repo=repo)

    def _what_is_running(self, args, emit):
        # Imported here, not at the top: runtime.py imports this module, so the
        # other direction only resolves once everything is loaded, which it is
        # by the time a tool runs.
        from ..runtime import tree_snapshot

        return describe_tree(tree_snapshot())

    def _subagent_tool(self) -> None:
        """Declare `look_into`, naming only the tools that really exist here.

        A prompt that names a missing tool teaches the model to call it and get
        nothing back, which is the same reason `routing_text` in brain.py only
        names what is there.
        """
        from .. import subagent

        may = [name for name in subagent.MAY_USE if name in self._handlers
               or any(d.get("name") == name for d in self._defs)]
        if not may:
            return
        self._own(
            "look_into",
            "Send a helper to find something out and come back with a short answer. "
            "It runs its own short model loop with a context of its own, does the "
            "reading, and only its answer reaches this conversation: the pages, the "
            "listings and the files it went through never do.\n\n"
            "Use it for a messy lookup, the kind that means several searches, several "
            "pages, or reading through a lot of output to find one thing. Do not use "
            "it for something one call answers, and do not use it for anything that "
            "makes or changes something: that is assistant_job or delegate_task.\n\n"
            "It takes seconds, not minutes, and it happens inside your turn, so you "
            "can say what it found in the same breath. It may only read. The tools it "
            "can use here are: " + ", ".join(may) + ".",
            {
                "type": "object",
                "properties": {
                    "task": {
                        "type": "string",
                        "description": "What to find out, in a sentence or two. Say what "
                                       "a good answer looks like, because only the answer "
                                       "comes back.",
                    },
                    "tools": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Narrow it to these tools. Leave it out for all of "
                                       "the ones it may use.",
                    },
                },
                "required": ["task"],
            },
            self._look_into,
            brief="Send a helper to find something out and bring back a short answer",
        )

    async def _look_into(self, args, emit):
        """One lookup, in a window that is thrown away when it returns."""
        from ..subagent import Subagent

        helper = Subagent(self.cfg, self)
        answer = await helper.run(str(args.get("task") or ""), emit,
                                  wanted=args.get("tools"))
        return ("The helper looked into it and came back with this. Everything it "
                "read stayed with it; this is all there is.\n\n" + answer)

    async def _what_is_this(self, args, emit):
        """A thing of Rouh's own screen, from the hold-for-help registry (`rouh/hold_help.py`)."""
        from .. import hold_help
        from ..tenancy import speaker

        thing = str((args or {}).get("thing") or "").strip()
        who = speaker()
        if who is not None and not await asyncio.to_thread(hold_help.on, who):
            return untrusted.ours("Hold for help is switched off on this Rouh (Hold anything for help, in "
                                  "Evolution, Mutations).")
        found = await asyncio.to_thread(hold_help.answer, thing, 3, None if who is None else str(getattr(who, "org_id", "") or ""))
        if not found:
            return untrusted.ours(f"Nothing on Rouh's screen is known by the words \"{thing[:80]}\". Ask the "
                                  "person what it says on the screen, or suggest they hold it to see.")
        lines = []
        for e in found:
            line = f"{e['name']}: {e['say']}"
            if e.get("route"):
                line += f" (the Guide's lesson {e.get('title') or ''}, at {e['route']})"
            lines.append(line)
        return untrusted.ours("\n".join(lines) + "\nOn the screen, holding anything shows the same words.")

    async def _show_the_gaps(self, args, emit):
        """The gaps record, on a card, read off the same file the page reads.

        The table is built here from `gaps.json` rather than being a frame
        round /gaps, because a card that is a picture of a page cannot be read
        back by the model: this way the same call both draws the screen and
        tells the turn what is on it.
        """
        from .. import gaps as gaps_record
        from .. import lean

        if not await asyncio.to_thread(lean.runs, "gap_tracker"):
            return ("The gap tracker is off on this Rouh. It is turned on in Anatomy, Meta, What Rouh "
                    "keeps and runs.")
        try:
            # This Rouh's own figures are worked out from its database, never shipped in the file.
            record = await asyncio.to_thread(gaps_record.shown)
            rows = list(record.get("gaps", []))
            tally = gaps_record.summary()
        except (OSError, ValueError) as exc:
            return f"The gaps record could not be read: {exc}"

        table = []
        for gap in rows:
            status = gap.get("status", "")
            shown = status.upper() if status == gaps_record.DONE else status
            where = gap.get("commit", "") or ""
            if gap.get("deployed"):
                where = (where + " " if where else "") + gap["deployed"]
            table.append([str(gap.get("number", "")), gap.get("name", ""), shown, where])

        title = "The agent loop gaps"
        description = ("the ten gaps between Rouh's own turn loop and the Claude "
                       "Agent SDK, and how far each one has got")
        spec = {
            "title": title,
            "description": description,
            "blocks": [
                {"block": "stat", "label": "deployed",
                 "value": f"{tally['deployed']} of {tally['total']}"},
                {"block": "table",
                 "columns": ["#", "Gap", "Status", "Commit and day"],
                 "rows": table},
                {"block": "link", "text": "The live page, with what each one is and why",
                 "href": "/gaps"},
            ],
        }
        card_id, spec = await asyncio.to_thread(self._keep, spec)
        await emit({"type": "ui", "spec": spec})
        said = "\n".join(gaps_record.lines(record=record))
        return (f"Shown on screen as card {card_id}. {tally['deployed']} of "
                f"{tally['total']} are deployed, which is the only status that counts "
                f"as done.\n{said}")
