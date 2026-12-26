"""Rouh's own checks of a chat: what it is told, what its switches leave out, and what of it is sent.

The rules a new Rouh starts with, Chat Options with everything off, Simple chat, Recall and Save,
what a fork carries of the chat it came off, and an old chat's window.

`own.py` lists these checks and is what runs them; nothing here registers itself.
"""
from __future__ import annotations

from . import expect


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
