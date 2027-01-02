"""Rouh's own checks of handing work to a job, and of the tools a chat does it with: when a job is
Codex, that work is handed over at once, and the tool catalogue's short lines.

`own.py` lists these checks and is what runs them; nothing here registers itself.
"""
from __future__ import annotations

import importlib
import pkgutil

from . import expect


def codex_only_on_their_words() -> None:
    from rouh import codex_route, starting, tools, turntrace

    # The models by family, from the Models page's list, newest first, as the routing reads them.
    newest: dict[str, str] = {}
    for model, family, _ in codex_route._models():
        newest.setdefault(family, model)
    astra, sol, luna = newest["astra"], newest["sol"], newest["luna"]
    not_asked = [
        "Redo readable reasoning, safely: update the docstrings in luna.py and llmlog.py.",
        "Jobs get their own tools. History: Codex run e32c0ff3 (11 Nov, 09:27, " + luna + ") failed.",
        "Each Rouh adapts master's changes with the best model, e.g. Claude Opus or the top GPT on Codex.",
        "update luna.py", "look at rouh/luna.py", "fix the Codex sign-in", "Luna's voice is bad",
        f"`{luna}`", "there is a bug with the Codex sign-in", "don't use Codex", f"the {astra} model is slow",
    ]
    for text in not_asked:
        got = codex_route.named(text)
        expect(got is None, f"{text!r} made a job Codex on {got}")
    asked = {"with openai astra": astra, "do this with Codex": "", f"use {astra} for this": astra,
             "run it on Sol": sol, f"run it on {sol.replace('-', ' ')}": sol, "have Codex do it": ""}
    for text, model in asked.items():
        got = codex_route.named(text)
        expect(got is not None and got.model == model, f"{text!r} came back {got}, not Codex on {model or 'its pick'}")
    token = turntrace.CURRENT.set(turntrace.Trace("selfcheck", "t", None, asked="Make jobs get their own tools"))
    try:
        words = tools._their_words()
        expect(words == "Make jobs get their own tools", f"the person's words were read as {words!r}")
        expect(starting.route_to_codex(words) is None, "words with no model in them made a job Codex")
        turntrace.CURRENT.set(turntrace.Trace("selfcheck", "t", None, asked="do it with openai astra"))
        expect(starting.route_to_codex(tools._their_words(), agent="claude", agent_chosen=True) is None,
               "agent claude said on purpose did not win over the person's words")
        turntrace.CURRENT.set(None)
        expect(tools._their_words() == "", "a start with no turn read words from somewhere")
    finally:
        turntrace.CURRENT.reset(token)


def hand_over_at_once() -> None:
    """Petar, 25 November 2026: a wrong-chat bug report waited through about eight lookups (job_status,
    read_rouh_log) before the fix job started. "You should be able to pass the job as requested by me to the
    claude code run and it should be able to do it entirely on its own. and that should be the default
    behavior." The tools had said "describe the change fully, the worker cannot ask you anything", which
    read as "diagnose it first" (`tools.HAND_OVER`)."""
    import inspect
    import re as _re

    from rouh import prompting, reading, ruledefaults, rules, tools, toolsets

    reg = tools.ToolRegistry.__new__(tools.ToolRegistry)
    reg._defs, reg._handlers, reg._meta = [], {}, {}
    reg._declare_improve_myself()
    reg._declare_assistant_job()
    reg._one_tools()
    reg._declare_run_command = lambda: None
    defs = {d["name"]: d for d in reg._defs}
    briefs = {"improve_myself": "change", "assistant_job": "request", "one_start": "brief"}
    for name, field in briefs.items():
        d = defs.get(name)
        expect(d is not None, f"{name} was not declared")
        expect(tools.HAND_OVER in d["description"], f"{name} does not say to hand the work over at once")
        said = d["input_schema"]["properties"][field]["description"]
        expect(said == tools.HAND_OVER_BRIEF, f"{name}'s {field} asks for more than the person's words: {said!r}")
    build = inspect.getsource(tools.ToolRegistry._build)
    at = build.index('"delegate_task",')
    expect("HAND_OVER" in build[at:at + 2500] and "HAND_OVER_BRIEF" in build[at:at + 2500],
           "delegate_task does not say to hand the work over at once")
    source = inspect.getsource(tools)
    # The tools told in modules of their own (rouh/toolsets/) are read as well as tools.py.
    told = source.replace(tools.__doc__ or "", "").split("HAND_OVER = (")[1] + "".join(
        inspect.getsource(importlib.import_module(f"rouh.toolsets.{m.name}"))
        for m in pkgutil.iter_modules(toolsets.__path__))
    for nudge in ("cannot ask you anything", "cannot ask you a follow-up", "Describe the change fully"):
        expect(nudge not in told,
               f"a tool still says {nudge!r}, which reads as: diagnose it before handing it over")
    log_at = source.index('"read_rouh_log",')
    expect("do not read the log first: start the job" in " ".join(source[log_at:log_at + 1500].split()).replace('" "', ""),
           "read_rouh_log still reads as the thing to do before a fix job")

    # The rules a chat turn that can start a job is told, put together as the prompt is.
    doc = ruledefaults.fallback()
    placed = []
    for i, r in enumerate(doc["rules"]):
        if "chats" not in rules.reach(r) or not r.get("place"):
            continue
        placed.append({"id": f"r{i}", "key": r["key"], "title": r.get("title") or r["key"], "text": r["text"],
                       "when": rules.when_of(r), "place": r["place"], "group": r.get("group") or "",
                       "fills": "{" in r["text"], "on": True, "made_at": i})
    every = reading._reads_of({**reading.DEFAULTS})
    for have, must in ((frozenset({"assistant_job", "improve_myself", "delegate_task", "read_rouh_log",
                                   "job_status", "run_command"}), "where-work-goes"),
                       (frozenset({"improve_myself", "delegate_task", "read_rouh_log", "job_status"}),
                        "no-workspace")):
        situation = prompting.Situation(tools=have, provider="claude", flags=frozenset())
        keys = {r["key"] for r in placed if rules.in_chat(r, situation)}
        expect(must in keys, f"a turn with {sorted(have)} is not told {must}")
        text = ""
        for part in ("cached", "turn"):
            got = prompting.Prompt(situation, part, {}, placed=[r for r in placed if r["place"].get("part", "cached")
                                                               == part and rules.in_chat(r, situation)],
                                   allow=lambda r: reading.rule_told(r, every))
            said, _segs = got.finish(say=lambda t: t)
            text += said
        flat = " ".join(text.split())
        expect(_re.search(r"hand (it|those) over at once", flat, _re.I),
               f"a turn with {sorted(have)} is not told to hand work over at once")
        expect("do not read logs, job states" in flat, f"a turn with {sorted(have)} is not told not to look first")
        expect("cannot ask you" not in flat, f"a turn with {sorted(have)} is told the job cannot ask, so diagnose")
    rule = next(r for r in doc["rules"] if r["key"] == "where-work-goes")
    flat = " ".join(rule["text"].split())
    expect("The only lookup allowed before handing over is one that decides where the work goes" in flat,
           "where-work-goes does not keep the one lookup that decides where the work goes")
    # Petar, 22 December 2026, of a chat that edited code and ran tests for twenty minutes: "Chat is for
    # communication with human, most work should be passed to a claude code/codex session". A chat on Claude
    # Code was told beside this rule to do small and medium work itself; one rule decides for every engine.
    expect("This holds in every chat, whatever answers it" in flat and "Stop there and hand it over" in flat,
           "where-work-goes does not hold in every chat, or keeps work that turned out bigger")
    from rouh import claude_code_chats

    for where in ("workspace", "folder"):
        top = claude_code_chats.system_for("rouh", {"where": where})
        expect("\"Tools, and where the work goes\" below decides it" in top and "work yourself" not in top
               and "one of the person's own jobs" not in top,
               "a chat on Claude Code is told something other than the rule about who does the work")
    expect("work goes to a job" in source and "rather than offering to or starting a job" not in source,
           "run_command tells a chat to do the work with it")
    expect("before you say how a job stands, still look at it first" in flat,
           "where-work-goes no longer keeps looking at a job before reporting on it")


def a_stopped_job_is_never_done() -> None:
    """‹owner›, 2 January 2027, of a job they had stopped: "it says green though, as if it completed"."""
    from one import views
    from rouh import activelist, job_status, one_client, runs

    def ended(how: str, *before) -> dict:
        v = views.Views()
        kinds = [("run.requested", {"kind": "agent", "title": "Draft"}), ("run.started", {}), *before,
                 ("run.stop-requested", {"how": how, "durable": True, "why": "you asked"}),
                 ("run.ended", {"how": how, "code": 0})]
        for n, (kind, body) in enumerate(kinds, 1):
            v.apply({"n": n, "kind": kind, "run": "aaaa1111", "at": "2027-01-02T11:37:00.000Z", "body": body})
        return v.runs["aaaa1111"]

    cut = ended("stopped", ("agent.prompted", {}))
    expect(cut["state"] == "stopped" and cut["ended_why"] == "you asked", f"stopped mid turn, it is called {cut['state']}")
    over = ended("stopped", ("agent.prompted", {}), ("agent.stopped", {"message": "All of it is done."}))
    expect(over["state"] == "done", f"closed after it had finished, it is called {over['state']}")
    tidied = ended("closed-idle", ("agent.prompted", {}), ("agent.stopped", {"message": "Done."}))
    expect(tidied["state"] == "done", f"closed by the program at its prompt, it is called {tidied['state']}")

    word = runs.ONE_WORD[cut["state"]]
    row = {"id": "aaaa1111", "status": word, "landed": False, "kind": "everyday", "detail": "You asked"}
    expect(activelist.run_how(row) == "stopped", "the Active list calls a stopped job finished")
    expect("STOPPED" in job_status.render(row) and "DONE" not in job_status.render(row), "job_status calls it done")
    expect("stopped" in one_client.state_words(cut), "one_runs does not say it was stopped")


def tools_have_short_lines() -> None:
    """25 November 2026 (task 182): the catalogue of every tool, sent at the start of every chat call, was
    about 8,400 tokens, most of it each tool's first sentence. Petar: "do 1" - cut each line to a few
    words, keep every tool and its name, merge the repeats. A tool declared without a brief would put its
    first sentence back, so this holds every one of Rouh's own tools to its brief."""
    from rouh import config, toolsearch
    from rouh import tools as tools_module
    from rouh.synapse import chat as synapse_chat

    class _Paired(tools_module.OneClient):
        def configured(self):
            return True

    class _Stub:
        def __getattr__(self, _name):
            return lambda *a, **k: None

    registry = tools_module.ToolRegistry(config.config, None, _Stub(), one=_Paired(), google=_Stub(),
                                         contacts=_Stub())
    ours = [d for d in registry._defs if "input_schema" in d and "type" not in d]
    expect(len(ours) > 100, f"only {len(ours)} of Rouh's own tools were declared")
    families = {*tools_module.FAMILY.values(), synapse_chat.LAB_BRIEF}
    seen: dict[str, list[str]] = {}
    for d in ours:
        brief = (registry._meta.get(d["name"]) or {}).get("brief") or ""
        expect(brief, f"the tool {d['name']} is declared with no brief")
        expect(len(brief) <= toolsearch.BRIEF_MAX and "\n" not in brief,
               f"the brief of {d['name']} is not one short line: {brief!r}")
        seen.setdefault(brief, []).append(d["name"])
    for brief, names in seen.items():
        expect(len(names) == 1 or brief in families,
               f"{', '.join(names)} share a brief that is not a family's: {brief!r}")
    entries = [toolsearch.tool_from(d, **registry._meta.get(d.get("name", ""), {}))
               for d in tools_module._unique_by_name(registry._defs)]
    first = toolsearch.catalogue(entries, mode="regex")
    expect(first == toolsearch.catalogue(list(entries), mode="regex"), "the catalogue changes from one make to the next")
    for family in families:
        names = seen.get(family) or []
        if len(names) > 1:
            expect(f"- {', '.join(names)}: " in first, f"the family {names[0]} is not one line naming every member")
    named = {n.strip() for line in first.splitlines() if line.startswith("- ")
             for n in line[2:].split(":", 1)[0].split(",")}
    missing = sorted({t.name for t in entries} - named)
    expect(not missing, f"tools missing from the catalogue: {missing[:5]}")
    expect(toolsearch.shorten(first).count("incubator_") >= 8, "the names-only list lost a family's names")


def a_start_is_said_only_once_seen() -> None:
    """‹owner›, 31 December 2026: "You shouldn't tell me something started if you haven't checked that it's
    actually running." A job died as its checkout was being made, and its chat had said it was starting
    (`rouh/start_check.py`)."""
    import asyncio

    from rouh import one_jobs, start_check, starting
    from rouh.one_client import OneUnavailable

    class Program:
        """The one program, as it answers one look after another; a start is lost `lost` times."""
        device_id = "rouh-1"

        def __init__(self, *states, lost: int = 0, kept: bool = False) -> None:
            self.states, self.lost, self.kept, self.starts = list(states), lost, kept, 0

        async def ask(self, t, **fields):
            if t == "start":
                self.starts += 1
                if self.lost:
                    self.lost -= 1
                    raise OneUnavailable("The one program closed the connection.")
                return {"run": "aaaa1111"}
            if t == "runs":
                return {"runs": [{"id": "bbbb2222", "title": "Four stories", "by": "rouh-1",
                                  "requested_at": "2999-01-01T00:00:00.000Z"}] if self.kept else []}
            state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
            if isinstance(state, Exception):
                raise state
            return {"run": state}

    def look(*states, most: float = 0.3):
        return asyncio.run(start_check.seen_started(Program(*states), "aaaa1111", most))

    every, start_check.EVERY = start_check.EVERY, 0.01
    try:
        for states, state in (
                (({"state": "queued"}, {"state": "starting"}, {"state": "working"}), start_check.RUNNING),
                ((OneUnavailable("away"), {"state": "queued"}, {"state": "idle"}), start_check.RUNNING),
                (({"state": "queued"},), start_check.STARTING),
                (({"state": "starting"},), start_check.STARTING),
                (({"state": "queued", "queued_because": "another run works there"},), start_check.QUEUED),
                (({"state": "queued"}, {"state": "failed", "ended_why": "x"}), start_check.FAILED)):
            got = look(*states)
            expect(got.state == state, f"a run that went {states} was answered {got.state}, not {state}")
        cut = look({"state": "failed", "ended_why": "DocumentsError: worktree-add said nothing (exit -15): "})
        expect("Error" not in cut.why and "exit" not in cut.why, f"the reason is not in plain words: {cut.why!r}")

        # What is handed to a repair: Rouh's own machinery failing, never a restart or a sign-in that is missing.
        for why, ours in (("DocumentsError: could not make the run's checkout: fatal: git reset took longer than 900 seconds", True),
                          ("DocumentsError: worktree-add said nothing (exit -15): ", False),
                          ("RunError: Codex is not signed in", False)):
            expect(start_check.machinery(why) is ours, f"{why!r} is {'not ' if ours else ''}handed to a repair")

        taken = Program(lost=1, kept=True)
        got = asyncio.run(starting._asked_once(taken, {"title": "Four stories"}))
        expect(got == {"run": "bbbb2222"} and taken.starts == 1, f"a start whose answer was lost was asked twice: {got}")
        dropped = Program(lost=1)
        got = asyncio.run(starting._asked_once(dropped, {"title": "Four stories"}))
        expect(got == {"run": "aaaa1111"} and dropped.starts == 2, f"a start that never arrived was not asked again: {got}")
    finally:
        start_check.EVERY = every
    expect("Do not say" in start_check.NOT_YET, "a job still being set up is not said to be one")
    expect(one_jobs.cut_short({"how": "failed-to-start"}), "a job that never started is a silence again")
    expect(not one_jobs.cut_short({"how": "stopped"}), "a job somebody stopped is told as one that failed")
