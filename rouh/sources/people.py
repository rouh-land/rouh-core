"""**delegate** and **guest_request**: what somebody else asked for that stays the owner's.

What a trusted contact who decides for a piece of work wanted (`rouh/delegation.py`), and a
larger change a person a page is shared with asked for (`rouh/guest_requests.py`).
"""
from __future__ import annotations

from .. import decisions
from ..decisions import Applied, Ask, Settled
from .base import Source, _owner, hooks, log


class DelegateSource(Source):
    """What a trusted contact who decides for a piece of work wanted that stays Petar's
    (`rouh/delegation.py`, `hold_for_owner`): spending, sending, publishing, committing him,
    or something they asked for that would. Their recommendation and their exact words are
    on it, attributed to them.

    Yes or no, with his words, is said in the work's own chat as his answer to what they
    asked, so Rouh carries it on there; nothing is done before he answers. A decision of
    theirs on a decision that already exists is not one of these: it is drawn on that
    decision's own card (`decisions.with_delegates`)."""

    kind = "delegate"
    label = "From a delegate"
    tag = "Delegate"

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("A delegate asked for something that stays ‹his›: money, "
                                "deleting, publishing, sending or committing ‹him›.")
    can_dismiss = True
    text_acts = True

    #: The risk of what was held, from the action it is - never from words in what was asked
    #: (Petar, 21 October 2026: a request for a timeline that mentioned his steps of paying was
    #: held as moving money). What spends, charges or moves money is an action of its own.
    _RISK = {"money": "money", "send": "sending", "publish": "publishing",
             "delete": "irreversible", "commit": "irreversible", "rouh": "irreversible"}

    @classmethod
    def risk_of(cls, a) -> str:
        from .. import delegation

        part = delegation.NEVER_ACTS.get(str(a.act or "").lower()) or \
            delegation.NEVER_ACTS.get(str((a.asked or {}).get("do") or "").lower())
        return cls._RISK.get(part or "", "irreversible")

    @staticmethod
    def done_since(a):
        """The later action that did what this held one asked for, in the same message: the
        same act on the same work with the same words, done (delegate act 18 after 17). None
        when there is none."""
        from .. import delegation
        from ..models import DelegateAct

        if not a.case_id:
            return None
        # bounded: the acts of one message that repeat this very one
        for d in DelegateAct.objects.filter(user_id=a.user_id, org_id=a.org_id,
                                            case_id=a.case_id, act=a.act, target=a.target,
                                            outcome="done", id__gt=a.id).order_by("id"):
            if delegation._norm(d.words) == delegation._norm(a.words):
                return d
        return None

    @staticmethod
    def case_decision(a):
        """The decision of the mail case this was held in, while it is open: the one decision
        the same request already has (Petar, 21 October 2026: one ask, one decision)."""
        from ..models import Decision, MailCase

        if not a.case_id:
            return None
        key = MailCase.objects.filter(user_id=a.user_id, org_id=a.org_id, id=a.case_id) \
            .values_list("key", flat=True).first()
        if not key:
            return None
        return Decision.objects.filter(user_id=a.user_id, org_id=a.org_id, source="mail",
                                       batch=f"mail:{key}",
                                       status__in=decisions.ANSWERABLE).first()

    def _rows(self, who):
        from ..models import DelegateAct

        out = []
        # bounded: what is held for the owner: an answer or a dismissal takes it out
        for a in DelegateAct.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id),
                                            outcome__in=("for_owner", "for_petar"),
                                            decision_id__isnull=True).order_by("at"):
            if self.done_since(a) is not None:
                continue
            found = self.case_decision(a)
            if found is not None:
                # Drawn on the case's own decision as their recommendation, and not asked
                # again as a decision of its own.
                DelegateAct.objects.filter(id=a.id, decision_id__isnull=True).update(
                    decision_id=found.id, handle=str(found.number or ""))
                continue
            out.append(a)
        return out

    def _work(self, who, a) -> tuple[str, str]:
        """(its chat's folder, its address) for the goal or quest it was about."""
        from .. import quests
        from ..models import Task

        if a.target_kind == "quest":
            q = quests.get(who, a.target)
            task = quests.task_of(q) if q is not None else None
            return (getattr(task, "folder", "") or "", quests.address(q) if q else "")
        task = Task.objects.filter(id=a.target).first() if a.target else None
        folder = getattr(task, "folder", "") or ""
        return folder, ("/task/" + folder if folder else "")

    def collect(self, who) -> list[Ask] | None:
        if not _owner(who):
            return None
        try:
            rows = self._rows(who)
        except Exception:
            log.exception("decisions: what delegates held for him could not be read")
            return None
        out = []
        for a in rows:
            risk = self.risk_of(a)
            _folder, link = self._work(who, a)
            kind = (a.target_kind or "work").title()
            what = " ".join(str(a.said or a.words or "").split()).rstrip(".")
            where = f"{kind.lower()} {a.number}" if a.number else (a.title or "the work")
            out.append(Ask(
                source_id=str(a.id), key=decisions.key_of("delegate", a.id),
                title=f"{a.contact_name} asks for your yes on {where}",
                question=(a.said or a.words)[:1200],
                why=(f"It stays yours: {a.why}." if a.why else "")
                + (f" Their words: \u201c{a.words}\u201d" if a.words else ""),
                then=("Your answer is said in the work's own chat as yours, and Rouh carries it "
                      "on from there. Nothing is done before you answer."),
                link=link, context=(f"{kind} {a.number} · {a.title}" if a.number else a.title),
                project="Delegated", batch=f"delegate:{a.contact_id}",
                options=[{"id": "yes", "label": "Yes, go ahead", "go": True,
                          "detail": f"As {a.contact_name} recommends."},
                         {"id": "no", "label": "No", "detail": "Nothing is done."}],
                allow_other=True, answer_type="approval", urgency="today", risk=risk,
                risk_note=a.why[:600], asked_at=a.at,
                history=[{"at": a.at, "kind": "raised",
                          "detail": f"{a.contact_name} asked for it by {a.channel or 'email'}; "
                                    "held for you."}],
                yes_does=(f"It goes ahead as {a.contact_name} asked: {what}." if what else ""),
                wait_cost=f"Nothing of it is done on {where} until you answer.", blocks=True))
        return out

    def settled(self, who, row) -> Settled | None:
        from ..models import DelegateAct

        a = DelegateAct.objects.filter(user_id=row.user_id, org_id=row.org_id,
                                       id=int(row.source_id)).first() \
            if str(row.source_id).isdigit() else None
        if a is None:
            return Settled(decisions.WITHDRAWN, result="It is not there any more.")
        if a.outcome == "answered":
            return Settled(decisions.APPLIED, said=a.undone_said or "Answered",
                           result="Answered.")
        done = self.done_since(a)
        if done is not None:
            said = " ".join(str(done.said or "").split()).rstrip(".")
            return Settled(decisions.APPLIED, by="itself",
                           said=f"Done already: {said}." if said else "Done already.",
                           result=(f"Closed by itself: {a.contact_name} had it done within "
                                   f"their own authority right after it was held ({said})."))
        if a.decision_id and a.decision_id != row.id:
            return Settled(decisions.WITHDRAWN,
                           result="It is one ask with the decision of the email it came in, "
                                  "where their recommendation is drawn.")
        return Settled(decisions.WITHDRAWN, result="It is not held for you any more.")

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from ..models import DelegateAct

        a = await asyncio.to_thread(lambda: DelegateAct.objects.filter(
            user_id=row.user_id, org_id=row.org_id, id=int(row.source_id)).first())
        if a is None:
            return Applied(False, "It is not there any more.")
        got = row.answer or {}
        said = got.get("said") or ""
        folder, _link = await asyncio.to_thread(self._work, who, a)
        text = (f"{a.contact_name}, who decides for this by my grant, asked for something that "
                f"is mine to decide: {a.said}"
                + (f"\nTheir words: \u201c{a.words}\u201d" if a.words else "")
                + f"\nMy answer: {said}")
        where = ""
        if folder and hooks.deliver_task is not None:
            chat, title = await hooks.deliver_task(folder, text)
            where = f" Said in the work's chat{', ' + title if title else ''}." if chat else ""
        await asyncio.to_thread(lambda: DelegateAct.objects.filter(id=a.id).update(
            outcome="answered", undone_said=said[:300]))
        return Applied(True, f"Answered: {said}.{where}")

    def dismiss(self, who, row) -> str:
        from ..models import DelegateAct

        DelegateAct.objects.filter(user_id=row.user_id, org_id=row.org_id,
                                   id=int(row.source_id)).update(outcome="answered",
                                                                 undone_said="Dismissed")
        return "Dismissed: nothing was done."


class GuestRequestSource(Source):
    """A larger change a person a page is shared with asked for, or a trusted contact's job, waiting for the owner's
    approval of that very request (`rouh/guest_requests.py`). One line each; it closes by itself when it is
    answered on its card, here or on Telegram, or when the person who asked cancels it."""

    kind = "guest_request"
    label = "Shared page"
    tag = "Shared page"
    #: `guest_requests.ask_owner` tells the phone at once, with the buttons, so the desk does not tell it again.
    notifies = True
    can_dismiss = True

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("A guest's request is stopped until ‹he› approves it: it would run on ‹his› own "
                                "subscription, which only ‹he› may let it.")

    def collect(self, who) -> list[Ask] | None:
        from .. import guest_requests as gr

        out = []
        for row in gr.waiting_for(who.user_id, who.org_id):
            words = " ".join((row.words or "").split())
            what = "a job" if row.kind == gr.KIND_CONTACT else "a larger change"
            place = row.title or row.doc
            out.append(Ask(
                source_id=str(row.id), key=decisions.key_of("guest_request", row.id, row.said),
                title=f"{row.who_name} asks for {what} on {place}",
                question=f"\u201c{words[:900]}\u201d" + (f" (about: {row.quote[:200]})" if row.quote else ""),
                why=(f"Bigger than a quick change: {row.why_large}." if row.why_large else
                     "A trusted contact's job runs only once you approve it."),
                then="Approved, it runs on your subscription and can change only that page: no other files, tools or web.",
                link=gr._room_link(row), context=f"Shared page \u00b7 {place}", project="Shared pages",
                batch=f"guest_request:{row.id}",
                options=[{"id": "approve", "label": "Approve", "go": True,
                          "detail": "Runs it now on your subscription, as your own work, in the box."},
                         {"id": "decline", "label": "Decline", "detail": "Nothing is changed; they are told."}],
                recommended="", allow_other=True, answer_type="choice", urgency="now",
                risk="reversible", risk_note="The change is saved with Undo.",
                asked_at=row.created_at,
                yes_does=f"Runs {row.who_name}'s request on {place} on your subscription, in the box.",
                wait_cost=f"{row.who_name}'s request waits until you answer.", blocks=True,
                tags=["Guest"], kind="decision"))
        return out

    def settled(self, who, row) -> Settled | None:
        from .. import guest_requests as gr

        got = gr._row(int(row.source_id)) if str(row.source_id).isdigit() else None
        if got is None:
            return Settled(decisions.WITHDRAWN, result="The request is gone.")
        if got.status == gr.CANCELLED:
            return Settled(decisions.WITHDRAWN, result="Cancelled by the person who asked.", by="itself")
        if got.route == gr.ROUTE_OWNER:
            return Settled(decisions.WITHDRAWN, said="Approve", channel=got.decided_by or "screen",
                           result="Approved on its card.")
        if got.status == gr.DECLINED:
            return Settled(decisions.WITHDRAWN, said="Decline", channel=got.decided_by or "screen",
                           result="Declined on its card.")
        return Settled(decisions.WITHDRAWN, result="It no longer waits on you.", by="itself")

    async def apply(self, who, row, channel: str) -> Applied:
        from .. import guest_requests as gr

        answer = row.answer or {}
        choice = answer.get("choice") or []
        text = " ".join(str(answer.get("text") or "").split())
        rid = int(row.source_id)
        if "decline" in choice:
            return Applied(True, await gr.decline(who, rid, channel=channel))
        # Approve, or his own words: the request approved as he changed it.
        return Applied(True, await gr.approve(who, rid, text if "approve" not in choice else "", channel=channel))

    def dismiss(self, who, row) -> str:
        return "Closed here. The request still waits on its card in the page's shared conversation."
