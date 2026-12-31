"""Which of a chat's switches each thing it is told follows (`rouh/reading.py`): rules, tools, live context.

The sources (`SOURCES`), the built-in rules and memory tools that go with each switch, whether a turn is
told a rule or a piece of live context (`rule_told`, `context_told`, `CONTEXT`), and the words with a tool
or the person's name taken out (`keeping_text`, `anonymous`).
"""
from __future__ import annotations

import re

# --- memory, rules and tools: where everything a chat is told comes from --------------------------
#
# Petar, 16 November 2026, of an incognito chat with Memory, Your rules and Tools all off that still knew his
# name, his city, his goals and how his Rouh is set up: every stretch of a turn's system prompt follows one of
# the switches, and only who Rouh is, the clock and the rules about permission, privacy and safety are left
# when all three are off. `source_of` says which switch a rule follows, `CONTEXT` which switch each piece of
# live context follows, and `brain.Brain._system` asks `rule_told` and `context_told` for every one of them.

#: Each source, as Chat Options and its full list name it.
SOURCES = {"memory": "Recall from memory", "rules": "Your rules", "tools": "Rouh Tools",
           "safety": "Permission, privacy and safety", "builtin": "Built in", "chat": "This chat"}

#: Rouh's own built-in rules told whatever the switches say: who it is, which model answers, the clock, how
#: this turn came and how its reply goes out, and how the rules rank. Every other built-in rule says how the
#: screen, the orb, jobs, mail, the workspace and the rest work, and goes with Tools.
CORE = frozenset({"identity", "model-luna", "model-other", "order", "clock", "this-turn-written",
                  "this-turn-spoken", "turn-marks", "from-telegram"})
#: The only built-in rules Simple chat is told: how a turn spoken into the microphone is marked finished or not,
#: and that a spoken reply is heard, both told only in a spoken turn (their `when`). Without the marks a voice
#: turn would never know the person had finished; neither is about Rouh.
PLAIN_RULES = frozenset({"turn-marks", "this-turn-spoken"})
#: Built-in rules that hold what this Rouh knows of its setting up: the name it was born with and the
#: nickname the person gave it. They go with Memory.
MEMORY_RULES = frozenset({"born-name", "nickname"})
#: Built-in rules about keeping a rule, a note or a thought (26 November 2026): they go with Rouh Tools like
#: any rule about a tool, and are not told with Save to memory off either, because they name remember and
#: capture_thought, which Save off does not declare (`SAVE_TOOLS`); such a chat is told `SAVE_OFF`.
KEEPING_RULES = frozenset({"remember", "thoughts"})
#: The tools that read what is already kept of the person: not declared while Recall from memory is off.
#: Synapse's own look-ups are among them (16 November 2026): with them a chat that does not recall could
#: still look the person up. Since 1 December 2026 Memory is two switches (`SWITCH_KEYS`), and its tools are
#: split by which way they go; a tool that does both (agent_instructions lists and changes the agents' rules)
#: is in both lists and needs both switches on.
RECALL_TOOLS = frozenset({"list_memory", "thoughts", "goals", "synapse_find", "synapse_query",
                          "agent_instructions"})
#: The tools that keep something new, or change what is kept: not declared while Save to memory is off.
SAVE_TOOLS = frozenset({"remember", "forget", "capture_thought", "synapse_add", "synapse_edit", "set_goal",
                        "plan_goal", "goal_step", "goal_control", "agent_instructions"})
#: Every tool of either side, for whoever asks about memory as one thing.
MEMORY_TOOLS = RECALL_TOOLS | SAVE_TOOLS


def memory_tools_off(reads: dict) -> frozenset:
    """The memory tools a turn with these switches does not declare: Recall's while it is off, Save's while
    that is off."""
    out: set = set()
    if not reads.get("memory", True):
        out |= RECALL_TOOLS
    if not reads.get("save", reads.get("memory", True)):
        out |= SAVE_TOOLS
    return frozenset(out)


#: What a chat with Save to memory off is told in place of the rules about keeping things (26 November 2026,
#: split from Memory on 1 December 2026), in the line that says what is turned off (`brain._reads_off_line`).
#: In such a chat a thought was said, the tool search found no capture_thought, and Rouh told the person "the
#: tool I use to keep thoughts isn't available in this chat" and handed it to a job: the tool was left out on
#: purpose, and the person was never told why.
SAVE_OFF = ("nothing can be kept from here: a thought, a note, a rule or a word they want kept is not kept, "
            "because the tools that keep them (capture_thought, remember) are left out of this chat on purpose. "
            "When they ask to keep one, say so plainly in one short line: Save to memory is off in this chat, so "
            "it is not kept; turning Save to memory on in Chat Options, or saying it in a chat where it is on, "
            "keeps it. Never say a tool is missing or unavailable, never search for one, and never hand it to a "
            "job to keep instead")
#: The name it had while Memory was one switch.
MEMORY_OFF = SAVE_OFF
#: What a chat with Recall from memory off is told: nothing already kept reaches it.
RECALL_OFF = ("recall from memory: you are told nothing of who the person is, where they are or what they have "
              "told you before, and you cannot look any of it up, so do not guess it")


def keeping_text(text: str, tools) -> str:
    """A rule about keeping things (`KEEPING_RULES`) as a turn with these tools is told it: without the words
    that name a memory tool the turn does not have (Recall from memory off leaves out `RECALL_TOOLS`), so it
    names only tools the chat has (26 November 2026, as `rule_tiers.index_for` does for the index). A clause
    naming one goes, after a comma or a semicolon; a sentence that is about one goes whole."""
    if not isinstance(text, str):
        return text
    gone = MEMORY_TOOLS - set(tools or ())
    if not gone:
        return text

    def names_gone(part: str) -> bool:
        return any(re.search(r"(?<![\w])" + re.escape(t) + r"(?![\w])", part) for t in gone)

    out = []
    for sentence in re.split(r"(?<=[.!?])(\s+)", text):
        if not sentence.strip() or not names_gone(sentence):
            out.append(sentence)
            continue
        # Its clauses. What follows a semicolon runs to the next one, and goes whole when it names one; in
        # the sentence's own first part, a clause after a comma goes by itself, and the sentence goes whole
        # only when it is about one from its start.
        semis = re.split(r"(;\s+)", sentence)
        commas = re.split(r"(,\s+)", semis[0])
        if names_gone(commas[0]):
            continue
        kept = commas[0] + "".join(commas[i] + commas[i + 1] for i in range(1, len(commas) - 1, 2)
                                   if not names_gone(commas[i + 1]))
        kept += "".join(semis[i] + semis[i + 1] for i in range(1, len(semis) - 1, 2) if not names_gone(semis[i + 1]))
        tail = sentence.rstrip()[-1:]
        out.append(kept.rstrip(" .!?\n") + (tail if tail in ".!?" else ""))
    return re.sub(r"[ \t]+\n", "\n", "".join(out)).strip()


#: The live context a turn may be told beside the rules: (key, title, source, what it holds).
CONTEXT = (
    ("location", "Where you are", "memory",
     "Where you are, from your browser's location or the place you typed in Settings, and your time zone's "
     "name with the clock."),
    ("inboxes", "Which inbox is whose", "memory", "Which connected mailbox is yours and which is shared."),
    ("own-mail", "Rouh's own email address", "tools", "The address Rouh sends from."),
    ("goals", "Your goals", "memory", "Your goals in a few lines, and the whole of this chat's own goal."),
    ("terms", "Plain words, and the terms you asked about", "memory",
     "The terms you asked the meaning of, to be explained whenever they come up, and a request you keep "
     "typing by hand, offered once as scheduled work."),
    ("synapse", "Synapse Master, and how to read it", "memory",
     "What Synapse Master holds and the tools that read and change it (in a Synapse dataset's own chat, which "
     "dataset is open)."),
    ("phone", "What was sent to your phone", "memory", "What Rouh lately sent you on Telegram."),
    ("heartbeat", "What the heartbeat noted", "memory", "What Rouh noted on its own since you last talked."),
    ("genes", "Genes on offer", "memory", "Kept genes Rouh may offer you."),
    ("gene-drafts", "Genes on the fly", "tools", "Whether Rouh may offer to draft a gene."),
    ("meetings", "The meeting library", "tools", "When to read a meeting with the meeting tools."),
    ("catalogue", "The list of tools", "tools", "One line for each tool this chat can use."),
    ("general-summary", "Earlier messages, summed up", "chat",
     "The running summary of the long chat that was General, so every chat knows what was said before."),
    ("task", "This chat's task", "chat",
     "In a task's chat: the task, its goal, AGENTS.md, notes and pages, as set in the strip under the chat's "
     "title."),
    ("page", "The page beside the chat", "chat", "The page open on the canvas, and what you selected on it."),
)
_CONTEXT_SOURCE = {k: src for k, _t, src, _w in CONTEXT}

#: The one line that stands for Synapse in the list: it is too big to list, and is told whole or not at all.
SYNAPSE_LINE = ("All of Synapse, Rouh's memory: what it has learned about you and your people, read for "
                "each message and found by automatic recall.")


def locked(r: dict) -> bool:
    """A rule no switch takes away: permission, privacy and safety (its group is Asking and permissions, or
    it is marked so, `guard` in its row), and the few built-in rules a chat cannot work without (`CORE`)."""
    return source_of(r) in ("safety", "builtin")


def source_of(r: dict) -> str:
    """Which switch a rule follows: "safety" or "builtin" (none, always on), "memory", "tools" or "rules"."""
    if bool((r.get("when") or {}).get("guard")) or bool(r.get("guard")) or r.get("group") == "asking":
        return "safety"
    key = str(r.get("key") or "")
    if r.get("place"):
        if key in CORE:
            return "builtin"
        if key in MEMORY_RULES:
            return "memory"
        return "tools"
    return "rules"


def rule_item(r: dict) -> str:
    """A rule's id in a chat's list of items turned off one by one."""
    return "rule:" + str(r.get("id") or "")


def rule_told(r: dict, reads: dict) -> bool:
    """Whether a turn with these switches (`switches`) is told this rule."""
    if reads.get("plain"):
        # Simple chat: none of Rouh's rules, only how a spoken turn works mechanically (`PLAIN_RULES`).
        return str(r.get("key") or "") in PLAIN_RULES and bool(r.get("place"))
    src = source_of(r)
    if src in ("safety", "builtin"):
        return True
    if rule_item(r) in set(reads.get("off") or ()):
        return False
    if src == "tools" and not reads.get("save", reads["memory"]) and str(r.get("key") or "") in KEEPING_RULES:
        return False
    if src == "rules":
        from . import tool_rules

        # A rule of the person's told with its tools goes with them as well: with either side of tools on,
        # it is attached to its tools only if they are offered (`tool_rules.attach`).
        return bool(reads["rules"]) and (any_tools(reads) or not tool_rules.told_with_tools(r))
    if src == "tools" and reads.get("light"):
        from . import tool_rules

        # Simple chat: a built-in rule about a tool comes only with the tool, never in the prompt.
        return any_tools(reads) and tool_rules.told_with_tools(r)
    if src == "tools":
        from . import tool_rules

        # A built-in rule told with its tools goes with whichever side they are on; the rest of the built-in
        # rules about how the screen, the orb, mail, jobs and the workspace work go with Rouh Tools.
        if tool_rules.told_with_tools(r):
            return any_tools(reads)
        return rouh_tools(reads)
    return bool(reads[src])


def _told_with(r: dict) -> str:
    """What a rule told only on demand comes with, for its row in the strip's panel (`rouh/rule_tiers.py`):
    "the Calendar tools", "a message about the orb", or both; "" for a rule told every turn it applies."""
    from . import rule_tiers, tool_rules

    bits = []
    if tool_rules.told_with_tools(r):
        bits.append(tool_rules.said(tool_rules.targets(r)))
    names = [rule_tiers.TOPICS[t][0] for t in rule_tiers.topics_of(r)]
    if names:
        bits.append("a message about " + (names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]))
    return ", or ".join(bits)


def rouh_tools(reads: dict) -> bool:
    """Whether Rouh's own tools are on in a turn with these switches (`switches`)."""
    return bool(reads.get("rouh_tools", reads.get("tools", True)))


def any_tools(reads: dict) -> bool:
    """Whether any tool at all is on in a turn with these switches: Rouh's or the model's own."""
    return rouh_tools(reads) or bool(reads.get("llm_tools", reads.get("tools", True)))


def context_told(key: str, reads: dict) -> bool:
    """Whether a turn with these switches is told this piece of live context (`CONTEXT`)."""
    src = _CONTEXT_SOURCE.get(key, "chat")
    if reads.get("plain"):
        # Simple chat: only the list of the model's own tools, when they are on, so a picture can be found.
        return key == "catalogue" and any_tools(reads)
    if "ctx:" + key in set(reads.get("off") or ()):
        return False
    if key in ("inboxes", "synapse"):   # about the person, and about the tools that read it
        return bool(reads["memory"]) and rouh_tools(reads)
    if key == "general-summary":   # what was said in other chats is memory: off with Memory off
        return bool(reads["memory"])
    if key == "catalogue":   # the list of whichever tools are offered
        return any_tools(reads)
    if src == "tools" and reads.get("light"):
        return False
    if src == "tools":
        return rouh_tools(reads)
    return src == "chat" or bool(reads[src])


def anonymous(text: str, who=None, *, owner=...) -> str:
    """Text with the person's name taken out, for a turn with Memory off: the owner's marks are said as "the
    person", and their name written out in a rule of their own is too."""
    from . import owner as owners

    if not isinstance(text, str) or not text:
        return text
    table = {"‹owner›": "the person", "‹Owner›": "The person", "‹owner_full›": "the person",
             "‹company›": "their company", "‹he›": "they", "‹He›": "They", "‹him›": "them", "‹his›": "their",
             "‹His›": "Their", "‹himself›": "themself"}
    if owners.OPEN in text:
        text = owners._MARK.sub(lambda m: table[m.group(0)], text)
    if owner is ...:
        try:
            found = owners.resolve(who)
        except Exception:  # noqa: BLE001
            found = None
    else:
        found = owner
    names = []
    if found is not None:
        for n in (found.full_name, found.name):
            n = str(n or "").strip()
            if len(n) >= 2:
                names.append(n)
                names += [w for w in n.split() if len(w) >= 3]
    for n in sorted(set(names), key=len, reverse=True):
        text = re.sub(r"\b" + re.escape(n) + r"(?:'s)?\b",
                      lambda m: "the person's" if m.group(0).endswith("'s") else "the person", text)
    return text
