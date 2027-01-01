"""The one program's runs and its questions, over the connection kept open to it (`OneFeed`).

`rouh/runtime_feeds.py` gives the names here to `runtime`, and what this needs of the process is imported
from `runtime` inside the function that uses it, as it says.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from . import events, one_heard, one_queue, one_version, owning, runs, start_check
from .runtime_feeds_shared import remember_what_it_changed
from .runtime_feeds_tree import TreeFeed

log = logging.getLogger("rouh")


class OneFeed:
    """The one program's runs on the orb, and its questions put to the person out loud.

    One connection kept open to the program: its work tree, which is added to
    Rouh's own so the orb draws its runs like any other job, and every
    question a run is waiting on, which Rouh says out loud in the tab being
    looked at, once, when nobody is talking. The phone is told as well, by the
    program, so a question nobody hears here still finds the person.
    """

    tree: dict = {}
    announced: set[str] = set()
    waiting: dict[str, dict] = {}
    #: Every question the program has open, or None until it has said.
    questions: list[dict] | None = None
    tasks: list[asyncio.Task] = []
    #: The program's runs, for the task list, and what each last showed there.
    runs: dict[str, dict] = {}
    shown: dict[str, tuple] = {}
    #: Reports a finished run Rouh started (``one_jobs.OneLander``), when on.
    lander = None
    #: What the program last said it was, so a restart into different code is
    #: pushed to every open tab rather than waiting for somebody to reload.
    build: tuple | None = None
    #: Whether the program has been asked, once a start, for the space of every run
    #: it holds, so the runs kept before runs had a kind are given theirs.
    kinds_asked: bool = False

    @classmethod
    async def kinds_of_old_runs(cls) -> None:
        """Which half of Metabolism each run is on, for runs that never said.

        A run of the program in Rouh's checkout from before 14 October 2026 has
        nothing on its row to say whether it changed Rouh or did the person's
        work (`0152_run_kind`). The program still knows the space each one was
        started in, so it is asked for all of them once, and only the runs with
        no kind are written. Never a reason anything else fails.
        """
        from .runtime import _announce_tasks, one

        try:
            got = await one.ask("runs", limit=100000)
            done = await asyncio.to_thread(runs.kinds_from_program, (got or {}).get("runs") or [])
        except Exception:
            log.debug("could not ask the program which space its runs were in", exc_info=True)
            done = 0
        # And the runs kept as everyday work that were work on Rouh: its own tasks, the
        # Robot chat, a change to its code (Petar, 28 November 2026).
        try:
            moved = await asyncio.to_thread(runs.mutations_from_work)
        except Exception:
            log.exception("could not move Rouh's own runs to Mutations")
            moved = 0
        if moved:
            log.info("moved %d runs of work on Rouh to Mutations", moved)
        done += moved
        if done:
            log.info("gave %d older runs their half of Metabolism from the program's spaces", done)
            await _announce_tasks()

    @classmethod
    async def on_hello(cls, hello: dict) -> None:
        from .runtime import Hub, one

        build = (hello.get("version"), hello.get("commit"))
        if build == cls.build:
            return
        cls.build = build
        with contextlib.suppress(Exception):
            if shown := await one_version.snapshot(one):
                await Hub.broadcast({"type": "one_version", **shown})

    @classmethod
    def on_tree(cls, tree: dict) -> None:
        if tree != cls.tree:
            cls.tree = tree or {}
            cls.register_subagents(cls.tree)
            TreeFeed.poke()

    @classmethod
    def register_subagents(cls, tree: dict) -> None:
        """The sub-agents inside the program's runs, as runs of their own.

        The program sends its work tree already built, and a sub-agent inside
        one of its runs appears there and nowhere else - the runs feed knows
        nothing about it. So it is read off the tree once, here, and written
        into the register with its parent's id on it, which is what makes the
        orb draw it as a branch of that run rather than as a spike of its own.
        """
        def walk(node: dict, parent: str) -> None:
            for child in node.get("children") or ():
                if child.get("kind") != "subagent":
                    continue
                agent = str(child.get("id") or "")
                if not agent:
                    continue
                with contextlib.suppress(Exception):
                    runs.sub_run(parent, agent,
                                 title=str(child.get("label") or "sub-agent"),
                                 at=child.get("opened_at"))
                    if child.get("state") not in ("running", "waiting"):
                        runs.sub_done(agent, at=child.get("closed_at"),
                                      state="failed" if child.get("state") == "failed"
                                      else "done")
                walk(child, agent)

        for run_node in (tree or {}).get("children") or ():
            walk(run_node, str(run_node.get("id") or ""))

    @staticmethod
    def live_of(run: dict) -> dict:
        """What of a program's run is the program's to say on its row: whether a terminal has it
        open, whether its work landed, whether its last turn ended well, and why it ended
        (`runs.task_row`)."""
        return {"terminal": run.get("terminal"), "landed": run.get("landed"),
                "saved": run.get("saved"), "ended_why": start_check.ended_why(run),
                "succeeded_at": run.get("succeeded_at")}

    @classmethod
    async def on_runs(cls, run_list: list, full: bool = False) -> None:
        """Every run on connecting, then each one that changed, onto the task list.

        The name is `run_list` rather than `runs` because `runs` is the
        register this writes into (`rouh/runs.py`), which is the one place
        every kind of running work is kept since the object model was turned on.
        """
        from .runtime import _announce_tasks, Hub, RunSummaries

        if full:
            cls.runs = {r["id"]: r for r in run_list if r.get("id")}
            for run in cls.runs.values():
                one_queue.note_run(run)
                runs.one_run(run)
                # Queued already when Rouh came up: its chat was told by the Rouh before
                # (or the wait is old news), so only its start is still to be said.
                if run.get("state") == "queued" and run.get("queued_because"):
                    cls.queue.see(run, now=time.time() + one_queue.SETTLE * 10)
            await _announce_tasks()
            if not cls.kinds_asked:
                cls.kinds_asked = True
                cls.tasks.append(asyncio.create_task(cls.kinds_of_old_runs()))
            return
        for run in run_list:
            if not run.get("id"):
                continue
            if run["id"] not in cls.runs:
                # A run seen for the first time is one just started, from here or
                # from anywhere else the program is asked (`rouh/events.py`).
                events.started("run", str(run["id"]), actor=cls.starter(run), source="server",
                               owner=True, props={"agent": str(run.get("agent") or "")[:40],
                                                  "space": str(run.get("space") or "")[:80]})
                cls.turn_from[str(run["id"])] = time.time()
            cls.runs[run["id"]] = run
            RunSummaries.want(run["id"])
            one_queue.note_run(run)
            cls.tell_queue(cls.queue.see(run))
            if run.get("state") == "queued" and run.get("queued_because"):
                cls._spawn(cls._queue_later(str(run["id"])))
            # The register first, so the row the tab is told is read back out
            # of the one place the task list and check_tasks are answered from
            # and cannot say anything different from either of them.
            runs.one_run(run)
            row = runs.row_for(run["id"], live=cls.live_of(run))
            if row is None:
                continue
            row = owning.decorate([row], "run")[0]
            # A run changes with every tool call; its line on the list only
            # when what the line says changes. Whether its terminal is open,
            # and whether the person archived it, are on the line too, so both
            # are part of what "changed" means.
            key = (row["status"], row["title"], row["detail"], row["summary"], row["archived"], row["terminal"],
                   row.get("landed"), row.get("ended_why"))
            if cls.shown.get(run["id"]) == key:
                continue
            cls.shown[run["id"]] = key
            # "idle" is in here beside the three endings because a turn that
            # ended is when a run's diff is worth writing down, whether or not
            # the run itself is over. It used to be covered by "done", which is
            # what a run that had finished its turn was called.
            if row["status"] in ("done", "idle", "failed", "lost", "reaped"):
                asyncio.create_task(remember_what_it_changed(str(run["id"])))
            with contextlib.suppress(Exception):
                await Hub.broadcast({"type": "task", **row})

    #: When each run's current turn began, for how long the turn took.
    turn_from: dict[str, float] = {}
    #: Which queued runs' chats have been told so, and what (`rouh/one_queue.py`).
    queue = one_queue.Watch()

    @classmethod
    async def _queue_later(cls, run_id: str) -> None:
        """Tell a queued run's chat once it has waited `one_queue.SETTLE` seconds.

        By then the start that asked for it has written down which chat it came from
        (`runs.came_from`), which it does only after the program has answered.
        """
        await asyncio.sleep(one_queue.SETTLE + 0.5)
        cls.tell_queue(cls.queue.due(run_id))

    @classmethod
    def tell_queue(cls, notes: list[tuple[str, str]]) -> None:
        for run_id, text in notes:
            cls._spawn(cls._say_in_its_chat(run_id, text))

    @classmethod
    def _spawn(cls, work) -> None:
        """A small piece of the feed's work, kept so a stop cancels it, the finished ones let go."""
        cls.tasks = [t for t in cls.tasks if not t.done()]
        cls.tasks.append(asyncio.create_task(work))

    @classmethod
    async def _say_in_its_chat(cls, run_id: str, text: str) -> None:
        """One note about a queued run, in the chat that started it, as one of Rouh's messages.

        Kept like a finished job's notice (`Memory.add_notice`): drawn at once on every tab in
        that chat, read back with it afterwards, never sent to the model. A run no conversation
        started has nowhere to be told, and its row on the Runs list says it is queued.
        """
        from .runtime import Hub, memory

        try:
            chat = await asyncio.to_thread(runs.report_chat, run_id)
            if not chat:
                return
            row = await asyncio.to_thread(memory.add_notice, chat, text)
        except Exception:
            log.exception("could not tell run %s's chat about its place in the queue", run_id)
            return
        if row is None:
            return
        log.info("run %s: %s", run_id, text[:160])
        with contextlib.suppress(Exception):
            await Hub.broadcast({"type": "transcript_add", "role": "assistant", "text": text,
                                 "ts": time.time(), "chat": chat, "id": row, "notice": True})

    @classmethod
    def starter(cls, run: dict) -> str:
        """Who set a run going: Rouh, from its own device, or the person, from anywhere else."""
        one = getattr(cls.lander, "one", None)
        device = getattr(one, "device_id", None)
        return "rouh" if device and run.get("by") == device else "person"

    @classmethod
    def on_entry(cls, entry: dict) -> None:
        from .runtime import pulse

        if cls.lander is not None:
            cls.lander.on_entry(entry)
        # A run whose turn's work was saved, or that ended: the heartbeat hears it
        # (`heartbeat.Heartbeat.run_finished`), once per ending.
        from .one_jobs import turn_over

        if turn_over(entry):
            run = cls.runs.get(str(entry["run"])) or {}
            how = {"work.landed": "finished, its work saved", "work.nothing-new": "finished",
                   "work.not-landed": "finished, and its work could not be saved",
                   "agent.stopped": "stopped", "agent.pause-ended": "stopped waiting",
                   "run.ended": "ended"}.get(entry["kind"], "ended")
            pulse.run_finished(str(entry["run"]), str(run.get("title") or ""), how=how,
                               kind="run of the one program")
            # Each ending of a turn of it, with the time since the one before, so the
            # times add up to the run's working time (`rouh/events.py`).
            rid = str(entry["run"])
            began = cls.turn_from.pop(rid, None) or runs._epoch(run.get("started_at")
                                                                 or run.get("requested_at"))
            events.emit("run.finished", actor=cls.starter(run), source="server", object_type="run",
                        object_id=rid, owner=True,
                        duration_ms=(time.time() - began) * 1000 if began else None,
                        props={"outcome": str(entry.get("kind") or "")[:40]})

    @classmethod
    async def on_questions(cls, questions: list) -> None:
        from .runtime import desk, pulse

        # Every open question, for the decisions (`decision_sources.RunSource`).
        cls.questions = [dict(q) for q in questions if isinstance(q, dict)]
        desk.poke()
        if any(q.get("id") not in cls.announced for q in cls.questions):
            # A run of the program waits on the person: the heartbeat looks (`look_soon`).
            pulse.look_soon()
        cls.waiting = {q["id"]: q for q in questions if q.get("id") not in cls.announced}
        await cls.say_waiting()

    @classmethod
    async def say_waiting(cls) -> None:
        from .runtime import announce, conversation_busy

        for qid, q in list(cls.waiting.items()):
            if conversation_busy():
                return
            call = f" The call: {q['detail']}." if q.get("detail") else ""
            choices = q.get("choices") or {}
            if choices.get("yes") and choices.get("no"):
                # A choice rather than a permission: the words say what a yes does,
                # and a yes may spend the person's money.
                note = (f'[A run in the one program is waiting for the person: "{q.get("text")}"'
                        f"{' What stopped it: ' + q['detail'] + '.' if q.get('detail') else ''} "
                        f"Its question is {qid}. Ask the person in one short sentence: "
                        f'"{choices["yes"]}" or "{choices["no"]}"? When they answer, call '
                        f'one_answer with yes for "{choices["yes"]}" or no for "{choices["no"]}". '
                        "Only with their own answer; never answer it yourself.]")
            else:
                note = (f'[A run in the one program is waiting for the person: "{q.get("text")}"'
                        f"{call} Its question is {qid}. Ask the person in one short sentence "
                        "whether to allow it, and when they answer, call one_answer with their "
                        "answer. Do not answer it yourself.]")
            # In the thread that run was started from, like everything else a
            # run says: a question is the run needing something, and it belongs
            # beside the request that made it.
            if await announce(note, runs.reports_to(str(q.get("run") or ""))):
                cls.announced.add(qid)
                cls.waiting.pop(qid, None)

    @classmethod
    def start(cls, codex_key: str = "") -> None:
        from .runtime import one

        cls.tasks = [
            asyncio.create_task(one.watch(on_tree=cls.on_tree, on_questions=cls.on_questions,
                                          on_runs=cls.on_runs, on_entry=cls.on_entry,
                                          on_hello=cls.on_hello, codex_key=codex_key,
                                          heard=one_heard.heard())),
            asyncio.create_task(cls._again()),
        ]

    @classmethod
    async def _again(cls) -> None:
        """A question that could not be said because someone was talking is tried again."""
        while True:
            await asyncio.sleep(5.0)
            with contextlib.suppress(Exception):
                await cls.say_waiting()

    @classmethod
    async def stop(cls) -> None:
        for task in cls.tasks:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        cls.tasks = []
