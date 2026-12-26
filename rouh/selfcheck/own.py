"""Rouh's own checks: this code runs on this base (`rouh/selfcheck/__init__.py`).

Each proves one thing a person would notice if it broke after a base update: the code no longer
imports (a library moved), Django or the migrations disagree with the code, a model call slipped
past the LLM service, the database cannot be made, or the server does not come up.
"""
from __future__ import annotations

import importlib
import os
import pkgutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from . import check, expect

CODE = Path(__file__).resolve().parent.parent.parent

#: Never imported by the import check: the test worlds' stand-ins (not in a release), the
#: migrations (Django loads them itself), this package, and modules that are scripts.
SKIP = ("rouh.testing", "rouh.migrations", "rouh.selfcheck", "one.tests")


def _modules(package: str) -> list[str]:
    root = CODE / package
    out = [package]
    for info in pkgutil.walk_packages([str(root)], prefix=package + "."):
        name = info.name
        if name.startswith(SKIP) or name.endswith(".__main__") or ".migrations" in name:
            continue
        out.append(name)
    return sorted(out)


@check("own", "the code imports on this base",
       "every module of Rouh and of the one program imports with this base's libraries", needs_db=True)
def imports() -> None:
    broken = []
    for package in ("rouh", "one"):
        if not (CODE / package).is_dir():
            continue
        for name in _modules(package):
            try:
                importlib.import_module(name)
            except SystemExit:
                continue
            except Exception as e:  # noqa: BLE001 - every one is a finding
                broken.append(f"{name} ({type(e).__name__}: {str(e)[:160]})")
    expect(not broken, f"{len(broken)} modules do not import: " + "; ".join(broken[:8]))


@check("own", "Django's own checks pass", "Django finds nothing wrong with the project's settings and models")
def django_check() -> None:
    from django.core.management import call_command

    call_command("check", verbosity=0)


@check("own", "the models and the migrations agree",
       "no model has a change its migrations do not have", needs_db=True)
def migrations_agree() -> None:
    from django.core.management import call_command

    try:
        call_command("makemigrations", "--check", "--dry-run", verbosity=0)
    except SystemExit as e:
        expect(not e.code, "a model has changes no migration makes (makemigrations --check)")


@check("own", "the checks every change passes, that run its code",
       "the checks of rouh/buildchecks.py that run the change's own code, on this copy of it: the page's "
       "types, the mail replay, every model call through the LLM service, nothing tied to the old server "
       "without saying why, the gene contract and the use signals. The same list land.sh and bin/rouh-land "
       "run before a change is handed over; the ones that read only git are rouh/codechanges.py's, before "
       "the protected core is asked (Petar, 28 November 2026: one build process)")
def build_checks() -> None:
    got = subprocess.run([sys.executable, "-m", "rouh.buildchecks", "run", "--tree", str(CODE), "--kinds", "code"],
                         cwd=str(CODE), capture_output=True, text=True, timeout=900)
    from rouh import buildchecks

    answer = buildchecks.answer(got.stdout)
    expect(answer is not None, "rouh/buildchecks.py said nothing readable: " + (got.stderr or got.stdout)[-400:])
    failed = answer.get("failed") or {}
    expect(answer.get("ok"), f"{failed.get('name', 'a check')}: {failed.get('why', '')}"[:600])
    for key, note in (answer.get("notes") or {}).items():
        if note:
            print(f"  {key}: {note}")


@check("own", "a new Rouh hands research and real work to a job",
       "the rules a Rouh starts with when rouh.land has none to give (rouh/rule_defaults_fallback.json) "
       "tell a chat with assistant_job to hand research and longer work to it, and one without it to say "
       "plainly that such work cannot be started here")
def new_rouh_routes_work() -> None:
    """11 November 2026 (task 140): a freshly installed Rouh answered "research the best robot vacuums"
    in the chat, and still did when asked for a new task.

    Since 30 October 2026 the rules that say where work goes are the person's own, and a new Rouh gets
    them from rouh.land (`rouh/ruledefaults.py`). rouh.land has never served that document, so a new Rouh
    had only the few rules of its fallback, none of them about jobs, and its model saw assistant_job only
    as one line of the tool catalogue. This holds the fallback to the rules that route the work.
    """
    from rouh import prompting, rules, ruledefaults

    doc = ruledefaults.fallback()
    by = {r["key"]: r for r in doc["rules"]}
    for key in ("where-work-goes", "research", "no-workspace", "untrusted", "turn-marks",
                "house:written-replies", "house:spoken-replies"):
        expect(key in by, f"the fallback has no rule {key}")
    with_jobs = prompting.Situation(tools=frozenset({"assistant_job", "make_a_task", "web_search"}))
    without = prompting.Situation(tools=frozenset({"web_search"}))
    told = {k for k, r in by.items() if "chats" in rules.reach(r) and prompting.applies(rules.when_of(r), with_jobs)}
    expect({"where-work-goes", "research"} <= told, f"a chat with assistant_job is not told where work goes: {told}")
    expect("no-workspace" not in told, "a chat with assistant_job is told it has no workspace")
    expect("assistant_job" in by["research"]["text"] and "make_a_task" in by["research"]["text"],
           "the research rule no longer names assistant_job and make_a_task")
    told = {k for k, r in by.items() if "chats" in rules.reach(r) and prompting.applies(rules.when_of(r), without)}
    expect("no-workspace" in told and "where-work-goes" not in told,
           "a chat with no assistant_job is not told plainly that work cannot be started here")


@check("own", "a chat with Memory, Your rules and Tools off is told nothing about the person",
       "with all three switches of Chat Options off, the system prompt put together from the rules every Rouh "
       "starts with holds only who Rouh is, the clock and the rules about permission, privacy and safety: "
       "no name, no place, no goals, no description of the screen, the orb, mail, jobs or the workspace")
def all_off_tells_nothing_personal() -> None:
    """16 November 2026: an incognito chat with Memory, Your rules and Tools all off still knew the owner's
    name, their city, their goals and how their Rouh was set up, because only a few blocks obeyed the
    switches. Every stretch of the prompt now follows one (`rouh/reading.py`); this holds it there."""
    from types import SimpleNamespace

    from rouh import owner, prompting, reading, ruledefaults, rules

    doc = ruledefaults.fallback()
    off = {"memory": False, "save": False, "rules": False, "tools": False, "rouh_tools": False, "llm_tools": False,
           "any_tools": False, "off": []}
    placed = []
    for i, r in enumerate(doc["rules"]):
        if "chats" not in rules.reach(r) or not r.get("place"):
            continue
        placed.append({"id": f"r{i}", "key": r["key"], "title": r.get("title") or r["key"], "text": r["text"],
                       "when": rules.when_of(r), "place": r["place"], "group": r.get("group") or "",
                       "fills": "{" in r["text"], "on": True, "made_at": i})
    placed.sort(key=lambda r: (int(r["place"].get("position") or 0), r["made_at"]))
    # What a turn with Tools off declares: no tools, so no rule about one applies.
    situation = prompting.Situation(tools=frozenset(), provider="luna", flags=frozenset())
    text = ""
    for part in ("cached", "turn"):
        got = prompting.Prompt(situation, part, {"name": "Luna", "model": "GPT-6 Luna", "company": "OpenAI"},
                               placed=[r for r in placed if r["place"].get("part", "cached") == part],
                               allow=lambda r: reading.rule_told(r, off))
        said, _segs = got.finish(say=lambda t: reading.anonymous(t, owner=None))
        text += said + "\n\n"
    for key in ("screen", "orb", "background-jobs", "yourself", "remember", "thoughts", "time-and-goals",
                "born-name", "nickname", "new-rouh"):
        rule = next((r for r in placed if r["key"] == key), None)
        if rule is not None:
            expect(rule["text"].strip()[:60] not in text, f"the built-in rule {key} is told with Tools and Memory off")
    expect("‹owner›" not in text and "the person's personal assistant" in text,
           "with Memory off Rouh is not simply the person's assistant: " + text[:200])
    expect(len(text) < 12_000, f"an all-off prompt is {len(text)} characters, more than who Rouh is, the clock "
                               "and the safety rules come to")
    for key, _title, src, _what in reading.CONTEXT:
        if src in ("memory", "tools"):
            expect(not reading.context_told(key, off), f"{key} is told with Memory and Tools off")
    # A rule of the person's own that names them is told without the name while Memory is off.
    someone = SimpleNamespace(name="Marta", full_name="Marta Kowalska")
    said = reading.anonymous("Once Marta Kowalska has asked, do it. ‹His› calendar is Marta's.", owner=someone)
    expect("Marta" not in said and "Kowalska" not in said, f"the owner's name is still in: {said}")


@check("own", "Simple chat is plain talk with the model",
       "on Simple chat (Memory, Your rules and Rouh Tools off, LLM Tools on) no rule of Rouh's is told, built in "
       "or the person's, not even who Rouh is or the safety rules, except the turn marks of a spoken turn; no "
       "live context but the list of the model's own tools; Rouh's own tools are not offered and the web is")
def simple_chat_is_plain() -> None:
    """18 November 2026 (Petar: "we are gearing for simple chat to be plain LLM direct talking"): Simple chat's
    system prompt is the person's name and the clock (`brain.Brain._plain_system`, `reading.PLAIN_RULES`)."""
    from rouh import prompting, reading, ruledefaults, rules, toolsides

    expect(reading.SIMPLE["memory"] is False and reading.SIMPLE["save"] is False and reading.SIMPLE["rules"] is False
           and reading.SIMPLE["rouh_tools"] is False and reading.SIMPLE["llm_tools"] is reading.SIMPLE_LLM_TOOLS,
           "Simple chat is not Memory, Your rules and Rouh Tools off with LLM Tools as SIMPLE_LLM_TOOLS says")
    plain = reading._reads_of({**reading.DEFAULTS, **reading.SIMPLE, "mode": "simple"})
    expect(plain["plain"] and not plain["rouh_tools"] and plain["llm_tools"], f"Simple chat's switches: {plain}")
    doc = ruledefaults.fallback()
    placed = []
    for i, r in enumerate(doc["rules"]):
        if "chats" not in rules.reach(r) or not r.get("place"):
            continue
        placed.append({"id": f"r{i}", "key": r["key"], "title": r.get("title") or r["key"], "text": r["text"],
                       "when": rules.when_of(r), "place": r["place"], "group": r.get("group") or "",
                       "fills": "{" in r["text"], "on": True, "made_at": i})
    for r in placed:
        expect(reading.rule_told(r, plain) == (r["key"] in reading.PLAIN_RULES),
               f"the rule {r['key']} is {'told' if reading.rule_told(r, plain) else 'not told'} in Simple chat")
    for key, _title, _src, _what in reading.CONTEXT:
        expect(reading.context_told(key, plain) == (key == "catalogue"), f"{key} is told in Simple chat")
    for name, side in (("send_mail", "rouh"), ("show_on_screen", "rouh"), ("synapse_find", "rouh"),
                       ("hue", "rouh"), ("web_search", "llm"), ("web_fetch", "llm"), ("code_execution", "llm"),
                       ("make_picture", "llm"), ("some_mcp_tool", "rouh")):
        expect(toolsides.side_of(name) == side, f"{name} is on {toolsides.side_of(name)!r}, not {side!r}")
    expect(not toolsides.keep("send_mail", None, plain) and toolsides.keep("web_search", None, plain)
           and toolsides.keep("tool_search_tool_regex", None, plain),
           "Simple chat offers Rouh's own tools, or not the web, or not the search the web tools are found by")
    # A chat kept with the one "tools" switch of before 18 November 2026 reads as both, set the same.
    expect(reading._migrated({"mode": "custom", "tools": False}) == {"mode": "custom", "rouh_tools": False,
                                                                   "llm_tools": False},
           "a chat's old tools switch is not read as both")
    expect(reading.mode_of({"tools": False}) == "custom", "an old chat with tools off is not on Custom")
    situation = prompting.Situation(tools=frozenset({"web_search"}), provider="claude", flags=frozenset())
    text = ""
    for part in ("cached", "turn"):
        got = prompting.Prompt(situation, part, {}, placed=[r for r in placed
                                                            if r["place"].get("part", "cached") == part],
                               allow=lambda r: reading.rule_told(r, plain))
        said, _segs = got.finish(say=lambda t: t)
        text += said
    expect(text.strip() == "", f"Simple chat's typed turn is told a rule: {text[:200]!r}")


@check("own", "Recall from memory and Save to memory are each their own switch",
       "with Recall off a chat declares no tool that reads what is kept and is told none; with Save off it "
       "declares no tool that keeps and is told no rule about keeping; the rules it is told name only the memory "
       "tools it has; a chat kept with the one Memory switch reads as both set the way it was")
def recall_and_save_apart() -> None:
    """1 December 2026 (Petar: "sometimes I don't need the remembering from old conversations but I do need to
    store new things"): Memory is two switches in Chat Options (`reading.SWITCH_KEYS`)."""
    import re

    from rouh import reading, ruledefaults

    texts = {r["key"]: r["text"] for r in ruledefaults.fallback()["rules"]}
    for recall in (True, False):
        for save in (True, False):
            reads = reading._reads_of({**reading.DEFAULTS, "mode": "custom", "memory": recall, "save": save})
            tools = set(reading.MEMORY_TOOLS) - reading.memory_tools_off(reads)
            expect(("capture_thought" in tools) == save and ("remember" in tools) == save,
                   f"recall {recall}, save {save}: the keeping tools are {sorted(tools)}")
            expect(("synapse_find" in tools) == recall and ("list_memory" in tools) == recall,
                   f"recall {recall}, save {save}: the reading tools are {sorted(tools)}")
            for key in sorted(reading.KEEPING_RULES):
                told = reading.rule_told({"key": key, "id": key, "place": {"part": "cached"}}, reads)
                expect(told == save, f"recall {recall}, save {save}: the rule {key} is told: {told}")
                if told and key in texts:
                    said = reading.keeping_text(texts[key], tools)
                    named = {w for w in re.findall(r"\b[a-z_]+\b", said) if w in reading.MEMORY_TOOLS}
                    expect(named <= tools, f"recall {recall}, save {save}: {key} names {sorted(named - tools)}")
                    expect(len(said) > len(texts[key]) * 0.7, f"{key} lost too much: {said!r}")
    expect(reading._migrated({"mode": "custom", "memory": False}).get("save") is False,
           "a chat with the one Memory switch off does not save nothing")
    expect(reading._migrated({"mode": "custom", "memory": True}).get("save") is True,
           "a chat with the one Memory switch on does not save")
    expect(reading.SIMPLE["save"] is False and reading.FULL["save"] is True and reading.DEFAULTS["save"] is True,
           "Simple chat saves, or Full or a new chat does not")


@check("own", "a fork does not take up a turn stopped in the chat it came off",
       "what a fork carries of its parent has no stopped exchange in it - not the request, not what was said "
       "of it, not the stop note - and the parent's own messages keep all three")
def fork_drops_carried_stops() -> None:
    from rouh import memory
    from rouh.stopping import STOP_NOTE

    def said(text):
        return [{"type": "text", "text": text}]

    parent = [{"role": "user", "content": said("What is the weather like?")},
              {"role": "assistant", "content": said("Sunny.")},
              {"role": "user", "content": said("Move this chat under the other task.")},
              {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "look", "input": {}}]},
              {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]},
              {"role": "assistant", "content": said("Moving it now")},
              {"role": "user", "content": said(STOP_NOTE)}]
    before = [dict(m) for m in parent]
    carried = memory.drop_carried_stops(parent)
    words = [memory._plain(m["content"]) for m in carried]
    expect(words == ["What is the weather like?", "Sunny."],
           f"a fork carries a turn stopped in its parent: {words}")
    expect(parent == before, "the parent's own messages were changed")
    expect(memory.drop_carried_stops(parent[:2]) == parent[:2], "a fork lost words of its parent with no stop in them")


@check("own", "a change that went live quietly is not told, and one that did not go live is",
       "a change of Rouh's code that passed its checks and is an undo point makes no notification, and one "
       "the checks refused, or that failed, or that waits for a Rouh update still does")
def undo_points_are_quiet() -> None:
    import asyncio

    from rouh import codechanges, notices

    told: list[dict] = []

    async def notify(**kw):
        told.append(kw)

    def tell(got: dict) -> list[dict]:
        told.clear()
        asyncio.run(codechanges.Watch()._tell(got))
        return list(told)

    real = notices.notify
    notices.notify = notify
    try:
        live = tell({"ok": True, "commit": "a" * 40, "point": {"n": 41, "why": "a run's change"}})
        expect(not live, f"a change that went live was still told: {live}")
        again = tell({"ok": True, "commit": "b" * 40, "point": {"n": 41}, "said": "It is already in the code that runs."})
        expect(not again, f"a change already running was told: {again}")
        refused = tell({"ok": False, "commit": "c" * 40, "refused": "the checks failed: rouh.selfcheck own"})
        # Plain words first, saying it was not put in; the core's own words under them, for whoever helps
        # (item 15 of task 197-09).
        expect(len(refused) == 1 and refused[0]["title"] == "A change of Rouh's code did not go live"
               and "nothing changed" in refused[0]["body"] and "checks failed" in refused[0]["details"],
               f"a refused change was not told: {refused}")
        broke = tell({"ok": False, "commit": "d" * 40, "error": "the protected core did not answer"})
        expect(len(broke) == 1 and "did not answer" in broke[0]["body"] and "nothing changed" in broke[0]["body"]
               and "did not answer" in broke[0]["details"], f"a change that broke was not told: {broke}")
        waits = tell({"ok": False, "commit": "e" * 40, "refused": "Waiting for a Rouh update to core 1.1"})
        expect(len(waits) == 1 and "waits for a Rouh update" in waits[0]["title"],
               f"a change waiting for an update was not told: {waits}")
    finally:
        notices.notify = real


@check("own", "the database migrates from empty", "every migration runs on an empty PostgreSQL", needs_db=True)
def migrate() -> None:
    from django.core.management import call_command

    call_command("migrate", "--noinput", verbosity=0)


@check("own", "a new task never takes another task's chat",
       "a job asked for in a fork of one task's chat leaves that fork where it is when its landing "
       "names a newer task, by its record file or by its own files, and a loose chat that asked "
       "for a task still becomes that task's chat", needs_db=True)
def made_task_keeps_other_tasks_chats() -> None:
    """30 October 2026: a fork of one task's chat became a newer task's main chat.

    A run was asked for in that fork. Its landing listed the newer task's `.object.json`,
    which Rouh had saved to main meanwhile, and `conversations.adopt_made_task` read the run
    as having made that task: the fork was cut from the older task's chat and put first in the
    newer one. This builds that shape and asks the same function.
    """
    import uuid

    from rouh import conversations
    from rouh.models.objects import Chat, ChatFork, Link, Run, Task

    st = conversations.store()
    tag = uuid.uuid4().hex[:8]
    now = time.time()
    folder = f"selfcheck-{tag}/990002.made-by-another"
    made: dict[str, list[str]] = {"task": [], "chat": [], "run": []}

    def chat(title: str) -> str:
        row = st.create_chat(title=f"{title} {tag}", created_at=now - 600)
        made["chat"].append(row.id)
        st.add_message(row.id, "user", f"words in {title}")
        return row.id

    def run(from_chat: str) -> str:
        row = st.create_run(f"selfcheck run {tag}", started_at=now - 300)
        made["run"].append(row.id)
        st.add_ref("from", "run", row.id, "chat", from_chat)
        return row.id

    try:
        old = st.create_task(f"selfcheck old task {tag}", created_at=now - 900,
                             folder=f"selfcheck-{tag}/990001.the-old-one")
        made["task"].append(old.id)
        new = st.create_task(f"selfcheck new task {tag}", created_at=now - 60, folder=folder)
        made["task"].append(new.id)
        old_chat = chat("the old task's chat")
        st.attach("task", old.id, "chat", old_chat)
        new_chat = chat("the new task's own chat")
        st.attach("task", new.id, "chat", new_chat)
        fork = chat("a fork of the old task's chat")
        ChatFork.objects.create(chat_id=fork, parent_id=old_chat, at=None, created_at=now - 500)
        asked = run(fork)

        def unmoved(why: str) -> None:
            expect(st.owner_of("chat", fork) is None, f"{why}: the fork was given to a task")
            expect(ChatFork.objects.filter(chat_id=fork, cut_at__isnull=True).exists(),
                   f"{why}: the fork was cut from the old task's chat")
            mains = [c for _k, c in st.children_of("task", new.id, "chat")]
            expect(mains == [new_chat], f"{why}: the new task's chats are now {mains}")

        # The landing named only the new task's record file, which Rouh saves itself.
        got = conversations.adopt_made_task(asked, [f"workspace/{folder}/.object.json"])
        expect(got is None, "a landing that names only a task's .object.json was read as making it")
        unmoved("after a landing naming the new task's record file")
        # Even a landing with real files in the new task: the fork stays the old task's.
        got = conversations.adopt_made_task(asked, [f"{folder}/AGENTS.md"])
        expect(got is None, "a fork of another task's chat was adopted by a task the job made")
        unmoved("after a landing with files in the new task")

        # And the behaviour this must not stop: a loose chat that asked for a task is its chat.
        loose = chat("a loose chat that asked for a task")
        got = conversations.adopt_made_task(run(loose), [f"{folder}/AGENTS.md"])
        expect(got is not None and got.id == new.id,
               "a loose chat that asked for a task did not become that task's chat")
        expect(st.owner_of("chat", loose) == ("task", new.id), "the loose chat is not the new task's")
    finally:
        every = [i for ids in made.values() for i in ids]
        Link.objects.filter(src_id__in=every).delete()
        Link.objects.filter(dst_id__in=every).delete()
        ChatFork.objects.filter(chat_id__in=made["chat"]).delete()
        Chat.objects.filter(id__in=made["chat"]).delete()
        Run.objects.filter(id__in=made["run"]).delete()
        Task.objects.filter(id__in=made["task"]).delete()


@check("own", "an old goal is still a goal after many newer tasks",
       "a task tagged a goal is on the goals list however many tasks and steps were made after "
       "it, so the Goals page and the goals tool never go empty because the workspace grew",
       needs_db=True)
def old_goal_still_listed() -> None:
    """4 November 2026: every goal disappeared from the Goals page and the goals tool.

    The goals were found by reading "every task" with `list_tasks()`, which stops at the 200
    newest rows unless told otherwise, and a goal's steps and every other task's steps are rows
    too. Once more than 200 had been made after the newest goal, none was read, and Rouh said
    the person had no goals. This makes one goal and more than 200 newer tasks after it, and
    asks the same function the page and the tool ask.
    """
    import tempfile
    import uuid

    from rouh import goals
    from rouh.models.objects import Task

    st = goals._store()
    tag = uuid.uuid4().hex[:8]
    now = time.time()
    made: list[str] = []
    real_root = goals._root
    with tempfile.TemporaryDirectory() as root:
        goals._root = lambda: root
        try:
            goal = st.create_task(f"selfcheck goal {tag}", number=990300, created_at=now - 86400,
                                  folder=f"selfcheck-{tag}/990300.an-old-goal")
            made.append(goal.id)
            Task.objects.filter(id=goal.id).update(
                meta={"tags": ["goal"], "goal": {"stage": "planned", "why": "", "chat": ""}})
            for i in range(250):
                row = st.create_task(f"selfcheck newer {tag} {i}", created_at=now - 3600 + i,
                                     folder=f"selfcheck-{tag}/990300.an-old-goal/990300-{i:03d}.s")
                made.append(row.id)
            found = {t.id for t in goals._goal_tasks()}
            expect(goal.id in found,
                   "a goal with 250 newer tasks after it is not on the goals list")
            got, why = goals.find("990300")
            expect(got is not None and got.id == goal.id,
                   f"the goal with 250 newer tasks after it cannot be found by its number: {why}")
        finally:
            goals._root = real_root
            Task.objects.filter(id__in=made).delete()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@check("own", "the count on Now is the real count, and never left behind",
       "every decision waiting is counted, however many, and when the count moves without the "
       "desk saying so, the next sync tells every tab of the person's the new one", needs_db=True)
def decisions_count_is_level() -> None:
    """4 November 2026: the count on the navigation's Now tab looked stuck at 55 or 56.

    A tab was told the count only when the desk itself moved it, and never again on connect,
    so a count told while a phone's socket was away, or a `tell` whose read failed, stayed on
    the screen for good. This writes more decisions than any page holds, moves the count behind
    the desk's back, and asks the desk's own sync step what it tells."""
    import asyncio
    import uuid
    from types import SimpleNamespace

    from rouh import decision_desk, decisions
    from rouh.models import Decision

    who = SimpleNamespace(user_id=f"selfcheck-{uuid.uuid4().hex[:8]}", org_id="")
    told: list[dict] = []

    async def push(_who, message):
        told.append(message)

    desk = decision_desk.Desk(owner=lambda: who, push=push)
    now = time.time()

    def made(n: int, start: int = 0) -> None:
        Decision.objects.bulk_create([Decision(
            user_id=who.user_id, org_id=who.org_id, source="selfcheck", source_id=str(i),
            key=f"k{i}", title=f"Question {i}", question=f"Question {i}?", status=decisions.OPEN,
            created_at=now, updated_at=now) for i in range(start, start + n)])

    try:
        made(120)
        got = decisions.counts(who)
        expect(got["open"] == 120, f"120 decisions wait and the count says {got['open']}")
        asyncio.run(desk.tell(who))
        expect(told and told[-1]["open"] == 120, f"the tabs were told {told[-1:]}")
        told.clear()
        expect(not asyncio.run(desk.level(who)) and not told,
               f"a count nothing moved was told again: {told}")
        # Two more arrive, and one is answered, with nobody telling the desk.
        made(2, start=120)
        Decision.objects.filter(user_id=who.user_id, key="k0").update(status=decisions.APPLIED)
        expect(asyncio.run(desk.level(who)) and told and told[-1]["open"] == 121,
               f"a count that moved behind the desk's back was not told: {told}")
    finally:
        Decision.objects.filter(user_id=who.user_id).delete()


@check("own", "the count on the notifications bell is every one still to read",
       "the bell counts every notification still to read, not only those among the newest the "
       "list sends nor only the week's, and a notice asking a decision answered elsewhere is not "
       "counted",
       needs_db=True)
def notices_bell_counts_all() -> None:
    """4 November 2026: the bell looked stuck at 55 or 56. Its number was the unread among the
    60 newest notices sent to the page, so it could never pass that share, and stayed put as
    each new one pushed an old one out of the 60. This writes more than the list holds.

    Since 26 November 2026 the count is every unread one ever kept, older than the week too: it
    is the number the Notifications page says at its top (`notices.unread_count`), where an old
    one is read or cleared, and the two are one number."""
    import uuid
    from types import SimpleNamespace

    from rouh import notices
    from rouh.models import Decision, Notice

    who = SimpleNamespace(user_id=f"selfcheck-{uuid.uuid4().hex[:8]}", org_id="")
    now = time.time()

    def made(n: int, state: str, at: float, **more) -> None:
        Notice.objects.bulk_create([Notice(
            user_id=who.user_id, org_id=who.org_id, kind="job", title=f"Notice {i}", state=state,
            created_at=at + i, **more) for i in range(n)])

    try:
        made(70, notices.LATER, now - 7200)     # to read, older
        made(8, notices.READ, now - 600)        # read, newest
        got = notices.listing(who)
        expect(len(got["items"]) == notices.LISTED, f"{len(got['items'])} listed")
        expect(got["unread"] == 70, f"70 wait to be read and the bell says {got['unread']}")
        # One asks a decision that was answered somewhere else: it is read, and not counted.
        d = Decision.objects.create(user_id=who.user_id, org_id=who.org_id, source="selfcheck",
                                    source_id="n", key="n", title="Q", question="Q?",
                                    status="applied", created_at=now, updated_at=now)
        made(1, notices.NEW, now - 30000, decision_id=d.id)
        expect(notices.listing(who)["unread"] == 70, "a settled decision's notice was counted")
        # A week and a day old is still to read: out of the list, never out of the bell, and the
        # same number as the Notifications page's.
        made(3, notices.LATER, now - (notices.KEEP_DAYS + 1) * 86400)
        expect(notices.listing(who)["unread"] == 73, "notices older than the week were not counted")
        expect(notices.browse(who)["totals"]["unread"] == 73, "the page and the bell disagree")
    finally:
        Notice.objects.filter(user_id=who.user_id).delete()
        Decision.objects.filter(user_id=who.user_id).delete()


@check("own", "the Beats page reads beats that asked for a yes, and says when the cap stops them",
       "a beat with an approval is listed with its decision, a day spent past the daily cap says "
       "plainly that beats are paused until tomorrow, and a beat is not started with too little "
       "of the cap left to finish", needs_db=True)
def beats_page_reads_approvals_and_cap() -> None:
    """4 November 2026: the Beats page answered "Something went wrong on the server".

    From 29 October `beatlog._row` took each approval's decision number as `decided` and then
    reused the name for whether the beat reached a decision, so any beat that asked for a yes
    raised AttributeError and the whole listing failed. The same day the spend went to $6.70
    against a $6.00 cap, because a beat was started with a few cents of it left. This builds
    both shapes and asks the page's own functions."""
    import uuid
    from decimal import Decimal
    from types import SimpleNamespace

    from rouh import beatlog, heartbeat
    from rouh.models import HeartbeatApproval, HeartbeatBeat, HeartbeatState, LLMRequest

    who = SimpleNamespace(user_id=f"selfcheck-{uuid.uuid4().hex[:8]}", org_id="")
    now = time.time()
    try:
        row = heartbeat.ensure(who)
        HeartbeatState.objects.filter(id=row.id).update(daily_cap=Decimal("6.00"),
                                                        chat_id=f"{who.user_id}-chat")
        row.refresh_from_db()
        beat = HeartbeatBeat.objects.create(
            user_id=who.user_id, org_id=who.org_id, trigger="timer", status="done",
            outcome="nothing", cost=Decimal("0.80"), started_at=now - 120, finished_at=now - 60)
        HeartbeatApproval.objects.create(
            user_id=who.user_id, org_id=who.org_id, beat_id=beat.id, what="Send a mail",
            tool="send_mail", asked_at=now - 90)
        got = beatlog.listing(who)
        expect([b["id"] for b in got["beats"]] == [beat.id], f"the listing has {got['beats']}")
        expect(len(got["beats"][0]["approvals"]) == 1, "the beat's approval is not listed")
        expect(got["cap_paused"] == "", f"nothing is spent and it says {got['cap_paused']!r}")

        # $5.90 spent: a beat that may cost $0.80 is not started. Spent now, not some seconds ago: just
        # after midnight that was the day before's, and every change checked then was refused.
        LLMRequest.objects.create(user_id=who.user_id, org_id=who.org_id,
                                  session_id=row.chat_id, started_at=time.time(),
                                  purpose="heartbeat_decide", cost_usd=Decimal("5.90"))
        expect(heartbeat.beat_reserve(row) == Decimal("0.80"),
               f"the reserve is {heartbeat.beat_reserve(row)}, not the dearest beat's $0.80")
        said = beatlog.listing(who)["cap_paused"]
        expect(said.startswith("Paused for today: $0.10 of the $6.00 daily cap is left"),
               f"with $0.10 left it says {said!r}")
        # $6.70 spent: the cap is reached, and the page says so and when it beats again.
        LLMRequest.objects.create(user_id=who.user_id, org_id=who.org_id,
                                  session_id=row.chat_id, started_at=now - 20,
                                  purpose="heartbeat_decide", cost_usd=Decimal("0.80"))
        said = beatlog.listing(who)["cap_paused"]
        expect(said == "Paused for today: daily cap of $6.00 reached ($6.70 spent, $0.70 over, "
                       "by the beat that was running when it was reached); beats again "
                       "tomorrow at 08:00.", f"past the cap it says {said!r}")
        expect(heartbeat.view(who)["state"]["capped"] == said, "the Heartbeat page says otherwise")
    finally:
        LLMRequest.objects.filter(user_id=who.user_id).delete()
        HeartbeatApproval.objects.filter(user_id=who.user_id).delete()
        HeartbeatBeat.objects.filter(user_id=who.user_id).delete()
        HeartbeatState.objects.filter(user_id=who.user_id).delete()


@check("own", "the morning brief's focus picker is offered the projects",
       "the one thing's picker is handed every category, task and step at any depth out of the "
       "task browser's own rows, rather than told the projects could not be read", needs_db=True)
def one_thing_picker_reads() -> None:
    """8 November 2026: the focus picker on the brief had no categories, again (fr_7bfe96b7672b).

    `objectindex.index_data` reads `demo.browser_marks(person)["demo"]`, and with nobody
    reading it, as the picker asks (`one_thing.options`), the answer had no `demo` key: every
    call raised KeyError and the picker said "Your projects could not be read just now". This
    asks the task browser's data the way the picker does, and checks that a step under a step
    reaches the picker with the step above it named.
    """
    import tempfile

    from rouh import demo, objectindex, one_thing

    marks = demo.browser_marks(None)
    expect({"on", "demo", "shown"} <= set(marks),
           f"demo.browser_marks(None) answers {sorted(marks)}, without every key index_data reads")
    with tempfile.TemporaryDirectory() as root:
        data = objectindex.index_data(objectindex._store(), root)
    offered = one_thing.from_index(data)
    expect(offered.get("ok") and isinstance(offered.get("categories"), list)
           and isinstance(offered.get("tasks"), list), "the picker was not offered lists of projects")
    shaped = {"sides": [{"id": "w", "name": "Work"}],
              "categories": [{"id": "c", "name": "A project", "side": "w"}],
              "tasks": [{"id": "t", "name": "A task", "n": 7, "href": "/workspace/_task/w/7.t/", "category": "c",
                         "status": "open", "archived": False, "made": None,
                         "steps": [{"href": "/workspace/_task/w/7.t/7-01.a/", "title": "A step", "num": "7-01", "made": None,
                                    "kids": [{"href": "/workspace/_task/w/7.t/7-01.a/7-01-01.b/", "title": "A deeper step",
                                              "num": "7-01-01", "made": None, "kids": []}]}]}]}
    subs = one_thing.from_index(shaped)["tasks"][0]["subs"]
    expect([s["name"] for s in subs] == ["A step", "A deeper step"],
           f"the picker's sub tasks are {[s['name'] for s in subs]}, not every step at every depth")
    expect(subs[1]["path"] == ["A step"] and subs[1]["href"] == "/task/w/7.t/7-01.a/7-01-01.b",
           "a step under a step does not name the step above it or keep its address")


@check("own", "Rouh's server starts and answers",
       "Rouh's server comes up on this base and its health page says ok", needs_db=True)
def server_starts() -> None:
    port = _free_port()
    env = dict(os.environ, ROUH_HOST="127.0.0.1", ROUH_PORT=str(port), PYTHONDONTWRITEBYTECODE="1")
    log = Path(os.environ.get("ROUH_DATA_DIR", "/tmp")) / "server.log"
    with open(log, "wb") as out:
        proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "rouh.server:app", "--host", "127.0.0.1",
                                 "--port", str(port)], cwd=str(CODE), env=env, stdout=out, stderr=subprocess.STDOUT)
    try:
        body, end = b"", time.monotonic() + 180
        while time.monotonic() < end:
            if proc.poll() is not None:
                break
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=5) as r:
                    body = r.read()
                if b'"ok":true' in body.replace(b" ", b""):
                    return
            except OSError:
                pass
            time.sleep(1)
        tail = log.read_text(errors="replace")[-600:].strip().replace("\n", " | ")
        expect(False, f"the server did not answer ok in 3 minutes ({'it stopped' if proc.poll() is not None else 'still not up'}): {tail}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()


@check("own", "the one program starts its parts",
       "the one program's own modules and its page's Django application load")
def one_program() -> None:
    if not (CODE / "one").is_dir():
        return
    r = subprocess.run([sys.executable, "-c", "import one.program, one.asuser, one.cli"], cwd=str(CODE),
                       capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", DJANGO_SETTINGS_MODULE=""))
    expect(r.returncode == 0, (r.stderr or r.stdout).strip()[-400:])


@check("own", "a page's pictures are not sent inside it on the canvas",
       "a page Rouh frames names its pictures by signed addresses of their own, fetched as they come into "
       "view, so a page of many screenshots stays small and draws at once (rouh/picturelinks.py); the "
       "address reads only pictures of the page's own task, for the day, and the copy kept for offline "
       "still has its pictures put in")
def page_pictures_linked() -> None:
    import tempfile
    from types import SimpleNamespace

    from rouh import pages, picturelinks

    task = "work/acme/19.pricing"
    page = f"{task}/19-04.packages/index.html"
    picture = b"\x89PNG\r\n\x1a\n" + b"\0" * 2_000_000
    markup = ("<!doctype html><html><head><title>Packages</title></head><body>"
              + "".join(f'<img src="shots/{n}.png" alt="Shot {n}">' for n in range(6))
              + '<img src="shots/0.png" loading="eager" alt="First"/>'
              + '<div style="background:url(shots/bg.png)"></div></body></html>')
    with tempfile.TemporaryDirectory() as root:
        shots = Path(root, task, "19-04.packages", "shots")
        shots.mkdir(parents=True)
        for n in range(6):
            (shots / f"{n}.png").write_bytes(picture)
        (shots / "bg.png").write_bytes(picture[:2000])
        Path(root, page).write_text(markup)
        who = SimpleNamespace(user_id=7, org_id="org-a")
        at = pages.ROUTE + page
        linked, _ = pages.read(root, page, page, at, pictures=picturelinks.linker(who, page))
        whole, _ = pages.read(root, page, page, at)
    text = linked.decode("utf-8", "surrogateescape")
    expect(len(linked) < 200_000,
           f"the framed page is {len(linked) / 1e6:.1f} MB with six 2 MB pictures: they were put in, not linked")
    expect(text.count(f'src="{picturelinks.ROUTE}') == 7, "not every <img> names its picture by its own address")
    expect(text.count('loading="lazy"') == 6 and 'loading="eager"' in text,
           "a linked picture is not lazy, or a page's own loading= was overridden")
    expect("url(&quot;data:image/png;base64," in text or 'url("data:image/png;base64,' in text,
           "a picture a style names is no longer put in")
    expect(len(whole) > 12_000_000, "without a linker (the offline copy) the pictures are no longer put in")
    signed = text.split(f'src="{picturelinks.ROUTE}', 1)[1].split("/", 1)[0]
    said = picturelinks.read(signed)
    expect(said["u"] == "7" and said["o"] == "org-a" and said["t"] == task, f"the token says {said}")
    expect(picturelinks.inside(said, f"{task}/19-04.packages/shots/1.png"), "the page's own picture is refused")
    expect(not picturelinks.inside(said, "work/acme/20.other/a.png")
           and not picturelinks.inside(said, task + "x/a.png"), "a picture of another task is let through")
    for bad in (picturelinks.token(7, "org-a", task, day=picturelinks._today() - picturelinks.DAYS - 1),
                signed[:-2] + ("AA" if signed[-2:] != "AA" else "BB")):
        try:
            picturelinks.read(bad)
        except picturelinks.Refused:
            continue
        expect(False, "a token that ran out, or was changed, was taken")


@check("own", "a page's video plays on the canvas and its file links open",
       "a framed page names its <video>/<source> and its plain links to a video or subtitles by the same "
       "signed addresses as its pictures, puts a <track>'s small .vtt in, never puts a video in, and "
       "the address answers a player's Range with 206 (step 197-02's demo answered Not found.)")
def page_video_linked() -> None:
    import tempfile
    from types import SimpleNamespace

    from rouh import pages, picturelinks
    from rouh.web.common import _wanted_range

    task = "work/acme/19.pricing"
    page = f"{task}/19-05.demo/index.html"
    markup = ('<!doctype html><html><head><title>Demo</title></head><body>'
              '<video controls poster="shot.jpg"><source src="demo.mp4" type="video/mp4">'
              '<track kind="subtitles" src="demo.vtt" srclang="en"></video>'
              '<a href="demo.mp4">the video</a> <a href="demo.srt">subtitles</a> <a href="#how">how</a>'
              '</body></html>')
    with tempfile.TemporaryDirectory() as root:
        folder = Path(root, task, "19-05.demo")
        folder.mkdir(parents=True)
        (folder / "demo.mp4").write_bytes(b"\0" * 9_000_000)
        (folder / "demo.vtt").write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nHello\n")
        (folder / "demo.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n")
        (folder / "shot.jpg").write_bytes(b"\xff\xd8\xff" + b"\0" * 100)
        Path(root, page).write_text(markup)
        who = SimpleNamespace(user_id=7, org_id="org-a")
        at = pages.ROUTE + page
        linked, _ = pages.read(root, page, page, at, pictures=picturelinks.linker(who, page))
        whole, _ = pages.read(root, page, page, at)
        for name in ("demo.mp4", "demo.vtt", "demo.srt"):
            pages.check(root, f"{task}/19-05.demo/{name}")
    text = linked.decode("utf-8", "surrogateescape")
    expect(len(linked) < 200_000, "the video was put into the page")
    route = picturelinks.ROUTE
    expect(text.count(f'src="{route}') == 1 and "/demo.mp4" in text.split(f'src="{route}', 1)[1].split('"', 1)[0],
           "the <source> does not name the video by its own address")
    expect(text.count(f'href="{route}') == 2, "the links to the video and subtitles were not given addresses")
    expect('poster="' + route in text, "the poster is not named by its own address")
    expect('src="data:text/vtt;' in text, "the <track>'s subtitles were not put in")
    expect('href="#how"' in text, "a link to a place in the page was changed")
    plain = whole.decode("utf-8", "surrogateescape")
    expect('src="demo.mp4"' in plain and 'href="demo.mp4"' in plain,
           "without a linker the video or its link was changed (or put in)")
    expect(_wanted_range("bytes=0-1", 10) == (0, 1) and _wanted_range("bytes=5-", 10) == (5, 9)
           and _wanted_range("bytes=-3", 10) == (7, 9) and _wanted_range("bytes=0-1,3-4", 10) is None
           and _wanted_range("bytes=4-2", 10) is None and _wanted_range("bytes=0-99", 10) == (0, 9) and _wanted_range("bytes=20-", 10) == (10, 10),
           "a Range header is read wrongly")


@check("own", "a paused tester still runs a review the owner asked for",
       "pausing a tester, or all testing, holds back only the automatic tries a build or a nightly run "
       "starts: a review the owner asked for still starts, and the pause stays exactly as it was",
       needs_db=True)
def trials_pause_holds_back_only_automatic() -> None:
    """7 November 2026: Petar paused Vesela so builds stop trying every change on her, then asked for
    her to test one page, and the review was refused because she was paused. His words: "the pause is
    for automatically running her on all various developments. That should be separate from times I
    ask you specifically". This pauses a tester, then all testing, and asks `trials.start` for both
    kinds of try each time."""
    import uuid

    from rouh import models, trials

    who = trials._Whose("selfcheck-org", f"selfcheck-{uuid.uuid4().hex[:8]}")
    mine = {"org_id": who.org_id, "user_id": who.user_id}
    goal = "You want to see what your testers found."
    try:
        tester = trials.default_persona(who)
        for everyone in (False, True):
            if everyone:
                trials.set_paused(who, tester, False)
                trials.set_paused(who, "", True)
            else:
                trials.set_paused(who, tester, True)
            how = "all testing paused" if everyone else f"{tester} paused"
            try:
                trials.start(who, persona_id=tester, goal=goal, job_name="Pause check", by="selfcheck")
                expect(False, f"{how}: an automatic try was started")
            except trials.Paused:
                pass
            t = trials.start(who, persona_id=tester, goal=goal, job_name="Pause check", by="selfcheck", mode="review")
            expect(t["mode"] == "review" and t["state"] == "running",
                   f"{how}: the review the owner asked for came back {t['mode']}, {t['state']}")
            paused, by_all = trials.is_paused(who, tester)
            expect(paused and by_all == everyone, f"{how}: starting the review changed the pause")
    finally:
        models.Trial.objects.filter(**mine).delete()
        models.TrialJob.objects.filter(**mine).delete()
        models.TrialTester.objects.filter(**mine).delete()
        models.UserSetting.objects.filter(user_id=who.user_id).delete()


@check("own", "testers started side by side for one request make one job",
       "a request that names several testers is one job: tries started for each at the same moment, as a chat's turn "
       "calls the tool once for each tester, go into the one job and the one journey, each try with its own tester, "
       "and duplicates made before are merged with every try kept",
       needs_db=True)
def trials_one_request_one_job() -> None:
    """2 December 2026: Petar asked for "one run with each" of Hades and Helia, and got Jobs 23 and 24, the same
    request made 3 ms apart, as Jobs 13 and 14 had been on 23 November after he first asked for one job: the job was
    looked for and then made, so two tries started at once both found nothing. His words: "those need to be one job
    ... this duplication is driving me crazy". This starts one try for each of two testers on threads of their own,
    held to begin together, and then merges two duplicates made the old way."""
    import threading
    import uuid

    from django.db import connections

    from rouh import models, trials

    who = trials._Whose("selfcheck-org", f"selfcheck-{uuid.uuid4().hex[:8]}")
    mine = {"org_id": who.org_id, "user_id": who.user_id}
    goal = "You want to see what the homepage offers you."
    request = {"source": "chat", "prompt": "make one run with each", "title": "Homepage: two testers",
               "key": f"chat:selfcheck:{uuid.uuid4().hex[:16]}"}
    try:
        testers = [t["id"] for t in trials.testers(who)][:2]
        expect(len(testers) == 2, f"two testers were wanted, and there are {len(testers)}")
        rounds, made, errors = 3, [], []
        for n in range(rounds):
            gate = threading.Barrier(len(testers))
            req = {**request, "key": request["key"] + f":{n}"}

            def one(pid, req=req, gate=gate, n=n):
                try:
                    gate.wait(timeout=20)
                    made.append(trials.start(who, persona_id=pid, goal=f"{goal} ({n})", job_name=f"Homepage look {n}",
                                             by="selfcheck", mode="review", request=req))
                except Exception as exc:  # noqa: BLE001 - said below
                    errors.append(f"{type(exc).__name__}: {exc}")
                finally:
                    connections.close_all()

            threads = [threading.Thread(target=one, args=(pid,)) for pid in testers]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=60)
        expect(not errors, f"a try could not start: {errors[:2]}")
        jobs = list(models.TrialRequest.objects.filter(**mine))
        expect(len(jobs) == rounds, f"{rounds} requests of two testers each made {len(jobs)} jobs")
        journeys = list(models.TrialJob.objects.filter(**mine))
        expect(len(journeys) == rounds, f"{rounds} requests of one journey each made {len(journeys)} journeys")
        for j in jobs:
            whole = trials.job_whole(who, j.number)
            got = sorted(a.get("persona") for jr in whole["journeys"] for a in jr.get("attempts") or [])
            expect(got == sorted(testers), f"job {j.number}'s tries were by {got}, not one by each of {testers}")

        # Duplicates made before the lock: two jobs of one key and two journeys of one name and goal.
        models.Trial.objects.filter(**mine).delete()
        models.TrialJob.objects.filter(**mine).delete()
        models.TrialRequest.objects.filter(**mine).delete()
        now = trials._now()
        reqs = [models.TrialRequest.objects.create(**mine, number=n, title="Homepage: two testers", key="chat:x:1",
                                                   source="chat", kind="manual", created_at=now + n / 1000,
                                                   updated_at=now) for n in (1, 2)]
        for n, (r, pid) in enumerate(zip(reqs, testers), start=1):
            j = models.TrialJob.objects.create(**mine, number=n, name="Homepage first look", goal=goal,
                                               request_id=r.id, created_at=now, updated_at=now)
            models.Trial.objects.create(**mine, number=n, persona=pid, goal=goal, job_id=j.id, mode="review",
                                        state="failed", created_at=now)
        got = trials.merge_duplicates(who)
        expect(got == {"jobs": [[1, [2]]], "journeys": [[1, [2]]]}, f"the merge said {got}")
        expect(models.TrialRequest.objects.filter(**mine).count() == 1, "the duplicate job is still there")
        expect(models.TrialJob.objects.filter(**mine).count() == 1, "the duplicate journey is still there")
        kept = models.TrialJob.objects.get(**mine)
        expect(sorted(models.Trial.objects.filter(**mine, job_id=kept.id).values_list("persona", flat=True))
               == sorted(testers), "a try was lost in the merge")
        expect(trials.merge_duplicates(who) == {"jobs": [], "journeys": []}, "a second merge found more to merge")
    finally:
        models.Trial.objects.filter(**mine).delete()
        models.TrialJob.objects.filter(**mine).delete()
        models.TrialRequest.objects.filter(**mine).delete()
        models.TrialTester.objects.filter(**mine).delete()
        models.UserSetting.objects.filter(user_id=who.user_id).delete()


@check("own", "a number taken out is never given again, and a deleted run leaves nothing behind",
       "taking out the newest test run takes its steps, pictures, sightings and the problems only it found with "
       "it, keeps its journey, opens again what it closed, and the next run and problem get numbers higher than "
       "any given before, with a pictures folder of their own and nothing in it", needs_db=True)
def trials_numbers_never_reused() -> None:
    """2 December 2026: Helia's try 479 was taken out and her new try was given 479 again, because the next number
    was the highest left plus one, and a browser that had kept the old 479's pictures showed them on the new one.
    Petar: "make sure you never reuse an old number/old run for new one". This starts a run with a picture and a
    problem, takes it out, checks nothing of it is left, then starts another and checks its numbers are new."""
    import time as _time
    import uuid

    from rouh import models, trials

    who = trials._Whose("selfcheck-org", f"selfcheck-{uuid.uuid4().hex[:8]}")
    mine = {"org_id": who.org_id, "user_id": who.user_id}
    goal = "You want to see what the homepage offers you."
    folders = []
    try:
        tester = [t["id"] for t in trials.testers(who)][0]
        kept = trials.start(who, persona_id=tester, goal=goal + " (kept)", job_name="Kept journey", by="selfcheck",
                            mode="review")
        first = trials.start(who, persona_id=tester, goal=goal, job_name="Numbers check", by="selfcheck", mode="review")
        t = models.Trial.objects.get(**mine, number=first["number"])
        folder = trials.shots_dir(who, t.id)
        folders.append(folder)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "1.jpg").write_bytes(b"\xff\xd8 a picture")
        models.TrialStep.objects.create(**mine, trial_id=t.id, n=1, at=_time.time(), url="https://rouh.land/",
                                        screen=trials.screen_key("https://rouh.land/"), title="Home", shot="1.jpg")
        p = trials._new_problem(who, what="Says nothing of the price", screen="rouh.land/", screen_name="Home",
                                how_bad="confused", source="persona", personas=[tester])
        models.TrialSighting.objects.create(**mine, problem_id=p.id, trial_id=t.id, step=1, quote="what does it cost?",
                                            how_bad="confused", persona=tester, at=_time.time())
        models.Trial.objects.filter(id=t.id).update(state="failed")
        old_try, old_journey, old_problem = t.number, first["job"], p.number
        expect(old_try == kept["number"] + 1, f"the newest run was {old_try} after {kept['number']}")

        # A problem the run got past, seen by the kept run, is open again once the run is gone.
        kt = models.Trial.objects.get(**mine, number=kept["number"])
        q = trials._new_problem(who, what="Kept problem", screen="/", screen_name="Home", how_bad="minor",
                                source="persona", personas=[tester])
        models.TrialSighting.objects.create(**mine, problem_id=q.id, trial_id=kt.id, step=1, quote="hm",
                                            how_bad="minor", persona=tester, at=_time.time())
        models.TrialProblem.objects.filter(id=q.id).update(status="closed", closed_at=_time.time(), closed_by=t.id)

        gone = trials.delete_try(who, old_try)
        # Petar, 2 December 2026: deleting a journey's last run keeps the journey, with no run in it.
        expect(gone["journey"] == old_journey, f"it named journey {gone['journey']}, not its own {old_journey}")
        expect(models.TrialJob.objects.filter(**mine, number=old_journey).exists(),
               f"its journey {old_journey} went with its last run")
        expect(models.TrialProblem.objects.get(id=q.id).status == "open",
               "a problem the run had closed by getting past it is still closed")
        expect(not models.Trial.objects.filter(id=t.id).exists(), "the run's record is still there")
        expect(not models.TrialStep.objects.filter(trial_id=t.id).exists(), "the run's steps are still there")
        expect(not models.TrialSighting.objects.filter(trial_id=t.id).exists(), "the run's sightings are still there")
        expect(not models.TrialProblem.objects.filter(id=p.id).exists(), "the problem only it found is still there")
        expect(not folder.exists(), f"its pictures are still in {folder}")

        again = trials.start(who, persona_id=tester, goal=goal, job_name="Numbers check", by="selfcheck", mode="review")
        expect(again["number"] > old_try, f"the next run was given {again['number']}, after {old_try} was taken out")
        expect(again["job"] == old_journey, f"the next run of the kept journey went to {again['job']}, not {old_journey}")
        t2 = models.Trial.objects.get(**mine, number=again["number"])
        expect(t2.id != t.id, "the new run took the old run's record")
        folder2 = trials.shots_dir(who, t2.id)
        folders.append(folder2)
        expect(not folder2.exists() or not any(folder2.iterdir()), f"the new run has files it did not make in {folder2}")
        expect(trials.shot_path(who, again["number"], 1) is None, "the new run shows a picture of step 1 it never took")
        p2 = trials._new_problem(who, what="Another", screen="/", screen_name="Home", how_bad="minor", source="owner",
                                 personas=[])
        expect(p2.number > old_problem, f"the next problem was given {p2.number}, after {old_problem} went")
    finally:
        import shutil

        for f in folders:
            shutil.rmtree(f, ignore_errors=True)
        for name in ("Trial", "TrialStep", "TrialSighting", "TrialProblem", "TrialProblemNumber", "TrialJob",
                     "TrialRequest", "TrialTester", "TrialCounter"):
            getattr(models, name).objects.filter(**mine).delete()
        models.UserSetting.objects.filter(user_id=who.user_id).delete()


@check("own", "a job is Codex only when the person's own words ask for it",
       "the brief Rouh writes never makes a job Codex: a file name, a quoted run history or a model bar in "
       "it is not a request (Petar, 11 November 2026), while the person saying \"with openai astra\" or "
       "\"do this with Codex\" still starts Codex with that model, and agent claude said on purpose wins")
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


#: Letters with every kind of address that opens only on the computer or network that sent them.
_LOCAL_SAMPLES = (
    "Press http://127.0.0.1:8420/login/link/abc to sign in.",
    "Open https://localhost:8420/chat/7, then come back.",
    "<a href=\"http://192.168.1.4:8420/x\">open</a> or <a href='http://10.0.0.7/y'>this</a>",
    "http://172.20.3.4:8420/a http://[::1]:8420/b http://169.254.1.1/c http://100.64.0.9/d",
    "http://mozart.local:8420/e http://0.0.0.0:8420/f http://rouh:8420/g",
    "Or type 127.0.0.1:8420/login/link/abc into the browser; localhost:8420 also works.",
)


@check("own", "no letter leaves with an address that opens only on this computer",
       "every way Rouh sends email moves or takes out links to 127.0.0.1, localhost and private networks, "
       "and refuses to send a letter that still holds one", needs_db=True)
def no_local_addresses_in_mail() -> None:
    """Petar, 11 and 12 November 2026 (task 140, step 140-14): a sign-in email reached a person with a
    http://127.0.0.1 link, which opens nothing on a phone. This holds every mail exit to the guard."""
    import asyncio
    import re as _re

    from rouh import mailer, outside_links, signin

    for sample in _LOCAL_SAMPLES:
        expect(outside_links.local_left(sample), f"the check does not see the local address in: {sample}")
        for base in ("", "https://amber-fern.rouh.is"):
            for html in (False, True):
                out = outside_links.guard(sample, base=base, html=html)
                expect(not outside_links.local_left(out), f"a local address is left in {out!r}")
        expect("https://amber-fern.rouh.is/login/link/abc" in outside_links.clean(
            sample, base="https://amber-fern.rouh.is") or "login/link" not in sample,
            "a sign-in link is not moved onto the Rouh's outside address")
    kept = "See https://rouh.land/mac/ and https://amber-fern.rouh.is/chat/7."
    expect(outside_links.guard(kept) == kept, "a link the world can reach was changed")

    subject, text = signin.letter("Amber Fern", "http://127.0.0.1:8420/login/link/abc", "296883")
    expect("296883" in text and not outside_links.local_left(text), "the sign-in letter carries a local link")

    # The Brevo exit, end to end, with the mail service stood in for.
    sent: list[dict] = []

    class _Answer:
        status_code = 201

        @staticmethod
        def json():
            return {"messageId": "x"}

    async def _post(self, url, json=None, headers=None):  # noqa: A002 - httpx's own name
        sent.append(json)
        return _Answer()

    import httpx

    real_key, real_post = mailer._key, httpx.AsyncClient.post
    mailer._key, httpx.AsyncClient.post = (lambda path: "k"), _post
    try:
        cfg = type("Cfg", (), {"brevo_file": "/nonexistent", "brevo_url": "http://brevo.invalid",
                                "mail_from": "rouh@example.test", "mail_from_name": "Rouh"})()
        letter = mailer.Letter(to="someone@example.test", subject="Sign in", text=_LOCAL_SAMPLES[0] + " "
                               + _LOCAL_SAMPLES[5], html=_LOCAL_SAMPLES[2])
        asyncio.run(mailer.Mailer(cfg).send(letter))
    finally:
        mailer._key, httpx.AsyncClient.post = real_key, real_post
    expect(sent, "the mail service was never asked")
    for field in ("textContent", "htmlContent"):
        expect(not outside_links.local_left(sent[0].get(field, "")), f"Brevo was handed a local address in {field}")

    # Every place in the code that hands a letter to a mail service goes through the guard.
    exits = {"/v3/smtp/email": "outside_links.guard", "/messages/send": "outside_links.guard",
             "api/sign-in-letter": "outside_links.is_local"}
    # Passes on a message another module made and guarded: a forward `google_api/gmail.py` composed.
    passes_on = {"rouh/inboxes.py", "rouh/mailboxes.py"}
    for path in (CODE / "rouh").rglob("*.py"):
        rel = path.relative_to(CODE).as_posix()
        if rel.startswith(("rouh/testing/", "rouh/selfcheck/", "rouh/migrations/")) or rel in passes_on:
            continue
        src = path.read_text(encoding="utf-8", errors="replace")
        for marker, needs in exits.items():
            if _re.search(r"[\"']" + _re.escape(marker), src):
                expect(needs in src, f"{rel} sends mail ({marker}) without {needs}")


@check("own", "work going to a job is handed over at once, not looked into first",
       "every start tool (improve_myself, delegate_task, assistant_job, one_start) says to pass the person's "
       "words on at once and leave the investigating to the job, none says the worker cannot ask so the brief "
       "must be complete, read_rouh_log says not to read the log first when a job will fix it, and a chat turn "
       "that can start a job is told the same by its rules, with only a lookup that decides where the work goes "
       "allowed before it")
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


@check("own", "every tool has a short line of its own in the tool catalogue",
       "each of Rouh's tools is declared with a brief of a few plain words, under 140 characters, that the "
       "catalogue lists it by; tools share a brief only as one of the families, which the catalogue lists on "
       "one line naming every member; and the catalogue is the same text every time it is made")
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


@check("own", "an old chat is sent as its newest messages and a summary, and old tool calls short",
       "25 November 2026 (task 182): every chat but General was sent whole on every message, old tool "
       "calls and all. Now a chat's window keeps its newest turns and anything still open, and the turn's "
       "own context carries a cache mark.")
def chat_window_and_short_calls() -> None:
    """Petar, 25 November 2026: "let's do 1,2,3 with one modification in 1" - a window plus a summary
    (`chat_window`), old tool calls shortened as old results are (`context_editing.short_calls`), and more of
    each call read from the cache (`promptcache.marked`). Holds the parts that need no database."""
    from rouh import context_editing, promptcache
    from rouh.chat_window import KEEP_TOKENS, KEEP_TURNS, Exchange, cut, with_summary

    long = {"type": "tool_use", "id": "toolu_A", "name": "case_report",
            "input": {"outcome": "done", "summary": "a" * 3000}}
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": [long]},
               {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_A", "content": "ok"}]}]
    sent, did = context_editing.short_calls(history)
    args = sent[1]["content"][0]["input"]
    expect(did["calls"] == 1 and args["outcome"] == "done", "a long old call was not shortened")
    expect(context_editing.CALL_MARK in args["summary"] and "call:toolu_A" in args["_kept_out"],
           "a shortened call does not say how to read it whole")
    expect(history[1]["content"][0]["input"]["summary"] == "a" * 3000, "the stored call was changed")
    again, _ = context_editing.short_calls(sent)
    expect(again[1]["content"][0] == sent[1]["content"][0], "a shortened call is not the same every time")

    def ex(i, tokens, opened=False):
        return Exchange(id=i, messages=[{"role": "user", "content": "q"}], tokens=tokens, open=opened)

    chat = [ex(i * 10, 3000) for i in range(1, 31)]
    at = cut(chat, 0)
    kept = [e for e in chat if e.id >= at]
    expect(sum(e.tokens for e in kept) >= KEEP_TOKENS and len(kept) >= KEEP_TURNS,
           "the window keeps less than its newest turns")
    expect(cut([ex(e.id, e.tokens, opened=e.id == 50) for e in chat], 0) == 50,
           "something still open was put in the summary")
    expect(cut(chat, 250) == 250, "the window moved backwards")
    first = with_summary([{"role": "user", "content": "hello"}], "S")[0]["content"]
    expect(first[0]["text"].endswith("S]") and first[1]["text"] == "hello", "the summary is not in front")

    msgs = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"},
            {"role": "user", "content": "c"}, {"role": "system", "content": "this turn's context"}]
    marked = promptcache.marked(msgs, anchor=2, earlier=0, held=promptcache.LONG)
    expect(isinstance(marked[3]["content"], list) and marked[3]["content"][-1].get("cache_control"),
           "the turn's own context is not marked for the cache on the first request")
