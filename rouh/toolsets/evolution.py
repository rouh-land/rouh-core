"""The registry's tools that change what Rouh is: the models it answers with, its updates, and its genes offered,
drafted and rejected.

`EvolutionTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_evolution_tools` declares its
tools through the registry's `_own`, called in the registry's own order (`ToolRegistry._build`), and the handlers
they run follow it. Each does what its page's button does, through the same module.
"""
from __future__ import annotations

import asyncio
import contextlib

from .. import modeldefaults


class EvolutionTools:
    """Tools that change Rouh's models, its version and its genes, on the person's word."""

    def _evolution_tools(self) -> None:
        """Which models answer, Rouh's updates, and a gene offered, drafted or rejected."""
        self._own(
            "model_defaults",
            "Read or change which models Rouh uses, for the whole organisation. First the mode, "
            "the one choice most people make: 'best' (every chat message answered by the smart "
            "model), 'balanced' (the default: a router, OpenAI's Decisions API on GPT-6 Luna, reads "
            "each message and the cheap model answers only when it is surer than the bar, 90% unless "
            "changed, that the message is easy; otherwise the smart model) or 'saver' (every chat "
            "message on the cheap model, and nothing paid per token for a model above it; Claude "
            "Code and Codex runs, which run on subscriptions, keep the smart model). Set it with "
            "'which' 'mode' and 'mode'. 'which' 'bar' with 'bar' (a percentage, or empty for the "
            "service's) sets the router's bar by hand. Behind them, under Customise: two tiers, "
            "'cheaper' and 'smart' (Daily and Best before 23 October 2026, both now Smart). Each "
            "tier is an ordered list of models across four providers, Anthropic, OpenAI, Google "
            "(Gemini) and xAI (Grok), and a use asks the first model on it whose provider has a key "
            "here (Google's and xAI's keys are typed into Anatomy, Behaviour, Models); a use that can only ask "
            "one provider asks that provider's first model. Every use of a model is on one of the two tiers, or on a model of its "
            "own (Custom, an ordered list too), named by its id in 'which': 'general' (Rouh, this conversation, and its "
            "forks), 'chats' (every other chat), chat titles, filing, Clockwork's titles and words, "
            "the heartbeat's wake-up check (which may also be 'off') and decision, code runs, Codex "
            "runs, the nightly runs, background workers, run summaries, "
            "helpers, Ask AI and page comments, source checks, the gene log, mail cases, Slack, "
            "goals, the morning brief and meetings. The mode moves only what "
            "nobody set by hand: a locked use keeps its own. Nobody picks how deeply a model "
            "thinks: each model comes with its own level, from its benchmarks. "
            "There are two boxes, each with its own Auto toggle: 'tiers' (the two tiers, the "
            "Models box) and 'uses' (Each use). With a box on Auto (the default) everything in "
            "it follows the Rouh model service on rouh.land, the standard Rouh fetches from it "
            "once a day, except what is locked, and cannot be changed. Two choices apart from Auto: "
            "'which' 'share' with 'on' shares the anonymous daily totals with rouh.land or not, and "
            "'which' 'compare' with 'on' (and 'per_day') turns the blind comparisons on or off, "
            "which send the person's own request to a second provider and ask them to vote. With a box's Auto off the person's own manual settings "
            "apply there and can be changed, and no standard moves them; Sync, a one-time "
            "press, makes a box's manual settings what the service says now, except what is "
            "locked. A locked tier or use is left alone by Auto, Sync, Reset to defaults, a "
            "new standard and the mode. They "
            "are all in Settings under Models, and changing them here changes them there.\n\n"
            "Use it when the person asks about or changes which model something uses: 'switch "
            "to Saver', 'use the best model for everything', 'put Sonnet in Cheaper', 'make "
            "Gemini first in Smart', 'move chat titles to Smart', 'put run summaries "
            "on Sonnet 5', 'lock code runs', 'set the router's bar to 95%', 'turn Auto off', "
            "'sync the models', 'what does General use?', 'reset the models'. To change a tier, 'which' is the tier and 'model' a model to move to "
            "the front of its list (added if it was not on it), or 'models' its whole list in "
            "order; 'main' alone, a provider, moves that provider's first model to the front. To "
            "move a use, 'which' is the use and 'tier' the tier, or 'model' or 'models' models of "
            "its own. 'lock' "
            "true or false with a tier or a use locks or unlocks it. 'which' 'auto' with "
            "'on' turns Auto on or off in the box 'box' ('tiers' or 'uses'; both when no box "
            "is named); 'sync' with 'box' makes that box's manual settings what the service "
            "says now, except what is locked (every box with Auto off when no box is named); "
            "'undo_sync' puts back what the last Sync or Reset changed; 'reset' with 'box' "
            "puts that box's manual settings not locked back to the defaults. A tier can only "
            "be changed with the tiers' Auto off, and a use with Each use's Auto off: turn it "
            "off first when the person asks for a change, and say so. With nothing to change "
            "it only says what they are.\n\n"
            "Only on the person's own words, and only an administrator of the organisation "
            "may change them. Say what they are now, in a few words.",
            {
                "type": "object",
                "properties": {
                    "which": {"type": "string",
                              "enum": ["mode", "bar"] + list(modeldefaults.TIERS)
                              + list(modeldefaults.BY_ID) + ["auto", "share", "compare", "sync",
                                                             "undo_sync", "reset"],
                              "description": "'mode', 'bar', a tier (cheaper, smart), a use's id, "
                                             "'auto', 'sync', 'undo_sync' or 'reset'. Needed to "
                                             "change anything."},
                    "mode": {"type": "string", "enum": list(modeldefaults.MODES),
                             "description": "With 'which' 'mode': best, balanced or saver."},
                    "bar": {"type": "string",
                            "description": "With 'which' 'bar': how sure the router must be that a "
                                           "message is easy, such as '95%', or empty to follow "
                                           "the service's."},
                    "box": {"type": "string", "enum": list(modeldefaults.BOXES),
                            "description": "With 'auto', 'sync' or 'reset': the box, 'tiers' "
                                           "(the Models box) or 'uses' (Each use). Both when "
                                           "not given."},
                    "model": {"type": "string",
                              "description": "A model to move to the front of a tier's list, or a "
                                             "use's model of its own (Custom). Any provider's: one of "
                                             + ", ".join(m for m, _ in modeldefaults.MODEL_CHOICES)
                                             + ", or one added for OpenRouter or the organisation's own "
                                             "server, written openrouter/<its id> or local/<its id>."},
                    "models": {"type": "array", "items": {"type": "string"},
                               "description": "A tier's whole list, or a use's own (Custom), first "
                                              "asked first, each model as for 'model'."},
                    "main": {"type": "string", "enum": list(modeldefaults.PROVIDERS),
                             "description": "A provider whose first model on the tier moves to "
                                            "its front."},
                    "per_day": {"type": "integer",
                                "description": "With 'which' 'compare': at most this many blind "
                                               "comparisons a person a day, 0 to 10."},
                    "tier": {"type": "string",
                             "enum": list(modeldefaults.TIERS) + [modeldefaults.OFF],
                             "description": "The tier to put a use on; 'off' only for the "
                                            "heartbeat's wake-up check."},
                    "lock": {"type": "boolean",
                             "description": "Lock (true) or unlock (false) the tier or use in 'which'."},
                    "on": {"type": "boolean",
                           "description": "With 'which' 'auto': Auto on (true) or off (false), "
                                          "in 'box'; with 'share' or 'compare', that one on or off."},
                },
            },
            self._model_defaults,
            brief="Read or change which models Rouh uses",
        )
        self._own(
            "update_rouh",
            "Rouh's updates: bring this Rouh's own code to the newest release of Rouh, the same way "
            "Anatomy, Meta, Changes does with its button 'Update to the newest Rouh'. Released changes "
            "from shared rouh-core main are prepared one by one beside the running code: exact copies when their files match, "
            "otherwise a frontier job adapts their purpose while respecting this Rouh's genes. "
            "Database changes require a protected backup and rehearsal; security changes require "
            "proof before and after. A release comes in whole, as one undo point, or not at all: when one "
            "change cannot pass, all of it waits, with the reason, and Rouh stays "
            "on the version it has; if it stays stopped there, Rouh brings itself to the "
            "whole newest release by itself (Unstuck), so nothing waits behind it for long. Every update is a run of its own, on the orb, that drives "
            "the walk step by step: check_tasks and look_at_task say where it got to and why it "
            "stopped. 'action' 'check' (the default) says the version here, the newest, what "
            "is new, the update's run if one is going, and how the last update went; 'update' starts "
            "the update's run now (only on the person's own words, such as 'update yourself to the "
            "newest Rouh'), which restarts Rouh once at the end: say that its run has started, name "
            "the run, and that a note in General will say how it went, with a link to the run; "
            "'mode' with 'mode' sets how updates come: 'ride' (Ride along: by itself, at a quiet "
            "moment, at most once a day), 'press' (Update when I press) or 'own' (My own path: "
            "nothing comes in unless they press the button themselves).",
            {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["check", "update", "mode"]},
                    "mode": {"type": "string", "enum": ["ride", "press", "own"]},
                },
            },
            self._update_rouh,
            brief="Bring Rouh's own code to the newest release",
        )
        self._own(
            "gene_offer",
            "Note an offer of a kept gene from Mutations, made at its moment, and what the "
            "person did with it. Only for a gene named under 'Genes on offer' in your "
            "instructions, and only once you have offered it in one line at the end of your "
            "answer: what is 'offered'. Then 'taken' when they said yes (and do what the gene "
            "does), 'declined' when they said no, or 'never' when they asked never to be offered "
            "it again. It refuses an offer past the day's limit or of a gene not on offer, and "
            "then you do not offer it.",
            {
                "type": "object",
                "properties": {
                    "gene": {"type": "integer", "description": "The gene's number, as listed."},
                    "what": {"type": "string", "enum": ["offered", "taken", "declined", "never"]},
                },
                "required": ["gene", "what"],
            },
            self._gene_offer,
            brief="Note an offer of a kept gene, and what the person did with it",
        )
        # Genes on the fly (task 98, step 98-17): a gene's contract drafted from the conversation,
        # shaped, grown into Rouh, left for the nightly run or dropped (`rouh/genedraft.py`).
        self._own(
            "gene_draft",
            "Draft one of Rouh's genes - a new ability of Rouh - from this conversation, shape it, and grow "
            "it into Rouh. Use it when the person asks for a gene ('that should be a gene', 'make that a "
            "gene', 'draft a gene for ...'), and otherwise only if your instructions say they let you offer "
            "one and they said yes. A gene's contract says truthfully what it does, where it appears, what "
            "it touches (what it may do, outside accounts, tables, scheduled work) and how to take it out; "
            "it is information, never a permission.\n"
            "- draft: name (two to five words), what (one sentence: what it does for them), where, and "
            "permissions, accounts, tables, jobs and remove where you can say them; idea: why they want "
            "it, in their words. Show the contract on screen after, as a short card, and say they can "
            "change it, grow it, leave it for the nightly run or drop it.\n"
            "- revise: gene and only the fields they changed; why: what they asked for. Every version is kept.\n"
            "- grow: gene. Only on their words 'grow it', 'build it' or the like: a run builds it into Rouh "
            "behind its own switch, off until they turn it on in the gene log.\n"
            "- night: gene. Leave it for the nightly run, which adds it to its ideas list.\n"
            "- drop: gene. Throw the draft away.\n"
            "- list: the drafts there are.",
            {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["draft", "revise", "grow", "night", "drop", "list"]},
                    "gene": {"type": "integer", "description": "The draft's number, from what draft said."},
                    "name": {"type": "string"},
                    "what": {"type": "string"},
                    "where": {"type": "string"},
                    "permissions": {"type": "array", "items": {"type": "string"}},
                    "accounts": {"type": "array", "items": {"type": "string"}},
                    "tables": {"type": "array", "items": {"type": "string"}},
                    "jobs": {"type": "array", "items": {"type": "string"}},
                    "remove": {"type": "string"},
                    "idea": {"type": "string"},
                    "why": {"type": "string"},
                },
                "required": ["action"],
            },
            self._gene_draft,
            brief="Draft a new gene from this chat and grow it into Rouh",
        )
        # Reject from the chat (Petar, 10 December 2026: "we need a tool that I can do that on a regular
        # base you just mark it as rejected and put my reason. so you don't have to do manual code every
        # time"): exactly what Mutations' Reject button does (`evolution.reject`), no run of hand-written code.
        self._own(
            "reject_gene",
            "Reject one of Rouh's genes (a feature or mutation in Evolution, Mutations) because the person "
            "does not want it, with their reason. Use it whenever they say they do not like or do not want "
            "a feature Rouh gained and say why, instead of improve_myself: it does exactly what Mutations' "
            "Reject button does - switches the gene off now, keeps their reason word for word as its "
            "Rejected verdict so every later night is told it, and queues its code to be taken out: every "
            "gene rejected within a few minutes goes out in one run together. "
            "Name the gene by its number when you know it, or else in 'describe' by what they said or "
            "showed (its name, what it does, what a screenshot of it shows). To reject several at once, "
            "give 'genes', a list of {gene or describe, reason}, in one call. If the answer lists more than "
            "one candidate, name them to the person in a line each and ask which; call again with its "
            "number. 'reason' is their own words, as they said them; if they gave none, ask why first.",
            {
                "type": "object",
                "properties": {
                    "gene": {"type": "integer", "description": "The gene's number in Mutations, when known."},
                    "describe": {"type": "string",
                                 "description": "Which gene, in words: its name, or what it does or looks like."},
                    "reason": {"type": "string",
                               "description": "Why the person rejects it, in their own words, word for word."},
                    "genes": {
                        "type": "array",
                        "description": "Several genes rejected at once, each with its own reason; instead of "
                                       "gene, describe and reason.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "gene": {"type": "integer"},
                                "describe": {"type": "string"},
                                "reason": {"type": "string"},
                            },
                            "required": ["reason"],
                        },
                    },
                },
            },
            self._reject_gene,
            brief="Reject a gene the person does not want, with their reason",
        )

    async def _gene_offer(self, args, emit):
        """An offer of a kept gene, noted inside the limits Mutations keeps in code
        (`evolution.offer`): three a day, two tries a gene, and never again when he says so."""
        from .. import evolution
        from ..tenancy import speaker

        who = speaker()
        if who is None:
            return "There is no person in this turn whose genes could be offered."
        return await asyncio.to_thread(evolution.offer, who, args.get("gene"), str(args.get("what") or ""))

    async def _reject_gene(self, args, emit):
        """A gene rejected from the chat, with the person's reason: found by its number or by what they
        said of it (`evolution.find_to_reject`), then `evolution.reject`, as the Reject button does.
        Several at once with `genes`, each with its own reason; their code goes out in one run
        (`evolution.start_removals`)."""
        from ..tenancy import speaker

        who = speaker()
        if who is None:
            return "There is no person in this turn whose genes could be rejected."
        many = args.get("genes")
        if isinstance(many, list) and many:
            said = []
            for i, one in enumerate(many[:20], 1):
                got = await self._reject_one(who, one if isinstance(one, dict) else {})
                said.append(f"{i}. {got}")
            return ("\n".join(said) + "\nTell them in a line per gene; every one rejected now goes out in one "
                    "run together.")
        got = await self._reject_one(who, args)
        return got if got.startswith(("Not rejected", "Ask them", "Say which", "No gene", "More than one")) \
            else f"{got} Tell them this in one short line."

    async def _reject_one(self, who, args) -> str:
        from .. import evolution

        reason = " ".join(str(args.get("reason") or "").split())
        if len(reason.split()) < 2:
            return "Ask them in a few words why they reject it, then call reject_gene again with their words."
        gene = args.get("gene")
        if gene in (None, "", 0):
            words = str(args.get("describe") or "").strip()
            if not words:
                return "Say which gene: its number in Mutations, or in 'describe' what they called it or what it does."
            found = await asyncio.to_thread(evolution.find_to_reject, who, words)
            if found["sure"] is None:
                if not found["candidates"]:
                    return ("No gene in Mutations matches that. If they mean a part of Rouh that has no gene card "
                            "in Mutations, start improve_myself to take it out, and tell it to end its commit with "
                            "`Gene-removed: <key>` and `Gene-rejected: <their reason, word for word>`. Otherwise "
                            "ask them which feature they mean.")
                lines = "\n".join(evolution.candidate_line(g) for g in found["candidates"])
                return ("More than one gene could be the one they mean; nothing was rejected yet:\n" + lines
                        + "\nIf what they said plainly points at one, call reject_gene again with its number; "
                          "otherwise name these to them in a line each and ask which.")
            gene = found["sure"].id
        try:
            got = await evolution.reject(who, gene, reason, channel="chat")
        except evolution.Refused as exc:
            return f"Not rejected: {exc}"
        return got.get("said") or "Rejected."

    async def _gene_draft(self, args, emit):
        """A gene drafted on the fly, shaped, grown, left for the night or dropped (`genedraft`)."""
        from .. import genedraft, genelog
        from ..tenancy import speaker

        who = speaker()
        if who is None:
            return "There is no person in this turn to draft a gene for."
        what = str(args.get("action") or "")
        fields = {k: v for k, v in args.items() if k not in ("action", "gene")}
        try:
            if what == "draft":
                got = await asyncio.to_thread(genedraft.draft, who, fields,
                                              chat=self.memory.answering_chat() or "")
            elif what == "revise":
                got = await asyncio.to_thread(genedraft.revise, who, args.get("gene"), fields)
            elif what == "grow":
                got = await genedraft.grow(who, args.get("gene"))
            elif what == "night":
                got = await asyncio.to_thread(genedraft.leave_for_night, who, args.get("gene"))
            elif what == "drop":
                got = await asyncio.to_thread(genedraft.drop, who, args.get("gene"))
            elif what == "list":
                return await asyncio.to_thread(genedraft.list_text, who)
            else:
                return "action is draft, revise, grow, night, drop or list."
        except (genedraft.Refused, genelog.Refused) as exc:
            return f"Not done: {exc}"
        return got.get("said") or "Done."

    async def _model_defaults(self, args, emit):
        """The organisation's tiers, each use's choice, the locks, Auto and Sync per
        box, read or changed on the person's word.

        The same change the Models page in Settings makes (`modeldefaults.put`),
        by the same rule: only an administrator of the organisation. Every tab
        is told before the turn ends, so an open Models page has moved before
        Rouh says it has.
        """
        # Imported here, not at the top: runtime.py imports this module.
        from ..runtime import announce_model_defaults
        from ..tenancy import Tenancy, speaker

        who = speaker() or await asyncio.to_thread(Tenancy().only_person)
        org = modeldefaults.org_now(who)
        which = str(args.get("which") or "").strip().lower()
        model = str(args.get("model") or "").strip() or None
        tier = str(args.get("tier") or "").strip().lower() or None
        main = str(args.get("main") or "").strip().lower() or None
        models = [str(m) for m in args["models"]] if isinstance(args.get("models"), list) else None
        per_day = args.get("per_day") if isinstance(args.get("per_day"), int) else None
        lock = args.get("lock") if isinstance(args.get("lock"), bool) else None
        on = args.get("on") if isinstance(args.get("on"), bool) else None
        box = str(args.get("box") or "").strip().lower() or None
        mode = str(args.get("mode") or "").strip().lower() or None
        bar = args.get("bar")
        if mode and not which:
            which = "mode"
        if model is None and tier is None and main is None and lock is None and on is None \
                and mode is None and models is None and per_day is None \
                and which not in ("reset", "sync", "undo_sync", "bar"):
            return "They are: " + await asyncio.to_thread(modeldefaults.said, org)
        if not modeldefaults.may_change(who):
            return ("Nothing was changed: only an administrator of the organisation can "
                    "change them, and the person asking is not one. They are: "
                    + await asyncio.to_thread(modeldefaults.said, org))
        try:
            await asyncio.to_thread(
                modeldefaults.put, org, which, model=model, tier=tier, main=main, lock=lock,
                on=on, box=box, mode=mode, bar=bar, models=models, per_day=per_day,
                by=getattr(who, "name", "") or getattr(who, "email", "") or "Rouh")
        except modeldefaults.Refused as exc:
            return f"Nothing was changed: {exc}"
        with contextlib.suppress(Exception):
            await announce_model_defaults()
        return ("Changed, in Settings too. They are now: "
                + await asyncio.to_thread(modeldefaults.said, org))

    async def _update_rouh(self, args, emit):
        """Rouh's updates, from a chat (`rouh/code_update.py`): the same path as the button on
        Anatomy, Meta, Changes, and an administrator's word only for a change."""
        from .. import code_update
        from ..tenancy import Tenancy, speaker

        who = speaker() or await asyncio.to_thread(Tenancy().only_person)
        action = str(args.get("action") or "check").strip().lower()
        try:
            if action == "mode":
                await asyncio.to_thread(code_update.set_mode, who, str(args.get("mode") or ""))
            elif action == "update":
                started = await code_update.update(who, by="asked in a chat")
                return started["said"]
            got = await asyncio.to_thread(code_update.public, who, look=action == "check")
        except code_update.Refused as exc:
            if action == "update":
                return f"Rouh did not start an update: {exc}"
            return f"Nothing was changed: {exc}"
        return code_update.said(got)
