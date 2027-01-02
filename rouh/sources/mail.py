"""**mail** and **casefix**: somebody else's email or message, and the checks it goes through.

A case waiting for the person's yes (`rouh/mail_cases.py`), and a run fixing the check behind
a step they marked a false alarm (`rouh/case_fixes.py`).
"""
from __future__ import annotations

from .. import decisions
from ..decisions import Applied, Ask, Settled
from .base import Source, hooks, log
from ..wording import w


def _status(ask: dict) -> str:
    """A mail ask's status as it is now: rows written before 20 October 2026 said
    "waiting_for_petar" where they now say "waiting_for_owner"."""
    return str(ask.get("status") or "").replace("_petar", "_owner")


class MailSource(Source):
    """A case's one decision: what of an email or a Telegram message waits for Petar (D8).

    Petar, 11 October 2026: "A mail case gets one decision listing its waiting asks. It is
    regenerated whenever the ledger changes, and the old one is superseded automatically, so a
    stale plan can never be carried out." Each case holds at most one pending `MailApproval`,
    made from its ledger (`mail_cases.CaseDesk.sync_decision`), and keyed here on its
    fingerprint, which moves whenever what it lists moves; the old row is then withdrawn, never
    answered.

    Each ask that only he moves is an item: waiting for his decision, failed (his run tries it
    again), or approved and not yet run. "Approve and run" gives each waiting ask what it needs
    for good where a grant can be given (a new one set up as Rouh's reading proposed it), lets
    a hard limit or one for somebody not on his Trusted contacts go once, and then starts it
    - the same code as the case page's saved choices and its Redo. "Allow once and run" lets each
    go this once. "Decline" declines them, the only refusal there is. "Open the case" is a link.
    Every answer is one batch (D18): what he approved starts, and one message tells the contact
    all of it, with his own words beside a decline when he wrote some. His words alone run the
    case again, reading the message first, with them.
    """

    kind = "mail"
    label = "Message"
    tag = "Message"
    own_page = True

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("Somebody's message waits for ‹his› permission for Rouh to act or "
                                "reply in ‹his› name.")
    notifies = True

    @staticmethod
    def _step(approval) -> str:
        """The case page's step for this decision, `#approval-N`: the Nth decision its case
        asked for (`case_trace`), which a line opens at."""
        from ..models import MailApproval

        n = MailApproval.objects.filter(user_id=approval.user_id, org_id=approval.org_id,
                                        case_id=approval.case_id, id__lte=approval.id).count()
        return f"#approval-{max(n, 1)}"

    @staticmethod
    def _key(approval) -> str:
        return decisions.key_of("mail", approval.id, approval.fingerprint)

    def _waiting(self, who) -> list[tuple]:
        """(case, decision) for every case's pending decision, oldest first."""
        from ..models import MailApproval, MailCase

        whose = {"user_id": str(who.user_id), "org_id": str(who.org_id)}
        # bounded: only what waits on an answer now: an answered or replaced one is not pending
        asked = list(MailApproval.objects.filter(**whose, status="pending", kind="asks")
                     .order_by("id"))
        if not asked:
            return []
        cases = {c.id: c for c in MailCase.objects.filter(
            **whose, id__in=[a.case_id for a in asked])}
        return [(cases[a.case_id], a) for a in asked if a.case_id in cases and a.asks]

    def collect(self, who) -> list[Ask] | None:
        from .. import case_state, mail_cases, mail_outbox
        from ..models import TrustedContact

        out = []
        waiting_cases = self._waiting(who)
        # Whether each sender is on his Trusted contacts, and switched on, as that page has
        # them now: what a trusted contact's grants cover runs without him, so a decision from
        # one is only ever what goes beyond them, and the card says so first (fr_93833fb07db1).
        listed = dict(TrustedContact.objects.filter(
            user_id=str(who.user_id), org_id=str(who.org_id),
            id__in=[c.contact_id for c, _ in waiting_cases if c.contact_id])
            .values_list("id", "trusted")) if waiting_cases else {}
        for case, approval in waiting_cases:
            name = case.sender_name or case.sender
            first = mail_cases.first_name(name) or name
            trusted = listed.get(case.contact_id) if case.contact_id else None
            standing_why = (f"{first} is a trusted contact: what their grants cover runs without "
                            "you, and only what goes beyond them waits here. "
                            if trusted else
                            f"{first} is on your Trusted contacts and switched off, so everything "
                            "from them waits for you. "
                            if trusted is False else
                            f"{first} is not on your Trusted contacts, so Rouh may only answer "
                            "them without you. ")
            noun = mail_cases._noun(case)
            kind_said = mail_cases.CHANNELS.get(mail_cases.channel_of(case), ("Message",))[0]
            waiting = [i for i in approval.asks if _status(i) == "waiting_for_owner"]
            failed = [i for i in approval.asks if i.get("status") == "failed"
                      and not i.get("possible")]
            # Failed, and a run would do it now (`mail_ledger.rejudge`, D15): run it, nothing
            # to choose.
            ready = [i for i in approval.asks if i.get("status") == "failed"
                     and i.get("possible")]
            approved = [i for i in approval.asks if i.get("status") in ("approved", "allowed")]
            items = []
            for i in approval.asks:
                words = i.get("label") or i.get("ask") or ""
                proposed = i.get("proposal") or {}
                items.append({
                    "id": i["id"], "label": f"\u201c{i.get('ask') or words}\u201d",
                    "detail": (i.get("why") or f"Needs {i.get('need')}."
                               if _status(i) == "waiting_for_owner" else
                               "Failed" + (f": {i['why'].rstrip('.')}" if i.get("why") else "")
                               + f". A run does it: {i['possible']}"
                               if i.get("possible") else
                               {"failed": "Failed",
                                "approved": "Approved by you, not run yet",
                                "allowed": "Allowed, not run yet"}.get(
                                    i.get("status"), i.get("status") or "") + (
                                   f". {i['why']}" if i.get("why") else "")),
                    "options": [o for o in ("grant", "once", "decline", "mine")
                                if o in (i.get("options") or [])],
                    # Letting them edit a task is no grant, and is not called one (D28).
                    **({"names": {"grant": f"Let {first}{w(" edit task ")}{i['task']}"}}
                       if i.get("task") else {}),
                    # A grant Rouh's code proposes: the one sentence it gives, made from its
                    # fields, is what Give says (CAPABILITIES.md).
                    **({"names": {"grant": "Give: " + proposed.get("wording", "")},
                        "grant_wording": proposed.get("wording", "")}
                       if proposed.get("wording") and not i.get("task") else {})})
            parts = []
            if waiting:
                parts.append(f"{len(waiting)} wait{'s' if len(waiting) == 1 else ''} for you")
            if failed:
                parts.append(f"{len(failed)} failed")
            if ready:
                parts.append(f"{len(ready)} ready to run")
            if approved:
                parts.append(f"{len(approved)} allowed or approved, not run yet")
            question = (f"What of {first}'s {noun} may Rouh do?"
                        if case_state.choosing(approval.asks) else
                        f"Run {first}'s {noun} again?")
            sent = [{"part": "sent", "label": "What they had from Rouh already",
                     "text": m["text"], "when": f"{m['kind_said']} by {m['channel']}"
                     + (" (did not go)" if m["state"] not in ("sent", "unknown") else ""),
                     "hint": ""}
                    for m in mail_outbox.views(case.user_id, case.org_id, case.id)][-3:]
            later = [x for x in case.later or [] if isinstance(x, dict)]
            def line(i: dict, said: str) -> str:
                words = str(i.get("label") or i.get("ask") or "")
                words = words if len(words) <= 90 else words[:89].rsplit(" ", 1)[0] + "\u2026"
                return f"\u201c{words}\u201d: " + str(said or "").strip().rstrip(".")
            why = "; ".join(line(i, f"needs {i.get('need')}" if i in waiting else
                                 f"failed, and a run does it: {i['possible']}"
                                 if i in ready else i.get("why") or i.get("status"))
                            for i in (waiting + failed + ready or approval.asks)[:6]) + "."
            if (waiting or failed) and (approved or ready):
                why += (f" {len(approved) + len(ready)} more ready to run: they run with "
                        "these.")
            if not (waiting or failed):
                gone = len(approved) + len(ready)
                why = (f"Nothing waits for a choice: {gone} "
                       f"ask{'s' if gone != 1 else ''} ready to run. " + why)
            if later:
                why += (f" {first} wrote again since: \u201c"
                        + str(later[-1].get("summary") or later[-1].get("words") or "")[:200]
                        + "\u201d")
            gives = [str((i.get("proposal") or {}).get("wording") or "") for i in waiting
                     if (i.get("proposal") or {}).get("wording") and "grant" in (i.get("options") or [])]
            choosing = case_state.choosing(approval.asks)
            options = case_state.decision_options(
                approval.asks, link=mail_cases.case_path(case.key))
            # What it is, in plain words: whose message, about what, and the task it is
            # about when one ask names one.
            about = (case.subject if case.subject and mail_cases.channel_of(case) == "email"
                     else "")
            tasks = sorted({str(i["task"]) for i in approval.asks if i.get("task")})
            asked = [str(i.get("ask") or i.get("label") or "").strip().rstrip(".")
                     for i in (waiting + failed + ready + approved)][:3]
            asked = [a if len(a) <= 90 else a[:89].rsplit(" ", 1)[0] + "\u2026" for a in asked if a]
            then = (("Approve and run gives each what it needs - the grant, or the edit "
                     f"{w("permission of the task, for good where one can be given, once where not - ")}"
                     "and starts it: one message tells "
                     f"{first} what you approved and has started, and each started one sends its "
                     "own result when it is done. Allow once and run lets each go this once. "
                     f"Decline declines them, and the same one message tells {first} they will "
                     "not be done. ")
                    if choosing else
                    (f"Run it now starts what is allowed and approved, and one message tells "
                     f"{first} it has started. ")) + (
                f"Your own words run the {noun} again, read with them. To set a new grant up "
                "another way first, open the case.")
            out.append(Ask(
                source_id=str(approval.id), key=self._key(approval),
                title=(f"{kind_said} from {name}" + (f" about {about}" if about else "")
                       + (f"{w(", task ")}{', '.join(tasks)}" if tasks else "")),
                question=question,
                why=(standing_why + why.strip())[:1500],
                then=then,
                link=mail_cases.case_path(case.key) + self._step(approval),
                context=f"{kind_said} from {name}" + (f" \u00b7 {case.subject}"
                                                      if case.subject and
                                                      mail_cases.channel_of(case) == "email"
                                                      else ""),
                project="", batch=f"mail:{case.key}",
                options=options,
                allow_other=True, answer_type="choice", urgency="today", risk="reversible",
                risk_note="A grant can be changed or taken back in Settings, and every change to "
                          "one is kept as a version.",
                items=items if choosing and len(items) > 1 else [], prepared=sent,
                asked_at=approval.asked_at,
                history=[{"at": approval.asked_at, "kind": "raised",
                          "detail": f"{name}'s {noun}: " + ", ".join(parts) + "."}],
                yes_does=((f"Approve and run does what {first} asked"
                           + (": " + "; ".join(f"\u201c{a}\u201d" for a in asked) if asked else "")
                           + f", and one message tells {first} it has started."
                           # The grant it gives, in the one sentence code made from exactly
                           # what is given, which the answer is bound to (CAPABILITIES.md).
                           + "".join(f" It gives: {g}" for g in gives))
                          if choosing else
                          ("Runs what is allowed and approved"
                           + (": " + "; ".join(f"\u201c{a}\u201d" for a in asked) if asked else "")
                           + f", and one message tells {first} it has started.")),
                wait_cost=f"{first} waits: nothing of their {noun} is done until you answer.",
                blocks=True,
                tags=[kind_said if mail_cases.channel_of(case) != "email" else ""]))
        return out

    def settled(self, who, row) -> Settled | None:
        from ..models import MailApproval

        try:
            ident = int(row.source_id)
        except ValueError:
            return None
        a = MailApproval.objects.filter(user_id=row.user_id, org_id=row.org_id,
                                        id=ident).first()
        if a is None:
            return Settled(decisions.WITHDRAWN, result="It is not there any more.")
        if a.status == "approved":
            return Settled(decisions.APPLIED, channel="case page",
                           said=a.instruction or "Decided on its asks")
        if a.status == "pending":
            return Settled(decisions.WITHDRAWN, result="What waits changed since, so it is "
                                                      "asked again as a new decision.")
        return Settled(decisions.WITHDRAWN, result=a.why_invalid or "It is not asked any more.")

    def _current(self, who, row):
        from ..models import MailApproval, MailCase

        try:
            ident = int(row.source_id)
        except ValueError:
            return None
        a = MailApproval.objects.filter(user_id=row.user_id, org_id=row.org_id, id=ident,
                                        status="pending").first()
        if a is None:
            return None
        case = MailCase.objects.filter(user_id=row.user_id, org_id=row.org_id,
                                       id=a.case_id).first()
        return (case, a) if case is not None else None

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from ..tenancy import Identity

        desk = hooks.mail_desk() if hooks.mail_desk is not None else None
        if desk is None:
            return Applied(False, "New mail is not handled on this server, so nothing could "
                                  "take your answer.")
        got = row.answer or {}
        choice = (got.get("choice") or [""])[0]
        words = str(got.get("text") or "").strip()
        found = await asyncio.to_thread(self._current, who, row)
        if found is None:
            return Applied(False, "That decision is no longer open: what waits changed since, "
                                  "and it is asked again as it is now.")
        case, approval = found
        if self._key(approval) != row.key:
            return Applied(False, "What it asks changed after you saw it, so nothing was done. "
                                  "Look at it again.")
        me = Identity(user_id=str(row.user_id), org_id=str(row.org_id))
        try:
            if words and not choice and not got.get("items"):
                said = await desk.redo(me, case.key, attempt=case.attempt_no,
                                       instruction=words, by_decision=True)
                return Applied(True, f"Run again with your words. {said}")
            each = dict(got.get("items") or {})
            if choice and not each:
                each = {str(i.get("id")): choice for i in approval.asks}
            # What an item cannot take, it takes the nearest it can: a hard limit is allowed
            # once when "for good" was picked for all of them.
            choices = {}
            for item in approval.asks:
                pick = each.get(str(item.get("id")))
                if not pick:
                    continue
                if pick not in (item.get("options") or []):
                    pick = "once" if pick == "grant" and "once" in (item.get("options") or []) \
                        else pick
                if pick in (item.get("options") or []):
                    # A grant Rouh proposed is given exactly as this decision showed it: its
                    # digest goes with the answer, and nothing else is given (CAPABILITIES.md).
                    choices[str(item["id"])] = {"choice": pick, "digest": item.get("digest") or ""}
            if not choices and (choice in ("grant", "once", "run") or
                                any(v in ("grant", "once") for v in each.values())):
                # Nothing left to decide - only what he approved and was not run yet, or what
                # failed: run it.
                said = await desk.redo(me, case.key, attempt=case.attempt_no, by_decision=True)
                return Applied(True, said)
            # Every answer here is one batch of his decisions: it runs, so what he approved
            # starts and one message tells them the whole of it, declines too (D18).
            said = await desk.decide_asks(me, case.key, approval_id=approval.id,
                                          choices=choices, run=True,
                                          reason=words if any(
                                              c["choice"] in ("decline", "mine")
                                              for c in choices.values()) else "")
        except (ValueError, LookupError) as exc:
            return Applied(False, str(exc))
        return Applied(True, said)


class CaseFixSource(Source):
    """A run fixing a false alarm's check that failed, or stopped because only loosening a
    safety rule would fix it (`rouh/case_fixes.py`).

    Petar, 8 October 2026: marking a step of a case a false alarm starts a run that fixes the
    check; when it fails, or would have to loosen a rule about money, sending outside,
    publishing, private data, anything irreversible or taking a message as instructions, it
    says so plainly with what is needed from him, and that is a decision here. Try again
    starts a new fix run on the same step, with his words as its reason; Leave it closes it,
    and the check goes on stopping messages like that one.
    """

    kind = "casefix"
    label = "Check fix"
    tag = "Check fix"
    own_page = True

    def gate(self, who, ask):
        from .. import decision_gate as gate

        if ask.title.endswith("needs your decision"):
            return gate.let_through("The only fix would loosen a safety rule, which is ‹his› to "
                                    "decide.")
        return gate.keep_back("A fix that did not work is Rouh's to look at again; meanwhile the "
                              "check goes on stopping such messages, which is safe.",
                              "The check is left as it is.")
    text_acts = True
    notifies = True

    def collect(self, who) -> list[Ask] | None:
        from .. import case_fixes, mail_cases

        try:
            rows = case_fixes.waiting(who)
        except Exception:
            log.exception("decisions: the check fixes could not be read")
            return None
        out = []
        for r in rows:
            case = r.case
            s = r.summary or {}
            name = case.sender_name or case.sender
            needs = r.outcome in ("needs_owner", "needs_petar")
            said = (s.get("needs") if needs else (r.why or s.get("why"))) or ""
            out.append(Ask(
                source_id=str(r.id), key=decisions.key_of("casefix", r.id, r.outcome, said),
                title=(f"Check fix for {name}'s {mail_cases._noun(case)}, {r.step}: "
                       + ("needs your decision" if needs else "did not work")),
                question=(said or "The run ended without saying what it did.")[:1600],
                why=(f"Found: {s['cause']}" if s.get("cause") else ""),
                then=("Try again starts a new run on the same step, with your words as its "
                      "reason. Leave it keeps the check as it is: messages like this one go on "
                      "being stopped for you."),
                link=mail_cases.case_path(case.key) + f"#fix-{r.id}",
                context=f"{name}" + (f" · {case.subject}" if case.subject else ""),
                project="Rouh", batch="casefix",
                options=[{"id": "again", "label": "Try again", "go": True,
                          "detail": "A new run fixes the check, with your words if you give any."},
                         {"id": "leave", "label": "Leave it",
                          "detail": "Nothing changes; the check keeps stopping this kind of message."}],
                allow_other=True, answer_type="choice", urgency="soon", risk="reversible",
                prepared=([{"label": f"The run, {r.run_id}", "href": f"/run/{r.run_id}"}]
                          if r.run_id else []),
                asked_at=r.ended_at or r.created_at,
                history=[{"at": r.created_at, "kind": "raised",
                          "detail": f"You marked {r.step} a false alarm."}],
                yes_does=(f"Try again starts a new run to fix the check behind {r.step}, with "
                          "your words as its reason."),
                wait_cost=("Nothing waits on it: the check keeps stopping messages like this one "
                           "for you.")))
        return out

    def settled(self, who, row) -> Settled | None:
        from .. import case_fixes

        r = case_fixes.get(who, row.source_id)
        if r is None:
            return Settled(decisions.WITHDRAWN, result="The fix is gone.")
        if r.verdict:
            return Settled(decisions.APPLIED, said=r.verdict, result=f"Answered: {r.verdict}.")
        return None

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from .. import case_fixes

        desk = hooks.mail_desk() if hooks.mail_desk is not None else None
        if desk is None:
            return Applied(False, "New mail is not handled on this server, so nothing could "
                                  "take your answer.")
        answer = row.answer or {}
        choice = (answer.get("choice") or [""])[0]
        words = str(answer.get("text") or "").strip()
        r = await asyncio.to_thread(case_fixes.get, who, row.source_id)
        if r is None:
            return Applied(False, "That fix is gone.")
        if r.verdict:
            return Applied(True, f"Already answered: {r.verdict}.")
        if choice == "leave" and not words:
            return Applied(True, await case_fixes.answer(desk, who, r, "leave", ""))
        if choice in ("again", "") and (choice or words):
            return Applied(True, await case_fixes.answer(desk, who, r, "again", words))
        return Applied(False, "Try again, Leave it, or your own words.")
