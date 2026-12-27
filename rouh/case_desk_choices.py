"""The owner's choices for a case: what they decide for each ask, Redo, and Test grants.

`Choices` is one part of `mail_cases.CaseDesk`, which owns the store, the locks and the turns it
uses. An ask is given a grant, allowed once, declined or left for the owner (`decide_asks`), a
proposed grant is shown as they narrowed it (`preview_grant`), a resting case is run again
(`redo`), and its asks are judged as a run would take them, with nothing done (`test_grants`,
`grants_now`). The case page and Decisions call these; the case's course is `mail_cases`' own.
Nothing here sends anything.
"""
from __future__ import annotations

import time

from . import case_state
from . import mail_ledger as ledger
from . import trusted as trust
from .case_desk_briefs import inbox_needed
from .case_desk_words import MAX_TEXT, REDO_SAID, TURN_LOST_MINUTES, reading_key, settled_reading
from .case_state import AWAITING, IN_FLIGHT, JUNKED, MERGED, NEW, NOTIFYING, RESTING

class Choices:
    """What the owner chooses for a case's asks, and the runs that follow from it."""

    # --- The owner's choices -----------------------------------------------------------------

    async def decide_asks(self, who, key: str, *, choices: dict[str, dict], run: bool = False,
                          by: str = "", approval_id: int = 0, reason: str = "") -> str:
        """The owner's choice for asks of a case, applied to its ledger: a grant given or set up,
        allowed once, declined, or his to see to. Then the ledger is judged again and the case's
        decision made again (D8). With `run` - his answer on Decisions - the case then runs, as
        his Redo does: what he approved starts, and one message tells the contact the whole
        batch, with `reason`, his own words, beside what he declined (D18). Without it - the
        case page - the choices only save.

        `choices` is {ask id: {"choice": grant|once|decline|mine, and for a grant set up from
        the page "how", "target", "name", "title", "description", "prompt"}}. ValueError says
        what could not be done; what could, is.
        """
        from . import grants

        case = await self._db(self.store.by_key, who.user_id, who.org_id, key)
        if case is None:
            raise LookupError("There is no such case.")
        by = by or str(who.user_id)
        said, trouble = [], []
        async with self._lock(case.id):
            case = await self._db(self.store.get, who.user_id, who.org_id, case.id)
            if case.stage in IN_FLIGHT and run:
                if any(str((raw or {}).get("choice") or "") in (ledger.GRANT, ledger.ONCE)
                       for raw in (choices or {}).values()):
                    raise ValueError("Rouh is working on this case right now; decide once it "
                                     "rests.")
                # Only declines while it runs: saved, and the run under way tells them.
                run = False
            if approval_id:
                pending = await self._db(self.store.decision, who.user_id, who.org_id, case.id)
                if pending is None or pending.id != approval_id:
                    raise ValueError("That decision is no longer open: what waits changed, and "
                                     "the page shows it as it is now.")
            contact = await self._db(self.contact_of, who, case)
            # As judged now, so an ask carries the grant it needs as the page showed it, and the
            # grant Rouh's code proposes for it (CAPABILITIES.md).
            asks = {a.ident: a for a in await self._db(self._rejudged, who, case, contact)}
            setups = await self._db(self._setups, who, case.id)
            changed = []
            for ident, raw in (choices or {}).items():
                a = asks.get(str(ident))
                pick = str((raw or {}).get("choice") or "")
                if a is None or pick not in ledger.CHOICES:
                    continue
                if a.status not in (ledger.WAITING, ledger.FAILED, ledger.APPROVED,
                                    ledger.DECLINED, ledger.ALLOWED):
                    trouble.append(f"\"{a.named[:120]}\" is done already.")
                    continue
                try:
                    done = await self._db(self._ask_choice, who, case, contact, a, pick,
                                          {**dict(raw or {}), **(setups.get(a.ident) or {})}, by)
                except ValueError as exc:
                    trouble.append(f"\"{a.named[:120]}\": {exc}")
                    continue
                a.choice, a.choice_grant = pick, done.get("grant") or a.choice_grant
                changed.append(a)
                said.append(done["said"])
            if not changed:
                raise ValueError(" ".join(trouble) or "Pick what to do with at least one ask.")
            tree = await self._db(grants.tree, who.org_id)
            # Who they are may have changed with a grant given: judged again as a whole.
            contact = await self._db(self.contact_of, who, case)
            every = await self._db(self._asks, who, case.id)
            for a in every:
                one = next((c for c in changed if c.ident == a.ident), None)
                if one is not None:
                    a.choice, a.choice_grant = one.choice, one.choice_grant
            judged = await self._db(self._judged, who, case, contact, every, tree)
            await self._db(ledger.write, who.user_id, who.org_id, case.id, judged)
            pending = await self._db(self.store.decision, who.user_id, who.org_id, case.id)
            if pending is not None:
                await self._db(self.store.settle, who.user_id, who.org_id, pending.id,
                               "approved", by=by, instruction=" ".join(said)[:MAX_TEXT])
            await self._db(self.store.event, who.user_id, who.org_id, case.id, case.stage,
                           "You decided: " + " ".join(said)[:MAX_TEXT])
            await self._db(self.store.trace, who.user_id, who.org_id, case.id, "decided",
                           attempt=case.attempts, choices={a.ident: a.choice for a in changed},
                           by=by, run=run, asks=[a.as_dict() for a in judged])
            if case.stage in RESTING:
                line = ledger.why_line(judged, tree=tree,
                                       contact_name=contact.name if contact is not None else "")
                stage = ledger.rest_stage(judged) if case.stage not in (*JUNKED, MERGED) \
                    else case.stage
                await self._db(self.store.put, who.user_id, who.org_id, case.id, stage=stage,
                               outcome=line[:MAX_TEXT])
            await self.sync_decision(who, case.id, run_itself=not run)
        out = " ".join(said)
        if run:
            case = await self._db(self.store.get, who.user_id, who.org_id, case.id)
            try:
                out += " " + await self.redo(who, key, attempt=case.attempt_no, by_decision=True,
                                             reason=reason)
            except ValueError as exc:
                out += f" It was not run: {exc}"
        return (out + (" Not done: " + " ".join(trouble) if trouble else "")).strip()

    def _setups(self, who, case_id: int) -> dict:
        """The grants set up for asks on the case page, by ask id."""
        from .models import MailApproval

        out: dict = {}
        # bounded: the decisions of one case
        for row in MailApproval.objects.filter(user_id=who.user_id, org_id=who.org_id,
                                               case_id=case_id).order_by("id"):
            out.update((row.answers or {}).get("_grants") or {})
        # "made" is how it was set up (independent, sub_grant_of or merge_into), for the page.
        return {k: {"how": "give", "grant": v.get("key"), "made": v.get("how") or ""}
                for k, v in out.items() if isinstance(v, dict) and v.get("key")}

    def _ask_choice(self, who, case, contact, a: ledger.Ask, pick: str, raw: dict,
                    by: str) -> dict:
        """One choice carried out: {"said", "grant"}. ValueError says why not.

        Give for an ask Rouh's code proposed a grant for gives exactly the grant the owner was
        shown - its fields, as he may have narrowed them, and the digest of what he saw - and
        nothing else (CAPABILITIES.md, `capability_grants.approve`). Allow once is a grant of
        the ask's own capability, resources and values, lasting once, bound to this message and
        this ask. Decline keeps the proposal declined, with his reason. A grant is never made
        from words."""
        from . import capabilities, capability_grants, grants

        quote = f"\"{a.named[:120]}\""
        found = capabilities.catalogue()
        cap = found.get(a.capability) if a.capability else None
        if cap is None and a.grant and a.grant != ledger.NONE:
            named = found.by_legacy(a.grant)
            cap = named[0] if len(named) == 1 else None
        listed = contact is not None and not contact.implicit and contact.trusted
        reading = {"quote": a.quote, "capability": a.capability, "scope": a.scope,
                   "values": a.values, "task": a.task, "label": a.label}
        proposed_by = "Rouh's code, from the reading by " + (
            capability_grants.reading_model(case).get("served_model") or "the case_read model")
        if pick == ledger.ONCE:
            if listed and cap is not None and cap.authority == "grant" and cap.grantable:
                p = capabilities.propose(cap, contact.id, a.scope, a.values,
                                         lifetime=capabilities.ONCE)
                if not capabilities.validate(p, cap):
                    capability_grants.once(who, contact, p, by=by, case_key=case.key,
                                           ask_ident=a.ident, raw=reading,
                                           proposed_by=proposed_by)
            return {"said": f"{quote}: allowed once" + (", hard limit and all" if a.hard_limit
                                                         else "") + "; nothing is granted."}
        if pick == ledger.DECLINE:
            if a.proposal and listed:
                capability_grants.decline(who, contact, a.proposal, by=by,
                                          reason=str(raw.get("reason") or ""),
                                          case_key=case.key, ask_ident=a.ident, raw=reading,
                                          proposed_by=proposed_by)
            return {"said": f"{quote}: declined."}
        if pick == ledger.MINE:
            return {"said": f"{quote}: yours to see to; Rouh does not."}
        if a.task_needs == ledger.DECIDE:
            raise ValueError("Decide is given on their page in Trusted contacts, never from a "
                             "message: allow it once, or not.")
        if a.task and not a.hard_limit and (not a.grant or a.grant == ledger.NONE):
            # Not a grant: letting them edit that task, which is the task's permission, the same
            # share Rouh's pages and their email and Telegram read (D28).
            from . import task_access

            found_access = task_access.access_for(who, contact)
            ident = found_access.find(a.task) if found_access is not None else ""
            if not ident:
                raise ValueError(f"task {a.task} is not there.")
            want = task_access.READ if a.task_needs == "read" else task_access.EDIT
            if task_access.at_least(found_access.level(ident), want):
                # They have it already (deciding includes editing): never lowered by this.
                return {"said": f"{quote}: they may already "
                                f"{task_access.WORDS[found_access.level(ident)]} task {a.task}."}
            return {"said": f"{quote}: " + task_access.set_level(who, contact, ident, want)}
        # A grant, for good.
        if not listed:
            raise ValueError("only somebody on your Trusted contacts can be given a grant; allow "
                             "it once instead.")
        if a.proposal and not raw.get("how"):
            # The grant Rouh's code proposed, exactly as the owner was shown it.
            fields = raw.get("proposal") if isinstance(raw.get("proposal"), dict) else a.proposal
            if str(fields.get("capability") or "") != a.proposal.get("capability"):
                raise ValueError("that is a grant of something else than this ask needs.")
            got = capability_grants.approve(
                who, contact, {**fields, "contact": contact.id},
                shown_digest=str(raw.get("digest") or ""), by=by, case_key=case.key,
                ask_ident=a.ident, raw=reading, proposed_by=proposed_by,
                labels=raw.get("labels") if isinstance(raw.get("labels"), dict) else None)
            return {"said": f"{quote}: {got['said']}", "grant": f"cap:{got['id']}"}
        if a.hard_limit and not grants.liftable(a.hard_limit):
            raise ValueError("no grant lifts this hard limit: allow it once, or decline it.")
        key = str(raw.get("grant") or "") if raw.get("how") == "give" else ""
        if not key and a.grant and a.grant != ledger.NONE:
            key = a.grant
        found_tree = grants.tree(who.org_id)
        if key in ("inbox", "inbox_write"):
            report = (case.assessment or {}).get("assess") or {}
            scope = trust.INBOX_WRITE if key == "inbox_write" else (inbox_needed(report)
                                                                     or trust.INBOX_SEARCH)
            if scope == trust.INBOX_THREAD:
                scope = trust.INBOX_SEARCH
            self.trust.set_inbox(who.user_id, who.org_id, contact.id, scope,
                                 [str(e) for e in report.get("inbox_from") or []])
            return {"said": f"{quote}: {contact.name} may have your inbox read for them from "
                            f"now on ({trust.inbox_said(scope, report.get('inbox_from') or [])})."
                            , "grant": key}
        if not key:
            raise ValueError("Rouh makes no grant from words: give the grant it proposes, give "
                             "one there is, or allow it once.")
        key = found_tree.resolve(key)
        if not key or not (found.by_legacy(key) or found_tree.lifts(key)):
            raise ValueError("that grant is not one a capability names, so it would allow "
                             "nothing.")
        # A calendar grant on their page is given one calendar at a time, the ones ticked (Petar,
        # 16 October 2026): never every calendar at once.
        by_calendar = grants.reaches_calendars(found_tree, key)
        picked = grants.calendar_ids(raw.get("calendars")) \
            if isinstance(raw.get("calendars"), list) else None
        if by_calendar and not picked and not (found_tree.holds(contact, key) and picked is None):
            raise ValueError(f"tick which of your calendars {contact.name} gets: it is given one "
                             "calendar at a time.")
        # With what it needs as well (`Ask.also`): Give permanently gives each they lack, so a
        # Clockwork ask that does a reminder to them gets Communication too.
        wanted = [key] + [k for k in (found_tree.resolve(o) for o in (a.also if key == a.grant
                                                                       else []))
                          if k and k != key and found_tree.nodes[k].holding != grants.INBOX]
        missing = [k for k in wanted if not found_tree.holds(contact, k)]
        given = [grants.give(who.user_id, who.org_id, contact.id, k, by=by, case_key=case.key)
                 for k in missing]
        if by_calendar and picked:
            given.append(grants.put_calendars(who.user_id, who.org_id, contact.id, key, picked))
        if not any(given):
            return {"said": f"{quote}: {contact.name} holds "
                            + " and ".join(found_tree.name(k) for k in wanted) + " already.",
                    "grant": key}
        return {"said": f"{quote}: " + " ".join(x for x in given if x), "grant": key}

    def preview_grant(self, who, key: str, *, ask_id: str, fields: dict) -> dict:
        """A grant Rouh's code proposed for one waiting ask, as the owner narrowed or corrected
        it on the case page: validated, worded from its fields and given its digest, so Give is
        bound to exactly what he then sees. Nothing is saved."""
        from . import capabilities, capability_grants

        case = self.store.by_key(who.user_id, who.org_id, key)
        if case is None:
            raise LookupError("There is no such case.")
        contact = self.contact_of(who, case)
        a = next((x for x in self._rejudged(who, case, contact) if x.ident == ask_id), None)
        if a is None or not a.proposal:
            raise ValueError("That ask has no grant proposed for it now.")
        fields = {**a.proposal, **{k: v for k, v in (fields or {}).items()
                                   if k in ("scope", "limits", "lifetime", "until")}}
        shown, wrong = capability_grants.prepared(fields, contact)
        cap = capabilities.catalogue().caps[a.proposal["capability"]]
        return {"proposal": shown, "problems": wrong,
                "narrower": not wrong and capabilities.narrower_or_same(shown, a.proposal, cap)}

    # --- Redo, and Approve and run: the owner's press, the only thing that moves a case (D6) ---

    def redo_refusal(self, who, case) -> str:
        """Why this case cannot be run again now, or "": only while it rests."""
        if case.stage in JUNKED:
            return "It was read as junk."
        if case.stage == MERGED:
            return "It is part of another case: run that one."
        if case.stage in IN_FLIGHT:
            # Said from what is live in this process, never from the stage alone (D17).
            started = self._live.get(case.id)
            task = self._tasks.get(case.id)
            if task is not None and not task.done() or \
                    started is not None and time.time() - started < TURN_LOST_MINUTES * 60:
                return "Rouh is working on it right now. Redo is open once it rests."
            if started is not None:
                return "A turn of it was lost; Redo is open once the sweep has failed it."
            return ("Its step was cut short and nothing is doing it now. Rouh carries it on "
                    "within a minute, and Redo is open once it rests.")
        # The jobs its asks were started as are never a reason: Redo only runs the gate again,
        # and what was started stays started (D18).
        return ""

    def redo_state(self, who, case) -> dict:
        """What the page's Redo shows: whether it is open, why not, and what it would do."""
        asks = self._asks(who, case.id)
        why = self.redo_refusal(who, case)
        todo = len([a for a in ledger.to_do(self._judged(who, case, self.contact_of(who, case),
                                                          asks))]) if not why else 0
        reread = not ledger.live(asks) or any(a.source == "whole" and not a.gone for a in asks)
        return {"open": not why, "why_not": why, "reread": reread, "to_do": todo,
                "attempt": case.attempt_no}

    async def redo(self, who, key: str, *, attempt: int, instruction: str = "",
                   by_decision: bool = False, reason: str = "", itself: bool = False) -> str:
        """Run the case again, as the next attempt: the owner's press, from the case page (Redo) or
        from Decisions (Approve and run), and nothing else ever does it (D6).

        With his words, or when it was never split into asks (an old case, or one never read),
        the message is read again first, keeping what is done and what he chose. Otherwise the
        ledger is judged again with the grants as they are, and what is allowed or approved is
        started; what was started or done is never started again (D18). It is one batch of his
        decisions: one message tells the contact what he approved and has started and what he
        declined, with `reason` only when he wrote one, and only if it changed since the last.

        With `itself` it is Rouh's own run of a resting case that has nothing for him to
        choose (D29, `sync_decision`): only while that is still so. An answer the reading left
        unwritten is then read for again.
        """
        case = await self._db(self.store.by_key, who.user_id, who.org_id, key)
        if case is None:
            raise LookupError("There is no such case.")
        text = (instruction or "").strip()[:MAX_TEXT]
        async with self._lock(case.id):
            case = await self._db(self.store.get, who.user_id, who.org_id, case.id)
            if attempt != case.attempt_no:
                if 0 < attempt < case.attempt_no:
                    return (f"That was already run again: attempt {case.attempt_no} is under way. "
                            "Nothing new was started.")
                raise ValueError("The page you pressed Redo on is out of date. It has been drawn "
                                 "again with where the case is now.")
            why = await self._db(self.redo_refusal, who, case)
            if why:
                raise ValueError(why)
            if itself:
                contact = await self._db(self.contact_of, who, case)
                now = await self._db(self._rejudged, who, case, contact)
                if case.stage != AWAITING or not (case_state.runs_itself(now, case.attempt_no)
                                                  or case_state.tries_again(now)):
                    raise ValueError("it has something for you to choose now")
            asks = await self._db(self._asks, who, case.id, every=True)
            reread = bool(text) or not ledger.live(asks) or \
                any(a.source == "whole" and not a.gone for a in asks)
            if itself and not (case.proposed_reply or "").strip() and any(
                    a.answer_only and a.status == ledger.FAILED for a in ledger.live(asks)):
                # The answer was never written, and only a reading writes one: trying again
                # without it could only fail the same way.
                reread = True
            # The settled reading goes with every attempt, with the words it was read with (D34).
            settled = settled_reading(case)
            reading = {"reading": (case.assessment or {}).get("reading") or {
                "key": reading_key(case), "at": time.time(), "asks": settled}} if settled else {}
            fresh = {"stage": NEW if reread else NOTIFYING, "instruction": text,
                     "route": "itself" if itself else "decided",
                     "attempts": 0, "turn_started_at": 0, "job_id": "", "work_report": {},
                     "follow_up": {}, "verified_at": 0, "verified_said": "", "step_note": "",
                     "outcome": "", "notified_at": 0, "notify_claimed_at": 0,
                     **({"assessment": {**{k: v for k, v in (case.assessment or {}).items()
                                           if k == "assess"}, **reading,
                                        "decided": {"reason": " ".join(str(reason or "")
                                                                       .split())[:1500],
                                                    "at": time.time()}}}
                        if not reread else {"assessment": reading})}
            number = await self._db(self.store.supersede, who.user_id, who.org_id, case.id,
                                    expect=attempt, by="rouh" if itself else who.user_id,
                                    instruction=text, fresh=fresh)
            if not number:
                raise ValueError("It could not be run again: the case moved on meanwhile.")
            pending = await self._db(self.store.decision, who.user_id, who.org_id, case.id)
            if pending is not None:
                await self._db(self.store.settle, who.user_id, who.org_id, pending.id,
                               "approved" if by_decision else "superseded", by=who.user_id,
                               instruction="Run again." if by_decision else "")
            await self._db(self.store.event, who.user_id, who.org_id, case.id, NEW,
                           f"{REDO_SAID} attempt {number} began" + (
                               ", from Decisions" if by_decision else
                               " by itself: what it runs needs no choice of yours, as what "
                               "they hold covers it" if itself else "")
                           + (f", with your words: {text[:600]}" if text else "")
                           + (". Rouh reads the message again first." if reread else
                              ". The ledger is judged again with the grants as they are, and "
                              "what is allowed and not started is started now.")
                           + f" Attempt {attempt} is kept as it was.")
            if not reread:
                case = await self._db(self.store.get, who.user_id, who.org_id, case.id)
                contact = await self._db(self.contact_of, who, case)
                live = [a for a in asks if not a.gone]
                judged = await self._db(self._judged, who, case, contact, live)
                for a in judged:
                    if a.status in (ledger.ALLOWED, ledger.APPROVED):
                        a.attempt = number
                await self._db(ledger.write, who.user_id, who.org_id, case.id, judged)
                await self._go(who, case.id, said="")
        self.advance_soon(who, case.id)
        return (f"Attempt {number} is running" + (", reading the message again first"
                                                  if reread else "") + ".")

    # --- Test grants: the same engine, nothing done (D9) -----------------------------------

    def test_grants(self, who, key: str) -> dict:
        """Each ask of a case as a run would take it now - with the grants as they are and the
        choices the owner saved - and why: the very judge a run uses, and nothing sent, written or
        scheduled. Kept as the case's latest test (`case_dry_run.grants_test`)."""
        from . import case_dry_run, grants

        case = self.store.by_key(who.user_id, who.org_id, key)
        if case is None:
            raise LookupError("There is no such case.")
        contact = self.contact_of(who, case)
        tree = grants.tree(who.org_id)
        rows, said = self._grants_rows(who, case, contact, tree)
        case_dry_run.keep_grants_test(who, case, rows, said,
                                      held=sorted(tree.held(contact)) if contact else [])
        return {"rows": rows, "said": said}

    def _grants_rows(self, who, case, contact, tree, asks=None) -> tuple[list[dict], str]:
        """Each ask as a run would take it now, and the line that sums it up (D9)."""
        asks = asks if asks is not None else self._asks(who, case.id)
        judged = self._judged(who, case, contact, asks, tree)
        rows = [{"id": a.ident, "ask": a.quote, "label": a.label,
                 "goes": a.status in (ledger.ALLOWED, ledger.APPROVED, *ledger.GONE_ON),
                 "status": a.status, "words": ledger.WORDS[a.status], "why": a.why}
                for a in ledger.live(judged)]
        goes = sum(1 for r in rows if r["goes"])
        said = (f"{goes} of {len(rows)} ask{'s' if len(rows) != 1 else ''} would go through, or "
                "are started or done" + (f"; {len(rows) - goes} would still wait or stay declined."
                              if goes < len(rows) else ".")
                + " Nothing was sent, written or done: this was a test.") if rows else \
            "There are no asks to test: Redo reads the message again first."
        return rows, said

    def grants_now(self, who, case, *, asks=None, contact=None, tree=None) -> dict:
        """Test grants as the page draws it: judged now, with nothing kept and nothing done, so
        what it says can never be older than the grants and the ledger (D14)."""
        from . import case_dry_run, grants

        contact = contact if contact is not None else self.contact_of(who, case)
        tree = tree or grants.tree(who.org_id)
        stored = [ledger.Ask(**{**a.as_dict(), "possible": ""}) for a in asks] \
            if asks is not None else None
        rows, said = self._grants_rows(who, case, contact, tree, stored)
        return {"id": "", "state": "done", "said": said, "when": "now",
                "asks": [{**r, "said": case_dry_run._row_said(r)} for r in rows]}
