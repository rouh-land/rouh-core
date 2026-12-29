"""A case's turns: how one is started, with what tools and limits, and what is done when none reports.

`Turns` is one part of `mail_cases.CaseDesk`, which owns the store, the locks and the turns going
now. It gives a turn its brief, its tools, the hard limits and the calendars it may act on and
what code authorised for each ask (`_start_turn`), names the files the email brought
(`_files_known`, `attachment`), and starts a turn again when it never reported (`_after_turn`).
What a turn reports is `case_desk_answers.py`'s. Nothing here sends anything.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from . import delegation, mail_attachments, task_access, turn_reach
from . import mail_ledger as ledger
from . import telegram_guests as tgg
from .case_desk_briefs import brief_assess, brief_carry_out, by_email, channel_said
from .case_desk_words import (COMMUNICATION_ONLY_SAID, TURN_LOST_MINUTES, by_message, channel_of,
                              communication_only, request_named, where_kept)
from .case_state import ASSESSING, STAGE_WORDS, WORKING
from .chat_apps import APPS

#: The case desk's own log, whichever of its files a line is written from.
log = logging.getLogger("rouh.mail_cases")

#: How many times one step's turn is tried before its asks are failed.
MAX_ATTEMPTS = 3


class Turns:
    """The turns of a case: what each is given, and the next try of one that was lost."""

    # --- the turns ------------------------------------------------------------------------

    _STAGE_OF = {"assess": ASSESSING, "carry_out": WORKING}

    def _turn_tools(self, who, case, contact, tree, mode: str, asks: list[ledger.Ask],
                    authorized: list | None = None) -> tuple[tuple[str, ...], frozenset]:
        """The case tools a turn has, and the hard limits it may act on (D3).

        The reading has the reading tools of what the contact holds. The start has the tools of
        the capabilities its asks are authorised for now (`capability_grants.turn_authorized`,
        CAPABILITIES.md) - by their task level, a grant on their page, a grant of their own, or
        the owner's once - and may act on a hard limit only for an ask he approved with it, or
        one a grant they hold lifts. Every call is checked again on its arguments.
        """
        from . import capabilities, capability_grants, mail_turn

        if contact is None:
            return (), frozenset()
        held = capability_grants.held_keys(contact, tree)
        if mode == "carry_out":
            todo = ledger.to_do(asks)
            if authorized is None:
                authorized = capability_grants.turn_authorized(
                    who, case, contact, tree, asks, tasks=self._task_levels(who, contact, asks))
            found = capabilities.catalogue()
            tools = tuple(dict.fromkeys(t for one in authorized
                                        for t in (found.caps[one["capability"]].tools()
                                                  if one["capability"] in found.caps else ())))
            limits = frozenset(a.hard_limit for a in todo
                               if a.hard_limit and a.status == ledger.APPROVED)
            # And what a capability authorised for an ask lifts (Your calendar: committing the
            # owner's time), and nothing else.
            limits |= frozenset(r for one in authorized if one["capability"] in found.caps
                                for r in found.caps[one["capability"]].reserved
                                if r in capabilities.LIFTABLE)
        else:
            tools = tuple(t for t in tree.tools_for(sorted(k for k in held if ":" not in k))
                          if t in mail_turn.ASSESS_READS)
            limits = frozenset()
        return tools, limits

    @staticmethod
    def turn_tasks(mode: str, asks: list[ledger.Ask]) -> tuple[str, ...]:
        """The tasks the start may add to or change: those of the asks it starts, each one the
        contact may edit or one the owner allowed once (D28, `MailTurn.task_edits`)."""
        if mode != "carry_out":
            return ()
        return tuple(dict.fromkeys(a.task for a in ledger.to_do(asks) if a.task))

    @staticmethod
    def _turn_calendars(who, contact, mode: str, asks: list[ledger.Ask], limits,
                        authorized: list | None = None) -> frozenset | None:
        """The calendars a turn may change, when committing the owner's time comes only from a calendar
        grant the contact holds: the ones ticked under it on their page (`grants.calendar_reach`),
        and the ones a grant of their own names (CAPABILITIES.md). An ask the owner approved
        himself with that limit is his own say, so it is not narrowed."""
        from . import grants

        if contact is None or mode != "carry_out" or grants.CALENDAR_LIMIT not in limits:
            return None
        if any(a.hard_limit == grants.CALENDAR_LIMIT and a.status == ledger.APPROVED
               for a in ledger.to_do(asks)):
            return None
        mine = [one for one in authorized or [] if one.get("capability") == "calendar.write"]
        rows = [one for one in mine if str(one.get("ref") or "").startswith("row:")]
        held = [one for one in mine if not str(one.get("ref") or "").startswith("row:")]
        reach = grants.calendar_reach(who.user_id, who.org_id, contact.id) if held or not mine \
            else frozenset()
        if rows:
            named = frozenset(str(c) for one in rows for c in one.get("scope") or [])
            return named if not held else (None if reach is None else reach | named)
        return reach

    async def _start_turn(self, who, case, mode: str, *, retry: bool = False) -> bool:
        from . import grants, mail_turn

        stage = self._STAGE_OF[mode]
        attempts = (case.attempts + 1) if retry else 1
        report = dict(case.assessment or {})
        report.pop(mode, None)
        await self._db(self.store.put, who.user_id, who.org_id, case.id, stage=stage,
                       attempts=attempts, turn_started_at=time.time(), assessment=report)
        if case.stage != stage or retry:
            await self._db(self.store.event, who.user_id, who.org_id, case.id, stage,
                           STAGE_WORDS[stage] + (f" (try {attempts})" if retry else ""))
        await self._seen(who, case.id)
        converse = self.alerts.converse
        chat = case.chat_id
        if not chat and converse is not None and getattr(self.alerts, "open_chat", None):
            # A stranger's case opens no conversation as it arrives (G3); one the owner sends to
            # be read after all gets its conversation now.
            from .mail_alerts import chat_title

            with contextlib.suppress(Exception):
                chat = await self.alerts.open_chat("", chat_title(case.email or {})) or ""
            if chat:
                await self._db(self.store.put, who.user_id, who.org_id, case.id, chat_id=chat)
        if converse is None or not chat:
            await self._failed(who, case.id, "Rouh's conversation could not be opened here, so "
                                             "nobody could read the message.")
            return True
        contact = await self._db(self.contact_of, who, case)
        if contact is None:
            await self._failed(who, case.id, "The trusted contact behind it was removed.")
            return True
        owner = await self._db(self._owner, who)
        case = await self._files_known(who, case)
        tree = await self._db(grants.tree, who.org_id)
        asks = await self._db(self._asks, who, case.id)
        card = None
        if mode == "assess":
            relationship = await self._db(self._relationship, who, contact)
            candidates = await self._db(self._same_candidates, who, case)
            same_as = [f"{c.key}: {request_named(c)} ({channel_of(c)}, "
                       f"{STAGE_WORDS.get(c.stage, c.stage).lower()})" for c in candidates]
            text = brief_assess(case, contact, mailbox=await self._db(self._mailbox, who, case),
                                owner=owner, relationship=relationship, retry=retry,
                                instruction=case.instruction, tree=tree,
                                ledger_now=[a for a in asks if a.source != "whole"],
                                same_as=same_as,
                                authority=await self._db(delegation.case_paragraph, who,
                                                         contact, owner),
                                zone=getattr(contact, "zone", "") or "",
                                tasks=await self._db(task_access.for_judge, who, contact))
            if not retry and not case.instruction and case.attempt_no == 1:
                from .mail_alerts import checker, email_card, sender_face

                card = email_card({**case.email, "labels": []}, confirmed=(
                    f"Telegram vouches for the account: {case.identity_said}."
                    if tgg.on_telegram(case) else
                    f"{case.identity_said}." if channel_of(case) in ("slack", *APPS) else
                    f"{checker(case.message_id)} confirmed it came from {case.sender}: {case.identity_said}."
                    if case.identity_ok else
                    f"{checker(case.message_id)} could not confirm it came from {case.sender}: "
                    f"{case.identity_said}."))
                face = await self._db(sender_face, who, case.email.get("from") or "")
                if face:
                    card["blocks"][0]["from_photo"] = face
        else:
            todo = ledger.to_do(asks)
            text = brief_carry_out(case, todo, owner=owner, retry=retry, tree=tree,
                                   others=[a for a in asks if a not in todo],
                                   tasks=await self._db(task_access.for_judge, who, contact),
                                   held=[tree.path_said(k) for k in sorted(tree.held(contact))])
        slack_team = None
        if channel_of(case) == "slack" and contact.trusted and not contact.implicit:
            # Somebody the owner set up, on Slack: what the answer may hold, and what may bear on it
            # of what they may see, looked up on their words (`rouh/slack_team.py`).
            from . import slack_team

            text += "\n" + "\n".join(await self._db(slack_team.brief_lines, who, case, owner))
            if mode == "assess":
                recalled = await self._db(slack_team.recall_block, who, case)
                if recalled:
                    text += "\n\n" + recalled
        if by_message(case):
            head, _, rest = text.partition("\n")
            text = head + "\n\n" + channel_said(
                case, owner, by_email(case, contact) if mode != "assess" else "") + "\n" + rest
        from . import capability_grants

        authorized = await self._db(
            capability_grants.turn_authorized, who, case, contact, tree, asks,
            tasks=await self._db(self._task_levels, who, contact, asks)) \
            if mode == "carry_out" else []
        tools, limits = await self._db(self._turn_tools, who, case, contact, tree, mode, asks,
                                       authorized)
        if slack_team is not None:
            tools += (mail_turn.TEAM_FIND,)
        delegate = tuple(await self._db(delegation.case_tools, who, contact)) \
            if contact.trusted else ()
        extra = tools + delegate
        # Communication and nothing more: general communication with no private data (G3).
        talk_only = channel_of(case) != "slack" and await self._db(
            communication_only, who, contact, tree, delegate)
        if talk_only:
            text += "\n\n" + COMMUNICATION_ONLY_SAID
        elif contact.trusted and channel_of(case) != "slack":
            # What it can reach for them, so it offers nothing this chat cannot do.
            text += "\n\n" + turn_reach.said(owner)
        # Which pages' comments it can read for them, and so may invite them to comment on.
        from . import shared_comments

        noted = await self._db(shared_comments.brief_said, who, contact)
        if noted:
            text += "\n\n" + noted
        if mode == "carry_out" and delegate:
            # Deciding for the owner on a task: delegate_act checks the sender, their words and
            # the scope itself, every time (DELEGATION.md).
            authorized.append({"capability": "tasks.decide", "version": 1, "ask": "",
                               "quote": "", "scope": None, "values": {}, "limits": {},
                               "ref": f"level:decide:{contact.id}", "grant_id": 0,
                               "once": False, "reason": "their decide, checked by the tool"})
        owner_limits = frozenset(a.hard_limit for a in ledger.to_do(asks)
                                 if a.hard_limit and a.status == ledger.APPROVED
                                 and a.choice == ledger.ONCE)
        edits = self.turn_tasks(mode, asks)
        calendars = await self._db(self._turn_calendars, who, contact, mode, asks, limits,
                                   authorized)
        if mode == "carry_out":
            # What code authorised for each ask, before anything runs: their words, the model
            # that read them, what it was read as, and the authority behind it (CAPABILITIES.md).
            await self._db(
                self.store.trace, who.user_id, who.org_id, case.id, "authorised", mode=mode,
                attempt=attempts, reading=await self._db(capability_grants.reading_model, case),
                asks=[{"ask": a.ident, "quote": a.quote, "capability": a.capability,
                       "scope": a.scope or ([a.task] if a.task else []), "values": a.values,
                       "status": a.status, "choice": a.choice, "why": a.why}
                      for a in ledger.to_do(asks)],
                authorized=[{k: v for k, v in one.items() if k != "quote"}
                            for one in authorized])
        await self._db(
            self.store.trace, who.user_id, who.org_id, case.id, "turn", mode=mode,
            attempt=attempts, brief=text, retry=retry, chat_id=chat, started_at=time.time(),
            step_note=case.step_note or "", instruction=case.instruction or "",
            contact={**contact.snapshot(), "name": contact.name,
                     "held": sorted(tree.held(contact))},
            level_tools=list(extra), limits=sorted(limits),
            limit_minutes=float(getattr(self.alerts, "turn_minutes", 8) or 8))
        turn = mail_turn.MailTurn(
            user_id=who.user_id, org_id=who.org_id, message_id=case.message_id,
            thread_id=case.thread_id, sender=case.sender, on_it=(case.sender,),
            sender_contact=contact.contact_id, relationship_known=True, chat_id=chat,
            link=self.page_link(case.key), mode=mode, case_id=case.id,
            trusted_id=contact.id, extra_tools=extra, granted=True, limits=limits,
            task_edits=edits, calendars=calendars, sees=getattr(contact, "sees", None),
            withheld=mail_turn.SLACK_WITHHELD if channel_of(case) == "slack" else
            mail_turn.COMMUNICATION_WITHHELD if talk_only else frozenset(),
            thread_only=talk_only,
            authorized=authorized, case_key=case.key, owner_limits=owner_limits,
            on_outcome=self._outcome_taker(who, case.id, mode, attempts, case.attempt_no))
        self._live[case.id] = time.time()
        limit = float(getattr(self.alerts, "turn_minutes", 8) or 8) * 60
        try:
            finished, _said, trouble = await converse(who, chat, card, text, turn, limit)
        except BaseException:
            self._live.pop(case.id, None)
            raise
        if finished or "still working" not in (trouble or ""):
            self._live.pop(case.id, None)
        if trouble:
            await self._db(self.store.event, who.user_id, who.org_id, case.id, stage,
                           f"The turn: {trouble}.")
            await self._db(self.store.trace, who.user_id, who.org_id, case.id, "trouble",
                           mode=mode, attempt=attempts, trouble=trouble,
                           finished=bool(finished))
        return True

    async def _files_known(self, who, case):
        """The case read afresh, with its email's files named on it (looked up once)."""
        case = await self._db(self.store.get, who.user_id, who.org_id, case.id)
        if "attachments" in (case.email or {}) or by_message(case):
            return case
        try:
            message = await self.alerts.box(who, case.message_id).message(case.message_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - the turn still reads the email it has
            log.warning("could not look up the files of case %s: %s", case.id, exc)
            return case
        files = mail_attachments.kept(message.get("attachments"))
        await self._db(self.store.put, who.user_id, who.org_id, case.id,
                       email={**(case.email or {}), "attachments": files})
        return await self._db(self.store.get, who.user_id, who.org_id, case.id)

    async def attachment(self, who, key: str, part: str) -> tuple[dict | None, str]:
        """One file the email of this person's case brought, from Gmail, as it is now."""
        case = await self._db(self.store.by_key, who.user_id, who.org_id, key)
        if case is None:
            return None, "There is no such case."
        named = {one["part"]: one for one in
                 mail_attachments.kept((case.email or {}).get("attachments"))}
        if by_message(case) or not part or part not in named:
            return None, "That email has no such file."
        try:
            got = await self.alerts.box(who, case.message_id).attachment(case.message_id, part)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - said on the page, never as a file
            return None, f"{where_kept(case)} would not give the file: {exc}"
        return {**got, "name": named[part]["name"] or got.get("name") or "attachment"}, ""

    async def _after_turn(self, who, case, mode: str) -> bool:
        report = (case.assessment or {}).get(mode)
        if report is None and not case.turn_started_at:
            return await self._start_turn(who, case, mode)
        if report is None:
            started = self._live.get(case.id)
            if started is not None and time.time() - started < TURN_LOST_MINUTES * 60:
                return False              # still going here; its report moves it on
            if case.attempts >= MAX_ATTEMPTS:
                what = {"assess": "read it", "carry_out": "start the work"}[mode]
                # A start that never reported fails its work, and only that: the answer and what
                # the gate did itself still go to them, and the work is tried again by itself
                # while what they hold covers it (D34).
                await self._failed(who, case.id, f"Rouh tried {case.attempts} times to {what} "
                                                 "and never reported what became of it.",
                                   only_work=mode == "carry_out")
                return True
            return await self._start_turn(who, case, mode, retry=True)
        if mode == "assess":
            return await self._assessed(who, case, report)
        return await self._started(who, case, report)
