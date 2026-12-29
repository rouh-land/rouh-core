"""The registry's tools for what Rouh keeps and is told: a rule or a note remembered, forgotten and listed, another
assistant's setup brought in, skills, and the rules every agent is told.

`MemoryTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_memory_tools` declares its tools
through the registry's `_own`, called in the registry's own order (`ToolRegistry._build`), and the handlers they run
follow it.
"""
from __future__ import annotations

import asyncio
import json

from .. import agent_import, skill_hub


class MemoryTools:
    """Tools that keep, list and drop what Rouh remembers, and what its agents are told."""

    def _memory_tools(self) -> None:
        """What Rouh remembers, another assistant's setup, skills, and the agents' instructions."""
        self._own(
            "remember",
            "Keep something for later conversations, as one of three things (`rouh/rules.py`), and say back "
            "where it went in the words this tool gives:\n"
            "- as \"rule\": how you must act, always or never (\"never sign my name\", \"use my work calendar\"). "
            "Told word for word to every conversation; with for, only when that person, task or project is "
            "involved.\n"
            "- as \"note\": something true to look up later (a decision, a fact, a detail). Kept in Synapse Master "
            "and found by search when needed; not told to every conversation.\n"
            "- as \"vocabulary\": what the person means by a word or a nickname (\"Bo\" = Robert Smith, also "
            "\"Bobby\"). Kept in Vocabulary in Synapse Master, and put beside any message that uses the word or one "
            "of its aliases; a meaning, never an instruction, so how to act on it (which address, which calendar) "
            "is a rule.\n"
            "When it is not clear whether it is a rule or a note, ask: a fact to keep, or a rule to always follow?\n"
            "A rule has no length limit and is kept whole: one long rule stays one rule, never split into parts. "
            "Keep its form: its line breaks, blank lines and Markdown (**bold**, \"- \" bullets, a nested bullet "
            "indented two spaces under its parent), which the Rules page draws as it is written.",
            {
                "type": "object",
                "properties": {
                    "as": {"type": "string", "enum": ["rule", "note", "vocabulary"]},
                    "text": {"type": "string",
                             "description": "The rule or the note, whole and in the person's words, however long, "
                                            "with its line breaks and Markdown bullets as written."},
                    "for": {"type": "string",
                            "description": "Only for a rule that governs one person, task or project, or the "
                                           "person, task or project a vocabulary entry is about: its name, as the "
                                           "person said it. Leave out for a rule that always applies."},
                    "term": {"type": "string", "description": "For vocabulary: the word itself."},
                    "meaning": {"type": "string", "description": "For vocabulary: what the person means by it."},
                    "aliases": {"type": "array", "items": {"type": "string"},
                                "description": "For vocabulary: other names for the same thing."},
                    "key": {"type": "string", "description": "For a note: a short title."},
                    "asked": {"type": "boolean",
                              "description": "For a rule or vocabulary: true when the person asked in this turn for "
                                             "it to be kept, false when you keep it on your own from what they "
                                             "said. The Rules page flags which rules the person added and which "
                                             "Rouh added by itself."},
                    "useful": {"type": "boolean",
                               "description": "For a rule without for: true when it would help anybody's Rouh "
                                              "as it is, with nothing in it about this person, their people, "
                                              "accounts or machines. The Rules page labels it Useful, and the "
                                              "person decides whether to make it standard for every Rouh."},
                },
                "required": ["as"],
            },
            self._remember,
            brief="Keep a rule, a note or a word for later chats",
        )
        self._own(
            "forget",
            "Delete a rule or an entry of the person's Vocabulary, found by a few of its words. Several matches are "
            "said back and nothing is deleted. A note in Synapse is deleted with synapse_delete.",
            {
                "type": "object",
                "properties": {"text": {"type": "string", "description": "Words of the rule or the entry to forget."}},
                "required": ["text"],
            },
            self._forget,
            brief="Delete a rule or a Vocabulary entry",
        )
        self._own(
            "list_memory",
            "List the rules (always, and for particular people, tasks and projects), the person's Vocabulary, "
            "and anything still waiting in the old memory. Notes are in Synapse: synapse_find or synapse_query.",
            {"type": "object", "properties": {}},
            self._list_memory,
            brief="List the rules and the Vocabulary",
        )
        # Import from OpenClaw and Hermes (25 November 2026, `rouh/agent_import.py`): their persona, memory and skills.
        self._own(agent_import.TOOL_NAME, agent_import.DESCRIPTION, agent_import.SCHEMA, self._import_agent,
                  brief="Import an OpenClaw or Hermes setup: persona, memory and skills")
        # Skills from ClawHub and the Hermes Skills Hub (4 December 2026, `rouh/skill_hub.py`): searched,
        # checked for licence and safety, installed for every job, listed and taken out.
        self._own(skill_hub.TOOL_NAME, skill_hub.DESCRIPTION, skill_hub.SCHEMA, self._skills,
                  brief="Find, check, install or remove agent skills from ClawHub and Hermes")
        self._own(
            "agent_instructions",
            "Read or change what every agent Rouh starts (a job, a run of the one program, a worker) is "
            "told before anything else: the rules on the Rules page whose Agent switch is on "
            "(`rouh/agent_instructions.py`). Every rule there has two switches, Chat (told in your "
            "conversations) and Agent (told to every agent). Use this when the person says \"add an agent "
            "instruction\", \"tell every agent ...\", \"agents should always ...\", or asks to change, "
            "switch off or delete one; for a rule for conversations use remember/forget.\n"
            "- list: every rule agents are told, with its ref, under its heading. Read it before you change one.\n"
            "- add: text is the person's own words, exactly as they said them, never a summary or a "
            "rewording; title is a few words that name it; group is a Rules page group, or leave it out to "
            "sort it by its words. It is added with Agent on and Chat off.\n"
            "- edit: id (its ref), and the new text (their exact words).\n"
            "- enable, disable: id; turns its Agent switch on or off, leaving Chat as it is.\n"
            "- delete: id. The rule is gone from chats and agents alike.\n"
            "Say back in one sentence what changed. It reaches the next agent that starts.",
            {
                "type": "object",
                "properties": {
                    "action": {"type": "string",
                               "enum": ["list", "add", "edit", "enable", "disable", "delete"]},
                    "id": {"type": "string", "description": "The rule, by the ref list gives (r:...)."},
                    "text": {"type": "string",
                             "description": "The instruction, in the person's own words, exactly."},
                    "title": {"type": "string", "description": "A few words that name it."},
                    "group": {"type": "string", "description": "A Rules page group's name, or none."},
                },
                "required": ["action"],
            },
            self._agent_instructions,
            brief="Read or change what every agent Rouh starts is told first",
        )

    async def _remember(self, args, emit):
        """Keep a rule, a note or an entry of Vocabulary, and answer with where it went (`rouh/rules.py`)."""
        from .. import rules

        return await asyncio.to_thread(rules.remember, dict(args), chat_id=self.memory.answering_chat() or "")

    async def _skills(self, args, emit):
        """A skill from ClawHub or the Hermes Skills Hub found, checked, installed, listed or removed
        (`rouh/skill_hub.py`); what the catalogs wrote comes back boxed as quoted data."""
        from .. import skill_hub
        from ..tenancy import speaker

        return await skill_hub.tool(dict(args or {}), speaker())

    async def _import_agent(self, args, emit):
        """An OpenClaw or Hermes setup brought in, previewed, listed or undone (`rouh/agent_import.py`)."""
        from .. import agent_import, rules

        return await asyncio.to_thread(lambda: agent_import.tool(dict(args or {}), rules.master()))

    async def _forget(self, args, emit):
        from .. import rules

        return await asyncio.to_thread(rules.forget, dict(args))

    async def _list_memory(self, args, emit):
        from .. import rules

        def listing():
            ds = rules.master()
            return json.dumps(rules.listing(ds) if ds else {}, ensure_ascii=False)

        return await asyncio.to_thread(listing)

    async def _agent_instructions(self, args, emit):
        """The rules every agent is told, read or changed by the person's words (`rouh/agent_instructions.py`)."""
        from .. import agent_instructions as ai, rules
        from ..modeldefaults import org_now

        action = str(args.get("action") or "list")
        by = "Rouh, asked in a conversation"

        def act() -> str:
            org = org_now()
            if action == "list":
                return ai.listing(org)
            if action == "add":
                row = ai.add(org, title=str(args.get("title") or ""), text=str(args.get("text") or ""),
                             group=str(args.get("group") or ""), by=by,
                             origin=rules.origin_of("you", "Added by Rouh, asked by you in a conversation."))
                return (f"Added as rule r:{row['id']}, \"{row['title']}\", with its Agent switch on and Chat off. "
                        "Every agent that starts from now on is told it.")
            ident = str(args.get("id") or "").strip()
            if not ident:
                return "Say which rule, by the ref list gives. Nothing was changed."
            ref = ident if ident.startswith("r:") else f"r:{ident}"
            ds = ai.owner_master(org)
            if not ds:
                return "There is nobody whose rules these are. Nothing was changed."
            if action == "edit":
                done = rules.edit_rule(ds, ref[2:], str(args.get("text") or ""), by=by)
                return (f"Rule {ref} now reads as it was given." if done else
                        f"There is no rule {ref}. Nothing was changed.")
            if action in ("enable", "disable"):
                done = rules.set_switch(ds, ref, "agent", action == "enable", by=by)
                return (f"Rule {ref}'s Agent switch is {'on: agents are told it' if action == 'enable' else 'off: agents are not told it'}."
                        if done else f"There is no rule {ref}. Nothing was changed.")
            if action == "delete":
                done = rules.delete_rule(ds, ref[2:], by=by)
                return (f"Deleted rule {ref}. Neither chats nor agents are told it." if done else
                        f"There is no rule {ref}. Nothing was changed.")
            return f"There is no action {action}. Nothing was changed."

        try:
            return await asyncio.to_thread(act)
        except (ValueError, LookupError) as exc:
            return f"{exc} Nothing was changed."
