"""The system prompt of a chat's turn: the rules in their places, and the live context among them.

`SystemPrompt` is a part of `rouh.brain.Brain`. `_system` builds the prompt of every loop's requests, Simple chat's
is `_plain_system`, and what each stretch of live context says is worked out in `rouh/brain_blocks.py`.
"""
from __future__ import annotations

import logging

from . import (clock, demo, heartbeat, llmlog, location, promptcache, replymode, senders, telegram_chat, toolsearch,
               turnmarks, untrusted)
from .brain_blocks import (_born_name, _decisions_block, _fork_task_block, _gene_drafts_line, _gene_offers_block,
                           _general_summary_block, _goals_block, _inboxes_line, _incubator_block, _luna_names,
                           _master_now, _meetings_block, _new_rouh, _nickname_now, _own_mail, _page_block,
                           _reading_block, _reads_off_line, _reply_parts, _robot_block, _rouh_hosts, _rules_parts,
                           _say_for, _subtask_block, _synapse_block, _task_files_block, chat_reads)
from .brain_recall import _recall_on
from .brain_tools import _tool_names
from .config import GOOGLE, OPEN_PROVIDERS, XAI, provider_of
from .version import get_version

log = logging.getLogger("rouh.brain")

# What a conversation is told. Until 21 October 2026 it was written in `brain.py`: `SYSTEM`, one long string, and
# a dozen paragraphs beside it added by which tools a turn had. Petar, that night: "lets move those to the
# rules please". Every word of it is a rule on the Rules page now, a rule of the person's in Synapse Master
# like any other (`rouh/rules.py`; until 30 October 2026 Rouh's own were "built-in", kept apart), and
# `Brain._system` puts them together with the live context only the code knows (`rouh/prompting.py`).
#
# Where the tool catalogue and the person's rules without a place of their own go among the rules placed in
# the cached part: after every placed rule they may overrule, before the turn marks.
CATALOGUE_AT = 160
PERSONAL_AT = 200
# Where Rouh's own address goes among them, and the date and the time in the part told with the clock.
OWN_MAIL_AT = 12
CLOCK_AT = 10
# And where the person's rules for a written or a spoken reply go in the part told with the clock: after this
# turn's own line, before the turn marks, last because the model reads the end of a system prompt best.
REPLY_RULES_AT = 910
#: The lines of live context a turn on the stage in demo mode is still told: the genes on offer and
#: whether Rouh may draft one, which are Rouh's own and nobody's life (`rouh/demo.py`).
_STAGE_CONTEXT = frozenset({140, 150})


class SystemPrompt:
    """`Brain`'s system prompt."""

    def system_text(self, openai: bool = False) -> str:
        """The system prompt as plain text, for anything that reads it back.

        `openai` is the prompt a turn answered by Luna is given, which differs
        from Claude's only in the rules kept to an OpenAI model: which model it
        is ("model-luna") and the web with one tool ("web-luna").
        """
        return "\n\n".join(block["text"] for block in self._system(openai=openai))

    def _plain_system(self, plan, names, kind: str, mode, chat: str, reads: dict) -> list[dict]:
        """Simple chat's system prompt: plain talk with the model (Petar, 18 November 2026: "we are gearing for
        simple chat to be plain LLM direct talking"). Who it is talking with and the clock, the one-line list
        of the model's own tools when they are on (so a picture can be found), and in a turn spoken into the
        microphone the turn marks, which the software needs to know the person has finished
        (`reading.PLAIN_RULES`). Nothing of Rouh's: no rule, no memory, no gene offer, no task or page."""
        from . import owner, prompting, reading, rules as rules_mod
        from .modeldefaults import org_now

        org = org_now()
        situation = prompting.Situation(
            tools=frozenset(names), provider=kind, reply=mode.reply, heard=mode.heard, marks=mode.marks,
            channel="telegram" if telegram_chat.FROM_PHONE.get() is not None else "", flags=frozenset())
        ds = _master_now()
        allow = (lambda r: reading.rule_told(r, reads))
        cached = prompting.Prompt(situation, "cached", {}, placed=[], allow=allow)
        cached.context("You are talking with ‹owner_full›.", "Who the person is", "rouh/owner.py")
        if plan is not None and plan.catalogue and reading.context_told("catalogue", reads):
            cached.add(toolsearch.shorten(plan.catalogue), kind="catalogue", key="rouh/toolsearch.py",
                       title="The tool catalogue", why="the model's own tools, named; never a rule")
        text, segments = cached.finish(say=owner.say)
        prompting.keep(org, text, segments)
        now = clock.now()
        turn = prompting.Prompt(situation, "turn", {
            "came": replymode.came(mode), "finished": turnmarks.FINISHED,
            "cut_off": turnmarks.CUT_OFF_MID_THOUGHT, "still_thinking": turnmarks.STILL_THINKING},
            placed=rules_mod.placed(ds, "turn"), allow=allow)
        turn.at(CLOCK_AT)
        turn.context(f"Today is {now.strftime('%A, %d %B %Y')}. The time is {now.strftime('%H:%M')} "
                     f"(UTC{clock.offset(now)}).", "The date and the time", "rouh/clock.py")
        said, told = turn.finish(say=owner.say)
        prompting.keep(org, said, told)
        return [{"type": "text", "text": text, "cache_control": dict(promptcache.LONG)},
                {"type": "text", "text": said}]

    def _system(self, plan: toolsearch.Plan | None = None,
                openai: bool | str = False, seeds: str = "", recall: str = "",
                asked: str = "", named: str = "") -> list[dict]:
        """The system prompt as two blocks: the part that is the same for every
        turn, cached, and the clock after it, which is not.

        Every word of it that is an instruction is a rule on the Rules page
        (`rouh/rules.py`), each told where its row says it applies: those with
        a place of their own at that place (`rules.placed`), the rest in the
        person's sections. Everything else in it is live context the code
        works out, named as such in what the request was told
        (`prompting.told`).

        `plan` is the turn's tools (`rouh/toolsearch.py`), whose catalogue goes
        into the cached part: one line per tool, the same from one turn to the
        next, in front of the person's rules, which change more often.

        `openai` is the one Luna is given (`rouh/luna.py`): the rules kept to
        an OpenAI model are told instead of Claude's.

        `seeds` are what the person's message found in Synapse Master
        (`seeds_for_turn`), for this turn alone, after the clock, and
        `recall` what automatic recall found about what it names
        (`memory_for_turn`), after them."""
        # A guest's turn is told its grant's page and rules, and none of the owner's (`rouh/senders.py`). Here, in
        # the one place every request of a turn builds its system prompt, fallbacks to another model included.
        sealed = senders.guest()
        if sealed is not None:
            return senders.system_blocks(sealed)
        from . import prompting, reading, rules as rules_mod, turn_reach
        from .modeldefaults import org_now

        # Somebody else's message in a chat of the owner's (`rouh/turn_reach.py`): the rules, the clock and their
        # message, and nothing the owner's life fills in.
        theirs = turn_reach.somebody_elses()

        names = _tool_names(getattr(self, "tools", None))
        # Which kind of model answers: Claude, OpenAI's (Luna's loop), or Google's or xAI's
        # (`rouh/compat.py`), which is given no web tool, so no rule about one is told.
        kind = "claude" if not openai else (
            "other" if isinstance(openai, str) and provider_of(openai) in (GOOGLE, XAI) + OPEN_PROVIDERS else "luna")
        if kind == "other":
            names = {n for n in names if n not in ("web_search", "web_fetch", "code_execution")}
        # How this turn came and how its reply goes out, written or spoken (`rouh/replymode.py`).
        mode = replymode.NOW.get()
        chat = self.memory.answering_chat() or ""
        # What the person set for this chat in Chat Options (`rouh/reading.py`): memory, their rules, tools.
        reads = chat_reads(chat)
        if not reads["memory"] or theirs:
            seeds = recall = ""
        # Recall from memory and Save to memory each leave their own tools out (`reading.memory_tools_off`).
        names = {n for n in names if n not in reading.memory_tools_off(reads)}
        # A side of tools turned off (`rouh/toolsides.py`): no rule about one of its tools is told, and with
        # Rouh Tools off nothing says what the screen, the orb, mail, jobs or the workspace are
        # (`reading.rule_told`).
        from . import toolsides

        names = {n for n in names if toolsides.keep(n, None, reads)}
        if reads.get("plain"):
            # Simple chat: plain talk with the model, told the person's name and the clock and no more.
            return self._plain_system(plan, names, kind, mode, chat, reads)
        # Every stretch of the prompt follows one of the switches (`rouh/reading.py`, "where everything a chat
        # is told comes from"); with Memory off the person is "the person", never their name.
        say = _say_for(reads)
        org = org_now()
        mine = _own_mail() if reading.context_told("own-mail", reads) else ""
        flags = {"own_mail" if mine else "no_own_mail"} if reads["rouh_tools"] else set()
        # Its own name, once it is born, and the rest of setting up for a few days after its
        # first run (`rouh/birth.py`, `rouh/web/firstrun.py`). What this Rouh knows of its setting up goes
        # with Memory.
        born = _born_name(org) if reads["memory"] else None
        if born:
            flags.add("born")
        # A nickname the person gave it on top of "Rouh", which it answers to as well.
        nick = _nickname_now(org) if reads["memory"] else ""
        if nick:
            flags.add("nicknamed")
        if reads["rouh_tools"] and _new_rouh(org):
            flags.add("new_rouh")
        if untrusted.rule_needed(names):
            flags.add("untrusted")
        if _recall_on() and not demo.on_stage() and reads["memory"]:
            flags.add("autorecall")
        situation = prompting.Situation(
            tools=frozenset(names), provider=kind, reply=mode.reply,
            heard=mode.heard, marks=mode.marks,
            channel="telegram" if telegram_chat.FROM_PHONE.get() is not None else "", flags=frozenset(flags))
        # On the stage in demo mode none of the person's own rules or words is told: the answer is
        # drawn as it is in front of an audience (`rouh/demo.py`).
        ds = _master_now()
        off = frozenset(reads.get("off") or ())
        personal = [] if demo.on_stage() else _rules_parts(self.memory, situation, locked_only=not reads["rules"],
                                                            off=off, remembers=reads["memory"] and not theirs)
        # The rules for particular people are chosen by who the conversation names, so they change the moment
        # somebody new is mentioned. In the cached part they rewrote the whole cache, instructions and tools
        # included: a follow-up 24 seconds after a turn that read a file naming a contact read nothing back (task
        # 182, step 182-24, request 826244). They are told with this turn's own context instead, after the
        # conversation, where a change costs nothing in front of it.
        people = [(w, m) for w, m in personal if m.get("key") == "rules:people"]
        personal = [(w, m) for w, m in personal if m.get("key") != "rules:people"]
        allow = (lambda r: reading.rule_told(r, reads))
        values = {"own_mail": mine, "rouh_name": born[0] if born else "", "born_day": born[1] if born else "",
                  "rouh_nickname": nick,
                  "app_dir": self.cfg.app_dir, "version": get_version()["human_readable"],
                  "repo": getattr(self.cfg, "assistant_repo", "") or "the folder configured for it",
                  "reading": "web_search" if openai else "web_search and\nweb_fetch",
                  "hosts": _rouh_hosts(),
                  "finished": turnmarks.FINISHED, "cut_off": turnmarks.CUT_OFF_MID_THOUGHT,
                  "still_thinking": turnmarks.STILL_THINKING}
        if openai:
            values.update(_luna_names(openai))
        cached = prompting.Prompt(situation, "cached", values, placed=rules_mod.placed(ds, "cached"), allow=allow)
        # Rouh's own address is a live value, not a rule (until 30 October 2026 the rule "own-mail").
        cached.at(OWN_MAIL_AT)
        if mine:
            cached.context(f"Your own email address is {mine}.", "Rouh's own email address", "rouh/inbox.py")
        cached.at(CATALOGUE_AT)
        if plan is not None and plan.catalogue and reading.context_told("catalogue", reads):
            # One line per area of tools, the exact names and no tool's own line: each comes with its own
            # description and rules when loaded (`toolsearch.grouped`; task 182, step 182-23). Simple chat too.
            listing = toolsearch.grouped(plan.catalogue)
            cached.add(listing, kind="catalogue", key="rouh/toolsearch.py", title="The tool catalogue",
                       why="made from the tool registry for this request's tools; never a rule")
        # The person's own rules and words, word for word, after every built-in rule they can overrule, and
        # before the turn marks, which are last on purpose: the rule about the very first character of every
        # reply, and the model reads the end of a system prompt best (`rouh/turnmarks.py`).
        cached.at(PERSONAL_AT)
        for words, meta in personal:
            cached.add(words, kind="personal", **meta)
        text, segments = cached.finish(say=say)
        prompting.keep(org, text, segments)

        # The part told with the clock: the person's clock, not this machine's (`clock.zone`).
        now = clock.now()
        # The name of the person's time zone says where they are, which goes with Memory; the offset does not.
        where = reading.context_told("location", reads)
        place = clock.place() if where else f"UTC{clock.offset(now)}"
        # The built-in rules told for this turn alone because the person's message is about their topic
        # (`rouh/rule_tiers.py`, tier 3): here, after the conversation, never in the cached part above.
        from . import rule_tiers

        topics = rule_tiers.detect(rules_mod.TURN_WORDS.get())
        for_topics = [r for r in rule_tiers.turn_rules(ds, topics, situation) if allow(r)]
        turn = prompting.Prompt(situation, "turn", {
            "came": replymode.came(mode), "today": now.strftime("%A, %d %B %Y"), "now": now.strftime("%H:%M"),
            "place": place, "offset": clock.offset(now), "finished": turnmarks.FINISHED,
            "cut_off": turnmarks.CUT_OFF_MID_THOUGHT, "still_thinking": turnmarks.STILL_THINKING,
            "hosts": values["hosts"], "repo": values["repo"], "reading": values["reading"]},
            placed=sorted(rules_mod.placed(ds, "turn") + for_topics,
                          key=lambda r: int(r["place"].get("position") or 0)), allow=allow)
        # The date and the time are live values, not a rule; what to make of them is the rule after them.
        turn.at(CLOCK_AT)
        turn.context(f"Today is {now.strftime('%A, %d %B %Y')}. The time is {now.strftime('%H:%M')} where the "
                     + (f"person is, on {place} time, which is UTC{clock.offset(now)}." if where
                        else f"person is, UTC{clock.offset(now)}."),
                     "The date and the time", "rouh/clock.py")
        # The owner's mode, Restricted or Unrestricted, is a live value too (`rouh/unrestricted.py`):
        # which of it applies to this turn is code's, and the words come with it.
        from . import unrestricted

        turn.context(unrestricted.told_for_turn(), "Permissions mode", "rouh/unrestricted.py")
        # Which switch each piece of live context follows (`reading.CONTEXT`); "" is the chat's own, or one
        # that holds only what the switches already decided (the turn's memory, what is turned off).
        follows = {20: "location", 30: "inboxes", 45: "task", 47: "page", 35: "general-summary", 40: "goals",
                   50: "task", 52: "task", 55: "task", 60: "task", 80: "meetings", 120: "phone", 130: "heartbeat",
                   70: "synapse", 140: "genes", 150: "gene-drafts"}
        for at, label, source, block in (
                # Where the person is, when they shared it in Settings.
                (20, "Where the person is", "rouh/location.py", location.prompt_line),
                # Which inbox is whose. Here and not in the cached part, because the person connects or
                # disconnects a mailbox in Settings at any time.
                (30, "Which inbox is whose", "rouh/inboxes.py", _inboxes_line),
                # The goals, and the whole of this chat's own: a step marked done changes it.
                # What the person turned off for this chat, so the model does not reach for it.
                (32, "What is turned off in this chat", "rouh/reading.py", lambda: _reads_off_line(reads)),
                # A task's chat: the task, its goal, AGENTS.md, notes and pages, as the person set it.
                (45, "What this chat is reading", "rouh/reading.py", lambda: _reading_block(chat)),
                # The page open on the canvas beside the chat, and what of it they selected or pointed at.
                (47, "The page beside the chat", "rouh/page_in_chat.py", _page_block),
                # The running summary of Earlier messages, the long chat that was General, in every chat.
                (35, "Earlier messages, summed up", "rouh/general_summary.py", lambda: _general_summary_block(chat)),
                (40, "The person's goals", "rouh/goals.py", lambda: _goals_block(chat)),
                # A subtask's parent as background, or a task's notes from its subtasks.
                (50, "The task's family", "rouh/subtasknotes.py", lambda: _subtask_block(chat)),
                # The task's current decisions, a fork's task's included, whatever the message says.
                (52, "The task's current decisions", "rouh/task_decisions.py",
                 lambda: _decisions_block(chat, bool(reads["memory"]))),
                # A fork of a task's chat says which task it is part of, which it may carry no words of.
                (55, "The task a fork is part of", "rouh/forks.py", lambda: _fork_task_block(chat)),
                # The files uploaded to this chat's task: one uploaded mid-conversation is known at once.
                (60, "The task's files", "rouh/objectindex.py", lambda: _task_files_block(chat)),
                # A Synapse dataset's own chat says which dataset is open.
                (70, "The open Synapse dataset", "rouh/synapse/chat.py", lambda: _synapse_block(chat)),
                # The Incubator's own chat says that it is, and what its list holds (`rouh/incubator.py`).
                (75, "The Incubator's chat", "rouh/incubator.py", lambda: _incubator_block(chat)),
                # The Robot chat's rules: spoken answers, and anyone in the home may be speaking (`rouh/robotchat.py`).
                (76, "The Robot chat", "rouh/robotchat.py", lambda: _robot_block(chat)),
                # The meeting library's meetings the person may read.
                (80, "The meeting library", "rouh/synapse/meetings.py", _meetings_block),
                # What the person's message found in Synapse Master (`rouh/synapse/messageseeds.py`).
                (90, "What the message found in Synapse", "rouh/synapse/messageseeds.py", lambda: seeds),
                # What automatic recall found, in its untrusted box (`rouh/synapse/autorecall.py`).
                (100, "Background memory", "rouh/synapse/autorecall.py", lambda: recall),
                # A turn from the phone: what was lately sent there (`telegram_chat.prompt_now`). Its
                # instruction is the built-in rule before it.
                (120, "What was sent to the phone", "rouh/telegram_chat.py", telegram_chat.prompt_now),
                # What the heartbeat noted silently since the person last talked to Rouh, once.
                (130, "What the heartbeat noted", "rouh/heartbeat.py", lambda: heartbeat.prompt_block(
                    chat, str((llmlog.current() or {}).get("turn_id") or ""))),
                # Kept genes on offer, only in a turn the person started (`evolution.offers_block`).
                (140, "Genes on offer", "rouh/evolution.py", lambda: _gene_offers_block(chat)),
                # Whether Rouh may offer to draft a gene, as the person set it (`genedraft`).
                (150, "Genes on the fly", "rouh/genedraft.py", lambda: _gene_drafts_line(chat)),
                # A request typed again and again, offered once as scheduled work, and plain words.
                (160, "Asked again, and plain words", "rouh/asked_again.py", lambda: asked),
                # Another chat the person's message names by its link or id, read before this answer.
                (165, "Other chats the message names", "rouh/chat_refs.py", lambda: named)):
            turn.at(at)
            if demo.on_stage() and at not in _STAGE_CONTEXT:
                # What only the person's own life fills in, left out on the stage (`rouh/demo.py`).
                continue
            if theirs and at not in turn_reach.TOLD:
                # The owner's own, never told to a turn for somebody else; a block added here is not either.
                continue
            if at in follows and not reading.context_told(follows[at], reads):
                continue
            try:
                got = block()
            except Exception:  # noqa: BLE001 - a line of context is never worth a turn
                log.exception("%s could not be put in the prompt", label)
                got = ""
            if got:
                turn.context(got, label, source)
        # Last of all: how this turn reached them and how the reply reaches them (a built-in rule), the
        # person's rules for a written or a spoken reply, and the turn marks for words heard by the
        # microphone, the only ones that stop mid-thought. Here and not in the cached part, so a chat moving
        # between typing and talking reads the rest from the cache, and last because the model reads the end
        # of a system prompt best, which matters most for the mark on the very first character of a reply.
        turn.at(REPLY_RULES_AT)
        for words, meta in people:
            turn.add(words, kind="personal", **meta)
        try:
            for words, meta in ([] if demo.on_stage() else _reply_parts(mode.reply, situation,
                                                                        locked_only=not reads["rules"], off=off)):
                turn.add(words, kind="personal", **meta)
        except Exception:  # noqa: BLE001 - the rest of the prompt is still told
            log.exception("the rules for this reply could not be put in the prompt")
        said, told = turn.finish(say=say)
        prompting.keep(org, said, told)
        told_ids = {str(r["id"]) for r in for_topics}
        # Into the turn's own record, made by the turn before this runs on its thread (`_turn`): a value set
        # here would stay in this thread's copy of the context.
        record = rule_tiers.TURN.get()
        if record is not None:
            record.clear()
            record.update({"version": rule_tiers.VERSION if rule_tiers.applied() else "", "topics": topics,
                           "on_demand": rule_tiers.on_demand_topics(ds),
                           "told": sorted({t for r in for_topics for t in rule_tiers.topics_of(r) if t in topics}),
                           "rules": [m.get("title") or m.get("key") for m in told if m.get("key") in told_ids],
                           "chars": sum(int(m.get("chars") or 0) for m in told if m.get("key") in told_ids)})
        # The breakpoint is on the first block, and it caches the tools with
        # it: everything in front of it is the same for every turn of every
        # chat until a rule changes or Rouh is deployed again.
        return [{"type": "text", "text": text, "cache_control": dict(promptcache.LONG)},
                {"type": "text", "text": said}]
